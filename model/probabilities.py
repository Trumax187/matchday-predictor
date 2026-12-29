"""Numerically stable independent-Poisson 1X2 probability calculation."""
import math


def probs(lh, la):
    """Return normalized (home win, draw, away win) probabilities."""
    try:
        if isinstance(lh, bool) or isinstance(la, bool):
            raise ValueError
        lh, la = float(lh), float(la)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("expected-goal rates must be numeric and finite in (0, 100]") from None
    if any(not math.isfinite(x) or x <= 0 or x > 100 for x in (lh, la)):
        raise ValueError("expected-goal rates must be finite and in (0, 100]")

    # Expand the score grid with the means so material Poisson tail mass is
    # retained even for unusually high expected-goal rates.
    n = max(10, math.ceil(max(lh, la) + 10 * math.sqrt(max(lh, la)) + 10))

    def poisson(mean):
        values = [math.exp(-mean)]
        for k in range(1, n + 1):
            values.append(values[-1] * mean / k)
        return values

    ph, pa = poisson(lh), poisson(la)
    home = draw = away = 0.0
    for i, p_home in enumerate(ph):
        for j, p_away in enumerate(pa):
            mass = p_home * p_away
            if i > j:
                home += mass
            elif i == j:
                draw += mass
            else:
                away += mass

    total = home + draw + away
    if not math.isfinite(total) or total <= 0:
        raise ArithmeticError("could not normalize score probabilities")
    return home / total, draw / total, away / total
