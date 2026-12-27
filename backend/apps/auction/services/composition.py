"""Pure auction rules: bid increments, reserve checks, and composition limits."""

from __future__ import annotations

from typing import Any

from apps.rooms.constants import OVERSEAS_MAX_PER_TEAM, STRUCTURED_MINIMUMS


def next_bid_increment(current_bid_lakhs: int, settings: dict[str, Any]) -> int:
    """Return bid increment in Lakhs for the given current bid."""
    if settings.get("bid_increment_mode") == "fixed":
        return int(settings.get("fixed_increment_lakhs") or 10)

    if current_bid_lakhs < 100:       # Below ₹1 Cr
        return 5
    if current_bid_lakhs < 200:       # ₹1 Cr to below ₹2 Cr
        return 10
    if current_bid_lakhs < 500:       # ₹2 Cr to below ₹5 Cr
        return 20
    return 25                         # ₹5 Cr and above


def next_valid_bid(
    current_bid_lakhs: int | None,
    base_price_lakhs: int,
    settings: dict[str, Any],
) -> int:
    """First bid equals base price; subsequent bids add one increment."""
    if current_bid_lakhs is None:
        return base_price_lakhs
    return current_bid_lakhs + next_bid_increment(current_bid_lakhs, settings)


def get_team_size(settings: dict[str, Any]) -> int:
    return int(settings.get("team_size") or settings.get("playing_team_size") or 11)


def min_reserve_needed_lakhs(
    squad_count_after_buy: int,
    settings: dict[str, Any],
) -> int:
    """
    Minimum purse (in Lakhs) a team must retain after this buy so it can still
    fill its remaining `team_size` slots at minimum base price.
    """
    team_size = get_team_size(settings)
    slots_left = max(0, team_size - squad_count_after_buy)
    if settings.get("base_price_mode") == "flat":
        min_slot_price = int(settings.get("flat_base_price_lakhs") or 50)
    else:
        min_slot_price = 30  # Lowest auto base-price tier (₹30 L)
    return slots_left * min_slot_price


def check_bid_eligibility(
    team_id: str,
    team_purse: int,
    team_squad_count: int,
    team_overseas_count: int,
    team_role_counts: dict[str, int],
    player_role: str,
    player_is_overseas: bool,
    bid_amount: int,
    leading_team_id: str | None,
    settings: dict[str, Any],
) -> tuple[bool, str | None]:
    """
    Check if a team is allowed to place `bid_amount` on this player.
    Returns (is_eligible, disabled_reason_or_none).
    """
    if leading_team_id and str(leading_team_id) == str(team_id):
        return False, "Already leading"

    team_size = get_team_size(settings)
    if team_squad_count >= team_size:
        return False, "Team is full"

    if bid_amount > team_purse:
        return False, "Exceeds remaining purse"

    if settings.get("overseas_limit") and player_is_overseas:
        if team_overseas_count >= OVERSEAS_MAX_PER_TEAM:
            return False, f"Overseas limit ({OVERSEAS_MAX_PER_TEAM}) reached"

    reserve = min_reserve_needed_lakhs(team_squad_count + 1, settings)
    if team_purse - bid_amount < reserve:
        return False, f"Must reserve ₹{reserve}L for remaining slots"

    if settings.get("composition_mode") == "structured":
        reqs = STRUCTURED_MINIMUMS.get(team_size, STRUCTURED_MINIMUMS[11])
        counts_after = {
            r: int(team_role_counts.get(r, 0)) for r in ("WK", "BAT", "AR", "BOWL")
        }
        counts_after[player_role] = counts_after.get(player_role, 0) + 1

        total_still_needed = sum(
            max(0, reqs[r] - counts_after.get(r, 0)) for r in reqs
        )
        remaining_slots = team_size - (team_squad_count + 1)
        if total_still_needed > remaining_slots:
            return False, "Breaks structured composition"

    return True, None
