# Line Check

NBA betting line tracker: hit rates for player and team lines, plus live Kalshi and Polymarket prices with the edge against each line's hit rate.

- Site: `docs/` (served by GitHub Pages from the `main` branch, `/docs` folder).
- `scripts/build.py`: builds `docs/data.json` from ESPN box scores (sportsdataverse releases).
- `scripts/fetch_odds.py`: builds `docs/odds.json` from Kalshi public API (no key; set POLYMARKET=1 to add Polymarket game lines). Set an `ODDS_API_KEY` repo secret to add sportsbooks and PrizePicks via The Odds API.
- `.github/workflows/refresh.yml`: refreshes prices every 30 minutes and box scores every 4 hours.
