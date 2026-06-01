"""
Sentiment Analyst Agent.

Fetches Reddit posts from r/wallstreetbets+stocks+investing (7 days) via
Reddit's public JSON API — no OAuth app credentials required.

Prompt injection mitigation: LLM receives only aggregated VADER stats and
mention counts — raw post text never reaches the LLM.
"""

import asyncio
import os
from datetime import datetime, timezone

import httpx
from loguru import logger
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from src.llm.router import build_router
from src.models.agent_schemas import SentimentAnalysis

_SUBREDDITS = "wallstreetbets+stocks+investing"
_MAX_POSTS = 100
_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "AIQuantTerminal/1.0 (sentiment research bot)")

_TOOL_NAME = "report_sentiment_analysis"
_TOOL_DESCRIPTION = (
    "Report social media sentiment analysis for a publicly traded stock based on "
    "pre-computed Reddit mention statistics and VADER sentiment scores."
)

_SYSTEM_PROMPT = """You are a senior quantitative sentiment analyst.
You receive aggregated Reddit mention statistics and VADER scores for a stock.
Produce structured SentimentAnalysis from the provided data.

CRITICAL RULES:
1. social_momentum must be exactly one of: accelerating, decelerating, stable.
2. reddit_sentiment must be in [-1, 1] — use the avg_compound value provided.
3. confidence (1-10): reflect data quality (more posts = higher confidence, 1-2 for sparse data).
4. summary: 2-3 sentences citing the stats. Do not invent Reddit posts or data."""

_VADER = SentimentIntensityAnalyzer()


def _fetch_reddit_praw(ticker: str) -> list[dict]:
    """Blocking PRAW fetch — called via asyncio.to_thread."""
    import praw  # imported lazily; only needed when env vars are set

    client_id = os.environ["REDDIT_CLIENT_ID"]
    client_secret = os.environ["REDDIT_CLIENT_SECRET"]

    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent=_USER_AGENT,
        read_only=True,
    )
    subreddit = reddit.subreddit(_SUBREDDITS)
    now = datetime.now(tz=timezone.utc).timestamp()
    posts = []
    for submission in subreddit.search(
        ticker, time_filter="week", limit=_MAX_POSTS, sort="relevance"
    ):
        title = submission.title or ""
        created = float(submission.created_utc)
        age_days = (now - created) / 86400
        if title:
            posts.append({
                "title": title,
                "score": int(submission.score),
                "age_days": age_days,
            })
    return posts


async def _fetch_reddit_json(ticker: str) -> list[dict]:
    """
    Fetch Reddit posts for *ticker* from r/wallstreetbets+stocks+investing.

    Strategy:
    1. If REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are set, use PRAW
       (authenticated read-only) via asyncio.to_thread.
    2. Otherwise fall back to the public /search.json endpoint with a
       properly formatted User-Agent and follow_redirects=True.

    Returns an empty list on any failure so the caller degrades gracefully.
    """
    _praw_ua = "python:ai-quant-terminal:v1.0 (+research bot)"
    _json_ua = _praw_ua  # same format required by Reddit for unauthenticated

    # --- PRAW authenticated path ---
    if os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"):
        try:
            logger.info(f"Reddit: using PRAW (authenticated) for {ticker}")
            return await asyncio.to_thread(_fetch_reddit_praw, ticker)
        except Exception as exc:
            logger.warning(f"Reddit PRAW fetch failed for {ticker}: {exc}")
            return []

    # --- Public JSON fallback ---
    url = f"https://www.reddit.com/r/{_SUBREDDITS}/search.json"
    params = {
        "q": ticker,
        "restrict_sr": "on",
        "sort": "relevance",
        "t": "week",
        "limit": _MAX_POSTS,
    }
    headers = {"User-Agent": _json_ua}
    try:
        async with httpx.AsyncClient(
            timeout=15.0, headers=headers, follow_redirects=True
        ) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            children = data.get("data", {}).get("children", [])
            now = datetime.now(tz=timezone.utc).timestamp()
            posts = []
            for child in children:
                post = child.get("data", {})
                title = post.get("title", "")
                created = float(post.get("created_utc", now))
                age_days = (now - created) / 86400
                if title:
                    posts.append({
                        "title": title,
                        "score": int(post.get("score", 0)),
                        "age_days": age_days,
                    })
            return posts
    except Exception as exc:
        logger.warning(f"Reddit JSON fetch failed for {ticker}: {exc}")
        return []


async def _fetch_adanos(ticker: str) -> dict | None:
    """
    Fetch pre-aggregated Reddit sentiment via Adanos Market Sentiment API.
    Returns a stats dict (same shape as _analyse_posts output) or None on failure.
    Docs: https://api.adanos.org/docs
    """
    api_key = os.getenv("ADANOS_API_KEY", "").strip()
    if not api_key:
        return None

    from datetime import timedelta
    since = (datetime.now(tz=timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    url = f"https://api.adanos.org/reddit/stocks/v1/stock/{ticker}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                url,
                headers={"X-API-Key": api_key},
                params={"from": since},
            )
            resp.raise_for_status()
            data = resp.json()

        mentions = int(data.get("mentions", 0))
        if mentions == 0:
            return None

        sentiment = float(data.get("sentiment_score", 0.0))
        bullish_pct = float(data.get("bullish_pct", 0.0))
        bearish_pct = float(data.get("bearish_pct", 0.0))
        neutral_pct = max(0.0, 100.0 - bullish_pct - bearish_pct)

        trend_map = {"rising": "accelerating", "falling": "decelerating", "stable": "stable"}
        momentum = trend_map.get(str(data.get("trend", "stable")), "stable")

        logger.info(
            f"Adanos: {ticker} — {mentions} mentions, "
            f"sentiment={sentiment:.3f}, trend={data.get('trend')}"
        )
        return {
            "count": mentions,
            "avg_compound": max(-1.0, min(1.0, sentiment)),
            "positive": int(bullish_pct * mentions / 100),
            "negative": int(bearish_pct * mentions / 100),
            "neutral": int(neutral_pct * mentions / 100),
            "recent_count": mentions,
            "older_count": 0,
            "social_momentum": momentum,
        }
    except Exception as exc:
        # Log only type+status to avoid echoing API key from 401/403 response bodies
        import httpx as _httpx
        if isinstance(exc, _httpx.HTTPStatusError):
            logger.warning(f"Adanos {ticker}: HTTP {exc.response.status_code}")
        else:
            logger.warning(f"Adanos fetch failed for {ticker}: {type(exc).__name__}")
        return None


def _analyse_posts(posts: list[dict]) -> dict:
    if not posts:
        return {
            "count": 0,
            "avg_compound": 0.0,
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "recent_count": 0,
            "older_count": 0,
        }

    scores = [_VADER.polarity_scores(p["title"]) for p in posts]
    compounds = [s["compound"] for s in scores]
    avg_compound = sum(compounds) / len(compounds)

    pos = sum(1 for c in compounds if c >= 0.05)
    neg = sum(1 for c in compounds if c <= -0.05)
    neu = len(compounds) - pos - neg

    recent = sum(1 for p in posts if p["age_days"] <= 3)
    older = sum(1 for p in posts if 3 < p["age_days"] <= 7)

    return {
        "count": len(posts),
        "avg_compound": round(avg_compound, 4),
        "positive": pos,
        "negative": neg,
        "neutral": neu,
        "recent_count": recent,
        "older_count": older,
    }


def _momentum(stats: dict) -> str:
    recent, older = stats["recent_count"], stats["older_count"]
    if older == 0:
        return "accelerating" if recent > 3 else "stable"
    ratio = recent / older
    if ratio > 1.3:
        return "accelerating"
    if ratio < 0.7:
        return "decelerating"
    return "stable"


async def run_sentiment_agent(ticker: str) -> SentimentAnalysis:
    ticker = ticker.upper()
    logger.info(f"Sentiment Agent: starting for {ticker}")

    posts = await _fetch_reddit_json(ticker)
    stats = _analyse_posts(posts)
    source = "Reddit"

    if stats["count"] == 0:
        adanos_stats = await _fetch_adanos(ticker)
        if adanos_stats:
            stats = adanos_stats
            source = "Adanos"

    if stats["count"] == 0:
        logger.info(f"Sentiment Agent {ticker}: no social data — returning low-confidence placeholder")
        return SentimentAnalysis(
            ticker=ticker,
            reddit_mentions_7d=0,
            reddit_sentiment=0.0,
            social_momentum="stable",
            confidence=2,
            summary=f"No social media data found for {ticker} in the past 7 days.",
        )

    # Reddit: derive from recent/older split; Adanos: pre-set in stats dict
    momentum = stats.get("social_momentum") or _momentum(stats)
    sentiment_val = max(-1.0, min(1.0, stats["avg_compound"]))
    confidence = min(10, max(3, int(stats["count"] / 5)))

    if source == "Reddit":
        prompt = f"""Analyse Reddit sentiment for {ticker} based on the following aggregated statistics.

Ticker: {ticker}
Reddit mentions (7 days): {stats['count']}
  - Last 3 days: {stats['recent_count']} posts
  - Days 4-7: {stats['older_count']} posts
VADER scores:
  - Average compound: {stats['avg_compound']} (range: -1.0 to +1.0)
  - Positive: {stats['positive']} | Negative: {stats['negative']} | Neutral: {stats['neutral']}
Derived momentum: {momentum}
Data confidence: {confidence}/10 (based on post volume)

Produce SentimentAnalysis with:
- reddit_mentions_7d: {stats['count']}
- reddit_sentiment: {sentiment_val:.4f}
- social_momentum: {momentum}
- confidence: {confidence}
- summary: 2-3 sentences citing the mention volume and sentiment breakdown"""
    else:
        prompt = f"""Analyse social media sentiment for {ticker} using Adanos pre-aggregated Reddit data.

Ticker: {ticker}
Social mentions (7 days): {stats['count']}
Sentiment score: {stats['avg_compound']} (range: -1.0 to +1.0)
Bullish: {stats['positive']} | Bearish: {stats['negative']} | Neutral: {stats['neutral']}
Momentum trend: {momentum}
Data confidence: {confidence}/10

Produce SentimentAnalysis with:
- reddit_mentions_7d: {stats['count']}
- reddit_sentiment: {sentiment_val:.4f}
- social_momentum: {momentum}
- confidence: {confidence}
- summary: 2-3 sentences citing the mention count, sentiment score, and momentum"""

    router = build_router()
    raw_dict, _ = await router.complete_structured(
        prompt=prompt,
        tool_name=_TOOL_NAME,
        tool_description=_TOOL_DESCRIPTION,
        output_schema=SentimentAnalysis,
        system=_SYSTEM_PROMPT,
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
    )

    raw_dict["ticker"] = ticker
    raw_dict["reddit_mentions_7d"] = stats["count"]
    raw_dict["reddit_sentiment"] = sentiment_val
    raw_dict["social_momentum"] = momentum
    raw_dict["confidence"] = confidence

    result = SentimentAnalysis.model_validate(raw_dict)
    logger.info(
        f"Sentiment Agent {ticker}: mentions={result.reddit_mentions_7d}, "
        f"sentiment={result.reddit_sentiment:.3f}, momentum={result.social_momentum}, "
        f"confidence={result.confidence}"
    )
    return result
