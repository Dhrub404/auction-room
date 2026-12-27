"""Configurable thresholds for deriving player roles from Cricsheet workload."""

# Minimum stumpings to auto-classify as Wicket-keeper
WK_MIN_STUMPINGS = 1

# All-rounder (AR) thresholds: meaningful batting AND bowling per match played
AR_MIN_BALLS_FACED_PER_MATCH = 6.0
AR_MIN_BALLS_BOWLED_PER_MATCH = 6.0
AR_MIN_TOTAL_BALLS_FACED = 30
AR_MIN_TOTAL_BALLS_BOWLED = 30

# Bowler (BOWL) thresholds
BOWL_MIN_BALLS_PER_MATCH = 9.0
BOWL_MIN_TOTAL_BALLS = 24
