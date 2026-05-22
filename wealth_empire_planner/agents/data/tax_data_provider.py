"""Tax data provider with real federal brackets, contribution limits, and rates."""

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Directory containing tax table YAML files
TAX_TABLES_DIR = Path(__file__).parent.parent.parent / "data" / "tax_tables"


def _load_tax_year(year: int) -> dict:
    """Load tax table data for a given year."""
    path = TAX_TABLES_DIR / f"{year}.yaml"
    if not path.exists():
        logger.warning("No tax table found for year %d at %s", year, path)
        return {}
    try:
        with open(path) as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        logger.error("Failed to load tax table for %d: %s", year, e)
        return {}


class TaxDataProvider:
    """Provides real tax bracket, contribution limit, and capital gains data."""

    @staticmethod
    def get_federal_brackets(year: int = 2025, filing_status: str = "married_filing_jointly") -> list[dict]:
        """Get federal income tax brackets for a given year and filing status.

        Args:
            year: Tax year (2025 or 2026).
            filing_status: One of 'single', 'married_filing_jointly',
                'married_filing_separately', 'head_of_household'.

        Returns:
            List of dicts with 'min', 'max', and 'rate' keys, sorted by min income.
        """
        data = _load_tax_year(year)
        brackets_section = data.get("federal_brackets", {})
        brackets = brackets_section.get(filing_status)
        if brackets is None:
            logger.warning(
                "No brackets found for %s in year %d. "
                "Available statuses: %s",
                filing_status, year, list(brackets_section.keys()),
            )
            # Fallback to single if available
            brackets = brackets_section.get("single", [])
        return brackets

    @staticmethod
    def get_contribution_limits(year: int = 2025) -> dict:
        """Get retirement and tax-advantaged account contribution limits.

        Args:
            year: Tax year.

        Returns:
            Dict with keys like '401k', '401k_catch_up', 'ira', 'roth_ira',
            'hsa_individual', 'hsa_family', etc.
        """
        data = _load_tax_year(year)
        limits = data.get("contribution_limits", {})
        if not limits:
            # Hardcoded fallback for 2025
            logger.warning("Using fallback contribution limits for year %d", year)
            return {
                "401k": 23500,
                "401k_catch_up_50_plus": 7500,
                "401k_catch_up_60_63": 11250,
                "401k_total_employer": 70000,
                "ira": 7000,
                "ira_catch_up_50_plus": 1000,
                "roth_ira": 7000,
                "hsa_individual": 4300,
                "hsa_family": 8550,
                "hsa_catch_up_55_plus": 1000,
                "529_annual_gift_exclusion": 18000,
            }
        return limits

    @staticmethod
    def get_capital_gains_rates(income: float, filing_status: str = "married_filing_jointly", year: int = 2025) -> dict:
        """Get capital gains tax rates based on income level.

        Args:
            income: Taxable income for determining rate bracket.
            filing_status: Filing status for bracket thresholds.
            year: Tax year.

        Returns:
            Dict with 'short_term_rate', 'long_term_rate', 'niit_applies',
            'niit_rate', 'effective_long_term', 'effective_short_term'.
        """
        data = _load_tax_year(year)
        cg_data = data.get("capital_gains", {})
        lt_brackets = cg_data.get("long_term", {}).get(filing_status, [])
        niit_thresholds = cg_data.get("niit_thresholds", {})
        niit_rate = cg_data.get("niit_rate", 0.038)

        # Determine long-term rate
        long_term_rate = 0.20  # default to max
        for bracket in lt_brackets:
            if income <= bracket.get("max", float("inf")):
                long_term_rate = bracket["rate"]
                break

        # Short-term = ordinary income rate
        brackets = TaxDataProvider.get_federal_brackets(year, filing_status)
        short_term_rate = 0.37  # default to max
        for bracket in brackets:
            if income <= bracket.get("max", float("inf")):
                short_term_rate = bracket["rate"]
                break

        # NIIT check
        niit_threshold = niit_thresholds.get(filing_status, 250000)
        niit_applies = income > niit_threshold

        effective_lt = long_term_rate + (niit_rate if niit_applies else 0)
        effective_st = short_term_rate + (niit_rate if niit_applies else 0)

        return {
            "short_term_rate": short_term_rate,
            "long_term_rate": long_term_rate,
            "niit_applies": niit_applies,
            "niit_rate": niit_rate,
            "effective_long_term": round(effective_lt, 4),
            "effective_short_term": round(effective_st, 4),
        }

    @staticmethod
    def get_state_tax_rate(state: str) -> float:
        """Get top marginal state income tax rate.

        Args:
            state: Two-letter state abbreviation.

        Returns:
            Top marginal rate as a decimal (e.g. 0.133 for California).
        """
        # State tax rates (top marginal, as of 2025)
        state_rates: dict[str, float] = {
            "CA": 0.133, "HI": 0.11, "NJ": 0.1075, "OR": 0.099,
            "MN": 0.0985, "NY": 0.109, "VT": 0.0875, "IA": 0.06,
            "DC": 0.1075, "WI": 0.0765, "ME": 0.0715, "SC": 0.065,
            "CT": 0.0699, "MT": 0.0675, "NE": 0.0664, "DE": 0.066,
            "MA": 0.09, "ID": 0.058, "WV": 0.0512, "AR": 0.044,
            "CO": 0.044, "IL": 0.0495, "GA": 0.055, "KY": 0.04,
            "MD": 0.0575, "VA": 0.0575, "LA": 0.0425, "NC": 0.045,
            "OK": 0.0475, "MS": 0.05, "AL": 0.05, "MO": 0.048,
            "KS": 0.057, "MI": 0.0425, "RI": 0.0599, "NM": 0.059,
            "IN": 0.0305, "OH": 0.0399, "PA": 0.0307, "ND": 0.0225,
            "UT": 0.0465, "AZ": 0.025, "NH": 0.0, "TN": 0.0,
            "TX": 0.0, "FL": 0.0, "NV": 0.0, "WA": 0.0,
            "WY": 0.0, "SD": 0.0, "AK": 0.0,
        }
        rate = state_rates.get(state.upper())
        if rate is None:
            logger.warning("Unknown state '%s', returning 0.05 default", state)
            return 0.05
        return rate

    @staticmethod
    def get_niit_threshold(filing_status: str = "married_filing_jointly") -> float:
        """Get Net Investment Income Tax threshold.

        Args:
            filing_status: Tax filing status.

        Returns:
            MAGI threshold above which NIIT (3.8%) applies.
        """
        thresholds = {
            "single": 200000,
            "married_filing_jointly": 250000,
            "married_filing_separately": 125000,
            "head_of_household": 200000,
        }
        return float(thresholds.get(filing_status, 250000))

    @staticmethod
    def get_loss_deduction_cap(year: int = 2025) -> float:
        """Get the capital loss deduction cap against ordinary income.

        Args:
            year: Tax year.

        Returns:
            Maximum deductible capital loss against ordinary income.
        """
        data = _load_tax_year(year)
        return float(data.get("capital_gains", {}).get("loss_deduction_cap", 3000))

    @staticmethod
    def get_section_121_exclusion(filing_status: str = "married_filing_jointly") -> float:
        """Get Section 121 home sale exclusion amount.

        Args:
            filing_status: Tax filing status.

        Returns:
            Maximum excludable gain on primary residence sale.
        """
        if filing_status == "married_filing_jointly":
            return 500000.0
        return 250000.0
