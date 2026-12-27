from django.urls import path

from apps.rooms.views import (
    AutoCompleteCustomPoolView,
    RoomCreateView,
    RoomDetailView,
    RoomJoinView,
    RoomPreviewPoolView,
)

urlpatterns = [
    path("", RoomCreateView.as_view(), name="room-create"),
    path("preview-pool/", RoomPreviewPoolView.as_view(), name="room-preview-pool"),
    path("auto-complete-pool/", AutoCompleteCustomPoolView.as_view(), name="room-auto-complete-pool"),
    path("<str:code>/", RoomDetailView.as_view(), name="room-detail"),
    path("<str:code>/join/", RoomJoinView.as_view(), name="room-join"),
]
