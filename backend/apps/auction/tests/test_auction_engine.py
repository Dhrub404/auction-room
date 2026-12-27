from datetime import timedelta
import pytest
from django.utils import timezone

from apps.auction.models import AuctionLot
from apps.auction.services.composition import (
    check_bid_eligibility,
    min_reserve_needed_lakhs,
    next_bid_increment,
    next_valid_bid,
)
from apps.auction.services.engine import (
    AuctionError,
    close_lot,
    pass_lot,
    place_bid,
    start_auction,
    undo_last_sale,
)
from apps.players.models import Player
from apps.rooms.models import Room, Team
from apps.rooms.services.validation import default_room_settings


def test_bid_increments_and_next_valid_bid():
    s = default_room_settings()
    assert next_bid_increment(30, s) == 5
    assert next_bid_increment(95, s) == 5
    assert next_bid_increment(100, s) == 10
    assert next_bid_increment(190, s) == 10
    assert next_bid_increment(200, s) == 20
    assert next_bid_increment(480, s) == 20
    assert next_bid_increment(500, s) == 25

    assert next_valid_bid(None, 200, s) == 200
    assert next_valid_bid(200, 200, s) == 220

    s_fixed = {**s, "bid_increment_mode": "fixed", "fixed_increment_lakhs": 15}
    assert next_bid_increment(50, s_fixed) == 15


def test_bid_eligibility_reserve_overseas_and_structured():
    s = {
        **default_room_settings(),
        "playing_team_size": 5,
        "max_squad_size": 5,
        "overseas_limit": True,
        "composition_mode": "structured",
    }
    # Needs 4 more slots after this buy -> reserve = 4 * 30 = 120L
    assert min_reserve_needed_lakhs(1, s) == 120

    ok, reason = check_bid_eligibility(
        team_id="t1",
        team_purse=200,
        team_squad_count=0,
        team_overseas_count=0,
        team_role_counts={"WK": 0, "BAT": 0, "AR": 0, "BOWL": 0},
        player_role="BAT",
        player_is_overseas=False,
        bid_amount=100,  # leaves 100 < 120 reserve
        leading_team_id=None,
        settings=s,
    )
    assert ok is False
    assert "reserve" in reason.lower()

    # Overseas limit (8)
    ok_os, reason_os = check_bid_eligibility(
        team_id="t1",
        team_purse=5000,
        team_squad_count=4,
        team_overseas_count=8,
        team_role_counts={"WK": 1, "BAT": 1, "AR": 1, "BOWL": 1},
        player_role="BOWL",
        player_is_overseas=True,
        bid_amount=50,
        leading_team_id=None,
        settings={**s, "max_squad_size": 10},
    )
    assert ok_os is False
    assert "overseas" in reason_os.lower()

    # Structured composition: 5-player team needs WK:1, BAT:1, AR:1, BOWL:2.
    # If we already have 2 BAT and 0 WK/AR/BOWL, remaining slots after buying another BAT = 2,
    # but we still need 1+1+2 = 4 players across WK/AR/BOWL -> impossible!
    ok_comp, reason_comp = check_bid_eligibility(
        team_id="t1",
        team_purse=5000,
        team_squad_count=2,
        team_overseas_count=0,
        team_role_counts={"WK": 0, "BAT": 2, "AR": 0, "BOWL": 0},
        player_role="BAT",
        player_is_overseas=False,
        bid_amount=50,
        leading_team_id=None,
        settings=s,
    )
    assert ok_comp is False
    assert "structured" in reason_comp.lower()


@pytest.mark.django_db
def test_engine_bid_pass_close_and_undo():
    for i in range(3):
        Player.objects.create(cricsheet_id=f"p_wk_{i}", name=f"WK {i}", short_name=f"WK{i}", role="WK", career_rating=85 - i, base_price_lakhs=200)
        Player.objects.create(cricsheet_id=f"p_bat_{i}", name=f"BAT {i}", short_name=f"BAT{i}", role="BAT", career_rating=85 - i, base_price_lakhs=200)
        Player.objects.create(cricsheet_id=f"p_ar_{i}", name=f"AR {i}", short_name=f"AR{i}", role="AR", career_rating=85 - i, base_price_lakhs=200)
        Player.objects.create(cricsheet_id=f"p_bowl_{i}", name=f"BOWL {i}", short_name=f"BOWL{i}", role="BOWL", career_rating=85 - i, base_price_lakhs=200)

    settings = {
        **default_room_settings(),
        "num_teams": 2,
        "playing_team_size": 5,
        "max_squad_size": 6,
        "pool_size": 12,
        "purse_lakhs": 5000,
        "unsold_round": False,
    }
    room = Room.objects.create(code="TEST01", settings=settings)
    t1 = Team.objects.create(room=room, name="Team 1", color="#F59E0B", session_token="tok1", purse_remaining=5000)
    t2 = Team.objects.create(room=room, name="Team 2", color="#3B82F6", session_token="tok2", purse_remaining=5000)
    room.host_team = t1
    room.save()

    start_res = start_auction("TEST01", str(t1.id))
    lot_id = start_res["lot"]["id"]
    bp = start_res["lot"]["base_price"]

    # First bid by t1 at base price
    bid1 = place_bid("TEST01", str(t1.id), lot_id, bp)
    assert bid1["current_bid"] == bp
    assert bid1["leading_team_id"] == str(t1.id)

    # Outdated price rejected
    with pytest.raises(AuctionError) as exc:
        place_bid("TEST01", str(t2.id), lot_id, bp)
    assert exc.value.code == "OUTDATED_PRICE"

    # Past deadline rejected
    lot_obj = AuctionLot.objects.get(pk=lot_id)
    lot_obj.bid_deadline = timezone.now() - timedelta(seconds=1)
    lot_obj.save()
    with pytest.raises(AuctionError) as exc2:
        place_bid("TEST01", str(t2.id), lot_id, bid1["next_bid_amount"])
    assert exc2.value.code == "DEADLINE_PASSED"

    # Reset deadline and pass by t2 -> should signal close_now=True
    lot_obj.bid_deadline = timezone.now() + timedelta(seconds=15)
    lot_obj.save()
    pass_res = pass_lot("TEST01", str(t2.id), lot_id)
    assert pass_res["close_now"] is True

    closed = close_lot("TEST01", lot_id, check_deadline=False)
    assert closed["outcome"]["result"] == "SOLD"
    assert closed["outcome"]["team_id"] == str(t1.id)

    t1.refresh_from_db()
    assert t1.squad_count == 1
    assert t1.purse_remaining == 5000 - bp

    # Undo last sale
    undo_res = undo_last_sale("TEST01", str(t1.id))
    assert undo_res["lot"]["id"] == lot_id
    t1.refresh_from_db()
    assert t1.squad_count == 0
    assert t1.purse_remaining == 5000
