"""Fetch every feed in feeds.json and write site/news.json for the Brook Street Journal.

Runs on GitHub Actions every three hours (see .github/workflows/refresh.yml).
Run it locally with:  pip install feedparser requests && python scripts/refresh.py
"""
import calendar, html, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests

sys.path.insert(0, str(Path(__file__).parent))
import cluster

ROOT = Path(__file__).resolve().parent.parent
PER_FEED = 12
SUMMARY_MAX = 200
UA = "Mozilla/5.0 (compatible; BrookStreetJournal/2.0; personal news reader)"


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def shorten(text):
    if len(text) <= SUMMARY_MAX:
        return text
    cut = text[:SUMMARY_MAX].rsplit(" ", 1)[0].rstrip(",;:-–")
    return cut + "…"


def when(entry):
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), timezone.utc).isoformat(timespec="seconds")
    return None


def fetch(feed):
    last_err = "no URL"
    for url in feed["urls"]:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
            r.raise_for_status()
            parsed = feedparser.parse(r.content)
            if not parsed.entries:
                last_err = "feed had no stories"
                continue
            google = "news.google.com" in url
            items, seen = [], set()
            for e in parsed.entries:
                title = clean(e.get("title"))
                link = e.get("link")
                if google and " - " in title:
                    title = title.rsplit(" - ", 1)[0].strip()   # drop the " - Outlet" tail
                    if title.startswith("-"):                     # Google sometimes loses the headline
                        continue
                if not title or not link or link in seen:
                    continue
                seen.add(link)
                summary = "" if google else shorten(clean(e.get("summary") or e.get("description")))
                if summary == title:
                    summary = ""
                items.append({"topic": feed["topic"], "source": feed["source"], "lang": feed["lang"],
                              "title": title, "link": link, "summary": summary, "published": when(e)})
            items.sort(key=lambda i: i["published"] or "", reverse=True)
            items = items[:PER_FEED]
            if items:
                return items, {"source": feed["source"], "topic": feed["topic"], "ok": True,
                               "count": len(items), "url": url}
            last_err = "feed had no usable stories"
        except Exception as ex:  # keep going: one bad feed must not stop the rest
            last_err = str(ex)[:200]
    return [], {"source": feed["source"], "topic": feed["topic"], "ok": False, "error": last_err}


def main():
    feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(fetch, feeds))
    items, status = [], []
    for got, st in results:
        items += got
        status.append(st)
    items.sort(key=lambda i: i["published"] or "", reverse=True)
    now = datetime.now(timezone.utc)
    out = {"generated": now.isoformat(timespec="seconds"), "items": items,
           "top": cluster.build(items, now=now),
           "feeds": sorted(status, key=lambda f: (f["topic"], f["source"].lower()))}
    ok = sum(f["ok"] for f in status)
    if ok < len(feeds) // 2:
        sys.exit(f"Only {ok} of {len(feeds)} feeds answered; keeping the previous headlines.")
    (ROOT / "site" / "news.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{len(items)} stories from {ok}/{len(feeds)} feeds, {len(out['top'])} shared stories")
    for f in status:
        if not f["ok"]:
            print(f"  FAILED {f['source']} ({f['topic']}): {f['error']}")
    links = {i["link"]: i for i in items}
    for c in out["top"]:
        print(f"  TOP {len(c['outlets'])} outlets: {links[c['lead']]['title'][:90]}")
        for l in c["links"][1:6]:
            print(f"        {links[l]['source']}: {links[l]['title'][:80]}")


if __name__ == "__main__":
    main()
