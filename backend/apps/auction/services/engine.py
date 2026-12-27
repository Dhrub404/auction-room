"""Transactional auction engine (plain service layer, separate from WS consumers)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.auction.models import ActivityLog, AuctionLot, Bid
from apps.auction.services.composition import (
    check_bid_eligibility,
    get_team_size,
    next_valid_bid,
)
from apps.players.models import Player
from apps.players.serializers import PlayerDetailSerializer
from apps.rooms.constants import OVERSEAS_MAX_PER_TEAM, STRUCTURED_MINIMUMS
from apps.rooms.models import Room, Team
from apps.rooms.serializers import TeamSerializer
from apps.rooms.services.pool_builder import build_eligible_players, lot_base_price


class AuctionError(Exception):
    def __init__(self, message: str, code: str = "AUCTION_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


def _serialize_lot(lot: AuctionLot | None, settings: dict[str, Any]) -> dict[str, Any] | None:
    if lot is None:
        return None
    next_bid = next_valid_bid(lot.current_bid, lot.base_price, settings)
    bids = [
        {
            "id": b.id,
            "team_id": str(b.team_id),
            "team_name": b.team.name,
            "team_color": b.team.color,
            "amount": b.amount,
            "created_at": b.created_at.isoformat(),
        }
        for b in lot.bids.select_related("team").order_by("-created_at")[:15]
    ]
    return {
        "id": str(lot.id),
        "order_index": lot.order_index,
        "round_number": lot.round_number,
        "base_price": lot.base_price,
        "status": lot.status,
        "current_bid": lot.current_bid,
        "next_bid_amount": next_bid,
        "leading_team_id": str(lot.leading_team_id) if lot.leading_team_id else None,
        "sold_price": lot.sold_price,
        "sold_to_id": str(lot.sold_to_id) if lot.sold_to_id else None,
        "passed_team_ids": lot.passed_team_ids or [],
        "bid_deadline": lot.bid_deadline.isoformat() if lot.bid_deadline else None,
        "player": PlayerDetailSerializer(lot.player).data,
        "bids": bids,
    }


def get_room_snapshot(room_code: str, my_team_id: str | None = None) -> dict[str, Any]:
    room = Room.objects.prefetch_related("teams").get(code=room_code.upper())
    active_lot = (
        AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_ACTIVE)
        .select_related("player", "leading_team", "sold_to")
        .prefetch_related("player__season_stats")
        .first()
    )
    upcoming = [
        {
            "id": str(l.id),
            "player_id": l.player_id,
            "name": l.player.name,
            "role": l.player.role,
            "is_overseas": l.player.is_overseas,
            "career_rating": l.player.career_rating,
            "base_price": l.base_price,
        }
        for l in AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_UPCOMING)
        .select_related("player")
        .order_by("round_number", "order_index")[:10]
    ]
    recent_logs = [
        {
            "id": log.id,
            "event_type": log.event_type,
            "team_id": str(log.team_id) if log.team_id else None,
            "team_name": log.team.name if log.team else None,
            "team_color": log.team.color if log.team else None,
            "message": log.message,
            "created_at": log.created_at.isoformat(),
        }
        for log in ActivityLog.objects.filter(room=room).select_related("team")[:40]
    ]
    sold_lots = [
        {
            "id": str(l.id),
            "player_id": l.player_id,
            "player_name": l.player.name,
            "role": l.player.role,
            "is_overseas": l.player.is_overseas,
            "sold_price": l.sold_price,
            "sold_to_id": str(l.sold_to_id) if l.sold_to_id else None,
            "is_auto_assigned": l.is_auto_assigned,
        }
        for l in AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD)
        .select_related("player")
        .order_by("-ended_at")
    ]
    unsold_lots = [
        {
            "id": str(l.id),
            "player_id": l.player_id,
            "player_name": l.player.name,
            "role": l.player.role,
            "base_price": l.base_price,
        }
        for l in AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_UNSOLD)
        .select_related("player")
        .order_by("order_index")
    ]

    return {
        "room": {
            "id": str(room.id),
            "code": room.code,
            "status": room.status,
            "settings": room.settings,
            "host_team_id": str(room.host_team_id) if room.host_team_id else None,
            "unsold_round_started": room.unsold_round_started,
        },
        "teams": TeamSerializer(room.teams.all(), many=True).data,
        "current_lot": _serialize_lot(active_lot, room.settings),
        "upcoming": upcoming,
        "sold_lots": sold_lots,
        "unsold_lots": unsold_lots,
        "recent_feed": list(reversed(recent_logs)),
        "my_team_id": my_team_id,
        "is_host": bool(my_team_id and room.host_team_id and str(room.host_team_id) == str(my_team_id)),
        "server_time": timezone.now().isoformat(),
    }


def _activate_next_or_finish(room: Room) -> dict[str, Any]:
    """
    Activate next UPCOMING lot, or start unsold round, or finish & auto-fill.
    Must be called inside transaction.atomic() with room locked.
    """
    teams = list(Team.objects.select_for_update().filter(room=room))
    team_size = get_team_size(room.settings)

    # End immediately if all teams are full
    if teams and all(t.squad_count >= team_size for t in teams):
        return _finish_auction(room, teams)

    next_lot = (
        AuctionLot.objects.select_for_update()
        .filter(room=room, status=AuctionLot.STATUS_UPCOMING)
        .select_related("player")
        .order_by("round_number", "order_index")
        .first()
    )

    if next_lot:
        timer_sec = int(room.settings.get("bid_timer", 15))
        now = timezone.now()
        next_lot.status = AuctionLot.STATUS_ACTIVE
        next_lot.started_at = now
        next_lot.bid_deadline = now + timedelta(seconds=timer_sec)
        next_lot.save(update_fields=["status", "started_at", "bid_deadline"])
        return {"action": "NEXT_LOT", "lot": _serialize_lot(next_lot, room.settings)}

    # Check if unsold round should start
    if room.settings.get("unsold_round") and not room.unsold_round_started:
        unsold = list(
            AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_UNSOLD)
            .select_related("player")
            .order_by("order_index")
        )
        has_open_slots = any(t.squad_count < team_size for t in teams)
        if unsold and has_open_slots:
            room.unsold_round_started = True
            room.save(update_fields=["unsold_round_started"])
            new_lots = []
            for idx, old_lot in enumerate(unsold):
                reduced_bp = max(30, int(round((old_lot.base_price * 0.5) / 5.0) * 5))
                new_lots.append(
                    AuctionLot(
                        room=room,
                        player=old_lot.player,
                        order_index=idx,
                        round_number=2,
                        base_price=reduced_bp,
                        status=AuctionLot.STATUS_UPCOMING,
                    )
                )
            AuctionLot.objects.bulk_create(new_lots)
            ActivityLog.objects.create(
                room=room,
                event_type=ActivityLog.TYPE_SYSTEM,
                message=f"Unsold round started with {len(new_lots)} players at reduced base prices!",
            )
            first_r2 = (
                AuctionLot.objects.select_for_update()
                .filter(room=room, status=AuctionLot.STATUS_UPCOMING, round_number=2)
                .select_related("player")
                .order_by("order_index")
                .first()
            )
            timer_sec = int(room.settings.get("bid_timer", 15))
            now = timezone.now()
            first_r2.status = AuctionLot.STATUS_ACTIVE
            first_r2.started_at = now
            first_r2.bid_deadline = now + timedelta(seconds=timer_sec)
            first_r2.save(update_fields=["status", "started_at", "bid_deadline"])
            return {
                "action": "UNSOLD_ROUND_STARTED",
                "lot_count": len(new_lots),
                "lot": _serialize_lot(first_r2, room.settings),
            }

    return _finish_auction(room, teams)


def _finish_auction(room: Room, teams: list[Team]) -> dict[str, Any]:
    """
    Finish auction and run turn-based automatic allocation (fewest players first)
    until every team has exactly `team_size` players.
    """
    team_size = get_team_size(room.settings)
    comp_mode = room.settings.get("composition_mode", "structured")
    overseas_limit = bool(room.settings.get("overseas_limit", False))
    reqs = STRUCTURED_MINIMUMS.get(team_size, STRUCTURED_MINIMUMS[11])

    # Pool of unbought lots (unsold, skipped, upcoming), sorted best-rated first
    candidate_lots = list(
        AuctionLot.objects.select_for_update()
        .filter(
            room=room,
            status__in=[
                AuctionLot.STATUS_UNSOLD,
                AuctionLot.STATUS_SKIPPED,
                AuctionLot.STATUS_UPCOMING,
            ],
        )
        .select_related("player")
        .order_by("-player__career_rating", "order_index")
    )
    # Deduplicate by player_id (round 1 + round 2 unsold may share player)
    seen_pids = set(
        AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD).values_list(
            "player_id", flat=True
        )
    )
    unique_candidates: list[AuctionLot] = []
    for l in candidate_lots:
        if l.player_id not in seen_pids:
            seen_pids.add(l.player_id)
            unique_candidates.append(l)

    auto_assigned = []

    def _missing_roles(team: Team) -> set[str]:
        if comp_mode != "structured":
            return {"WK", "BAT", "AR", "BOWL"}
        rc = team.role_counts or {}
        return {r for r, min_req in reqs.items() if int(rc.get(r, 0)) < min_req}

    def _fits_overseas(team: Team, player: Player) -> bool:
        if not overseas_limit or not player.is_overseas:
            return True
        return team.overseas_count < OVERSEAS_MAX_PER_TEAM

    def _pick_lot_for_team(team: Team) -> AuctionLot | None:
        missing = _missing_roles(team)
        # 1. Prefer best-rated player filling a missing role and fitting overseas limit
        if missing:
            for idx, l in enumerate(unique_candidates):
                if l.player.role in missing and _fits_overseas(team, l.player):
                    return unique_candidates.pop(idx)
        # 2. Fallback: best-rated player fitting overseas limit
        for idx, l in enumerate(unique_candidates):
            if _fits_overseas(team, l.player):
                return unique_candidates.pop(idx)
        # 3. Last resort if pool exhausted: query DB for any unsold player
        extra = (
            Player.objects.exclude(id__in=seen_pids)
            .order_by("-career_rating")
        )
        for p in extra:
            if (not missing or p.role in missing) and _fits_overseas(team, p):
                seen_pids.add(p.id)
                return AuctionLot.objects.create(
                    room=room,
                    player=p,
                    order_index=9999,
                    round_number=3,
                    base_price=lot_base_price(p, room.settings),
                    status=AuctionLot.STATUS_UNSOLD,
                )
        return None

    # Teams take turns, fewest players first
    while True:
        incomplete = [t for t in teams if t.squad_count < team_size]
        if not incomplete:
            break
        incomplete.sort(key=lambda t: (t.squad_count, t.joined_at))
        team = incomplete[0]

        lot = _pick_lot_for_team(team)
        if not lot:
            break

        charge = min(lot.base_price, team.purse_remaining)
        lot.status = AuctionLot.STATUS_SOLD
        lot.sold_to = team
        lot.sold_price = charge
        lot.is_auto_assigned = True
        lot.ended_at = timezone.now()
        lot.save()

        team.purse_remaining -= charge
        team.squad_count += 1
        if lot.player.is_overseas:
            team.overseas_count += 1
        rc = dict(team.role_counts or {})
        rc[lot.player.role] = rc.get(lot.player.role, 0) + 1
        team.role_counts = rc
        team.save()

        auto_assigned.append(
            {
                "team_id": str(team.id),
                "player_name": lot.player.name,
                "price": charge,
            }
        )

    room.status = Room.STATUS_FINISHED
    room.lineup_deadline = timezone.now() + timedelta(seconds=60)
    room.save(update_fields=["status", "lineup_deadline", "last_activity_at"])
    ActivityLog.objects.create(
        room=room,
        event_type=ActivityLog.TYPE_SYSTEM,
        message="Auction finished! All teams completed.",
    )
    return {"action": "FINISHED", "auto_assigned": auto_assigned}


def start_auction(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can start the auction.", "FORBIDDEN")
        if room.status != Room.STATUS_LOBBY:
            raise AuctionError("Auction has already started.", "INVALID_STATE")
        if room.teams.count() < 2:
            raise AuctionError("At least 2 teams are required to start.", "MIN_TEAMS")

        players = build_eligible_players(room.settings)
        lots = [
            AuctionLot(
                room=room,
                player=p,
                order_index=idx,
                round_number=1,
                base_price=lot_base_price(p, room.settings),
                status=AuctionLot.STATUS_UPCOMING,
            )
            for idx, p in enumerate(players)
        ]
        AuctionLot.objects.bulk_create(lots)

        room.status = Room.STATUS_LIVE
        room.save(update_fields=["status", "last_activity_at"])
        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_SYSTEM,
            message=f"Auction started with {len(lots)} players!",
        )
        res = _activate_next_or_finish(room)
        return res


def place_bid(room_code: str, team_id: str, lot_id: str, amount: int) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if room.status != Room.STATUS_LIVE:
            raise AuctionError("Auction is not currently live.", "NOT_LIVE")

        lot = AuctionLot.objects.select_for_update().select_related("player").get(pk=lot_id, room=room)
        if lot.status != AuctionLot.STATUS_ACTIVE:
            raise AuctionError("This lot is no longer active.", "LOT_CLOSED")

        now = timezone.now()
        if lot.bid_deadline and now > lot.bid_deadline:
            raise AuctionError("Bid arrived after the deadline.", "DEADLINE_PASSED")

        expected = next_valid_bid(lot.current_bid, lot.base_price, room.settings)
        if int(amount) != expected:
            raise AuctionError(f"Outdated bid price. Expected ₹{expected}L.", "OUTDATED_PRICE")

        team = Team.objects.select_for_update().get(pk=team_id, room=room)
        eligible, reason = check_bid_eligibility(
            team_id=str(team.id),
            team_purse=team.purse_remaining,
            team_squad_count=team.squad_count,
            team_overseas_count=team.overseas_count,
            team_role_counts=team.role_counts,
            player_role=lot.player.role,
            player_is_overseas=lot.player.is_overseas,
            bid_amount=expected,
            leading_team_id=str(lot.leading_team_id) if lot.leading_team_id else None,
            settings=room.settings,
        )
        if not eligible:
            raise AuctionError(reason or "Not eligible to bid.", "INELIGIBLE")

        timer_sec = int(room.settings.get("bid_timer", 15))
        lot.current_bid = expected
        lot.leading_team = team
        lot.passed_team_ids = []
        lot.bid_deadline = now + timedelta(seconds=timer_sec)
        lot.save(update_fields=["current_bid", "leading_team", "passed_team_ids", "bid_deadline"])

        bid = Bid.objects.create(lot=lot, team=team, amount=expected)
        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_BID,
            team=team,
            message=f"{team.name} bid ₹{expected}L for {lot.player.name}",
        )
        room.save(update_fields=["last_activity_at"])

        return {
            "lot_id": str(lot.id),
            "current_bid": lot.current_bid,
            "leading_team_id": str(team.id),
            "bid_deadline": lot.bid_deadline.isoformat(),
            "next_bid_amount": next_valid_bid(lot.current_bid, lot.base_price, room.settings),
            "bid": {
                "id": bid.id,
                "team_id": str(team.id),
                "team_name": team.name,
                "team_color": team.color,
                "amount": expected,
                "created_at": bid.created_at.isoformat(),
            },
        }


def pass_lot(room_code: str, team_id: str, lot_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if room.status != Room.STATUS_LIVE:
            raise AuctionError("Auction is not live.", "NOT_LIVE")

        lot = AuctionLot.objects.select_for_update().select_related("player").get(pk=lot_id, room=room)
        if lot.status != AuctionLot.STATUS_ACTIVE:
            raise AuctionError("Lot is not active.", "LOT_CLOSED")

        passed = list(lot.passed_team_ids or [])
        if str(team_id) not in passed:
            passed.append(str(team_id))
            lot.passed_team_ids = passed
            lot.save(update_fields=["passed_team_ids"])

        # Check if all other eligible non-leading teams have passed
        teams = list(Team.objects.filter(room=room))
        next_amt = next_valid_bid(lot.current_bid, lot.base_price, room.settings)
        all_eligible_passed = True
        for t in teams:
            if lot.leading_team_id and str(t.id) == str(lot.leading_team_id):
                continue
            eligible, _ = check_bid_eligibility(
                team_id=str(t.id),
                team_purse=t.purse_remaining,
                team_squad_count=t.squad_count,
                team_overseas_count=t.overseas_count,
                team_role_counts=t.role_counts,
                player_role=lot.player.role,
                player_is_overseas=lot.player.is_overseas,
                bid_amount=next_amt,
                leading_team_id=str(lot.leading_team_id) if lot.leading_team_id else None,
                settings=room.settings,
            )
            if eligible and str(t.id) not in passed:
                all_eligible_passed = False
                break

        return {
            "lot_id": str(lot.id),
            "passed_team_ids": passed,
            "close_now": all_eligible_passed,
        }


def close_lot(room_code: str, lot_id: str, check_deadline: bool = False) -> dict[str, Any] | None:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if room.status != Room.STATUS_LIVE:
            return None

        lot = AuctionLot.objects.select_for_update().select_related("player").get(pk=lot_id, room=room)
        if lot.status != AuctionLot.STATUS_ACTIVE:
            return None

        now = timezone.now()
        if check_deadline and lot.bid_deadline and now < lot.bid_deadline:
            return None

        lot.ended_at = now
        if lot.leading_team_id and lot.current_bid is not None:
            winner = Team.objects.select_for_update().get(pk=lot.leading_team_id)
            lot.status = AuctionLot.STATUS_SOLD
            lot.sold_to = winner
            lot.sold_price = lot.current_bid
            lot.save(update_fields=["status", "sold_to", "sold_price", "ended_at"])

            winner.purse_remaining -= lot.current_bid
            winner.squad_count += 1
            if lot.player.is_overseas:
                winner.overseas_count += 1
            rc = dict(winner.role_counts or {})
            rc[lot.player.role] = rc.get(lot.player.role, 0) + 1
            winner.role_counts = rc
            winner.save(update_fields=["purse_remaining", "squad_count", "overseas_count", "role_counts"])

            ActivityLog.objects.create(
                room=room,
                event_type=ActivityLog.TYPE_SOLD,
                team=winner,
                message=f"SOLD! {lot.player.name} to {winner.name} for ₹{lot.sold_price}L",
            )
            outcome = {
                "result": "SOLD",
                "lot_id": str(lot.id),
                "player_id": lot.player_id,
                "player_name": lot.player.name,
                "team_id": str(winner.id),
                "team_name": winner.name,
                "team_color": winner.color,
                "sold_price": lot.sold_price,
                "teams": TeamSerializer(room.teams.all(), many=True).data,
            }
        else:
            lot.status = AuctionLot.STATUS_UNSOLD
            lot.save(update_fields=["status", "ended_at"])
            ActivityLog.objects.create(
                room=room,
                event_type=ActivityLog.TYPE_UNSOLD,
                message=f"UNSOLD: {lot.player.name}",
            )
            outcome = {
                "result": "UNSOLD",
                "lot_id": str(lot.id),
                "player_id": lot.player_id,
                "player_name": lot.player.name,
            }

        next_step = _activate_next_or_finish(room)
        return {"outcome": outcome, "next": next_step}


def pause_auction(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can pause.", "FORBIDDEN")
        if room.status != Room.STATUS_LIVE:
            raise AuctionError("Auction is not live.", "INVALID_STATE")
        room.status = Room.STATUS_PAUSED
        room.save(update_fields=["status"])
        ActivityLog.objects.create(room=room, event_type=ActivityLog.TYPE_SYSTEM, message="Auction paused by host.")
        return {"status": "PAUSED"}


def resume_auction(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can resume.", "FORBIDDEN")
        if room.status != Room.STATUS_PAUSED:
            raise AuctionError("Auction is not paused.", "INVALID_STATE")

        room.status = Room.STATUS_LIVE
        room.save(update_fields=["status"])

        lot = AuctionLot.objects.select_for_update().filter(room=room, status=AuctionLot.STATUS_ACTIVE).first()
        deadline_iso = None
        if lot:
            timer_sec = int(room.settings.get("bid_timer", 15))
            lot.bid_deadline = timezone.now() + timedelta(seconds=timer_sec)
            lot.save(update_fields=["bid_deadline"])
            deadline_iso = lot.bid_deadline.isoformat()

        ActivityLog.objects.create(room=room, event_type=ActivityLog.TYPE_SYSTEM, message="Auction resumed by host.")
        return {"status": "LIVE", "lot_id": str(lot.id) if lot else None, "bid_deadline": deadline_iso}


def skip_lot(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can skip.", "FORBIDDEN")
        lot = AuctionLot.objects.select_for_update().select_related("player").filter(room=room, status=AuctionLot.STATUS_ACTIVE).first()
        if not lot:
            raise AuctionError("No active lot to skip.", "INVALID_STATE")

        lot.status = AuctionLot.STATUS_SKIPPED
        lot.ended_at = timezone.now()
        lot.save(update_fields=["status", "ended_at"])
        ActivityLog.objects.create(room=room, event_type=ActivityLog.TYPE_SYSTEM, message=f"Skipped {lot.player.name}.")
        next_step = _activate_next_or_finish(room)
        return {"skipped_lot_id": str(lot.id), "player_id": lot.player_id, "next": next_step}


def undo_last_sale(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can undo.", "FORBIDDEN")

        last_sold = (
            AuctionLot.objects.select_for_update()
            .filter(room=room, status=AuctionLot.STATUS_SOLD, is_auto_assigned=False)
            .select_related("player", "sold_to")
            .order_by("-ended_at")
            .first()
        )
        if not last_sold:
            raise AuctionError("No sale to undo.", "NO_SALE")

        # Put currently active lot back to UPCOMING
        active = AuctionLot.objects.select_for_update().filter(room=room, status=AuctionLot.STATUS_ACTIVE).first()
        if active:
            active.status = AuctionLot.STATUS_UPCOMING
            active.current_bid = None
            active.leading_team = None
            active.passed_team_ids = []
            active.bid_deadline = None
            active.started_at = None
            active.save()

        # Refund team
        team = Team.objects.select_for_update().get(pk=last_sold.sold_to_id)
        team.purse_remaining += last_sold.sold_price
        team.squad_count = max(0, team.squad_count - 1)
        if last_sold.player.is_overseas:
            team.overseas_count = max(0, team.overseas_count - 1)
        rc = dict(team.role_counts or {})
        rc[last_sold.player.role] = max(0, rc.get(last_sold.player.role, 0) - 1)
        team.role_counts = rc
        team.save()

        # Reactivate last_sold
        timer_sec = int(room.settings.get("bid_timer", 15))
        now = timezone.now()
        last_sold.status = AuctionLot.STATUS_ACTIVE
        last_sold.sold_to = None
        last_sold.sold_price = None
        last_sold.current_bid = None
        last_sold.leading_team = None
        last_sold.passed_team_ids = []
        last_sold.ended_at = None
        last_sold.bid_deadline = now + timedelta(seconds=timer_sec)
        last_sold.bids.all().delete()
        last_sold.save()

        if room.status == Room.STATUS_PAUSED:
            room.status = Room.STATUS_LIVE
            room.save(update_fields=["status"])

        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_SYSTEM,
            message=f"Host undid sale of {last_sold.player.name}. Lot re-opened.",
        )
        return {
            "lot": _serialize_lot(last_sold, room.settings),
            "teams": TeamSerializer(room.teams.all(), many=True).data,
        }


def end_auction(room_code: str, requesting_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can end the auction.", "FORBIDDEN")
        teams = list(Team.objects.select_for_update().filter(room=room))
        return _finish_auction(room, teams)


def transfer_host(room_code: str, requesting_team_id: str, target_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can transfer host rights.", "FORBIDDEN")
        target = Team.objects.get(pk=target_team_id, room=room)
        room.host_team = target
        room.save(update_fields=["host_team"])
        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_SYSTEM,
            message=f"Host rights transferred to {target.name}.",
        )
        return {"host_team_id": str(target.id), "reason": "transfer"}


def kick_team(room_code: str, requesting_team_id: str, target_team_id: str) -> dict[str, Any]:
    with transaction.atomic():
        room = Room.objects.select_for_update().get(code=room_code.upper())
        if str(room.host_team_id) != str(requesting_team_id):
            raise AuctionError("Only the host can remove a team.", "FORBIDDEN")
        if room.status != Room.STATUS_LOBBY:
            raise AuctionError("Teams can only be removed in the lobby.", "INVALID_STATE")
        if str(target_team_id) == str(requesting_team_id):
            raise AuctionError("Host cannot remove themselves.", "INVALID_TARGET")
        target = Team.objects.get(pk=target_team_id, room=room)
        name = target.name
        target.delete()
        return {"removed_team_id": str(target_team_id), "removed_name": name}
