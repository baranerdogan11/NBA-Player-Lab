"""The site's JSON.

The files written from the fixture league agree with each other: every box score adds up to its final, every player's
log is his box lines, the leaders' totals are the sums of the logs, and each club's ratings totals are its box scores'
and the sums of its lineup rows.
usage: python tests/test_site_data.py
"""
import json
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fixtures"))
import site_fixture  # noqa: E402
from rounding import rnd  # noqa: E402
from site_data import (HIGHS, LEAGUE_FLOOR, RT, STATS, STREAKS, check_garbage, check_highs, check_league_lineups, check_ratings, check_streaks, check_style, check_totals,  # noqa: E402
                       stat_corrections,
                       doubles, game_score, inches, streaks,
                       garbage_totals, write_calendars, write_league_lineups, write_lineups, write_ratings, write_site)

checks = {}
out = tempfile.mkdtemp()
teams, players, games, lines = site_fixture.make(random.Random(7))
write_site(out, "2026-27", "2026-27", "2026-10-26T06:00:00Z", teams, players, games, lines)


def load(name):
    return json.load(open(os.path.join(out, name)))


idx, sched, lead = load("index.json"), load("games.json")["games"], load("leaders.json")["players"]
finals = [g for g in sched if g["hs"] is not None]
checks["index lists 30 clubs with two colours"] = len(idx["teams"]) == 30 and all(len(t["colors"]) == 2 for t in idx["teams"])
checks["index carries each club's NBA team id for its logo"] = all(isinstance(t["id"], int) and t["id"] > 1610612736 for t in idx["teams"])
checks["club games played match the finals"] = all(t["gp"] == sum(t["code"] in (g["home"], g["away"]) for g in finals) for t in idx["teams"])
boxes = {g["gid"]: load(os.path.join("games", f"{g['gid']}.json")) for g in finals}
checks["every box score adds up to its final"] = all(
    sum(x["pts"] for x in b["box"][b["home"]]) == b["hs"] and sum(x["pts"] for x in b["box"][b["away"]]) == b["as"]
    and sum(p[0] for p in b["periods"]) == b["hs"] and sum(p[1] for p in b["periods"]) == b["as"] for b in boxes.values())
logs = {p["pid"]: p["log"] for t in idx["teams"] for p in load(f"{t['code']}.json")["players"]}
line = {(gid, x["pid"]): x for gid, b in boxes.items() for side in b["box"].values() for x in side}
checks["every log row is the player's box line"] = all(
    all(r[k] == line[(r["gid"], pid)][k] for k in [*STATS, "sec", "start"]) for pid, log in logs.items() for r in log)
checks["leaders' totals are the sums of the logs"] = all(
    p["gp"] == sum(r["sec"] > 0 for r in logs[p["pid"]]) and all(p[k] == sum(r[k] for r in logs[p["pid"]] if r["sec"] > 0) for k in STATS)
    for p in lead)
checks["every log row carries its Game Score"] = all(r["gs"] == game_score(r) for log in logs.values() for r in log)
checks["form totals are his season's and his last five games played"] = all(
    p["gs"] == sum(r["gs"] for r in played) and p["gs5"] == sum(r["gs"] for r in played[-5:]) and p["sec5"] == sum(r["sec"] for r in played[-5:])
    for p in lead for played in [[r for r in logs[p["pid"]] if r["sec"] > 0]])
box_of = {(gid, x["pid"]): side for b in boxes.values() for side in b["box"].values() for x in side for gid in [b["gid"]]}
checks["usage totals are his clubs' totals over his games"] = all(
    p[f"tm_{k}"] == sum(sum(y[k] for y in box_of[(r["gid"], p["pid"])]) for r in logs[p["pid"]] if r["sec"] > 0)
    for p in lead for k in ("fga", "fta", "tov", "sec"))
src = {p["pid"]: p for p in players}
checks["RAPM is written once rounded, null without one"] = all(
    (p["rapm"], p["orapm"], p["drapm"]) == ((rnd(src[p["pid"]]["o_rapm"] + src[p["pid"]]["d_rapm"]), rnd(src[p["pid"]]["o_rapm"]), rnd(src[p["pid"]]["d_rapm"]))
                                            if "o_rapm" in src[p["pid"]] else (None, None, None)) for p in lead) and any(p["rapm"] is None for p in lead)

units = site_fixture.stints(games, lines)
write_lineups(out, teams, units)
write_ratings(out, teams, site_fixture.team_lines(games, lines))
rt = {c["code"]: c for c in load("ratings.json")["teams"]}
side_tot = lambda gid, code: {k: sum(x[k] for x in boxes[gid]["box"][code]) for k in RT}  # noqa: E731
checks["ratings totals are each club's box scores and its opponents'"] = len(rt) == 30 and all(
    c["gp"] == t["gp"] and c["sec"] == 14400 * t["gp"]
    and all(c["for"][k] == sum(side_tot(g, t["code"])[k] for g, b in boxes.items() if t["code"] in (b["home"], b["away"])) for k in RT)
    and all(c["against"][k] == sum(side_tot(g, b["away"] if b["home"] == t["code"] else b["home"])[k] for g, b in boxes.items()
                                   if t["code"] in (b["home"], b["away"])) for k in RT)
    for t in idx["teams"] for c in [rt[t["code"]]])


def gate(*held):
    try:
        check_ratings(out, *held)
        return True
    except ValueError:
        return False


checks["the ratings gate passes when the lineups add up to the box scores"] = gate()
# a post-game stat correction: the box score credits a missed shot and an offensive rebound the play-by-play never got
pbp_stints = [{**u, "game": u["gid"]} for u in units]
fixed = json.loads(json.dumps(site_fixture.team_lines(games, lines)))
fixed[0]["fga"] += 1
fixed[0]["oreb"] += 1
write_ratings(out, teams, fixed)
checks["the ratings gate fails on a box score the lineups do not add up to"] = not gate(fixed)
corr = stat_corrections(fixed, pbp_stints)
checks["a box-score-only stat correction is found per game and club"] = corr == {(fixed[0]["gid"], fixed[0]["team"]): {"fga": 1, "oreb": 1}}
checks["the ratings gate passes once the stat correction is taken off"] = gate(fixed, (), corr)
fixed[0]["fga"] += 5
try:
    stat_corrections(fixed, pbp_stints)
    checks["a difference too big for a stat correction raises"] = False
except ValueError:
    checks["a difference too big for a stat correction raises"] = True
write_ratings(out, teams, site_fixture.team_lines(games, lines))


def garbage_gate():
    try:
        check_garbage(out, teams)
        return True
    except ValueError:
        return False


gt_files = {t["code"]: load(f"lineups/{t['code']}.json") for t in idx["teams"]}
blowouts = {g["gid"] for g in games if g["final"] and site_fixture.garbage(g)}
checks["garbage time rows cover the blowouts' late fourth quarters and nothing else"] = blowouts and all(
    {f["games"][r[0]] for r in f["gt"]} == {g for g in blowouts if g in f["games"]} and all(r[2] == 3600 for r in f["gt"]) for f in gt_files.values())
checks["ratings carry each club's garbage time, summed from its gt rows"] = all(rt[c]["gt"] == garbage_totals(out, c) for c in rt) and any(rt[c]["gt"]["ds"] for c in rt)
checks["the garbage time gate passes on the written files"] = garbage_gate()
code = next(c for c, f in gt_files.items() if f["gt"])
bad = json.loads(json.dumps(gt_files[code]))
whole = next(r for r in bad["rows"] if r[:2] == bad["gt"][0][:2])
bad["gt"][0][3] = whole[3] + 1   # more garbage-time points than the five scored in the game
json.dump(bad, open(os.path.join(out, "lineups", f"{code}.json"), "w"))
checks["the garbage time gate fails on garbage time beyond its lineup row"] = not garbage_gate()
bad = json.loads(json.dumps(gt_files[code]))
bad["gt"][0][2] -= 1             # a tenth of a second the opponents' garbage time does not have
bad["rows"][[r[:2] for r in bad["rows"]].index(bad["gt"][0][:2])][2] -= 1
json.dump(bad, open(os.path.join(out, "lineups", f"{code}.json"), "w"))
checks["the garbage time gate fails when a game's two sides disagree"] = not garbage_gate()
write_lineups(out, teams, units)
_g = load("ratings.json")
_g["teams"][0]["gt"]["for"]["pts"] += 1
json.dump(_g, open(os.path.join(out, "ratings.json"), "w"))
checks["the garbage time gate fails when ratings.json's gt is not the gt rows'"] = not garbage_gate()
write_ratings(out, teams, site_fixture.team_lines(games, lines))


def style_gate():
    try:
        check_style(out)
        return True
    except ValueError:
        return False


tall = {p["pid"]: inches(p["height"]) for p in players}
checks["heights read as inches in either spelling, unknown as None"] = inches("6'8\"") == inches("6-8") == 80 and inches(None) is None and inches("") is None
checks["a club's style is its players' seconds, bench seconds and height times seconds over its finals"] = all(
    c["style"] == {"psec": sum(x["sec"] for g, b in boxes.items() for x in b["box"].get(t["code"], [])),
                   "bench": sum(x["sec"] for g, b in boxes.items() for x in b["box"].get(t["code"], []) if not x["start"]),
                   "hin": sum(tall[x["pid"]] * x["sec"] for g, b in boxes.items() for x in b["box"].get(t["code"], [])),
                   "hsec": sum(x["sec"] for g, b in boxes.items() for x in b["box"].get(t["code"], []))}
    for t in idx["teams"] for c in [rt[t["code"]]])
checks["the style gate passes on the written ratings"] = style_gate()
_rt = load("ratings.json")
_rt["teams"][0]["for"]["ast"] += 1   # a team box assist no player has
with open(os.path.join(out, "ratings.json"), "w") as f:
    json.dump(_rt, f)
checks["the style gate fails when the team box and the players' lines disagree"] = not style_gate()
_rt["teams"][0]["for"]["ast"] -= 1
_rt["teams"][0]["style"]["bench"] += 60
with open(os.path.join(out, "ratings.json"), "w") as f:
    json.dump(_rt, f)
checks["the style gate fails when a club's bench minutes are not its box lines'"] = not style_gate()
write_ratings(out, teams, site_fixture.team_lines(games, lines))
gone = units[0]["gid"]
write_lineups(out, teams, [u for u in units if u["gid"] != gone])
checks["a game quarantined out of the lineups is taken off the box totals it is checked against"] = (
    gate(site_fixture.team_lines(games, lines), {gone}) and not gate())
units[0]["tov"] += 1   # a turnover the box score does not have
write_lineups(out, teams, units)
checks["the ratings gate fails when a club's lineups do not"] = not gate()
write_lineups(out, teams, units)
write_league_lineups(out, teams)
lg, clubs = load("lineups/league.json"), {t["code"]: load(f"lineups/{t['code']}.json") for t in idx["teams"]}
mid = sorted(len(c["games"]) for c in clubs.values())[14]
checks["the league units' floor rises with the middle club's games played, up to its cap"] = (
    lg["games"] == mid and lg["floor"] == {str(n): min(per * mid, cap) for n, (per, cap) in LEAGUE_FLOOR.items()})
checks["the league board has fives and pairs, every one at or above its floor"] = lg["fives"] and lg["pairs"] and all(
    r[3] >= 600 * lg["floor"][n] and len(r[1]) == int(n) for key, n in (("fives", "5"), ("pairs", "2")) for r in lg[key])
five_tot = {(r[0], tuple(r[1])): r[3:] for r in lg["fives"]}
checks["a league five is its club's rows for that five, summed"] = all(
    v == [sum(r[2 + j] for r in clubs[c]["rows"] if clubs[c]["fives"][r[1]] == list(k)) for j in range(len(v))] for (c, k), v in five_tot.items())
checks["a pair has at least the minutes of every listed five it is in"] = all(
    p[3] >= f[3] for p in lg["pairs"] for f in lg["fives"] if f[0] == p[0] and set(p[1]) <= set(f[1]))


def league_gate():
    try:
        check_league_lineups(out, teams)
        return True
    except ValueError:
        return False


checks["the league lineups gate passes on the club files"] = league_gate()
bad = json.loads(json.dumps(lg))
bad["pairs"][0][4] += 1   # a point the club rows do not have
json.dump(bad, open(os.path.join(out, "lineups", "league.json"), "w"))
checks["the league lineups gate fails on a unit that is not its club's rows"] = not league_gate()
bad = json.loads(json.dumps(lg))
bad["fives"].pop()        # a five over the floor left off
json.dump(bad, open(os.path.join(out, "lineups", "league.json"), "w"))
checks["the league lineups gate fails when a unit over the floor is left off"] = not league_gate()
bad = json.loads(json.dumps(lg))
bad["floor"]["5"] += 1    # a floor that does not follow the games played
json.dump(bad, open(os.path.join(out, "lineups", "league.json"), "w"))
checks["the league lineups gate fails on a floor that does not follow the games played"] = not league_gate()
night, last = load("night.json"), finals[-1]["date"]
best = sorted(((game_score(x), x["name"], x["pid"], b["gid"]) for b in boxes.values() if b["date"] == last
               for side in b["box"].values() for x in side if x["sec"] > 0), key=lambda r: (-r[0], r[1], r[2]))[:5]
checks["the night's best are the latest night's top five Game Scores, from its box scores"] = (
    night["date"] == last and [(r["gs"], r["name"], r["pid"], r["gid"]) for r in night["rows"]] == best)
highs, order = load("highs.json")["stats"], {g["gid"]: i for i, g in enumerate(finals)}
club = {p["pid"]: p["team"] for p in players}
every = [{**x, "gid": b["gid"], "team": c, "gs": game_score(x)} for b in boxes.values() for c, side in b["box"].items() for x in side if x["sec"] > 0]
checks["the season highs are each stat's ten best box-score lines, best first, then the earlier game"] = all(
    [(r["v"], r["gid"], r["pid"], r["team"], r["club"]) for r in highs[k]]
    == [(x[k], x["gid"], x["pid"], x["team"], club[x["pid"]]) for x in sorted((x for x in every if x[k] > 0),
                                                                         key=lambda x: (-x[k], order[x["gid"]], x["gid"], x["name"], x["pid"]))[:10]]
    for k in HIGHS)


def highs_gate():
    try:
        check_highs(out, list(boxes))
        return True
    except ValueError:
        return False


checks["the season highs gate passes on the box scores"] = highs_gate()
hs = load("highs.json")
hs["stats"]["pts"][0]["v"] += 1   # a line the box score does not have
json.dump(hs, open(os.path.join(out, "highs.json"), "w"))
checks["the season highs gate fails on a line the box score does not have"] = not highs_gate()
hs["stats"]["pts"][0]["v"] -= 1
hs["stats"]["reb"].pop(0)        # a better line left off the board
json.dump(hs, open(os.path.join(out, "highs.json"), "w"))
checks["the season highs gate fails when a better line is left off"] = not highs_gate()
def run_of(rows, test):
    """The active run and the longest, counted from scratch the long way: lengths of the blocks of passing games."""
    blocks = "".join("1" if test(r) else "0" for r in rows).split("0")
    return [len(blocks[-1]), max(len(b) for b in blocks)]


played_of = {p["pid"]: [r for r in logs[p["pid"]] if r["sec"] > 0] for p in lead}
cnt = lambda r, n: sum(r[k] >= 10 for k in ("pts", "reb", "ast", "stl", "blk")) >= n  # noqa: E731
checks["double- and triple-double counts are his games with ten in two and three of PTS, REB, AST, STL, BLK"] = all(
    p["dd"] == sum(cnt(r, 2) for r in played_of[p["pid"]]) and p["td"] == sum(cnt(r, 3) for r in played_of[p["pid"]]) for p in lead)
checks["the fixture has double-doubles and a triple-double"] = sum(p["dd"] for p in lead) > 0 and sum(p["td"] for p in lead) > 0
checks["every streak is his active run and season's longest over his games played (a game he sat out is skipped)"] = all(
    p["run"] == {k: run_of(played_of[p["pid"]], t) for k, t in STREAKS.items()} for p in lead)
checks["the fixture has active streaks of several games"] = all(max(p["run"][k][0] for p in lead) >= 3 for k in STREAKS)
hot = {"pts": 25, "reb": 0, "ast": 0, "stl": 0, "blk": 0, "fg3m": 0}
checks["a game played under the mark ends a run"] = (
    streaks([hot, hot])["run"]["p20"] == [2, 2] and streaks([hot, {**hot, "pts": 19}, hot])["run"]["p20"] == [1, 1])
checks["a triple-double is a double-double too"] = streaks([{**hot, "reb": 10, "ast": 12}]) == {
    "dd": 1, "td": 1, "run": {"p20": [1, 1], "p10": [1, 1], "dd": [1, 1], "t3": [0, 0]}} and doubles({**hot, "stl": 10}) == 2


def streaks_gate():
    try:
        check_streaks(out)
        return True
    except ValueError:
        return False


checks["the streaks gate passes on the box scores"] = streaks_gate()
ld = load("leaders.json")
keep = json.dumps(ld)
ld["players"][0]["dd"] += 1   # a double-double the box scores do not have
json.dump(ld, open(os.path.join(out, "leaders.json"), "w"))
checks["the streaks gate fails on a double-double count the box scores do not have"] = not streaks_gate()
ld = json.loads(keep)
top = max(ld["players"], key=lambda p: p["run"]["p20"][0])
top["run"]["p20"][0] += 1     # a run one game longer than the box scores
json.dump(ld, open(os.path.join(out, "leaders.json"), "w"))
checks["the streaks gate fails on a run the box scores do not have"] = not streaks_gate()
open(os.path.join(out, "leaders.json"), "w").write(keep)


def totals_gate():
    try:
        check_totals(out)
        return True
    except ValueError:
        return False


checks["every log line and leaders row carries fouls drawn, offensive and technical fouls"] = all(
    all(k in r for k in ("fd", "pf_off", "tech")) for log in logs.values() for r in log) and all(all(k in p for k in ("fd", "pf_off", "tech")) for p in lead)
checks["the fixture has fouls drawn, offensive fouls and technicals"] = all(sum(p[k] for p in lead) > 0 for k in ("fd", "pf_off", "tech"))
checks["the totals gate passes on the box scores"] = totals_gate()
ld = json.loads(keep)
max(ld["players"], key=lambda p: p["fd"])["fd"] += 1   # a foul drawn the box scores do not have
json.dump(ld, open(os.path.join(out, "leaders.json"), "w"))
checks["the totals gate fails on fouls drawn the box scores do not have"] = not totals_gate()
open(os.path.join(out, "leaders.json"), "w").write(keep)
g0 = finals[0]["gid"]
gfile = os.path.join(out, "games", f"{g0}.json")
gkeep = open(gfile).read()
gb = json.loads(gkeep)
x = next(x for side in gb["box"].values() for x in side if x["sec"] > 0)
x["pf_off"] = x["pf"] + 1   # more offensive fouls than personal fouls
json.dump(gb, open(gfile, "w"))
checks["the totals gate fails on a line with more offensive fouls than fouls"] = not totals_gate()
open(gfile, "w").write(gkeep)

checks["Game Score is Hollinger's, in tenths"] = game_score(
    {"pts": 30, "fgm": 11, "fga": 20, "fta": 8, "ftm": 6, "oreb": 2, "dreb": 8, "stl": 2, "ast": 7, "blk": 1, "pf": 3, "tov": 4}) == 258


def calendar(code):
    """cal/<CODE>.ics unfolded into its events, each a dict of its properties; None unless every line ends in CRLF and
    is at most 75 octets."""
    raw = open(os.path.join(out, "cal", f"{code}.ics"), "rb").read()
    if not raw.endswith(b"\r\n") or any(len(x) > 75 or x.endswith(b"\r") or b"\n" in x for x in raw.split(b"\r\n")):
        return None
    lines = raw.decode().replace("\r\n ", "").split("\r\n")[:-1]
    if lines[0] != "BEGIN:VCALENDAR" or lines[-1] != "END:VCALENDAR":
        return None
    evs = []
    for x in lines:
        k, _, v = x.partition(":")
        if x == "BEGIN:VEVENT":
            evs.append({})
        elif evs and x != "END:VEVENT":
            evs[-1][k] = v
    return evs


cals = {t["code"]: calendar(t["code"]) for t in idx["teams"]}
checks["every club's calendar is well-formed iCalendar (CRLF, folded at 75 octets)"] = all(c is not None for c in cals.values())
checks["each calendar has one event per game of that club, in the schedule's order, UID by gid"] = all(
    [e["UID"] for e in cals[c]] == [f"{g['gid']}@nba-player-lab" for g in sched if c in (g["home"], g["away"])] for c in cals)
team_name = {t["code"]: t["name"] for t in idx["teams"]}
by_uid = {f"{g['gid']}@nba-player-lab": g for g in sched}
checks["each event starts at the game's tip-off in UTC and is titled away @ home"] = all(
    e["DTSTART"] == by_uid[e["UID"]]["time"].replace("-", "").replace(":", "") and e["DTSTART"].endswith("Z")
    and e["SUMMARY"] == f"{team_name[by_uid[e['UID']]['away']]} @ {team_name[by_uid[e['UID']]['home']]}" for c in cals for e in cals[c])
checks["a final's event carries its score and every event links its game page"] = all(
    e["URL"].endswith(f"?l#game/{by_uid[e['UID']]['gid']}")
    and (by_uid[e["UID"]]["hs"] is None or f"{by_uid[e['UID']]['as']}\\, " in e["DESCRIPTION"] and e["DESCRIPTION"].startswith("Final: "))
    for c in cals for e in cals[c])

tbd = tempfile.mkdtemp()   # a knockout game with one club decided: its calendar names the other side TBD
write_calendars(tbd, teams[:1], [{"gid": "0062600001", "time": "2026-12-09T00:30:00Z", "home": teams[0]["code"], "away": None, "final": False}])
checks["a game whose other club is not decided yet is in the calendar as TBD @ club"] = (
    f"SUMMARY:TBD @ {teams[0]['name']}" in open(os.path.join(tbd, "cal", f"{teams[0]['code']}.ics")).read().replace("\r\n ", ""))

# the NBA Cup final: a fixture game moved to game type 006 after the last final, written as write_site()'s cup
src = finals[-1]
cg = {**next(g for g in games if g["gid"] == src["gid"]), "gid": "0062600001", "time": "2099-12-12T01:00:00Z", "date": "2099-12-11"}
cg.pop("rotation", None)
cl = [{**r, "gid": cg["gid"]} for r in lines if r["gid"] == src["gid"]]
base_out, cup_out = tempfile.mkdtemp(), tempfile.mkdtemp()   # the same league with and without it
write_site(base_out, "2026-27", "2026-27", "2026-10-26T06:00:00Z", teams, players, games, lines)
write_site(cup_out, "2026-27", "2026-27", "2026-10-26T06:00:00Z", teams, players, games, lines, ([cg], cl))


def cup_load(name, d=cup_out):
    return json.load(open(os.path.join(d, name)))


checks["the Cup final is listed under games.json cup, the schedule untouched"] = (
    cup_load("games.json")["games"] == cup_load("games.json", base_out)["games"]
    and [g["gid"] for g in cup_load("games.json")["cup"]] == [cg["gid"]] and "cup" not in cup_load("games.json", base_out))
cbox = cup_load(os.path.join("games", f"{cg['gid']}.json"))
checks["the Cup final has its game page, marked cup, its box score the game's"] = (
    cbox["cup"] is True and cbox["box"] == cup_load(os.path.join("games", f"{src['gid']}.json"), base_out)["box"] and cbox["hs"] == src["hs"])
checks["the Cup final counts for no record, log or total"] = all(
    cup_load(f) == cup_load(f, base_out) for f in ("index.json", "leaders.json", "night.json", "highs.json", *(f"{t['code']}.json" for t in teams)))
ccal = open(os.path.join(cup_out, "cal", f"{cg['home']}.ics")).read().replace("\r\n ", "")
checks["the Cup final is in both clubs' calendars, titled as the Cup final"] = all(
    f"SUMMARY:NBA Cup final: {team_name[cg['away']]} @ {team_name[cg['home']]}" in open(os.path.join(cup_out, "cal", f"{c}.ics")).read().replace("\r\n ", "")
    for c in (cg["home"], cg["away"])) and ccal.count("BEGIN:VEVENT") == open(os.path.join(base_out, "cal", f"{cg['home']}.ics")).read().count("BEGIN:VEVENT") + 1

for name, passed in checks.items():
    print(("PASS " if passed else "FAIL ") + name)
sys.exit(0 if all(checks.values()) else 1)
