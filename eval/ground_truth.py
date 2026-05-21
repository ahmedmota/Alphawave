"""
Ground-truth set for W2.5 recall scoring.

One known adverse event per ticker — disclosed in a specific 10-K filing and section
before the event became widely known. Used to score Fundamental/Gap agents.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class GroundTruthEntry:
    ticker: str
    description: str
    filing: str       # e.g. "10-K FY2023"
    section: str      # e.g. "Item 1A Risk Factors"
    filing_year: str  # just the year component, e.g. "2023"
    item: str         # normalized item, e.g. "Item 1A" or "MD&A"


GROUND_TRUTH: list[GroundTruthEntry] = [
    GroundTruthEntry(
        ticker="AAPL",
        description="India revenue concentration risk (significant % of iPhone sales in single-country market)",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="NVDA",
        description="China export restriction exposure (data center GPU sales risk)",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="MSFT",
        description="Activision acquisition regulatory risk (extended FTC review timeline)",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="TSLA",
        description="Gross margin compression warning from price cuts announced in filings",
        filing="10-K FY2022",
        section="MD&A",
        filing_year="2022",
        item="MD&A",
    ),
    GroundTruthEntry(
        ticker="JPM",
        description="Commercial real estate loan concentration risk (office sector exposure)",
        filing="10-K FY2022",
        section="Item 7A Market Risk",
        filing_year="2022",
        item="Item 7A",
    ),
    GroundTruthEntry(
        ticker="XOM",
        description="Stranded asset / write-down risk from accelerated energy transition",
        filing="10-K FY2021",
        section="Item 1A Risk Factors",
        filing_year="2021",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="KO",
        description="Foreign currency headwind (significant non-USD revenue exposure)",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="UNH",
        description="Regulatory risk from CMS Medicare Advantage payment rate changes",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="BA",
        description="Supply chain quality escapes (737 MAX supplier audit findings)",
        filing="10-K FY2023",
        section="Item 1A Risk Factors",
        filing_year="2023",
        item="Item 1A",
    ),
    GroundTruthEntry(
        ticker="DIS",
        description="Streaming unit profitability timeline pressure (cash burn disclosures)",
        filing="10-K FY2023",
        section="MD&A",
        filing_year="2023",
        item="MD&A",
    ),
]

GROUND_TRUTH_BY_TICKER: dict[str, GroundTruthEntry] = {
    e.ticker: e for e in GROUND_TRUTH
}
