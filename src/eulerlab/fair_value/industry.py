"""Which industry a company is in, and which valuation model that industry gets (ADR-293).

Four sources name an industry, each in its own words, and none covers every
company (research 315): screener's older breadcrumb (two or more levels), its
newer one (narrower levels only), NSE's Nifty 500 list (20 broad names) and the
company's own name, which is what tells a bank from a lender inside NSE's
"Financial Services". `LABELS` turns every spelling into one industry.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Group = Literal["lender", "growth", "industrial", "cyclical", "regulated", "limited"]

GROUP_OF: dict[str, Group] = {
    "Banks": "lender",
    "Lenders": "lender",
    "Software and IT services": "growth",
    "Consumer goods": "growth",
    "Healthcare": "growth",
    "Automobiles": "industrial",
    "Capital goods": "industrial",
    "Consumer durables": "industrial",
    "Consumer services": "industrial",
    "Business services": "industrial",
    "Telecom": "industrial",
    "Transport": "industrial",
    "Metals and mining": "cyclical",
    "Oil, gas and coal": "cyclical",
    "Cement and building materials": "cyclical",
    "Chemicals": "cyclical",
    "Paper and wood": "cyclical",
    "Textiles": "cyclical",
    "Farm products": "cyclical",
    "Construction": "cyclical",
    "Power and utilities": "regulated",
    "Infrastructure": "regulated",
    "Insurance": "limited",
    "Property": "limited",
    "Capital markets": "limited",
    "Holding companies": "limited",
    "Diversified": "limited",
}

GROUP_WORDS: dict[Group, str] = {
    "lender": "Return on equity against its cost, on book value",
    "growth": "Profit growth over 15 to 20 years, fading slowly",
    "industrial": "Profit growth over 12 years, fading faster",
    "cyclical": "Profit at a mid-cycle margin, not only this year's",
    "regulated": "Steady return on the equity invested",
    "limited": "Own history and similar companies only",
}

WHY_LIMITED: dict[str, str] = {
    "Insurance": "An insurer is worth its embedded value, which we do not hold.",
    "Property": "A developer is worth its projects and land, which we do not hold.",
    "Holding companies": "A holding company is worth the stakes it owns, which we do not hold.",
    "Capital markets": "Profits here follow market activity, so a long forecast would mislead.",
    "Diversified": "Its businesses differ too much for one industry model.",
}

_SPELLINGS: dict[str, tuple[str, ...]] = {
    # Narrow names first: they settle what a broad "Finance" leaves open.
    "Holding companies": ("Investment Company", "Holding Company"),
    "Banks": ("Banks",),
    "Lenders": (
        "Non Banking Financial Company (NBFC)", "Housing Finance Company", "Microfinance Institutions",
        "Financial Institution", "Other Financial Services", "Finance",
    ),
    "Insurance": ("Insurance",),
    "Capital markets": ("Capital Markets", "Financial Technology (Fintech)"),
    "Software and IT services": ("IT - Software", "IT - Services", "Information Technology"),
    "Consumer goods": (
        "Food Products", "Beverages", "Household Products", "Personal Products", "Diversified FMCG",
        "Cigarettes & Tobacco Products", "Fast Moving Consumer Goods",
    ),
    "Healthcare": (
        "Pharmaceuticals & Biotechnology", "Healthcare Services", "Healthcare Equipment & Supplies",
        "Healthcare",
    ),
    "Automobiles": ("Automobile and Auto Components", "Auto Components", "Automobiles"),
    "Capital goods": (
        "Capital Goods", "Industrial Products", "Industrial Manufacturing", "Electrical Equipment",
        "Aerospace & Defense", "Agricultural, Commercial & Construction Vehicles", "IT - Hardware",
        "Telecom - Equipment & Accessories",
    ),
    "Consumer durables": ("Consumer Durables",),
    "Consumer services": (
        "Consumer Services", "Leisure Services", "Retailing", "Other Consumer Services", "Entertainment",
        "Media", "Printing & Publication", "Media, Entertainment & Publication",
        "Media Entertainment & Publication",
    ),
    "Business services": ("Commercial Services & Supplies", "Engineering Services", "Services"),
    "Telecom": ("Telecom - Services", "Telecommunication"),
    "Transport": ("Transport Services",),
    "Metals and mining": (
        "Metals & Mining", "Ferrous Metals", "Non - Ferrous Metals", "Diversified Metals",
        "Minerals & Mining", "Metals & Minerals Trading",
    ),
    "Oil, gas and coal": (
        "Oil, Gas & Consumable Fuels", "Oil Gas & Consumable Fuels", "Oil", "Gas", "Petroleum Products",
        "Consumable Fuels",
    ),
    "Cement and building materials": (
        "Construction Materials", "Cement & Cement Products", "Other Construction Materials",
    ),
    "Chemicals": ("Chemicals", "Chemicals & Petrochemicals", "Fertilizers & Agrochemicals"),
    "Paper and wood": ("Forest Materials", "Paper, Forest & Jute Products"),
    "Textiles": ("Textiles", "Textiles & Apparels"),
    "Farm products": ("Agricultural Food & other Products",),
    "Construction": ("Construction",),
    "Power and utilities": ("Power", "Other Utilities", "Utilities"),
    "Infrastructure": ("Transport Infrastructure",),
    "Property": ("Realty",),
    "Diversified": ("Diversified",),
}  # fmt: skip

LABELS = {label.lower(): industry for industry, labels in _SPELLINGS.items() for label in labels}
_HOLDING = {label.lower() for label in _SPELLINGS["Holding companies"]}


@dataclass(frozen=True)
class Industry:
    name: str
    """One of `GROUP_OF`, or "" when no source names one."""
    source: str

    @property
    def group(self) -> Group:
        return GROUP_OF.get(self.name, "limited")


def _financial(name: str) -> str:
    """NSE's list says only "Financial Services"; the company's name says which kind."""
    words = name.lower().replace(".", " ").split()
    if "holdings" in words or "holding" in words:
        return "Holding companies"
    if "insurance" in words or "assurance" in words:
        return "Insurance"
    if "bank" in words:
        return "Banks"
    if {"finance", "financiers", "housing", "homes", "fincorp"} & set(words):
        return "Lenders"
    return "Capital markets"


def resolve(name: str, screener: Sequence[str], nse: str = "") -> Industry:
    """The industry from screener's labels (any order), else NSE's list, else none."""
    held = [label.strip().lower() for label in screener if label.strip()]
    if any(label in _HOLDING for label in held):
        return Industry("Holding companies", "screener")
    # The last level a source gives is the narrowest it is sure of.
    found = [LABELS[label] for label in held if label in LABELS]
    if found:
        return Industry(found[-1], "screener")
    if nse.strip().lower() == "financial services":
        return Industry(_financial(name), "NSE list and the company's name")
    if nse.strip().lower() in LABELS:
        return Industry(LABELS[nse.strip().lower()], "NSE list")
    return Industry("", "none")
