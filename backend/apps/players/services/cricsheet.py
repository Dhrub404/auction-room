"""
Cricsheet IPL ball-by-ball JSON & Register ingestion pipeline.

Downloads ipl_male_json.zip and people.csv from cricsheet.org, computes
per-player per-season and career batting/bowling/fielding stats following
cricket scoring rules, derives roles, applies player-overrides.json,
and computes 0-100 ratings.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import requests

from apps.players.services.ratings import (
    base_price_from_rating,
    compute_career_rating,
    compute_season_ratings,
)
from apps.players.services.role_config import (
    AR_MIN_BALLS_BOWLED_PER_MATCH,
    AR_MIN_BALLS_FACED_PER_MATCH,
    AR_MIN_TOTAL_BALLS_BOWLED,
    AR_MIN_TOTAL_BALLS_FACED,
    BOWL_MIN_BALLS_PER_MATCH,
    BOWL_MIN_TOTAL_BALLS,
    WK_MIN_STUMPINGS,
)

CRICSHEET_IPL_ZIP_URL = "https://cricsheet.org/downloads/ipl_male_json.zip"
CRICSHEET_REGISTER_URL = "https://cricsheet.org/register/people.csv"

BOWLER_WICKET_KINDS = frozenset(
    {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
)

SEASON_NORMALIZATION = {
    "2007/08": 2008,
    "2009/10": 2010,
    "2020/21": 2020,
}


def normalise_season(raw_season: Any, dates: list[str] | None = None) -> int:
    """Normalise Cricsheet season strings (e.g. '2007/08', '2020/21') to IPL year."""
    s = str(raw_season).strip()
    if s in SEASON_NORMALIZATION:
        return SEASON_NORMALIZATION[s]
    if s.isdigit() and len(s) == 4:
        return int(s)
    if dates:
        return int(str(dates[0])[:4])
    raise ValueError(f"Cannot normalise season label: {raw_season!r}")


def format_overs(balls_bowled: int) -> str:
    """Convert legal balls bowled into cricket overs notation (e.g. 25 -> '4.1')."""
    return f"{balls_bowled // 6}.{balls_bowled % 6}"


def derive_role(
    balls_faced: int,
    balls_bowled: int,
    stumpings: int,
    matches: int = 1,
) -> str:
    """
    Derive player role (WK, BAT, AR, BOWL) from per-match batting/bowling
    workload and stumpings. Overrides in player-overrides.json take precedence.
    """
    if stumpings >= WK_MIN_STUMPINGS:
        return "WK"

    m = max(1, matches)
    bf_pm = balls_faced / float(m)
    bb_pm = balls_bowled / float(m)

    if (
        bf_pm >= AR_MIN_BALLS_FACED_PER_MATCH
        and bb_pm >= AR_MIN_BALLS_BOWLED_PER_MATCH
        and balls_faced >= AR_MIN_TOTAL_BALLS_FACED
        and balls_bowled >= AR_MIN_TOTAL_BALLS_BOWLED
    ):
        return "AR"

    if (bb_pm >= BOWL_MIN_BALLS_PER_MATCH and bb_pm > bf_pm) or (
        balls_bowled >= BOWL_MIN_TOTAL_BALLS and balls_bowled > balls_faced * 1.25
    ):
        return "BOWL"

    return "BAT"


def download_cricsheet_data(raw_dir: Path, force: bool = False) -> tuple[Path, Path]:
    """Download ipl_male_json.zip and people.csv into `raw_dir`."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    zip_path = raw_dir / "ipl_male_json.zip"
    register_path = raw_dir / "people.csv"

    if force or not zip_path.exists():
        resp = requests.get(CRICSHEET_IPL_ZIP_URL, timeout=120)
        resp.raise_for_status()
        zip_path.write_bytes(resp.content)

    if force or not register_path.exists():
        resp = requests.get(CRICSHEET_REGISTER_URL, timeout=60)
        resp.raise_for_status()
        register_path.write_bytes(resp.content)

    return zip_path, register_path


def load_register(register_path: Path) -> dict[str, str]:
    """Load Cricsheet people.csv mapping identifier -> display name."""
    mapping: dict[str, str] = {}
    with register_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = (row.get("identifier") or "").strip()
            name = (row.get("unique_name") or row.get("name") or "").strip()
            if cid and name:
                mapping[cid] = name
    return mapping


def load_overrides(overrides_path: Path) -> dict[str, dict[str, Any]]:
    """Load player-overrides.json keyed by cricsheet_id."""
    if not overrides_path.exists():
        return {}
    data = json.loads(overrides_path.read_text(encoding="utf-8"))
    return data.get("players", {})


def _empty_phase_bucket() -> dict[str, dict[str, int]]:
    return {
        p: {
            "bat_balls": 0, "bat_0": 0, "bat_1": 0, "bat_2": 0, "bat_3": 0, "bat_4": 0, "bat_6": 0, "bat_w": 0,
            "bowl_balls": 0, "bowl_0": 0, "bowl_1": 0, "bowl_2": 0, "bowl_3": 0, "bowl_4": 0, "bowl_6": 0, "bowl_w": 0, "bowl_wd": 0, "bowl_nb": 0,
        }
        for p in ("powerplay", "middle", "death")
    }


def _phase_for_over(over_num: int) -> str:
    if over_num < 6:
        return "powerplay"
    if over_num < 15:
        return "middle"
    return "death"


def _new_season_bucket(cricsheet_id: str, season: int) -> dict[str, Any]:
    return {
        "cricsheet_id": cricsheet_id,
        "season": season,
        "matches": 0,
        "innings": 0,
        "runs": 0,
        "balls_faced": 0,
        "not_outs": 0,
        "highest_score": 0,
        "highest_score_not_out": False,
        "fours": 0,
        "sixes": 0,
        "thirties": 0,
        "fifties": 0,
        "hundreds": 0,
        "bowling_matches": 0,
        "balls_bowled": 0,
        "wickets": 0,
        "runs_conceded": 0,
        "best_bowling_wickets": 0,
        "best_bowling_runs": 0,
        "four_wickets": 0,
        "five_wickets": 0,
        "dot_balls": 0,
        "catches": 0,
        "stumpings": 0,
        "run_outs": 0,
        "phase_stats": _empty_phase_bucket(),
    }


def process_match_dict(
    match: dict[str, Any],
    season_buckets: dict[tuple[str, int], dict[str, Any]],
    short_names: dict[str, str],
    h2h_buckets: dict[tuple[str, str], dict[str, int]] | None = None,
) -> None:
    """
    Process a single parsed Cricsheet match JSON dict into `season_buckets`.
    Separated for unit testing with synthetic match payloads.
    """
    info = match.get("info", {})
    season = normalise_season(info.get("season"), info.get("dates"))
    registry = info.get("registry", {}).get("people", {})

    for short_name, cid in registry.items():
        if cid not in short_names:
            short_names[cid] = short_name

    def get_id(name: str | None) -> str | None:
        if not name:
            return None
        return registry.get(name)

    # Playing XI / squad appearances in this match
    match_players: set[str] = set()
    for team_players in info.get("players", {}).values():
        for pname in team_players:
            cid = get_id(pname)
            if cid:
                match_players.add(cid)

    batted_in_match: set[str] = set()
    dismissed_in_match: set[str] = set()
    bat_runs_match: dict[str, int] = defaultdict(int)
    bat_balls_match: dict[str, int] = defaultdict(int)
    bat_4s_match: dict[str, int] = defaultdict(int)
    bat_6s_match: dict[str, int] = defaultdict(int)

    bowled_in_match: set[str] = set()
    bowl_balls_match: dict[str, int] = defaultdict(int)
    bowl_runs_match: dict[str, int] = defaultdict(int)
    bowl_wkts_match: dict[str, int] = defaultdict(int)
    bowl_dots_match: dict[str, int] = defaultdict(int)

    catches_match: dict[str, int] = defaultdict(int)
    stumpings_match: dict[str, int] = defaultdict(int)
    run_outs_match: dict[str, int] = defaultdict(int)

    def _ensure_bucket(cid: str) -> dict[str, Any]:
        k = (cid, season)
        if k not in season_buckets:
            season_buckets[k] = _new_season_bucket(cid, season)
        return season_buckets[k]

    for inning in match.get("innings", []):
        if inning.get("super_over"):
            continue

        for over in inning.get("overs", []):
            phase = _phase_for_over(int(over.get("over", 0)))
            for delivery in over.get("deliveries", []):
                batter_id = get_id(delivery.get("batter"))
                non_striker_id = get_id(delivery.get("non_striker"))
                bowler_id = get_id(delivery.get("bowler"))

                extras = delivery.get("extras", {})
                is_wide = "wides" in extras
                is_noball = "noballs" in extras
                legal_ball = (not is_wide) and (not is_noball)

                runs_info = delivery.get("runs", {})
                batter_runs = int(runs_info.get("batter", 0))
                total_runs = int(runs_info.get("total", 0))
                non_boundary = bool(runs_info.get("non_boundary", False))

                if batter_id:
                    match_players.add(batter_id)
                    batted_in_match.add(batter_id)
                    bat_runs_match[batter_id] += batter_runs
                    if not is_wide:
                        bat_balls_match[batter_id] += 1
                    if not non_boundary:
                        if batter_runs == 4:
                            bat_4s_match[batter_id] += 1
                        elif batter_runs == 6:
                            bat_6s_match[batter_id] += 1

                if non_striker_id:
                    match_players.add(non_striker_id)
                    batted_in_match.add(non_striker_id)

                if bowler_id:
                    match_players.add(bowler_id)
                    bowled_in_match.add(bowler_id)
                    if legal_ball:
                        bowl_balls_match[bowler_id] += 1
                        if total_runs == 0:
                            bowl_dots_match[bowler_id] += 1
                    # Byes and legbyes are NOT charged to the bowler
                    conceded = (
                        batter_runs
                        + int(extras.get("wides", 0))
                        + int(extras.get("noballs", 0))
                    )
                    bowl_runs_match[bowler_id] += conceded

                for w in delivery.get("wickets", []):
                    out_id = get_id(w.get("player_out"))
                    kind = (w.get("kind") or "").lower()

                    if out_id:
                        batted_in_match.add(out_id)
                        if kind != "retired hurt":
                            dismissed_in_match.add(out_id)

                    if bowler_id and kind in BOWLER_WICKET_KINDS:
                        bowl_wkts_match[bowler_id] += 1

                    if kind == "caught and bowled" and bowler_id:
                        catches_match[bowler_id] += 1
                    elif kind == "caught":
                        for f in w.get("fielders", []):
                            if f.get("substitute"):
                                continue
                            fid = get_id(f.get("name"))
                            if fid:
                                catches_match[fid] += 1
                    elif kind == "stumped":
                        for f in w.get("fielders", []):
                            if f.get("substitute"):
                                continue
                            fid = get_id(f.get("name"))
                            if fid:
                                stumpings_match[fid] += 1
                    elif kind == "run out":
                        for f in w.get("fielders", []):
                            if f.get("substitute"):
                                continue
                            fid = get_id(f.get("name"))
                            if fid:
                                run_outs_match[fid] += 1

                # Phase & H2H tracking for simulator
                is_bowler_wkt = any(
                    (w.get("kind") or "").lower() in BOWLER_WICKET_KINDS
                    for w in delivery.get("wickets", [])
                )
                run_bucket = batter_runs if batter_runs in (0, 1, 2, 3, 4, 6) else (4 if batter_runs == 5 else 6)

                if batter_id and not is_wide:
                    b_phase = _ensure_bucket(batter_id)["phase_stats"][phase]
                    b_phase["bat_balls"] += 1
                    if is_bowler_wkt:
                        b_phase["bat_w"] += 1
                    else:
                        b_phase[f"bat_{run_bucket}"] += 1

                if bowler_id:
                    bw_phase = _ensure_bucket(bowler_id)["phase_stats"][phase]
                    if is_wide:
                        bw_phase["bowl_wd"] += 1
                    elif is_noball:
                        bw_phase["bowl_nb"] += 1
                    else:
                        bw_phase["bowl_balls"] += 1
                        if is_bowler_wkt:
                            bw_phase["bowl_w"] += 1
                        else:
                            bw_phase[f"bowl_{run_bucket}"] += 1

                if h2h_buckets is not None and batter_id and bowler_id:
                    hk = (batter_id, bowler_id)
                    if hk not in h2h_buckets:
                        h2h_buckets[hk] = {
                            "balls": 0, "runs": 0, "wickets": 0,
                            "fours": 0, "sixes": 0, "dots": 0, "wides": 0, "noballs": 0,
                        }
                    h = h2h_buckets[hk]
                    if is_wide:
                        h["wides"] += 1
                    else:
                        h["balls"] += 1
                        h["runs"] += batter_runs
                        if is_noball:
                            h["noballs"] += 1
                        if is_bowler_wkt:
                            h["wickets"] += 1
                        elif batter_runs == 0:
                            h["dots"] += 1
                        if not non_boundary:
                            if batter_runs == 4:
                                h["fours"] += 1
                            elif batter_runs == 6:
                                h["sixes"] += 1

    # Aggregate match stats into season buckets
    for cid in match_players:
        key = (cid, season)
        if key not in season_buckets:
            season_buckets[key] = _new_season_bucket(cid, season)
        b = season_buckets[key]
        b["matches"] += 1

        if cid in batted_in_match:
            b["innings"] += 1
            r = bat_runs_match[cid]
            not_out = cid not in dismissed_in_match
            b["runs"] += r
            b["balls_faced"] += bat_balls_match[cid]
            if not_out:
                b["not_outs"] += 1
            b["fours"] += bat_4s_match[cid]
            b["sixes"] += bat_6s_match[cid]
            if r >= 100:
                b["hundreds"] += 1
            elif r >= 50:
                b["fifties"] += 1
            elif r >= 30:
                b["thirties"] += 1

            if r > b["highest_score"] or (
                r == b["highest_score"] and not_out and not b["highest_score_not_out"]
            ):
                b["highest_score"] = r
                b["highest_score_not_out"] = not_out

        if cid in bowled_in_match:
            b["bowling_matches"] += 1
            wkts = bowl_wkts_match[cid]
            conceded = bowl_runs_match[cid]
            b["balls_bowled"] += bowl_balls_match[cid]
            b["wickets"] += wkts
            b["runs_conceded"] += conceded
            b["dot_balls"] += bowl_dots_match[cid]
            if wkts >= 5:
                b["five_wickets"] += 1
            elif wkts == 4:
                b["four_wickets"] += 1

            if wkts > b["best_bowling_wickets"] or (
                wkts == b["best_bowling_wickets"]
                and (b["best_bowling_wickets"] == 0 or conceded < b["best_bowling_runs"])
            ):
                b["best_bowling_wickets"] = wkts
                b["best_bowling_runs"] = conceded

        b["catches"] += catches_match[cid]
        b["stumpings"] += stumpings_match[cid]
        b["run_outs"] += run_outs_match[cid]


def finalize_season_row(b: dict[str, Any]) -> dict[str, Any]:
    """Compute derived averages, strike rates, and economy for a season bucket."""
    dismissals = b["innings"] - b["not_outs"]
    b["batting_avg"] = round(b["runs"] / dismissals, 2) if dismissals > 0 else None
    b["batting_sr"] = (
        round((b["runs"] / b["balls_faced"]) * 100.0, 2)
        if b["balls_faced"] > 0
        else 0.0
    )
    b["overs_display"] = format_overs(b["balls_bowled"])
    b["economy"] = (
        round((b["runs_conceded"] / b["balls_bowled"]) * 6.0, 2)
        if b["balls_bowled"] > 0
        else None
    )
    b["bowling_avg"] = (
        round(b["runs_conceded"] / b["wickets"], 2) if b["wickets"] > 0 else None
    )
    b["bowling_sr"] = (
        round(b["balls_bowled"] / b["wickets"], 2) if b["wickets"] > 0 else None
    )
    return b


def parse_zip_and_compute(
    zip_path: Path,
    register_map: dict[str, str],
    overrides: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[tuple[str, str], dict[str, int]]]:
    """
    Parse all match JSONs in `zip_path`, compute per-season and career stats,
    phase outcome counts, and H2H records.
    Returns (player_dicts, season_stat_dicts, h2h_buckets).
    """
    season_buckets: dict[tuple[str, int], dict[str, Any]] = {}
    short_names: dict[str, str] = {}
    h2h_buckets: dict[tuple[str, str], dict[str, int]] = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if not name.endswith(".json"):
                continue
            with zf.open(name) as f:
                match = json.load(io.TextIOWrapper(f, encoding="utf-8"))
                process_match_dict(match, season_buckets, short_names, h2h_buckets=h2h_buckets)

    # Group by player and by season
    by_player: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_season: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for bucket in season_buckets.values():
        row = finalize_season_row(bucket)
        by_player[row["cricsheet_id"]].append(row)
        by_season[row["season"]].append(row)

    # Determine role & metadata per player
    role_by_player: dict[str, str] = {}
    player_meta: dict[str, dict[str, Any]] = {}

    for cid, seasons in by_player.items():
        total_matches = sum(s["matches"] for s in seasons)
        total_bf = sum(s["balls_faced"] for s in seasons)
        total_bb = sum(s["balls_bowled"] for s in seasons)
        total_stumpings = sum(s["stumpings"] for s in seasons)
        derived_role = derive_role(total_bf, total_bb, total_stumpings, matches=total_matches)

        ov = overrides.get(cid, {})
        role = ov.get("role") or derived_role
        display_name = ov.get("name") or register_map.get(cid) or short_names.get(cid, cid)
        short_name = short_names.get(cid, display_name)
        is_overseas = bool(ov.get("is_overseas", False))
        is_verified = cid in overrides and "is_overseas" in ov and "role" in ov

        role_by_player[cid] = role
        player_meta[cid] = {
            "cricsheet_id": cid,
            "name": display_name,
            "short_name": short_name,
            "role": role,
            "is_overseas": is_overseas,
            "is_verified": is_verified,
            "debut_season": min(s["season"] for s in seasons),
        }

    # Compute within-season ratings
    for season_rows in by_season.values():
        compute_season_ratings(season_rows, role_by_player)

    # Aggregate career stats & best seasons
    player_dicts: list[dict[str, Any]] = []
    all_season_rows: list[dict[str, Any]] = []

    for cid, seasons in by_player.items():
        seasons_sorted = sorted(seasons, key=lambda s: s["season"])
        all_season_rows.extend(seasons_sorted)

        matches = sum(s["matches"] for s in seasons)
        innings = sum(s["innings"] for s in seasons)
        runs = sum(s["runs"] for s in seasons)
        balls_faced = sum(s["balls_faced"] for s in seasons)
        not_outs = sum(s["not_outs"] for s in seasons)
        dismissals = innings - not_outs

        best_hs = max(
            seasons,
            key=lambda s: (s["highest_score"], 1 if s["highest_score_not_out"] else 0),
        )

        bowl_matches = sum(s["bowling_matches"] for s in seasons)
        balls_bowled = sum(s["balls_bowled"] for s in seasons)
        wickets = sum(s["wickets"] for s in seasons)
        runs_conceded = sum(s["runs_conceded"] for s in seasons)

        best_bowl = max(
            seasons,
            key=lambda s: (s["best_bowling_wickets"], -s["best_bowling_runs"]),
        )

        career_stats = {
            "matches": matches,
            "innings": innings,
            "runs": runs,
            "balls_faced": balls_faced,
            "not_outs": not_outs,
            "highest_score": best_hs["highest_score"],
            "highest_score_not_out": best_hs["highest_score_not_out"],
            "batting_avg": round(runs / dismissals, 2) if dismissals > 0 else None,
            "batting_sr": round((runs / balls_faced) * 100.0, 2) if balls_faced > 0 else 0.0,
            "fours": sum(s["fours"] for s in seasons),
            "sixes": sum(s["sixes"] for s in seasons),
            "thirties": sum(s["thirties"] for s in seasons),
            "fifties": sum(s["fifties"] for s in seasons),
            "hundreds": sum(s["hundreds"] for s in seasons),
            "bowling_matches": bowl_matches,
            "balls_bowled": balls_bowled,
            "overs": format_overs(balls_bowled),
            "wickets": wickets,
            "runs_conceded": runs_conceded,
            "economy": round((runs_conceded / balls_bowled) * 6.0, 2) if balls_bowled > 0 else None,
            "bowling_avg": round(runs_conceded / wickets, 2) if wickets > 0 else None,
            "bowling_sr": round(balls_bowled / wickets, 2) if wickets > 0 else None,
            "best_bowling": (
                f"{best_bowl['best_bowling_wickets']}/{best_bowl['best_bowling_runs']}"
                if best_bowl["best_bowling_wickets"] > 0
                else "0/0"
            ),
            "four_wickets": sum(s["four_wickets"] for s in seasons),
            "five_wickets": sum(s["five_wickets"] for s in seasons),
            "dot_balls": sum(s["dot_balls"] for s in seasons),
            "catches": sum(s["catches"] for s in seasons),
            "stumpings": sum(s["stumpings"] for s in seasons),
            "run_outs": sum(s["run_outs"] for s in seasons),
        }

        # Best batting season (by runs, tie-break strike rate)
        bat_seasons = [s for s in seasons if s["runs"] > 0]
        best_bat_season = (
            max(bat_seasons, key=lambda s: (s["runs"], s["batting_sr"]))
            if bat_seasons
            else None
        )
        best_batting_summary = (
            {
                "season": best_bat_season["season"],
                "matches": best_bat_season["matches"],
                "innings": best_bat_season["innings"],
                "runs": best_bat_season["runs"],
                "average": best_bat_season["batting_avg"],
                "strike_rate": best_bat_season["batting_sr"],
                "highest_score": best_bat_season["highest_score"],
                "highest_score_not_out": best_bat_season["highest_score_not_out"],
                "fifties": best_bat_season["fifties"],
                "hundreds": best_bat_season["hundreds"],
            }
            if best_bat_season
            else {}
        )

        # Best bowling season (by wickets, tie-break economy)
        bowl_seasons = [s for s in seasons if s["wickets"] > 0]
        best_bowl_season = (
            max(
                bowl_seasons,
                key=lambda s: (s["wickets"], -(s["economy"] or 99.0)),
            )
            if bowl_seasons
            else None
        )
        best_bowling_summary = (
            {
                "season": best_bowl_season["season"],
                "matches": best_bowl_season["bowling_matches"],
                "wickets": best_bowl_season["wickets"],
                "economy": best_bowl_season["economy"],
                "average": best_bowl_season["bowling_avg"],
                "best_figures": (
                    f"{best_bowl_season['best_bowling_wickets']}/"
                    f"{best_bowl_season['best_bowling_runs']}"
                ),
            }
            if best_bowl_season
            else {}
        )

        career_rating = compute_career_rating(
            [s["overall_rating"] for s in seasons], matches
        )

        # Aggregate career phase stats
        career_phase = _empty_phase_bucket()
        for s in seasons:
            sp = s.get("phase_stats", {})
            for ph in ("powerplay", "middle", "death"):
                for k, v in sp.get(ph, {}).items():
                    career_phase[ph][k] += v

        meta = player_meta[cid]
        player_dicts.append(
            {
                **meta,
                "career_rating": career_rating,
                "base_price_lakhs": base_price_from_rating(career_rating),
                "career_stats": career_stats,
                "career_phase_stats": career_phase,
                "best_batting_season": best_batting_summary,
                "best_bowling_season": best_bowling_summary,
            }
        )

    return player_dicts, all_season_rows, h2h_buckets
