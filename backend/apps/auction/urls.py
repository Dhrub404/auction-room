from django.urls import path

from apps.auction.views import RematchRoomView, RoomResultsView, SavePlayingXIView

urlpatterns = [
    path("<str:code>/results/", RoomResultsView.as_view(), name="room-results"),
    path("<str:code>/playing-xi/", SavePlayingXIView.as_view(), name="room-playing-xi"),
    path("<str:code>/rematch/", RematchRoomView.as_view(), name="room-rematch"),
]
