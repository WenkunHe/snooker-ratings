# Snooker Ratings

Whole-History Ratings (WHR, Coulom 2008 — the algorithm behind goratings.org) of professional snooker players, from snooker.org results since the 2014/15 season. Site: https://wenkunhe.github.io/snooker-ratings/

- `scripts/scrape.py` fetches results (`--full` for everything; default updates the last two seasons' recent events).
- `scripts/build.py` fits WHR (w² = 3 Elo²/day, prior: one win and one loss against a 1500 player) and writes `docs/data/`.
- `.github/workflows/update.yml` runs both every 3 days and commits the result; GitHub Pages serves `docs/`.
