#!/usr/bin/env python3
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read_csv_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def weighted_percent(rows, score_field="score", weight_field="weight", max_score=5):
    weighted_total = 0.0
    max_total = 0.0
    for row in rows:
        try:
            weight = float(row[weight_field])
            score = float(row[score_field])
        except (KeyError, TypeError, ValueError):
            continue
        weighted_total += weight * score
        max_total += weight * max_score
    return 0.0 if max_total == 0 else round((weighted_total / max_total) * 100, 1)


def decision_recommendation(score, thresholds):
    if score >= thresholds["join_aggressively"]:
        return "join_aggressively"
    if score >= thresholds["join_carefully"]:
        return "join_carefully"
    if score >= thresholds["wait_and_watch"]:
        return "wait_and_watch"
    return "pass"


def progress_recommendation(score, thresholds):
    if score >= thresholds["on_track"]:
        return "on_track"
    if score >= thresholds["at_risk"]:
        return "mixed"
    return "at_risk"


def row_lookup(rows, key):
    out = {}
    for row in rows:
        criterion = row.get(key)
        if criterion:
            out[criterion] = row
    return out


def evaluate_alerts(config, decision_rows, market_rows, progress_rows):
    decision_index = row_lookup(decision_rows, "criterion")
    market_index = row_lookup(market_rows, "signal")
    progress_index = row_lookup(progress_rows, "dimension")
    triggered = []

    for alert in config.get("alerts", []):
        source = alert.get("source")
        criterion = alert.get("criterion")

        if source == "decision_scorecard":
            row = decision_index.get(criterion)
            if row and float(row.get("score", 0) or 0) < alert.get("trigger_below", -1):
                triggered.append(alert["message"])
        elif source == "market_scenarios":
            row = market_index.get(criterion)
            if row and row.get("status", "").strip().lower() == alert.get("trigger_status", "").strip().lower():
                triggered.append(alert["message"])
        elif source == "progress_scorecard":
            row = progress_index.get(criterion)
            if row and float(row.get("score", 0) or 0) < alert.get("trigger_below", -1):
                triggered.append(alert["message"])

    return triggered


def main():
    decision_rows = read_csv_rows(ROOT / "decision_scorecard.csv")
    market_rows = read_csv_rows(ROOT / "market_scenarios.csv")
    progress_rows = read_csv_rows(ROOT / "progress_scorecard.csv")
    config = json.loads((ROOT / "trigger_rules.json").read_text(encoding="utf-8"))

    decision_score = weighted_percent(decision_rows)
    progress_score = weighted_percent(progress_rows)

    decision_state = decision_recommendation(decision_score, config["decision_thresholds"])
    progress_state = progress_recommendation(progress_score, config["progress_thresholds"])
    alerts = evaluate_alerts(config, decision_rows, market_rows, progress_rows)

    print("Pre-IPO Decision Engine")
    print(f"Decision score: {decision_score}%")
    print(f"Decision recommendation: {decision_state}")
    print(f"Progress score: {progress_score}%")
    print(f"Progress status: {progress_state}")
    print("Alerts:")
    if alerts:
        for alert in alerts:
            print(f"- {alert}")
    else:
        print("- none")


if __name__ == "__main__":
    main()
