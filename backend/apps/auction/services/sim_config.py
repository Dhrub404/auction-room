"""All simulation weights and baseline T20 phase priors in one configurable file."""

# League-average T20 ball outcome probabilities by phase (legal balls + extras)
# Keys: 0, 1, 2, 3, 4, 6, wicket, wide, noball
DEFAULT_PHASE_PRIORS = {
    "powerplay": {
        "0": 0.400,
        "1": 0.310,
        "2": 0.055,
        "3": 0.005,
        "4": 0.115,
        "6": 0.038,
        "wicket": 0.042,
        "wide": 0.030,
        "noball": 0.005,
    },
    "middle": {
        "0": 0.340,
        "1": 0.395,
        "2": 0.065,
        "3": 0.005,
        "4": 0.075,
        "6": 0.045,
        "wicket": 0.044,
        "wide": 0.026,
        "noball": 0.005,
    },
    "death": {
        "0": 0.275,
        "1": 0.315,
        "2": 0.075,
        "3": 0.006,
        "4": 0.115,
        "6": 0.092,
        "wicket": 0.077,
        "wide": 0.038,
        "noball": 0.007,
    },
}

# Smoothing prior strengths (equivalent balls)
BATTER_PRIOR_BALLS = 35.0
BOWLER_PRIOR_BALLS = 35.0
H2H_PRIOR_BALLS = 40.0  # H2H weight = h2h_balls / (h2h_balls + H2H_PRIOR_BALLS)

# Blending weights between batter, bowler, and prior
BATTER_WEIGHT = 0.52
BOWLER_WEIGHT = 0.48

# Situational & quality modifiers
PART_TIME_BOWLER_RUN_MULT = 1.32      # Non-bowlers concede more boundaries/runs
PART_TIME_BOWLER_WKT_MULT = 0.55      # Non-bowlers take fewer wickets
PART_TIME_BOWLER_EXTRA_MULT = 1.45    # More wides/noballs

TAILENDER_BAT_RUN_MULT = 0.72         # Tail-enders score fewer boundaries
TAILENDER_BAT_WKT_MULT = 1.55         # Tail-enders get out more often

FORM_STDDEV = 0.08                    # Per-match player form variance (~±8%)
CAPTAIN_MAX_BOOST = 0.04              # Up to ±4% from captain rating
FIELDING_MAX_WKT_BOOST = 0.08         # Up to +8% wicket chance for strong fielding/WK

CHASE_PRESSURE_RUN_BOOST = 0.10       # Aggressive chasing when RRR > 10
CHASE_PRESSURE_WKT_RISK = 0.15        # Higher wicket risk under chase pressure

WICKETS_IN_HAND_COLLAPSE_WKT = 0.12   # Slight defensive / collapse factor when >= 5 down
