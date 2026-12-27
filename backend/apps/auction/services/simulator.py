"""Statistical ball-by-ball T20/IPL tournament simulator."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any

from apps.auction.services import sim_config as cfg


OUTCOME_KEYS = ("0", "1", "2", "3", "4", "6", "wicket", "wide", "noball")


@dataclass
class SimPlayer:
    player_id: int
    name: str
    role: str
    career_rating: float
    phase_stats: dict[str, dict[str, int]]
    balls_bowled_career: int = 0
    is_keeper: bool = False
    catches_per_match: float = 0.35


@dataclass
class SimTeam:
    team_id: str
    name: str
    color: str
    batting_order: list[SimPlayer]  # ordered 0..team_size-1
    bowler_ids: list[int]           # preferred bowlers
    captain_id: int
    fielding_rating: float = 0.5    # 0..1


@dataclass
class BatterLine:
    player_id: int
    name: str
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    out: bool = False
    dismissal: str = "not out"


@dataclass
class BowlerLine:
    player_id: int
    name: str
    balls: int = 0
    runs: int = 0
    wickets: int = 0
    wides: int = 0
    noballs: int = 0

    @property
    def overs_str(self) -> str:
        return f"{self.balls // 6}.{self.balls % 6}"


def _phase_for_over(over_idx: int, total_overs: int) -> str:
    pp_end = max(2, round(total_overs * 0.3))
    death_start = max(pp_end + 1, total_overs - max(2, round(total_overs * 0.25)))
    if over_idx < pp_end:
        return "powerplay"
    if over_idx < death_start:
        return "middle"
    return "death"


def _normalize_probs(raw: dict[str, float]) -> dict[str, float]:
    clamped = {k: max(0.0005, float(v)) for k, v in raw.items()}
    total = sum(clamped.values())
    return {k: v / total for k, v in clamped.items()}


def _player_phase_probs(
    p: SimPlayer,
    phase: str,
    is_batter: bool,
) -> dict[str, float]:
    prior = cfg.DEFAULT_PHASE_PRIORS[phase]
    ps = p.phase_stats.get(phase, {})

    if is_batter:
        balls = float(ps.get("bat_balls", 0))
        prior_n = cfg.BATTER_PRIOR_BALLS
        denom = balls + prior_n
        probs = {}
        for k in ("0", "1", "2", "3", "4", "6"):
            obs = float(ps.get(f"bat_{k}", 0))
            probs[k] = (obs + prior_n * prior[k]) / denom
        obs_w = float(ps.get("bat_w", 0))
        probs["wicket"] = (obs_w + prior_n * prior["wicket"]) / denom
        probs["wide"] = prior["wide"]
        probs["noball"] = prior["noball"]
        return _normalize_probs(probs)
    else:
        legal_balls = float(ps.get("bowl_balls", 0))
        wides = float(ps.get("bowl_wd", 0))
        noballs = float(ps.get("bowl_nb", 0))
        total_deliveries = legal_balls + wides + noballs
        prior_n = cfg.BOWLER_PRIOR_BALLS
        denom = total_deliveries + prior_n
        probs = {}
        for k in ("0", "1", "2", "3", "4", "6"):
            obs = float(ps.get(f"bowl_{k}", 0))
            probs[k] = (obs + prior_n * prior[k]) / denom
        probs["wicket"] = (float(ps.get("bowl_w", 0)) + prior_n * prior["wicket"]) / denom
        probs["wide"] = (wides + prior_n * prior["wide"]) / denom
        probs["noball"] = (noballs + prior_n * prior["noball"]) / denom
        return _normalize_probs(probs)


def _ball_probabilities(
    batter: SimPlayer,
    bowler: SimPlayer,
    bat_pos_idx: int,
    team_size: int,
    phase: str,
    fielding_team: SimTeam,
    h2h_map: dict[tuple[int, int], dict[str, int]],
    bat_form: float,
    bowl_form: float,
    captain_boost: float,
    wickets_down: int,
    req_rr: float | None,
) -> dict[str, float]:
    bat_p = _player_phase_probs(batter, phase, is_batter=True)
    bowl_p = _player_phase_probs(bowler, phase, is_batter=False)

    # Blend batter & bowler
    blended = {
        k: cfg.BATTER_WEIGHT * bat_p[k] + cfg.BOWLER_WEIGHT * bowl_p[k]
        for k in OUTCOME_KEYS
    }

    # Blend Head-to-Head if available
    h2h = h2h_map.get((batter.player_id, bowler.player_id))
    if h2h and h2h.get("balls", 0) > 0:
        hb = float(h2h["balls"])
        w_h2h = hb / (hb + cfg.H2H_PRIOR_BALLS)
        tot = hb + float(h2h.get("wides", 0))
        dots = float(h2h.get("dots", 0))
        fours = float(h2h.get("fours", 0))
        sixes = float(h2h.get("sixes", 0))
        wkts = float(h2h.get("wickets", 0))
        singles = max(0.0, hb - dots - fours - sixes - wkts)
        h2h_dist = _normalize_probs({
            "0": dots / tot,
            "1": (singles * 0.8) / tot,
            "2": (singles * 0.18) / tot,
            "3": (singles * 0.02) / tot,
            "4": fours / tot,
            "6": sixes / tot,
            "wicket": wkts / tot,
            "wide": float(h2h.get("wides", 0)) / tot,
            "noball": float(h2h.get("noballs", 0)) / tot,
        })
        blended = {
            k: (1.0 - w_h2h) * blended[k] + w_h2h * h2h_dist[k]
            for k in OUTCOME_KEYS
        }

    # Part-time / non-bowler penalty
    if bowler.role in ("WK", "BAT") or bowler.balls_bowled_career < 30:
        for k in ("4", "6", "1", "2"):
            blended[k] *= cfg.PART_TIME_BOWLER_RUN_MULT
        blended["wicket"] *= cfg.PART_TIME_BOWLER_WKT_MULT
        blended["wide"] *= cfg.PART_TIME_BOWLER_EXTRA_MULT
        blended["noball"] *= cfg.PART_TIME_BOWLER_EXTRA_MULT

    # Tail-ender batting penalty
    if bat_pos_idx >= math.ceil(team_size * 0.68) or (batter.role == "BOWL" and bat_pos_idx >= 5):
        for k in ("4", "6"):
            blended[k] *= cfg.TAILENDER_BAT_RUN_MULT
        blended["wicket"] *= cfg.TAILENDER_BAT_WKT_MULT

    # Form + Captain + Fielding adjustments
    # bat_form > 1 increases boundary & decreases wicket; bowl_form > 1 increases wicket & decreases boundary
    attack_mult = (bat_form / bowl_form) * (1.0 + captain_boost)
    blended["4"] *= attack_mult
    blended["6"] *= attack_mult
    blended["wicket"] *= (bowl_form / bat_form) * (1.0 + fielding_team.fielding_rating * cfg.FIELDING_MAX_WKT_BOOST)

    # Chase pressure & wickets in hand
    if req_rr is not None and req_rr > 9.5:
        blended["4"] *= (1.0 + cfg.CHASE_PRESSURE_RUN_BOOST)
        blended["6"] *= (1.0 + cfg.CHASE_PRESSURE_RUN_BOOST)
        blended["wicket"] *= (1.0 + cfg.CHASE_PRESSURE_WKT_RISK)

    if wickets_down >= max(3, team_size // 2):
        blended["wicket"] *= (1.0 + cfg.WICKETS_IN_HAND_COLLAPSE_WKT)

    return _normalize_probs(blended)


def _choose_bowler_for_over(
    bowlers: list[SimPlayer],
    bowler_overs_used: dict[int, int],
    max_overs_per_bowler: int,
    last_bowler_id: int | None,
    phase: str,
) -> SimPlayer:
    eligible = [
        b for b in bowlers
        if bowler_overs_used[b.player_id] < max_overs_per_bowler and b.player_id != last_bowler_id
    ]
    if not eligible:
        eligible = [b for b in bowlers if bowler_overs_used[b.player_id] < max_overs_per_bowler]
    if not eligible:
        eligible = bowlers

    # Prefer specialist bowlers/ARs over part-timers, and higher-rated bowlers in powerplay/death
    def score(b: SimPlayer) -> float:
        role_bonus = {"BOWL": 40.0, "AR": 30.0, "BAT": 5.0, "WK": 0.0}.get(b.role, 0.0)
        exp_bonus = min(15.0, b.balls_bowled_career / 40.0)
        return role_bonus + exp_bonus + b.career_rating * 0.25

    eligible.sort(key=score, reverse=True)
    # Pick from top 2 to add realistic rotation
    return eligible[0] if len(eligible) == 1 or phase == "death" else eligible[0]


def simulate_innings(
    batting_team: SimTeam,
    bowling_team: SimTeam,
    total_overs: int,
    rng: random.Random,
    h2h_map: dict[tuple[int, int], dict[str, int]],
    target: int | None = None,
    max_wickets_override: int | None = None,
) -> dict[str, Any]:
    team_size = len(batting_team.batting_order)
    max_wickets = max_wickets_override if max_wickets_override is not None else max(1, team_size - 1)
    max_overs_per_bowler = math.ceil(total_overs / 5.0)

    bat_lines = [
        BatterLine(player_id=p.player_id, name=p.name) for p in batting_team.batting_order
    ]
    # Build bowling pool (preferred bowlers first, then all players)
    bowl_map = {p.player_id: p for p in bowling_team.batting_order}
    ordered_bowlers = [bowl_map[pid] for pid in bowling_team.bowler_ids if pid in bowl_map]
    for p in bowling_team.batting_order:
        if p.player_id not in {b.player_id for b in ordered_bowlers}:
            ordered_bowlers.append(p)

    bowl_lines: dict[int, BowlerLine] = {
        p.player_id: BowlerLine(player_id=p.player_id, name=p.name) for p in ordered_bowlers
    }
    bowler_overs_used: dict[int, int] = {p.player_id: 0 for p in ordered_bowlers}

    # Per-match player form
    form: dict[int, float] = {}
    for p in batting_team.batting_order + bowling_team.batting_order:
        form[p.player_id] = max(0.78, min(1.25, rng.gauss(1.0, cfg.FORM_STDDEV)))

    cap_bat = next((p for p in batting_team.batting_order if p.player_id == batting_team.captain_id), None)
    cap_bowl = next((p for p in bowling_team.batting_order if p.player_id == bowling_team.captain_id), None)
    captain_boost = (((cap_bat.career_rating if cap_bat else 70.0) - (cap_bowl.career_rating if cap_bowl else 70.0)) / 100.0) * cfg.CAPTAIN_MAX_BOOST

    striker_idx = 0
    non_striker_idx = 1 if team_size > 1 else 0
    next_batter_idx = 2

    total_runs = 0
    wickets = 0
    wides = 0
    noballs = 0
    legal_balls = 0
    last_bowler_id = None
    catches_by_player: dict[int, int] = {}

    for over_idx in range(total_overs):
        if wickets >= max_wickets or (target is not None and total_runs >= target):
            break

        phase = _phase_for_over(over_idx, total_overs)
        bowler = _choose_bowler_for_over(
            ordered_bowlers, bowler_overs_used, max_overs_per_bowler, last_bowler_id, phase
        )
        last_bowler_id = bowler.player_id
        b_line = bowl_lines[bowler.player_id]

        over_legal = 0
        free_hit = False
        while over_legal < 6:
            if wickets >= max_wickets or (target is not None and total_runs >= target):
                break

            striker = batting_team.batting_order[striker_idx]
            balls_rem = max(1, total_overs * 6 - legal_balls)
            req_rr = ((target - total_runs) * 6.0 / balls_rem) if target is not None else None

            probs = _ball_probabilities(
                batter=striker,
                bowler=bowler,
                bat_pos_idx=striker_idx,
                team_size=team_size,
                phase=phase,
                fielding_team=bowling_team,
                h2h_map=h2h_map,
                bat_form=form[striker.player_id],
                bowl_form=form[bowler.player_id],
                captain_boost=captain_boost,
                wickets_down=wickets,
                req_rr=req_rr,
            )

            r = rng.random()
            cum = 0.0
            outcome = "0"
            for k in OUTCOME_KEYS:
                cum += probs[k]
                if r <= cum:
                    outcome = k
                    break

            if outcome == "wide":
                total_runs += 1
                wides += 1
                b_line.runs += 1
                b_line.wides += 1
                continue

            if outcome == "noball":
                total_runs += 1
                noballs += 1
                b_line.runs += 1
                b_line.noballs += 1
                bat_lines[striker_idx].balls += 1
                free_hit = True
                continue

            # Legal ball
            over_legal += 1
            legal_balls += 1
            b_line.balls += 1
            s_line = bat_lines[striker_idx]
            s_line.balls += 1

            if outcome == "wicket" and not free_hit:
                wickets += 1
                b_line.wickets += 1
                s_line.out = True
                # Pick dismissal type & fielder for catches
                if rng.random() < 0.62:
                    catcher = rng.choice(bowling_team.batting_order)
                    catches_by_player[catcher.player_id] = catches_by_player.get(catcher.player_id, 0) + 1
                    s_line.dismissal = f"c {catcher.name} b {bowler.name}"
                else:
                    s_line.dismissal = f"b {bowler.name}"

                if wickets < max_wickets and next_batter_idx < team_size:
                    striker_idx = next_batter_idx
                    next_batter_idx += 1
                free_hit = False
            else:
                runs_scored = 0 if outcome == "wicket" else int(outcome)
                free_hit = False
                total_runs += runs_scored
                s_line.runs += runs_scored
                b_line.runs += runs_scored
                if runs_scored == 4:
                    s_line.fours += 1
                elif runs_scored == 6:
                    s_line.sixes += 1

                if runs_scored in (1, 3):
                    striker_idx, non_striker_idx = non_striker_idx, striker_idx

        bowler_overs_used[bowler.player_id] += 1
        striker_idx, non_striker_idx = non_striker_idx, striker_idx

    extras_total = wides + noballs
    overs_str = f"{legal_balls // 6}.{legal_balls % 6}"

    return {
        "team_id": batting_team.team_id,
        "team_name": batting_team.name,
        "runs": total_runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs": overs_str,
        "extras": {"total": extras_total, "wides": wides, "noballs": noballs},
        "batters": [
            {
                "player_id": b.player_id,
                "name": b.name,
                "runs": b.runs,
                "balls": b.balls,
                "fours": b.fours,
                "sixes": b.sixes,
                "out": b.out,
                "dismissal": b.dismissal,
                "sr": round((b.runs / b.balls) * 100.0, 1) if b.balls > 0 else 0.0,
            }
            for b in bat_lines
            if b.balls > 0 or b.out
        ],
        "bowlers": [
            {
                "player_id": bw.player_id,
                "name": bw.name,
                "overs": bw.overs_str,
                "balls": bw.balls,
                "runs": bw.runs,
                "wickets": bw.wickets,
                "economy": round((bw.runs / bw.balls) * 6.0, 2) if bw.balls > 0 else 0.0,
                "wides": bw.wides,
                "noballs": bw.noballs,
            }
            for bw in bowl_lines.values()
            if bw.balls > 0 or bw.wides > 0 or bw.noballs > 0
        ],
        "catches": catches_by_player,
    }


def simulate_match(
    team_a: SimTeam,
    team_b: SimTeam,
    total_overs: int,
    seed: int,
    h2h_map: dict[tuple[int, int], dict[str, int]],
) -> dict[str, Any]:
    rng = random.Random(seed)
    # Toss
    if rng.random() < 0.5:
        first, second = team_a, team_b
    else:
        first, second = team_b, team_a

    inn1 = simulate_innings(first, second, total_overs, rng, h2h_map, target=None)
    inn2 = simulate_innings(second, first, total_overs, rng, h2h_map, target=inn1["runs"] + 1)

    super_over = None
    if inn1["runs"] > inn2["runs"]:
        winner_id = first.team_id
        margin = f"{first.name} won by {inn1['runs'] - inn2['runs']} runs"
    elif inn2["runs"] > inn1["runs"]:
        winner_id = second.team_id
        wkts_left = max(1, (len(second.batting_order) - 1) - inn2["wickets"])
        margin = f"{second.name} won by {wkts_left} wickets"
    else:
        # Super Over!
        so1 = simulate_innings(second, first, 1, rng, h2h_map, target=None, max_wickets_override=2)
        so2 = simulate_innings(first, second, 1, rng, h2h_map, target=so1["runs"] + 1, max_wickets_override=2)
        super_over = {"innings1": so1, "innings2": so2}
        if so1["runs"] > so2["runs"]:
            winner_id = second.team_id
            margin = f"{second.name} won via Super Over"
        elif so2["runs"] > so1["runs"]:
            winner_id = first.team_id
            margin = f"{first.name} won via Super Over"
        else:
            # Boundary count tiebreaker
            b1 = sum(b["fours"] + b["sixes"] for b in inn1["batters"])
            b2 = sum(b["fours"] + b["sixes"] for b in inn2["batters"])
            winner_id = first.team_id if b1 >= b2 else second.team_id
            winner_name = first.name if winner_id == first.team_id else second.name
            margin = f"{winner_name} won on boundary count after tied Super Over"

    # Player of the Match (impact points across both innings)
    impact: dict[int, tuple[str, float]] = {}
    for inn in (inn1, inn2):
        win_bonus = 15.0 if inn["team_id"] == winner_id else 0.0
        for b in inn["batters"]:
            pts = b["runs"] * 1.0 + b["sixes"] * 2.0 + win_bonus
            prev = impact.get(b["player_id"], (b["name"], 0.0))[1]
            impact[b["player_id"]] = (b["name"], prev + pts)
        for bw in inn["bowlers"]:
            pts = bw["wickets"] * 25.0 - bw["runs"] * 0.25 + (15.0 if inn["team_id"] != winner_id else 0.0)
            prev = impact.get(bw["player_id"], (bw["name"], 0.0))[1]
            impact[bw["player_id"]] = (bw["name"], prev + pts)

    potm_id, (potm_name, _) = max(impact.items(), key=lambda x: x[1][1]) if impact else (None, ("N/A", 0.0))

    return {
        "team_a_id": team_a.team_id,
        "team_b_id": team_b.team_id,
        "innings1": inn1,
        "innings2": inn2,
        "super_over": super_over,
        "winner_id": winner_id,
        "margin": margin,
        "potm": {"player_id": potm_id, "name": potm_name},
    }


def generate_schedule(teams: list[SimTeam]) -> list[tuple[SimTeam, SimTeam]]:
    n = len(teams)
    pairs: list[tuple[SimTeam, SimTeam]] = []
    if n == 2:
        # Best of 3
        pairs = [(teams[0], teams[1]), (teams[1], teams[0]), (teams[0], teams[1])]
    elif n in (3, 4):
        # Double round-robin
        for _ in range(2):
            for i in range(n):
                for j in range(i + 1, n):
                    pairs.append((teams[i], teams[j]))
    else:
        # Single round-robin
        for i in range(n):
            for j in range(i + 1, n):
                pairs.append((teams[i], teams[j]))
    return pairs


def simulate_tournament(
    teams: list[SimTeam],
    team_size: int,
    seed: int,
    h2h_map: dict[tuple[int, int], dict[str, int]],
) -> dict[str, Any]:
    total_overs = max(10, 2 * team_size - 2)
    schedule = generate_schedule(teams)

    matches = []
    table: dict[str, dict[str, Any]] = {
        t.team_id: {
            "team_id": t.team_id,
            "name": t.name,
            "color": t.color,
            "played": 0,
            "won": 0,
            "lost": 0,
            "points": 0,
            "runs_for": 0,
            "balls_for": 0,
            "runs_against": 0,
            "balls_against": 0,
            "nrr": 0.0,
            "avg_rating": round(sum(p.career_rating for p in t.batting_order) / max(1, len(t.batting_order)), 2),
        }
        for t in teams
    }
    h2h_wins: dict[tuple[str, str], int] = {}
    player_agg: dict[tuple[str, int], dict[str, Any]] = {}

    def _ensure_p(team_id: str, team_name: str, p: SimPlayer) -> dict[str, Any]:
        k = (team_id, p.player_id)
        if k not in player_agg:
            player_agg[k] = {
                "team_id": team_id,
                "team_name": team_name,
                "player_id": p.player_id,
                "name": p.name,
                "role": p.role,
                "matches": 0,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "bowl_balls": 0,
                "runs_conceded": 0,
                "wickets": 0,
                "best_wkts": 0,
                "best_runs": 0,
                "catches": 0,
            }
        return player_agg[k]

    for idx, (ta, tb) in enumerate(schedule):
        m = simulate_match(ta, tb, total_overs, seed + idx * 101, h2h_map)
        m["match_number"] = idx + 1
        matches.append(m)

        inn1, inn2 = m["innings1"], m["innings2"]
        t1_id, t2_id = inn1["team_id"], inn2["team_id"]
        w_id = m["winner_id"]
        l_id = t2_id if w_id == t1_id else t1_id

        table[t1_id]["played"] += 1
        table[t2_id]["played"] += 1
        table[w_id]["won"] += 1
        table[w_id]["points"] += 2
        table[l_id]["lost"] += 1
        h2h_wins[(w_id, l_id)] = h2h_wins.get((w_id, l_id), 0) + 1

        # NRR: if all out, use full quota of balls (ICC rule)
        b1_faced = total_overs * 6 if inn1["wickets"] >= max(1, team_size - 1) else inn1["legal_balls"]
        b2_faced = total_overs * 6 if inn2["wickets"] >= max(1, team_size - 1) else inn2["legal_balls"]

        table[t1_id]["runs_for"] += inn1["runs"]
        table[t1_id]["balls_for"] += max(1, b1_faced)
        table[t1_id]["runs_against"] += inn2["runs"]
        table[t1_id]["balls_against"] += max(1, b2_faced)

        table[t2_id]["runs_for"] += inn2["runs"]
        table[t2_id]["balls_for"] += max(1, b2_faced)
        table[t2_id]["runs_against"] += inn1["runs"]
        table[t2_id]["balls_against"] += max(1, b1_faced)

        # Aggregate player stats
        for tm in (ta, tb):
            for p in tm.batting_order:
                _ensure_p(tm.team_id, tm.name, p)["matches"] += 1

        for inn, bowl_team_id, bowl_team_name in (
            (inn1, t2_id, inn2["team_name"]),
            (inn2, t1_id, inn1["team_name"]),
        ):
            for b in inn["batters"]:
                pa = player_agg[(inn["team_id"], b["player_id"])]
                pa["runs"] += b["runs"]
                pa["balls"] += b["balls"]
                pa["fours"] += b["fours"]
                pa["sixes"] += b["sixes"]
            for bw in inn["bowlers"]:
                pa = player_agg[(bowl_team_id, bw["player_id"])]
                pa["bowl_balls"] += bw["balls"]
                pa["runs_conceded"] += bw["runs"]
                pa["wickets"] += bw["wickets"]
                if bw["wickets"] > pa["best_wkts"] or (
                    bw["wickets"] == pa["best_wkts"]
                    and (pa["best_wkts"] == 0 or bw["runs"] < pa["best_runs"])
                ):
                    pa["best_wkts"] = bw["wickets"]
                    pa["best_runs"] = bw["runs"]
            for pid, cnt in inn["catches"].items():
                if (bowl_team_id, pid) in player_agg:
                    player_agg[(bowl_team_id, pid)]["catches"] += cnt

    # Compute NRR & sort points table
    for row in table.values():
        rf = (row["runs_for"] / max(1, row["balls_for"])) * 6.0
        ra = (row["runs_against"] / max(1, row["balls_against"])) * 6.0
        row["nrr"] = round(rf - ra, 3)

    standings = sorted(
        table.values(),
        key=lambda r: (r["points"], r["won"], r["nrr"], r["avg_rating"]),
        reverse=True,
    )

    # Finalize player stats
    player_stats = []
    for pa in player_agg.values():
        pa["strike_rate"] = round((pa["runs"] / pa["balls"]) * 100.0, 1) if pa["balls"] > 0 else 0.0
        pa["overs"] = f"{pa['bowl_balls'] // 6}.{pa['bowl_balls'] % 6}"
        pa["economy"] = round((pa["runs_conceded"] / pa["bowl_balls"]) * 6.0, 2) if pa["bowl_balls"] > 0 else 0.0
        pa["best_figures"] = f"{pa['best_wkts']}/{pa['best_runs']}" if pa["best_wkts"] > 0 else "-"
        pa["mvp_points"] = round(
            pa["runs"] * 1.0 + pa["wickets"] * 22.0 + pa["sixes"] * 1.5 + pa["catches"] * 6.0,
            1,
        )
        player_stats.append(pa)

    orange_cap = max(player_stats, key=lambda x: (x["runs"], x["strike_rate"]), default=None)
    purple_cap = max(player_stats, key=lambda x: (x["wickets"], -x["economy"]), default=None)
    all_rounders = [p for p in player_stats if p["runs"] > 0 and p["wickets"] > 0]
    best_ar = max(all_rounders, key=lambda x: x["runs"] + x["wickets"] * 20, default=None)
    mvp = max(player_stats, key=lambda x: x["mvp_points"], default=None)

    return {
        "seed": seed,
        "total_overs": total_overs,
        "champion": standings[0] if standings else None,
        "standings": standings,
        "matches": matches,
        "player_stats": sorted(player_stats, key=lambda x: x["mvp_points"], reverse=True),
        "tournament_awards": {
            "orange_cap": orange_cap,
            "purple_cap": purple_cap,
            "best_all_rounder": best_ar,
            "mvp": mvp,
        },
    }
