"""Room settings validation and pool feasibility checks."""

from __future__ import annotations

from typing import Any

from apps.rooms.constants import (
    ALLOWED_TIMERS,
    MAX_PURSE_LAKHS,
    MAX_PLAYING_SIZE,
    MAX_SQUAD_CAP,
    MAX_TEAMS,
    MIN_PLAYING_SIZE,
    MIN_PURSE_LAKHS,
    MIN_TEAMS,
    STRUCTURED_MINIMUMS,
)


def default_room_settings() -> dict[str, Any]:
    return {
        "num_teams": 4,
        "bid_timer": 15,
        "playing_team_size": 11,
        "max_squad_size": 15,
        "purse_lakhs": 12000,  # ₹120 Cr
        "pool_category": "all_time_stars",
        "season": None,
        "season_top_n": None,
        "min_matches": 10,
        "pool_size": None,  # defaults to num_teams * max_squad_size * 1.25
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
    Validate room settings against Section 4 rules (including 2-15 teams)
    and optional `eligible_role_counts` ({"WK": n, "BAT": n, "AR": n, "BOWL": n}).
    Returns (is_valid, errors, normalized_settings).
    """
    settings = {**default_room_settings(), **raw_settings}
    errors: list[str] = []

    num_teams = settings.get("num_teams")
    if not isinstance(num_teams, int) or isinstance(num_teams, bool) or not (MIN_TEAMS <= num_teams <= MAX_TEAMS):
        errors.append(f"Number of teams must be between {MIN_TEAMS} and {MAX_TEAMS}.")

    bid_timer = settings.get("bid_timer")
    if bid_timer not in ALLOWED_TIMERS:
        errors.append(f"Bid timer must be one of {ALLOWED_TIMERS} seconds.")

    playing_size = settings.get("playing_team_size")
    if not isinstance(playing_size, int) or not (MIN_PLAYING_SIZE <= playing_size <= MAX_PLAYING_SIZE):
        errors.append(f"Playing team size must be between {MIN_PLAYING_SIZE} and {MAX_PLAYING_SIZE}.")

    max_squad = settings.get("max_squad_size")
    if (
        not isinstance(max_squad, int)
        or not isinstance(playing_size, int)
        or not (playing_size <= max_squad <= MAX_SQUAD_CAP)
    ):
        errors.append(f"Maximum squad size must be between playing team size and {MAX_SQUAD_CAP}.")

    purse = settings.get("purse_lakhs")
    if not isinstance(purse, int) or not (MIN_PURSE_LAKHS <= purse <= MAX_PURSE_LAKHS):
        errors.append("Purse per team must be between ₹20 Cr and ₹200 Cr.")

    comp_mode = settings.get("composition_mode")
    if comp_mode not in ("structured", "all_mixed"):
        errors.append("Team composition must be 'structured' or 'all_mixed'.")

    if not errors:
        min_needed = num_teams * playing_size
        pool_size = settings.get("pool_size")
        if pool_size is None:
            pool_size = int(round(num_teams * max_squad * 1.25))
            settings["pool_size"] = pool_size

        if not isinstance(pool_size, int) or pool_size < min_needed:
            errors.append(
                f"Pool size ({pool_size}) must be at least {min_needed} "
                f"({num_teams} teams × {playing_size} playing slots)."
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
                reqs = STRUCTURED_MINIMUMS[playing_size]
                for role, per_team_min in reqs.items():
                    needed_role = per_team_min * num_teams
                    available_role = eligible_role_counts.get(role, 0)
                    if available_role < needed_role:
                        errors.append(
                            f"Not enough {role} players ({available_role}) for {num_teams} teams "
                            f"in Structured mode (need {needed_role})."
                        )

    return (len(errors) == 0, errors, settings)
