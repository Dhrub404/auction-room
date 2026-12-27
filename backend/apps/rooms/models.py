import secrets
import uuid
from django.db import models


def generate_room_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def default_role_counts() -> dict:
    return {"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0}


class Room(models.Model):
    STATUS_LOBBY = "LOBBY"
    STATUS_LIVE = "LIVE"
    STATUS_PAUSED = "PAUSED"
    STATUS_FINISHED = "FINISHED"

    STATUS_CHOICES = [
        (STATUS_LOBBY, "Lobby"),
        (STATUS_LIVE, "Live"),
        (STATUS_PAUSED, "Paused"),
        (STATUS_FINISHED, "Finished"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=6, unique=True, db_index=True, default=generate_room_code)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_LOBBY, db_index=True)
    settings = models.JSONField(default=dict)
    host_team = models.ForeignKey(
        "Team",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hosted_rooms",
    )
    unsold_round_started = models.BooleanField(default=False)
    lineup_deadline = models.DateTimeField(null=True, blank=True)
    tournament_data = models.JSONField(default=dict)
    title_history = models.JSONField(default=list)
    last_activity_at = models.DateTimeField(auto_now=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Room {self.code} ({self.status})"


class Team(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=40)
    color = models.CharField(max_length=7, default="#F59E0B")
    session_token = models.CharField(max_length=64, unique=True, db_index=True)
    is_ready = models.BooleanField(default=False)
    is_connected = models.BooleanField(default=False)
    disconnected_at = models.DateTimeField(null=True, blank=True)

    purse_remaining = models.IntegerField(default=12000)  # in Lakhs
    squad_count = models.IntegerField(default=0)
    overseas_count = models.IntegerField(default=0)
    role_counts = models.JSONField(default=default_role_counts)

    playing_xi_ids = models.JSONField(default=list)
    bowler_ids = models.JSONField(default=list)
    captain_id = models.IntegerField(null=True, blank=True)
    vice_captain_id = models.IntegerField(null=True, blank=True)
    titles_won = models.IntegerField(default=0)
    is_champion = models.BooleanField(default=False)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("room", "name")]
        ordering = ["joined_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.room.code})"
