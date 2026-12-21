# Voetbalvoorspellingen

Eigen dashboard met voorspellingen voor 8 competities: Premier League, Eredivisie,
Bundesliga, Championship, Serie A, Ligue 1, La Liga en Champions League.
Geen inzet, alleen kansen.

## Hoe het werkt

1. Elke ochtend draait `scripts/update.py` automatisch via GitHub Actions.
2. Het script haalt alle wedstrijden van dit en vorig seizoen op bij football-data.org.
3. Het rekent per team een aanvals- en verdedigingskracht uit (Poisson-model).
   Recente wedstrijden tellen zwaarder.
4. Voor wedstrijden binnen 48 uur haalt het de noteringen op bij The Odds API.
5. Alles komt in `docs/data/`. Het dashboard (`docs/index.html`) leest die bestanden.

## Eenmalig instellen

1. **Sleutels aanvragen** (gratis):
   - football-data.org → registreren → token komt per mail.
   - the-odds-api.com → gratis plan (500 credits per maand) → sleutel komt per mail.
2. **Sleutels in GitHub zetten** (nooit in de code of in een chat):
   Repository → Settings → Secrets and variables → Actions → New repository secret
   - Naam `FOOTBALL_DATA_TOKEN`, waarde = je football-data token
   - Naam `ODDS_API_KEY`, waarde = je Odds API sleutel
3. **Website aanzetten**:
   Settings → Pages → Source: "Deploy from a branch" → Branch `main`, map `/docs` → Save.
4. **Eerste update starten**:
   Actions → "Update voorspellingen" → Run workflow. Duurt ongeveer 3 minuten.
5. Het dashboard staat daarna op `https://<jouw-gebruikersnaam>.github.io/<repo-naam>/`.

## Aanpassen

Alles staat in `scripts/config.py`: competities, hoe ver vooruit, hoe zwaar oude
wedstrijden tellen en hoeveel credits je bewaart.

## Credits van The Odds API

Eén ophaalactie kost markten × regio's = 2 × 1 = 2 credits per competitie.
Het script haalt alleen noteringen op als er binnen 48 uur gespeeld wordt,
en stopt bij minder dan 40 credits over. Op het dashboard blijven de laatst
bekende noteringen staan.

## Lokaal testen zonder internet

```
python tests/make_mock.py testdata
MOCK_DIR=testdata FAKE_NOW=2026-12-25T06:00:00+00:00 python scripts/update.py
```

Let op: dit schrijft nepdata naar `docs/data/`. Zet die niet online.
