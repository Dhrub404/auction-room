"""Build and order the player auction pool according to Section 4 & 5 settings."""

from __future__ import annotations

import random
from typing import Any

from django.db.models import Max

from apps.players.models import Player, PlayerSeasonStat
from apps.players.services.ratings import base_price_from_rating


def build_eligible_players(settings: dict[str, Any]) -> list[Player]:
    """
    Return the ordered list of Player objects matching the room's pool category,
    role filters, exclusions, pool_size, and auction_order.
    """
    category = settings.get("pool_category", "all_time_stars")
    allowed_roles = set(settings.get("allowed_roles") or ["WK", "BAT", "AR", "BOWL"])
    excluded_ids = set(settings.get("excluded_player_ids") or [])
    pool_size = settings.get("pool_size")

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
                stats_qs = stats_qs[: int(top_n)]
            players = []
            for st in stats_qs:
                season_rating_map[st.player_id] = st.overall_rating
                players.append(st.player)
        else:
            players = list(qs.order_by("-career_rating"))
    elif category == "random_mix":
        min_matches = int(settings.get("min_matches") or 10)
        players = list(qs.filter(career_stats__matches__gte=min_matches))
        random.shuffle(players)
    elif category == "emerging":
        latest = PlayerSeasonStat.objects.aggregate(m=Max("season"))["m"] or 2026
        players = list(qs.filter(debut_season__gte=latest - 2).order_by("-career_rating"))
    elif category == "custom":
        custom_ids = settings.get("custom_player_ids") or []
        players = list(qs.filter(id__in=custom_ids).order_by("-career_rating"))
    else:  # all_time_stars
        players = list(qs.order_by("-career_rating"))

    if pool_size and category != "custom":
        players = players[: int(pool_size)]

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
