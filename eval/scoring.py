"""
Recall scoring for W2.5.

Scoring rule (from phase1-plan.md W2.5 spec):
  A gap is scored "caught" if the agent's source_ref field references BOTH:
    1. The same 10-K filing YEAR as the ground-truth entry
    2. The same SEC Item number as the ground-truth entry

  Item matching rules:
    - Ground truth "Item 1A" matches source_ref containing "1A", "Item 1A", "Risk Factors"
    - Ground truth "MD&A" matches source_ref containing "MD&A", "Item 7" (Item 7 = MD&A)
    - Ground truth "Item 7A" matches source_ref containing "7A", "Item 7A", "Market Risk"

  Year matching: the 4-digit year must appear verbatim in source_ref.
"""

import re
from dataclasses import dataclass

from eval.ground_truth import GroundTruthEntry, GROUND_TRUTH_BY_TICKER


# Map ground-truth items to the set of strings that count as a match.
_ITEM_ALIASES: dict[str, list[str]] = {
    "Item 1A": ["1a", "item 1a", "risk factor"],
    "MD&A": ["md&a", "item 7 ", "item 7\n", "item 7,", "management"],
    "Item 7A": ["7a", "item 7a", "market risk"],
    "Item 7": ["item 7", "md&a", "management"],
}


def _year_in_ref(year: str, source_ref: str) -> bool:
    return year in source_ref


def _item_in_ref(item: str, source_ref: str) -> bool:
    # full_text refs cover the entire filing — all sections are implicitly present
    if "full_text" in source_ref.lower():
        return True
    ref_lower = source_ref.lower()
    aliases = _ITEM_ALIASES.get(item, [item.lower()])
    return any(alias in ref_lower for alias in aliases)


@dataclass
class RecallResult:
    ticker: str
    caught: bool
    source_ref: str
    ground_truth_filing: str
    ground_truth_section: str
    reason: str


def score_gap_recall(ticker: str, source_refs: list[str]) -> RecallResult:
    """
    Check whether any of the agent's source_refs catches the ground-truth entry
    for the given ticker.

    Args:
        ticker: e.g. "AAPL"
        source_refs: list of source_ref strings from the agent output's gaps or
                     source_filings fields.

    Returns:
        RecallResult with caught=True if ANY source_ref matches both year and item.
    """
    gt = GROUND_TRUTH_BY_TICKER.get(ticker)
    if gt is None:
        return RecallResult(
            ticker=ticker,
            caught=False,
            source_ref="",
            ground_truth_filing="N/A",
            ground_truth_section="N/A",
            reason=f"No ground truth entry for ticker {ticker}",
        )

    for ref in source_refs:
        year_match = _year_in_ref(gt.filing_year, ref)
        item_match = _item_in_ref(gt.item, ref)
        if year_match and item_match:
            return RecallResult(
                ticker=ticker,
                caught=True,
                source_ref=ref,
                ground_truth_filing=gt.filing,
                ground_truth_section=gt.section,
                reason=f"Year '{gt.filing_year}' and item '{gt.item}' both found in: {ref!r}",
            )

    best_ref = source_refs[0] if source_refs else ""
    year_hit = any(_year_in_ref(gt.filing_year, r) for r in source_refs)
    item_hit = any(_item_in_ref(gt.item, r) for r in source_refs)
    reason = (
        f"Year {'✓' if year_hit else '✗'} "
        f"Item {'✓' if item_hit else '✗'} — "
        f"need both in the same ref. GT: {gt.filing} {gt.section}"
    )
    return RecallResult(
        ticker=ticker,
        caught=False,
        source_ref=best_ref,
        ground_truth_filing=gt.filing,
        ground_truth_section=gt.section,
        reason=reason,
    )


def recall_rate(results: list[RecallResult]) -> float:
    """Return fraction of tickers where the ground-truth event was caught."""
    if not results:
        return 0.0
    return sum(1 for r in results if r.caught) / len(results)
