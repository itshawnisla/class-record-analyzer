"""Class statistics computed from a list of final grades."""

from models.scale import PASSING_POINT, POINT_SCALE, round_half_up


def median(values: list) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def standard_deviation(values: list) -> float:
    """Population standard deviation: the whole class is the population."""
    mean = sum(values) / len(values)
    return (sum((value - mean) ** 2 for value in values) / len(values)) ** 0.5


def summarize(grades: list) -> dict:
    """grades is a list of (percent, point) tuples; both are None if ungraded."""
    graded = [(percent, point) for percent, point in grades if percent is not None]
    counts = {f"{point:.2f}": 0 for _, point in POINT_SCALE}
    for _, point in graded:
        counts[f"{point:.2f}"] += 1
    summary = {"students": len(grades), "graded": len(graded),
               "distribution": [{"point": key, "count": count} for key, count in counts.items()],
               "mean": None, "median": None, "std_dev": None, "highest": None,
               "lowest": None, "passed": 0, "failed": 0, "passing_rate": None}
    if graded:
        percents = [percent for percent, _ in graded]
        passed = sum(1 for _, point in graded if point <= PASSING_POINT)
        summary.update(
            mean=round_half_up(sum(percents) / len(percents), 2),
            median=round_half_up(median(percents), 2),
            std_dev=round_half_up(standard_deviation(percents), 2),
            highest=max(percents),
            lowest=min(percents),
            passed=passed,
            failed=len(graded) - passed,
            passing_rate=round_half_up(passed / len(graded) * 100, 1),
        )
    return summary
