"""Pure scoring logic, kept separate from the Streamlit UI so it can be tested."""

import math
from datetime import date, datetime, timedelta, timezone

BENCH = {"BE", "IR"}
GAME_LENGTH = timedelta(hours=3, minutes=15)   # rough wall-clock length of an NFL game
PLAYER_SD = 0.5                                # a player's weekly std dev, as a share of projection

# Display order for starters, then bench. Unknown slots sort just before the bench.
SLOT_ORDER = ["QB", "RB", "WR", "TE", "RB/WR/TE", "WR/TE", "RB/WR", "OP", "FLEX", "D/ST", "K", "BE", "IR"]
SLOT_LABEL = {"RB/WR/TE": "FLEX", "WR/TE": "FLEX", "RB/WR": "FLEX", "OP": "OP", "BE": "BN"}


def slot_rank(slot):
    return SLOT_ORDER.index(slot) if slot in SLOT_ORDER else SLOT_ORDER.index("BE") - 0.5


def owner_name(team):
    owners = getattr(team, "owners", None) or []
    if owners and isinstance(owners[0], dict):
        o = owners[0]
        full = f"{o.get('firstName', '')} {o.get('lastName', '')}".strip()
        return full or o.get("displayName", "")
    return str(owners[0]) if owners else ""


def game_fraction(game_date, on_bye=False, now=None):
    """Share of the player's NFL game already played: 0 before kickoff, 1 when over."""
    if on_bye:
        return 1.0
    if game_date is None:
        return 0.0
    now = now or datetime.now()
    if now <= game_date:
        return 0.0
    return min(1.0, (now - game_date) / GAME_LENGTH)


def _player(slot, name, pts, proj, played):
    return {"slot": slot, "name": name, "pts": float(pts or 0.0), "proj": float(proj or 0.0),
            "played": played, "starter": slot not in BENCH}


# Week 15 of the 2026 NFL season started Tuesday, Dec 15 (TNF was Thu, Dec 17).
WEEK_ANCHOR = (15, date(2026, 12, 15))


def nfl_week_today(today=None):
    """The real NFL week from the calendar (weeks roll over on Tuesdays, US Eastern)."""
    today = today or (datetime.now(timezone.utc) - timedelta(hours=5)).date()
    week, start = WEEK_ANCHOR
    return week + (today - start).days // 7


def _pro_schedule(league, week):
    """{pro team abbreviation: kickoff time} for an NFL week. Empty if unavailable."""
    try:
        from espn_api.football.constant import PRO_TEAM_MAP
        raw = league._get_pro_schedule(week)
        return {PRO_TEAM_MAP.get(tid): datetime.fromtimestamp(d / 1000.0) for tid, (_, d) in raw.items()}
    except Exception:
        return {}


def roster_lineups(league, week, now=None):
    """Every team's lineup and live points for one NFL week, straight from ESPN rosters.

    Works for any week, even ones ESPN's own league schedule doesn't cover
    (box scores silently fall back to an older week in that case).
    """
    from espn_api.football.player import Player

    data = league.espn_request.league_get(params={"view": ["mTeam", "mRoster"], "scoringPeriodId": week})
    owners = {getattr(t, "team_id", None): owner_name(t) for t in league.teams}
    schedule = _pro_schedule(league, week)
    out = {}
    for t in data.get("teams", []):
        name = t.get("name", "Unknown")          # same rule espn_api uses for team_name
        if name == "Unknown":
            name = "%s %s" % (t.get("location", "Unknown"), t.get("nickname", "Unknown"))
        players = []
        for entry in t.get("roster", {}).get("entries", []):
            p = Player(entry, league.year)
            wk = p.stats.get(week) or {}
            gd = schedule.get(p.proTeam)
            players.append(_player(p.lineupSlot, p.name, wk.get("points"), wk.get("projected_points"),
                                   game_fraction(gd, bool(schedule) and gd is None, now)))
        out[name] = {"owner": owners.get(t.get("id"), ""), "players": players}
    return out


def lineups_from_league(league, week, now=None):
    """{team_name: {"owner": str, "players": [player dicts, starters then bench]}}.

    Teams ESPN has a matchup for come from box scores (live, per-player points).
    Teams ESPN has no matchup for (eliminated or on bye in ESPN's own bracket)
    fall back to their current roster and lineup slots.
    """
    out = {}
    espn_week = getattr(league, "current_week", week)
    for box in (league.box_scores(week) if week <= espn_week else []):
        for team, lineup in ((box.home_team, box.home_lineup), (box.away_team, box.away_lineup)):
            if team and hasattr(team, "team_name"):
                out[team.team_name] = {
                    "owner": owner_name(team),
                    "players": [
                        _player(p.slot_position, p.name, p.points, p.projected_points,
                                game_fraction(getattr(p, "game_date", None), getattr(p, "on_bye_week", False), now))
                        for p in lineup
                    ],
                }

    missing = [t for t in league.teams if t.team_name not in out]
    if missing and hasattr(league, "espn_request"):
        try:
            fetched = roster_lineups(league, week, now)
            for t in missing:
                if t.team_name in fetched:
                    out[t.team_name] = fetched[t.team_name]
            missing = [t for t in league.teams if t.team_name not in out]
        except Exception:
            pass
    schedule = _pro_schedule(league, week) if missing and hasattr(league, "_get_pro_schedule") else {}
    for team in missing:
        players = []
        for p in team.roster:
            wk = p.stats.get(week) or {}
            gd = schedule.get(getattr(p, "proTeam", None))
            on_bye = bool(schedule) and gd is None
            players.append(_player(p.lineupSlot, p.name, wk.get("points"), wk.get("projected_points"),
                                   game_fraction(gd, on_bye, now)))
        out[team.team_name] = {"owner": owner_name(team), "players": players}

    for t in out.values():
        t["players"].sort(key=lambda p: slot_rank(p["slot"]))
    return out


def starters(team):
    return [p for p in team["players"] if p["starter"]] if team else []


def bench(team):
    return [p for p in team["players"] if not p["starter"]] if team else []


def totals(players):
    """(points, projected) for a list of player dicts."""
    return round(sum(p["pts"] for p in players), 2), round(sum(p["proj"] for p in players), 2)


def outlook(players):
    """(expected final score, variance) given points so far and remaining projection."""
    exp = var = 0.0
    for p in players:
        remaining = 1.0 - p["played"]
        exp += p["pts"] + p["proj"] * remaining
        var += (PLAYER_SD * p["proj"]) ** 2 * remaining
    return exp, var


def win_probability(pa, pb):
    """Chance team A finishes ahead of team B, from 0 to 1."""
    ea, va = outlook(pa)
    eb, vb = outlook(pb)
    sd = math.sqrt(va + vb)
    if sd < 1e-9:
        sa, sb = totals(pa)[0], totals(pb)[0]
        return 1.0 if sa > sb else 0.0 if sb > sa else 0.5
    return 0.5 * (1 + math.erf((ea - eb) / (sd * math.sqrt(2))))


def norm(name):
    """Match names loosely: curly vs straight apostrophes/quotes, case, extra spaces."""
    if name is None:
        return None
    t = str(name).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(t.split()).casefold()


def find(lineups, name):
    """Look up a team by exact name, then by loose match. None if not found."""
    if name is None:
        return None
    if name in lineups:
        return lineups[name]
    target = norm(name)
    for k, v in lineups.items():
        if norm(k) == target:
            return v
    return None


def matchup(lineups, a, b):
    """Score one custom matchup. Returns a dict the UI can render."""
    ta, tb = find(lineups, a), find(lineups, b)
    missing = [n for n, t in ((a, ta), (b, tb)) if t is None and n is not None]
    sa_list, sb_list = starters(ta), starters(tb)
    (sa, pa), (sb, pb) = totals(sa_list), totals(sb_list)
    wp = win_probability(sa_list, sb_list) if (ta and tb) else None
    return {
        "a": a, "b": b, "sa": sa, "sb": sb, "pa": pa, "pb": pb,
        "owner_a": ta["owner"] if ta else "", "owner_b": tb["owner"] if tb else "",
        "starters_a": sa_list, "starters_b": sb_list, "bench_a": bench(ta), "bench_b": bench(tb),
        "win_a": wp, "leader": a if sa > sb else b if sb > sa else None, "missing": missing,
    }


# ---- multi-week matchups and bracket progression ----------------------------

def team_over_weeks(lbw, name, weeks, current_week):
    """Combine a team across one or more weeks.

    lbw: {week: lineups} for weeks already available from ESPN.
    Weeks not available yet (future) reuse the latest lineup's projections,
    with no points and no games played, so win % accounts for them.
    """
    if name is None:
        return None
    display, display_week, owner, all_starters, by_week = None, None, "", [], {}
    for w in weeks:
        t = find(lbw.get(w, {}), name) if w in lbw else None
        if t is not None:
            display, display_week, owner = t, w, t["owner"]
            s = [dict(p, week=w) for p in starters(t)]
            all_starters += s
            by_week[w] = totals(s)[0]
    if display is None:
        return None
    for w in weeks:
        if w not in lbw:
            all_starters += [dict(p, week=w, pts=0.0, played=0.0) for p in starters(display)]
            by_week[w] = None
    return {"owner": owner, "all": all_starters, "display": display, "display_week": display_week,
            "by_week": by_week}


def status_of(players_a, players_b, weeks, current_week):
    everyone = players_a + players_b
    if everyone and max(weeks) <= current_week and all(p["played"] >= 1 for p in everyone):
        return "final"
    if any(p["played"] > 0 or p["pts"] for p in everyone):
        return "live"
    return "upcoming"


def matchup_over_weeks(lbw, a, b, weeks, current_week):
    """Score a matchup across its weeks (one week, or a two-week final)."""
    ta, tb = team_over_weeks(lbw, a, weeks, current_week), team_over_weeks(lbw, b, weeks, current_week)
    missing = [n for n, t in ((a, ta), (b, tb)) if t is None and n is not None]
    pa_all, pb_all = (ta or {}).get("all", []), (tb or {}).get("all", [])
    sa, sb = totals(pa_all)[0], totals(pb_all)[0]
    pa, pb = round(outlook(pa_all)[0], 2), round(outlook(pb_all)[0], 2)   # live projection, like ESPN
    wp = win_probability(pa_all, pb_all) if (ta and tb) else None
    status = status_of(pa_all, pb_all, weeks, current_week) if (ta and tb) else "upcoming"
    leader = a if sa > sb else b if sb > sa else None
    winner = leader if status == "final" else None
    loser = (b if winner == a else a) if winner else None
    disp_a, disp_b = (ta or {}).get("display"), (tb or {}).get("display")
    return {
        "a": a, "b": b, "sa": sa, "sb": sb, "pa": pa, "pb": pb, "weeks": list(weeks),
        "owner_a": ta["owner"] if ta else "", "owner_b": tb["owner"] if tb else "",
        "starters_a": starters(disp_a), "starters_b": starters(disp_b),
        "bench_a": bench(disp_a), "bench_b": bench(disp_b),
        "display_week": (ta or tb or {}).get("display_week"),
        "by_week_a": (ta or {}).get("by_week", {}), "by_week_b": (tb or {}).get("by_week", {}),
        "win_a": wp, "leader": leader, "status": status, "winner": winner, "loser": loser,
        "missing": missing,
    }


def evaluate_bracket(matchups, lbw, current_week):
    """Score every matchup in order, filling "W:<id>" / "L:<id>" slots from earlier results.

    Returns {id: result}. Each result also has "slot_a"/"slot_b": a team name,
    or a placeholder like "Winner of Semifinal 1" while that game isn't final.
    """
    results, labels = {}, {m["id"]: m["label"] for m in matchups}

    def resolve(ref):
        if ref is None or not isinstance(ref, str) or ref[:2] not in ("W:", "L:"):
            return ref, ref
        kind, mid = ref[0], ref[2:]
        r = results.get(mid)
        name = None if r is None else (r["winner"] if kind == "W" else r["loser"])
        if name:
            return name, name
        word = "Winner" if kind == "W" else "Loser"
        return None, f"{word} of {labels.get(mid, mid)}"

    for m in matchups:
        a, slot_a = resolve(m["a"])
        b, slot_b = resolve(m.get("b"))
        if a is not None and b is not None:
            r = matchup_over_weeks(lbw, a, b, m["weeks"], current_week)
        else:
            r = {"a": a, "b": b, "sa": None, "sb": None, "pa": None, "pb": None, "weeks": list(m["weeks"]),
                 "owner_a": "", "owner_b": "", "starters_a": [], "starters_b": [], "bench_a": [], "bench_b": [],
                 "display_week": None, "by_week_a": {}, "by_week_b": {}, "win_a": None, "leader": None,
                 "status": "pending", "winner": None, "loser": None, "missing": []}
            for name, key in ((a, "a"), (b, "b")):
                if name is not None:
                    t = team_over_weeks(lbw, name, m["weeks"], current_week)
                    if t is None:
                        r["missing"].append(name)
                    else:
                        r["owner_" + key] = t["owner"]
        r.update({"id": m["id"], "bracket": m["bracket"], "label": m["label"],
                  "slot_a": slot_a, "slot_b": slot_b, "bye": m.get("b") is None})
        results[m["id"]] = r
    return results
