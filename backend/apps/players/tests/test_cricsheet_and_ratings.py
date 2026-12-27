from apps.players.services.cricsheet import (
    derive_role,
    finalize_season_row,
    format_overs,
    normalise_season,
    process_match_dict,
)
from apps.players.services.ratings import (
    base_price_from_rating,
    compute_career_rating,
    compute_season_ratings,
)


def test_normalise_season_labels():
    assert normalise_season("2007/08", ["2008-04-18"]) == 2008
    assert normalise_season("2009/10", ["2010-03-12"]) == 2010
    assert normalise_season("2020/21", ["2020-09-19"]) == 2020
    assert normalise_season("2024", ["2024-03-22"]) == 2024


def test_format_overs():
    assert format_overs(0) == "0.0"
    assert format_overs(6) == "1.0"
    assert format_overs(25) == "4.1"


def test_derive_role():
    assert derive_role(balls_faced=500, balls_bowled=0, stumpings=5, matches=20) == "WK"
    assert derive_role(balls_faced=300, balls_bowled=250, stumpings=0, matches=20) == "AR"
    assert derive_role(balls_faced=50, balls_bowled=400, stumpings=0, matches=20) == "BOWL"
    assert derive_role(balls_faced=600, balls_bowled=40, stumpings=0, matches=20) == "BAT"


def test_process_match_rules_super_over_extras_and_wickets():
    match = {
        "info": {
            "season": "2020/21",
            "dates": ["2020-09-19"],
            "players": {
                "Team A": ["Batter One", "Batter Two", "Keeper One"],
                "Team B": ["Bowler One", "Fielder One"],
            },
            "registry": {
                "people": {
                    "Batter One": "id_bat1",
                    "Batter Two": "id_bat2",
                    "Keeper One": "id_wk1",
                    "Bowler One": "id_bowl1",
                    "Fielder One": "id_fld1",
                }
            },
        },
        "innings": [
            {
                "team": "Team A",
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            # Legal ball, 4 runs
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "runs": {"batter": 4, "extras": 0, "total": 4},
                            },
                            # Wide: not a ball faced, not a legal ball bowled, 1 run conceded
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "extras": {"wides": 1},
                                "runs": {"batter": 0, "extras": 1, "total": 1},
                            },
                            # No-ball + 6: IS a ball faced, NOT a legal ball bowled, 7 runs conceded
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "extras": {"noballs": 1},
                                "runs": {"batter": 6, "extras": 1, "total": 7},
                            },
                            # Leg-bye: IS a ball faced, IS a legal ball bowled, NOT charged to bowler
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "extras": {"legbyes": 4},
                                "runs": {"batter": 0, "extras": 4, "total": 4},
                            },
                            # Retired hurt: NOT a dismissal in average, NOT a bowler wicket
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "runs": {"batter": 0, "extras": 0, "total": 0},
                                "wickets": [
                                    {"player_out": "Batter One", "kind": "retired hurt"}
                                ],
                            },
                            # Run out: NOT a bowler wicket, fielder gets run_out
                            {
                                "batter": "Keeper One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "runs": {"batter": 0, "extras": 0, "total": 0},
                                "wickets": [
                                    {
                                        "player_out": "Batter Two",
                                        "kind": "run out",
                                        "fielders": [{"name": "Fielder One"}],
                                    }
                                ],
                            },
                        ],
                    }
                ],
            },
            # Super over MUST be excluded
            {
                "team": "Team A",
                "super_over": True,
                "overs": [
                    {
                        "over": 0,
                        "deliveries": [
                            {
                                "batter": "Batter One",
                                "bowler": "Bowler One",
                                "non_striker": "Batter Two",
                                "runs": {"batter": 6, "extras": 0, "total": 6},
                            }
                        ],
                    }
                ],
            },
        ],
    }

    buckets = {}
    short_names = {}
    process_match_dict(match, buckets, short_names)

    bat1 = finalize_season_row(buckets[("id_bat1", 2020)])
    assert bat1["runs"] == 10  # 4 + 6 (super over excluded)
    assert bat1["balls_faced"] == 4  # 4, nb+6, lb, retired hurt (wide excluded)
    assert bat1["not_outs"] == 1  # retired hurt counts as not out
    assert bat1["batting_avg"] is None  # 0 dismissals
    assert bat1["fours"] == 1
    assert bat1["sixes"] == 1

    bat2 = finalize_season_row(buckets[("id_bat2", 2020)])
    assert bat2["innings"] == 1
    assert bat2["not_outs"] == 0  # run out IS a dismissal

    bowl1 = finalize_season_row(buckets[("id_bowl1", 2020)])
    assert bowl1["balls_bowled"] == 4  # wide and noball excluded
    assert bowl1["overs_display"] == "0.4"
    assert bowl1["runs_conceded"] == 12  # 4 + 1(wd) + 7(nb+6); legbye 4 excluded
    assert bowl1["wickets"] == 0  # retired hurt and run out are NOT bowler wickets
    assert bowl1["dot_balls"] == 2  # retired hurt 0-run + run out 0-run

    fld1 = finalize_season_row(buckets[("id_fld1", 2020)])
    assert fld1["run_outs"] == 1


def test_ratings_minimum_sample_and_base_price():
    rows = [
        {
            "cricsheet_id": "star",
            "runs": 600,
            "balls_faced": 400,
            "batting_avg": 50.0,
            "batting_sr": 150.0,
            "balls_bowled": 0,
            "wickets": 0,
            "economy": None,
            "bowling_sr": None,
            "catches": 5,
            "stumpings": 0,
            "run_outs": 1,
        },
        {
            "cricsheet_id": "avg_reg",
            "runs": 250,
            "balls_faced": 200,
            "batting_avg": 25.0,
            "batting_sr": 125.0,
            "balls_bowled": 0,
            "wickets": 0,
            "economy": None,
            "bowling_sr": None,
            "catches": 3,
            "stumpings": 0,
            "run_outs": 0,
        },
        {
            "cricsheet_id": "tiny_cameo",
            "runs": 24,
            "balls_faced": 8,
            "batting_avg": None,
            "batting_sr": 300.0,
            "balls_bowled": 0,
            "wickets": 0,
            "economy": None,
            "bowling_sr": None,
            "catches": 0,
            "stumpings": 0,
            "run_outs": 0,
        },
    ]
    compute_season_ratings(rows, {"star": "BAT", "avg_reg": "BAT", "tiny_cameo": "BAT"})
    assert rows[0]["overall_rating"] > rows[1]["overall_rating"]
    assert rows[2]["overall_rating"] < 48.0  # tiny sample penalized below 50
    assert compute_career_rating([95.0, 90.0, 88.0], total_matches=100) > 85.0
    assert base_price_from_rating(90.0) == 200
    assert base_price_from_rating(76.0) == 150
    assert base_price_from_rating(30.0) == 30
