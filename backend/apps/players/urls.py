from django.urls import path

from apps.players.views import PlayerDetailView, PlayerListView, PlayerMetaView

urlpatterns = [
    path("", PlayerListView.as_view(), name="player-list"),
    path("meta/", PlayerMetaView.as_view(), name="player-meta"),
    path("<int:pk>/", PlayerDetailView.as_view(), name="player-detail"),
]
