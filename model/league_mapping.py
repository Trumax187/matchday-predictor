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


def fit_league_assignments(matches, today_teams, current_team_lg):
    """Use training-window league membership for historical teams.

    Current assignments are a fallback only for teams absent from the training
    history (for example, a newly promoted club appearing in today's fixtures).
    """
    historical = league_map_asof(matches)
    teams = {match[2] for match in matches} | {match[3] for match in matches}
    assignments = dict(historical)
    for team in set(today_teams) - teams:
        current = current_team_lg.get(team)
        assignments[team] = current[1] if current else "other"
    return assignments
