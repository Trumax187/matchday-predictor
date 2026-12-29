"""Guard fitted log-rates before converting them to expected goals."""
import math


def rates_from_log(log_home, log_away):
    """Convert fitted log rates to finite expected-goal rates in (0, 100]."""
    try:
        if isinstance(log_home, bool) or isinstance(log_away, bool):
            raise ValueError
        log_home, log_away = float(log_home), float(log_away)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("fitted log expected-goal rates must be numeric") from None

    upper = math.log(100.0)
    if any(not math.isfinite(x) or x > upper for x in (log_home, log_away)):
        raise ArithmeticError("fitted expected-goal rate is non-finite or exceeds 100")
    rates = math.exp(log_home), math.exp(log_away)
    # exp(log(100)) can round a few ulps above 100; clamp only that
    # floating-point boundary noise, never a materially excessive rate.
    rates = tuple(100.0 if 100.0 < x <= 100.0 * (1.0 + 1e-12) else x for x in rates)
    if any(not math.isfinite(x) or x <= 0 or x > 100 for x in rates):
        raise ArithmeticError("fitted expected-goal rate is outside (0, 100]")
    return rates
