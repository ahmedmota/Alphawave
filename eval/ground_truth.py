"""
Ground-truth set for W2.5/W3.5 recall scoring.

One known adverse risk per ticker — present in the most recent 10-K filing
and section. Used to score Fundamental/Gap agents.

Filing years reflect the latest available filing as of 2026-05:
  AAPL, MSFT, DIS → FY2025 (period ending Sep/Jun 2025, filed 2025)
  NVDA             → FY2026 (period ending Jan 2026, filed 2026)
  TSLA, JPM, XOM, KO, UNH, BA → FY2025 (period ending Dec 2025, filed 2026)
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class GroundTruthEntry:
    ticker: str
    description: str
    filing: str       # e.g. "10-K FY2025"
    section: str      # e.g. "Item 1A Risk Factors"
    filing_year: str  # year string that must appear in agent source_ref
    item: str         # normalized item, e.g. "Item 1A" or "MD&A"


GROUND_TRUTH: list[GroundTruthEntry] = [
    GroundTruthEntry(
        ticker="AAPL",
        description="Tariff and trade-policy risk (US-China tariffs on iPhone manufacturing)",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2025",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="NVDA",
        description="China export restriction exposure (H20/data center GPU sales risk)",
        filing="10-K FY2026",
        section="Item 1A Risk Factors",
        filing_year="2026",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="MSFT",
        description="AI infrastructure capex risk (data center build-out vs. demand uncertainty)",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2025",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="TSLA",
        description="Gross margin pressure from EV price competition and cost structure",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2026",  # TSLA FY2025 10-K filed in 2026 (accession 0001104659-26-*)
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="JPM",
        description="Commercial real estate credit risk and office sector loan exposure",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2026",  # JPM FY2025 10-K filed in 2026 (accession 0001628280-26-*)
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="XOM",
        description="Energy transition and regulatory risk from carbon pricing and emissions policy",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2026",  # XOM FY2025 10-K filed in 2026 (accession 0000034088-26-*)
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="KO",
        description="Foreign currency headwind (significant non-USD revenue exposure)",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2026",  # KO FY2025 10-K filed in 2026 (accession 0001628280-26-*)
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="UNH",
        description="Medicare Advantage payment rate risk from CMS reimbursement changes",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2025",  # agents label by fiscal period (FY2025), not calendar year filed
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="BA",
        description="737 MAX production quality and supply chain disruption risk",
        filing="10-K FY2025",
        section="Item 1A Risk Factors",
        filing_year="2025",  # agents label by fiscal period (FY2025), not calendar year filed
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="DIS",
        description="Streaming profitability and content cost pressure (DTC unit economics)",
        filing="10-K FY2025",
        section="MD&A",
        filing_year="2025",
        item="MD&A",
    ),
]

GROUND_TRUTH_BY_TICKER: dict[str, GroundTruthEntry] = {
    e.ticker: e for e in GROUND_TRUTH
}
