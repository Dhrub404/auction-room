import { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Copy, Check, Share2, Crown, UserX, Play, Wifi, WifiOff } from "lucide-react";
import InitialsAvatar from "../common/InitialsAvatar";
import { formatLakhs } from "../../utils/currency";

export default function LobbyView({ state, send }) {
  const { room, teams, my_team_id, is_host } = state;
  const [copied, setCopied] = useState(false);

  const shareUrl = `${window.location.origin}/room/${room.code}`;
  const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(
    `Join my IPL Auction Room (${room.code}): ${shareUrl}`
  )}`;

  const myTeam = teams.find((t) => t.id === my_team_id);

  function copyLink() {
    navigator.clipboard.writeText(shareUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* Left: Teams */}
      <div className="lg:col-span-2 bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-white">
              Auction Lobby • <span className="font-mono text-amber-400">{room.code}</span>
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">
              {teams.length} / {room.settings?.num_teams} teams joined (minimum 2 to start)
            </p>
          </div>
          {myTeam && (
            <button
              onClick={() => send({ type: "team.ready", is_ready: !myTeam.is_ready })}
              className={`px-4 py-2 rounded-xl text-xs font-bold border transition-colors ${
                myTeam.is_ready
                  ? "bg-emerald-500/20 border-emerald-500 text-emerald-300"
                  : "bg-slate-800 border-slate-600 text-slate-200 hover:bg-slate-700"
              }`}
            >
              {myTeam.is_ready ? "Ready ✓" : "Mark Ready"}
            </button>
          )}
        </div>

        {/* Scrollable list supports up to 15 teams cleanly */}
        <div className="max-h-[460px] overflow-y-auto space-y-2 pr-1">
          {teams.map((t) => {
            const isHostTeam = t.id === room.host_team_id;
            return (
              <div
                key={t.id}
                className="flex items-center justify-between bg-arena-950 border border-slate-800 rounded-xl px-4 py-3"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <InitialsAvatar name={t.name} color={t.color} size="sm" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm text-white truncate">{t.name}</span>
                      {t.is_champion && (
                        <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-bold">
                          🏆 DEFENDING CHAMP {t.titles_won > 1 ? `(${t.titles_won}x)` : ""}
                        </span>
                      )}
                      {isHostTeam && (
                        <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 font-bold">
                          <Crown className="w-3 h-3" /> HOST
                        </span>
                      )}
                      {t.id === my_team_id && (
                        <span className="text-[10px] px-2 py-0.5 rounded bg-sky-500/20 text-sky-300 font-semibold">
                          YOU
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-[11px] text-slate-400">
                      {t.is_connected ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400">
                          <Wifi className="w-3 h-3" /> Online
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-slate-500">
                          <WifiOff className="w-3 h-3" /> Offline
                        </span>
                      )}
                      <span>• Purse: {formatLakhs(t.purse_remaining)}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span
                    className={`text-xs font-semibold px-2.5 py-1 rounded-lg ${
                      t.is_ready
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {t.is_ready ? "Ready" : "Waiting"}
                  </span>
                  {is_host && !isHostTeam && (
                    <button
                      onClick={() => send({ type: "team.kick", team_id: t.id })}
                      title="Remove team"
                      className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-950/40"
                    >
                      <UserX className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {is_host && (
          <button
            disabled={teams.length < 2}
            onClick={() => send({ type: "auction.start" })}
            className="w-full py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-bold text-sm flex items-center justify-center gap-2"
          >
            <Play className="w-4 h-4 fill-current" /> Start Auction
          </button>
        )}
      </div>

      {/* Right: Share & Settings */}
      <div className="space-y-4">
        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4 text-center">
          <div className="text-xs uppercase tracking-widest text-slate-400">Invite Friends</div>
          <div className="text-3xl font-mono font-black tracking-[0.25em] text-amber-400">
            {room.code}
          </div>
          <div className="bg-white p-3 rounded-xl inline-block">
            <QRCodeSVG value={shareUrl} size={132} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={copyLink}
              className="py-2.5 px-3 rounded-xl bg-arena-950 hover:bg-slate-800 border border-slate-700 text-xs font-semibold text-white flex items-center justify-center gap-1.5"
            >
              {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
              {copied ? "Copied!" : "Copy Link"}
            </button>
            <a
              href={whatsappUrl}
              target="_blank"
              rel="noreferrer"
              className="py-2.5 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white flex items-center justify-center gap-1.5"
            >
              <Share2 className="w-4 h-4" /> WhatsApp
            </a>
          </div>
        </div>

        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-2 text-xs text-slate-300">
          <div className="font-semibold text-white text-sm mb-2">Room Rules</div>
          <div className="flex justify-between">
            <span className="text-slate-400">Purse:</span>
            <span>{formatLakhs(room.settings?.purse_lakhs)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Timer:</span>
            <span>{room.settings?.bid_timer}s</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Team Size:</span>
            <span>{room.settings?.team_size || room.settings?.playing_team_size} players</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Composition:</span>
            <span className="capitalize">{room.settings?.composition_mode?.replace("_", " ")}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Overseas Limit:</span>
            <span>{room.settings?.overseas_limit ? "On (Max 4)" : "Off"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Unsold Round:</span>
            <span>{room.settings?.unsold_round ? "On" : "Off"}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
