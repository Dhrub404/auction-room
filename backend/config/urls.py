"""URL configuration for IPL Auction Room."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health_check(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/players/", include("apps.players.urls")),
    path("api/rooms/", include("apps.rooms.urls")),
    path("api/auction/", include("apps.auction.urls")),
]
