from django.db.models import Max, Q
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.players.models import Player, PlayerSeasonStat
from apps.players.serializers import PlayerDetailSerializer, PlayerListSerializer


class PlayerListView(generics.ListAPIView):
    serializer_class = PlayerListSerializer

    def get_queryset(self):
        qs = Player.objects.all()
        params = self.request.query_params

        q = (params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(short_name__icontains=q))

        role = (params.get("role") or "").strip().upper()
        if role in {Player.ROLE_WK, Player.ROLE_BAT, Player.ROLE_AR, Player.ROLE_BOWL}:
            qs = qs.filter(role=role)

        is_overseas = params.get("is_overseas")
        if is_overseas in ("true", "1", "false", "0"):
            qs = qs.filter(is_overseas=is_overseas in ("true", "1"))

        season = params.get("season")
        if season and season.isdigit():
            qs = qs.filter(season_stats__season=int(season)).distinct()

        emerging = params.get("emerging")
        if emerging in ("true", "1"):
            latest = PlayerSeasonStat.objects.aggregate(m=Max("season"))["m"]
            if latest:
                qs = qs.filter(debut_season__gte=latest - 2)

        min_matches = params.get("min_matches")
        if min_matches and min_matches.isdigit():
            # career_stats__matches is a JSON integer
            qs = qs.filter(career_stats__matches__gte=int(min_matches))

        ordering = params.get("ordering", "-career_rating")
        allowed_orderings = {
            "-career_rating",
            "career_rating",
            "-base_price_lakhs",
            "base_price_lakhs",
            "name",
            "-name",
        }
        if ordering in allowed_orderings:
            qs = qs.order_by(ordering, "id")
        else:
            qs = qs.order_by("-career_rating", "id")

        return qs


class PlayerDetailView(generics.RetrieveAPIView):
    queryset = Player.objects.prefetch_related("season_stats").all()
    serializer_class = PlayerDetailSerializer


class PlayerMetaView(APIView):
    def get(self, _request):
        seasons = list(
            PlayerSeasonStat.objects.values_list("season", flat=True)
            .distinct()
            .order_by("-season")
        )
        return Response(
            {
                "seasons": seasons,
                "total_players": Player.objects.count(),
                "unverified_count": Player.objects.filter(is_verified=False).count(),
            },
            status=status.HTTP_200_OK,
        )
