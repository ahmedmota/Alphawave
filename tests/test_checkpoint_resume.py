"""
W3.3 acceptance test: LangGraph checkpoint persistence and crash-resume.

Simulates a mid-run interruption and verifies that:
1. Completed nodes are checkpointed before interruption
2. On resume with the same thread_id, already-completed nodes are skipped
3. Only remaining nodes execute
"""

import asyncio
import tempfile

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, StateGraph

from src.agents.graph import ResearchState


def _build_tracked_graph(checkpointer, execution_log: list[str]):
    """Build a minimal graph that records which nodes actually execute."""

    async def node_a(state: ResearchState) -> dict:
        execution_log.append("node_a")
        return {"fundamental_output": {"ran": True}}

    async def node_b(state: ResearchState) -> dict:
        execution_log.append("node_b")
        return {"technical_output": {"ran": True}}

    async def node_synthesize(state: ResearchState) -> dict:
        execution_log.append("node_synthesize")
        return {"synthesis_output": {"ran": True}, "status": "complete"}

    g = StateGraph(ResearchState)
    g.add_node("node_a", node_a)
    g.add_node("node_b", node_b)
    g.add_node("node_synthesize", node_synthesize)

    g.set_entry_point("node_a")
    g.add_edge("__start__", "node_b")
    g.add_edge("node_a", "node_synthesize")
    g.add_edge("node_b", "node_synthesize")
    g.add_edge("node_synthesize", END)

    return g.compile(
        checkpointer=checkpointer,
        interrupt_before=["node_synthesize"],
    )


@pytest.mark.asyncio
async def test_checkpoint_resume():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    thread_config = {"configurable": {"thread_id": "resume-test-thread"}}

    initial_state: ResearchState = {
        "ticker": "AAPL",
        "fundamental_output": None,
        "technical_output": None,
        "news_output": None,
        "sentiment_output": None,
        "pattern_output": None,
        "synthesis_output": None,
        "errors": [],
        "status": "running",
    }

    # --- First run: interrupted before synthesize ---
    first_run_log: list[str] = []
    async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
        graph = _build_tracked_graph(checkpointer, first_run_log)
        await graph.ainvoke(initial_state, config=thread_config)

    assert "node_a" in first_run_log, "node_a should have run in first invocation"
    assert "node_b" in first_run_log, "node_b should have run in first invocation"
    assert "node_synthesize" not in first_run_log, "synthesize should be interrupted"

    # --- Resume run: only synthesize should execute ---
    resume_log: list[str] = []
    async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
        # Build a new graph instance pointing at same DB — simulates process restart
        resumed_graph = _build_tracked_graph(checkpointer, resume_log)

        # Verify checkpoint has analyst outputs from first run
        saved_state = await resumed_graph.aget_state(thread_config)
        assert saved_state.values["fundamental_output"] == {"ran": True}
        assert saved_state.values["technical_output"] == {"ran": True}

        await resumed_graph.ainvoke(None, config=thread_config)

    assert "node_synthesize" in resume_log, "synthesize must run on resume"
    assert "node_a" not in resume_log, "node_a must NOT re-run on resume"
    assert "node_b" not in resume_log, "node_b must NOT re-run on resume"

    # Verify final state
    async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
        final_graph = _build_tracked_graph(checkpointer, [])
        final_state = await final_graph.aget_state(thread_config)
        assert final_state.values["synthesis_output"] == {"ran": True}
        assert final_state.values["status"] == "complete"


if __name__ == "__main__":
    asyncio.run(test_checkpoint_resume())
    print("PASS — checkpoint resume works correctly")
