from django.urls import re_path

from apps.auction.consumers import AuctionRoomConsumer

websocket_urlpatterns = [
    re_path(r"^ws/rooms/(?P<code>[A-Za-z0-9]{6})/$", AuctionRoomConsumer.as_asgi()),
]
