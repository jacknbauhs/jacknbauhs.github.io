"""The homepage (index.html): a card-market table and grid, rendered from
data/market/ so the first paint carries current prices.

    python3 pages/home.py            write index.html
    python3 pages/home.py --check    print what it would write, change nothing

assets/home.js adds search, filters, sort and the grid from the same inlined
data. Never invents a value: anything missing shows a dash.

Not yet called by pages/build.py (the render workflow): wiring it in is one line
and waits for Jack's approval (HANDOFF.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "home_template.html"
OUT = ROOT / "index.html"
FIRST_ROWS = 50

CHIPS = (("all", "All"), ("vintage", "Vintage"), ("modern", "Modern"), ("promo", "Promos"), ("u50", "Under $50"), ("o100", "$100+"))
VINTAGE_BEFORE = "2003-07-01"   # WotC era (assumption in HANDOFF.md)
MODERN_FROM = "2020-01-01"


def day(s: str) -> dt.date:
    return dt.date.fromisoformat(s[:10])


def value_on(series, d):
    """Step line: the last recorded price on or before d; None before the first point."""
    v = None
    for ds, p in series:
        if day(ds) > d:
            break
        v = p
    return v


def pct(a, b):
    return None if a in (None, 0) or b is None else round((b - a) / a * 100, 1)


def thin_reasons(c, s, asof):
    """Why a card is kept out of the ticker and tiles (empty list = steady)."""
    why = []
    if c.get("stale"):
        why.append("stale")
    if c.get("price_date") and (asof - day(c["price_date"])).days > 7:
        why.append("unchanged 7d+")
    recent = [(a, b) for a, b in zip(s, s[1:]) if (asof - day(b[0])).days <= 90]
    if sum(1 for a, b in recent if a[1] and abs(b[1] - a[1]) / a[1] >= 0.5) >= 2:
        why.append("whipsaw")
    if c.get("ch30") is not None and abs(c["ch30"]) >= 100:
        why.append("30d jump")
    if s and (asof - day(s[0][0])).days < 45:
        why.append("new series")
    return why


def load(root: Path = ROOT):
    idx = json.loads((root / "data/market/index.json").read_text(encoding="utf-8"))
    asof = day(idx["as_of"])
    series = {}
    for f in glob.glob(str(root / "data/market/sets/*.json")):
        for slug, v in json.loads(Path(f).read_text(encoding="utf-8"))["cards"].items():
            series[slug] = v.get("series") or []
    cards = []
    for c in idx["cards"]:
        s = series.get(c["slug"]) or []
        why = thin_reasons(c, s, asof)
        rel = c.get("released") or ""
        img = c.get("image") or ""
        cards.append({
            "slug": c["slug"], "t": c.get("title") or c.get("name") or "Card", "n": c.get("number") or "",
            "p": c.get("printing") or "", "set": c.get("set") or "", "ss": c.get("set_slug") or "", "rel": rel,
            "era": "vintage" if rel and rel < VINTAGE_BEFORE else ("modern" if rel >= MODERN_FROM else "mid"),
            "promo": c.get("rarity") == "Promo", "price": c.get("price"), "pd": c.get("price_date"),
            "c1": pct(value_on(s, asof - dt.timedelta(days=1)), value_on(s, asof)) if s else None,
            "c7": c.get("ch7"), "c30": c.get("ch30"), "img": img.replace("_200w", "_400w"),
            "spark": [value_on(s, asof - dt.timedelta(days=i)) for i in range(30, -1, -1)] if s else [],
            "conf": "thin" if why else "ok", "why": why,
        })
    by_price = sorted(cards, key=lambda x: -(x["price"] or 0))
    for i, c in enumerate(by_price, 1):
        c["rank"] = i
    return {"as_of": idx["as_of"], "source": idx.get("source", ""), "cards": by_price}


# ---- markup (mirrors assets/home.js) -------------------------------------------------------
def e(s) -> str:
    return html.escape(str(s), quote=True)


def is_n(n) -> bool:
    return isinstance(n, (int, float)) and not isinstance(n, bool)


def money(n) -> str:
    if not is_n(n):
        return "—"
    return f"${int(n + 0.5):,}" if n >= 1000 else f"${n:.2f}"


def chg(n) -> str:
    if not is_n(n):
        return '<span class="dash">—</span>'
    if n == 0:
        return '<span class="flat">0.0%</span>'
    return f'<span class="{"up" if n > 0 else "down"}">{"▲ +" if n > 0 else "▼ −"}{abs(n):.1f}%</span>'


def spark(v, w, h, fluid=False) -> str:
    p = [x for x in v if is_n(x)]
    if len(p) < 2:
        return '<span class="dash">—</span>'
    lo, hi = min(p), max(p)
    r = (hi - lo) or 1
    pts = " ".join(f"{i / (len(v) - 1) * w:.1f},{h - 2 - (x - lo) / r * (h - 4):.1f}" for i, x in enumerate(v) if is_n(x))
    col = "var(--up)" if p[-1] > p[0] else "var(--down)" if p[-1] < p[0] else "var(--muted)"
    width = "100%" if fluid else w
    keep = ' preserveAspectRatio="none"' if fluid else ""
    return (f'<svg width="{width}" height="{h}" viewBox="0 0 {w} {h}"{keep} aria-hidden="true">'
            f'<polyline fill="none" stroke="{col}" stroke-width="1.6" points="{pts}"/></svg>')


def href(c) -> str:
    return f"/pokemon/{c['slug']}.html"


def name_cell(c) -> str:
    dot = '<i class="tdot" title="Thin data"></i>' if c["conf"] == "thin" else ""
    pr = f" · {e(c['p'])}" if c["p"] and c["p"] != "Normal" else ""
    return (f'<span class="nm1">{e(c["t"])} <span class="dash">{e(c["n"])}</span>{dot}</span>'
            f'<span class="nm2">{e(c["set"])}{pr}</span>')


def conf_icon(c) -> str:
    if c["conf"] == "thin":
        return f'<i class="thin" title="Thin data: {e(", ".join(c["why"]))}"></i>'
    return '<i title="Steady data"></i>'


def table(rows) -> str:
    out = ['<table><thead><tr><th class="rk" data-k="rank" scope="col">#</th><th class="art"></th>'
           '<th class="" data-k="name" scope="col">Card</th><th class="num" data-k="price" aria-sort="descending" scope="col">Price</th>'
           '<th class="num c-24" data-k="c1" scope="col">24h</th><th class="num" data-k="c7" scope="col">7d</th>'
           '<th class="num c-30" data-k="c30" scope="col">30d</th><th class="c-sp">30d chart</th>'
           '<th class="conf" title="Data quality"></th></tr></thead><tbody>']
    for c in rows:
        out.append(
            f'<tr data-h="{href(c)}"><td class="rk num">{c["rank"]}</td><td class="art"><img loading="lazy" src="{e(c["img"])}" alt="" width="32" height="44"></td>'
            f'<td><a href="{href(c)}">{name_cell(c)}</a></td><td class="num">{money(c["price"])}</td><td class="num c-24">{chg(c["c1"])}</td>'
            f'<td class="num">{chg(c["c7"])}</td><td class="num c-30">{chg(c["c30"])}</td><td class="c-sp">{spark(c["spark"], 110, 30)}</td>'
            f'<td class="conf">{conf_icon(c)}</td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


def ticker(cards) -> str:
    ok = [c for c in cards if c["conf"] == "ok" and is_n(c["c7"]) and c["c7"] != 0]
    top = sorted(ok, key=lambda c: -abs(c["c7"]))[:14]
    items = "".join(f'<a class="tk" href="{href(c)}"><img src="{e(c["img"].replace("_400w", "_200w"))}" alt="" width="20" height="28">'
                    f'<b>{e(c["t"])}</b><span class="num">{money(c["price"])}</span>{chg(c["c7"])}</a>' for c in top)
    return items + items.replace("<a ", '<a aria-hidden="true" tabindex="-1" ')


def tiles(cards) -> str:
    ok = sorted([c for c in cards if c["conf"] == "ok" and is_n(c["c7"])], key=lambda c: -c["c7"])
    if not ok:
        return ""

    def tile(k, c, name, val, ch):
        return (f'<a class="tile" href="{href(c)}"><img src="{e(c["img"])}" alt="" width="52" height="72"><div class="meta">'
                f'<span class="k">{k}</span><span class="nm">{e(name)}</span><div class="row"><span><b class="num">{val}</b> {ch}</span>'
                f'{spark(c["spark"], 70, 26)}</div></div></a>')

    up, dn = ok[0], ok[-1]
    out = tile("Top gainer · 7d", up, up["t"], money(up["price"]), chg(up["c7"])) + \
        tile("Top loser · 7d", dn, dn["t"], money(dn["price"]), chg(dn["c7"]))
    sets = {}
    for c in ok:
        sets.setdefault(c["set"], []).append(c)
    best = None
    for name, cs in sets.items():
        if len(cs) < 3:
            continue
        v = sorted(c["c7"] for c in cs)
        m = len(v)
        med = v[m // 2] if m % 2 else (v[m // 2 - 1] + v[m // 2]) / 2
        if best is None or med > best[1]:
            best = (name, med, cs)
    if best:
        name, med, cs = best
        out += tile("Hottest set · 7d", cs[0], name, f"{len(cs)} cards", chg(round(med, 1)))
    return out


def build(data) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    asof = day(data["as_of"])
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    chips = "".join(f'<button class="chip" type="button" data-c="{k}" aria-pressed="{"true" if k == "all" else "false"}">{v}</button>'
                    for k, v in CHIPS)
    return (tpl.replace("{{TICKER}}", ticker(data["cards"]))
            .replace("{{TILES}}", tiles(data["cards"]))
            .replace("{{CHIPS}}", chips)
            .replace("{{TABLE}}", table(data["cards"][:FIRST_ROWS]) +
                     ('<button class="more" id="more" type="button">More</button>' if len(data["cards"]) > FIRST_ROWS else ""))
            .replace("{{ASOF}}", f"{asof:%b} {asof.day}, {asof.year}")
            .replace("{{ASOF_ISO}}", data["as_of"])
            .replace("{{SOURCE}}", e(data["source"]))
            .replace("{{DATA}}", blob))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    data = load()
    page = build(data)
    thin = sum(1 for c in data["cards"] if c["conf"] == "thin")
    if a.check:
        print(f"would write {OUT.name}: {len(page):,} bytes, {len(data['cards'])} cards ({thin} thin), as of {data['as_of']}")
        return
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    # Keep the share-image cache stamp that share/render.py writes (it runs first in render.yml).
    m = re.search(r"assets/og\.png(\?v=[0-9-]+)", old)
    if m:
        page = page.replace("assets/og.png\"", f"assets/og.png{m.group(1)}\"")
    if old != page:
        OUT.write_text(page, encoding="utf-8")
    print(f"{'wrote' if old != page else 'unchanged'} {OUT.name}: {len(data['cards'])} cards ({thin} thin), as of {data['as_of']}")


if __name__ == "__main__":
    main()
