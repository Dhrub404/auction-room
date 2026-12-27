"""Channels WebSocket consumer for live lobby, bidding, timer, host controls, and chat."""

from __future__ import annotations

import time
from typing import Any

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone
from django.utils.html import escape

from apps.auction.models import ActivityLog
from apps.auction.services import engine
from apps.auction.services.timer import timer_manager
from apps.rooms.models import Room, Team
from apps.rooms.serializers import TeamSerializer


class AuctionRoomConsumer(AsyncJsonWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.room_code: str = ""
        self.group_name: str = ""
        self.team_id: str | None = None
        self.last_bid_ts: float = 0.0
        self.last_chat_ts: float = 0.0

    async def connect(self):
        self.room_code = self.scope["url_route"]["kwargs"]["code"].upper()
        self.group_name = f"room_{self.room_code}"

        exists = await sync_to_async(Room.objects.filter(code=self.room_code).exists)()
        if not exists:
            await self.close(code=4404)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if self.group_name:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

        if self.team_id:
            host_info = await sync_to_async(self._mark_disconnected)(self.team_id)
            await self._broadcast_lobby()
            if host_info and host_info["is_host"]:
                timer_manager.schedule_host_transfer(self.room_code, self.team_id, delay_seconds=60)

    async def receive_json(self, content: dict[str, Any], **kwargs):
        msg_type = content.get("type")

        if msg_type == "ping":
            await self.send_json(
                {
                    "type": "pong",
                    "client_time": content.get("client_time"),
                    "server_time": timezone.now().isoformat(),
                }
            )
            return

        if msg_type == "auth":
            await self._handle_auth(content)
            return

        # All mutating actions require a valid authenticated team
        if not self.team_id:
            await self._send_error("UNAUTHORIZED", "Spectators cannot perform this action.")
            return

        try:
            if msg_type == "team.ready":
                is_ready = bool(content.get("is_ready"))
                await sync_to_async(self._set_ready)(self.team_id, is_ready)
                await self._broadcast_lobby()

            elif msg_type == "team.kick":
                target_id = content.get("team_id")
                res = await sync_to_async(engine.kick_team)(self.room_code, self.team_id, target_id)
                await self._broadcast_lobby()
                await self._broadcast_event(
                    {"type": "team.kicked", "team_id": res["removed_team_id"]}
                )

            elif msg_type == "auction.start":
                res = await sync_to_async(engine.start_auction)(self.room_code, self.team_id)
                await self._broadcast_event({"type": "auction.started"})
                await self._handle_next_step(res)

            elif msg_type == "bid.place":
                now_ts = time.monotonic()
                if now_ts - self.last_bid_ts < 0.15:
                    await self._send_error("RATE_LIMIT", "Slow down bidding.")
                    return
                self.last_bid_ts = now_ts

                lot_id = content.get("lot_id")
                amount = int(content.get("amount", 0))
                res = await sync_to_async(engine.place_bid)(
                    self.room_code, self.team_id, lot_id, amount
                )
                timer_manager.schedule_lot_close(
                    self.room_code, res["lot_id"], res["bid_deadline"], self._on_lot_timer_expired
                )
                await self._broadcast_event(
                    {
                        "type": "bid.placed",
                        **res,
                        "server_time": timezone.now().isoformat(),
                    }
                )

            elif msg_type == "lot.pass":
                lot_id = content.get("lot_id")
                res = await sync_to_async(engine.pass_lot)(self.room_code, self.team_id, lot_id)
                await self._broadcast_event(
                    {
                        "type": "lot.passed",
                        "lot_id": res["lot_id"],
                        "passed_team_ids": res["passed_team_ids"],
                    }
                )
                if res["close_now"]:
                    timer_manager.cancel_lot_timer(self.room_code)
                    closed = await sync_to_async(engine.close_lot)(
                        self.room_code, res["lot_id"], check_deadline=False
                    )
                    if closed:
                        await self._broadcast_lot_closed(closed)

            elif msg_type == "host.pause":
                await sync_to_async(engine.pause_auction)(self.room_code, self.team_id)
                timer_manager.cancel_lot_timer(self.room_code)
                await self._broadcast_event({"type": "auction.paused"})

            elif msg_type == "host.resume":
                res = await sync_to_async(engine.resume_auction)(self.room_code, self.team_id)
                if res.get("lot_id") and res.get("bid_deadline"):
                    timer_manager.schedule_lot_close(
                        self.room_code, res["lot_id"], res["bid_deadline"], self._on_lot_timer_expired
                    )
                await self._broadcast_event(
                    {
                        "type": "auction.resumed",
                        "bid_deadline": res.get("bid_deadline"),
                        "server_time": timezone.now().isoformat(),
                    }
                )

            elif msg_type == "host.skip":
                timer_manager.cancel_lot_timer(self.room_code)
                res = await sync_to_async(engine.skip_lot)(self.room_code, self.team_id)
                await self._broadcast_event(
                    {
                        "type": "lot.skipped",
                        "lot_id": res["skipped_lot_id"],
                        "player_id": res["player_id"],
                    }
                )
                await self._handle_next_step(res["next"])

            elif msg_type == "host.undo":
                timer_manager.cancel_lot_timer(self.room_code)
                res = await sync_to_async(engine.undo_last_sale)(self.room_code, self.team_id)
                lot = res["lot"]
                if lot.get("bid_deadline"):
                    timer_manager.schedule_lot_close(
                        self.room_code, lot["id"], lot["bid_deadline"], self._on_lot_timer_expired
                    )
                await self._broadcast_event(
                    {
                        "type": "auction.undone",
                        "lot": lot,
                        "teams": res["teams"],
                        "server_time": timezone.now().isoformat(),
                    }
                )

            elif msg_type == "host.end":
                timer_manager.cancel_lot_timer(self.room_code)
                res = await sync_to_async(engine.end_auction)(self.room_code, self.team_id)
                await self._handle_next_step(res)

            elif msg_type == "host.transfer":
                target_id = content.get("team_id")
                res = await sync_to_async(engine.transfer_host)(
                    self.room_code, self.team_id, target_id
                )
                await self._broadcast_event({"type": "host.changed", **res})

            elif msg_type == "chat.send":
                now_ts = time.monotonic()
                if now_ts - self.last_chat_ts < 0.8:
                    await self._send_error("RATE_LIMIT", "Sending chat too fast.")
                    return
                self.last_chat_ts = now_ts

                raw_msg = (content.get("message") or "").strip()[:300]
                if not raw_msg:
                    return
                chat_payload = await sync_to_async(self._save_chat)(self.team_id, escape(raw_msg))
                if chat_payload:
                    await self._broadcast_event({"type": "chat.message", **chat_payload})

        except engine.AuctionError as exc:
            await self._send_error(exc.code, exc.message)
        except Exception as exc:
            await self._send_error("SERVER_ERROR", str(exc))

    async def _handle_auth(self, content: dict[str, Any]):
        token = (content.get("session_token") or "").strip()
        spectator = bool(content.get("spectator", False))

        if token:
            team = await sync_to_async(self._authenticate_token)(self.room_code, token)
            if team:
                self.team_id = str(team.id)
                timer_manager.cancel_host_transfer(self.room_code)
            elif not spectator:
                await self._send_error("INVALID_TOKEN", "Session token not found for this room.")

        # Recovery on server restart: if room is LIVE but no timer task is running, pause it safely
        paused_on_recovery = await sync_to_async(self._recover_orphaned_live_room)(self.room_code)

        snapshot = await sync_to_async(engine.get_room_snapshot)(self.room_code, self.team_id)
        await self.send_json({"type": "room.state", **snapshot})

        if self.team_id:
            await self._broadcast_lobby()
        if paused_on_recovery:
            await self._broadcast_event({"type": "auction.paused"})

    @staticmethod
    def _recover_orphaned_live_room(room_code: str) -> bool:
        if timer_manager.has_active_lot_timer(room_code):
            return False
        room = Room.objects.filter(code=room_code, status=Room.STATUS_LIVE).first()
        if not room:
            return False
        room.status = Room.STATUS_PAUSED
        room.save(update_fields=["status"])
        ActivityLog.objects.create(
            room=room,
            event_type=ActivityLog.TYPE_SYSTEM,
            message="Server restarted — auction paused. Host can resume when ready.",
        )
        return True

    @staticmethod
    def _authenticate_token(room_code: str, token: str) -> Team | None:
        team = Team.objects.filter(room__code=room_code, session_token=token).first()
        if team:
            team.is_connected = True
            team.disconnected_at = None
            team.save(update_fields=["is_connected", "disconnected_at"])
        return team

    @staticmethod
    def _mark_disconnected(team_id: str) -> dict[str, Any] | None:
        team = Team.objects.select_related("room").filter(pk=team_id).first()
        if not team:
            return None
        team.is_connected = False
        team.disconnected_at = timezone.now()
        team.save(update_fields=["is_connected", "disconnected_at"])
        return {"is_host": str(team.room.host_team_id) == str(team.id)}

    @staticmethod
    def _set_ready(team_id: str, is_ready: bool) -> None:
        Team.objects.filter(pk=team_id).update(is_ready=is_ready)

    @staticmethod
    def _save_chat(team_id: str, escaped_msg: str) -> dict[str, Any] | None:
        team = Team.objects.select_related("room").filter(pk=team_id).first()
        if not team or not team.room.settings.get("chat_enabled", True):
            return None
        log = ActivityLog.objects.create(
            room=team.room,
            event_type=ActivityLog.TYPE_CHAT,
            team=team,
            message=escaped_msg,
        )
        return {
            "id": log.id,
            "team_id": str(team.id),
            "team_name": team.name,
            "team_color": team.color,
            "message": log.message,
            "created_at": log.created_at.isoformat(),
        }

    async def _on_lot_timer_expired(self, room_code: str, lot_id: str):
        closed = await sync_to_async(engine.close_lot)(room_code, lot_id, check_deadline=True)
        if closed:
            await self._broadcast_lot_closed(closed)

    async def _broadcast_lot_closed(self, closed: dict[str, Any]):
        outcome = closed["outcome"]
        if outcome["result"] == "SOLD":
            await self._broadcast_event({"type": "lot.sold", **outcome})
        else:
            await self._broadcast_event({"type": "lot.unsold", **outcome})
        await self._handle_next_step(closed["next"])

    async def _handle_next_step(self, next_step: dict[str, Any]):
        action = next_step.get("action")
        if action in ("NEXT_LOT", "UNSOLD_ROUND_STARTED"):
            if action == "UNSOLD_ROUND_STARTED":
                await self._broadcast_event(
                    {"type": "round.unsold_started", "lot_count": next_step["lot_count"]}
                )
            lot = next_step["lot"]
            timer_manager.schedule_lot_close(
                self.room_code, lot["id"], lot["bid_deadline"], self._on_lot_timer_expired
            )
            await self._broadcast_event(
                {
                    "type": "lot.started",
                    "lot": lot,
                    "server_time": timezone.now().isoformat(),
                }
            )
        elif action == "FINISHED":
            await self._broadcast_event(
                {"type": "auction.ended", "auto_assigned": next_step.get("auto_assigned", [])}
            )

    async def _broadcast_lobby(self):
        data = await sync_to_async(self._get_lobby_payload)(self.room_code)
        await self._broadcast_event({"type": "lobby.updated", **data})

    @staticmethod
    def _get_lobby_payload(room_code: str) -> dict[str, Any]:
        room = Room.objects.prefetch_related("teams").get(code=room_code)
        return {
            "teams": TeamSerializer(room.teams.all(), many=True).data,
            "host_team_id": str(room.host_team_id) if room.host_team_id else None,
        }

    async def _broadcast_event(self, payload: dict[str, Any]):
        await self.channel_layer.group_send(
            self.group_name,
            {"type": "broadcast.event", "payload": payload},
        )

    async def broadcast_event(self, event: dict[str, Any]):
        await self.send_json(event["payload"])

    async def _send_error(self, code: str, message: str):
        await self.send_json({"type": "error", "code": code, "message": message})
