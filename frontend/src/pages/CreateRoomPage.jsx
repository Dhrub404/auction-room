import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, AlertTriangle, Search, X } from "lucide-react";
import { autoCompleteCustomPool, createRoom, fetchPlayerMeta, fetchPlayers, previewRoomPool } from "../api/client";
import { setStoredToken } from "../ws/useAuctionSocket";
import { MAX_TEAMS, MIN_TEAMS, TEAM_COLORS } from "../utils/teamColors";
import { formatLakhs } from "../utils/currency";

const INITIAL_SETTINGS = {
  num_teams: 4,
  bid_timer: 15,
  team_size: 11,
  purse_lakhs: 12000,
  pool_category: "all_time_stars",
  season: 2024,
  season_top_n: 100,
  min_matches: 10,
  pool_size: 55,
  composition_mode: "structured",
  auction_order: "role_sets",
  base_price_mode: "auto",
  flat_base_price_lakhs: 50,
  bid_increment_mode: "auto",
  fixed_increment_lakhs: 10,
  unsold_round: true,
  overseas_limit: false,
  spectators_enabled: true,
  chat_enabled: true,
  sound_enabled: true,
  allowed_roles: ["WK", "BAT", "AR", "BOWL"],
  custom_player_ids: [],
  excluded_player_ids: [],
};

export default function CreateRoomPage() {
  const navigate = useNavigate();
  const [teamName, setTeamName] = useState("");
  const [teamColor, setTeamColor] = useState(TEAM_COLORS[0].hex);
  const [settings, setSettings] = useState(INITIAL_SETTINGS);
  const [seasons, setSeasons] = useState([]);
  const [preview, setPreview] = useState({
    valid: true,
    errors: [],
    suggestions: [],
    pool_count: 0,
    role_counts: {},
    required_by_role: {},
    pool_size_adjusted: false,
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  // Custom pool / exclusions search
  const [showCustomModal, setShowCustomModal] = useState(false);
  const [searchQ, setSearchQ] = useState("");
  const [searchResults, setSearchResults] = useState([]);

  useEffect(() => {
    fetchPlayerMeta()
      .then((m) => {
        setSeasons(m.seasons || []);
        if (m.seasons?.length) {
          setSettings((s) => ({ ...s, season: m.seasons[0] }));
        }
      })
      .catch(() => {});
  }, []);

  // Keep default pool_size synced when teams or team_size changes
  const updateSetting = (key, val) => {
    setSettings((prev) => {
      const next = { ...prev, [key]: val };
      if (key === "num_teams" || key === "team_size") {
        next.pool_size = Math.round(next.num_teams * next.team_size * 1.25);
      }
      return next;
    });
  };

  useEffect(() => {
    const t = setTimeout(() => {
      previewRoomPool(settings)
        .then(setPreview)
        .catch(() => {});
    }, 200);
    return () => clearTimeout(t);
  }, [settings]);

  useEffect(() => {
    if (!showCustomModal) return;
    fetchPlayers({ q: searchQ })
      .then((d) => setSearchResults(d.results || []))
      .catch(() => {});
  }, [showCustomModal, searchQ]);

  const toggleRole = (r) => {
    setSettings((prev) => {
      const exists = prev.allowed_roles.includes(r);
      const next = exists
        ? prev.allowed_roles.filter((x) => x !== r)
        : [...prev.allowed_roles, r];
      return { ...prev, allowed_roles: next.length ? next : [r] };
    });
  };

  const toggleCustomPlayer = (id) => {
    setSettings((prev) => {
      const has = prev.custom_player_ids.includes(id);
      return {
        ...prev,
        custom_player_ids: has
          ? prev.custom_player_ids.filter((x) => x !== id)
          : [...prev.custom_player_ids, id],
      };
    });
  };

  async function handleAutoCompletePool() {
    try {
      const res = await autoCompleteCustomPool(settings);
      setSettings((prev) => ({ ...prev, custom_player_ids: res.custom_player_ids || [] }));
    } catch (err) {
      setError(err.message);
    }
  }

  function applySuggestion(patch) {
    setSettings((prev) => {
      const next = { ...prev, ...patch };
      next.pool_size = Math.round(next.num_teams * next.team_size * 1.25);
      return next;
    });
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (!teamName.trim()) {
      setError("Please enter your team name.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await createRoom({
        team_name: teamName.trim(),
        team_color: teamColor,
        settings,
      });
      setStoredToken(res.room.code, res.session_token);
      navigate(`/room/${res.room.code}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
      <h1 className="text-2xl font-bold text-white">Create Auction Room</h1>

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Host Team */}
        <section className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-amber-400">
            Your Team
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Team Name</label>
              <input
                type="text"
                maxLength={40}
                value={teamName}
                onChange={(e) => setTeamName(e.target.value)}
                placeholder="e.g. Royal Strikers"
                className="w-full bg-arena-950 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-amber-500"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Team Colour</label>
              <div className="flex flex-wrap gap-2 pt-1">
                {TEAM_COLORS.map((c) => (
                  <button
                    key={c.hex}
                    type="button"
                    title={c.name}
                    onClick={() => setTeamColor(c.hex)}
                    className={`w-7 h-7 rounded-full border-2 transition-transform ${
                      teamColor === c.hex ? "border-white scale-110" : "border-transparent opacity-80"
                    }`}
                    style={{ backgroundColor: c.hex }}
                  />
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Core Rules */}
        <section className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-amber-400">
            Room Settings
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Number of Teams ({MIN_TEAMS}–{MAX_TEAMS})
              </label>
              <input
                type="number"
                min={MIN_TEAMS}
                max={MAX_TEAMS}
                value={settings.num_teams}
                onChange={(e) => updateSetting("num_teams", Number(e.target.value))}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Bid Timer</label>
              <select
                value={settings.bid_timer}
                onChange={(e) => updateSetting("bid_timer", Number(e.target.value))}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                {[5, 10, 15, 20, 25].map((t) => (
                  <option key={t} value={t}>
                    {t} seconds
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Purse per Team ({formatLakhs(settings.purse_lakhs)})
              </label>
              <input
                type="range"
                min={2000}
                max={20000}
                step={500}
                value={settings.purse_lakhs}
                onChange={(e) => updateSetting("purse_lakhs", Number(e.target.value))}
                className="w-full accent-amber-500 mt-2"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Team Size (5–11 players)</label>
              <input
                type="number"
                min={5}
                max={11}
                value={settings.team_size}
                onChange={(e) => updateSetting("team_size", Number(e.target.value))}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              />
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Team Composition</label>
              <select
                value={settings.composition_mode}
                onChange={(e) => updateSetting("composition_mode", e.target.value)}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                <option value="structured">Structured (Role minimums)</option>
                <option value="all_mixed">All Mixed (No role limits)</option>
              </select>
            </div>
          </div>
        </section>

        {/* Player Pool */}
        <section className="bg-arena-900 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-amber-400">
            Player Pool & Bidding Rules
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Player Pool</label>
              <select
                value={settings.pool_category}
                onChange={(e) => updateSetting("pool_category", e.target.value)}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                <option value="all_time_stars">All-Time Stars</option>
                <option value="season_special">Season Special</option>
                <option value="random_mix">Random Mix</option>
                <option value="emerging">Emerging Players (Last 3 seasons)</option>
                <option value="custom">Custom Pool</option>
              </select>
            </div>

            {settings.pool_category === "season_special" && (
              <>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Season</label>
                  <select
                    value={settings.season || ""}
                    onChange={(e) => updateSetting("season", Number(e.target.value))}
                    className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
                  >
                    {seasons.map((s) => (
                      <option key={s} value={s}>
                        IPL {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Top Players</label>
                  <select
                    value={settings.season_top_n || ""}
                    onChange={(e) =>
                      updateSetting("season_top_n", e.target.value ? Number(e.target.value) : null)
                    }
                    className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
                  >
                    <option value="50">Top 50</option>
                    <option value="100">Top 100</option>
                    <option value="150">Top 150</option>
                    <option value="">All Players</option>
                  </select>
                </div>
              </>
            )}

            {settings.pool_category === "random_mix" && (
              <div>
                <label className="block text-xs text-slate-400 mb-1">Min Career Matches</label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={settings.min_matches}
                  onChange={(e) => updateSetting("min_matches", Number(e.target.value))}
                  className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
                />
              </div>
            )}

            {settings.pool_category === "custom" ? (
              <div className="flex items-end">
                <button
                  type="button"
                  onClick={() => setShowCustomModal(true)}
                  className="w-full py-2 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-white text-xs font-semibold"
                >
                  Pick Custom Players ({settings.custom_player_ids.length} selected)
                </button>
              </div>
            ) : (
              <div>
                <label className="block text-xs text-slate-400 mb-1">Pool Size</label>
                <input
                  type="number"
                  min={settings.num_teams * settings.team_size}
                  value={settings.pool_size}
                  onChange={(e) => updateSetting("pool_size", Number(e.target.value))}
                  className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
                />
              </div>
            )}

            <div>
              <label className="block text-xs text-slate-400 mb-1">Auction Order</label>
              <select
                value={settings.auction_order}
                onChange={(e) => updateSetting("auction_order", e.target.value)}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                <option value="role_sets">By Role Sets</option>
                <option value="rating">By Rating</option>
                <option value="shuffled">Shuffled</option>
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Base Prices</label>
              <select
                value={settings.base_price_mode}
                onChange={(e) => updateSetting("base_price_mode", e.target.value)}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                <option value="auto">Auto from Rating</option>
                <option value="flat">Flat ₹50 L</option>
              </select>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Bid Increments</label>
              <select
                value={settings.bid_increment_mode}
                onChange={(e) => updateSetting("bid_increment_mode", e.target.value)}
                className="w-full bg-arena-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
              >
                <option value="auto">Auto Slabs (5L/10L/20L/25L)</option>
                <option value="fixed">Fixed ₹10 L</option>
              </select>
            </div>
          </div>

          {/* Roles + Toggles */}
          <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-slate-800">
            <span className="text-xs text-slate-400">Roles:</span>
            {["WK", "BAT", "AR", "BOWL"].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => toggleRole(r)}
                className={`px-3 py-1 rounded-lg text-xs font-semibold border ${
                  settings.allowed_roles.includes(r)
                    ? "bg-amber-500/20 border-amber-500 text-amber-300"
                    : "bg-arena-950 border-slate-700 text-slate-500"
                }`}
              >
                {r}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-2 text-xs">
            {[
              ["unsold_round", "Unsold Round"],
              ["overseas_limit", "Overseas Limit (Max 4)"],
              ["spectators_enabled", "Spectators"],
              ["chat_enabled", "Live Chat"],
              ["sound_enabled", "Sound Effects"],
            ].map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={!!settings[key]}
                  onChange={(e) => updateSetting(key, e.target.checked)}
                  className="accent-amber-500 rounded"
                />
                {label}
              </label>
            ))}
          </div>
        </section>

        {/* Pool Feasibility Banner */}
        <div
          className={`rounded-xl p-4 border text-sm flex items-start gap-3 ${
            preview.valid
              ? "bg-emerald-950/30 border-emerald-700/50 text-emerald-200"
              : "bg-red-950/40 border-red-700/60 text-red-200"
          }`}
        >
          {preview.valid ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
          )}
          <div className="space-y-2 flex-1">
            {preview.valid ? (
              <div>
                Pool ready: <strong>{preview.pool_count}</strong> players
                <span className="ml-2 text-xs text-emerald-300/90">
                  (WK: {preview.role_counts?.WK || 0}/{preview.required_by_role?.WK || 0}, BAT:{" "}
                  {preview.role_counts?.BAT || 0}/{preview.required_by_role?.BAT || 0}, AR:{" "}
                  {preview.role_counts?.AR || 0}/{preview.required_by_role?.AR || 0}, BOWL:{" "}
                  {preview.role_counts?.BOWL || 0}/{preview.required_by_role?.BOWL || 0})
                </span>
                {preview.pool_size_adjusted && (
                  <div className="text-xs text-amber-300 mt-1">
                    Pool size automatically raised to {preview.pool_count} to meet role quotas.
                  </div>
                )}
              </div>
            ) : (
              <>
                <ul className="list-disc list-inside space-y-1">
                  {(preview.errors || []).map((err, i) => (
                    <li key={i}>{err}</li>
                  ))}
                </ul>
                {preview.suggestions?.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <span className="text-xs text-slate-300 self-center">Quick fixes:</span>
                    {preview.suggestions.map((sug, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => applySuggestion(sug.patch)}
                        className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold"
                      >
                        {sug.label}
                      </button>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </div>

        {error && (
          <div className="bg-red-950/50 border border-red-700 text-red-200 rounded-xl p-3 text-sm">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting || !preview.valid}
          className="w-full py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-bold text-base transition-colors"
        >
          {submitting ? "Creating Room..." : "Create Auction Room"}
        </button>
      </form>

      {/* Custom Pool Modal */}
      {showCustomModal && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="bg-arena-900 border border-slate-700 rounded-2xl max-w-2xl w-full max-h-[80vh] flex flex-col p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="font-bold text-white">
                  Custom Player Pool ({settings.custom_player_ids.length} selected)
                </h3>
                <div className="text-xs text-slate-400 mt-0.5">
                  WK: {preview.role_counts?.WK || 0}/{preview.required_by_role?.WK || 0} • BAT:{" "}
                  {preview.role_counts?.BAT || 0}/{preview.required_by_role?.BAT || 0} • AR:{" "}
                  {preview.role_counts?.AR || 0}/{preview.required_by_role?.AR || 0} • BOWL:{" "}
                  {preview.role_counts?.BOWL || 0}/{preview.required_by_role?.BOWL || 0}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleAutoCompletePool}
                  className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold"
                >
                  Auto-complete pool
                </button>
                <button onClick={() => setShowCustomModal(false)} className="text-slate-400 hover:text-white">
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Search players to add..."
                className="w-full bg-arena-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-sm text-white"
              />
            </div>
            <div className="flex-1 overflow-y-auto space-y-1.5">
              {searchResults.map((p) => {
                const selected = settings.custom_player_ids.includes(p.id);
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => toggleCustomPlayer(p.id)}
                    className={`w-full flex items-center justify-between px-3 py-2 rounded-lg text-sm border ${
                      selected
                        ? "bg-amber-500/15 border-amber-500 text-white"
                        : "bg-arena-950 border-slate-800 text-slate-300"
                    }`}
                  >
                    <span>
                      {p.name} <span className="text-xs text-slate-400">({p.role})</span>
                    </span>
                    <span className="text-xs font-semibold">
                      {selected ? "Selected" : `Rtg ${p.career_rating.toFixed(1)}`}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
