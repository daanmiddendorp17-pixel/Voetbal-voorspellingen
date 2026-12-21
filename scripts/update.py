"""Haalt wedstrijden en noteringen op, berekent voorspellingen en schrijft JSON.

Draait elke ochtend via GitHub Actions. Lokaal testen zonder internet:
    MOCK_DIR=testdata python scripts/update.py
"""
import json
import os
import sys
import time
import unicodedata
import difflib
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import config  # noqa: E402
import model  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data"
MOCK = os.environ.get("MOCK_DIR")
FD_TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN", "")
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")
NOW = datetime.fromisoformat(os.environ["FAKE_NOW"]) if os.environ.get("FAKE_NOW") else datetime.now(timezone.utc)


def log(*a):
    print(*a, flush=True)


# ---------- ophalen ----------

def get_json(url, headers=None, params=None):
    import requests
    r = requests.get(url, headers=headers or {}, params=params or {}, timeout=30)
    r.raise_for_status()
    return r.json(), r.headers


def fd_matches(code, season=None):
    if MOCK:
        f = ROOT / MOCK / f"fd_{code}{'_' + str(season) if season else ''}.json"
        ms = json.loads(f.read_text())["matches"] if f.exists() else []
        for m in ms:  # testdata: alles na 'nu' is nog niet gespeeld
            if parse_date(m["utcDate"]) > NOW:
                m["status"] = "TIMED"
        return ms
    params = {"season": season} if season else {}
    data, _ = get_json(f"https://api.football-data.org/v4/competitions/{code}/matches",
                       headers={"X-Auth-Token": FD_TOKEN}, params=params)
    time.sleep(config.FD_SLEEP)
    return data.get("matches", [])


def fd_standings(code):
    """Officiële stand: {teamnaam: {pos, pts, played}}. Leeg bij fout."""
    if MOCK:
        return {}
    data, _ = get_json(f"https://api.football-data.org/v4/competitions/{code}/standings",
                       headers={"X-Auth-Token": FD_TOKEN})
    time.sleep(config.FD_SLEEP)
    out = {}
    for st in data.get("standings", []):
        if st.get("type") != "TOTAL":
            continue
        for row in st.get("table", []):
            out[row["team"]["name"]] = {"pos": row["position"], "pts": row["points"],
                                        "played": row["playedGames"]}
    return out


def fd_h2h(match_id):
    """Laatste onderlinge duels (alle competities) via football-data.org."""
    if MOCK:
        return []
    data, _ = get_json(f"https://api.football-data.org/v4/matches/{match_id}/head2head",
                       headers={"X-Auth-Token": FD_TOKEN}, params={"limit": config.H2H_LIMIT})
    time.sleep(config.FD_SLEEP)
    out = []
    for m in data.get("matches", []):
        hg, ag = goals(m)
        if m.get("status") != "FINISHED" or hg is None:
            continue
        out.append({"date": m["utcDate"][:10], "comp": (m.get("competition") or {}).get("name", ""),
                    "home": m["homeTeam"].get("shortName") or m["homeTeam"]["name"],
                    "away": m["awayTeam"].get("shortName") or m["awayTeam"]["name"],
                    "hid": m["homeTeam"].get("id"), "s": [hg, ag]})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def local_h2h(ms, h, a):
    """Reserve: onderlinge duels uit de wedstrijden die we al hebben."""
    out = []
    for m in ms:
        hg, ag = goals(m)
        names = {m["homeTeam"]["name"], m["awayTeam"]["name"]}
        if m["status"] == "FINISHED" and hg is not None and names == {h, a}:
            out.append({"date": m["utcDate"][:10], "comp": "",
                        "home": m["homeTeam"].get("shortName") or m["homeTeam"]["name"],
                        "away": m["awayTeam"].get("shortName") or m["awayTeam"]["name"],
                        "hid": m["homeTeam"].get("id"), "s": [hg, ag]})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def own_table(ms):
    """Stand zelf uitrekenen uit de uitslagen (reserve als de officiële stand ontbreekt)."""
    t = {}
    for m in ms:
        hg, ag = goals(m)
        if m["status"] != "FINISHED" or hg is None:
            continue
        for name, f, a in ((m["homeTeam"]["name"], hg, ag), (m["awayTeam"]["name"], ag, hg)):
            r = t.setdefault(name, {"pts": 0, "played": 0, "gd": 0, "gf": 0})
            r["played"] += 1
            r["gf"] += f
            r["gd"] += f - a
            r["pts"] += 3 if f > a else 1 if f == a else 0
    order = sorted(t, key=lambda n: (-t[n]["pts"], -t[n]["gd"], -t[n]["gf"]))
    return {n: {"pos": i + 1, "pts": t[n]["pts"], "played": t[n]["played"]} for i, n in enumerate(order)}


def form(ms, team, n=5):
    """Laatste n uitslagen van een team in deze competitie, oudste eerst."""
    done = []
    for m in ms:
        hg, ag = goals(m)
        if m["status"] != "FINISHED" or hg is None:
            continue
        if m["homeTeam"]["name"] == team:
            f, a, opp, ha = hg, ag, m["awayTeam"].get("shortName") or m["awayTeam"]["name"], "T"
        elif m["awayTeam"]["name"] == team:
            f, a, opp, ha = ag, hg, m["homeTeam"].get("shortName") or m["homeTeam"]["name"], "U"
        else:
            continue
        done.append((m["utcDate"], {"r": "W" if f > a else "G" if f == a else "V",
                                    "s": f"{f}-{a}", "opp": opp, "ha": ha}))
    done.sort(key=lambda x: x[0])
    return [d for _, d in done[-n:]]


def odds_for(sport_key):
    """Geeft (events, credits_over)."""
    if MOCK:
        f = ROOT / MOCK / f"odds_{sport_key}.json"
        return (json.loads(f.read_text()) if f.exists() else []), 400
    data, headers = get_json(f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
                             params={"apiKey": ODDS_KEY, "regions": config.ODDS_REGIONS,
                                     "markets": config.ODDS_MARKETS, "oddsFormat": "decimal"})
    left = int(headers.get("x-requests-remaining", "0") or 0)
    return data, left


# ---------- hulpjes ----------

def parse_date(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def goals(m):
    sc = m.get("score") or {}
    part = sc.get("regularTime") or sc.get("fullTime") or {}
    return part.get("home"), part.get("away")


def norm(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    for w in (" fc", "fc ", " cf", "cf ", " afc", "afc ", " sc", "ac ", "as ", "ssc ", "1. ", " 1899",
              " calcio", "ogc ", " hsc", "rc ", "sv ", "vfl ", "vfb ", "tsg ", "rcd ", "ud ", "ca ",
              " de futbol", " balompie", " hotspur", " & hove albion"):
        s = s.replace(w, " ")
    return " ".join(s.replace(".", " ").replace("-", " ").split())


def same_team(a, b):
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na == nb or na in nb or nb in na:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


# ---------- noteringen omzetten naar kansen ----------

def market_probs(event):
    """Gemiddelde kans over alle bookmakers, met de marge eruit gehaald."""
    h2h, ou = [], []
    for bm in event.get("bookmakers", []):
        for mk in bm.get("markets", []):
            outs = mk.get("outcomes", [])
            if mk["key"] == "h2h" and len(outs) == 3:
                d = {}
                for o in outs:
                    if o["name"] == "Draw":
                        d["draw"] = 1 / o["price"]
                    elif o["name"] == event["home_team"]:
                        d["home"] = 1 / o["price"]
                    elif o["name"] == event["away_team"]:
                        d["away"] = 1 / o["price"]
                if len(d) == 3:
                    s = sum(d.values())
                    h2h.append({k: v / s for k, v in d.items()})
            if mk["key"] == "totals":
                ov = [o for o in outs if o.get("point") == 2.5]
                if len(ov) == 2:
                    o_ = next((1 / o["price"] for o in ov if o["name"] == "Over"), None)
                    u_ = next((1 / o["price"] for o in ov if o["name"] == "Under"), None)
                    if o_ and u_:
                        ou.append(o_ / (o_ + u_))
    out = {}
    if h2h:
        for k in ("home", "draw", "away"):
            out[k] = round(sum(x[k] for x in h2h) / len(h2h), 4)
        out["books"] = len(h2h)
    if ou:
        out["over25"] = round(sum(ou) / len(ou), 4)
    return out or None


def match_event(fx, events):
    best, score = None, 0.0
    for ev in events:
        if abs((parse_date(ev["commence_time"]) - parse_date(fx["utcDate"])).total_seconds()) > 36 * 3600:
            continue
        s = min(same_team(fx["homeTeam"]["name"], ev["home_team"]),
                same_team(fx["awayTeam"]["name"], ev["away_team"]))
        if s > score:
            best, score = ev, s
    return best if score >= 0.6 else None


# ---------- hoofdprogramma ----------

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    old_pred = read_json(OUT / "predictions.json", {})
    old_odds = {m["id"]: m.get("market") for m in old_pred.get("matches", []) if m.get("market")}
    history = read_json(OUT / "history.json", {})
    credits_left = old_pred.get("odds_credits_left")
    h2h_cache = read_json(OUT / "h2h.json", {})
    h2h_new = 0
    if old_pred.get("updated", "")[:7] != NOW.isoformat()[:7]:
        credits_left = None  # nieuwe maand: credits zijn weer aangevuld

    out_matches, comps = [], []
    horizon = NOW + timedelta(days=config.DAYS_AHEAD)

    for code, (cname, sport_key) in config.COMPETITIONS.items():
        log(f"== {cname}")
        try:
            ms = fd_matches(code)
        except Exception as e:
            log("  fout bij ophalen:", e)
            continue
        played = []
        season_start = None
        for m in ms:
            hg, ag = goals(m)
            if m["status"] == "FINISHED" and hg is not None:
                played.append({"home": m["homeTeam"]["name"], "away": m["awayTeam"]["name"],
                               "hg": hg, "ag": ag, "date": parse_date(m["utcDate"])})
            if season_start is None and m.get("season", {}).get("startDate"):
                season_start = m["season"]["startDate"]
        current_teams = {m["homeTeam"]["name"] for m in ms} | {m["awayTeam"]["name"] for m in ms}
        all_ms = list(ms)

        if config.USE_LAST_SEASON and season_start:
            try:
                last = fd_matches(code, int(season_start[:4]) - 1)
                all_ms += last
                for m in last:
                    hg, ag = goals(m)
                    if m["status"] == "FINISHED" and hg is not None:
                        played.append({"home": m["homeTeam"]["name"], "away": m["awayTeam"]["name"],
                                       "hg": hg, "ag": ag, "date": parse_date(m["utcDate"])})
            except Exception as e:
                log("  vorig seizoen niet beschikbaar:", e)

        mdl = model.fit(played, NOW, config.HALF_LIFE_DAYS, config.PRIOR_GAMES)
        if not mdl:
            log("  geen gespeelde wedstrijden")
            continue
        comps.append({"code": code, "name": cname, "played": len(played),
                      "avg_goals": round(mdl["league_goals"], 2)})

        try:
            table = fd_standings(code)
        except Exception as e:
            log("  stand niet beschikbaar:", e)
            table = {}
        if not table:
            table = own_table(ms)

        upcoming = [m for m in ms if m["status"] in ("SCHEDULED", "TIMED")
                    and NOW <= parse_date(m["utcDate"]) <= horizon
                    and m["homeTeam"].get("name") and m["awayTeam"].get("name")]

        # noteringen alleen als er binnen 48 uur gespeeld wordt en er credits zijn
        events = None
        soon = [m for m in upcoming if parse_date(m["utcDate"]) <= NOW + timedelta(hours=config.ODDS_HOURS_AHEAD)]
        if soon and (ODDS_KEY or MOCK) and (credits_left is None or credits_left > config.ODDS_RESERVE):
            try:
                events, credits_left = odds_for(sport_key)
                log(f"  noteringen opgehaald, credits over: {credits_left}")
            except Exception as e:
                log("  noteringen mislukt:", e)

        for m in upcoming:
            h, a = m["homeTeam"]["name"], m["awayTeam"]["name"]
            lh, la = model.expected_goals(mdl, h, a)
            p = model.probabilities(lh, la)
            market = None
            if events:
                ev = match_event(m, events)
                market = market_probs(ev) if ev else None
            if not market:
                market = old_odds.get(m["id"])  # oude noteringen bewaren
            key = str(m["id"])
            if key not in h2h_cache and h2h_new < config.H2H_MAX_NEW:
                try:
                    h2h_cache[key] = fd_h2h(m["id"]) or local_h2h(all_ms, h, a)
                    h2h_new += 1
                except Exception as e:
                    log("  h2h mislukt:", e)
                    h2h_cache[key] = local_h2h(all_ms, h, a)
            rec = {"id": m["id"], "comp": code, "date": m["utcDate"],
                   "matchday": m.get("matchday"), "stage": m.get("stage"),
                   "home": h, "away": a,
                   "home_short": m["homeTeam"].get("shortName") or h,
                   "away_short": m["awayTeam"].get("shortName") or a,
                   "home_games": mdl["games"].get(h, 0), "away_games": mdl["games"].get(a, 0),
                   "xg": [round(lh, 3), round(la, 3)], "model": p, "market": market,
                   "home_id": m["homeTeam"].get("id"),
                   "h2h": h2h_cache.get(key, []),
                   "info": [{**(table.get(t) or {}), "form": form(ms, t)} for t in (h, a)]}
            out_matches.append(rec)
            # geschiedenis: laatste voorspelling voor de aftrap
            history[str(m["id"])] = {k: rec[k] for k in ("comp", "date", "home_short", "away_short", "xg", "model", "market")}

        # uitslagen invullen in de geschiedenis
        for m in ms:
            hk = str(m["id"])
            hg, ag = goals(m)
            if hk in history and m["status"] == "FINISHED" and hg is not None:
                history[hk]["result"] = [hg, ag]
        _ = current_teams

    # geschiedenis: alleen laatste 120 dagen bewaren
    cutoff = NOW - timedelta(days=120)
    history = {k: v for k, v in history.items() if parse_date(v["date"]) >= cutoff}

    out_matches.sort(key=lambda r: r["date"])
    pred = {"updated": NOW.isoformat(timespec="minutes"), "competitions": comps,
            "matches": out_matches, "odds_credits_left": credits_left,
            "mock": bool(MOCK)}
    (OUT / "predictions.json").write_text(json.dumps(pred, ensure_ascii=False, indent=1))
    live = {str(m["id"]) for m in out_matches}
    h2h_cache = {k: v for k, v in h2h_cache.items() if k in live}
    (OUT / "h2h.json").write_text(json.dumps(h2h_cache, ensure_ascii=False))
    (OUT / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=1))
    log(f"Klaar: {len(out_matches)} wedstrijden, {len(history)} in geschiedenis.")


if __name__ == "__main__":
    main()
