"""Build and order the player auction pool using role quotas across all categories."""

from __future__ import annotations

import math
import random
from typing import Any

from django.db.models import Max

from apps.players.models import Player, PlayerSeasonStat
from apps.players.services.ratings import base_price_from_rating
from apps.rooms.constants import STRUCTURED_MINIMUMS


def compute_role_quotas(settings: dict[str, Any]) -> tuple[dict[str, int], dict[str, int]]:
    """
    Return (required_by_role, quota_by_role) for the room's num_teams and team_size.
    required[role] = teams * minimum of that role for the chosen team_size
    quota[role] = ceil(required[role] * 1.25)
    """
    num_teams = int(settings.get("num_teams", 4))
    team_size = int(settings.get("team_size") or settings.get("playing_team_size") or 11)
    reqs = STRUCTURED_MINIMUMS.get(team_size, STRUCTURED_MINIMUMS[11])
    required = {r: num_teams * m for r, m in reqs.items()}
    quota = {r: math.ceil(req * 1.25) for r, req in required.items()}
    return required, quota


def _fetch_category_candidates(settings: dict[str, Any]) -> tuple[list[Player], dict[int, float]]:
    category = settings.get("pool_category", "all_time_stars")
    allowed_roles = set(settings.get("allowed_roles") or ["WK", "BAT", "AR", "BOWL"])
    excluded_ids = set(settings.get("excluded_player_ids") or [])

    qs = Player.objects.filter(role__in=allowed_roles)
    if excluded_ids:
        qs = qs.exclude(id__in=excluded_ids)

    season_rating_map: dict[int, float] = {}

    if category == "season_special":
        season = settings.get("season")
        if season:
            stats_qs = (
                PlayerSeasonStat.objects.filter(season=int(season), player__in=qs)
                .select_related("player")
                .order_by("-overall_rating")
            )
            top_n = settings.get("season_top_n")
            if top_n:
                # Fetch all season players first so role quotas can be satisfied,
                # or if top_n is larger than quota sum, slice after?
                # Wait: if Season Special Top 50 has too few ARs, we still want to
                # pull from that season's eligible players if needed, or respect top_n.
                # Let's take top_n if it satisfies quotas, else expand within that season!
                all_season = list(stats_qs)
                players = []
                for st in all_season:
                    season_rating_map[st.player_id] = st.overall_rating
                    players.append(st.player)
                return players, season_rating_map
        return list(qs.order_by("-career_rating")), season_rating_map

    if category == "random_mix":
        min_matches = int(settings.get("min_matches") or 10)
        players = list(qs.filter(career_stats__matches__gte=min_matches))
        random.shuffle(players)
        return players, season_rating_map

    if category == "emerging":
        latest = PlayerSeasonStat.objects.aggregate(m=Max("season"))["m"] or 2026
        return list(qs.filter(debut_season__gte=latest - 2).order_by("-career_rating")), season_rating_map

    if category == "custom":
        custom_ids = settings.get("custom_player_ids") or []
        return list(qs.filter(id__in=custom_ids).order_by("-career_rating")), season_rating_map

    # all_time_stars
    return list(qs.order_by("-career_rating")), season_rating_map


def build_eligible_players_with_meta(
    settings: dict[str, Any],
) -> tuple[list[Player], dict[str, Any]]:
    """
    Build a balanced, role-quota-guaranteed player pool across all categories.
    Returns (ordered_players, meta_dict) where meta_dict includes:
      - pool_size_adjusted: bool
      - effective_pool_size: int
      - required_by_role: dict
      - quota_by_role: dict
      - available_by_role: dict (all eligible in category before slicing)
    """
    category = settings.get("pool_category", "all_time_stars")
    comp_mode = settings.get("composition_mode", "structured")
    num_teams = int(settings.get("num_teams", 4))
    team_size = int(settings.get("team_size") or settings.get("playing_team_size") or 11)

    candidates, season_rating_map = _fetch_category_candidates(settings)
    available_by_role = get_role_counts_for_players(candidates)
    required_by_role, quota_by_role = compute_role_quotas(settings)

    if category == "custom":
        players = candidates
        effective_pool_size = len(players)
        pool_size_adjusted = False
    else:
        quota_sum = sum(quota_by_role.values())
        requested_pool_size = settings.get("pool_size") or int(round(num_teams * team_size * 1.25))
        effective_pool_size = max(int(requested_pool_size), quota_sum)
        pool_size_adjusted = effective_pool_size > int(requested_pool_size)

        # Group candidates by role (preserving category order: rating desc or shuffled)
        by_role: dict[str, list[Player]] = {"WK": [], "BAT": [], "AR": [], "BOWL": []}
        for p in candidates:
            if p.role in by_role:
                by_role[p.role].append(p)

        picked: list[Player] = []
        picked_ids: set[int] = set()

        # 1. Pick quota[role] best eligible players for each role first
        for role in ("WK", "BAT", "AR", "BOWL"):
            target_q = quota_by_role[role] if comp_mode == "structured" else min(quota_by_role[role], len(by_role[role]))
            for p in by_role[role][:target_q]:
                picked.append(p)
                picked_ids.add(p.id)

        # 2. Fill remaining slots up to effective_pool_size in a balanced role ratio
        remaining_needed = max(0, effective_pool_size - len(picked))
        if remaining_needed > 0:
            leftovers = {
                r: [p for p in by_role[r] if p.id not in picked_ids]
                for r in ("WK", "BAT", "AR", "BOWL")
            }
            # Balanced cycle proportional to STRUCTURED_MINIMUMS
            reqs = STRUCTURED_MINIMUMS.get(team_size, STRUCTURED_MINIMUMS[11])
            cycle: list[str] = []
            for r in ("BAT", "BOWL", "AR", "WK"):
                cycle.extend([r] * reqs[r])

            idx = 0
            stalled = 0
            while len(picked) < effective_pool_size and stalled < len(cycle) * 2:
                r = cycle[idx % len(cycle)]
                idx += 1
                if leftovers[r]:
                    p = leftovers[r].pop(0)
                    picked.append(p)
                    picked_ids.add(p.id)
                    stalled = 0
                else:
                    stalled += 1

        players = picked

    # Order according to auction_order
    order_mode = settings.get("auction_order", "role_sets")

    def rating_key(p: Player) -> float:
        return season_rating_map.get(p.id, p.career_rating)

    if order_mode == "shuffled":
        random.shuffle(players)
    elif order_mode == "rating":
        players.sort(key=rating_key, reverse=True)
    else:  # role_sets: Marquee (>=82) then BAT, AR, WK, BOWL
        marquee = sorted([p for p in players if rating_key(p) >= 82.0], key=rating_key, reverse=True)
        marquee_ids = {p.id for p in marquee}
        rest = [p for p in players if p.id not in marquee_ids]
        role_order = {"BAT": 0, "AR": 1, "WK": 2, "BOWL": 3}
        rest.sort(key=lambda p: (role_order.get(p.role, 9), -rating_key(p)))
        players = marquee + rest

    return players, {
        "pool_size_adjusted": pool_size_adjusted,
        "effective_pool_size": effective_pool_size,
        "required_by_role": required_by_role,
        "quota_by_role": quota_by_role,
        "available_by_role": available_by_role,
    }


def build_eligible_players(settings: dict[str, Any]) -> list[Player]:
    players, _ = build_eligible_players_with_meta(settings)
    return players


def get_role_counts_for_players(players: list[Player]) -> dict[str, int]:
    counts = {"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0}
    for p in players:
        if p.role in counts:
            counts[p.role] += 1
    return counts


def lot_base_price(player: Player, settings: dict[str, Any]) -> int:
    if settings.get("base_price_mode") == "flat":
        return int(settings.get("flat_base_price_lakhs") or 50)
    return player.base_price_lakhs or base_price_from_rating(player.career_rating)
