"""Entry point for the Wealth Empire Planner."""

import asyncio
import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from agents.core.config import Config
from agents.core.phase import FirePhase
from agents.core.stage import Stage
from agents.orchestrator import Orchestrator
from agents.data.context_builder import build_real_context
from agents.data.portfolio_provider import PortfolioProvider
from agents.data.user_financial_provider import UserFinancialProvider
from agents.data.market_data_provider import MarketDataProvider

console = Console()
DEFAULT_CONFIG = Path(__file__).parent / "config" / "default_config.yaml"


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def load_config(config_path: str | None) -> Config:
    path = Path(config_path) if config_path else DEFAULT_CONFIG
    if path.exists():
        console.print(f"Loading config from {path}", style="dim")
        return Config.from_yaml(path)
    console.print("Using default configuration", style="dim")
    return Config()


def create_orchestrator(config_path: str | None) -> Orchestrator:
    config = load_config(config_path)
    return Orchestrator(config)


@click.group()
@click.option("--config", "-c", "config_path", default=None, help="Path to config file")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
@click.pass_context
def cli(ctx: click.Context, config_path: str | None, verbose: bool) -> None:
    """Wealth Empire Planner - AI-powered investment agent system."""
    setup_logging(verbose)
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path


@cli.command()
@click.pass_context
def init(ctx: click.Context) -> None:
    """Initialize user data files at ~/.wealth_planner/."""
    data_dir = Path.home() / ".wealth_planner"

    console.print(Panel(
        "Initializing Wealth Empire Planner data files",
        title="Setup",
        border_style="green",
    ))

    # Initialize financials
    UserFinancialProvider.initialize()
    console.print(f"  [green]Created[/green] {data_dir / 'financials.json'}")

    # Initialize portfolio
    portfolio_path = data_dir / "portfolio.json"
    if not portfolio_path.exists():
        PortfolioProvider.save_portfolio({"holdings": {}, "metadata": {}})
        console.print(f"  [green]Created[/green] {portfolio_path}")
    else:
        console.print(f"  [yellow]Exists[/yellow]  {portfolio_path}")

    console.print("\n[bold]Next steps:[/bold]")
    console.print("  1. Edit ~/.wealth_planner/financials.json with your income, expenses, debts")
    console.print("  2. Add holdings: python3 main.py add-holding AAPL 100 150.00")
    console.print("  3. Run analysis: python3 main.py analyze")


@cli.command()
@click.pass_context
def sync(ctx: click.Context) -> None:
    """Fetch latest market data and show a summary."""
    console.print(Panel("Syncing market data...", title="Market Sync", border_style="cyan"))

    config = load_config(ctx.obj["config_path"])
    tickers = list(config.stock_config.index_funds) + list(config.stock_config.growth_targets)

    # Stock prices
    prices = MarketDataProvider.get_stock_prices(tickers)
    if prices:
        table = Table(title="Current Prices", border_style="green")
        table.add_column("Ticker", style="cyan")
        table.add_column("Price", style="white", justify="right")
        for ticker, price in sorted(prices.items()):
            table.add_row(ticker, f"${price:,.2f}")
        console.print(table)
    else:
        console.print("[yellow]Could not fetch stock prices. Is yfinance installed?[/yellow]")

    # Market indicators
    indicators = MarketDataProvider.get_market_indicators()
    if indicators:
        table = Table(title="Market Indicators", border_style="blue")
        table.add_column("Indicator", style="cyan")
        table.add_column("Value", style="white", justify="right")
        table.add_column("Change", justify="right")
        for name, info in indicators.items():
            change = info.get("change_pct", 0)
            style = "green" if change >= 0 else "red"
            table.add_row(name, f"{info['value']:.2f}", f"[{style}]{change:+.2f}%[/{style}]")
        console.print(table)

    # Sector performance
    sectors = MarketDataProvider.get_sector_performance()
    if sectors:
        table = Table(title="Sector Performance", border_style="magenta")
        table.add_column("Sector", style="cyan")
        table.add_column("1D", justify="right")
        table.add_column("1M", justify="right")
        table.add_column("YTD", justify="right")
        for name, info in sorted(sectors.items(), key=lambda x: x[1].get("change_pct_1mo", 0), reverse=True):
            d1 = info.get("change_pct_1d", 0)
            m1 = info.get("change_pct_1mo", 0)
            ytd = info.get("change_pct_ytd", 0)
            table.add_row(
                name,
                f"[{'green' if d1 >= 0 else 'red'}]{d1:+.2f}%[/]",
                f"[{'green' if m1 >= 0 else 'red'}]{m1:+.2f}%[/]",
                f"[{'green' if ytd >= 0 else 'red'}]{ytd:+.2f}%[/]",
            )
        console.print(table)

    # Portfolio summary
    summary = PortfolioProvider.get_portfolio_summary()
    if summary.get("holdings_count", 0) > 0:
        console.print(f"\n[bold]Portfolio:[/bold] ${summary['total_value']:,.2f} "
                      f"(gain: [{'green' if summary['total_gain'] >= 0 else 'red'}]"
                      f"${summary['total_gain']:,.2f} / {summary['total_gain_pct']:+.2f}%[/])")


@cli.command("add-holding")
@click.argument("ticker")
@click.argument("shares", type=float)
@click.argument("cost", type=float)
@click.option("--account", "-a", default="taxable", help="Account type (taxable, ira, roth, 401k)")
def add_holding(ticker: str, shares: float, cost: float, account: str) -> None:
    """Add a stock holding to your portfolio."""
    PortfolioProvider.add_holding(ticker, shares, cost, account)
    console.print(f"[green]Added {shares} shares of {ticker.upper()} at ${cost:.2f} ({account})[/green]")


@cli.command("remove-holding")
@click.argument("ticker")
@click.argument("shares", type=float)
def remove_holding(ticker: str, shares: float) -> None:
    """Remove shares from a holding."""
    PortfolioProvider.remove_holding(ticker, shares)
    console.print(f"[green]Removed {shares} shares of {ticker.upper()}[/green]")


@cli.command()
@click.option("--phase", "-p", type=click.Choice(["lean", "fat", "ultimate"]), default=None)
@click.pass_context
def analyze(ctx: click.Context, phase: str | None) -> None:
    """Run a full analysis cycle across all agents."""
    orchestrator = create_orchestrator(ctx.obj["config_path"])
    if phase:
        phase_map = {"lean": FirePhase.LEAN, "fat": FirePhase.FAT, "ultimate": FirePhase.ULTIMATE}
        orchestrator.transition_phase(phase_map[phase])

    console.print(Panel(
        f"Running analysis for [bold]{orchestrator.current_phase.value.upper()}[/bold] phase",
        title="Wealth Empire Planner",
        border_style="green",
    ))

    context = asyncio.run(build_real_context(orchestrator.config))

    # Show data source warnings
    for warning in context.get("_warnings", []):
        console.print(f"  [yellow]Warning: {warning}[/yellow]")

    result = asyncio.run(orchestrator.run_analysis(context))

    # Display alerts
    if result.alerts:
        alert_table = Table(title="Alerts", border_style="red")
        alert_table.add_column("Alert", style="red")
        for alert in result.alerts:
            alert_table.add_row(alert)
        console.print(alert_table)

    # Display recommendations
    if result.recommendations:
        rec_table = Table(title="Recommendations", border_style="green")
        rec_table.add_column("Recommendation", style="green")
        for rec in result.recommendations:
            rec_table.add_row(rec)
        console.print(rec_table)

    console.print(f"\nTotal alerts: {len(result.alerts)}, "
                  f"Total recommendations: {len(result.recommendations)}")


@cli.command()
@click.pass_context
def report(ctx: click.Context) -> None:
    """Generate a summary report."""
    orchestrator = create_orchestrator(ctx.obj["config_path"])
    context = asyncio.run(build_real_context(orchestrator.config))
    asyncio.run(orchestrator.run_analysis(context))
    console.print(orchestrator.get_report())


@cli.command()
@click.pass_context
def dashboard(ctx: click.Context) -> None:
    """Show the current dashboard."""
    orchestrator = create_orchestrator(ctx.obj["config_path"])

    dash = orchestrator.get_dashboard()
    table = Table(title="Wealth Empire Dashboard", border_style="blue")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("Current Phase", dash["current_phase"].upper().replace("_", " "))
    table.add_row("Current Stage", dash["current_stage"].upper())
    table.add_row("Risk Level", dash["phase_risk_level"])
    table.add_row("Income Target", f"${dash['income_target']:,.0f}")
    table.add_row("Cost Target", f"${dash['cost_target']:,.0f}")
    table.add_row("Investable Income", f"${dash['investable_income']:,.0f}")
    table.add_row("Savings Rate", f"{dash['savings_rate']:.1f}%")
    table.add_row("Wealth Target", f"${dash['wealth_target']:,.0f}")
    table.add_row("Phase Description", dash["phase_description"])

    # Add live portfolio data
    summary = PortfolioProvider.get_portfolio_summary()
    if summary.get("holdings_count", 0) > 0:
        table.add_row("Portfolio Value", f"${summary['total_value']:,.2f}")
        gain_style = "green" if summary["total_gain"] >= 0 else "red"
        table.add_row("Portfolio Gain", f"[{gain_style}]${summary['total_gain']:,.2f} ({summary['total_gain_pct']:+.1f}%)[/]")
        table.add_row("Holdings Count", str(summary["holdings_count"]))

    console.print(table)


@cli.command()
@click.argument("phase", type=click.Choice(["lean", "fat", "ultimate"]))
@click.pass_context
def plan(ctx: click.Context, phase: str) -> None:
    """Show the action plan for a specific FIRE phase."""
    phase_map = {"lean": FirePhase.LEAN, "fat": FirePhase.FAT, "ultimate": FirePhase.ULTIMATE}
    target_phase = phase_map[phase]

    orchestrator = create_orchestrator(ctx.obj["config_path"])
    orchestrator.transition_phase(target_phase)

    context = asyncio.run(build_real_context(orchestrator.config))
    result = asyncio.run(orchestrator.run_analysis(context))

    console.print(Panel(
        f"Action Plan: [bold]{target_phase.value.upper().replace('_', ' ')}[/bold]\n"
        f"{target_phase.config.description}",
        title="FIRE Plan",
        border_style="blue",
    ))

    # Show plan recommendations (the first ones are the plan actions)
    for rec in result.recommendations:
        if rec.startswith("==="):
            console.print(f"\n[bold yellow]{rec}[/bold yellow]")
        elif rec.startswith(("1.", "2.", "3.", "4.", "5.", "6.")):
            console.print(f"  [bold]{rec}[/bold]")
        else:
            console.print(f"    {rec}")


@cli.command()
@click.argument("asset", type=click.Choice(["stocks", "real_estate", "preipo", "all"]))
@click.pass_context
def track(ctx: click.Context, asset: str) -> None:
    """Track specific asset classes."""
    orchestrator = create_orchestrator(ctx.obj["config_path"])

    console.print(Panel(
        f"Tracking: [bold]{asset.upper()}[/bold]",
        title="Asset Tracker",
        border_style="cyan",
    ))

    context = asyncio.run(build_real_context(orchestrator.config))
    result = asyncio.run(orchestrator.run_analysis(context))

    # Filter relevant recommendations
    keyword_map = {
        "stocks": ["stock", "SPY", "QQQ", "growth", "DCA", "index", "NVDA", "GOOGL", "MSFT", "AMZN",
                    "golden cross", "death cross", "moving average"],
        "real_estate": ["property", "home", "house", "mortgage", "LLC", "real estate", "refinance",
                        "cap rate", "rent"],
        "preipo": ["pre-IPO", "IPO", "pre-ipo", "startup", "venture"],
        "all": [],
    }

    keywords = keyword_map.get(asset, [])
    if keywords:
        filtered_recs = [
            r for r in result.recommendations
            if any(kw.lower() in r.lower() for kw in keywords)
        ]
        filtered_alerts = [
            a for a in result.alerts
            if any(kw.lower() in a.lower() for kw in keywords)
        ]
    else:
        filtered_recs = result.recommendations
        filtered_alerts = result.alerts

    if filtered_alerts:
        for alert in filtered_alerts:
            console.print(f"  [red]! {alert}[/red]")

    if filtered_recs:
        for rec in filtered_recs:
            console.print(f"  [green]> {rec}[/green]")

    if not filtered_alerts and not filtered_recs:
        console.print(f"  [dim]No {asset} alerts or recommendations at this time.[/dim]")


@cli.command()
@click.pass_context
def portfolio(ctx: click.Context) -> None:
    """Show current portfolio holdings with live prices."""
    summary = PortfolioProvider.get_portfolio_summary()

    if summary.get("holdings_count", 0) == 0:
        console.print("[yellow]No holdings found. Add with: python3 main.py add-holding TICKER SHARES COST[/yellow]")
        return

    table = Table(title="Portfolio Holdings", border_style="green")
    table.add_column("Ticker", style="cyan")
    table.add_column("Shares", justify="right")
    table.add_column("Avg Cost", justify="right")
    table.add_column("Current", justify="right")
    table.add_column("Value", justify="right")
    table.add_column("Gain/Loss", justify="right")
    table.add_column("Alloc %", justify="right")
    table.add_column("Account", style="dim")

    for ticker, info in sorted(summary["holdings"].items()):
        gain = info["gain"]
        gain_pct = info["gain_pct"]
        style = "green" if gain >= 0 else "red"
        alloc = summary["allocations"].get(ticker, 0)
        table.add_row(
            ticker,
            f"{info['shares']:.2f}",
            f"${info['avg_cost']:.2f}",
            f"${info['current_price']:.2f}",
            f"${info['value']:,.2f}",
            f"[{style}]${gain:,.2f} ({gain_pct:+.1f}%)[/]",
            f"{alloc:.1f}%",
            info.get("account_type", "taxable"),
        )

    console.print(table)
    console.print(f"\n[bold]Total Value:[/bold] ${summary['total_value']:,.2f}  "
                  f"[bold]Total Gain:[/bold] [{'green' if summary['total_gain'] >= 0 else 'red'}]"
                  f"${summary['total_gain']:,.2f} ({summary['total_gain_pct']:+.1f}%)[/]")


if __name__ == "__main__":
    cli()
