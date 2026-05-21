import asyncio
import os

from loguru import logger

# Hard cap for full-text fallback (~50K tokens, safe for Sonnet 4.6 200K context)
_FALLBACK_MAX_CHARS = 200_000

# Sections that contain the 5 gap-analysis risk categories
_KEY_SECTION_KEYS = [
    ("part_i_item_1a", "Item 1A Risk Factors"),
    ("part_i_item_3",  "Item 3 Legal Proceedings"),
    ("part_ii_item_7", "Item 7 MD&A"),
    ("part_ii_item_7a","Item 7A Market Risk"),
]


def _edgar_identity() -> str:
    return os.getenv("EDGAR_IDENTITY", "AI Quant Research Terminal research@aiterm.com")


def _extract_sections(tenk) -> str | None:
    """
    Pull the 4 gap-analysis-relevant sections from a TenK object.
    Returns concatenated text, or None if section extraction yields < 5K chars.
    """
    try:
        sections = tenk.sections
        parts: list[str] = []
        for key, label in _KEY_SECTION_KEYS:
            sec = sections.get(key)
            if sec:
                text = sec.text()
                if text and len(text) > 500:
                    parts.append(f"=== {label} ===\n{text}")
        combined = "\n\n".join(parts)
        return combined if len(combined) > 5_000 else None
    except Exception as exc:
        logger.debug(f"Section extraction failed: {exc}")
        return None


def _download_sync(ticker: str, form: str) -> str:
    from edgar import Company, set_identity

    set_identity(_edgar_identity())
    company = Company(ticker.upper())
    filings = company.get_filings(form=form)

    if not filings or len(filings) == 0:
        raise ValueError(f"No {form} filings found for {ticker}")

    latest = filings[0]

    # Try structured section extraction first — much smaller context, faster LLM call
    try:
        tenk = latest.obj()
        sections_text = _extract_sections(tenk)
        if sections_text:
            logger.info(
                f"{ticker} {form} extracted {len(sections_text):,} chars "
                f"from key sections (~{len(sections_text)//4:,} tokens)"
            )
            return sections_text
    except Exception as exc:
        logger.debug(f"{ticker} {form} obj() failed, falling back to full text: {exc}")

    # Fallback: full filing text, capped at _FALLBACK_MAX_CHARS
    for method, fn in [("markdown", lambda f: f.markdown()), ("text", lambda f: f.text())]:
        try:
            content = fn(latest)
            if content and len(content) > 1000:
                if len(content) > _FALLBACK_MAX_CHARS:
                    logger.warning(
                        f"{ticker} {form} full-text fallback truncated "
                        f"{len(content):,} → {_FALLBACK_MAX_CHARS:,} chars"
                    )
                    content = content[:_FALLBACK_MAX_CHARS]
                logger.info(
                    f"{ticker} {form} full-text fallback via {method}: {len(content):,} chars"
                )
                return content
        except Exception as exc:
            logger.debug(f"{ticker} {form} {method}() failed: {exc}")

    raise ValueError(f"Could not extract text from {form} for {ticker}")


def _download_sections_sync(ticker: str, form: str) -> list[tuple[str, str, str]]:
    """
    Returns list of (label, text, accession_no) for each extracted section.
    Falls back to a single ("full_text", text, accession_no) tuple if sections unavailable.
    """
    from edgar import Company, set_identity

    set_identity(_edgar_identity())
    company = Company(ticker.upper())
    filings = company.get_filings(form=form)

    if not filings or len(filings) == 0:
        raise ValueError(f"No {form} filings found for {ticker}")

    latest = filings[0]
    accession_no = getattr(latest, "accession_no", "") or getattr(latest, "accession_number", "unknown")
    # Extract 4-digit filing year from accession number (format XXXXXXXXXX-YY-NNNNNN)
    _parts = accession_no.split("-")
    _filed_year = ("20" + _parts[1]) if len(_parts) >= 2 and _parts[1].isdigit() else ""

    try:
        tenk = latest.obj()
        sections = tenk.sections
        parts: list[tuple[str, str, str]] = []
        for key, label in _KEY_SECTION_KEYS:
            sec = sections.get(key)
            if sec:
                text = sec.text()
                if text and len(text) > 500:
                    parts.append((label, text, accession_no))
        if parts:
            total = sum(len(t) for _, t, _ in parts)
            logger.info(
                f"{ticker} {form} extracted {len(parts)} sections, "
                f"{total:,} chars total from key sections"
            )
            return parts
    except Exception as exc:
        logger.debug(f"{ticker} {form} section extraction failed: {exc}")

    # Fallback: full text as single section
    for method, fn in [("markdown", lambda f: f.markdown()), ("text", lambda f: f.text())]:
        try:
            content = fn(latest)
            if content and len(content) > 1000:
                if len(content) > _FALLBACK_MAX_CHARS:
                    content = content[:_FALLBACK_MAX_CHARS]
                fallback_label = f"full_text_{_filed_year}" if _filed_year else "full_text"
                return [(fallback_label, content, accession_no)]
        except Exception as exc:
            logger.debug(f"{ticker} {form} {method}() failed: {exc}")

    raise ValueError(f"Could not extract text from {form} for {ticker}")


async def download_filing(ticker: str, form: str = "10-K") -> str:
    """Download and extract the latest SEC filing (runs in thread pool)."""
    return await asyncio.to_thread(_download_sync, ticker, form)


async def download_sections(ticker: str, form: str = "10-K") -> list[tuple[str, str, str]]:
    """Download filing and return (label, text, accession_no) per section."""
    return await asyncio.to_thread(_download_sections_sync, ticker, form)
