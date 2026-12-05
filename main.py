#!/usr/bin/env python3
"""Undervisited Radar — rank the next Roblox breakout.

Reads one snapshot JSON from /input/<id>.in and writes
{"ranked": [...]} to /output/<id>.out.

Method (see README.md): a week-kind gate measured on established
games decides how many picks to emit (0 / 4 / 10); eligible games
are then ranked by a fixed logistic score over log features that
are z-scored within the snapshot.

Python 3.13, standard library only, deterministic, no network.
"""

import json
import math
import os
import statistics

INPUT_DIR = "/input"
OUTPUT_DIR = "/output"
ELIGIBLE_VISITS = 25000

# Week-kind gate thresholds (mid-gap between measured regimes).
GATE_EMPTY_BELOW = 0.89
GATE_FULL_ABOVE = 1.12
QUIET_PICKS = 4
FULL_PICKS = 10

# Fixed logistic weights (v4, fitted offline on the practice cases).
W = {
    "log_base": 0.300,
    "g": 0.213,
    "log_mom": 0.085,
    "log_growth7": 0.031,
    "log_fav": 0.284,
    "log_sess": 0.226,
    "log_recency": 0.230,
    "log_proj": 0.344,
    "consist": 0.229,
    "log_jump": -0.135,
    "log_accel": 0.153,
    "is_launch": 0.026,
    "spike_fade": -0.229,
}
INTERCEPT = -3.821

LOG_FEATURES = [
    "log_base", "g", "log_mom", "log_growth7", "log_fav", "log_sess",
    "log_recency", "log_proj", "consist", "log_jump", "log_accel",
]


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def safe_mean(values):
    return sum(values) / len(values) if values else 0.0


def safe_median(values):
    return statistics.median(values) if values else 0.0


def bounded_log(x, lo, hi):
    """log of x clipped into [lo, hi]; never raises on bad input."""
    try:
        return math.log(clamp(float(x), lo, hi))
    except (TypeError, ValueError, OverflowError):
        return math.log(lo)


def find_input_file():
    try:
        names = sorted(os.listdir(INPUT_DIR))
    except OSError:
        return None
    for name in names:
        if name.endswith(".in"):
            return os.path.join(INPUT_DIR, name)
    return None


def load_snapshot(path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    games = data.get("games", []) if isinstance(data, dict) else []
    return games if isinstance(games, list) else []


def clean_game(raw):
    """Pull fields out of one game record with safe defaults."""
    if not isinstance(raw, dict):
        return None
    daily = raw.get("daily_visits") or []
    if not isinstance(daily, list):
        daily = []
    nums = []
    for v in daily:
        try:
            nums.append(float(v))
        except (TypeError, ValueError):
            nums.append(0.0)
    try:
        visits = int(raw.get("visits") or 0)
    except (TypeError, ValueError):
        visits = 0
    try:
        favorites = int(raw.get("favorites") or 0)
    except (TypeError, ValueError):
        favorites = 0
    try:
        session = float(raw.get("avg_session_min") or 10)
    except (TypeError, ValueError):
        session = 10.0
    if not math.isfinite(session):
        session = 10.0
    return {
        "id": str(raw.get("id", "")),
        "visits": max(0, visits),
        "favorites": max(0, favorites),
        "session": session,
        "daily": nums,
    }


def week_kind_established(games):
    """Median 7-day growth of established games; 1.0 if none qualify."""
    growths = []
    for g in games:
        d = g["daily"]
        if g["visits"] < ELIGIBLE_VISITS or len(d) < 14:
            continue
        first = safe_mean(d[:7])
        if first <= 0:
            continue
        growths.append(safe_mean(d[-7:]) / first)
    if not growths:
        return 1.0
    return statistics.median(growths)


def theil_sen_relative(d):
    """Median pairwise slope, divided by the series mean, clipped."""
    n = len(d)
    if n < 2:
        return 0.0
    slopes = []
    for i in range(n):
        di = d[i]
        for j in range(i + 1, n):
            slopes.append((d[j] - di) / (j - i))
    slope = safe_median(slopes)
    mean_d = safe_mean(d)
    if mean_d <= 0:
        return 0.0
    return clamp(slope / mean_d, -0.05, 0.25)


def features_for(g):
    """Compute the feature dict for one eligible game."""
    d = g["daily"]
    n = len(d)
    v = g["visits"]
    if n == 0:
        d = [0.0]
        n = 1

    last3 = safe_mean(d[-3:])
    last7 = safe_mean(d[-7:]) if n >= 7 else safe_mean(d)
    first7 = safe_mean(d[:7]) if n >= 7 else safe_mean(d)
    prev3 = safe_mean(d[-6:-3]) if n >= 6 else last3

    ts_rel = theil_sen_relative(d)

    peak = max(d)
    peak_idx = d.index(peak)
    faded = 1 if (peak_idx <= n - 6 and last3 < 0.7 * peak and peak > 0) else 0

    gw = clamp(ts_rel, 0.0, 0.20)
    growth_sum = 0.0
    for t in range(1, 9):
        growth_sum += (1.0 + gw) ** t
    future = last3 * (growth_sum + 22.0 * (1.0 + gw) ** 8)
    proj = (v + future) / 100000.0

    start = max(1, n - 7)
    ups = sum(1 for i in range(start, n) if d[i] > d[i - 1])
    consist = ups / max(1, n - start)

    med = safe_median(d)
    jump = last3 / med if med > 0 else 1.0
    recency = sum(d[-3:]) / v if v > 0 else 0.0

    nz = [x for x in d if x != 0]
    hist = len(nz)
    if hist < 7 and hist >= 2 and sum(d[:-1]) > 0:
        accel = d[-1] / (sum(d[-hist:-1]) / max(1, hist - 1))
    else:
        accel = 1.0

    feats = {
        "log_base": math.log1p(last3),
        "g": ts_rel,
        "log_mom": bounded_log(last3 / prev3, 0.3, 4.0) if prev3 > 0 else 0.0,
        "log_growth7": bounded_log(last7 / first7, 0.2, 8.0) if first7 > 0 else 0.0,
        "log_fav": bounded_log(g["favorites"] / v, 0.005, 0.30) if v > 0 else math.log(0.005),
        "log_sess": bounded_log(g["session"], 1.0, 40.0),
        "log_recency": bounded_log(recency, 0.001, 1.5) if v > 0 else math.log(0.001),
        "log_proj": bounded_log(proj, 0.01, 5.0),
        "consist": consist,
        "log_jump": bounded_log(jump, 0.5, 50.0),
        "log_accel": bounded_log(accel, 0.5, 8.0) if hist < 7 else 0.0,
        "is_launch": 1 if hist < 7 else 0,
        "spike_fade": faded,
    }
    return feats


def rank_games(games):
    """Return the ranked list of eligible game ids."""
    est = week_kind_established(games)
    if est < GATE_EMPTY_BELOW:
        return []
    picks = FULL_PICKS if est >= GATE_FULL_ABOVE else QUIET_PICKS

    eligible = [g for g in games if g["visits"] < ELIGIBLE_VISITS and g["id"]]
    if not eligible:
        return []

    rows = [(g["id"], features_for(g)) for g in eligible]

    # Z-score every log feature within this snapshot.
    stats = {}
    for key in LOG_FEATURES:
        col = [f[key] for _, f in rows]
        mu = safe_mean(col)
        sd = statistics.pstdev(col) if len(col) > 1 else 0.0
        stats[key] = (mu, sd if sd > 0 else 1.0)

    scored = []
    for gid, f in rows:
        total = INTERCEPT
        for key in LOG_FEATURES:
            mu, sd = stats[key]
            total += W[key] * ((f[key] - mu) / sd)
        total += W["is_launch"] * f["is_launch"]
        total += W["spike_fade"] * f["spike_fade"]
        scored.append((total, gid))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:picks]]


def write_answer(ranked, stem):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, stem + ".out")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
    return path


def main():
    stem = "answer"
    try:
        in_path = find_input_file()
        if in_path is None:
            raise FileNotFoundError("no .in file in /input")
        stem = os.path.splitext(os.path.basename(in_path))[0]
        raw_games = load_snapshot(in_path)
        games = [g for g in (clean_game(r) for r in raw_games) if g is not None]
        ranked = rank_games(games)
    except Exception:
        ranked = []
    try:
        write_answer(ranked, stem)
    except Exception:
        pass


if __name__ == "__main__":
    main()
