import secrets
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.html import escape
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.rooms.constants import MIN_TEAM_SIZE, MIN_TEAMS, STRUCTURED_MINIMUMS, TEAM_COLORS
from apps.rooms.models import Room, Team, generate_room_code
from apps.rooms.serializers import RoomSerializer, TeamSerializer
from apps.rooms.services.pool_builder import (
    build_eligible_players_with_meta,
    compute_role_quotas,
    get_role_counts_for_players,
)
from apps.rooms.services.validation import validate_room_settings


def _build_fix_suggestions(
    settings: dict,
    available_by_role: dict[str, int],
) -> list[dict]:
    suggestions = []
    num_teams = int(settings.get("num_teams", 4))
    team_size = int(settings.get("team_size", 11))
    reqs = STRUCTURED_MINIMUMS.get(team_size, STRUCTURED_MINIMUMS[11])

    # 1. Fewer teams
    max_fit_teams = min(
        available_by_role.get(r, 0) // max(1, m) for r, m in reqs.items()
    )
    if max_fit_teams >= MIN_TEAMS and max_fit_teams < num_teams:
        suggestions.append(
            {
                "label": f"Use {max_fit_teams} teams",
                "patch": {"num_teams": max_fit_teams},
            }
        )

    # 2. Smaller team size
    for ts in range(team_size - 1, MIN_TEAM_SIZE - 1, -1):
        ts_reqs = STRUCTURED_MINIMUMS[ts]
        if all(available_by_role.get(r, 0) >= ts_reqs[r] * num_teams for r in ts_reqs):
            suggestions.append(
                {
                    "label": f"Use team size {ts}",
                    "patch": {"team_size": ts},
                }
            )
            break

    # 3. All-Time Stars
    if settings.get("pool_category") != "all_time_stars":
        suggestions.append(
            {
                "label": "Switch to All-Time Stars",
                "patch": {"pool_category": "all_time_stars"},
            }
        )

    # 4. All Mixed
    if settings.get("composition_mode") == "structured":
        suggestions.append(
            {
                "label": "Switch to All Mixed",
                "patch": {"composition_mode": "all_mixed"},
            }
        )

    return suggestions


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

        eligible, meta = build_eligible_players_with_meta(normalized)
        if meta["pool_size_adjusted"]:
            normalized["pool_size"] = meta["effective_pool_size"]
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
    """Validate settings and return pool preview count, role breakdown, and fix suggestions."""

    def post(self, request):
        raw_settings = request.data.get("settings") or {}
        ok, errors, normalized = validate_room_settings(raw_settings)
        if not ok:
            return Response({"valid": False, "errors": errors, "suggestions": []}, status=status.HTTP_200_OK)

        eligible, meta = build_eligible_players_with_meta(normalized)
        if meta["pool_size_adjusted"]:
            normalized["pool_size"] = meta["effective_pool_size"]
        role_counts = get_role_counts_for_players(eligible)
        ok, errors, normalized = validate_room_settings(normalized, eligible_role_counts=role_counts)
        suggestions = [] if ok else _build_fix_suggestions(normalized, meta["available_by_role"])

        return Response(
            {
                "valid": ok,
                "errors": errors,
                "suggestions": suggestions,
                "pool_count": len(eligible),
                "role_counts": role_counts,
                "required_by_role": meta["required_by_role"],
                "quota_by_role": meta["quota_by_role"],
                "pool_size_adjusted": meta["pool_size_adjusted"],
                "settings": normalized,
            },
            status=status.HTTP_200_OK,
        )


class AutoCompleteCustomPoolView(APIView):
    """Auto-fill missing role quotas for a Custom Pool from top-rated players."""

    def post(self, request):
        raw_settings = request.data.get("settings") or {}
        _, _, normalized = validate_room_settings(raw_settings)
        selected_ids = list(normalized.get("custom_player_ids") or [])
        _, quota_by_role = compute_role_quotas(normalized)

        from apps.players.models import Player
        current_players = list(Player.objects.filter(id__in=selected_ids))
        counts = get_role_counts_for_players(current_players)
        selected_set = set(selected_ids)

        for role, target in quota_by_role.items():
            need = max(0, target - counts.get(role, 0))
            if need > 0:
                extras = list(
                    Player.objects.filter(role=role)
                    .exclude(id__in=selected_set)
                    .order_by("-career_rating")[:need]
                    .values_list("id", flat=True)
                )
                selected_ids.extend(extras)
                selected_set.update(extras)

        return Response({"custom_player_ids": selected_ids}, status=status.HTTP_200_OK)
