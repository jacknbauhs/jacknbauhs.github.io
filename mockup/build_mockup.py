"""Phase 0 mockup builder: reads data/market/*.json and writes mockup/index.html
with the data inlined, so the first paint already shows current prices.

Not wired into the render workflow or the nightly job. Run:
    python3 mockup/build_mockup.py
"""
from __future__ import annotations

import datetime as dt
import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "mockup" / "index.html"
TEMPLATE = ROOT / "mockup" / "template.html"


def day(s):
    return dt.date.fromisoformat(s[:10])


def value_on(series, d):
    """Step function: the last recorded price on or before d (None before the first point)."""
    v = None
    for ds, p in series:
        if day(ds) <= d:
            v = p
        else:
            break
    return v


def pct(a, b):
    return None if a in (None, 0) or b is None else round((b - a) / a * 100, 1)


def main():
    idx = json.loads((ROOT / "data/market/index.json").read_text())
    asof = day(idx["as_of"])
    series = {}
    for f in glob.glob(str(ROOT / "data/market/sets/*.json")):
        for slug, v in json.loads(Path(f).read_text())["cards"].items():
            series[slug] = v["series"]
    cards = []
    for c in idx["cards"]:
        s = series.get(c["slug"]) or []
        spark = [value_on(s, asof - dt.timedelta(days=i)) for i in range(30, -1, -1)]
        first = day(s[0][0]) if s else None
        recent = [(a, b) for a, b in zip(s, s[1:]) if (asof - day(b[0])).days <= 90]
        whips = sum(1 for (d0, a), (d1, b) in recent if a and abs(b - a) / a >= 0.5)
        reasons = []
        if c["stale"]:
            reasons.append("stale")
        if (asof - day(c["price_date"])).days > 7:
            reasons.append("unchanged 7d+")
        if whips >= 2:
            reasons.append("whipsaw")
        if c["ch30"] is not None and abs(c["ch30"]) >= 100:
            reasons.append("30d jump")
        if first and (asof - first).days < 45:
            reasons.append("new series")
        conf = "thin" if reasons else "ok"
        rel = c.get("released") or ""
        era = "vintage" if rel and rel < "2003-07-01" else ("modern" if rel >= "2020-01-01" else "mid")
        cards.append({
            "slug": c["slug"], "t": c["title"], "n": c["number"], "p": c["printing"], "set": c["set"],
            "ss": c["set_slug"], "rel": rel, "era": era, "promo": c["rarity"] == "Promo",
            "price": c["price"], "pd": c["price_date"],
            "c1": pct(value_on(s, asof - dt.timedelta(days=1)), value_on(s, asof)),
            "c7": c["ch7"], "c30": c["ch30"], "img": c["image"].replace("_200w", "_400w"),
            "spark": spark, "conf": conf, "why": reasons,
        })
    data = {"as_of": idx["as_of"], "source": idx["source"], "cards": cards}
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
    html = html.replace("__ASOF__", asof.strftime("%b %-d, %Y"))
    OUT.write_text(html)
    thin = [c for c in cards if c["conf"] == "thin"]
    print(f"{len(cards)} cards, {len(thin)} thin, as of {idx['as_of']} -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
