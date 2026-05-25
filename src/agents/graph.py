"""
Research pipeline state machine using LangGraph.

Graph shape:
  START → [fundamental, technical, news, sentiment, pattern] (parallel fan-out)
         → synthesize → END

Parallelism decision (W3.3): using LangGraph native parallel fan-out via
multiple add_edge() calls from the same source node. Each analyst node writes
to its own dedicated state key, so branches never conflict. Fan-in is implicit
— synthesize only runs after all upstream branches complete. This is simpler
than asyncio.gather() wrapping and works cleanly with the SQLite checkpointer
(each node checkpoint is stored atomically before the next starts).

Per-ticker SQLite checkpointer at ./data/checkpoints/{ticker}.db.
Crash-resume: re-invoking with the same thread_id replays only incomplete nodes.
"""

import time
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, StateGraph

_CHECKPOINT_DIR = Path("./data/checkpoints")


class ResearchState(TypedDict):
    ticker: str
    fundamental_output: dict[str, Any] | None
    technical_output: dict[str, Any] | None
    news_output: dict[str, Any] | None
    sentiment_output: dict[str, Any] | None
    pattern_output: dict[str, Any] | None
    synthesis_output: dict[str, Any] | None
    errors: list[str]
    status: str
    # Per-node elapsed seconds — populated by each node (W6.2)
    fundamental_timing: float | None
    technical_timing: float | None
    news_timing: float | None
    sentiment_timing: float | None
    pattern_timing: float | None
    synthesis_timing: float | None


async def _fundamental_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.fundamental import run_fundamental_agent
        result = await run_fundamental_agent(state["ticker"])
        return {"fundamental_output": result.model_dump(), "fundamental_timing": time.monotonic() - t0}
    except ImportError:
        return {"fundamental_output": {"status": "not_implemented"}, "fundamental_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"fundamental: {exc}"],
                "fundamental_output": None, "fundamental_timing": time.monotonic() - t0}


async def _technical_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.technical import run_technical_agent
        result = await run_technical_agent(state["ticker"])
        return {"technical_output": result.model_dump(), "technical_timing": time.monotonic() - t0}
    except ImportError:
        return {"technical_output": {"status": "not_implemented"}, "technical_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"technical: {exc}"],
                "technical_output": None, "technical_timing": time.monotonic() - t0}


async def _news_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.news import run_news_agent
        result = await run_news_agent(state["ticker"])
        return {"news_output": result.model_dump(), "news_timing": time.monotonic() - t0}
    except ImportError:
        return {"news_output": {"status": "not_implemented"}, "news_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"news: {exc}"],
                "news_output": None, "news_timing": time.monotonic() - t0}


async def _sentiment_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.sentiment import run_sentiment_agent
        result = await run_sentiment_agent(state["ticker"])
        return {"sentiment_output": result.model_dump(), "sentiment_timing": time.monotonic() - t0}
    except ImportError:
        return {"sentiment_output": {"status": "not_implemented"}, "sentiment_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"sentiment: {exc}"],
                "sentiment_output": None, "sentiment_timing": time.monotonic() - t0}


async def _pattern_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.pattern import run_pattern_agent
        result = await run_pattern_agent(state["ticker"])
        return {"pattern_output": result.model_dump(), "pattern_timing": time.monotonic() - t0}
    except ImportError:
        return {"pattern_output": {"status": "not_implemented"}, "pattern_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"pattern: {exc}"],
                "pattern_output": None, "pattern_timing": time.monotonic() - t0}


async def _synthesize_node(state: ResearchState) -> dict:
    t0 = time.monotonic()
    try:
        from src.agents.synthesis import run_synthesis_agent
        result = await run_synthesis_agent(state)
        return {"synthesis_output": result.model_dump(), "status": "complete", "synthesis_timing": time.monotonic() - t0}
    except ImportError:
        return {"synthesis_output": {"status": "not_implemented"}, "status": "complete", "synthesis_timing": time.monotonic() - t0}
    except Exception as exc:
        return {"errors": state.get("errors", []) + [f"synthesis: {exc}"],
                "status": "error", "synthesis_timing": time.monotonic() - t0}


def build_research_graph(ticker: str, checkpointer: BaseCheckpointSaver | None = None):
    """
    Build and compile the research graph.

    checkpointer should be an already-open AsyncSqliteSaver (or InMemorySaver
    for tests). Callers are responsible for the checkpointer lifecycle.
    Use run_research() for the managed production path.
    """
    g = StateGraph(ResearchState)

    g.add_node("fundamental", _fundamental_node)
    g.add_node("technical", _technical_node)
    g.add_node("news", _news_node)
    g.add_node("sentiment", _sentiment_node)
    g.add_node("pattern", _pattern_node)
    g.add_node("synthesize", _synthesize_node)

    # Parallel fan-out from START to all analyst nodes
    g.set_entry_point("fundamental")
    g.add_edge("__start__", "technical")
    g.add_edge("__start__", "news")
    g.add_edge("__start__", "sentiment")
    g.add_edge("__start__", "pattern")

    # Fan-in: all analysts → synthesize
    for analyst in ["fundamental", "technical", "news", "sentiment", "pattern"]:
        g.add_edge(analyst, "synthesize")

    g.add_edge("synthesize", END)

    return g.compile(checkpointer=checkpointer)


_AGENT_KEY_MAP = {
    "fundamental": "fundamental_output",
    "technical": "technical_output",
    "news": "news_output",
    "sentiment": "sentiment_output",
    "pattern": "pattern_output",
    "synthesis": "synthesis_output",
}


async def run_research_pipeline(
    ticker: str,
    agents: list[str] | None = None,
    thread_id: str | None = None,
) -> dict:
    """
    Convenience wrapper used by acceptance checks and the API layer.
    Returns a flat dict with short key names (fundamental, technical, …)
    instead of the *_output suffixed ResearchState keys.
    `agents` filters which outputs to return; None means all.
    """
    import uuid
    tid = thread_id or f"{ticker.upper()}-{uuid.uuid4().hex[:8]}"
    state = await run_research(ticker, tid)
    result: dict = {}
    keys = agents if agents else list(_AGENT_KEY_MAP.keys())
    for short in keys:
        long = _AGENT_KEY_MAP.get(short, short)
        result[short] = state.get(long)
    result["errors"] = state.get("errors", [])
    result["status"] = state.get("status", "unknown")
    return result


async def run_research(ticker: str, thread_id: str) -> ResearchState:
    """
    Run the full research pipeline for a ticker with persistent checkpointing.
    Opens and closes the SQLite connection automatically.
    """
    _CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = str(_CHECKPOINT_DIR / f"{ticker.upper()}.db")

    async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
        graph = build_research_graph(ticker, checkpointer)
        config = {"configurable": {"thread_id": thread_id}}

        initial_state: ResearchState = {
            "ticker": ticker.upper(),
            "fundamental_output": None,
            "technical_output": None,
            "news_output": None,
            "sentiment_output": None,
            "pattern_output": None,
            "synthesis_output": None,
            "errors": [],
            "status": "running",
            "fundamental_timing": None,
            "technical_timing": None,
            "news_timing": None,
            "sentiment_timing": None,
            "pattern_timing": None,
            "synthesis_timing": None,
        }

        result = await graph.ainvoke(initial_state, config=config)
        return result
