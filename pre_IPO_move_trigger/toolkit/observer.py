#!/usr/bin/env python3
"""
observer.py - Interactive CLI tool for pre-IPO career decision observation.

Provides market scenario tracking, interview kit management, progress
scorecard tracking, a combined dashboard, and weekly digest generation.

Usage:
    python observer.py --market          # Market scenario tracker
    python observer.py --interviews      # Interview kit manager
    python observer.py --progress        # Progress scorecard tracker
    python observer.py --dashboard       # Combined dashboard view
    python observer.py --digest          # Weekly digest summary

Add --interactive (-i) to enter update mode for market/interviews/progress.
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent
MARKET_CSV = ROOT / "market_scenarios.csv"
INTERVIEW_CSV = ROOT / "interview_kit_tracker.csv"
PROGRESS_CSV = ROOT / "progress_scorecard.csv"
DECISION_CSV = ROOT / "decision_scorecard.csv"
TRIGGER_JSON = ROOT / "trigger_rules.json"
LOG_DIR = ROOT / "logs"
MARKET_HISTORY = LOG_DIR / "market_history.jsonl"
DIGEST_HISTORY = LOG_DIR / "digest_history.jsonl"

VALID_STATUSES = {"green", "yellow", "red", "unknown"}
STATUS_SYMBOLS = {"green": "+", "yellow": "~", "red": "!", "unknown": "?"}
STATUS_LABELS = {"green": "GREEN ", "yellow": "YELLOW", "red": "RED   ", "unknown": "??????"}

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------


def read_csv(path):
    """Read a CSV file and return a list of OrderedDict rows."""
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, rows, fieldnames=None):
    """Write rows back to a CSV file preserving field order."""
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def weighted_percent(rows, score_field="score", weight_field="weight", max_score=5):
    """Compute weighted percentage score (0-100)."""
    w_total = 0.0
    w_max = 0.0
    for row in rows:
        try:
            w = float(row[weight_field])
            s = float(row[score_field])
        except (KeyError, TypeError, ValueError):
            continue
        w_total += w * s
        w_max += w * max_score
    return 0.0 if w_max == 0 else round((w_total / w_max) * 100, 1)


# ---------------------------------------------------------------------------
# JSON / logging helpers
# ---------------------------------------------------------------------------


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_log_dir():
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def append_jsonl(path, record):
    ensure_log_dir()
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def read_jsonl(path):
    if not path.exists():
        return []
    lines = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                lines.append(json.loads(line))
    return lines


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def fmt_table(headers, rows, col_widths=None):
    """Return a formatted ASCII table string."""
    if col_widths is None:
        col_widths = []
        for i, h in enumerate(headers):
            max_w = len(h)
            for r in rows:
                cell = str(r[i]) if i < len(r) else ""
                max_w = max(max_w, len(cell))
            col_widths.append(min(max_w, 50))

    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    hdr = "| " + " | ".join(h.ljust(w)[:w] for h, w in zip(headers, col_widths)) + " |"
    lines = [sep, hdr, sep]
    for r in rows:
        cells = []
        for i, w in enumerate(col_widths):
            cell = str(r[i]) if i < len(r) else ""
            cells.append(cell.ljust(w)[:w])
        lines.append("| " + " | ".join(cells) + " |")
    lines.append(sep)
    return "\n".join(lines)


def progress_bar(value, max_val=5, width=20):
    """Return an ASCII progress bar like [========>         ] 3/5."""
    if max_val == 0:
        ratio = 0
    else:
        ratio = min(max(value / max_val, 0), 1.0)
    filled = int(ratio * width)
    bar = "=" * filled
    if filled < width:
        bar += ">"
        bar += " " * (width - filled - 1)
    else:
        bar = "=" * width
    return f"[{bar}] {value}/{max_val}"


def section_header(title):
    width = 66
    print()
    print("=" * width)
    print(f"  {title}")
    print("=" * width)


def prompt_choice(prompt_text, valid, default=None):
    """Prompt the user until they give a valid choice, or empty for default."""
    while True:
        raw = input(prompt_text).strip().lower()
        if raw == "" and default is not None:
            return default
        if raw in valid:
            return raw
        print(f"  Invalid. Choose from: {', '.join(sorted(valid))}")


def prompt_int(prompt_text, lo, hi, default=None):
    """Prompt for an integer in [lo, hi]."""
    while True:
        raw = input(prompt_text).strip()
        if raw == "" and default is not None:
            return default
        try:
            val = int(raw)
            if lo <= val <= hi:
                return val
        except ValueError:
            pass
        print(f"  Enter a number from {lo} to {hi}.")


# ---------------------------------------------------------------------------
# 1. Market Scenario Tracker
# ---------------------------------------------------------------------------


def market_health_summary(rows):
    """Return per-scenario health counts."""
    scenarios = {}
    for r in rows:
        sc = r["scenario"]
        st = r.get("status", "unknown").strip().lower()
        if sc not in scenarios:
            scenarios[sc] = {"green": 0, "yellow": 0, "red": 0, "unknown": 0, "total": 0}
        scenarios[sc]["total"] += 1
        if st in scenarios[sc]:
            scenarios[sc][st] += 1
    return scenarios


def show_market(rows):
    section_header("Market Scenario Tracker")
    table_rows = []
    for r in rows:
        st = r.get("status", "unknown").strip().lower()
        sym = STATUS_SYMBOLS.get(st, "?")
        label = STATUS_LABELS.get(st, st)
        table_rows.append((r["scenario"], r["signal"], r["weight"], f"[{sym}] {label}", r.get("notes", "")))
    print(fmt_table(["Scenario", "Signal", "Wt", "Status", "Notes"], table_rows))

    # Health summary
    health = market_health_summary(rows)
    print()
    print("  Health Summary:")
    for sc in ("bull", "base", "bear"):
        h = health.get(sc, {})
        total = h.get("total", 0)
        g = h.get("green", 0)
        y = h.get("yellow", 0)
        r = h.get("red", 0)
        u = h.get("unknown", 0)
        if total == 0:
            continue
        pct_healthy = round(g / total * 100) if total else 0
        tag = "HEALTHY" if pct_healthy >= 75 else ("MIXED" if pct_healthy >= 40 else "WEAK")
        if u == total:
            tag = "UNSCORED"
        print(f"    {sc.upper():5s}  green={g} yellow={y} red={r} unknown={u}  -> {tag}")
    print()


def interactive_market(rows):
    show_market(rows)
    print("  Update signal statuses (enter to skip, 'q' to finish):")
    changed = []
    for i, r in enumerate(rows):
        label = f"  [{i+1}/{len(rows)}] {r['scenario']}/{r['signal']} ({r.get('status','unknown')})"
        raw = input(f"{label} -> new status [green/yellow/red/unknown]: ").strip().lower()
        if raw == "q":
            break
        if raw == "":
            continue
        if raw not in VALID_STATUSES:
            print(f"    Skipping (invalid: {raw})")
            continue
        old = r.get("status", "unknown")
        r["status"] = raw
        note = input(f"    Note (enter to keep existing): ").strip()
        if note:
            r["notes"] = note
        changed.append({
            "timestamp": datetime.now().isoformat(),
            "signal": r["signal"],
            "scenario": r["scenario"],
            "old_status": old,
            "new_status": raw,
            "note": r.get("notes", ""),
        })
    if changed:
        write_csv(MARKET_CSV, rows)
        for entry in changed:
            append_jsonl(MARKET_HISTORY, entry)
        print(f"\n  Saved {len(changed)} update(s). History logged to {MARKET_HISTORY.relative_to(ROOT)}")
    else:
        print("\n  No changes made.")
    print()


# ---------------------------------------------------------------------------
# 2. Interview Kit Manager
# ---------------------------------------------------------------------------


def show_interviews(rows):
    section_header("Interview Kit Manager")
    table_rows = []
    for r in rows:
        sc = int(r.get("score", 0) or 0)
        sig = r.get("signal", "unknown")
        sym = STATUS_SYMBOLS.get(sig, "?")
        bar = progress_bar(sc, 5, 10)
        table_rows.append((r["stage"], r["topic"], f"[{sym}]", bar, r.get("question", "")[:40]))
    print(fmt_table(["Stage", "Topic", "Sig", "Score", "Question"], table_rows))

    # Readiness per stage
    stages = {}
    for r in rows:
        st = r["stage"]
        if st not in stages:
            stages[st] = {"total": 0, "scored": 0, "sum": 0}
        stages[st]["total"] += 1
        sc = int(r.get("score", 0) or 0)
        if sc > 0:
            stages[st]["scored"] += 1
            stages[st]["sum"] += sc

    print()
    print("  Readiness by Stage:")
    for st, info in stages.items():
        avg = round(info["sum"] / info["scored"], 1) if info["scored"] else 0
        pct = round(info["scored"] / info["total"] * 100)
        tag = "READY" if pct == 100 and avg >= 3 else ("PARTIAL" if info["scored"] > 0 else "NOT STARTED")
        print(f"    {st:20s}  prepared={info['scored']}/{info['total']} ({pct}%)  avg_score={avg}  -> {tag}")

    # Flag unprepared
    unprepared = [r for r in rows if int(r.get("score", 0) or 0) == 0]
    if unprepared:
        print()
        print(f"  Unprepared Questions ({len(unprepared)}):")
        for r in unprepared:
            print(f"    - [{r['stage']}] {r['question']}")
    print()


def interactive_interviews(rows):
    show_interviews(rows)
    print("  Log interview results (enter to skip, 'q' to finish):")
    changed = False
    for i, r in enumerate(rows):
        label = f"  [{i+1}/{len(rows)}] {r['stage']}/{r['topic']}: {r['question'][:50]}"
        print(label)
        raw = input(f"    Score (1-5, current={r.get('score',0)}): ").strip()
        if raw == "q":
            break
        if raw == "":
            continue
        try:
            sc = int(raw)
            if not 1 <= sc <= 5:
                raise ValueError
        except ValueError:
            print("    Skipping (invalid score).")
            continue
        r["score"] = str(sc)
        sig = prompt_choice("    Signal [green/yellow/red/unknown]: ", VALID_STATUSES, default=r.get("signal", "unknown"))
        r["signal"] = sig
        note = input("    Follow-up notes (enter to keep): ").strip()
        if note:
            r["follow_up"] = note
        changed = True

    if changed:
        write_csv(INTERVIEW_CSV, rows)
        print(f"\n  Interview tracker saved.")
    else:
        print("\n  No changes made.")
    print()


# ---------------------------------------------------------------------------
# 3. Progress Tracker
# ---------------------------------------------------------------------------


def show_progress(rows):
    section_header("Progress Scorecard (30/60/90)")
    windows = {"30_days": [], "60_days": [], "90_days": []}
    for r in rows:
        w = r.get("window", "")
        if w in windows:
            windows[w].append(r)

    for window_key, label in [("30_days", "30-Day Window"), ("60_days", "60-Day Window"), ("90_days", "90-Day Window")]:
        window_rows = windows.get(window_key, [])
        if not window_rows:
            continue
        print(f"\n  {label}:")
        for r in window_rows:
            sc = int(r.get("score", 0) or 0)
            bar = progress_bar(sc, 5, 20)
            wt = r.get("weight", "")
            print(f"    {r['dimension']:30s} wt={wt:>2s}  {bar}  {r.get('notes','')[:40]}")

        wpct = weighted_percent(window_rows)
        tag = "ON TRACK" if wpct >= 75 else ("MIXED" if wpct >= 55 else "AT RISK")
        print(f"    {'':30s}       Weighted: {wpct}% -> {tag}")

    # Overall trajectory
    overall = weighted_percent(rows)
    config = load_json(TRIGGER_JSON)
    thresholds = config.get("progress_thresholds", {"on_track": 75, "at_risk": 55})
    if overall >= thresholds["on_track"]:
        trajectory = "ON TRACK"
    elif overall >= thresholds["at_risk"]:
        trajectory = "MIXED"
    else:
        trajectory = "AT RISK"

    print(f"\n  Overall Progress: {overall}% -> {trajectory}")
    print()


def interactive_progress(rows):
    show_progress(rows)
    print("  Update scores (enter to skip, 'q' to finish):")
    changed = False
    for i, r in enumerate(rows):
        label = f"  [{i+1}/{len(rows)}] [{r['window']}] {r['dimension']} (current={r.get('score',0)})"
        print(label)
        raw = input(f"    Score (0-5): ").strip()
        if raw == "q":
            break
        if raw == "":
            continue
        try:
            sc = int(raw)
            if not 0 <= sc <= 5:
                raise ValueError
        except ValueError:
            print("    Skipping (invalid).")
            continue
        r["score"] = str(sc)
        note = input("    Notes (enter to keep): ").strip()
        if note:
            r["notes"] = note
        changed = True

    if changed:
        write_csv(PROGRESS_CSV, rows)
        print(f"\n  Progress scorecard saved.")
    else:
        print("\n  No changes made.")
    print()


# ---------------------------------------------------------------------------
# 4. Dashboard
# ---------------------------------------------------------------------------


def show_dashboard():
    section_header("Pre-IPO Decision Dashboard")

    config = load_json(TRIGGER_JSON)
    decision_rows = read_csv(DECISION_CSV)
    market_rows = read_csv(MARKET_CSV)
    progress_rows = read_csv(PROGRESS_CSV)
    interview_rows = read_csv(INTERVIEW_CSV)

    # --- Decision Scorecard Summary ---
    d_score = weighted_percent(decision_rows)
    d_thresholds = config.get("decision_thresholds", {})
    if d_score >= d_thresholds.get("join_aggressively", 82):
        d_rec = "JOIN AGGRESSIVELY"
    elif d_score >= d_thresholds.get("join_carefully", 68):
        d_rec = "JOIN CAREFULLY"
    elif d_score >= d_thresholds.get("wait_and_watch", 55):
        d_rec = "WAIT AND WATCH"
    else:
        d_rec = "PASS"

    # Category breakdown
    categories = {}
    for r in decision_rows:
        cat = r.get("category", "other")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(r)

    print(f"\n  Decision Score: {d_score}%  ->  {d_rec}")
    print(f"    {progress_bar(d_score, 100, 30)}")
    print()
    for cat in ("market", "company", "role", "people", "economics", "fit", "optionality"):
        cat_rows = categories.get(cat, [])
        if cat_rows:
            cpct = weighted_percent(cat_rows)
            print(f"    {cat:14s} {progress_bar(cpct, 100, 20)}")

    # --- Market Health ---
    print()
    health = market_health_summary(market_rows)
    print("  Market Health:")
    for sc in ("bull", "base", "bear"):
        h = health.get(sc, {})
        total = h.get("total", 0)
        g, y, r, u = h.get("green", 0), h.get("yellow", 0), h.get("red", 0), h.get("unknown", 0)
        if total == 0:
            continue
        indicators = f"G={g} Y={y} R={r} U={u}"
        pct = round(g / total * 100) if total else 0
        tag = "HEALTHY" if pct >= 75 else ("MIXED" if pct >= 40 else "WEAK")
        if u == total:
            tag = "UNSCORED"
        print(f"    {sc.upper():5s}  {indicators:20s}  -> {tag}")

    # --- Progress ---
    p_score = weighted_percent(progress_rows)
    p_thresholds = config.get("progress_thresholds", {"on_track": 75, "at_risk": 55})
    if p_score >= p_thresholds["on_track"]:
        p_tag = "ON TRACK"
    elif p_score >= p_thresholds["at_risk"]:
        p_tag = "MIXED"
    else:
        p_tag = "AT RISK"
    print(f"\n  Progress: {p_score}%  ->  {p_tag}")
    print(f"    {progress_bar(p_score, 100, 30)}")

    # --- Interview Readiness ---
    total_q = len(interview_rows)
    scored_q = sum(1 for r in interview_rows if int(r.get("score", 0) or 0) > 0)
    avg_score = 0
    if scored_q:
        avg_score = round(sum(int(r.get("score", 0) or 0) for r in interview_rows if int(r.get("score", 0) or 0) > 0) / scored_q, 1)
    readiness_pct = round(scored_q / total_q * 100) if total_q else 0
    i_tag = "READY" if readiness_pct == 100 and avg_score >= 3 else ("PARTIAL" if scored_q > 0 else "NOT STARTED")

    print(f"\n  Interview Readiness: {scored_q}/{total_q} prepared ({readiness_pct}%)  avg={avg_score}  -> {i_tag}")
    print(f"    {progress_bar(scored_q, total_q, 30)}")

    # --- Alerts ---
    alerts = evaluate_alerts(config, decision_rows, market_rows, progress_rows)
    print()
    if alerts:
        print(f"  Active Alerts ({len(alerts)}):")
        for a in alerts:
            print(f"    [!] {a}")
    else:
        print("  Active Alerts: none")
    print()


def evaluate_alerts(config, decision_rows, market_rows, progress_rows):
    """Check trigger_rules.json alerts against current data."""
    d_idx = {r.get("criterion"): r for r in decision_rows if r.get("criterion")}
    m_idx = {r.get("signal"): r for r in market_rows if r.get("signal")}
    p_idx = {r.get("dimension"): r for r in progress_rows if r.get("dimension")}
    triggered = []

    for alert in config.get("alerts", []):
        source = alert.get("source")
        criterion = alert.get("criterion")
        if source == "decision_scorecard":
            row = d_idx.get(criterion)
            if row and float(row.get("score", 0) or 0) < alert.get("trigger_below", -1):
                triggered.append(alert["message"])
        elif source == "market_scenarios":
            row = m_idx.get(criterion)
            if row and row.get("status", "").strip().lower() == alert.get("trigger_status", "").strip().lower():
                triggered.append(alert["message"])
        elif source == "progress_scorecard":
            row = p_idx.get(criterion)
            if row and float(row.get("score", 0) or 0) < alert.get("trigger_below", -1):
                triggered.append(alert["message"])
    return triggered


# ---------------------------------------------------------------------------
# 5. Weekly Digest
# ---------------------------------------------------------------------------


def generate_digest():
    section_header("Weekly Digest")
    now = datetime.now()

    config = load_json(TRIGGER_JSON)
    decision_rows = read_csv(DECISION_CSV)
    market_rows = read_csv(MARKET_CSV)
    progress_rows = read_csv(PROGRESS_CSV)
    interview_rows = read_csv(INTERVIEW_CSV)

    d_score = weighted_percent(decision_rows)
    p_score = weighted_percent(progress_rows)
    alerts = evaluate_alerts(config, decision_rows, market_rows, progress_rows)

    # Market health
    health = market_health_summary(market_rows)

    # Interview readiness
    total_q = len(interview_rows)
    scored_q = sum(1 for r in interview_rows if int(r.get("score", 0) or 0) > 0)

    # Build digest text
    lines = []
    lines.append(f"Pre-IPO Decision Engine - Weekly Digest")
    lines.append(f"Generated: {now.strftime('%Y-%m-%d %H:%M')}")
    lines.append("")

    # Decision
    d_thresholds = config.get("decision_thresholds", {})
    if d_score >= d_thresholds.get("join_aggressively", 82):
        d_rec = "JOIN AGGRESSIVELY"
    elif d_score >= d_thresholds.get("join_carefully", 68):
        d_rec = "JOIN CAREFULLY"
    elif d_score >= d_thresholds.get("wait_and_watch", 55):
        d_rec = "WAIT AND WATCH"
    else:
        d_rec = "PASS"
    lines.append(f"DECISION: {d_score}% -> {d_rec}")

    # Progress
    p_thresholds = config.get("progress_thresholds", {"on_track": 75, "at_risk": 55})
    if p_score >= p_thresholds["on_track"]:
        p_tag = "ON TRACK"
    elif p_score >= p_thresholds["at_risk"]:
        p_tag = "MIXED"
    else:
        p_tag = "AT RISK"
    lines.append(f"PROGRESS: {p_score}% -> {p_tag}")

    # Market
    for sc in ("bull", "base", "bear"):
        h = health.get(sc, {})
        total = h.get("total", 0)
        g = h.get("green", 0)
        u = h.get("unknown", 0)
        tag = "HEALTHY" if total and g / total >= 0.75 else ("MIXED" if total and g / total >= 0.4 else "WEAK")
        if u == total:
            tag = "UNSCORED"
        lines.append(f"MARKET {sc.upper()}: G={g} Y={h.get('yellow',0)} R={h.get('red',0)} U={u} -> {tag}")

    # Interview
    lines.append(f"INTERVIEWS: {scored_q}/{total_q} prepared")

    # Changes since last digest
    lines.append("")
    prev_digests = read_jsonl(DIGEST_HISTORY)
    market_history = read_jsonl(MARKET_HISTORY)

    if prev_digests:
        last = prev_digests[-1]
        last_ts = last.get("timestamp", "")
        lines.append(f"CHANGES SINCE LAST DIGEST ({last_ts[:10]}):")

        # Score deltas
        old_d = last.get("decision_score", 0)
        old_p = last.get("progress_score", 0)
        if d_score != old_d:
            delta = d_score - old_d
            lines.append(f"  Decision score: {old_d}% -> {d_score}% ({'+' if delta > 0 else ''}{delta})")
        if p_score != old_p:
            delta = p_score - old_p
            lines.append(f"  Progress score: {old_p}% -> {p_score}% ({'+' if delta > 0 else ''}{delta})")

        # Market changes since last digest
        recent_market = [e for e in market_history if e.get("timestamp", "") > last_ts]
        if recent_market:
            lines.append(f"  Market signal changes ({len(recent_market)}):")
            for e in recent_market:
                lines.append(f"    {e['scenario']}/{e['signal']}: {e['old_status']} -> {e['new_status']}")

        old_interviews = last.get("interviews_scored", 0)
        if scored_q != old_interviews:
            lines.append(f"  Interviews scored: {old_interviews} -> {scored_q}")

        if not any([d_score != old_d, p_score != old_p, recent_market, scored_q != old_interviews]):
            lines.append("  No material changes detected.")
    else:
        lines.append("CHANGES: First digest - no prior baseline.")

    # Alerts
    lines.append("")
    if alerts:
        lines.append(f"ALERTS ({len(alerts)}):")
        for a in alerts:
            lines.append(f"  [!] {a}")
    else:
        lines.append("ALERTS: none")

    # Action items
    lines.append("")
    lines.append("ACTION ITEMS:")
    action_count = 0

    # Unscored market signals
    unscored_market = [r for r in market_rows if r.get("status", "unknown").strip().lower() == "unknown"]
    if unscored_market:
        action_count += 1
        lines.append(f"  {action_count}. Score {len(unscored_market)} unknown market signal(s): " +
                      ", ".join(r["signal"] for r in unscored_market[:5]))

    # Unprepared interview questions
    unprepared = [r for r in interview_rows if int(r.get("score", 0) or 0) == 0]
    if unprepared:
        action_count += 1
        lines.append(f"  {action_count}. Prepare {len(unprepared)} interview question(s): " +
                      ", ".join(r["topic"] for r in unprepared[:5]))

    # Unscored decision criteria
    unscored_d = [r for r in decision_rows if float(r.get("score", 0) or 0) == 0]
    if unscored_d:
        action_count += 1
        lines.append(f"  {action_count}. Score {len(unscored_d)} decision criterion(s): " +
                      ", ".join(r["criterion"] for r in unscored_d[:5]))

    # Unscored progress items
    unscored_p = [r for r in progress_rows if float(r.get("score", 0) or 0) == 0]
    if unscored_p:
        action_count += 1
        lines.append(f"  {action_count}. Update {len(unscored_p)} progress dimension(s): " +
                      ", ".join(r["dimension"] for r in unscored_p[:5]))

    # Red signals that need attention
    red_signals = [r for r in market_rows if r.get("status", "").strip().lower() == "red"]
    if red_signals:
        action_count += 1
        lines.append(f"  {action_count}. Investigate {len(red_signals)} red market signal(s): " +
                      ", ".join(r["signal"] for r in red_signals))

    if action_count == 0:
        lines.append("  All items scored and current. Review for accuracy.")

    # Print and save
    digest_text = "\n".join(lines)
    print()
    print(digest_text)
    print()

    # Log this digest
    digest_record = {
        "timestamp": now.isoformat(),
        "decision_score": d_score,
        "decision_rec": d_rec,
        "progress_score": p_score,
        "progress_tag": p_tag,
        "interviews_scored": scored_q,
        "interviews_total": total_q,
        "alert_count": len(alerts),
    }
    append_jsonl(DIGEST_HISTORY, digest_record)
    print(f"  Digest logged to {DIGEST_HISTORY.relative_to(ROOT)}")
    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog="observer",
        description="Pre-IPO career decision observation toolkit.",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--market", action="store_true", help="Market scenario tracker")
    group.add_argument("--interviews", action="store_true", help="Interview kit manager")
    group.add_argument("--progress", action="store_true", help="Progress scorecard tracker")
    group.add_argument("--dashboard", action="store_true", help="Combined dashboard")
    group.add_argument("--digest", action="store_true", help="Weekly digest")
    parser.add_argument("-i", "--interactive", action="store_true", help="Enter interactive update mode")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.market:
            rows = read_csv(MARKET_CSV)
            if args.interactive:
                interactive_market(rows)
            else:
                show_market(rows)

        elif args.interviews:
            rows = read_csv(INTERVIEW_CSV)
            if args.interactive:
                interactive_interviews(rows)
            else:
                show_interviews(rows)

        elif args.progress:
            rows = read_csv(PROGRESS_CSV)
            if args.interactive:
                interactive_progress(rows)
            else:
                show_progress(rows)

        elif args.dashboard:
            show_dashboard()

        elif args.digest:
            generate_digest()

    except KeyboardInterrupt:
        print("\n\n  Interrupted. Exiting without saving pending changes.")
        sys.exit(1)
    except FileNotFoundError as exc:
        print(f"Error: required file not found: {exc.filename}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
