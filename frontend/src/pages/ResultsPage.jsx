import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Trophy,
  Download,
  Share2,
  RotateCcw,
  Award,
  Check,
  Play,
  FastForward,
  ArrowUp,
  ArrowDown,
  ChevronDown,
  ChevronUp,
  Crown,
} from "lucide-react";
import { fetchResults, rematchRoom, saveLineup, simulateTournament } from "../api/client";
import { getStoredToken } from "../ws/useAuctionSocket";
import { formatLakhs } from "../utils/currency";
import InitialsAvatar from "../components/common/InitialsAvatar";

export default function ResultsPage() {
  const { code } = useParams();
  const navigate = useNavigate();
  const upperCode = (code || "").toUpperCase();
  const token = getStoredToken(upperCode);

  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  // 60s Lineup setup state
  const [myTeamId, setMyTeamId] = useState(null);
  const [batOrder, setBatOrder] = useState([]);
  const [bowlerIds, setBowlerIds] = useState([]);
  const [captainId, setCaptainId] = useState(null);
  const [secondsLeft, setSecondsLeft] = useState(60);
  const [simulating, setSimulating] = useState(false);
  const [savingLineup, setSavingLineup] = useState(false);

  // Reveal & Tabs state
  const [revealedCount, setRevealedCount] = useState(0);
  const [skippedToResults, setSkippedToResults] = useState(false);
  const [expandedMatch, setExpandedMatch] = useState(null);
  const [activeTab, setActiveTab] = useState("standings"); // standings | scorecards | stats | squads

  useEffect(() => {
    fetchResults(upperCode)
      .then((data) => {
        setResults(data);
        const first = data.leaderboard?.[0];
        if (first) {
          setMyTeamId(first.team_id);
          const squadIds = first.squad.map((p) => p.player_id);
          setBatOrder(first.playing_xi_ids?.length ? first.playing_xi_ids : squadIds);
          setBowlerIds(
            first.bowler_ids?.length
              ? first.bowler_ids
              : first.squad.filter((p) => p.role === "BOWL" || p.role === "AR").map((p) => p.player_id)
          );
          setCaptainId(first.captain_id || squadIds[0]);
        }
        if (data.tournament?.matches?.length) {
          setRevealedCount(1);
        }
      })
      .catch((err) => setError(err.message));
  }, [upperCode]);

  // 60s countdown before auto-simulating
  useEffect(() => {
    if (!results || results.tournament || !results.room?.lineup_deadline) return;
    const deadlineMs = new Date(results.room.lineup_deadline).getTime();

    const id = setInterval(() => {
      const rem = Math.max(0, Math.ceil((deadlineMs - Date.now()) / 1000));
      setSecondsLeft(rem);
      if (rem <= 0 && !simulating) {
        clearInterval(id);
        handleSimulate();
      }
    }, 500);
    return () => clearInterval(id);
  }, [results, simulating]);

  async function handleSimulate() {
    if (simulating) return;
    setSimulating(true);
    try {
      const updated = await simulateTournament(upperCode);
      setResults(updated);
      setRevealedCount(1);
    } catch (err) {
      setError(err.message);
    } finally {
      setSimulating(false);
    }
  }

  async function handleSaveLineup() {
    if (!token) return;
    setSavingLineup(true);
    try {
      const updated = await saveLineup(upperCode, {
        session_token: token,
        playing_xi_ids: batOrder,
        bowler_ids: bowlerIds,
        captain_id: captainId,
      });
      setResults(updated);
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingLineup(false);
    }
  }

  async function handleRematch() {
    if (!token) return;
    try {
      await rematchRoom(upperCode, token);
      navigate(`/room/${upperCode}`);
    } catch (err) {
      alert(err.message);
    }
  }

  if (error) {
    return (
      <div className="max-w-xl mx-auto my-12 bg-red-950/40 border border-red-700 rounded-2xl p-5 text-red-200 text-sm">
        {error}
      </div>
    );
  }

  if (!results) {
    return <div className="p-12 text-center text-slate-400 text-sm">Loading auction results...</div>;
  }

  const { leaderboard, awards, room, tournament } = results;
  const championTeam = leaderboard.find((t) => t.is_champion);

  // Pre-match 60s Lineup Setup Screen
  if (!tournament) {
    const selectedTeam = leaderboard.find((t) => t.team_id === myTeamId) || leaderboard[0];
    const pMap = Object.fromEntries((selectedTeam?.squad || []).map((p) => [p.player_id, p]));

    const moveBat = (idx, dir) => {
      const target = idx + dir;
      if (target < 0 || target >= batOrder.length) return;
      const copy = [...batOrder];
      [copy[idx], copy[target]] = [copy[target], copy[idx]];
      setBatOrder(copy);
    };

    const toggleBowler = (pid) => {
      setBowlerIds((prev) =>
        prev.includes(pid) ? prev.filter((x) => x !== pid) : [...prev, pid]
      );
    };

    return (
      <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <span className="text-xs uppercase tracking-widest text-amber-400 font-semibold">
              Pre-Match Setup • Room {upperCode}
            </span>
            <h1 className="text-2xl font-black text-white mt-1">Set Batting Order, Bowlers & Captain</h1>
            <p className="text-xs text-slate-400 mt-1">
              Tournament starts automatically in <strong className="text-amber-400">{secondsLeft}s</strong> (or click Simulate Now).
            </p>
          </div>
          <button
            disabled={simulating}
            onClick={handleSimulate}
            className="px-5 py-3 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm flex items-center gap-2 shrink-0"
          >
            <Play className="w-4 h-4 fill-current" />
            {simulating ? "Simulating..." : "Simulate Tournament"}
          </button>
        </div>

        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <select
              value={myTeamId || ""}
              onChange={(e) => {
                const tm = leaderboard.find((t) => t.team_id === e.target.value);
                setMyTeamId(e.target.value);
                if (tm) {
                  const ids = tm.squad.map((p) => p.player_id);
                  setBatOrder(tm.playing_xi_ids?.length ? tm.playing_xi_ids : ids);
                  setBowlerIds(
                    tm.bowler_ids?.length
                      ? tm.bowler_ids
                      : tm.squad.filter((p) => p.role === "BOWL" || p.role === "AR").map((p) => p.player_id)
                  );
                  setCaptainId(tm.captain_id || ids[0]);
                }
              }}
              className="bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white"
            >
              {leaderboard.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.name}
                </option>
              ))}
            </select>

            {token && (
              <button
                disabled={savingLineup}
                onClick={handleSaveLineup}
                className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-xs font-bold text-white"
              >
                {savingLineup ? "Saving..." : "Save Lineup"}
              </button>
            )}
          </div>

          <div className="space-y-2">
            {batOrder.map((pid, idx) => {
              const p = pMap[pid];
              if (!p) return null;
              const isBowl = bowlerIds.includes(pid);
              const isCap = captainId === pid;
              return (
                <div
                  key={pid}
                  className="flex items-center justify-between bg-arena-950 border border-slate-800 rounded-xl px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-slate-500 w-5">#{idx + 1}</span>
                    <div>
                      <div className="font-bold text-white">{p.name}</div>
                      <div className="text-[11px] text-slate-400">
                        {p.role} • Rtg {p.career_rating.toFixed(1)}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => toggleBowler(pid)}
                      className={`px-2 py-1 rounded font-semibold ${
                        isBowl ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      Bowler
                    </button>
                    <button
                      type="button"
                      onClick={() => setCaptainId(pid)}
                      className={`px-2 py-1 rounded font-bold ${
                        isCap ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      C
                    </button>
                    <button type="button" onClick={() => moveBat(idx, -1)} className="p-1 text-slate-400 hover:text-white">
                      <ArrowUp className="w-4 h-4" />
                    </button>
                    <button type="button" onClick={() => moveBat(idx, 1)} className="p-1 text-slate-400 hover:text-white">
                      <ArrowDown className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  const allMatches = tournament.matches || [];
  const allRevealed = skippedToResults || revealedCount >= allMatches.length;

  function downloadCSV() {
    const rows = [["Team", "Player", "Role", "Overseas", "Price (Lakhs)", "Matches", "Runs", "Balls", "SR", "Wickets", "Economy"]];
    (tournament.player_stats || []).forEach((ps) => {
      rows.push([
        `"${ps.team_name}"`,
        `"${ps.name}"`,
        ps.role,
        "",
        "",
        ps.matches,
        ps.runs,
        ps.balls,
        ps.strike_rate,
        ps.wickets,
        ps.economy,
      ]);
    });
    const csv = rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ipl-tournament-${upperCode}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function downloadImage() {
    const standings = tournament.standings || [];
    const canvas = document.createElement("canvas");
    canvas.width = 1000;
    canvas.height = 170 + standings.length * 64;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#070B14";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.fillStyle = "#F59E0B";
    ctx.font = "bold 28px sans-serif";
    ctx.fillText(`CHAMPION: ${tournament.champion?.name || ""} • ROOM ${upperCode}`, 40, 55);

    ctx.fillStyle = "#94A3B8";
    ctx.font = "15px sans-serif";
    ctx.fillText(`Unofficial Fan Project • Seed #${tournament.seed} • ${tournament.total_overs} Overs`, 40, 85);

    standings.forEach((s, idx) => {
      const y = 125 + idx * 64;
      ctx.fillStyle = "#0D1322";
      ctx.fillRect(40, y, 920, 52);
      ctx.fillStyle = s.color || "#F59E0B";
      ctx.fillRect(40, y, 8, 52);
      ctx.fillStyle = "#FFFFFF";
      ctx.font = "bold 19px sans-serif";
      ctx.fillText(`#${idx + 1}  ${s.name}`, 65, y + 33);
      ctx.fillStyle = "#94A3B8";
      ctx.font = "15px sans-serif";
      ctx.fillText(`P:${s.played}  W:${s.won}  L:${s.lost}  NRR:${s.nrr >= 0 ? "+" : ""}${s.nrr}`, 480, y + 33);
      ctx.fillStyle = "#FBBF24";
      ctx.font = "bold 20px sans-serif";
      ctx.fillText(`${s.points} pts`, 860, y + 34);
    });

    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = `ipl-champion-${upperCode}.png`;
    a.click();
  }

  // Match-by-match reveal view
  if (!allRevealed) {
    const m = allMatches[revealedCount - 1] || allMatches[0];
    return (
      <div className="max-w-3xl mx-auto px-4 py-10 space-y-6">
        <div className="flex items-center justify-between">
          <span className="text-xs uppercase tracking-widest text-amber-400 font-bold">
            Match {m.match_number} of {allMatches.length}
          </span>
          <button
            onClick={() => setSkippedToResults(true)}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <FastForward className="w-4 h-4" /> Skip to Results
          </button>
        </div>

        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {[m.innings1, m.innings2].map((inn, i) => (
              <div key={i} className="bg-arena-950 border border-slate-800 rounded-xl p-4">
                <div className="text-xs text-slate-400">{i === 0 ? "1st Innings" : "2nd Innings"}</div>
                <div className="text-lg font-bold text-white mt-0.5">{inn.team_name}</div>
                <div className="text-3xl font-black text-amber-400 mt-1">
                  {inn.runs}/{inn.wickets} <span className="text-sm text-slate-400 font-normal">({inn.overs} ov)</span>
                </div>
              </div>
            ))}
          </div>
          <div className="text-center py-2 text-base font-bold text-emerald-400">{m.margin}</div>
          <div className="text-center text-xs text-slate-400">
            Player of the Match: <strong className="text-white">{m.potm?.name}</strong>
          </div>
        </div>

        <button
          onClick={() => setRevealedCount((c) => c + 1)}
          className="w-full py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm"
        >
          {revealedCount < allMatches.length ? "Reveal Next Match" : "View Final Standings"}
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 space-y-6">
      {/* Champion Banner */}
      <div className="bg-gradient-to-r from-amber-500/20 via-arena-900 to-arena-900 border border-amber-500/40 rounded-2xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-amber-500 flex items-center justify-center text-slate-950 shrink-0">
            <Trophy className="w-8 h-8" />
          </div>
          <div>
            <div className="text-xs uppercase tracking-widest text-amber-400 font-bold">
              Room {upperCode} Champion • Seed #{tournament.seed}
            </div>
            <h1 className="text-3xl font-black text-white mt-0.5">{tournament.champion?.name}</h1>
            <p className="text-xs text-slate-300 mt-0.5">
              {tournament.champion?.won} Wins • {tournament.champion?.points} Pts • NRR{" "}
              {tournament.champion?.nrr >= 0 ? "+" : ""}
              {tournament.champion?.nrr}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button onClick={downloadImage} className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5">
            <Download className="w-4 h-4" /> PNG
          </button>
          <button onClick={downloadCSV} className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5">
            <Download className="w-4 h-4" /> CSV
          </button>
          <button
            onClick={() => {
              navigator.clipboard.writeText(window.location.href);
              setCopied(true);
              setTimeout(() => setCopied(false), 2000);
            }}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Share2 className="w-4 h-4" />}
            {copied ? "Copied" : "Share"}
          </button>
          {token && (
            <button
              onClick={handleRematch}
              className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-black flex items-center gap-1.5"
            >
              {championTeam ? <Crown className="w-4 h-4" /> : <RotateCcw className="w-4 h-4" />}
              {championTeam ? "Defend Your Title / Rematch" : "Rejoin / Rematch"}
            </button>
          )}
        </div>
      </div>

      {/* Tournament & Auction Awards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
        {[
          ["Orange Cap", tournament.tournament_awards?.orange_cap, (x) => `${x.runs} runs (SR ${x.strike_rate})`],
          ["Purple Cap", tournament.tournament_awards?.purple_cap, (x) => `${x.wickets} wkts (Econ ${x.economy})`],
          ["Tournament MVP", tournament.tournament_awards?.mvp, (x) => `${x.mvp_points} pts (${x.team_name})`],
          ["Most Expensive", awards.most_expensive_buy, (x) => `${formatLakhs(x.sold_price)} (${x.team_name})`],
        ].map(([label, item, sub]) => (
          <div key={label} className="bg-arena-900 border border-slate-800 rounded-xl p-3.5">
            <div className="text-amber-400 font-semibold flex items-center gap-1">
              <Award className="w-3.5 h-3.5" /> {label}
            </div>
            <div className="text-sm font-bold text-white mt-1 truncate">{item?.name || item?.player_name || "N/A"}</div>
            <div className="text-slate-400 mt-0.5 truncate">{item ? sub(item) : "-"}</div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-800 text-xs font-semibold overflow-x-auto">
        {[
          ["standings", "Points Table"],
          ["scorecards", `Scorecards (${allMatches.length})`],
          ["stats", "Player Tournament Stats"],
          ["squads", "Auction Squads & Ratings"],
        ].map(([id, label]) => (
          <button
            key={id}
            onClick={() => setActiveTab(id)}
            className={`px-4 py-3 border-b-2 whitespace-nowrap ${
              activeTab === id ? "border-amber-400 text-amber-300" : "border-transparent text-slate-400 hover:text-white"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === "standings" && (
        <div className="bg-arena-900 border border-slate-800 rounded-2xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="border-b border-slate-800 text-xs text-slate-400">
              <tr>
                <th className="py-3 px-4">#</th>
                <th className="py-3 px-4">Team</th>
                <th className="py-3 px-3 text-right">P</th>
                <th className="py-3 px-3 text-right">W</th>
                <th className="py-3 px-3 text-right">L</th>
                <th className="py-3 px-3 text-right">NRR</th>
                <th className="py-3 px-4 text-right">Pts</th>
              </tr>
            </thead>
            <tbody>
              {(tournament.standings || []).map((s, idx) => (
                <tr key={s.team_id} className="border-b border-slate-800/60">
                  <td className="py-3 px-4 font-bold text-slate-400">{idx + 1}</td>
                  <td className="py-3 px-4 flex items-center gap-2.5">
                    <InitialsAvatar name={s.name} color={s.color} size="sm" />
                    <span className="font-bold text-white">{s.name}</span>
                  </td>
                  <td className="py-3 px-3 text-right">{s.played}</td>
                  <td className="py-3 px-3 text-right text-emerald-400 font-semibold">{s.won}</td>
                  <td className="py-3 px-3 text-right text-slate-400">{s.lost}</td>
                  <td className="py-3 px-3 text-right font-mono text-xs">{s.nrr >= 0 ? `+${s.nrr}` : s.nrr}</td>
                  <td className="py-3 px-4 text-right font-black text-amber-400">{s.points}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "scorecards" && (
        <div className="space-y-3">
          {allMatches.map((m) => {
            const isOpen = expandedMatch === m.match_number;
            return (
              <div key={m.match_number} className="bg-arena-900 border border-slate-800 rounded-2xl overflow-hidden">
                <button
                  onClick={() => setExpandedMatch(isOpen ? null : m.match_number)}
                  className="w-full px-5 py-4 flex items-center justify-between text-left hover:bg-arena-800/40"
                >
                  <div>
                    <div className="text-xs text-amber-400 font-semibold">
                      Match {m.match_number} • POTM: {m.potm?.name}
                    </div>
                    <div className="text-sm font-bold text-white mt-0.5">
                      {m.innings1.team_name} {m.innings1.runs}/{m.innings1.wickets} ({m.innings1.overs}) vs{" "}
                      {m.innings2.team_name} {m.innings2.runs}/{m.innings2.wickets} ({m.innings2.overs})
                    </div>
                    <div className="text-xs text-emerald-400 mt-0.5">{m.margin}</div>
                  </div>
                  {isOpen ? <ChevronUp className="w-5 h-5 text-slate-400" /> : <ChevronDown className="w-5 h-5 text-slate-400" />}
                </button>

                {isOpen && (
                  <div className="border-t border-slate-800 p-5 grid grid-cols-1 lg:grid-cols-2 gap-6 text-xs">
                    {[m.innings1, m.innings2].map((inn, i) => (
                      <div key={i} className="space-y-3">
                        <div className="font-bold text-white text-sm">
                          {inn.team_name} — {inn.runs}/{inn.wickets} ({inn.overs} ov, Extras {inn.extras.total})
                        </div>
                        <table className="w-full text-left">
                          <thead className="text-slate-400 border-b border-slate-800">
                            <tr><th className="py-1">Batter</th><th className="text-right">R</th><th className="text-right">B</th><th className="text-right">4s</th><th className="text-right">6s</th><th className="text-right">SR</th></tr>
                          </thead>
                          <tbody>
                            {inn.batters.map((b) => (
                              <tr key={b.player_id} className="border-b border-slate-800/40">
                                <td className="py-1">
                                  <div className="text-slate-200 font-medium">{b.name}</div>
                                  <div className="text-[10px] text-slate-500">{b.dismissal}</div>
                                </td>
                                <td className="text-right font-bold text-white">{b.runs}</td>
                                <td className="text-right text-slate-400">{b.balls}</td>
                                <td className="text-right text-slate-400">{b.fours}</td>
                                <td className="text-right text-slate-400">{b.sixes}</td>
                                <td className="text-right text-slate-400">{b.sr}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        <table className="w-full text-left">
                          <thead className="text-slate-400 border-b border-slate-800">
                            <tr><th className="py-1">Bowler</th><th className="text-right">O</th><th className="text-right">R</th><th className="text-right">W</th><th className="text-right">Econ</th></tr>
                          </thead>
                          <tbody>
                            {inn.bowlers.map((bw) => (
                              <tr key={bw.player_id} className="border-b border-slate-800/40">
                                <td className="py-1 text-slate-200">{bw.name}</td>
                                <td className="text-right text-slate-400">{bw.overs}</td>
                                <td className="text-right text-slate-400">{bw.runs}</td>
                                <td className="text-right font-bold text-emerald-400">{bw.wickets}</td>
                                <td className="text-right text-slate-400">{bw.economy}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {activeTab === "stats" && (
        <div className="bg-arena-900 border border-slate-800 rounded-2xl overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2.5 px-3">Player</th>
                <th className="py-2.5 px-2">Team</th>
                <th className="py-2.5 px-2 text-right">M</th>
                <th className="py-2.5 px-2 text-right">Runs</th>
                <th className="py-2.5 px-2 text-right">B</th>
                <th className="py-2.5 px-2 text-right">SR</th>
                <th className="py-2.5 px-2 text-right">4s/6s</th>
                <th className="py-2.5 px-2 text-right">Ov</th>
                <th className="py-2.5 px-2 text-right">Wkts</th>
                <th className="py-2.5 px-2 text-right">Econ</th>
                <th className="py-2.5 px-2 text-right">Best</th>
                <th className="py-2.5 px-3 text-right">Ct</th>
              </tr>
            </thead>
            <tbody>
              {(tournament.player_stats || []).map((p) => (
                <tr key={`${p.team_id}-${p.player_id}`} className="border-b border-slate-800/50">
                  <td className="py-2 px-3 font-semibold text-white">{p.name}</td>
                  <td className="py-2 px-2 text-slate-400">{p.team_name}</td>
                  <td className="py-2 px-2 text-right">{p.matches}</td>
                  <td className="py-2 px-2 text-right font-bold text-amber-400">{p.runs}</td>
                  <td className="py-2 px-2 text-right">{p.balls}</td>
                  <td className="py-2 px-2 text-right">{p.strike_rate}</td>
                  <td className="py-2 px-2 text-right">{p.fours}/{p.sixes}</td>
                  <td className="py-2 px-2 text-right">{p.overs}</td>
                  <td className="py-2 px-2 text-right font-bold text-emerald-400">{p.wickets}</td>
                  <td className="py-2 px-2 text-right">{p.economy}</td>
                  <td className="py-2 px-2 text-right">{p.best_figures}</td>
                  <td className="py-2 px-3 text-right">{p.catches}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "squads" && (
        <div className="space-y-4">
          {leaderboard.map((t) => (
            <div key={t.team_id} className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <InitialsAvatar name={t.name} color={t.color} size="sm" />
                  <div>
                    <div className="font-bold text-white">{t.name}</div>
                    <div className="text-xs text-slate-400">
                      Purse Left: {formatLakhs(t.purse_remaining)} • Team Rating: {t.score.total_score}/100
                    </div>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
                {t.squad.map((p) => (
                  <div key={p.player_id} className="flex justify-between bg-arena-950 border border-slate-800 rounded-lg px-3 py-2">
                    <span className="text-slate-200">
                      {p.name} <span className="text-slate-400">({p.role})</span>
                      {p.is_auto_assigned && <span className="ml-1 text-[10px] text-amber-400">(auto-assigned)</span>}
                    </span>
                    <span className="font-bold text-amber-400">{formatLakhs(p.sold_price)}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
