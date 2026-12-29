"""Leakage-safe league membership for historical model fitting."""


def league_map_asof(matches):
    """Return each club's latest domestic league in the supplied history only.

    Match rows use (date, league, home, away, ...). UEFA-only fixtures do not
    define domestic league membership. Callers enforce the as-of cutoff by
    passing training rows only.
    """
    latest = {}
    for match in matches:
        date, league, home, away = match[:4]
        if league == "uefa.cl":
            continue
        for team in (home, away):
            if team not in latest or date >= latest[team][0]:
                latest[team] = (date, league)
    return {team: league for team, (_, league) in latest.items()}
