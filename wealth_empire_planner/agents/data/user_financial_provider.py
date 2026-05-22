"""User financial data provider for local JSON-based financial tracking."""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_FINANCIALS_PATH = Path.home() / ".wealth_planner" / "financials.json"

_EMPTY_FINANCIALS: dict = {
    "income": {
        "monthly_gross": 0.0,
        "monthly_net": 0.0,
        "monthly_expenses": 0.0,
        "monthly_passive_income": 0.0,
        "monthly_tax_withholding": 0.0,
        "income_sources": [],
    },
    "debts": [],
    "assets": {
        "cash_savings": 0.0,
        "emergency_fund": 0.0,
        "retirement_accounts": 0.0,
        "taxable_investments": 0.0,
        "real_estate_equity": 0.0,
        "other_assets": 0.0,
    },
    "liabilities": {
        "mortgage_balance": 0.0,
        "student_loans": 0.0,
        "auto_loans": 0.0,
        "credit_cards": 0.0,
        "other_debt": 0.0,
    },
    "tax_info": {
        "filing_status": "married_filing_jointly",
        "state": "CA",
        "estimated_annual_income": 0.0,
    },
    "snapshots": [],
    "metadata": {
        "created": None,
        "last_updated": None,
    },
}


class UserFinancialProvider:
    """Manages local JSON-based user financial data."""

    @staticmethod
    def load_financials(path: str | None = None) -> dict:
        """Load user financial data from JSON file.

        Args:
            path: Path to financials file. Defaults to ~/.wealth_planner/financials.json.

        Returns:
            Financial data dict with income, debts, assets, liabilities sections.
        """
        filepath = Path(path) if path else DEFAULT_FINANCIALS_PATH
        if not filepath.exists():
            logger.info(
                "No financials file found at %s. "
                "Run 'init' command to create one.",
                filepath,
            )
            return _empty_copy()

        try:
            with open(filepath) as f:
                data = json.load(f)
            merged = _empty_copy()
            _deep_merge(merged, data)
            return merged
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to load financials from %s: %s", filepath, e)
            return _empty_copy()

    @staticmethod
    def save_financials(data: dict, path: str | None = None) -> None:
        """Save financial data to JSON file.

        Args:
            data: Financial data dict.
            path: Path to financials file.
        """
        filepath = Path(path) if path else DEFAULT_FINANCIALS_PATH
        filepath.parent.mkdir(parents=True, exist_ok=True)

        data.setdefault("metadata", {})
        data["metadata"]["last_updated"] = str(date.today())

        try:
            with open(filepath, "w") as f:
                json.dump(data, f, indent=2, default=str)
            logger.info("Financial data saved to %s", filepath)
        except OSError as e:
            logger.error("Failed to save financials to %s: %s", filepath, e)

    @staticmethod
    def get_income_data(path: str | None = None) -> dict:
        """Get monthly income, expenses, passive income, tax withholding.

        Returns:
            Dict with monthly_income, monthly_expenses, passive_income,
            tax_withholding, income_sources.
        """
        data = UserFinancialProvider.load_financials(path)
        income = data.get("income", {})
        return {
            "monthly_income": income.get("monthly_net", 0.0),
            "monthly_gross": income.get("monthly_gross", 0.0),
            "monthly_expenses": income.get("monthly_expenses", 0.0),
            "passive_income": income.get("monthly_passive_income", 0.0),
            "tax_withholding": income.get("monthly_tax_withholding", 0.0),
            "income_sources": income.get("income_sources", []),
        }

    @staticmethod
    def get_debt_data(path: str | None = None) -> list[dict]:
        """Get list of debts with balances, rates, minimum payments.

        Returns:
            List of debt dicts, each with name, balance, interest_rate,
            monthly_payment, debt_type, tax_deductible.
        """
        data = UserFinancialProvider.load_financials(path)
        return data.get("debts", [])

    @staticmethod
    def get_net_worth(path: str | None = None) -> dict:
        """Calculate net worth from assets and liabilities.

        Returns:
            Dict with total_assets, total_liabilities, net_worth, and breakdowns.
        """
        data = UserFinancialProvider.load_financials(path)
        assets = data.get("assets", {})
        liabilities = data.get("liabilities", {})

        total_assets = sum(
            v for v in assets.values() if isinstance(v, (int, float))
        )
        total_liabilities = sum(
            v for v in liabilities.values() if isinstance(v, (int, float))
        )

        return {
            "total_assets": total_assets,
            "total_liabilities": total_liabilities,
            "net_worth": total_assets - total_liabilities,
            "assets": assets,
            "liabilities": liabilities,
        }

    @staticmethod
    def get_tax_info(path: str | None = None) -> dict:
        """Get user's tax-related information.

        Returns:
            Dict with filing_status, state, estimated_annual_income.
        """
        data = UserFinancialProvider.load_financials(path)
        return data.get("tax_info", {
            "filing_status": "married_filing_jointly",
            "state": "CA",
            "estimated_annual_income": 0.0,
        })

    @staticmethod
    def update_monthly_snapshot(path: str | None = None) -> None:
        """Record current month's financial snapshot for tracking over time."""
        data = UserFinancialProvider.load_financials(path)
        net_worth_data = UserFinancialProvider.get_net_worth(path)
        income_data = UserFinancialProvider.get_income_data(path)

        snapshot = {
            "date": str(date.today()),
            "net_worth": net_worth_data["net_worth"],
            "total_assets": net_worth_data["total_assets"],
            "total_liabilities": net_worth_data["total_liabilities"],
            "monthly_income": income_data["monthly_income"],
            "monthly_expenses": income_data["monthly_expenses"],
            "passive_income": income_data["passive_income"],
            "savings": income_data["monthly_income"] - income_data["monthly_expenses"],
        }

        snapshots = data.get("snapshots", [])
        snapshots.append(snapshot)
        data["snapshots"] = snapshots

        UserFinancialProvider.save_financials(data, path)
        logger.info("Monthly snapshot recorded for %s", date.today())

    @staticmethod
    def initialize(path: str | None = None) -> None:
        """Initialize financial data file with empty structure.

        Creates the file with default empty values if it doesn't exist.
        """
        filepath = Path(path) if path else DEFAULT_FINANCIALS_PATH
        if filepath.exists():
            logger.info("Financial data file already exists at %s", filepath)
            return

        data = _empty_copy()
        data["metadata"]["created"] = str(date.today())
        UserFinancialProvider.save_financials(data, path)
        logger.info("Initialized financial data at %s", filepath)


def _empty_copy() -> dict:
    """Return a deep copy of the empty financials template."""
    return json.loads(json.dumps(_EMPTY_FINANCIALS))


def _deep_merge(base: dict, override: dict) -> None:
    """Recursively merge override into base dict."""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
