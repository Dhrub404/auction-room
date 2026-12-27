"""
Player Rating Formula (0 to 100) and Base Price Tier Mapping.

Design goals:
1. Separate batting and bowling scores using within-season percentiles so eras
   with different scoring rates (e.g., 2008 vs 2024) are compared fairly.
2. Enforce minimum-sample rules so a tiny sample (e.g., 1 match, 15 runs at
   300 SR, or 1 over for 2 wickets) cannot top the season leaderboard.
3. Combine batting and bowling for All-rounders, and credit Wicket-keepers for
   dismissals (catches + stumpings).
4. Aggregate career rating from a player's best seasons with a longevity factor.
"""

from __future__ import annotations

from typing import Iterable

# Minimum sample thresholds per season
MIN_BAT_BALLS = 60          # ~10 overs faced to qualify for full batting percentile
MIN_BOWL_BALLS = 60         # 10 overs bowled to qualify for full bowling percentile
CAREER_LONGEVITY_MATCHES = 25

# Base price tiers in Lakhs (₹2 Cr, ₹1.5 Cr, ₹1 Cr, ₹75 L, ₹50 L, ₹30 L)
BASE_PRICE_TIERS = [
    (85.0, 200),
    (75.0, 150),
    (65.0, 100),
    (55.0, 75),
    (45.0, 50),
    (0.0, 30),
]


def base_price_from_rating(rating: float) -> int:
    """Map a 0-100 rating to an IPL base price tier in Lakhs."""
    for threshold, price_lakhs in BASE_PRICE_TIERS:
        if rating >= threshold:
            return price_lakhs
    return 30


def _percentile_ranks(values: list[float], higher_is_better: bool = True) -> list[float]:
    """
    Compute 0-100 percentile rank for each value in `values`.
    Uses average rank for ties.
    """
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [50.0]

    indexed = sorted(enumerate(values), key=lambda x: x[1], reverse=not higher_is_better)
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j) / 2.0
        pct = (avg_rank / (n - 1)) * 100.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = pct
        i = j + 1
    return ranks


def compute_season_ratings(season_rows: list[dict], role_by_player: dict[str, str]) -> None:
    """
    Mutates each dict in `season_rows` (all from the SAME season) in-place,
    setting `batting_rating`, `bowling_rating`, and `overall_rating` (0-100).
    """
    if not season_rows:
        return

    # 1. Batting percentiles among qualified batters
    qual_bat_idx = [
        idx for idx, r in enumerate(season_rows) if r["balls_faced"] >= MIN_BAT_BALLS
    ]
    if qual_bat_idx:
        runs_list = [float(season_rows[i]["runs"]) for i in qual_bat_idx]
        sr_list = [float(season_rows[i]["batting_sr"]) for i in qual_bat_idx]
        avg_list = [
            float(season_rows[i]["batting_avg"])
            if season_rows[i]["batting_avg"] is not None
            else float(season_rows[i]["runs"])
            for i in qual_bat_idx
        ]
        p_runs = _percentile_ranks(runs_list, higher_is_better=True)
        p_sr = _percentile_ranks(sr_list, higher_is_better=True)
        p_avg = _percentile_ranks(avg_list, higher_is_better=True)

        composite_bat = [
            0.45 * p_runs[k] + 0.30 * p_sr[k] + 0.25 * p_avg[k]
            for k in range(len(qual_bat_idx))
        ]
        final_bat = _percentile_ranks(composite_bat, higher_is_better=True)
        for k, row_idx in enumerate(qual_bat_idx):
            season_rows[row_idx]["batting_rating"] = round(final_bat[k], 2)

    # Non-qualified batters get a sample-penalized score capped below 50
    for r in season_rows:
        if r["balls_faced"] < MIN_BAT_BALLS:
            if r["balls_faced"] == 0:
                r["batting_rating"] = 0.0
            else:
                sample_factor = r["balls_faced"] / float(MIN_BAT_BALLS)
                raw = min(100.0, (r["runs"] / 150.0) * 55.0 + (r["batting_sr"] / 160.0) * 25.0)
                r["batting_rating"] = round(min(48.0, raw * sample_factor), 2)

    # 2. Bowling percentiles among qualified bowlers
    qual_bowl_idx = [
        idx for idx, r in enumerate(season_rows) if r["balls_bowled"] >= MIN_BOWL_BALLS
    ]
    if qual_bowl_idx:
        wkts_list = [float(season_rows[i]["wickets"]) for i in qual_bowl_idx]
        econ_list = [
            float(season_rows[i]["economy"])
            if season_rows[i]["economy"] is not None
            else 12.0
            for i in qual_bowl_idx
        ]
        bsr_list = [
            float(season_rows[i]["bowling_sr"])
            if season_rows[i]["bowling_sr"] is not None
            else 60.0
            for i in qual_bowl_idx
        ]
        p_wkts = _percentile_ranks(wkts_list, higher_is_better=True)
        p_econ = _percentile_ranks(econ_list, higher_is_better=False)
        p_bsr = _percentile_ranks(bsr_list, higher_is_better=False)

        composite_bowl = [
            0.45 * p_wkts[k] + 0.35 * p_econ[k] + 0.20 * p_bsr[k]
            for k in range(len(qual_bowl_idx))
        ]
        final_bowl = _percentile_ranks(composite_bowl, higher_is_better=True)
        for k, row_idx in enumerate(qual_bowl_idx):
            season_rows[row_idx]["bowling_rating"] = round(final_bowl[k], 2)

    # Non-qualified bowlers get a sample-penalized score capped below 50
    for r in season_rows:
        if r["balls_bowled"] < MIN_BOWL_BALLS:
            if r["balls_bowled"] == 0:
                r["bowling_rating"] = 0.0
            else:
                sample_factor = r["balls_bowled"] / float(MIN_BOWL_BALLS)
                raw = min(100.0, (r["wickets"] / 6.0) * 60.0)
                r["bowling_rating"] = round(min(48.0, raw * sample_factor), 2)

    # 3. Combine into role-aware overall_rating
    for r in season_rows:
        cid = r["cricsheet_id"]
        role = role_by_player.get(cid, "BAT")
        bat = r["batting_rating"]
        bowl = r["bowling_rating"]
        dismissals = r["catches"] + (r["stumpings"] * 1.5)

        if role == "BOWL":
            overall = max(bowl, 0.85 * bowl + 0.15 * bat)
        elif role == "AR":
            high = max(bat, bowl)
            low = min(bat, bowl)
            synergy = 6.0 * (low / 100.0)
            overall = min(100.0, 0.58 * high + 0.42 * low + synergy)
        elif role == "WK":
            wk_bonus = min(8.0, dismissals * 0.45)
            overall = min(100.0, bat + wk_bonus)
        else:  # BAT
            field_bonus = min(3.0, (r["catches"] + r["run_outs"]) * 0.25)
            overall = min(100.0, max(bat, 0.90 * bat + 0.10 * bowl) + field_bonus)

        r["overall_rating"] = round(overall, 2)


def compute_career_rating(season_ratings: Iterable[float], total_matches: int) -> float:
    """
    Compute career rating (0-100) from a player's season overall_ratings.
    Uses weighted top-3 seasons + a longevity multiplier up to CAREER_LONGEVITY_MATCHES.
    """
    top = sorted(season_ratings, reverse=True)[:3]
    if not top:
        return 0.0

    weights = [0.50, 0.30, 0.20][: len(top)]
    weight_sum = sum(weights)
    weighted_peak = sum(s * w for s, w in zip(top, weights)) / weight_sum

    longevity = min(1.0, 0.55 + 0.45 * (total_matches / float(CAREER_LONGEVITY_MATCHES)))
    return round(min(100.0, weighted_peak * longevity), 2)
