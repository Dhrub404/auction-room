from django.urls import path

from apps.auction.views import (
    RematchRoomView,
    RoomResultsView,
    SaveLineupView,
    SimulateTournamentView,
)

urlpatterns = [
    path("<str:code>/results/", RoomResultsView.as_view(), name="room-results"),
    path("<str:code>/playing-xi/", SaveLineupView.as_view(), name="room-playing-xi"),
    path("<str:code>/lineup/", SaveLineupView.as_view(), name="room-lineup"),
    path("<str:code>/simulate/", SimulateTournamentView.as_view(), name="room-simulate"),
    path("<str:code>/rematch/", RematchRoomView.as_view(), name="room-rematch"),
]
