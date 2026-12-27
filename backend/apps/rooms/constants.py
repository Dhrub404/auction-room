MIN_TEAMS = 2
MAX_TEAMS = 15

MIN_TIMER_SECONDS = 5
MAX_TIMER_SECONDS = 25
ALLOWED_TIMERS = (5, 10, 15, 20, 25)

MIN_TEAM_SIZE = 5
MAX_TEAM_SIZE = 11
OVERSEAS_MAX_PER_TEAM = 4

MIN_PURSE_LAKHS = 2000   # ₹20 Cr
MAX_PURSE_LAKHS = 20000  # ₹200 Cr

# 16 distinct, high-contrast team colours (no duplicates)
TEAM_COLORS = [
    "#F59E0B",  # Amber Gold
    "#3B82F6",  # Royal Blue
    "#EF4444",  # Crimson Red
    "#10B981",  # Emerald Green
    "#A855F7",  # Purple
    "#EC4899",  # Pink
    "#06B6D4",  # Cyan
    "#F97316",  # Tangerine
    "#84CC16",  # Lime
    "#6366F1",  # Indigo
    "#14B8A6",  # Teal
    "#EAB308",  # Yellow
    "#F43F5E",  # Rose
    "#8B5CF6",  # Violet
    "#0EA5E9",  # Sky Blue
    "#D946EF",  # Fuchsia
]

# Minimum role counts required for Structured mode by playing team size
STRUCTURED_MINIMUMS = {
    5: {"WK": 1, "BAT": 1, "AR": 1, "BOWL": 2},
    6: {"WK": 1, "BAT": 2, "AR": 1, "BOWL": 2},
    7: {"WK": 1, "BAT": 2, "AR": 1, "BOWL": 3},
    8: {"WK": 1, "BAT": 3, "AR": 1, "BOWL": 3},
    9: {"WK": 1, "BAT": 3, "AR": 2, "BOWL": 3},
    10: {"WK": 1, "BAT": 4, "AR": 2, "BOWL": 3},
    11: {"WK": 1, "BAT": 4, "AR": 2, "BOWL": 4},
}
