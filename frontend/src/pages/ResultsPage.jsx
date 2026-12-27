import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Trophy, Download, Share2, RotateCcw, Award, Check } from "lucide-react";
import { fetchResults, rematchRoom, savePlayingXI } from "../api/client";
import { getStoredToken, setStoredToken } from "../ws/useAuctionSocket";
import { formatLakhs } from "../utils/currency";
import InitialsAvatar from "../components/common/InitialsAvatar";

export default function ResultsPage() {
  const { code } = useParams();
  const navigate = useNavigate();
  const upperCode = (code || "").toUpperCase();
  const token = getStoredToken(upperCode);

  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [selectedXI, setSelectedXI] = useState([]);
  const [captainId, setCaptainId] = useState(null);
  const [vcId, setVcId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    fetchResults(upperCode)
      .then((data) => {
        setResults(data);
        const first = data.leaderboard?.[0];
        if (first) {
          setSelectedXI(first.playing_xi_ids || []);
          setCaptainId(first.captain_id);
          setVcId(first.vice_captain_id);
        }
      })
      .catch((err) => setError(err.message));
  }, [upperCode]);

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

  const { leaderboard, awards, room } = results;
  const playingSize = room.settings?.playing_team_size || 11;

  function downloadCSV() {
    const rows = [["Team", "Player", "Role", "Overseas", "Rating", "Price (Lakhs)", "Auto Assigned"]];
    leaderboard.forEach((t) => {
      t.squad.forEach((p) => {
        rows.push([
          `"${t.name}"`,
          `"${p.name}"`,
          p.role,
          p.is_overseas ? "Yes" : "No",
          p.career_rating,
          p.sold_price,
          p.is_auto_assigned ? "Yes" : "No",
        ]);
      });
    });
    const csv = rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ipl-auction-${upperCode}-results.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function downloadImage() {
    const canvas = document.createElement("canvas");
    canvas.width = 1000;
    canvas.height = 160 + leaderboard.length * 70;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#070B14";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.fillStyle = "#F59E0B";
    ctx.font = "bold 28px sans-serif";
    ctx.fillText(`IPL AUCTION RESULTS • ROOM ${upperCode}`, 40, 55);

    ctx.fillStyle = "#94A3B8";
    ctx.font = "16px sans-serif";
    ctx.fillText("Unofficial Fan Project — Leaderboard Summary", 40, 85);

    leaderboard.forEach((t, idx) => {
      const y = 130 + idx * 70;
      ctx.fillStyle = "#0D1322";
      ctx.fillRect(40, y, 920, 56);
      ctx.fillStyle = t.color || "#F59E0B";
      ctx.fillRect(40, y, 8, 56);

      ctx.fillStyle = "#FFFFFF";
      ctx.font = "bold 20px sans-serif";
      ctx.fillText(`#${idx + 1}  ${t.name}`, 65, y + 35);

      ctx.fillStyle = "#94A3B8";
      ctx.font = "16px sans-serif";
      ctx.fillText(`Players: ${t.squad_count}  |  Purse Left: ${formatLakhs(t.purse_remaining)}`, 420, y + 35);

      ctx.fillStyle = "#FBBF24";
      ctx.font = "bold 22px sans-serif";
      ctx.fillText(`${t.score.total_score}/100`, 840, y + 36);
    });

    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = `ipl-auction-${upperCode}-leaderboard.png`;
    a.click();
  }

  async function handleSaveXI(team) {
    if (!token) return;
    setSaving(true);
    try {
      const updated = await savePlayingXI(upperCode, {
        session_token: token,
        playing_xi_ids: selectedXI,
        captain_id: captainId,
        vice_captain_id: vcId,
      });
      setResults(updated);
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleRematch() {
    if (!token) return;
    try {
      const res = await rematchRoom(upperCode, token);
      setStoredToken(res.room.code, res.session_token);
      navigate(`/room/${res.room.code}`);
    } catch (err) {
      alert(err.message);
    }
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 space-y-8">
      {/* Header & Actions */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-arena-900 border border-slate-800 rounded-2xl p-5">
        <div>
          <span className="text-xs uppercase tracking-widest text-amber-400 font-semibold">
            Room {upperCode} • Final Results
          </span>
          <h1 className="text-2xl font-black text-white mt-1 flex items-center gap-2">
            <Trophy className="w-6 h-6 text-amber-400" /> Auction Leaderboard
          </h1>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={downloadImage}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5"
          >
            <Download className="w-4 h-4" /> PNG
          </button>
          <button
            onClick={downloadCSV}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white flex items-center gap-1.5"
          >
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
            {copied ? "Link Copied" : "Share Results"}
          </button>
          {token && (
            <button
              onClick={handleRematch}
              className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold flex items-center gap-1.5"
            >
              <RotateCcw className="w-4 h-4" /> Rematch
            </button>
          )}
        </div>
      </div>

      {/* Awards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          ["Most Expensive Buy", awards.most_expensive_buy],
          ["Best Value Buy", awards.best_value_buy],
          ["Biggest Bidding War", awards.biggest_bidding_war],
        ].map(([title, item]) => (
          <div key={title} className="bg-arena-900 border border-slate-800 rounded-2xl p-4 space-y-1">
            <div className="text-xs text-amber-400 font-semibold flex items-center gap-1.5">
              <Award className="w-4 h-4" /> {title}
            </div>
            {item ? (
              <>
                <div className="text-lg font-bold text-white">{item.player_name}</div>
                <div className="text-xs text-slate-400">
                  {item.team_name} • {formatLakhs(item.sold_price)}
                  {item.bid_count ? ` • ${item.bid_count} bids` : ""}
                </div>
              </>
            ) : (
              <div className="text-xs text-slate-500">N/A</div>
            )}
          </div>
        ))}
      </div>

      {/* Leaderboard & Squads */}
      <div className="space-y-4">
        {leaderboard.map((t, idx) => (
          <div key={t.team_id} className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="text-xl font-black text-slate-500 w-7">#{idx + 1}</span>
                <InitialsAvatar name={t.name} color={t.color} />
                <div>
                  <h2 className="text-lg font-bold text-white">{t.name}</h2>
                  <p className="text-xs text-slate-400">
                    {t.squad_count} players • Purse left: {formatLakhs(t.purse_remaining)}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-4 text-xs">
                <div className="text-slate-400">
                  Quality: <strong className="text-white">{t.score.player_quality}</strong>/70 • Balance:{" "}
                  <strong className="text-white">{t.score.balance}</strong>/20 • Captaincy:{" "}
                  <strong className="text-white">{t.score.captaincy}</strong>/10
                </div>
                <div className="px-3 py-1.5 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-300 font-black text-base">
                  {t.score.total_score}/100
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
              {t.squad.map((p) => {
                const inXI = selectedXI.includes(p.player_id);
                return (
                  <div
                    key={p.player_id}
                    onClick={() => {
                      if (!token) return;
                      setSelectedXI((prev) =>
                        prev.includes(p.player_id)
                          ? prev.filter((id) => id !== p.player_id)
                          : prev.length < playingSize
                          ? [...prev, p.player_id]
                          : prev
                      );
                    }}
                    className={`cursor-pointer flex items-center justify-between px-3 py-2 rounded-xl border ${
                      inXI
                        ? "bg-amber-500/10 border-amber-500/50 text-white"
                        : "bg-arena-950 border-slate-800 text-slate-300"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="font-semibold truncate">
                        {p.name}{" "}
                        {p.is_auto_assigned && (
                          <span className="text-[10px] text-slate-400">(auto-assigned)</span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        {p.role} • Rtg {p.career_rating.toFixed(1)}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {token && inXI && (
                        <>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setCaptainId(p.player_id);
                            }}
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                              captainId === p.player_id
                                ? "bg-amber-500 text-slate-950"
                                : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            C
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setVcId(p.player_id);
                            }}
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                              vcId === p.player_id
                                ? "bg-sky-500 text-slate-950"
                                : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            VC
                          </button>
                        </>
                      )}
                      <span className="font-bold text-amber-400">{formatLakhs(p.sold_price)}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            {token && (
              <div className="flex justify-end">
                <button
                  disabled={saving}
                  onClick={() => handleSaveXI(t)}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white"
                >
                  {saving ? "Saving..." : `Save Playing ${playingSize} & C/VC`}
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
