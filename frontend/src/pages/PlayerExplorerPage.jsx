import { useEffect, useState } from "react";
import { Search, ShieldAlert, Star, Plane } from "lucide-react";
import { fetchPlayerDetail, fetchPlayerMeta, fetchPlayers } from "../api/client";
import { formatLakhs } from "../utils/currency";
import InitialsAvatar from "../components/common/InitialsAvatar";

const ROLE_COLORS = {
  WK: "#38BDF8",
  BAT: "#F59E0B",
  AR: "#A855F7",
  BOWL: "#10B981",
};

export default function PlayerExplorerPage() {
  const [meta, setMeta] = useState({ seasons: [], total_players: 0, unverified_count: 0 });
  const [players, setPlayers] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [season, setSeason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    fetchPlayerMeta()
      .then(setMeta)
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    fetchPlayers({ q, role, season, page })
      .then((data) => {
        if (!active) return;
        setPlayers(data.results || []);
        setCount(data.count || 0);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [q, role, season, page]);

  async function openDetail(id) {
    setDetailLoading(true);
    try {
      const data = await fetchPlayerDetail(id);
      setSelected(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-arena-900 border border-slate-800 rounded-2xl p-5">
        <div>
          <span className="text-xs uppercase tracking-widest text-amber-400 font-semibold">
            Phase 1 • Cricsheet Data Pipeline
          </span>
          <h1 className="text-2xl font-bold text-white mt-1">IPL Player Database Explorer</h1>
          <p className="text-sm text-slate-400 mt-1">
            {meta.total_players} players seeded • {meta.seasons.length} IPL seasons
            {meta.unverified_count > 0 && (
              <span className="ml-2 inline-flex items-center gap-1 text-amber-300">
                <ShieldAlert className="w-3.5 h-3.5" /> {meta.unverified_count} unverified in overrides
              </span>
            )}
          </p>
        </div>

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Search player..."
              className="bg-arena-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
            />
          </div>

          <select
            value={role}
            onChange={(e) => {
              setRole(e.target.value);
              setPage(1);
            }}
            className="bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
          >
            <option value="">All Roles</option>
            <option value="WK">WK</option>
            <option value="BAT">BAT</option>
            <option value="AR">AR</option>
            <option value="BOWL">BOWL</option>
          </select>

          <select
            value={season}
            onChange={(e) => {
              setSeason(e.target.value);
              setPage(1);
            }}
            className="bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
          >
            <option value="">All Seasons</option>
            {meta.seasons.map((s) => (
              <option key={s} value={s}>
                IPL {s}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="bg-red-950/50 border border-red-700/60 text-red-200 rounded-xl p-4 text-sm">
          {error}
        </div>
      )}

      {/* Grid */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="h-44 rounded-2xl bg-arena-900 border border-slate-800 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {players.map((p) => (
            <button
              key={p.id}
              onClick={() => openDetail(p.id)}
              className="text-left bg-arena-900 hover:bg-arena-800/80 border border-slate-800 hover:border-amber-500/50 rounded-2xl p-4 transition-all flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <InitialsAvatar name={p.name} color={ROLE_COLORS[p.role] || "#F59E0B"} />
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <h2 className="font-semibold text-white truncate">{p.name}</h2>
                      {p.is_overseas && (
                        <Plane className="w-3.5 h-3.5 text-sky-400 shrink-0" title="Overseas" />
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-xs text-slate-400 mt-0.5">
                      <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-200 font-medium">
                        {p.role}
                      </span>
                      <span>Base: {formatLakhs(p.base_price_lakhs)}</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1 bg-amber-500/15 border border-amber-500/30 text-amber-300 px-2.5 py-1 rounded-lg text-xs font-bold shrink-0">
                  <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
                  {p.career_rating.toFixed(1)}
                </div>
              </div>

              <div className="grid grid-cols-4 gap-2 pt-2 border-t border-slate-800/80 text-center">
                <div>
                  <div className="text-[11px] text-slate-400">Matches</div>
                  <div className="text-sm font-semibold text-white">{p.career_stats?.matches ?? 0}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-400">Runs</div>
                  <div className="text-sm font-semibold text-white">{p.career_stats?.runs ?? 0}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-400">SR</div>
                  <div className="text-sm font-semibold text-white">{p.career_stats?.batting_sr ?? 0}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-400">Wkts</div>
                  <div className="text-sm font-semibold text-white">{p.career_stats?.wickets ?? 0}</div>
                </div>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Pagination */}
      {count > 24 && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-slate-400">
            Showing page {page} of {Math.ceil(count / 24)} ({count} players)
          </span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="px-3 py-1.5 rounded-lg bg-arena-900 border border-slate-700 text-xs disabled:opacity-40"
            >
              Previous
            </button>
            <button
              disabled={page >= Math.ceil(count / 24)}
              onClick={() => setPage((p) => p + 1)}
              className="px-3 py-1.5 rounded-lg bg-arena-900 border border-slate-700 text-xs disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {(selected || detailLoading) && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setSelected(null)}
        >
          <div
            className="bg-arena-900 border border-slate-700 rounded-2xl max-w-3xl w-full max-h-[85vh] overflow-y-auto p-6 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            {detailLoading || !selected ? (
              <p className="text-sm text-slate-400">Loading player stats...</p>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <InitialsAvatar
                      name={selected.name}
                      color={ROLE_COLORS[selected.role] || "#F59E0B"}
                      size="lg"
                    />
                    <div>
                      <h2 className="text-xl font-bold text-white">{selected.name}</h2>
                      <p className="text-xs text-slate-400">
                        {selected.role} • Cricsheet ID: {selected.cricsheet_id} • Base:{" "}
                        {formatLakhs(selected.base_price_lakhs)}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => setSelected(null)}
                    className="px-3 py-1 rounded-lg bg-slate-800 text-xs text-slate-300 hover:bg-slate-700"
                  >
                    Close
                  </button>
                </div>

                {/* Best Seasons */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  {selected.best_batting_season?.season && (
                    <div className="bg-arena-950 border border-slate-800 rounded-xl p-3">
                      <div className="text-amber-400 font-semibold mb-1">
                        Best Batting Season ({selected.best_batting_season.season})
                      </div>
                      <div className="text-slate-200">
                        {selected.best_batting_season.runs} runs • Avg{" "}
                        {selected.best_batting_season.average ?? "-"} • SR{" "}
                        {selected.best_batting_season.strike_rate} • HS{" "}
                        {selected.best_batting_season.highest_score}
                        {selected.best_batting_season.highest_score_not_out ? "*" : ""}
                      </div>
                    </div>
                  )}
                  {selected.best_bowling_season?.season && (
                    <div className="bg-arena-950 border border-slate-800 rounded-xl p-3">
                      <div className="text-emerald-400 font-semibold mb-1">
                        Best Bowling Season ({selected.best_bowling_season.season})
                      </div>
                      <div className="text-slate-200">
                        {selected.best_bowling_season.wickets} wkts • Econ{" "}
                        {selected.best_bowling_season.economy ?? "-"} • Best{" "}
                        {selected.best_bowling_season.best_figures}
                      </div>
                    </div>
                  )}
                </div>

                {/* Per-season table */}
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-3">Season</th>
                        <th className="py-2 px-2 text-right">M</th>
                        <th className="py-2 px-2 text-right">Runs</th>
                        <th className="py-2 px-2 text-right">Avg</th>
                        <th className="py-2 px-2 text-right">SR</th>
                        <th className="py-2 px-2 text-right">Ov</th>
                        <th className="py-2 px-2 text-right">Wkts</th>
                        <th className="py-2 px-2 text-right">Econ</th>
                        <th className="py-2 pl-2 text-right">Rating</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selected.season_stats.map((s) => (
                        <tr key={s.season} className="border-b border-slate-800/60 text-slate-200">
                          <td className="py-1.5 pr-3 font-medium">{s.season}</td>
                          <td className="py-1.5 px-2 text-right">{s.matches}</td>
                          <td className="py-1.5 px-2 text-right">{s.runs}</td>
                          <td className="py-1.5 px-2 text-right">{s.batting_avg ?? "-"}</td>
                          <td className="py-1.5 px-2 text-right">{s.batting_sr}</td>
                          <td className="py-1.5 px-2 text-right">{s.overs_display}</td>
                          <td className="py-1.5 px-2 text-right">{s.wickets}</td>
                          <td className="py-1.5 px-2 text-right">{s.economy ?? "-"}</td>
                          <td className="py-1.5 pl-2 text-right font-semibold text-amber-400">
                            {s.overall_rating.toFixed(1)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
