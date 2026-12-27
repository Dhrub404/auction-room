from rest_framework import serializers
from apps.rooms.models import Room, Team


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = [
            "id",
            "name",
            "color",
            "is_ready",
            "is_connected",
            "purse_remaining",
            "squad_count",
            "overseas_count",
            "role_counts",
            "titles_won",
            "is_champion",
            "joined_at",
        ]


class RoomSerializer(serializers.ModelSerializer):
    teams = TeamSerializer(many=True, read_only=True)
    host_team_id = serializers.UUIDField(source="host_team.id", read_only=True, allow_null=True)

    class Meta:
        model = Room
        fields = [
            "id",
            "code",
            "status",
            "settings",
            "host_team_id",
            "unsold_round_started",
            "lineup_deadline",
            "title_history",
            "teams",
            "created_at",
        ]
