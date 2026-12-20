"""Group headlines from different outlets that cover the same story ("Right now" on the page).

Works across English, German, Spanish and Dutch by comparing the first five letters of
the names and longer words in each headline (Serbia / Serbian / Serbien all become "serbi").
"""
import math, re, unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

STOP = set("""
about after again against also among another because before being below between could
during every first from have having into just more most much other over said says should
since some such than that their them then there these they this those through under until
very what when where which while with would your will year years week today news live
update updates latest video photos watch here how why who new says
aber alle auch beim dass doch eine einem einen einer eines gegen haben hatte heute immer
jetzt kann mehr nach neue neuen nicht noch oder schon sein sich sind soll über unter viel
weil wenn werden wieder wird wurde zwei drei zwischen
como cuando desde donde entre está este esta esto estos hace hasta para pero porque puede
sobre tiene todo todos tras una unos uno años nuevo nueva según ante
christmas weihnachten navidad kerst holiday holidays deals best
voor naar niet over meer heeft worden wordt zijn deze door maar ook omdat tegen tussen
""".split())

def norm(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()

def stems(text):
    """Weighted word stems: names count double, short common words not at all."""
    out = Counter()
    for w in re.findall(r"[^\W\d_]{4,}", text):
        n = norm(w)
        if n in STOP:
            continue
        if w[0].isupper():
            out[n[:5]] = max(out[n[:5]], 2.0)
        elif len(n) >= 6:
            out[n[:6]] = max(out[n[:6]], 1.0)
    for n in re.findall(r"\b\d{2,}\b", text):
        if not re.fullmatch(r"20\d\d", n):
            out["#" + n] = 1.0
    return out

def build(items, now=None, max_clusters=12, threshold=0.34):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=36)
    pool = [i for i in items if i.get("published") and datetime.fromisoformat(i["published"]) >= cutoff]
    pool.sort(key=lambda i: i["published"])
    raw = [stems(i["title"] + " " + (i.get("summary") or "")[:160]) for i in pool]
    df = Counter(s for t in raw for s in t)
    N = max(len(pool), 1)
    vecs = []
    for t in raw:
        v = {s: w * math.log(N / df[s]) for s, w in t.items() if df[s] >= 2}
        n = math.sqrt(sum(x * x for x in v.values())) or 1
        vecs.append({s: x / n for s, x in v.items()})
    def cos(a, b):
        if len(a) > len(b): a, b = b, a
        return sum(x * b.get(s, 0) for s, x in a.items())
    groups = []   # each: {"sum": vector sum, "ks": [...]}
    for k, v in enumerate(vecs):
        if len(v) < 2:
            continue
        best, bs = None, threshold
        for g in groups:
            c = {s: x / len(g["ks"]) for s, x in g["sum"].items()}
            n = math.sqrt(sum(x * x for x in c.values())) or 1
            sim = cos(v, c) / n
            if sim > bs:
                best, bs = g, sim
        if best is None:
            groups.append({"sum": dict(v), "ks": [k]})
        else:
            best["ks"].append(k)
            for s, x in v.items():
                best["sum"][s] = best["sum"].get(s, 0) + x
    # second pass: merge groups about the same story told in different languages
    def unit(g):
        n = math.sqrt(sum(x * x for x in g["sum"].values())) or 1
        return {s: x / n for s, x in g["sum"].items()}
    merged = True
    while merged:
        merged = False
        big = [g for g in groups if len(g["ks"]) >= 2]
        for i in range(len(big)):
            for j in range(i + 1, len(big)):
                if cos(unit(big[i]), unit(big[j])) > threshold * 0.8:
                    a, b = big[i], big[j]
                    a["ks"] += b["ks"]
                    for s, x in b["sum"].items():
                        a["sum"][s] = a["sum"].get(s, 0) + x
                    groups.remove(b)
                    merged = True
                    break
            if merged:
                break
    clusters = []
    for g in groups:
        members = [pool[k] for k in g["ks"]]
        outlets = sorted({m["source"] for m in members})
        if len(outlets) < 2:
            continue
        centre = g["sum"]
        lead_k = max(g["ks"], key=lambda k: (pool[k]["lang"] == "en", cos(vecs[k], centre)))
        members.sort(key=lambda m: m["published"], reverse=True)
        clusters.append({"lead": pool[lead_k]["link"], "links": [m["link"] for m in members],
                         "outlets": outlets, "latest": members[0]["published"]})
    clusters.sort(key=lambda c: (len(c["outlets"]), c["latest"]), reverse=True)
    return clusters[:max_clusters]
