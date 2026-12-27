"""Post-auction team scoring (0-100), Playing XI validation, and auction awards."""

from __future__ import annotations

from typing import Any

from django.db.models import Count

from apps.auction.models import AuctionLot
from apps.auction.services.composition import get_team_size
from apps.rooms.constants import STRUCTURED_MINIMUMS
from apps.rooms.models import Room, Team


def score_team(team: Team, squad_lots: list[AuctionLot], settings: dict[str, Any]) -> dict[str, Any]:
    """Compute 0-100 team score and breakdown for a team."""
    playing_size = get_team_size(settings)
    xi_ids = set(team.playing_xi_ids or [])

    if xi_ids:
        xi_lots = [l for l in squad_lots if l.player_id in xi_ids]
    else:
        # Default to top-rated players up to playing_size
        xi_lots = sorted(squad_lots, key=lambda l: l.player.career_rating, reverse=True)[:playing_size]

    if not xi_lots:
        return {
            "total_score": 0.0,
            "player_quality": 0.0,
            "balance": 0.0,
            "captaincy": 0.0,
        }

    # 1. Player Quality (0-70)
    avg_rating = sum(l.player.career_rating for l in xi_lots) / len(xi_lots)
    # Penalize if XI is incomplete
    completeness = min(1.0, len(xi_lots) / float(playing_size))
    player_quality = round((avg_rating / 100.0) * 70.0 * completeness, 2)

    # 2. Balance (0-20)
    role_counts = {"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0}
    for l in xi_lots:
        role_counts[l.player.role] = role_counts.get(l.player.role, 0) + 1

    reqs = STRUCTURED_MINIMUMS.get(playing_size, STRUCTURED_MINIMUMS[11])
    met_roles = sum(1 for r, m in reqs.items() if role_counts.get(r, 0) >= m)
    role_score = (met_roles / 4.0) * 12.0
    bowling_options = role_counts["BOWL"] + role_counts["AR"]
    bowling_score = min(8.0, (bowling_options / max(4, playing_size // 2)) * 8.0)
    balance = round(role_score + bowling_score, 2)

    # 3. Captaincy (0-10)
    cap_lot = next((l for l in xi_lots if l.player_id == team.captain_id), None)
    vc_lot = next((l for l in xi_lots if l.player_id == team.vice_captain_id), None)
    cap_rating = cap_lot.player.career_rating if cap_lot else avg_rating * 0.7
    vc_rating = vc_lot.player.career_rating if vc_lot else avg_rating * 0.7
    captaincy = round(((cap_rating * 0.6 + vc_rating * 0.4) / 100.0) * 10.0, 2)

    total = round(min(100.0, player_quality + balance + captaincy), 2)
    return {
        "total_score": total,
        "player_quality": player_quality,
        "balance": balance,
        "captaincy": captaincy,
    }


def build_results_payload(room: Room) -> dict[str, Any]:
    teams = list(room.teams.all())
    sold_lots = list(
        AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD)
        .select_related("player", "sold_to")
        .annotate(bid_count=Count("bids"))
    )

    lots_by_team: dict[str, list[AuctionLot]] = {str(t.id): [] for t in teams}
    for lot in sold_lots:
        if lot.sold_to_id:
            lots_by_team.setdefault(str(lot.sold_to_id), []).append(lot)

    team_results = []
    for t in teams:
        t_lots = lots_by_team.get(str(t.id), [])
        breakdown = score_team(t, t_lots, room.settings)
        squad = [
            {
                "player_id": l.player_id,
                "name": l.player.name,
                "role": l.player.role,
                "is_overseas": l.player.is_overseas,
                "career_rating": l.player.career_rating,
                "sold_price": l.sold_price,
                "is_auto_assigned": l.is_auto_assigned,
            }
            for l in sorted(t_lots, key=lambda x: -(x.sold_price or 0))
        ]
        team_results.append(
            {
                "team_id": str(t.id),
                "name": t.name,
                "color": t.color,
                "purse_remaining": t.purse_remaining,
                "squad_count": t.squad_count,
                "overseas_count": t.overseas_count,
                "role_counts": t.role_counts,
                "playing_xi_ids": t.playing_xi_ids or [],
                "bowler_ids": t.bowler_ids or [],
                "captain_id": t.captain_id,
                "vice_captain_id": t.vice_captain_id,
                "titles_won": t.titles_won,
                "is_champion": t.is_champion,
                "score": breakdown,
                "squad": squad,
            }
        )

    team_results.sort(key=lambda x: x["score"]["total_score"], reverse=True)

    # Awards
    paid_lots = [l for l in sold_lots if not l.is_auto_assigned and (l.sold_price or 0) > 0]
    most_expensive = max(paid_lots, key=lambda l: l.sold_price or 0, default=None)
    best_value = max(
        paid_lots,
        key=lambda l: l.player.career_rating / max(0.3, (l.sold_price or 30) / 100.0),
        default=None,
    )
    biggest_war = max(paid_lots, key=lambda l: getattr(l, "bid_count", 0), default=None)

    def _award(lot: AuctionLot | None, extra: dict | None = None):
        if not lot:
            return None
        return {
            "player_id": lot.player_id,
            "player_name": lot.player.name,
            "role": lot.player.role,
            "career_rating": lot.player.career_rating,
            "sold_price": lot.sold_price,
            "team_name": lot.sold_to.name if lot.sold_to else None,
            "team_color": lot.sold_to.color if lot.sold_to else None,
            **(extra or {}),
        }

    return {
        "room": {
            "code": room.code,
            "status": room.status,
            "settings": room.settings,
            "lineup_deadline": room.lineup_deadline.isoformat() if room.lineup_deadline else None,
            "title_history": room.title_history or [],
            "host_team_id": str(room.host_team_id) if room.host_team_id else None,
        },
        "leaderboard": team_results,
        "awards": {
            "most_expensive_buy": _award(most_expensive),
            "best_value_buy": _award(best_value),
            "biggest_bidding_war": _award(
                biggest_war,
                {"bid_count": getattr(biggest_war, "bid_count", 0)} if biggest_war else None,
            ),
        },
    }
