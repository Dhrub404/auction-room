import secrets
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.html import escape
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.rooms.constants import TEAM_COLORS
from apps.rooms.models import Room, Team, generate_room_code
from apps.rooms.serializers import RoomSerializer, TeamSerializer
from apps.rooms.services.pool_builder import (
    build_eligible_players,
    get_role_counts_for_players,
)
from apps.rooms.services.validation import validate_room_settings


class RoomCreateView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "room_create"

    def post(self, request):
        raw_settings = request.data.get("settings") or {}
        team_name = escape((request.data.get("team_name") or "").strip())
        team_color = (request.data.get("team_color") or TEAM_COLORS[0]).strip()

        if not team_name or len(team_name) > 40:
            return Response(
                {"error": "Team name is required (1-40 characters)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Preliminary validation before querying pool
        ok, errors, normalized = validate_room_settings(raw_settings)
        if not ok:
            return Response({"errors": errors, "error": errors[0]}, status=status.HTTP_400_BAD_REQUEST)

        eligible = build_eligible_players(normalized)
        role_counts = get_role_counts_for_players(eligible)
        ok, errors, normalized = validate_room_settings(normalized, eligible_role_counts=role_counts)
        if not ok:
            return Response({"errors": errors, "error": errors[0]}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            code = generate_room_code()
            while Room.objects.filter(code=code).exists():
                code = generate_room_code()

            room = Room.objects.create(code=code, settings=normalized)
            session_token = secrets.token_urlsafe(32)
            host_team = Team.objects.create(
                room=room,
                name=team_name,
                color=team_color,
                session_token=session_token,
                purse_remaining=normalized["purse_lakhs"],
                is_ready=True,
            )
            room.host_team = host_team
            room.save(update_fields=["host_team"])

        return Response(
            {
                "room": RoomSerializer(room).data,
                "team": TeamSerializer(host_team).data,
                "session_token": session_token,
            },
            status=status.HTTP_201_CREATED,
        )


class RoomDetailView(APIView):
    def get(self, _request, code):
        room = get_object_or_404(Room.objects.prefetch_related("teams"), code=code.upper())
        return Response(RoomSerializer(room).data, status=status.HTTP_200_OK)


class RoomJoinView(APIView):
    def post(self, request, code):
        room = get_object_or_404(Room, code=code.upper())
        team_name = escape((request.data.get("team_name") or "").strip())
        team_color = (request.data.get("team_color") or "").strip()

        if room.status != Room.STATUS_LOBBY:
            return Response(
                {"error": "Auction has already started. You can still watch as a spectator."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not team_name or len(team_name) > 40:
            return Response(
                {"error": "Team name is required (1-40 characters)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            room = Room.objects.select_for_update().get(pk=room.pk)
            max_teams = room.settings.get("num_teams", 4)
            if room.teams.count() >= max_teams:
                return Response(
                    {"error": f"Room is full (max {max_teams} teams)."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if room.teams.filter(name__iexact=team_name).exists():
                return Response(
                    {"error": "That team name is already taken in this room."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            used_colors = set(room.teams.values_list("color", flat=True))
            if not team_color or team_color in used_colors:
                available = [c for c in TEAM_COLORS if c not in used_colors]
                team_color = available[0] if available else TEAM_COLORS[0]

            session_token = secrets.token_urlsafe(32)
            team = Team.objects.create(
                room=room,
                name=team_name,
                color=team_color,
                session_token=session_token,
                purse_remaining=room.settings.get("purse_lakhs", 12000),
            )

        return Response(
            {
                "room": RoomSerializer(room).data,
                "team": TeamSerializer(team).data,
                "session_token": session_token,
            },
            status=status.HTTP_201_CREATED,
        )


class RoomPreviewPoolView(APIView):
    """Validate settings and return pool preview count & role breakdown."""

    def post(self, request):
        raw_settings = request.data.get("settings") or {}
        ok, errors, normalized = validate_room_settings(raw_settings)
        if not ok:
            return Response({"valid": False, "errors": errors}, status=status.HTTP_200_OK)

        eligible = build_eligible_players(normalized)
        role_counts = get_role_counts_for_players(eligible)
        ok, errors, normalized = validate_room_settings(normalized, eligible_role_counts=role_counts)
        return Response(
            {
                "valid": ok,
                "errors": errors,
                "pool_count": len(eligible),
                "role_counts": role_counts,
                "settings": normalized,
            },
            status=status.HTTP_200_OK,
        )
