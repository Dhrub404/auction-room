"""Bridge between PostgreSQL/SQLite room squads and the ball-by-ball simulator."""

from __future__ import annotations

import secrets
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.auction.models import AuctionLot
from apps.auction.services.composition import get_team_size
from apps.auction.services.simulator import SimPlayer, SimTeam, simulate_tournament
from apps.players.models import HeadToHeadStat, Player, PlayerSeasonStat
from apps.rooms.models import Room, Team


def _auto_lineup_for_team(players: list[Player]) -> tuple[list[int], list[int], int | None]:
    """Auto-order batting (batters/WK first, AR, then BOWL), bowlers (BOWL/AR), and captain."""
    bat_priority = {"BAT": 0, "WK": 1, "AR": 2, "BOWL": 3}
    bat_ordered = sorted(players, key=lambda p: (bat_priority.get(p.role, 9), -p.career_rating))
    bowl_priority = {"BOWL": 0, "AR": 1, "BAT": 2, "WK": 3}
    bowl_ordered = sorted(players, key=lambda p: (bowl_priority.get(p.role, 9), -p.career_rating))
    captain = max(players, key=lambda p: p.career_rating, default=None)
    return (
        [p.id for p in bat_ordered],
        [p.id for p in bowl_ordered[: max(3, min(6, len(bowl_ordered)))]],
        captain.id if captain else None,
    )


def _select_phase_stats(
    player: Player,
    settings: dict[str, Any],
    season_map: dict[tuple[int, int], PlayerSeasonStat],
    best_season_map: dict[int, PlayerSeasonStat],
) -> dict[str, Any]:
    cat = settings.get("pool_category", "all_time_stars")
    if cat == "season_special" and settings.get("season"):
        st = season_map.get((player.id, int(settings["season"])))
        if st and st.phase_stats:
            return st.phase_stats
    elif cat == "all_time_stars":
        st = best_season_map.get(player.id)
        if st and st.phase_stats:
            return st.phase_stats
    return player.career_phase_stats or {}


def run_or_get_tournament(room_code: str) -> dict[str, Any]:
    """
    Return the cached tournament result for `room_code`, or simulate it once
    inside an atomic transaction and persist it on Room.
    """
    with transaction.atomic():
        room = Room.objects.select_for_update().prefetch_related("teams").get(code=room_code.upper())
        if room.tournament_data:
            return room.tournament_data

        teams = list(room.teams.all())
        sold_lots = list(
            AuctionLot.objects.filter(room=room, status=AuctionLot.STATUS_SOLD)
            .select_related("player")
        )
        players_by_team: dict[str, list[Player]] = {str(t.id): [] for t in teams}
        all_players: dict[int, Player] = {}
        for lot in sold_lots:
            if lot.sold_to_id:
                players_by_team.setdefault(str(lot.sold_to_id), []).append(lot.player)
                all_players[lot.player_id] = lot.player

        all_pids = list(all_players.keys())
        season_map: dict[tuple[int, int], PlayerSeasonStat] = {}
        best_season_map: dict[int, PlayerSeasonStat] = {}
        for st in PlayerSeasonStat.objects.filter(player_id__in=all_pids):
            season_map[(st.player_id, st.season)] = st
            prev = best_season_map.get(st.player_id)
            if prev is None or st.overall_rating > prev.overall_rating:
                best_season_map[st.player_id] = st

        h2h_map: dict[tuple[int, int], dict[str, int]] = {}
        for h in HeadToHeadStat.objects.filter(batter_id__in=all_pids, bowler_id__in=all_pids):
            h2h_map[(h.batter_id, h.bowler_id)] = {
                "balls": h.balls,
                "runs": h.runs,
                "wickets": h.wickets,
                "fours": h.fours,
                "sixes": h.sixes,
                "dots": h.dots,
                "wides": h.wides,
                "noballs": h.noballs,
            }

        sim_teams: list[SimTeam] = []
        for t in teams:
            t_players = players_by_team.get(str(t.id), [])
            if not t_players:
                continue
            p_map = {p.id: p for p in t_players}
            auto_bat, auto_bowl, auto_cap = _auto_lineup_for_team(t_players)

            bat_ids = t.playing_xi_ids if len(t.playing_xi_ids or []) == len(t_players) else auto_bat
            bowl_ids = t.bowler_ids if t.bowler_ids else auto_bowl
            cap_id = t.captain_id if t.captain_id in p_map else auto_cap

            # Persist auto-filled lineup if missing
            if not t.playing_xi_ids or not t.bowler_ids or not t.captain_id:
                t.playing_xi_ids = bat_ids
                t.bowler_ids = bowl_ids
                t.captain_id = cap_id
                t.save(update_fields=["playing_xi_ids", "bowler_ids", "captain_id"])

            sim_players = []
            for pid in bat_ids:
                p = p_map.get(pid)
                if not p:
                    continue
                sim_players.append(
                    SimPlayer(
                        player_id=p.id,
                        name=p.name,
                        role=p.role,
                        career_rating=p.career_rating,
                        phase_stats=_select_phase_stats(p, room.settings, season_map, best_season_map),
                        balls_bowled_career=int((p.career_stats or {}).get("balls_bowled", 0)),
                        is_keeper=(p.role == "WK"),
                    )
                )

            has_wk = any(sp.is_keeper for sp in sim_players)
            fielding_rating = 0.7 if has_wk else 0.4
            sim_teams.append(
                SimTeam(
                    team_id=str(t.id),
                    name=t.name,
                    color=t.color,
                    batting_order=sim_players,
                    bowler_ids=bowl_ids,
                    captain_id=cap_id or sim_players[0].player_id,
                    fielding_rating=fielding_rating,
                )
            )

        team_size = get_team_size(room.settings)
        seed = secrets.randbelow(9_999_999) + 1
        tourn = simulate_tournament(sim_teams, team_size=team_size, seed=seed, h2h_map=h2h_map)

        # Update champion badge & title history
        champ = tourn.get("champion")
        if champ:
            Team.objects.filter(room=room).update(is_champion=False)
            champ_team = Team.objects.filter(pk=champ["team_id"], room=room).first()
            if champ_team:
                champ_team.is_champion = True
                champ_team.titles_won += 1
                champ_team.save(update_fields=["is_champion", "titles_won"])

            history = list(room.title_history or [])
            history.append(
                {
                    "edition": len(history) + 1,
                    "champion_team_id": champ["team_id"],
                    "champion_name": champ["name"],
                    "champion_color": champ["color"],
                    "seed": seed,
                    "finished_at": timezone.now().isoformat(),
                }
            )
            room.title_history = history

        room.tournament_data = tourn
        room.save(update_fields=["tournament_data", "title_history", "last_activity_at"])
        return tourn
