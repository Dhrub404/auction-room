"""Room settings validation and pool feasibility checks."""

from __future__ import annotations

from typing import Any

from apps.rooms.constants import (
    ALLOWED_TIMERS,
    MAX_PURSE_LAKHS,
    MAX_TEAM_SIZE,
    MAX_TEAMS,
    MIN_PURSE_LAKHS,
    MIN_TEAM_SIZE,
    MIN_TEAMS,
    STRUCTURED_MINIMUMS,
)


def default_room_settings() -> dict[str, Any]:
    return {
        "num_teams": 4,
        "bid_timer": 15,
        "team_size": 11,
        "purse_lakhs": 12000,  # ₹120 Cr
        "pool_category": "all_time_stars",
        "season": None,
        "season_top_n": None,
        "min_matches": 10,
        "pool_size": None,  # defaults to num_teams * team_size * 1.25
        "composition_mode": "structured",
        "auction_order": "role_sets",
        "base_price_mode": "auto",
        "flat_base_price_lakhs": 50,
        "bid_increment_mode": "auto",
        "fixed_increment_lakhs": 10,
        "unsold_round": True,
        "overseas_limit": False,
        "spectators_enabled": True,
        "chat_enabled": True,
        "sound_enabled": True,
        "excluded_player_ids": [],
        "custom_player_ids": [],
        "allowed_roles": ["WK", "BAT", "AR", "BOWL"],
    }


def validate_room_settings(
    raw_settings: dict[str, Any],
    eligible_role_counts: dict[str, int] | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    """
    Validate room settings against Section 4 rules (2-15 teams, 5-11 team size, no bench)
    and optional `eligible_role_counts` ({"WK": n, "BAT": n, "AR": n, "BOWL": n}).
    """
    settings = {**default_room_settings(), **raw_settings}
    # Support legacy key if passed
    if "team_size" not in raw_settings and "playing_team_size" in raw_settings:
        settings["team_size"] = raw_settings["playing_team_size"]

    errors: list[str] = []

    num_teams = settings.get("num_teams")
    if not isinstance(num_teams, int) or isinstance(num_teams, bool) or not (MIN_TEAMS <= num_teams <= MAX_TEAMS):
        errors.append(f"Number of teams must be between {MIN_TEAMS} and {MAX_TEAMS}.")

    bid_timer = settings.get("bid_timer")
    if bid_timer not in ALLOWED_TIMERS:
        errors.append(f"Bid timer must be one of {ALLOWED_TIMERS} seconds.")

    team_size = settings.get("team_size")
    if not isinstance(team_size, int) or isinstance(team_size, bool) or not (MIN_TEAM_SIZE <= team_size <= MAX_TEAM_SIZE):
        errors.append(f"Team size must be between {MIN_TEAM_SIZE} and {MAX_TEAM_SIZE}.")

    purse = settings.get("purse_lakhs")
    if not isinstance(purse, int) or not (MIN_PURSE_LAKHS <= purse <= MAX_PURSE_LAKHS):
        errors.append("Purse per team must be between ₹20 Cr and ₹200 Cr.")

    comp_mode = settings.get("composition_mode")
    if comp_mode not in ("structured", "all_mixed"):
        errors.append("Team composition must be 'structured' or 'all_mixed'.")

    if not errors:
        min_needed = num_teams * team_size
        pool_size = settings.get("pool_size")
        if pool_size is None:
            pool_size = int(round(num_teams * team_size * 1.25))
            settings["pool_size"] = pool_size

        if not isinstance(pool_size, int) or pool_size < min_needed:
            errors.append(
                f"Pool size ({pool_size}) must be at least {min_needed} "
                f"({num_teams} teams × {team_size} players)."
            )

        if eligible_role_counts is not None:
            total_eligible = sum(eligible_role_counts.values())
            if total_eligible < min_needed:
                errors.append(
                    f"Eligible player pool has {total_eligible} players, "
                    f"but at least {min_needed} are needed to fill all teams."
                )
            elif total_eligible < pool_size:
                errors.append(
                    f"Requested pool size ({pool_size}) exceeds eligible players ({total_eligible})."
                )

            if comp_mode == "structured":
                reqs = STRUCTURED_MINIMUMS[team_size]
                for role, per_team_min in reqs.items():
                    needed_role = per_team_min * num_teams
                    available_role = eligible_role_counts.get(role, 0)
                    if available_role < needed_role:
                        errors.append(
                            f"Not enough {role} players ({available_role}) for {num_teams} teams "
                            f"in Structured mode (need {needed_role})."
                        )

    return (len(errors) == 0, errors, settings)
