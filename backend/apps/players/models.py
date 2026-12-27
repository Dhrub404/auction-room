from django.db import models


class Player(models.Model):
    ROLE_WK = "WK"
    ROLE_BAT = "BAT"
    ROLE_AR = "AR"
    ROLE_BOWL = "BOWL"

    ROLE_CHOICES = [
        (ROLE_WK, "Wicket-keeper"),
        (ROLE_BAT, "Batter"),
        (ROLE_AR, "All-rounder"),
        (ROLE_BOWL, "Bowler"),
    ]

    cricsheet_id = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=120, db_index=True)
    short_name = models.CharField(max_length=60)
    role = models.CharField(max_length=4, choices=ROLE_CHOICES, db_index=True)
    is_overseas = models.BooleanField(default=False, db_index=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    debut_season = models.IntegerField(null=True, blank=True, db_index=True)
    career_rating = models.FloatField(default=0.0, db_index=True)
    base_price_lakhs = models.IntegerField(default=30)

    career_stats = models.JSONField(default=dict)
    career_phase_stats = models.JSONField(default=dict)
    best_batting_season = models.JSONField(default=dict)
    best_bowling_season = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-career_rating", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.role})"


class PlayerSeasonStat(models.Model):
    player = models.ForeignKey(
        Player, on_delete=models.CASCADE, related_name="season_stats"
    )
    season = models.IntegerField(db_index=True)

    # Batting
    matches = models.IntegerField(default=0)
    innings = models.IntegerField(default=0)
    runs = models.IntegerField(default=0)
    balls_faced = models.IntegerField(default=0)
    not_outs = models.IntegerField(default=0)
    highest_score = models.IntegerField(default=0)
    highest_score_not_out = models.BooleanField(default=False)
    batting_avg = models.FloatField(null=True, blank=True)
    batting_sr = models.FloatField(default=0.0)
    fours = models.IntegerField(default=0)
    sixes = models.IntegerField(default=0)
    thirties = models.IntegerField(default=0)
    fifties = models.IntegerField(default=0)
    hundreds = models.IntegerField(default=0)

    # Bowling
    bowling_matches = models.IntegerField(default=0)
    balls_bowled = models.IntegerField(default=0)
    overs_display = models.CharField(max_length=16, default="0.0")
    wickets = models.IntegerField(default=0)
    runs_conceded = models.IntegerField(default=0)
    economy = models.FloatField(null=True, blank=True)
    bowling_avg = models.FloatField(null=True, blank=True)
    bowling_sr = models.FloatField(null=True, blank=True)
    best_bowling_wickets = models.IntegerField(default=0)
    best_bowling_runs = models.IntegerField(default=0)
    four_wickets = models.IntegerField(default=0)
    five_wickets = models.IntegerField(default=0)
    dot_balls = models.IntegerField(default=0)

    # Fielding
    catches = models.IntegerField(default=0)
    stumpings = models.IntegerField(default=0)
    run_outs = models.IntegerField(default=0)

    # Ratings (0-100)
    batting_rating = models.FloatField(default=0.0)
    bowling_rating = models.FloatField(default=0.0)
    overall_rating = models.FloatField(default=0.0, db_index=True)

    # Phase ball-outcome counts for simulator
    phase_stats = models.JSONField(default=dict)

    class Meta:
        unique_together = [("player", "season")]
        ordering = ["-season", "-overall_rating"]

    def __str__(self) -> str:
        return f"{self.player.name} - {self.season}"


class HeadToHeadStat(models.Model):
    batter = models.ForeignKey(
        Player, on_delete=models.CASCADE, related_name="h2h_as_batter"
    )
    bowler = models.ForeignKey(
        Player, on_delete=models.CASCADE, related_name="h2h_as_bowler"
    )
    balls = models.IntegerField(default=0)
    runs = models.IntegerField(default=0)
    wickets = models.IntegerField(default=0)
    fours = models.IntegerField(default=0)
    sixes = models.IntegerField(default=0)
    dots = models.IntegerField(default=0)
    wides = models.IntegerField(default=0)
    noballs = models.IntegerField(default=0)

    class Meta:
        unique_together = [("batter", "bowler")]
        indexes = [models.Index(fields=["batter", "bowler"])]
