# Brook Street Journal

Personal headline page. A GitHub Actions job (`.github/workflows/refresh.yml`) fetches the
feeds in `feeds.json` every three hours, groups stories several outlets are covering
(`scripts/cluster.py`), and publishes `site/` to GitHub Pages.

- Refresh now: Actions → Refresh headlines → Run workflow.
- Add or fix a feed: edit `feeds.json` (each feed lists one or more URLs; the first that works is used).
- Feed health after the last run: `status.json`.
