"""Poisson-model: aanvals- en verdedigingskracht per team, met thuisvoordeel.

Verwachte goals thuisploeg = aanval_thuis x verdediging_uit x thuisfactor
Verwachte goals uitploeg   = aanval_uit   x verdediging_thuis
Recente wedstrijden tellen zwaarder (halfwaardetijd), en teams met weinig
wedstrijden worden richting het gemiddelde getrokken (prior).
"""
import math


def fit(matches, today, half_life=120, prior=3, iters=60):
    """matches: lijst van dicts met home, away, hg, ag, date (datetime)."""
    xi = math.log(2) / half_life
    rows = []
    for m in matches:
        age = max((today - m["date"]).days, 0)
        rows.append((m["home"], m["away"], m["hg"], m["ag"], math.exp(-xi * age)))
    teams = sorted({r[0] for r in rows} | {r[1] for r in rows})
    if not rows:
        return None

    wsum = sum(r[4] for r in rows)
    home_avg = sum(r[2] * r[4] for r in rows) / wsum
    away_avg = sum(r[3] * r[4] for r in rows) / wsum
    team_avg = (home_avg + away_avg) / 2  # goals per team per wedstrijd

    A = {t: 1.0 for t in teams}
    D = {t: 1.0 for t in teams}
    base = team_avg
    gamma = home_avg / away_avg if away_avg else 1.0

    for _ in range(iters):
        # aanval
        num = {t: prior * 1.0 for t in teams}
        den = {t: prior * 1.0 for t in teams}
        for h, a, hg, ag, w in rows:
            num[h] += w * hg / base
            den[h] += w * D[a] * math.sqrt(gamma)
            num[a] += w * ag / base
            den[a] += w * D[h] / math.sqrt(gamma)
        A = {t: num[t] / den[t] for t in teams}
        mean_a = sum(A.values()) / len(A)
        A = {t: v / mean_a for t, v in A.items()}
        # verdediging (hoger = slechter, laat meer goals toe)
        num = {t: prior * 1.0 for t in teams}
        den = {t: prior * 1.0 for t in teams}
        for h, a, hg, ag, w in rows:
            num[a] += w * hg / base
            den[a] += w * A[h] * math.sqrt(gamma)
            num[h] += w * ag / base
            den[h] += w * A[a] / math.sqrt(gamma)
        D = {t: num[t] / den[t] for t in teams}
        mean_d = sum(D.values()) / len(D)
        D = {t: v / mean_d for t, v in D.items()}
        # thuisfactor
        exp_h = sum(w * A[h] * D[a] for h, a, hg, ag, w in rows)
        exp_a = sum(w * A[a] * D[h] for h, a, hg, ag, w in rows)
        obs_h = sum(w * hg for h, a, hg, ag, w in rows) / base
        obs_a = sum(w * ag for h, a, hg, ag, w in rows) / base
        gamma = (obs_h / exp_h) / (obs_a / exp_a) if exp_h and exp_a and obs_a else gamma
        # basisniveau zo dat het totaal klopt
        base_new = (sum(w * (hg + ag) for h, a, hg, ag, w in rows) /
                    sum(w * (A[h] * D[a] * math.sqrt(gamma) + A[a] * D[h] / math.sqrt(gamma))
                        for h, a, hg, ag, w in rows))
        base = base_new

    games = {t: 0 for t in teams}
    for h, a, *_ in rows:
        games[h] += 1
        games[a] += 1
    return {"attack": A, "defence": D, "base": base, "home": math.sqrt(gamma),
            "games": games, "league_goals": home_avg + away_avg}


def expected_goals(model, home, away):
    """Geeft (lambda_thuis, lambda_uit). Onbekend team = gemiddeld team."""
    A, D = model["attack"], model["defence"]
    lh = model["base"] * A.get(home, 1.0) * D.get(away, 1.0) * model["home"]
    la = model["base"] * A.get(away, 1.0) * D.get(home, 1.0) / model["home"]
    return lh, la


def _pmf(lam, k):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def probabilities(lh, la, max_goals=10):
    ph = [_pmf(lh, k) for k in range(max_goals + 1)]
    pa = [_pmf(la, k) for k in range(max_goals + 1)]
    p = {"home": 0.0, "draw": 0.0, "away": 0.0, "over25": 0.0, "btts": 0.0}
    scores = []
    for i, x in enumerate(ph):
        for j, y in enumerate(pa):
            q = x * y
            if i > j:
                p["home"] += q
            elif i == j:
                p["draw"] += q
            else:
                p["away"] += q
            if i + j > 2:
                p["over25"] += q
            if i > 0 and j > 0:
                p["btts"] += q
            scores.append((q, f"{i}-{j}"))
    total = p["home"] + p["draw"] + p["away"]  # bijna 1, kleine rest boven 10 goals
    for k in ("home", "draw", "away"):
        p[k] /= total
    scores.sort(reverse=True)
    p["top_scores"] = [[s, round(q, 4)] for q, s in scores[:5]]
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in p.items()}
