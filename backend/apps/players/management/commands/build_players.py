"""Management command to download Cricsheet IPL data, compute stats, and seed PostgreSQL."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.players.models import HeadToHeadStat, Player, PlayerSeasonStat
from apps.players.services.cricsheet import (
    download_cricsheet_data,
    load_overrides,
    load_register,
    parse_zip_and_compute,
)

CHECK_PLAYERS = [
    ("Virat Kohli", "V Kohli"),
    ("Rohit Sharma", "RG Sharma"),
    ("MS Dhoni", "MS Dhoni"),
    ("Jasprit Bumrah", "JJ Bumrah"),
    ("Rashid Khan", "Rashid Khan"),
    ("Ravindra Jadeja", "RA Jadeja"),
    ("Suryakumar Yadav", "SA Yadav"),
    ("Sunil Narine", "SP Narine"),
    ("Yuzvendra Chahal", "YS Chahal"),
    ("KL Rahul", "KL Rahul"),
]


class Command(BaseCommand):
    help = "Download Cricsheet IPL ball-by-ball JSON & register, compute stats, and seed PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force-download",
            action="store_true",
            help="Re-download ipl_male_json.zip and people.csv even if cached locally.",
        )
        parser.add_argument(
            "--skip-download",
            action="store_true",
            help="Use already downloaded files in backend/data/raw/.",
        )

    def handle(self, *args, **options):
        raw_dir = Path(settings.BASE_DIR) / "data" / "raw"
        overrides_path = (
            Path(settings.BASE_DIR) / "apps" / "players" / "data" / "player-overrides.json"
        )

        if options["skip_download"]:
            zip_path = raw_dir / "ipl_male_json.zip"
            register_path = raw_dir / "people.csv"
            if not zip_path.exists() or not register_path.exists():
                self.stderr.write(
                    self.style.ERROR("Cached files not found. Run without --skip-download.")
                )
                return
        else:
            self.stdout.write("Downloading Cricsheet IPL data...")
            zip_path, register_path = download_cricsheet_data(
                raw_dir, force=options["force_download"]
            )

        self.stdout.write("Parsing matches and computing stats & ratings...")
        register_map = load_register(register_path)
        overrides = load_overrides(overrides_path)
        player_dicts, season_rows, h2h_buckets = parse_zip_and_compute(
            zip_path, register_map, overrides
        )

        self.stdout.write(
            f"Seeding {len(player_dicts)} players, {len(season_rows)} season records, "
            f"and {len(h2h_buckets)} H2H matchups..."
        )
        with transaction.atomic():
            cid_to_player = {}
            for p_data in player_dicts:
                cid = p_data["cricsheet_id"]
                obj, _ = Player.objects.update_or_create(
                    cricsheet_id=cid,
                    defaults={
                        "name": p_data["name"],
                        "short_name": p_data["short_name"],
                        "role": p_data["role"],
                        "is_overseas": p_data["is_overseas"],
                        "is_verified": p_data["is_verified"],
                        "debut_season": p_data["debut_season"],
                        "career_rating": p_data["career_rating"],
                        "base_price_lakhs": p_data["base_price_lakhs"],
                        "career_stats": p_data["career_stats"],
                        "career_phase_stats": p_data["career_phase_stats"],
                        "best_batting_season": p_data["best_batting_season"],
                        "best_bowling_season": p_data["best_bowling_season"],
                    },
                )
                cid_to_player[cid] = obj

            # Replace season stats cleanly in bulk for speed & idempotency
            PlayerSeasonStat.objects.all().delete()
            season_objs = [
                PlayerSeasonStat(
                    player=cid_to_player[row["cricsheet_id"]],
                    season=row["season"],
                    matches=row["matches"],
                    innings=row["innings"],
                    runs=row["runs"],
                    balls_faced=row["balls_faced"],
                    not_outs=row["not_outs"],
                    highest_score=row["highest_score"],
                    highest_score_not_out=row["highest_score_not_out"],
                    batting_avg=row["batting_avg"],
                    batting_sr=row["batting_sr"],
                    fours=row["fours"],
                    sixes=row["sixes"],
                    thirties=row["thirties"],
                    fifties=row["fifties"],
                    hundreds=row["hundreds"],
                    bowling_matches=row["bowling_matches"],
                    balls_bowled=row["balls_bowled"],
                    overs_display=row["overs_display"],
                    wickets=row["wickets"],
                    runs_conceded=row["runs_conceded"],
                    economy=row["economy"],
                    bowling_avg=row["bowling_avg"],
                    bowling_sr=row["bowling_sr"],
                    best_bowling_wickets=row["best_bowling_wickets"],
                    best_bowling_runs=row["best_bowling_runs"],
                    four_wickets=row["four_wickets"],
                    five_wickets=row["five_wickets"],
                    dot_balls=row["dot_balls"],
                    catches=row["catches"],
                    stumpings=row["stumpings"],
                    run_outs=row["run_outs"],
                    batting_rating=row["batting_rating"],
                    bowling_rating=row["bowling_rating"],
                    overall_rating=row["overall_rating"],
                    phase_stats=row.get("phase_stats", {}),
                )
                for row in season_rows
            ]
            PlayerSeasonStat.objects.bulk_create(season_objs, batch_size=1000)

            HeadToHeadStat.objects.all().delete()
            h2h_objs = [
                HeadToHeadStat(
                    batter=cid_to_player[bat_cid],
                    bowler=cid_to_player[bowl_cid],
                    **vals,
                )
                for (bat_cid, bowl_cid), vals in h2h_buckets.items()
                if bat_cid in cid_to_player and bowl_cid in cid_to_player
            ]
            HeadToHeadStat.objects.bulk_create(h2h_objs, batch_size=2000)

        self.stdout.write(self.style.SUCCESS("Database seeded successfully."))

        # Report unverified players
        unverified = Player.objects.filter(is_verified=False).order_by("-career_rating")
        self.stdout.write(
            f"\nUnverified players (missing role/overseas in player-overrides.json): {unverified.count()}"
        )
        for p in unverified[:20]:
            self.stdout.write(
                f"  - {p.cricsheet_id}: {p.name} (derived={p.role}, rating={p.career_rating})"
            )

        # Print 10-player per-season verification table
        self.stdout.write("\n=== Verification Table: 10 Well-Known Players (Per Season) ===")
        for display_label, search_name in CHECK_PLAYERS:
            player = (
                Player.objects.filter(name__icontains=search_name)
                .order_by("-career_rating")
                .first()
            )
            if not player:
                self.stdout.write(f"\n[Not found: {display_label}]")
                continue

            self.stdout.write(
                f"\n{player.name} [{player.cricsheet_id}] | Role: {player.role} | "
                f"Career Rating: {player.career_rating} | Base: {player.base_price_lakhs}L"
            )
            self.stdout.write(
                f"  {'Season':<6} {'M':>3} {'Inn':>3} {'Runs':>5} {'HS':>5} {'Avg':>6} "
                f"{'SR':>6} {'4s':>3} {'6s':>3} | {'Ov':>5} {'Wkt':>3} {'Econ':>5} {'Rtg':>5}"
            )
            for st in player.season_stats.order_by("season"):
                hs_str = f"{st.highest_score}{'*' if st.highest_score_not_out else ''}"
                avg_str = f"{st.batting_avg:.1f}" if st.batting_avg is not None else "-"
                econ_str = f"{st.economy:.2f}" if st.economy is not None else "-"
                self.stdout.write(
                    f"  {st.season:<6} {st.matches:>3} {st.innings:>3} {st.runs:>5} "
                    f"{hs_str:>5} {avg_str:>6} {st.batting_sr:>6.1f} {st.fours:>3} "
                    f"{st.sixes:>3} | {st.overs_display:>5} {st.wickets:>3} "
                    f"{econ_str:>5} {st.overall_rating:>5.1f}"
                )
