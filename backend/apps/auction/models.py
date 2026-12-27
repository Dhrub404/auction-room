import uuid
from django.db import models

from apps.players.models import Player
from apps.rooms.models import Room, Team


class AuctionLot(models.Model):
    STATUS_UPCOMING = "UPCOMING"
    STATUS_ACTIVE = "ACTIVE"
    STATUS_SOLD = "SOLD"
    STATUS_UNSOLD = "UNSOLD"
    STATUS_SKIPPED = "SKIPPED"

    STATUS_CHOICES = [
        (STATUS_UPCOMING, "Upcoming"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_SOLD, "Sold"),
        (STATUS_UNSOLD, "Unsold"),
        (STATUS_SKIPPED, "Skipped"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="lots")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="auction_lots")
    order_index = models.IntegerField(db_index=True)
    round_number = models.IntegerField(default=1)
    base_price = models.IntegerField()  # Lakhs
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_UPCOMING, db_index=True)

    current_bid = models.IntegerField(null=True, blank=True)
    leading_team = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="leading_lots"
    )
    sold_price = models.IntegerField(null=True, blank=True)
    sold_to = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="won_lots"
    )
    is_auto_assigned = models.BooleanField(default=False)
    passed_team_ids = models.JSONField(default=list)

    bid_deadline = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["round_number", "order_index"]
        indexes = [
            models.Index(fields=["room", "status", "round_number", "order_index"]),
        ]

    def __str__(self) -> str:
        return f"{self.room.code} #{self.order_index} {self.player.name} ({self.status})"


class Bid(models.Model):
    lot = models.ForeignKey(AuctionLot, on_delete=models.CASCADE, related_name="bids")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="bids")
    amount = models.IntegerField()  # Lakhs
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ActivityLog(models.Model):
    TYPE_SYSTEM = "SYSTEM"
    TYPE_BID = "BID"
    TYPE_SOLD = "SOLD"
    TYPE_UNSOLD = "UNSOLD"
    TYPE_CHAT = "CHAT"

    TYPE_CHOICES = [
        (TYPE_SYSTEM, "System"),
        (TYPE_BID, "Bid"),
        (TYPE_SOLD, "Sold"),
        (TYPE_UNSOLD, "Unsold"),
        (TYPE_CHAT, "Chat"),
    ]

    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="activity_logs")
    event_type = models.CharField(max_length=16, choices=TYPE_CHOICES, default=TYPE_SYSTEM)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
