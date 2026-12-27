import pytest
from rest_framework.test import APIClient

from apps.players.models import Player, PlayerSeasonStat
from apps.rooms.constants import STRUCTURED_MINIMUMS
from apps.rooms.services.pool_builder import (
    build_eligible_players_with_meta,
    get_role_counts_for_players,
)
from apps.rooms.services.validation import default_room_settings, validate_room_settings


def _seed_full_pool():
    """Seed enough players of every role for up to 15 teams × 11 players."""
    # Need at least 15*1=15 WK, 15*4=60 BAT, 15*2=30 AR, 15*4=60 BOWL
    role_counts = {"WK": 25, "BAT": 75, "AR": 40, "BOWL": 75}
    for role, count in role_counts.items():
        for i in range(count):
            p = Player.objects.create(
                cricsheet_id=f"{role}_{i}",
                name=f"{role} Player {i}",
                short_name=f"{role}{i}",
                role=role,
                debut_season=2024,
                career_rating=95.0 - (i * 0.5),
                career_stats={"matches": 30},
            )
            PlayerSeasonStat.objects.create(
                player=p,
                season=2024,
                matches=14,
                overall_rating=95.0 - (i * 0.5),
            )


@pytest.mark.django_db
@pytest.mark.parametrize("num_teams", [2, 8, 15])
@pytest.mark.parametrize("team_size", [5, 11])
@pytest.mark.parametrize("category", ["all_time_stars", "season_special", "random_mix", "emerging"])
def test_pool_builder_completable_for_all_categories(num_teams, team_size, category):
    _seed_full_pool()

    settings = {
        **default_room_settings(),
        "num_teams": num_teams,
        "team_size": team_size,
        "pool_category": category,
        "season": 2024,
        "composition_mode": "structured",
    }
    players, meta = build_eligible_players_with_meta(settings)
    role_counts = get_role_counts_for_players(players)

    ok, errors, _ = validate_room_settings(settings, eligible_role_counts=role_counts)
    assert ok is True, f"Failed for {num_teams} teams, size {team_size}, {category}: {errors}"

    reqs = STRUCTURED_MINIMUMS[team_size]
    for r, m in reqs.items():
        assert role_counts[r] >= num_teams * m


@pytest.mark.django_db
def test_auto_raises_small_pool_size_and_offers_fixes_when_db_short():
    # Seed only 10 ARs (enough for 5 teams at size 11, NOT 8 teams)
    for r, n in (("WK", 20), ("BAT", 60), ("AR", 10), ("BOWL", 60)):
        for i in range(n):
            Player.objects.create(
                cricsheet_id=f"s_{r}_{i}",
                name=f"S {r} {i}",
                short_name=f"S{r}{i}",
                role=r,
                career_rating=80.0 - i * 0.2,
                career_stats={"matches": 20},
            )

    client = APIClient()
    # 2 teams with tiny requested pool_size=10 -> automatically raised to quota sum
    resp_ok = client.post(
        "/api/rooms/preview-pool/",
        {"settings": {"num_teams": 2, "team_size": 5, "pool_size": 10}},
        format="json",
    )
    assert resp_ok.status_code == 200
    assert resp_ok.data["valid"] is True
    assert resp_ok.data["pool_size_adjusted"] is True

    # 8 teams at size 11 needs 16 AR, DB only has 10 -> rejected with quick fixes
    resp_bad = client.post(
        "/api/rooms/preview-pool/",
        {"settings": {"num_teams": 8, "team_size": 11}},
        format="json",
    )
    assert resp_bad.status_code == 200
    assert resp_bad.data["valid"] is False
    assert any("AR" in e for e in resp_bad.data["errors"])
    assert len(resp_bad.data["suggestions"]) >= 2

    # Custom pool auto-complete
    resp_auto = client.post(
        "/api/rooms/auto-complete-pool/",
        {"settings": {"num_teams": 2, "team_size": 5, "pool_category": "custom", "custom_player_ids": []}},
        format="json",
    )
    assert resp_auto.status_code == 200
    assert len(resp_auto.data["custom_player_ids"]) >= 10
