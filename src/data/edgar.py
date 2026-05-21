import asyncio
import os

from loguru import logger

# Roughly 175k tokens — safely under Sonnet 4.6's 200k context window
_MAX_CHARS = 700_000


def _edgar_identity() -> str:
    return os.getenv("EDGAR_IDENTITY", "AI Quant Research Terminal research@aiterm.com")


def _download_sync(ticker: str, form: str) -> str:
    from edgar import Company, set_identity

    set_identity(_edgar_identity())
    company = Company(ticker.upper())
    filings = company.get_filings(form=form)

    if not filings or len(filings) == 0:
        raise ValueError(f"No {form} filings found for {ticker}")

    latest = filings[0]

    # markdown() is cleaner than text() for LLM consumption
    for method, fn in [("markdown", lambda f: f.markdown()), ("text", lambda f: f.text())]:
        try:
            content = fn(latest)
            if content and len(content) > 1000:
                if len(content) > _MAX_CHARS:
                    logger.warning(
                        f"{ticker} {form} truncated {len(content):,} → {_MAX_CHARS:,} chars"
                    )
                    content = content[:_MAX_CHARS]
                logger.info(f"{ticker} {form} downloaded via {method}: {len(content):,} chars")
                return content
        except Exception as exc:
            logger.debug(f"{ticker} {form} {method}() failed: {exc}")

    raise ValueError(f"Could not extract text from {form} for {ticker}")


async def download_filing(ticker: str, form: str = "10-K") -> str:
    """Download the latest SEC filing as text (runs in thread pool to avoid blocking)."""
    return await asyncio.to_thread(_download_sync, ticker, form)
