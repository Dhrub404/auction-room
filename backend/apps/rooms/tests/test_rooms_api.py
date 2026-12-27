import pytest
from rest_framework.test import APIClient

from apps.players.models import Player


@pytest.mark.django_db
def test_create_fetch_and_join_room():
    # Seed minimal eligible players for 2 teams * 5 playing = 10 players
    for i in range(4):
        Player.objects.create(cricsheet_id=f"wk{i}", name=f"WK {i}", short_name=f"WK{i}", role="WK", career_rating=85 - i, career_stats={"matches": 20})
        Player.objects.create(cricsheet_id=f"bat{i}", name=f"BAT {i}", short_name=f"BAT{i}", role="BAT", career_rating=85 - i, career_stats={"matches": 20})
        Player.objects.create(cricsheet_id=f"ar{i}", name=f"AR {i}", short_name=f"AR{i}", role="AR", career_rating=85 - i, career_stats={"matches": 20})
        Player.objects.create(cricsheet_id=f"bowl{i}", name=f"BOWL {i}", short_name=f"BOWL{i}", role="BOWL", career_rating=85 - i, career_stats={"matches": 20})

    client = APIClient()
    create_resp = client.post(
        "/api/rooms/",
        {
            "team_name": "Mumbai Mavericks",
            "team_color": "#3B82F6",
            "settings": {
                "num_teams": 2,
                "playing_team_size": 5,
                "max_squad_size": 6,
                "pool_size": 16,
            },
        },
        format="json",
    )
    assert create_resp.status_code == 201
    code = create_resp.data["room"]["code"]
    assert len(code) == 6
    assert create_resp.data["session_token"]

    # Duplicate team name rejected
    dup_resp = client.post(
        f"/api/rooms/{code}/join/",
        {"team_name": "Mumbai Mavericks"},
        format="json",
    )
    assert dup_resp.status_code == 400

    # Valid second team joins
    join_resp = client.post(
        f"/api/rooms/{code}/join/",
        {"team_name": "Chennai Chargers"},
        format="json",
    )
    assert join_resp.status_code == 201
    assert join_resp.data["team"]["color"] != "#3B82F6"

    # Third team rejected (max 2)
    full_resp = client.post(
        f"/api/rooms/{code}/join/",
        {"team_name": "Delhi Dynamos"},
        format="json",
    )
    assert full_resp.status_code == 400
