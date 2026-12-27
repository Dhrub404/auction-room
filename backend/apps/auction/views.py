from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auction.models import ActivityLog, AuctionLot
from apps.auction.services.composition import get_team_size
from apps.auction.services.scoring import build_results_payload
from apps.auction.services.tournament_runner import run_or_get_tournament
from apps.rooms.models import Room, Team
from apps.rooms.serializers import RoomSerializer
from apps.rooms.services.pool_builder import (
    build_eligible_players,
    get_role_counts_for_players,
)
from apps.rooms.services.validation import validate_room_settings


class RoomResultsView(APIView):
    def get(self, _request, code):
        room = get_object_or_404(Room.objects.prefetch_related("teams"), code=code.upper())
        payload = build_results_payload(room)
        if room.tournament_data:
            payload["tournament"] = room.tournament_data
        elif room.lineup_deadline and timezone.now() >= room.lineup_deadline:
            payload["tournament"] = run_or_get_tournament(room.code)
        else:
            payload["tournament"] = None
        return Response(payload, status=status.HTTP_200_OK)


class SaveLineupView(APIView):
    """Save batting order, preferred bowlers, and captain during the 60s pre-match window."""

    def post(self, request, code):
        room = get_object_or_404(Room, code=code.upper())
        token = (request.data.get("session_token") or "").strip()
        team = get_object_or_404(Team, room=room, session_token=token)

        batting_order = request.data.get("playing_xi_ids") or []
        bowler_ids = request.data.get("bowler_ids") or []
        captain_id = request.data.get("captain_id")

        owned_ids = set(
            AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD, sold_to=team)
            .values_list("player_id", flat=True)
        )
        team_size = get_team_size(room.settings)

        if len(batting_order) != min(team_size, len(owned_ids)) or any(pid not in owned_ids for pid in batting_order):
            return Response({"error": "Invalid batting order."}, status=status.HTTP_400_BAD_REQUEST)
        if any(pid not in owned_ids for pid in bowler_ids):
            return Response({"error": "Invalid bowlers selected."}, status=status.HTTP_400_BAD_REQUEST)
        if captain_id and captain_id not in owned_ids:
            return Response({"error": "Captain must be on your team."}, status=status.HTTP_400_BAD_REQUEST)

        team.playing_xi_ids = batting_order
        team.bowler_ids = bowler_ids
        team.captain_id = captain_id
        team.save(update_fields=["playing_xi_ids", "bowler_ids", "captain_id"])

        return Response(build_results_payload(room), status=status.HTTP_200_OK)


class SimulateTournamentView(APIView):
    def post(self, _request, code):
        room = get_object_or_404(Room, code=code.upper())
        tourn = run_or_get_tournament(room.code)
        payload = build_results_payload(Room.objects.prefetch_related("teams").get(pk=room.pk))
        payload["tournament"] = tourn
        return Response(payload, status=status.HTTP_200_OK)


class RematchRoomView(APIView):
    """
    Play again on the SAME room code with the SAME team names, preserving
    champion badges and title history, and extending the 24h cleanup timer.
    """

    def post(self, request, code):
        token = (request.data.get("session_token") or "").strip()
        new_settings = request.data.get("settings")

        with transaction.atomic():
            room = get_object_or_404(
                Room.objects.select_for_update().prefetch_related("teams"),
                code=code.upper(),
            )
            caller = get_object_or_404(Team, room=room, session_token=token)

            if room.status == Room.STATUS_LOBBY:
                # Already reset by host — mark caller ready
                caller.is_ready = True
                caller.save(update_fields=["is_ready"])
                return Response({"room": RoomSerializer(room).data}, status=status.HTTP_200_OK)

            # Validate optional updated settings if host provides them
            settings_to_use = room.settings
            if new_settings and str(room.host_team_id) == str(caller.id):
                ok, errors, normalized = validate_room_settings(new_settings)
                if not ok:
                    return Response({"error": errors[0]}, status=status.HTTP_400_BAD_REQUEST)
                eligible = build_eligible_players(normalized)
                ok2, errors2, normalized = validate_room_settings(
                    normalized, eligible_role_counts=get_role_counts_for_players(eligible)
                )
                if not ok2:
                    return Response({"error": errors2[0]}, status=status.HTTP_400_BAD_REQUEST)
                settings_to_use = normalized

            purse = int(settings_to_use.get("purse_lakhs", 12000))
            room.lots.all().delete()
            room.activity_logs.all().delete()
            room.status = Room.STATUS_LOBBY
            room.settings = settings_to_use
            room.unsold_round_started = False
            room.lineup_deadline = None
            room.tournament_data = {}
            room.save()

            for t in room.teams.all():
                t.purse_remaining = purse
                t.squad_count = 0
                t.overseas_count = 0
                t.role_counts = {"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0}
                t.playing_xi_ids = []
                t.bowler_ids = []
                t.captain_id = None
                t.vice_captain_id = None
                t.is_ready = (t.id == caller.id)
                t.save()

            ActivityLog.objects.create(
                room=room,
                event_type=ActivityLog.TYPE_SYSTEM,
                message=f"{caller.name} started a rematch! Lobby re-opened on {room.code}.",
            )

        return Response({"room": RoomSerializer(room).data}, status=status.HTTP_200_OK)
