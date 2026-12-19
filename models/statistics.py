"""Class statistics computed from a list of final grades."""

from models.scale import INCOMPLETE, PASSING_POINT, POINT_SCALE, round_half_up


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
    """grades holds (percent, point) or (percent, point, remark) tuples.

    percent and point are None when ungraded. INC grades are counted on their own
    and left out of the average, the distribution and the passing rate.
    """
    graded, incomplete = [], 0
    for entry in grades:
        percent, point = entry[0], entry[1]
        remark = entry[2] if len(entry) > 2 else None
        if percent is None:
            continue
        if remark == INCOMPLETE:
            incomplete += 1
        else:
            graded.append((percent, point))
    counts = {f"{point:.2f}": 0 for _, point in POINT_SCALE}
    for _, point in graded:
        counts[f"{point:.2f}"] += 1
    distribution = [{"point": key, "count": count} for key, count in counts.items()]
    distribution.append({"point": "INC", "count": incomplete})
    summary = {"students": len(grades), "graded": len(graded), "incomplete": incomplete,
               "distribution": distribution,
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
