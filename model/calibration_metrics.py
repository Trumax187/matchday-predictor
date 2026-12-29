"""Out-of-sample probability calibration diagnostics for binary and 1X2 forecasts."""
import math


def reliability(probabilities, outcomes, bins=10):
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("probabilities and outcomes must be non-empty and equal length")
    if bins < 1:
        raise ValueError("bins must be positive")
    pairs = []
    for p, y in zip(probabilities, outcomes):
        if isinstance(y, bool):
            y = int(y)
        if not isinstance(y, int) or y not in (0, 1):
            raise ValueError("outcomes must contain only 0 or 1")
        if not math.isfinite(p) or p < 0 or p > 1:
            raise ValueError("probabilities must be finite and in [0, 1]")
        pairs.append((float(p), y))

    groups = [[] for _ in range(bins)]
    for p, y in pairs:
        groups[min(int(p * bins), bins - 1)].append((p, y))
    ece = 0.0
    used = 0
    for group in groups:
        if not group:
            continue
        used += 1
        forecast = sum(p for p, _ in group) / len(group)
        observed = sum(y for _, y in group) / len(group)
        ece += len(group) / len(pairs) * abs(forecast - observed)
    return {
        "brier": sum((p - y) ** 2 for p, y in pairs) / len(pairs),
        "ece": ece,
        "bins": used,
        "mean_probability": sum(p for p, _ in pairs) / len(pairs),
        "observed_rate": sum(y for _, y in pairs) / len(pairs),
    }


def multiclass_brier(probabilities, outcomes):
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("probabilities and outcomes must be non-empty and equal length")
    total = 0.0
    for row, outcome in zip(probabilities, outcomes):
        if len(row) != 3 or isinstance(outcome, bool) or not isinstance(outcome, int) or outcome not in (0, 1, 2):
            raise ValueError("each forecast needs three classes and outcome must be 0, 1, or 2")
        if any(not math.isfinite(p) or p < 0 or p > 1 for p in row):
            raise ValueError("probabilities must be finite and in [0, 1]")
        if abs(sum(row) - 1.0) > 1e-8:
            raise ValueError("each 1X2 probability row must sum to one")
        total += sum((p - (1.0 if i == outcome else 0.0)) ** 2 for i, p in enumerate(row))
    return total / len(probabilities)
