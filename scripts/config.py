"""Instellingen: welke competities, en hoe zwaar oude wedstrijden meetellen."""

# code bij football-data.org -> (naam, sport_key bij The Odds API)
COMPETITIONS = {
    "PL":  ("Premier League",   "soccer_epl"),
    "DED": ("Eredivisie",       "soccer_netherlands_eredivisie"),
    "BL1": ("Bundesliga",       "soccer_germany_bundesliga"),
    "ELC": ("Championship",     "soccer_efl_champ"),
    "SA":  ("Serie A",          "soccer_italy_serie_a"),
    "FL1": ("Ligue 1",          "soccer_france_ligue_one"),
    "PD":  ("La Liga",          "soccer_spain_la_liga"),
    "CL":  ("Champions League", "soccer_uefa_champs_league"),
}

DAYS_AHEAD = 7            # wedstrijden van de komende 7 dagen
HALF_LIFE_DAYS = 120      # een wedstrijd van 120 dagen geleden telt half mee
PRIOR_GAMES = 3           # trekt teams met weinig wedstrijden richting het gemiddelde
USE_LAST_SEASON = True    # vorig seizoen ook meenemen (telt door HALF_LIFE minder mee)

# The Odds API: gratis = 500 credits per maand.
# Eén ophaalactie = aantal markten x aantal regio's = 2 x 1 = 2 credits per competitie.
ODDS_MARKETS = "h2h,totals"
ODDS_REGIONS = "eu"
ODDS_HOURS_AHEAD = 48     # alleen noteringen ophalen als er binnen 48 uur een wedstrijd is
ODDS_RESERVE = 40         # stop met ophalen als er minder dan zoveel credits over zijn

FD_SLEEP = 6.5            # football-data.org gratis: max 10 verzoeken per minuut

H2H_LIMIT = 10            # laatste 10 onderlinge duels
H2H_MAX_NEW = 40          # max. nieuwe H2H-verzoeken per update (rest volgt de dag erna)
