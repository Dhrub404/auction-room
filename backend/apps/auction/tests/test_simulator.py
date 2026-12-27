from apps.auction.services.simulator import SimPlayer, SimTeam, simulate_match, simulate_tournament


def _make_team(tid: str, name: str, rating: float, bat_6_boost: int = 0) -> SimTeam:
    phase = {
        "powerplay": {"bat_balls": 60, "bat_0": 22, "bat_1": 20, "bat_2": 4, "bat_3": 0, "bat_4": 8 + bat_6_boost, "bat_6": 3 + bat_6_boost, "bat_w": 2,
                      "bowl_balls": 60, "bowl_0": 24, "bowl_1": 20, "bowl_2": 4, "bowl_3": 0, "bowl_4": 7, "bowl_6": 2, "bowl_w": 3, "bowl_wd": 2, "bowl_nb": 0},
        "middle": {"bat_balls": 60, "bat_0": 18, "bat_1": 26, "bat_2": 5, "bat_3": 0, "bat_4": 5 + bat_6_boost, "bat_6": 3 + bat_6_boost, "bat_w": 2,
                   "bowl_balls": 60, "bowl_0": 20, "bowl_1": 25, "bowl_2": 4, "bowl_3": 0, "bowl_4": 5, "bowl_6": 3, "bowl_w": 3, "bowl_wd": 2, "bowl_nb": 0},
        "death": {"bat_balls": 60, "bat_0": 15, "bat_1": 19, "bat_2": 5, "bat_3": 0, "bat_4": 8 + bat_6_boost, "bat_6": 7 + bat_6_boost, "bat_w": 4,
                  "bowl_balls": 60, "bowl_0": 16, "bowl_1": 20, "bowl_2": 5, "bowl_3": 0, "bowl_4": 7, "bowl_6": 5, "bowl_w": 5, "bowl_wd": 2, "bowl_nb": 0},
    }
    roles = ["WK", "BAT", "BAT", "BAT", "BAT", "AR", "AR", "BOWL", "BOWL", "BOWL", "BOWL"]
    players = [
        SimPlayer(
            player_id=int(tid) * 100 + i,
            name=f"{name}_P{i}",
            role=roles[i],
            career_rating=rating,
            phase_stats=phase,
            balls_bowled_career=400 if roles[i] in ("AR", "BOWL") else 0,
            is_keeper=(roles[i] == "WK"),
        )
        for i in range(11)
    ]
    bowler_ids = [p.player_id for p in players if p.role in ("AR", "BOWL")]
    return SimTeam(
        team_id=tid,
        name=name,
        color="#F59E0B",
        batting_order=players,
        bowler_ids=bowler_ids,
        captain_id=players[0].player_id,
    )


def test_scorecard_totals_and_determinism():
    t1 = _make_team("1", "Alpha", 85.0, bat_6_boost=2)
    t2 = _make_team("2", "Beta", 70.0, bat_6_boost=0)

    res1 = simulate_tournament([t1, t2], team_size=11, seed=42, h2h_map={})
    res2 = simulate_tournament([t1, t2], team_size=11, seed=42, h2h_map={})
    res3 = simulate_tournament([t1, t2], team_size=11, seed=99, h2h_map={})

    assert res1 == res2  # Reproducible by seed
    assert res1["matches"][0]["innings1"]["runs"] != res3["matches"][0]["innings1"]["runs"] or res1["matches"][0]["winner_id"] != res3["matches"][0]["winner_id"]

    for m in res1["matches"]:
        for inn in (m["innings1"], m["innings2"]):
            bat_sum = sum(b["runs"] for b in inn["batters"])
            assert bat_sum + inn["extras"]["total"] == inn["runs"]
            bowl_wkts = sum(bw["wickets"] for bw in inn["bowlers"])
            assert bowl_wkts == inn["wickets"]


def test_1000_matches_calibration():
    strong = _make_team("1", "Strong XI", 90.0, bat_6_boost=3)
    weak = _make_team("2", "Weak XI", 55.0, bat_6_boost=0)

    total_runs = 0
    total_wkts = 0
    strong_wins = 0
    n_matches = 1000

    for i in range(n_matches):
        m = simulate_match(strong, weak, total_overs=20, seed=1000 + i, h2h_map={})
        total_runs += m["innings1"]["runs"]
        total_wkts += m["innings1"]["wickets"]
        if m["winner_id"] == "1":
            strong_wins += 1

    avg_score = total_runs / n_matches
    avg_wkts = total_wkts / n_matches
    win_pct = strong_wins / n_matches

    print(f"\n[1000-Match Sim] Avg 1st Inn Score: {avg_score:.1f}, Avg Wkts: {avg_wkts:.2f}, Strong Win%: {win_pct*100:.1f}%")
    assert 135 <= avg_score <= 210
    assert 3.5 <= avg_wkts <= 9.5
    assert 0.58 <= win_pct <= 0.95
