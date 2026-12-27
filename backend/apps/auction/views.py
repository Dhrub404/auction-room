import secrets
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auction.models import AuctionLot
from apps.auction.services.scoring import build_results_payload
from apps.rooms.constants import STRUCTURED_MINIMUMS
from apps.rooms.models import Room, Team, generate_room_code
from apps.rooms.serializers import RoomSerializer


class RoomResultsView(APIView):
    def get(self, _request, code):
        room = get_object_or_404(Room.objects.prefetch_related("teams"), code=code.upper())
        return Response(build_results_payload(room), status=status.HTTP_200_OK)


class SavePlayingXIView(APIView):
    def post(self, request, code):
        room = get_object_or_404(Room, code=code.upper())
        token = (request.data.get("session_token") or "").strip()
        team = get_object_or_404(Team, room=room, session_token=token)

        xi_ids = request.data.get("playing_xi_ids") or []
        captain_id = request.data.get("captain_id")
        vice_captain_id = request.data.get("vice_captain_id")

        playing_size = int(room.settings.get("playing_team_size", 11))
        owned_lots = list(
            AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD, sold_to=team)
            .select_related("player")
        )
        owned_map = {l.player_id: l.player for l in owned_lots}

        if len(xi_ids) != min(playing_size, len(owned_lots)):
            return Response(
                {"error": f"Select {min(playing_size, len(owned_lots))} players for your playing team."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(set(xi_ids)) != len(xi_ids) or any(pid not in owned_map for pid in xi_ids):
            return Response({"error": "Invalid players selected."}, status=status.HTTP_400_BAD_REQUEST)

        if room.settings.get("overseas_limit"):
            overseas_in_xi = sum(1 for pid in xi_ids if owned_map[pid].is_overseas)
            if overseas_in_xi > 4:
                return Response(
                    {"error": "Playing team can have at most 4 overseas players."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if room.settings.get("composition_mode") == "structured" and len(xi_ids) == playing_size:
            role_counts = {"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0}
            for pid in xi_ids:
                r = owned_map[pid].role
                role_counts[r] = role_counts.get(r, 0) + 1
            reqs = STRUCTURED_MINIMUMS.get(playing_size, STRUCTURED_MINIMUMS[11])
            for r, min_req in reqs.items():
                if role_counts.get(r, 0) < min_req:
                    return Response(
                        {"error": f"Structured mode requires at least {min_req} {r} in your playing team."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        if captain_id and captain_id not in xi_ids:
            return Response({"error": "Captain must be in the playing team."}, status=status.HTTP_400_BAD_REQUEST)
        if vice_captain_id and vice_captain_id not in xi_ids:
            return Response({"error": "Vice-captain must be in the playing team."}, status=status.HTTP_400_BAD_REQUEST)
        if captain_id and vice_captain_id and captain_id == vice_captain_id:
            return Response({"error": "Captain and vice-captain must be different players."}, status=status.HTTP_400_BAD_REQUEST)

        team.playing_xi_ids = xi_ids
        team.captain_id = captain_id
        team.vice_captain_id = vice_captain_id
        team.save(update_fields=["playing_xi_ids", "captain_id", "vice_captain_id"])

        return Response(build_results_payload(room), status=status.HTTP_200_OK)


class RematchRoomView(APIView):
    def post(self, request, code):
        old_room = get_object_or_404(Room.objects.prefetch_related("teams"), code=code.upper())
        token = (request.data.get("session_token") or "").strip()
        old_team = get_object_or_404(Team, room=old_room, session_token=token)

        with transaction.atomic():
            new_code = generate_room_code()
            while Room.objects.filter(code=new_code).exists():
                new_code = generate_room_code()

            new_room = Room.objects.create(code=new_code, settings=old_room.settings)
            purse = old_room.settings.get("purse_lakhs", 12000)
            new_token_for_caller = None
            new_host = None

            for t in old_room.teams.all():
                tok = secrets.token_urlsafe(32)
                nt = Team.objects.create(
                    room=new_room,
                    name=t.name,
                    color=t.color,
                    session_token=tok,
                    purse_remaining=purse,
                    is_ready=(t.id == old_team.id),
                )
                if t.id == old_team.id:
                    new_host = nt
                    new_token_for_caller = tok

            new_room.host_team = new_host
            new_room.save(update_fields=["host_team"])

        return Response(
            {
                "room": RoomSerializer(new_room).data,
                "session_token": new_token_for_caller,
            },
            status=status.HTTP_201_CREATED,
        )
