import { useEffect, useMemo, useRef, useState } from "react";
import {
  Gavel,
  Pause,
  Play,
  SkipForward,
  Undo2,
  StopCircle,
  Volume2,
  VolumeX,
  Plane,
  Star,
  Send,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import InitialsAvatar from "../common/InitialsAvatar";
import CountdownRing from "./CountdownRing";
import { formatLakhs } from "../../utils/currency";

const STRUCTURED_MINS = {
  5: { WK: 1, BAT: 1, AR: 1, BOWL: 2 },
  6: { WK: 1, BAT: 2, AR: 1, BOWL: 2 },
  7: { WK: 1, BAT: 2, AR: 1, BOWL: 3 },
  8: { WK: 1, BAT: 3, AR: 1, BOWL: 3 },
  9: { WK: 1, BAT: 3, AR: 2, BOWL: 3 },
  10: { WK: 1, BAT: 4, AR: 2, BOWL: 3 },
  11: { WK: 1, BAT: 4, AR: 2, BOWL: 4 },
};

function computeBidDisabledReason(myTeam, lot, settings) {
  if (!myTeam) return "Spectator mode";
  if (!lot) return "Waiting for lot";
  if (lot.leading_team_id === myTeam.id) return "You are leading";

  const maxSquad = settings.max_squad_size || 15;
  if (myTeam.squad_count >= maxSquad) return "Squad is full";

  const bidAmount = lot.next_bid_amount;
  if (bidAmount > myTeam.purse_remaining) return "Exceeds purse";

  const player = lot.player;
  if (settings.overseas_limit && player.is_overseas && myTeam.overseas_count >= 8) {
    return "Overseas limit (8) reached";
  }

  const playingSize = settings.playing_team_size || 11;
  const slotsLeft = Math.max(0, playingSize - (myTeam.squad_count + 1));
  const minSlot = settings.base_price_mode === "flat" ? settings.flat_base_price_lakhs || 50 : 30;
  const reserve = slotsLeft * minSlot;
  if (myTeam.purse_remaining - bidAmount < reserve) {
    return `Reserve ${formatLakhs(reserve)} for slots`;
  }

  if (settings.composition_mode === "structured") {
    const reqs = STRUCTURED_MINS[playingSize] || STRUCTURED_MINS[11];
    const rc = { ...myTeam.role_counts, [player.role]: (myTeam.role_counts?.[player.role] || 0) + 1 };
    const needed = Object.entries(reqs).reduce((acc, [r, m]) => acc + Math.max(0, m - (rc[r] || 0)), 0);
    const remainingSlots = maxSquad - (myTeam.squad_count + 1);
    if (needed > remainingSlots) return "Breaks structured composition";
  }

  return null;
}

export default function AuctionRoomView({
  state,
  send,
  clockOffsetMs,
  muted,
  setMuted,
  playTick,
  banner,
}) {
  const { room, teams, current_lot: lot, upcoming, sold_lots, unsold_lots, recent_feed, my_team_id, is_host } = state;
  const settings = room.settings || {};
  const isPaused = room.status === "PAUSED";
  const totalSeconds = settings.bid_timer || 15;

  const [secondsLeft, setSecondsLeft] = useState(totalSeconds);
  const [sideTab, setSideTab] = useState("teams"); // teams | squad | upcoming | history | chat
  const [mobileTeamsOpen, setMobileTeamsOpen] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const lastBeepSecRef = useRef(null);

  const myTeam = useMemo(() => teams.find((t) => t.id === my_team_id), [teams, my_team_id]);
  const leadingTeam = useMemo(
    () => teams.find((t) => t.id === lot?.leading_team_id),
    [teams, lot?.leading_team_id]
  );

  useEffect(() => {
    lastBeepSecRef.current = null;
  }, [lot?.id, lot?.bid_deadline]);

  useEffect(() => {
    if (!lot?.bid_deadline || isPaused) return;
    const deadlineMs = new Date(lot.bid_deadline).getTime();

    const tick = () => {
      const serverNow = Date.now() + clockOffsetMs;
      const rem = Math.max(0, (deadlineMs - serverNow) / 1000);
      setSecondsLeft(rem);
      const ceilSec = Math.ceil(rem);
      if (ceilSec >= 1 && ceilSec <= 3 && lastBeepSecRef.current !== ceilSec) {
        lastBeepSecRef.current = ceilSec;
        playTick();
      }
    };
    tick();
    const id = setInterval(tick, 100);
    return () => clearInterval(id);
  }, [lot?.bid_deadline, isPaused, clockOffsetMs, playTick]);

  const disabledReason = computeBidDisabledReason(myTeam, lot, settings);
  const hasPassed = myTeam && lot?.passed_team_ids?.includes(myTeam.id);

  // Season Special stats view if pool_category === 'season_special'
  const player = lot?.player;
  const seasonStat = useMemo(() => {
    if (!player || settings.pool_category !== "season_special" || !settings.season) return null;
    return player.season_stats?.find((s) => s.season === Number(settings.season)) || null;
  }, [player, settings.pool_category, settings.season]);

  const mySquadLots = useMemo(
    () => (sold_lots || []).filter((l) => l.sold_to_id === my_team_id),
    [sold_lots, my_team_id]
  );

  function handleChatSubmit(e) {
    e.preventDefault();
    if (!chatInput.trim()) return;
    send({ type: "chat.send", message: chatInput.trim() });
    setChatInput("");
  }

  return (
    <div className="max-w-7xl mx-auto px-3 md:px-4 py-4 pb-28 lg:pb-6 space-y-4">
      {/* Top Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-arena-900 border border-slate-800 rounded-xl px-4 py-2.5">
        <div className="flex items-center gap-3 text-xs">
          <span className="font-mono font-bold text-amber-400">ROOM {room.code}</span>
          <span
            className={`px-2 py-0.5 rounded font-semibold ${
              isPaused ? "bg-amber-500/20 text-amber-300" : "bg-emerald-500/20 text-emerald-300"
            }`}
          >
            {isPaused ? "PAUSED" : lot?.round_number === 2 ? "UNSOLD ROUND" : "LIVE"}
          </span>
        </div>

        <div className="flex items-center gap-2">
          {is_host && (
            <div className="flex items-center gap-1.5">
              {isPaused ? (
                <button
                  onClick={() => send({ type: "host.resume" })}
                  className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1"
                >
                  <Play className="w-3.5 h-3.5" /> Resume
                </button>
              ) : (
                <button
                  onClick={() => send({ type: "host.pause" })}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold flex items-center gap-1"
                >
                  <Pause className="w-3.5 h-3.5" /> Pause
                </button>
              )}
              <button
                onClick={() => send({ type: "host.skip" })}
                title="Skip player"
                className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
              >
                <SkipForward className="w-4 h-4" />
              </button>
              <button
                onClick={() => send({ type: "host.undo" })}
                title="Undo last sale"
                className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
              >
                <Undo2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => send({ type: "host.end" })}
                title="End auction"
                className="p-1.5 rounded-lg bg-red-950/60 hover:bg-red-900 text-red-300"
              >
                <StopCircle className="w-4 h-4" />
              </button>
            </div>
          )}
          <button
            onClick={() => setMuted(!muted)}
            title={muted ? "Unmute sound" : "Mute sound"}
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
          >
            {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* SOLD / UNSOLD Banner */}
      {banner && (
        <div
          className={`rounded-xl p-4 text-center font-black tracking-wide text-lg border animate-bounce ${
            banner.type === "SOLD"
              ? "bg-emerald-500/20 border-emerald-500 text-emerald-300"
              : "bg-slate-800 border-slate-600 text-slate-300"
          }`}
        >
          {banner.text}
        </div>
      )}

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Center Stage: Player Card & Bidding (7 cols) */}
        <div className="lg:col-span-7 space-y-4">
          {lot && player ? (
            <div className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-5">
              {/* Player Header */}
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-center gap-4 min-w-0">
                  <InitialsAvatar name={player.name} color="#F59E0B" size="lg" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-2xl font-black text-white truncate">{player.name}</h2>
                      {player.is_overseas && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sky-500/20 text-sky-300 text-xs font-semibold">
                          <Plane className="w-3 h-3" /> Overseas
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 mt-1 text-xs text-slate-300">
                      <span className="px-2 py-0.5 rounded bg-slate-800 font-bold">{player.role}</span>
                      <span>Base: {formatLakhs(lot.base_price)}</span>
                      <span className="inline-flex items-center gap-1 text-amber-400 font-bold">
                        <Star className="w-3.5 h-3.5 fill-amber-400" /> {player.career_rating.toFixed(1)}
                      </span>
                    </div>
                  </div>
                </div>
                <CountdownRing secondsLeft={secondsLeft} totalSeconds={totalSeconds} isPaused={isPaused} />
              </div>

              {/* Stats Grid */}
              {seasonStat ? (
                <div className="bg-arena-950 border border-slate-800 rounded-xl p-3 space-y-2">
                  <div className="text-xs font-semibold text-amber-400">
                    IPL {settings.season} Season Stats
                  </div>
                  <div className="grid grid-cols-4 sm:grid-cols-6 gap-2 text-center text-xs">
                    <div><div className="text-slate-400">M</div><div className="font-bold text-white">{seasonStat.matches}</div></div>
                    <div><div className="text-slate-400">Runs</div><div className="font-bold text-white">{seasonStat.runs}</div></div>
                    <div><div className="text-slate-400">Avg</div><div className="font-bold text-white">{seasonStat.batting_avg ?? "-"}</div></div>
                    <div><div className="text-slate-400">SR</div><div className="font-bold text-white">{seasonStat.batting_sr}</div></div>
                    <div><div className="text-slate-400">Wkts</div><div className="font-bold text-white">{seasonStat.wickets}</div></div>
                    <div><div className="text-slate-400">Econ</div><div className="font-bold text-white">{seasonStat.economy ?? "-"}</div></div>
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="grid grid-cols-4 sm:grid-cols-6 gap-2 bg-arena-950 border border-slate-800 rounded-xl p-3 text-center text-xs">
                    <div><div className="text-slate-400">Matches</div><div className="font-bold text-white">{player.career_stats?.matches ?? 0}</div></div>
                    <div><div className="text-slate-400">Runs</div><div className="font-bold text-white">{player.career_stats?.runs ?? 0}</div></div>
                    <div><div className="text-slate-400">Avg</div><div className="font-bold text-white">{player.career_stats?.batting_avg ?? "-"}</div></div>
                    <div><div className="text-slate-400">SR</div><div className="font-bold text-white">{player.career_stats?.batting_sr ?? 0}</div></div>
                    <div><div className="text-slate-400">Wkts</div><div className="font-bold text-white">{player.career_stats?.wickets ?? 0}</div></div>
                    <div><div className="text-slate-400">Econ</div><div className="font-bold text-white">{player.career_stats?.economy ?? "-"}</div></div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                    {player.best_batting_season?.season && (
                      <div className="bg-arena-950 border border-slate-800 rounded-lg px-3 py-2">
                        <span className="text-amber-400 font-semibold">Best Bat ({player.best_batting_season.season}): </span>
                        <span className="text-slate-200">
                          {player.best_batting_season.runs} runs @ SR {player.best_batting_season.strike_rate}
                        </span>
                      </div>
                    )}
                    {player.best_bowling_season?.season && (
                      <div className="bg-arena-950 border border-slate-800 rounded-lg px-3 py-2">
                        <span className="text-emerald-400 font-semibold">Best Bowl ({player.best_bowling_season.season}): </span>
                        <span className="text-slate-200">
                          {player.best_bowling_season.wickets} wkts @ Econ {player.best_bowling_season.economy ?? "-"}
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Current Bid Banner */}
              <div className="flex items-center justify-between bg-arena-950 border border-slate-800 rounded-xl p-4">
                <div>
                  <div className="text-xs text-slate-400">
                    {lot.current_bid ? "Current Bid" : "Opening Base Price"}
                  </div>
                  <div className="text-3xl font-black text-amber-400">
                    {formatLakhs(lot.current_bid ?? lot.base_price)}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xs text-slate-400">Leading Team</div>
                  {leadingTeam ? (
                    <div className="flex items-center justify-end gap-2 mt-0.5">
                      <span
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: leadingTeam.color }}
                      />
                      <span className="font-bold text-white">{leadingTeam.name}</span>
                    </div>
                  ) : (
                    <div className="text-sm text-slate-500 font-medium">No bids yet</div>
                  )}
                </div>
              </div>

              {/* Desktop Bid & Pass Controls */}
              <div className="hidden lg:grid grid-cols-3 gap-3">
                <button
                  disabled={!!disabledReason || isPaused}
                  onClick={() => send({ type: "bid.place", lot_id: lot.id, amount: lot.next_bid_amount })}
                  className="col-span-2 py-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:bg-slate-800 disabled:text-slate-400 text-slate-950 font-black text-base flex items-center justify-center gap-2 transition-colors"
                >
                  <Gavel className="w-5 h-5" />
                  {disabledReason ? disabledReason : `BID ${formatLakhs(lot.next_bid_amount)}`}
                </button>
                <button
                  disabled={!myTeam || lot.leading_team_id === my_team_id || hasPassed || isPaused}
                  onClick={() => send({ type: "lot.pass", lot_id: lot.id })}
                  className="py-4 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 font-bold text-sm"
                >
                  {hasPassed ? "Passed ✓" : "Pass Lot"}
                </button>
              </div>
            </div>
          ) : (
            <div className="bg-arena-900 border border-slate-800 rounded-2xl p-10 text-center text-slate-400">
              Loading next player...
            </div>
          )}

          {/* Bid History for current lot */}
          {lot?.bids?.length > 0 && (
            <div className="bg-arena-900 border border-slate-800 rounded-2xl p-4">
              <div className="text-xs font-semibold text-slate-400 uppercase mb-2">Lot Bid History</div>
              <div className="flex flex-wrap gap-2">
                {lot.bids.slice(0, 8).map((b) => (
                  <span
                    key={b.id}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-arena-950 border border-slate-800 text-xs"
                  >
                    <span className="w-2 h-2 rounded-full" style={{ backgroundColor: b.team_color }} />
                    <span className="text-slate-200">{b.team_name}</span>
                    <span className="text-amber-400 font-bold">{formatLakhs(b.amount)}</span>
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Panel: Teams (scrollable for 15 teams), Squad, Upcoming, Sold/Unsold, Chat (5 cols) */}
        <div className="lg:col-span-5 bg-arena-900 border border-slate-800 rounded-2xl flex flex-col overflow-hidden">
          <div className="flex border-b border-slate-800 text-xs font-semibold overflow-x-auto">
            {[
              ["teams", `Teams (${teams.length})`],
              ["squad", `My Squad (${mySquadLots.length})`],
              ["upcoming", "Upcoming"],
              ["history", "Sold/Unsold"],
              ["chat", "Feed & Chat"],
            ].map(([id, label]) => (
              <button
                key={id}
                onClick={() => setSideTab(id)}
                className={`px-3.5 py-3 whitespace-nowrap border-b-2 transition-colors ${
                  sideTab === id
                    ? "border-amber-400 text-amber-300 bg-arena-950/50"
                    : "border-transparent text-slate-400 hover:text-slate-200"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="p-4 flex-1 max-h-[440px] overflow-y-auto space-y-2">
            {sideTab === "teams" && (
              <>
                <button
                  onClick={() => setMobileTeamsOpen((o) => !o)}
                  className="lg:hidden w-full flex items-center justify-between text-xs text-slate-400 pb-1"
                >
                  <span>Toggle compact/full team list</span>
                  {mobileTeamsOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                </button>
                <div className={`space-y-2 ${mobileTeamsOpen ? "" : "max-h-72 lg:max-h-none overflow-y-auto"}`}>
                  {teams.map((t) => (
                    <div
                      key={t.id}
                      className={`p-3 rounded-xl border text-xs flex items-center justify-between ${
                        t.id === lot?.leading_team_id
                          ? "bg-amber-500/10 border-amber-500/60"
                          : "bg-arena-950 border-slate-800"
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: t.color }} />
                        <div className="min-w-0">
                          <div className="font-bold text-white truncate">
                            {t.name} {t.id === my_team_id && <span className="text-sky-400">(You)</span>}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            WK:{t.role_counts?.WK || 0} BAT:{t.role_counts?.BAT || 0} AR:{t.role_counts?.AR || 0} BOWL:{t.role_counts?.BOWL || 0}
                          </div>
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-bold text-amber-400">{formatLakhs(t.purse_remaining)}</div>
                        <div className="text-[11px] text-slate-400">
                          {t.squad_count}/{settings.max_squad_size}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}

            {sideTab === "squad" && (
              <div className="space-y-2">
                {mySquadLots.length === 0 ? (
                  <p className="text-xs text-slate-400">No players bought yet.</p>
                ) : (
                  mySquadLots.map((l) => (
                    <div key={l.id} className="flex justify-between items-center bg-arena-950 border border-slate-800 rounded-lg px-3 py-2 text-xs">
                      <span className="text-white font-medium">
                        {l.player_name} <span className="text-slate-400">({l.role})</span>
                      </span>
                      <span className="text-amber-400 font-bold">{formatLakhs(l.sold_price)}</span>
                    </div>
                  ))
                )}
              </div>
            )}

            {sideTab === "upcoming" && (
              <div className="space-y-2">
                {(upcoming || []).map((u) => (
                  <div key={u.id} className="flex justify-between items-center bg-arena-950 border border-slate-800 rounded-lg px-3 py-2 text-xs">
                    <span className="text-slate-200">
                      {u.name} <span className="text-slate-400">({u.role})</span>
                    </span>
                    <span className="text-slate-400">Base {formatLakhs(u.base_price)}</span>
                  </div>
                ))}
              </div>
            )}

            {sideTab === "history" && (
              <div className="space-y-3 text-xs">
                <div>
                  <div className="text-emerald-400 font-semibold mb-1">Sold ({sold_lots?.length || 0})</div>
                  {(sold_lots || []).slice(0, 15).map((l) => (
                    <div key={l.id} className="flex justify-between py-1 border-b border-slate-800/60">
                      <span className="text-slate-200">{l.player_name}</span>
                      <span className="text-amber-400 font-semibold">{formatLakhs(l.sold_price)}</span>
                    </div>
                  ))}
                </div>
                <div>
                  <div className="text-slate-400 font-semibold mb-1">Unsold ({unsold_lots?.length || 0})</div>
                  {(unsold_lots || []).slice(0, 10).map((l) => (
                    <div key={l.id} className="py-1 text-slate-500">{l.player_name}</div>
                  ))}
                </div>
              </div>
            )}

            {sideTab === "chat" && (
              <div className="flex flex-col h-full justify-between space-y-3">
                <div className="space-y-1.5 text-xs">
                  {(recent_feed || []).map((f) => (
                    <div key={f.id} className="text-slate-300">
                      {f.event_type === "CHAT" ? (
                        <>
                          <span className="font-bold" style={{ color: f.team_color || "#FBBF24" }}>
                            {f.team_name}:{" "}
                          </span>
                          <span>{f.message}</span>
                        </>
                      ) : (
                        <span className="text-slate-400 italic">{f.message}</span>
                      )}
                    </div>
                  ))}
                </div>
                {settings.chat_enabled && myTeam && (
                  <form onSubmit={handleChatSubmit} className="flex gap-2 pt-2 border-t border-slate-800">
                    <input
                      type="text"
                      maxLength={300}
                      value={chatInput}
                      onChange={(e) => setChatInput(e.target.value)}
                      placeholder="Type a message..."
                      className="flex-1 bg-arena-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
                    />
                    <button type="submit" className="p-2 rounded-lg bg-amber-500 text-slate-950">
                      <Send className="w-3.5 h-3.5" />
                    </button>
                  </form>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Mobile Sticky Thumb-Friendly BID Bar */}
      {lot && (
        <div className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-arena-900/95 backdrop-blur border-t border-slate-800 p-3 flex gap-2">
          <button
            disabled={!!disabledReason || isPaused}
            onClick={() => send({ type: "bid.place", lot_id: lot.id, amount: lot.next_bid_amount })}
            className="flex-1 py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:bg-slate-800 disabled:text-slate-400 text-slate-950 font-black text-sm flex items-center justify-center gap-2"
          >
            <Gavel className="w-4 h-4" />
            {disabledReason ? disabledReason : `BID ${formatLakhs(lot.next_bid_amount)}`}
          </button>
          <button
            disabled={!myTeam || lot.leading_team_id === my_team_id || hasPassed || isPaused}
            onClick={() => send({ type: "lot.pass", lot_id: lot.id })}
            className="px-4 py-3.5 rounded-xl bg-slate-800 disabled:opacity-40 text-slate-200 font-bold text-xs"
          >
            {hasPassed ? "Passed" : "Pass"}
          </button>
        </div>
      )}
    </div>
  );
}
