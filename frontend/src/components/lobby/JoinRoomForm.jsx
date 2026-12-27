import { useState } from "react";
import { joinRoom } from "../../api/client";
import { setStoredToken } from "../../ws/useAuctionSocket";
import { TEAM_COLORS } from "../../utils/teamColors";

export default function JoinRoomForm({ room, onJoined, onSpectate }) {
  const usedColors = new Set((room?.teams || []).map((t) => t.color));
  const availableColors = TEAM_COLORS.filter((c) => !usedColors.has(c.hex));

  const [teamName, setTeamName] = useState("");
  const [teamColor, setTeamColor] = useState(
    availableColors[0]?.hex || TEAM_COLORS[0].hex
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const isLobby = room?.status === "LOBBY";
  const isFull = (room?.teams?.length || 0) >= (room?.settings?.num_teams || 4);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (!teamName.trim()) {
      setError("Please enter a team name.");
      return;
    }
    setLoading(true);
    try {
      const res = await joinRoom(room.code, {
        team_name: teamName.trim(),
        team_color: teamColor,
      });
      setStoredToken(room.code, res.session_token);
      onJoined?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-md mx-auto my-12 bg-arena-900 border border-slate-800 rounded-2xl p-6 space-y-5">
      <div>
        <span className="text-xs font-mono uppercase tracking-widest text-amber-400">
          Room {room.code}
        </span>
        <h1 className="text-2xl font-bold text-white mt-1">Join Auction Room</h1>
        <p className="text-xs text-slate-400 mt-1">
          {room.teams.length} / {room.settings?.num_teams} teams joined
        </p>
      </div>

      {isLobby && !isFull ? (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Unique Team Name</label>
            <input
              type="text"
              maxLength={40}
              value={teamName}
              onChange={(e) => setTeamName(e.target.value)}
              placeholder="e.g. Super Kings XI"
              className="w-full bg-arena-950 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-amber-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-400 mb-2">Pick Team Colour</label>
            <div className="flex flex-wrap gap-2">
              {TEAM_COLORS.map((c) => {
                const taken = usedColors.has(c.hex);
                return (
                  <button
                    key={c.hex}
                    type="button"
                    disabled={taken}
                    title={taken ? `${c.name} (taken)` : c.name}
                    onClick={() => setTeamColor(c.hex)}
                    className={`w-7 h-7 rounded-full border-2 transition-transform ${
                      taken
                        ? "opacity-20 cursor-not-allowed border-transparent"
                        : teamColor === c.hex
                        ? "border-white scale-110"
                        : "border-transparent opacity-80"
                    }`}
                    style={{ backgroundColor: c.hex }}
                  />
                );
              })}
            </div>
          </div>

          {error && (
            <div className="bg-red-950/50 border border-red-700 text-red-200 rounded-xl p-3 text-xs">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm"
          >
            {loading ? "Joining..." : "Join as Team"}
          </button>
        </form>
      ) : (
        <div className="bg-slate-800/60 border border-slate-700 rounded-xl p-4 text-sm text-slate-300">
          {!isLobby
            ? "This auction has already started."
            : "This room is full."}
        </div>
      )}

      {room.settings?.spectators_enabled && (
        <button
          type="button"
          onClick={onSpectate}
          className="w-full py-2.5 rounded-xl bg-arena-950 hover:bg-slate-800 border border-slate-700 text-slate-300 text-xs font-semibold"
        >
          Watch as Spectator
        </button>
      )}
    </div>
  );
}
