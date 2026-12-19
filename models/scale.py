"""The 1.00 to 5.00 point scale and the rounding rule used with it."""

from decimal import ROUND_HALF_UP, Decimal

# (lowest whole-number percentage, point grade), best grade first.
# Checked against the grading system in the PSU Student Handbook on Dec 8, 2026.
POINT_SCALE = (
    (97, 1.00), (94, 1.25), (91, 1.50), (88, 1.75), (85, 2.00),
    (82, 2.25), (79, 2.50), (76, 2.75), (75, 3.00), (0, 5.00),
)
PASSING_POINT = 3.00

# INC: some requirements are missing, but the work submitted so far is passing.
# The instructor enters the missing scores later and the grade is computed again.
INCOMPLETE = "Incomplete"


def round_half_up(value: float, places: int = 0) -> float:
    """Round 0.5 upward. Python's round() would turn 84.5 into 84."""
    step = Decimal(1).scaleb(-places)
    # The first rounding removes float noise such as 74.49999999999999.
    cleaned = Decimal(str(round(value, 8)))
    return float(cleaned.quantize(step, rounding=ROUND_HALF_UP))


def to_point(percent: float) -> float:
    """Look up the point grade of a percentage grade."""
    whole = round_half_up(percent)
    point = POINT_SCALE[-1][1]
    for lowest, candidate in POINT_SCALE:
        if whole >= lowest:
            point = candidate
            break
    return point


def remark_for(point: float) -> str:
    return "Passed" if point <= PASSING_POINT else "Failed"


def grade_label(point, remark: str) -> str:
    """What the grade column shows: INC for an incomplete grade, else the point."""
    if remark == INCOMPLETE:
        return "INC"
    return "" if point is None else f"{point:.2f}"
