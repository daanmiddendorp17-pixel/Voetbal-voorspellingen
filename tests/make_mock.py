"""Maakt nepdata in het formaat van football-data.org en The Odds API, om te testen."""
import json
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

random.seed(7)
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "testdata")
OUT.mkdir(exist_ok=True)
NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)

LEAGUES = {
    "PL": ("soccer_epl", ["Arsenal FC", "Manchester City FC", "Brighton & Hove Albion FC", "Liverpool FC",
                          "Leeds United FC", "Brentford FC", "Newcastle United FC", "Hull City AFC",
                          "Chelsea FC", "AFC Bournemouth", "Aston Villa FC", "Tottenham Hotspur FC",
                          "Nottingham Forest FC", "Everton FC", "Coventry City FC", "Sunderland AFC",
                          "Fulham FC", "Crystal Palace FC", "Ipswich Town FC", "Manchester United FC"]),
    "DED": ("soccer_netherlands_eredivisie", ["PSV", "AFC Ajax", "Feyenoord Rotterdam", "AZ",
                                              "FC Twente '65", "FC Utrecht", "SC Heerenveen", "NEC",
                                              "Go Ahead Eagles", "Sparta Rotterdam", "FC Groningen",
                                              "PEC Zwolle", "Fortuna Sittard", "Heracles Almelo",
                                              "NAC Breda", "Excelsior", "Telstar", "FC Volendam"]),
}
ODDS_NAMES = {"Arsenal FC": "Arsenal", "Manchester City FC": "Manchester City",
              "Brighton & Hove Albion FC": "Brighton and Hove Albion", "Liverpool FC": "Liverpool",
              "AFC Bournemouth": "Bournemouth", "Tottenham Hotspur FC": "Tottenham Hotspur",
              "Manchester United FC": "Manchester United", "Nottingham Forest FC": "Nottingham Forest",
              "PSV": "PSV Eindhoven", "AFC Ajax": "Ajax", "Feyenoord Rotterdam": "Feyenoord",
              "AZ": "AZ Alkmaar", "FC Twente '65": "FC Twente"}


def pois(l):
    L, k, p = math.exp(-l), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


def team(i, name):
    return {"id": i, "name": name, "shortName": name.replace(" FC", "").replace("AFC ", ""), "tla": name[:3].upper()}


truth = {}
mid = 1000
for code, (sport, teams) in LEAGUES.items():
    strength = {t: (math.exp(random.gauss(0, 0.3)), math.exp(random.gauss(0, 0.25))) for t in teams}
    truth[code] = strength
    fixtures = [(h, a) for h in teams for a in teams if h != a]
    random.shuffle(fixtures)
    start = datetime(2026, 8, 15, 14, tzinfo=timezone.utc)
    matches, events = [], []
    per_round = len(teams) // 2
    for n, (h, a) in enumerate(fixtures):
        date = start + timedelta(days=7 * (n // per_round), hours=(n % 3) * 2)
        mid += 1
        m = {"id": mid, "utcDate": date.isoformat().replace("+00:00", "Z"), "matchday": n // per_round + 1,
             "stage": "REGULAR_SEASON", "season": {"startDate": "2026-08-15"},
             "homeTeam": team(teams.index(h), h), "awayTeam": team(teams.index(a), a)}
        lh = 1.35 * strength[h][0] * strength[a][1] * 1.15
        la = 1.35 * strength[a][0] * strength[h][1] / 1.15
        if date < NOW - timedelta(hours=3):
            m["status"] = "FINISHED"
            m["score"] = {"fullTime": {"home": pois(lh), "away": pois(la)}}
        else:
            m["status"] = "TIMED"
            m["score"] = {"fullTime": {"home": None, "away": None}}
            if date < NOW + timedelta(hours=48):
                hn, an = ODDS_NAMES.get(h, h), ODDS_NAMES.get(a, a)
                events.append({"id": f"ev{mid}", "sport_key": sport, "commence_time": m["utcDate"],
                               "home_team": hn, "away_team": an, "bookmakers": [
                                   {"key": "b1", "markets": [
                                       {"key": "h2h", "outcomes": [{"name": hn, "price": 2.1}, {"name": "Draw", "price": 3.4},
                                                                   {"name": an, "price": 3.6}]},
                                       {"key": "totals", "outcomes": [{"name": "Over", "price": 1.85, "point": 2.5},
                                                                      {"name": "Under", "price": 1.95, "point": 2.5}]}]}]})
        matches.append(m)
    (OUT / f"fd_{code}.json").write_text(json.dumps({"matches": matches}))
    (OUT / f"odds_{sport}.json").write_text(json.dumps(events))
(OUT / "truth.json").write_text(json.dumps(truth))
print("ok", NOW.isoformat())
