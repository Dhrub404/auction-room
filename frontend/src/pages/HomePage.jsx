import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Gavel, Users, Database, ArrowRight } from "lucide-react";

export default function HomePage() {
  const [code, setCode] = useState("");
  const navigate = useNavigate();

  function handleJoinSubmit(e) {
    e.preventDefault();
    const cleaned = code.trim().toUpperCase();
    if (cleaned.length === 6) {
      navigate(`/room/${cleaned}`);
    }
  }

  return (
    <div className="max-w-5xl mx-auto px-4 py-12 md:py-20 space-y-12">
      {/* Hero */}
      <div className="text-center space-y-4">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs font-semibold uppercase tracking-widest">
          <Gavel className="w-3.5 h-3.5" /> Live Multiplayer IPL Auction
        </div>
        <h1 className="text-4xl md:text-6xl font-black tracking-tight text-white">
          Build Your Dream <span className="text-amber-400">IPL Squad</span>
        </h1>
        <p className="text-slate-400 max-w-2xl mx-auto text-base md:text-lg">
          Create a private auction room for 2 to 15 friends, share the 6-character code,
          and bid live on real Cricsheet IPL player stats. No login or signup required.
        </p>
      </div>

      {/* Action Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Create Room */}
        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between space-y-6 hover:border-amber-500/50 transition-colors">
          <div className="space-y-2">
            <div className="w-11 h-11 rounded-xl bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
              <Gavel className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold text-white">Create Auction Room</h2>
            <p className="text-sm text-slate-400">
              Host a room, choose team count (2–15), purse, timer, player pool, and composition rules.
            </p>
          </div>
          <Link
            to="/create"
            className="w-full py-3.5 px-5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 transition-colors"
          >
            Create Room <ArrowRight className="w-4 h-4" />
          </Link>
        </div>

        {/* Join Room */}
        <div className="bg-arena-900 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between space-y-6 hover:border-sky-500/50 transition-colors">
          <div className="space-y-2">
            <div className="w-11 h-11 rounded-xl bg-sky-500/15 border border-sky-500/30 flex items-center justify-center text-sky-400">
              <Users className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold text-white">Join Room by Code</h2>
            <p className="text-sm text-slate-400">
              Enter the 6-character room code shared by your host to pick your team name and colour.
            </p>
          </div>
          <form onSubmit={handleJoinSubmit} className="flex gap-2">
            <input
              type="text"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="CODE (e.g. X9K2MP)"
              className="flex-1 bg-arena-950 border border-slate-700 rounded-xl px-4 py-3 text-sm font-mono uppercase tracking-widest text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
            />
            <button
              type="submit"
              disabled={code.trim().length !== 6}
              className="px-5 py-3 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 font-bold text-sm transition-colors"
            >
              Join
            </button>
          </form>
        </div>
      </div>

      {/* Player Explorer link */}
      <div className="text-center">
        <Link
          to="/players"
          className="inline-flex items-center gap-2 text-sm text-slate-400 hover:text-amber-400 transition-colors"
        >
          <Database className="w-4 h-4" /> Browse Cricsheet IPL Player Database
        </Link>
      </div>
    </div>
  );
}
