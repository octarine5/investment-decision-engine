# Pre-IPO Decision Toolkit

This toolkit gives you a practical operating layer on top of the manuscript.

## Files

### Data
- `decision_scorecard.csv` — score whether a pre-IPO move is worth taking
- `market_scenarios.csv` — track bull, base, and bear scenario assumptions
- `interview_kit_tracker.csv` — capture diligence signals during interviews
- `progress_scorecard.csv` — measure 30/60/90 day progress after joining
- `trigger_rules.json` — define when to notify yourself that conditions are changing

### Tools
- `pre_ipo_decision_engine.py` — core scoring and alert engine (no external deps)
- `observer.py` — interactive CLI for updating scorecards, viewing dashboard, generating digests
- `scheduler.py` — automated daily notifications via macOS launchd
- `live_engine.py` — live market data engine (yfinance + pandas) pulling real-time signals

## Quick Start

```bash
# View the combined dashboard
python3 observer.py --dashboard

# Update market signals interactively
python3 observer.py --market -i

# Log interview results
python3 observer.py --interviews -i

# Update progress after joining
python3 observer.py --progress -i

# Generate a weekly digest
python3 observer.py --digest

# Run the scoring engine
python3 pre_ipo_decision_engine.py

# Live dashboard with real market data
python3 live_engine.py --dashboard

# AI sector deep dive
python3 live_engine.py --ai-sector

# IPO market window scan
python3 live_engine.py --ipo-scan

# Sync live data into local CSVs + save snapshot
python3 live_engine.py --sync --snapshot

# JSON output for programmatic use
python3 live_engine.py --json

# Install daily notification scheduler (local data)
python3 scheduler.py --install

# Install daily scheduler with live market data
python3 scheduler.py --install --use-live

# Run live engine once with notifications
python3 scheduler.py --live

# Check if scorecards need updating
python3 scheduler.py --check-updates

# Uninstall scheduler
python3 scheduler.py --uninstall
```

## Workflow

### Pre-Offer
1. Fill `decision_scorecard.csv` as you research the company
2. Use `interview_kit_tracker.csv` to log each interview round
3. Track `market_scenarios.csv` weekly
4. Run `--dashboard` before making your decision

### Post-Join
5. Update `progress_scorecard.csv` every two weeks
6. Install the scheduler for daily alerts
7. Generate `--digest` weekly to track trajectory
8. When bear signals accumulate, activate exit planning

## Scoring Logic
- Decision score: weighted criteria 1-5. Above 82% = join aggressively, 68-81% = join carefully, 55-67% = wait, below 55% = pass
- Progress score: weighted evidence 1-5. Above 75% = on track, 55-74% = mixed, below 55% = at risk
- Market health: green/yellow/red signals per scenario. 3+ red bear signals = trigger exit planning
- Alerts fire when thresholds are crossed or critical items degrade

## Logs
All runs, digests, and market history are saved to `logs/` with timestamps for change tracking.

This is a decision aid, not an oracle. The point is to force explicit reasoning.
