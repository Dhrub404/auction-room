from apps.rooms.constants import MAX_TEAMS, MIN_TEAMS, TEAM_COLORS
from apps.rooms.services.validation import validate_room_settings


def test_team_colors_at_least_15_distinct():
    assert len(TEAM_COLORS) >= 15
    assert len(set(TEAM_COLORS)) == len(TEAM_COLORS)


def test_validate_2_teams_succeeds():
    ok, errors, normalized = validate_room_settings(
        {"num_teams": MIN_TEAMS, "playing_team_size": 11, "max_squad_size": 15},
        eligible_role_counts={"WK": 10, "BAT": 20, "AR": 15, "BOWL": 20},
    )
    assert ok is True
    assert errors == []
    assert normalized["num_teams"] == 2


def test_validate_15_teams_succeeds():
    # 15 teams * 11 playing = 165 min; 15 * 15 * 1.25 = 281 default pool
    ok, errors, normalized = validate_room_settings(
        {"num_teams": MAX_TEAMS, "playing_team_size": 11, "max_squad_size": 15},
        eligible_role_counts={"WK": 20, "BAT": 100, "AR": 60, "BOWL": 120},
    )
    assert ok is True
    assert errors == []
    assert normalized["num_teams"] == 15
    assert normalized["pool_size"] == 281


def test_validate_rejects_16th_team_and_1_team():
    ok_16, errors_16, _ = validate_room_settings({"num_teams": 16})
    assert ok_16 is False
    assert any("2 and 15" in e for e in errors_16)

    ok_1, errors_1, _ = validate_room_settings({"num_teams": 1})
    assert ok_1 is False
    assert any("2 and 15" in e for e in errors_1)


def test_validate_15_teams_insufficient_pool_or_role_rejected():
    ok, errors, _ = validate_room_settings(
        {"num_teams": 15, "playing_team_size": 11, "max_squad_size": 15, "pool_size": 165},
        eligible_role_counts={"WK": 10, "BAT": 80, "AR": 40, "BOWL": 60},
    )
    assert ok is False
    assert any("WK" in e for e in errors)
