#!/usr/bin/env python3
"""
Notification scheduler for the Pre-IPO Decision Engine.

Runs scoring logic, sends macOS notifications for triggered alerts,
logs results, and supports scheduled execution via launchd.

Usage:
    python scheduler.py --run-once          # single manual run
    python scheduler.py --install           # install launchd plist (daily)
    python scheduler.py --uninstall         # remove launchd plist
    python scheduler.py --check-updates     # warn if CSVs are stale (7+ days)
"""

import argparse
import datetime
import os
import plistlib
import subprocess
import sys
import textwrap
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
LOGS_DIR = ROOT / "logs"
PLIST_LABEL = "com.investment_decision_engine.pre_ipo_scheduler"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"

CSV_FILES = [
    ROOT / "decision_scorecard.csv",
    ROOT / "market_scenarios.csv",
    ROOT / "progress_scorecard.csv",
]

STALE_THRESHOLD_DAYS = 7

# ---------------------------------------------------------------------------
# Import scoring helpers from the sibling module
# ---------------------------------------------------------------------------

# Avoid adding toolkit to sys.path permanently; just import directly.
sys.path.insert(0, str(ROOT))
from pre_ipo_decision_engine import (
    read_csv_rows,
    weighted_percent,
    decision_recommendation,
    progress_recommendation,
    evaluate_alerts,
)
import json

# Optional: live engine for --live mode
try:
    from live_engine import (
        MarketData,
        score_market_scenarios,
        load_local_scores,
        scan_ipo_market,
        ai_sector_report,
        evaluate_live_alerts,
        market_health_score,
        save_live_snapshot,
        update_market_csv,
    )
    HAS_LIVE = True
except ImportError:
    HAS_LIVE = False


# ---------------------------------------------------------------------------
# macOS notifications
# ---------------------------------------------------------------------------

def notify(title: str, message: str) -> None:
    """Send a macOS notification via osascript."""
    script = (
        f'display notification {_applescript_quote(message)} '
        f'with title {_applescript_quote(title)}'
    )
    subprocess.run(
        ["osascript", "-e", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _applescript_quote(text: str) -> str:
    """Escape a string for AppleScript quoting."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def _ensure_logs_dir() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def _log_path() -> Path:
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return LOGS_DIR / f"run_{timestamp}.log"


def write_log(lines: list[str]) -> Path:
    _ensure_logs_dir()
    path = _log_path()
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Core run
# ---------------------------------------------------------------------------

def run_engine() -> dict:
    """Execute the decision engine and return structured results."""
    config = json.loads((ROOT / "trigger_rules.json").read_text(encoding="utf-8"))
    decision_rows = read_csv_rows(ROOT / "decision_scorecard.csv")
    market_rows = read_csv_rows(ROOT / "market_scenarios.csv")
    progress_rows = read_csv_rows(ROOT / "progress_scorecard.csv")

    decision_score = weighted_percent(decision_rows)
    progress_score = weighted_percent(progress_rows)

    decision_state = decision_recommendation(decision_score, config["decision_thresholds"])
    progress_state = progress_recommendation(progress_score, config["progress_thresholds"])
    alerts = evaluate_alerts(config, decision_rows, market_rows, progress_rows)

    return {
        "timestamp": datetime.datetime.now().isoformat(),
        "decision_score": decision_score,
        "decision_state": decision_state,
        "progress_score": progress_score,
        "progress_state": progress_state,
        "alerts": alerts,
    }


def run_once() -> None:
    """Run the engine, log results, and send notifications for any alerts."""
    results = run_engine()

    # Build log output
    log_lines = [
        f"Run timestamp: {results['timestamp']}",
        f"Decision score: {results['decision_score']}%",
        f"Decision recommendation: {results['decision_state']}",
        f"Progress score: {results['progress_score']}%",
        f"Progress status: {results['progress_state']}",
        "Alerts:",
    ]
    if results["alerts"]:
        for alert in results["alerts"]:
            log_lines.append(f"  - {alert}")
    else:
        log_lines.append("  - none")

    log_file = write_log(log_lines)

    # Print to stdout as well
    for line in log_lines:
        print(line)
    print(f"Log written to {log_file}")

    # Send macOS notifications for each triggered alert
    if results["alerts"]:
        notify(
            "Pre-IPO Decision Engine",
            f"{len(results['alerts'])} alert(s) triggered. Check logs.",
        )
        for alert in results["alerts"]:
            notify("Pre-IPO Alert", alert)
    else:
        notify(
            "Pre-IPO Decision Engine",
            f"All clear. Decision: {results['decision_state']} ({results['decision_score']}%)",
        )


def run_live() -> None:
    """Run the live engine with real market data, log, sync, and notify."""
    if not HAS_LIVE:
        print("ERROR: live_engine.py not found. Cannot run live mode.", file=sys.stderr)
        sys.exit(1)

    print("Fetching live market data...", flush=True)
    md = MarketData()
    signals = score_market_scenarios(md)
    local_scores = load_local_scores()
    ipo_data = scan_ipo_market()
    ai_report = ai_sector_report(md)
    alerts = evaluate_live_alerts(signals, local_scores)
    mkt_score = market_health_score(signals)

    # Sync live signals to local CSV
    update_market_csv(signals)

    # Save snapshot
    snapshot_path = save_live_snapshot(signals, local_scores, ipo_data, ai_report, alerts)

    # Build log
    log_lines = [
        f"Run timestamp: {datetime.datetime.now().isoformat()}",
        f"Mode: LIVE",
        f"Market health score: {mkt_score}%",
        f"Decision score: {local_scores.get('decision_score', 0)}%",
        f"Progress score: {local_scores.get('progress_score', 0)}%",
        f"IPO window: {ipo_data.get('ipo_window_assessment', 'unknown')}",
        f"AI sector: {ai_report.get('sector_health', 'unknown')}",
        f"Snapshot: {snapshot_path}",
        "Alerts:",
    ]
    if alerts:
        for a in alerts:
            log_lines.append(f"  - [{a['severity']}] {a['message']}")
    else:
        log_lines.append("  - none")

    log_file = write_log(log_lines)

    for line in log_lines:
        print(line)
    print(f"Log written to {log_file}")

    # Notifications
    critical = [a for a in alerts if a["severity"] == "critical"]
    warnings = [a for a in alerts if a["severity"] == "warning"]
    positive = [a for a in alerts if a["severity"] == "positive"]

    if critical:
        notify("PRE-IPO CRITICAL", f"{len(critical)} critical alert(s). Market health: {mkt_score}%")
        for a in critical:
            notify("CRITICAL", a["message"])
    if warnings:
        notify("Pre-IPO Warning", f"{len(warnings)} warning(s). Check dashboard.")
        for a in warnings:
            notify("Warning", a["message"])
    if positive:
        for a in positive:
            notify("Pre-IPO Positive", a["message"])
    if not alerts:
        notify("Pre-IPO Live Engine", f"All clear. Market health: {mkt_score}%")


# ---------------------------------------------------------------------------
# CSV staleness check
# ---------------------------------------------------------------------------

def check_updates() -> None:
    """Warn the user if any CSV scorecards have not been modified recently."""
    now = datetime.datetime.now()
    stale = []
    for csv_path in CSV_FILES:
        if not csv_path.exists():
            print(f"WARNING: {csv_path.name} not found.")
            continue
        mtime = datetime.datetime.fromtimestamp(csv_path.stat().st_mtime)
        age_days = (now - mtime).days
        if age_days >= STALE_THRESHOLD_DAYS:
            stale.append((csv_path.name, age_days))

    if stale:
        print("The following CSV files have not been updated recently:")
        for name, days in stale:
            print(f"  - {name}: last modified {days} days ago")
        print()
        answer = input("Would you like to open the toolkit directory to update them? [y/N] ")
        if answer.strip().lower() in ("y", "yes"):
            subprocess.run(["open", str(ROOT)])
    else:
        print("All CSV scorecards are up to date (modified within the last 7 days).")


# ---------------------------------------------------------------------------
# launchd install / uninstall
# ---------------------------------------------------------------------------

def _build_plist() -> dict:
    """Build a launchd plist dict that runs this script daily."""
    python_path = sys.executable
    script_path = str(Path(__file__).resolve())

    return {
        "Label": PLIST_LABEL,
        "ProgramArguments": [python_path, script_path, "--run-once"],
        "StartInterval": 86400,  # every 24 hours
        "RunAtLoad": True,
        "StandardOutPath": str(LOGS_DIR / "launchd_stdout.log"),
        "StandardErrorPath": str(LOGS_DIR / "launchd_stderr.log"),
        "WorkingDirectory": str(ROOT),
    }


def install_plist(use_live: bool = False) -> None:
    """Create and load the launchd plist."""
    _ensure_logs_dir()
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)

    plist_data = _build_plist_live() if use_live else _build_plist()
    with PLIST_PATH.open("wb") as f:
        plistlib.dump(plist_data, f)

    # Load the agent
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST_PATH)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = subprocess.run(
        ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST_PATH)],
        capture_output=True, text=True,
    )

    if result.returncode == 0:
        print(f"Installed and loaded launchd agent.")
        print(f"  Plist: {PLIST_PATH}")
        print(f"  Schedule: every 24 hours (also runs at load)")
        print(f"  Logs: {LOGS_DIR}/")
    else:
        print(f"Failed to bootstrap agent: {result.stderr.strip()}", file=sys.stderr)
        print(f"Plist was written to {PLIST_PATH}. You can load it manually:", file=sys.stderr)
        print(f"  launchctl bootstrap gui/$(id -u) {PLIST_PATH}", file=sys.stderr)
        sys.exit(1)


def uninstall_plist() -> None:
    """Unload and remove the launchd plist."""
    if not PLIST_PATH.exists():
        print(f"No plist found at {PLIST_PATH}. Nothing to uninstall.")
        return

    subprocess.run(
        ["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST_PATH)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    PLIST_PATH.unlink(missing_ok=True)
    print(f"Uninstalled launchd agent and removed {PLIST_PATH}.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pre-IPO Decision Engine notification scheduler.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              %(prog)s --run-once          Run the engine once and send notifications
              %(prog)s --install           Install a launchd agent to run every 24 hours
              %(prog)s --uninstall         Remove the launchd agent
              %(prog)s --check-updates     Check if CSV scorecards need refreshing
        """),
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--run-once",
        action="store_true",
        help="Run the decision engine once (local data only), log and notify.",
    )
    group.add_argument(
        "--live",
        action="store_true",
        help="Run with live market data, sync CSVs, snapshot, and notify.",
    )
    group.add_argument(
        "--install",
        action="store_true",
        help="Install a launchd plist to run the engine every 24 hours.",
    )
    group.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove the launchd plist.",
    )
    group.add_argument(
        "--check-updates",
        action="store_true",
        help="Check whether CSV scorecards are stale (unmodified for 7+ days).",
    )

    parser.add_argument(
        "--use-live",
        action="store_true",
        help="When used with --install, schedule the live engine instead of local-only.",
    )

    return parser


def _build_plist_live() -> dict:
    """Build a launchd plist dict that runs the live engine daily."""
    python_path = sys.executable
    script_path = str(Path(__file__).resolve())

    return {
        "Label": PLIST_LABEL,
        "ProgramArguments": [python_path, script_path, "--live"],
        "StartInterval": 86400,
        "RunAtLoad": True,
        "StandardOutPath": str(LOGS_DIR / "launchd_stdout.log"),
        "StandardErrorPath": str(LOGS_DIR / "launchd_stderr.log"),
        "WorkingDirectory": str(ROOT),
    }


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.run_once:
        run_once()
    elif args.live:
        run_live()
    elif args.install:
        install_plist(use_live=args.use_live)
    elif args.uninstall:
        uninstall_plist()
    elif args.check_updates:
        check_updates()


if __name__ == "__main__":
    main()
