from rest_framework import serializers
from apps.players.models import Player, PlayerSeasonStat


class PlayerSeasonStatSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlayerSeasonStat
        fields = [
            "season",
            "matches",
            "innings",
            "runs",
            "balls_faced",
            "not_outs",
            "highest_score",
            "highest_score_not_out",
            "batting_avg",
            "batting_sr",
            "fours",
            "sixes",
            "thirties",
            "fifties",
            "hundreds",
            "bowling_matches",
            "balls_bowled",
            "overs_display",
            "wickets",
            "runs_conceded",
            "economy",
            "bowling_avg",
            "bowling_sr",
            "best_bowling_wickets",
            "best_bowling_runs",
            "four_wickets",
            "five_wickets",
            "dot_balls",
            "catches",
            "stumpings",
            "run_outs",
            "batting_rating",
            "bowling_rating",
            "overall_rating",
        ]


class PlayerListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Player
        fields = [
            "id",
            "cricsheet_id",
            "name",
            "short_name",
            "role",
            "is_overseas",
            "is_verified",
            "debut_season",
            "career_rating",
            "base_price_lakhs",
            "career_stats",
            "best_batting_season",
            "best_bowling_season",
        ]


class PlayerDetailSerializer(PlayerListSerializer):
    season_stats = PlayerSeasonStatSerializer(many=True, read_only=True)

    class Meta(PlayerListSerializer.Meta):
        fields = PlayerListSerializer.Meta.fields + ["season_stats"]
