"""Per-room asyncio timer manager for lot countdowns and 60s host disconnect transfer."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from django.utils import timezone


class RoomTimerManager:
    def __init__(self) -> None:
        self._lot_tasks: dict[str, asyncio.Task] = {}
        self._host_tasks: dict[str, asyncio.Task] = {}

    def has_active_lot_timer(self, room_code: str) -> bool:
        task = self._lot_tasks.get(room_code)
        return task is not None and not task.done()

    def cancel_lot_timer(self, room_code: str) -> None:
        task = self._lot_tasks.pop(room_code, None)
        if task and not task.done():
            task.cancel()

    def schedule_lot_close(
        self,
        room_code: str,
        lot_id: str,
        deadline_iso: str,
        on_expire: Callable[[str, str], Awaitable[None]],
    ) -> None:
        self.cancel_lot_timer(room_code)
        deadline = datetime.fromisoformat(deadline_iso)
        if timezone.is_naive(deadline):
            deadline = timezone.make_aware(deadline, timezone.utc)

        async def _runner():
            try:
                delay = (deadline - timezone.now()).total_seconds()
                if delay > 0:
                    await asyncio.sleep(delay)
                await on_expire(room_code, lot_id)
            except asyncio.CancelledError:
                return

        self._lot_tasks[room_code] = asyncio.create_task(_runner())

    def cancel_host_transfer(self, room_code: str) -> None:
        task = self._host_tasks.pop(room_code, None)
        if task and not task.done():
            task.cancel()

    def schedule_host_transfer(
        self,
        room_code: str,
        host_team_id: str,
        delay_seconds: int = 60,
    ) -> None:
        self.cancel_host_transfer(room_code)

        async def _runner():
            try:
                await asyncio.sleep(delay_seconds)
                new_host_id = await sync_to_async(_transfer_host_if_still_disconnected)(
                    room_code, host_team_id
                )
                if new_host_id:
                    channel_layer = get_channel_layer()
                    await channel_layer.group_send(
                        f"room_{room_code}",
                        {
                            "type": "broadcast.event",
                            "payload": {
                                "type": "host.changed",
                                "host_team_id": new_host_id,
                                "reason": "disconnect_timeout",
                            },
                        },
                    )
            except asyncio.CancelledError:
                return

        self._host_tasks[room_code] = asyncio.create_task(_runner())


def _transfer_host_if_still_disconnected(room_code: str, old_host_id: str) -> str | None:
    from django.db import transaction
    from apps.auction.models import ActivityLog
    from apps.rooms.models import Room, Team

    with transaction.atomic():
        room = Room.objects.select_for_update().filter(code=room_code).first()
        if not room or str(room.host_team_id) != str(old_host_id):
            return None
        old_host = Team.objects.filter(pk=old_host_id, room=room).first()
        if old_host and old_host.is_connected:
            return None

        next_team = (
            Team.objects.filter(room=room, is_connected=True)
            .exclude(pk=old_host_id)
            .order_by("joined_at")
            .first()
        )
        if not next_team:
            return None

        room.host_team = next_team
        room.save(update_fields=["host_team"])
        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_SYSTEM,
            message=f"Host disconnected for 60s. Host rights passed to {next_team.name}.",
        )
        return str(next_team.id)


timer_manager = RoomTimerManager()
