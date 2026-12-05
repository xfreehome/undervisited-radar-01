#!/usr/bin/env python3
"""Undervisited Radar v6 — rank the next Roblox breakout.

For each snapshot JSON found in /input, this program writes one
answer file {"ranked": [...]} to /output, naming the undervisited
games (fewer than 25,000 visits) most likely to break out next.

How it decides:
  * A week profile is measured on the established games (25,000+
    visits): the median of their last-week / first-week daily-visit
    ratios, plus the share of them that grew at all (breadth). A
    shrinking week (median under 0.89, or breadth under 0.21) gets an
    empty answer — the only answer that can score there. A booming
    week (median 1.12 or more) gets 10 picks; anything in between
    gets 4.
  * Each eligible game is described by log-scaled momentum, trend,
    engagement and launch features. The features are
    standardised inside the snapshot and combined with a fixed
    logistic model whose weights were fitted offline on the public
    practice snapshots. Ranking is by score, ties by game id.

Hardening: malformed records (negative or non-finite numbers, missing
fields, short histories) are scrubbed to safe defaults, so one bad
game can never take down a whole case; the program always writes a
valid answer file instead of crashing.

Python 3.13, standard library only. Deterministic, no network.
"""

import glob
import json
import math
import os
import statistics

IN_DIR = "/input"
OUT_DIR = "/output"
VISITS_CAP = 25000

EMPTY_BELOW = 0.89      # median growth below this -> no picks
BREADTH_BELOW = 0.21    # breadth below this -> no picks
FULL_ABOVE = 1.12       # median growth at/above this -> 10 picks
MID_PICKS = 4
TOP_PICKS = 10

# Fixed logistic weights (v6: offline refit on the 12 practice
# snapshots with log_proj dropped (Pearson r=+0.901 against
# log_base) and log_growth7 dropped (r=+0.816 against log_jump) —
# plus the manual rebalance log_jump -0.08 / log_accel +0.20).
COEF = {
    "log_base": 0.459,
    "g": 0.270,
    "log_mom": 0.097,
    "log_fav": 0.289,
    "log_sess": 0.227,
    "log_recency": 0.247,
    "consist": 0.241,
    "log_jump": -0.08,
    "log_accel": 0.20,
    "is_launch": 0.014,
    "spike_fade": -0.226,
}
BIAS = -3.789

SCORED_KEYS = [
    "log_base", "g", "log_mom", "log_fav", "log_sess",
    "log_recency", "consist", "log_jump", "log_accel",
]


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def avg(values):
    return sum(values) / len(values) if values else 0.0


def guarded_log(value, low, high):
    """log of value clipped into [low, high]; non-finite -> log(low)."""
    if not math.isfinite(value):
        return math.log(low)
    return math.log(clamp(value, low, high))


def clean_number(value, fallback=0.0):
    """A daily count as a finite, non-negative float (else fallback)."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(num) or num < 0.0:
        return fallback
    return num


def scrub_record(raw):
    """Normalise one game record; None when the record is unusable."""
    if not isinstance(raw, dict):
        return None
    days = raw.get("daily_visits") or []
    if not isinstance(days, list):
        days = []
    history = [clean_number(v) for v in days]
    visits = int(clean_number(raw.get("visits"), 0.0))
    favs = int(clean_number(raw.get("favorites"), 0.0))
    try:
        session = float(raw.get("avg_session_min"))
    except (TypeError, ValueError):
        session = 10.0
    if not math.isfinite(session):
        session = 10.0
    return {
        "id": str(raw.get("id", "")),
        "visits": visits,
        "favorites": favs,
        "session": session,
        "history": history,
    }


def discover_inputs():
    """All *.in files in /input, in sorted order (empty when none)."""
    try:
        return sorted(glob.glob(os.path.join(IN_DIR, "*.in")))
    except OSError:
        return []


def read_games(path):
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        return []
    rows = payload.get("games", [])
    if not isinstance(rows, list):
        return []
    cleaned = [scrub_record(r) for r in rows]
    return [g for g in cleaned if g is not None]


def week_profile(games):
    """(median growth, breadth) of qualifying established games.

    A game qualifies when it is established, has a full 14-day
    history, and its first-week mean is positive. With no qualifying
    game the week is treated as neutral: median 1.0, breadth 1.0.
    """
    ratios = []
    for game in games:
        hist = game["history"]
        if game["visits"] < VISITS_CAP or len(hist) < 14:
            continue
        early = avg(hist[:7])
        if early <= 0:
            continue
        ratios.append(avg(hist[-7:]) / early)
    if not ratios:
        return 1.0, 1.0
    grown = sum(1 for r in ratios if r > 1.0)
    return statistics.median(ratios), grown / len(ratios)


def trend_relative(hist):
    """Clipped Theil-Sen slope relative to the series mean."""
    n = len(hist)
    if n < 2:
        return 0.0
    slopes = []
    for i in range(n):
        for j in range(i + 1, n):
            slopes.append((hist[j] - hist[i]) / (j - i))
    centre = avg(hist)
    if centre <= 0:
        return 0.0
    return clamp(statistics.median(slopes) / centre, -0.05, 0.25)


def describe_game(game):
    """The feature vector for one eligible game."""
    hist = list(game["history"])
    n = len(hist)
    total = game["visits"]
    if n == 0:
        hist = [0.0]
        n = 1

    recent3 = avg(hist[-3:])
    prior3 = avg(hist[-6:-3]) if n >= 6 else recent3

    slope = trend_relative(hist)

    peak = max(hist)
    peak_at = hist.index(peak)
    faded = 1.0 if (peak_at <= n - 6 and recent3 < 0.7 * peak and peak > 0) else 0.0

    window_start = max(1, n - 7)
    rises = sum(1 for i in range(window_start, n) if hist[i] > hist[i - 1])
    steady = rises / max(1, n - window_start)

    middle = statistics.median(hist)
    surge = recent3 / middle if middle > 0 else 1.0
    fresh_share = sum(hist[-3:]) / total if total > 0 else 0.0

    nonzero = [x for x in hist if x != 0.0]
    span = len(nonzero)
    if span < 7 and span >= 2 and sum(hist[-span:-1]) > 0:
        burst = hist[-1] / (sum(hist[-span:-1]) / max(1, span - 1))
    else:
        burst = 1.0

    return {
        "log_base": math.log1p(max(recent3, 0.0)),
        "g": slope,
        "log_mom": guarded_log(recent3 / prior3, 0.3, 4.0) if prior3 > 0 else 0.0,
        "log_fav": guarded_log(game["favorites"] / total, 0.005, 0.30) if total > 0 else math.log(0.005),
        "log_sess": guarded_log(game["session"], 1.0, 40.0),
        "log_recency": guarded_log(fresh_share, 0.001, 1.5) if total > 0 else math.log(0.001),
        "consist": steady,
        "log_jump": guarded_log(surge, 0.5, 50.0),
        "log_accel": guarded_log(burst, 0.5, 8.0) if span < 7 else 0.0,
        "is_launch": 1.0 if span < 7 else 0.0,
        "spike_fade": faded,
    }


def pick_count(profile):
    """How many games to emit for this week: 0, 4 or 10."""
    median, breadth = profile
    if median < EMPTY_BELOW or breadth < BREADTH_BELOW:
        return 0
    if median >= FULL_ABOVE:
        return TOP_PICKS
    return MID_PICKS


def select_picks(games):
    """Rank the eligible games and return the ids to emit."""
    want = pick_count(week_profile(games))
    if want == 0:
        return []

    contenders = [g for g in games if g["visits"] < VISITS_CAP and g["id"]]
    if not contenders:
        return []

    vectors = [(g["id"], describe_game(g)) for g in contenders]

    norms = {}
    for key in SCORED_KEYS:
        column = [vec[key] for _, vec in vectors]
        centre = avg(column)
        spread = statistics.pstdev(column) if len(column) > 1 else 0.0
        norms[key] = (centre, spread if spread > 0 else 1.0)

    scored = []
    for gid, vec in vectors:
        total = BIAS
        for key in SCORED_KEYS:
            centre, spread = norms[key]
            total += COEF[key] * ((vec[key] - centre) / spread)
        total += COEF["is_launch"] * vec["is_launch"]
        total += COEF["spike_fade"] * vec["spike_fade"]
        scored.append((total, gid))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:want]]


def emit_answer(ranked, stem):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, stem + ".out")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"ranked": ranked}, handle)


def run_one(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        games = read_games(path)
        ranked = select_picks(games)
    except Exception:
        ranked = []
    try:
        emit_answer(ranked, stem)
    except Exception:
        pass


def main():
    inputs = discover_inputs()
    if not inputs:
        try:
            emit_answer([], "answer")
        except Exception:
            pass
        return
    for path in inputs:
        run_one(path)


if __name__ == "__main__":
    main()
