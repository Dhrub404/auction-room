import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { fetchRoom } from "../api/client";
import { getStoredToken, useAuctionSocket } from "../ws/useAuctionSocket";
import { useSound } from "../hooks/useSound";
import JoinRoomForm from "../components/lobby/JoinRoomForm";
import LobbyView from "../components/lobby/LobbyView";
import AuctionRoomView from "../components/auction/AuctionRoomView";

export default function RoomPage() {
  const { code } = useParams();
  const navigate = useNavigate();
  const upperCode = (code || "").toUpperCase();

  const [roomMeta, setRoomMeta] = useState(null);
  const [spectating, setSpectating] = useState(false);
  const [hasToken, setHasToken] = useState(() => !!getStoredToken(upperCode));
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [banner, setBanner] = useState(null);

  const { muted, setMuted, playTick, playSold } = useSound(true);

  const loadRoomMeta = useCallback(() => {
    fetchRoom(upperCode)
      .then((data) => {
        setRoomMeta(data);
        if (data.status === "FINISHED") {
          navigate(`/room/${upperCode}/results`, { replace: true });
        }
      })
      .catch((err) => setError(err.message));
  }, [upperCode, navigate]);

  useEffect(() => {
    loadRoomMeta();
  }, [loadRoomMeta]);

  const showBanner = (type, text) => {
    setBanner({ type, text });
    setTimeout(() => setBanner(null), 2600);
  };

  const handleEvent = useCallback(
    (evt) => {
      if (evt.type === "room.state") {
        setState(evt);
        if (evt.room?.settings?.sound_enabled === false) {
          setMuted(true);
        }
        if (evt.room?.status === "FINISHED") {
          navigate(`/room/${upperCode}/results`, { replace: true });
        }
        return;
      }

      if (evt.type === "error") {
        setError(evt.message);
        setTimeout(() => setError(""), 4000);
        return;
      }

      setState((prev) => {
        if (!prev) return prev;
        switch (evt.type) {
          case "lobby.updated":
            return {
              ...prev,
              teams: evt.teams,
              room: { ...prev.room, host_team_id: evt.host_team_id },
              is_host: prev.my_team_id === evt.host_team_id,
            };
          case "auction.started":
            return { ...prev, room: { ...prev.room, status: "LIVE" } };
          case "lot.started":
            return {
              ...prev,
              room: { ...prev.room, status: "LIVE" },
              current_lot: evt.lot,
              upcoming: (prev.upcoming || []).filter((u) => u.id !== evt.lot.id),
            };
          case "bid.placed":
            return {
              ...prev,
              current_lot: prev.current_lot
                ? {
                    ...prev.current_lot,
                    current_bid: evt.current_bid,
                    leading_team_id: evt.leading_team_id,
                    bid_deadline: evt.bid_deadline,
                    next_bid_amount: evt.next_bid_amount,
                    passed_team_ids: [],
                    bids: [evt.bid, ...(prev.current_lot.bids || [])].slice(0, 15),
                  }
                : prev.current_lot,
            };
          case "lot.passed":
            return {
              ...prev,
              current_lot: prev.current_lot
                ? { ...prev.current_lot, passed_team_ids: evt.passed_team_ids }
                : prev.current_lot,
            };
          case "lot.sold":
            playSold();
            showBanner("SOLD", `SOLD! ${evt.player_name} → ${evt.team_name}`);
            return {
              ...prev,
              teams: evt.teams,
              sold_lots: [
                {
                  id: evt.lot_id,
                  player_id: evt.player_id,
                  player_name: evt.player_name,
                  sold_price: evt.sold_price,
                  sold_to_id: evt.team_id,
                },
                ...(prev.sold_lots || []),
              ],
            };
          case "lot.unsold":
            showBanner("UNSOLD", `UNSOLD: ${evt.player_name}`);
            return {
              ...prev,
              unsold_lots: [
                ...(prev.unsold_lots || []),
                { id: evt.lot_id, player_id: evt.player_id, player_name: evt.player_name },
              ],
            };
          case "auction.paused":
            return { ...prev, room: { ...prev.room, status: "PAUSED" } };
          case "auction.resumed":
            return {
              ...prev,
              room: { ...prev.room, status: "LIVE" },
              current_lot: prev.current_lot
                ? { ...prev.current_lot, bid_deadline: evt.bid_deadline }
                : prev.current_lot,
            };
          case "auction.undone":
            return {
              ...prev,
              room: { ...prev.room, status: "LIVE" },
              current_lot: evt.lot,
              teams: evt.teams,
            };
          case "host.changed":
            return {
              ...prev,
              room: { ...prev.room, host_team_id: evt.host_team_id },
              is_host: prev.my_team_id === evt.host_team_id,
            };
          case "chat.message":
            return {
              ...prev,
              recent_feed: [...(prev.recent_feed || []), { ...evt, event_type: "CHAT" }].slice(-50),
            };
          case "auction.ended":
            navigate(`/room/${upperCode}/results`, { replace: true });
            return { ...prev, room: { ...prev.room, status: "FINISHED" } };
          default:
            return prev;
        }
      });
    },
    [upperCode, navigate, playSold, setMuted]
  );

  const shouldConnect = hasToken || spectating;
  const { connected, clockOffsetMs, send } = useAuctionSocket(
    shouldConnect ? upperCode : null,
    { spectator: spectating, onEvent: handleEvent }
  );

  if (error && !roomMeta) {
    return (
      <div className="max-w-md mx-auto my-16 bg-red-950/40 border border-red-700 rounded-2xl p-6 text-center text-red-200 text-sm">
        {error}
      </div>
    );
  }

  if (!roomMeta) {
    return <div className="p-12 text-center text-slate-400 text-sm">Loading room {upperCode}...</div>;
  }

  if (!hasToken && !spectating) {
    return (
      <JoinRoomForm
        room={roomMeta}
        onJoined={() => setHasToken(true)}
        onSpectate={() => setSpectating(true)}
      />
    );
  }

  if (!state) {
    return (
      <div className="p-12 text-center text-slate-400 text-sm">
        Connecting to live auction room {upperCode}...
      </div>
    );
  }

  return (
    <div>
      {!connected && (
        <div className="bg-amber-950/80 border-b border-amber-700 text-amber-200 text-xs text-center py-1.5">
          Reconnecting to room {upperCode}...
        </div>
      )}
      {error && (
        <div className="max-w-4xl mx-auto mt-3 px-4">
          <div className="bg-red-950/60 border border-red-700 text-red-200 text-xs rounded-xl px-4 py-2.5">
            {error}
          </div>
        </div>
      )}

      {state.room.status === "LOBBY" ? (
        <LobbyView state={state} send={send} />
      ) : (
        <AuctionRoomView
          state={state}
          send={send}
          clockOffsetMs={clockOffsetMs}
          muted={muted}
          setMuted={setMuted}
          playTick={playTick}
          banner={banner}
        />
      )}
    </div>
  );
}
