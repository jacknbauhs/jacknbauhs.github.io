#!/usr/bin/env python3
"""The homepage: index.html, written from the market data so the first paint already carries today's prices.

Reads data/market/index.json and data/market/sets/*.json (Mission Control's board_publish job writes both every
night) and writes index.html: top bar, ticker, three tiles, chips, and the market table with its first rows as plain
HTML. Every card's row is also embedded as JSON, so assets/home.js sorts, filters, searches and opens the side panel
without another request. The panel fetches the card's set file for the full history.

Confidence, per card (shown as an icon, explained on how.html#confidence):
  ok      TCGplayer's market price, changed in the last 7 days, with a steady history
  thin    any of: one step of 3x or more inside 90 days; two or more steps of 50% or more inside 90 days;
          a 30-day change of 100% or more, up or down; under 45 days of history. One odd sale, a
          mismatched listing or a short series can move these, so the change may not be real.
  stale   no price change in over 7 days (or Mission Control marked it stale)
  check   the price looks like a mismatched listing: a 1st Edition printing priced under 90% of a later
          printing of the same card (Unlimited, or Shadowless for Base Set), which the market never does
  Check, thin and stale cards keep their price but never feed the ticker, the tiles or the Movers tab.

Run:  python pages/home.py            (writes index.html when it changed; prints what it did)
      python pages/home.py --check    (exit 1 when index.html would change; writes nothing)
.github/workflows/render.yml runs it after every data push.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "data/market/index.json"
SETS = ROOT / "data/market/sets"
OUT = ROOT / "index.html"

THIN = ' thin" title="Thin price: this change may not be real'
SPTHIN = ' thin" title="Thin price: this line may not be real'
JUMP = 3.0             # one step this big (up or down) inside JUMP_DAYS marks a card thin
JUMP_DAYS = 90
SWING = 0.5            # two or more steps of 50% or more inside JUMP_DAYS mark a card thin
BIG_30D = 100.0        # a 30-day change this big (in %, up or down) marks a card thin
MIN_HISTORY = 45       # days; a shorter series is thin
STALE_DAYS = 7
CHECK_RATIO = 0.9      # a 1st Edition under this share of a cheaper printing's price is marked `check`
LOW_RATIO = 5.0        # ...and so is a card whose cheapest TCGplayer listing (`low`) is at least this many times its price
# ...or whose price is at least LOW_RATIO times its cheapest listing, when the price is at
# least LOW_MIN dollars. `low` counts damaged copies too, so the cut stays at 5x: at 4x it
# mostly catches a beat-up copy listed cheap (measured on the 2026-12-20 board, from $5: 2 at 5x, 6 at 4x).
LOW_MIN = 5.0
SPARK_DAYS = 30
MOVER_MIN_PRICE = 20.0  # same floor as Mission Control's movers.json
FIRST_ROWS = 50         # rows written into the HTML; home.js draws the rest
VINTAGE_TO, MODERN_FROM = 2003, 2017
ASSET_V = "2026-12-30a"  # bump when assets/home.css or assets/home.js change

E = html.escape


def price_on(pts, day):
    """The last stored price on or before `day` (the data keeps a point only when the price changed)."""
    out = None
    for d, p in pts:
        if d > day:
            break
        out = p
    return out


def pct(a, b):
    return round((a / b - 1) * 100, 1) if a and b else None


def edition_tier(c) -> int:
    """1st Edition above Shadowless above Unlimited/plain, within one card's printings."""
    if (c.get("printing") or "").startswith("1st Edition"):
        return 3
    return 2 if c["set"].endswith("(Shadowless)") else 1


def mismatched(cards) -> set:
    """Slugs whose price looks mismatched (see `check` above): under 90% of a printing that
    should be cheaper, or 5x or more away from the cheapest TCGplayer listing either way
    (above it only from $5). Indexes without `low` only get the first test."""
    fam = {}
    for c in cards:
        key = (re.sub(r" \(Shadowless\)$", "", c["set"]), c.get("number") or "", c.get("title") or c["name"])
        fam.setdefault(key, []).append(c)
    out = set()
    for cs in fam.values():
        for c in cs:
            if c.get("price") and c.get("low") and (c["low"] >= LOW_RATIO * c["price"]
                                                    or (c["price"] >= LOW_MIN and c["price"] >= LOW_RATIO * c["low"])):
                out.add(c["slug"])
            if c.get("price") and any(edition_tier(x) < edition_tier(c) and x.get("price") and c["price"] < CHECK_RATIO * x["price"] for x in cs):
                out.add(c["slug"])
    return out


SHOW_DAYS = 30          # the showcase chart: this many days of market price
SHOW_SMOOTH = 3         # week start and week end: median of this many days at each end (config/board.py WEEK_SMOOTH_DAYS)


def build_showcase(idx: dict, series: dict) -> dict | None:
    """The live movers showcase: every card on Mission Control's 7-day list (data/movers.json, the vetted list the
    share kit's carousel also reads), with its art, label, 30 days of price and the 3-day medians the list's 7-day
    change compares. The medians are kept only when they give back the list's own change, so the page never shows a
    different figure than the board."""
    path = ROOT / "data/movers.json"
    if not path.exists():
        return None
    mv = json.loads(path.read_text(encoding="utf-8"))
    items = [m for m in mv.get("items") or [] if m.get("name") and isinstance(m.get("change_pct"), (int, float))]
    if not items or not mv.get("as_of"):
        return None
    end = date.fromisoformat(mv["as_of"])
    by_id = {c.get("id"): c for c in idx.get("cards") or []}
    out = []
    for m in sorted(items, key=lambda m: -m["change_pct"]):
        c = by_id.get(m.get("id")) or {}
        pts = series.get(c.get("slug"), [])
        ends = []
        for back in (7, 0):
            vals = [price_on(pts, end - timedelta(days=back + i)) for i in range(SHOW_SMOOTH)]
            ends.append(statistics.median(vals) if None not in vals else None)
        if None in ends or abs((ends[1] / ends[0] - 1) * 100 - m["change_pct"]) > 0.15:
            ends = [None, None]
        first = end - timedelta(days=SHOW_DAYS)
        line = [[0, price_on(pts, first)]] if price_on(pts, first) is not None else []
        line += [[(d - first).days, p] for d, p in pts if first < d <= end]
        last = m.get("last") or {}
        out.append({
            "s": c.get("slug") or "", "t": m["name"], "set": m.get("set") or "", "n": c.get("number") or m.get("number") or "",
            "v": m.get("variant") or "", "i": f"https://tcgplayer-cdn.tcgplayer.com/product/{m['id']}_in_1000x1000.jpg" if m.get("id") else "",
            "ch": m["change_pct"], "a": ends[0], "b": ends[1], "lp": last.get("price"), "ld": last.get("date"),
            "lab": m.get("label") or "", "line": line,
        })
    return {"as_of": mv["as_of"], "start": (end - timedelta(days=7)).isoformat(), "days": SHOW_DAYS,
            "source": items[0].get("source") or "TCGplayer market prices via tcgcsv.com", "items": out}


def build_rows(idx: dict, series: dict) -> tuple[date, list]:
    as_of = date.fromisoformat(idx["as_of"])
    check = mismatched(idx.get("cards") or [])
    rows = []
    for c in idx.get("cards") or []:
        pts = series.get(c["slug"], [])
        start = as_of - timedelta(days=JUMP_DAYS)
        steps = [p for d, p in pts if d >= start]
        before = price_on(pts, start)
        if before is not None:
            steps.insert(0, before)
        ratios = [max(a, b) / min(a, b) for a, b in zip(steps, steps[1:]) if a and b]
        first = pts[0][0] if pts else as_of
        thin = (any(x >= JUMP for x in ratios) or sum(x >= 1 + SWING for x in ratios) >= 2
                or abs(c.get("ch30") or 0) >= BIG_30D or (as_of - first).days < MIN_HISTORY)
        stale = bool(c.get("stale")) or (as_of - date.fromisoformat(c["price_date"])).days > STALE_DAYS
        year = int(str(c.get("released") or "0")[:4] or 0)
        spark = [price_on(pts, as_of - timedelta(days=i)) for i in range(SPARK_DAYS - 1, -1, -1)]
        rows.append({
            "s": c["slug"], "t": c.get("title") or c["name"], "set": c["set"], "ss": c.get("set_slug") or "",
            "n": c.get("number") or "", "pr": c.get("printing") or "", "y": year,
            "p": c["price"],
            "d1": None if c.get("held") else pct(price_on(pts, as_of), price_on(pts, as_of - timedelta(days=1))),
            "d7": c.get("ch7"), "d30": c.get("ch30"),
            "c": "held" if c.get("held") else ("check" if c["slug"] in check
                                              else ("thin" if thin else ("stale" if stale else "ok"))),
            "e": "v" if 0 < year <= VINTAGE_TO else ("m" if year >= MODERN_FROM else ""),
            "promo": 1 if "promo" in f'{c.get("rarity") or ""} {c["set"]}'.lower() else 0,
            "i": c.get("image") or "", "tcg": c.get("tcgplayer") or "",
            "k": [None if v is None else float(f"{v:.4g}") for v in spark],
        })
        if c.get("nick"):       # collector nicknames ("Moonbreon"): searched, never shown
            rows[-1]["nk"] = " ".join(c["nick"])
    rows.sort(key=lambda r: -(r["p"] or 0))
    return as_of, rows


def money(v):
    if v is None:
        return "—"
    return f"${v:,.0f}" if v >= 1000 else f"${v:,.2f}"


def chg(v):
    if v is None:
        return '<span class="na">—</span>'
    if abs(v) < 0.05:
        return '<span class="flat">0.0%</span>'
    return f'<span class="{"up" if v > 0 else "down"}">{"▲" if v > 0 else "▼"} {abs(v):,.1f}%</span>'


def spark(vals, w=96, h=28, thin=False):
    pts = [(i, v) for i, v in enumerate(vals) if v is not None]
    if len(pts) < 2:
        return f'<svg class="spark" width="{w}" height="{h}" aria-hidden="true"><line x1="0" y1="{h / 2}" x2="{w}" y2="{h / 2}" class="nodata"/></svg>'
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    rng, n = (hi - lo) or 1, len(vals) - 1
    d = " ".join(f"{'M' if k == 0 else 'L'}{i / n * w:.1f},{h - 2 - (v - lo) / rng * (h - 4):.1f}" for k, (i, v) in enumerate(pts))
    tone = "up" if pts[-1][1] > pts[0][1] else ("down" if pts[-1][1] < pts[0][1] else "flat")
    return f'<svg class="spark {tone}{' thin' if thin else ''}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true"><path d="{d}"/></svg>'


CONF = {"ok": ("●", "Market price, recent"), "thin": ("▲", "Thin: odd jumps or short history"),
        "stale": ("◷", "Stale: unchanged 7+ days"),
        "check": ("?", "Check: price looks mismatched"),
        "held": ("◌", "On hold: TCGplayer's price looks wrong")}


def conf(c):
    icon, tip = CONF[c]
    return f'<span class="conf conf-{c}" title="{tip}" aria-label="{tip}">{icon}</span>'


def art(r, cls="thumb"):
    return f'<span class="{cls}"><img src="{E(r["i"])}" alt="" loading="lazy" decoding="async" width="28" height="39"></span>'


def row_html(i, r):
    return (f'<tr data-s="{E(r["s"])}"><td class="rank">{i}</td><td class="l"><div class="cn">{art(r)}<div>'
            f'<a class="t" href="/pokemon/{E(r["s"])}.html">{E(r["t"])}</a><span class="s">{E(r["set"])} · {E(r["n"])}</span></div></div></td>'
            f'<td class="n">{money(r["p"])}</td><td class="n">{chg(r["d7"])}</td>'
            f'<td class="n hm{THIN if r["c"] in ("thin", "check") else ""}">{chg(r["d30"])}</td><td class="hm sp{SPTHIN if r["c"] in ("thin", "check") else ""}">{spark(r["k"], thin=r["c"] in ("thin", "check"))}</td><td class="cf">{conf(r["c"])}</td></tr>')


def page(as_of: date, rows: list, og_v: str = "", show: dict | None = None) -> str:
    clean = [r for r in rows if r["c"] == "ok" and r["p"] >= MOVER_MIN_PRICE and r["d7"] is not None]
    gainer = max(clean, key=lambda r: r["d7"], default=None)
    loser = min(clean, key=lambda r: r["d7"], default=None)
    by_set = {}
    for r in rows:
        if r["c"] == "ok" and r["d7"] is not None:
            by_set.setdefault(r["set"], []).append(r)
    hot = max(((s, rs) for s, rs in by_set.items() if len(rs) >= 4),
              key=lambda t: statistics.median(r["d7"] for r in t[1]), default=None)
    ticker = sorted(clean, key=lambda r: -abs(r["d7"]))[:16]

    def tile(lbl, r, change, sp, name, href):
        if r is None:
            return f'<div class="tile"><div class="body"><div class="lbl">{lbl}</div><div class="big">—</div></div></div>'
        return (f'<a class="tile" href="{href}">{art(r)}<div class="body"><div class="lbl">{lbl}</div>'
                f'<div class="tt">{E(name)}</div><div class="big">{chg(change)}</div></div>{sp}</a>')

    tiles = [tile("Top gainer · 7d", gainer, gainer and gainer["d7"], gainer and spark(gainer["k"], 90, 40), gainer and gainer["t"],
                  gainer and f'#card={gainer["s"]}'),
             tile("Top loser · 7d", loser, loser and loser["d7"], loser and spark(loser["k"], 90, 40), loser and loser["t"],
                  loser and f'#card={loser["s"]}')]
    if hot:
        name, rs = hot
        base = [[r["k"][i] / r["k"][-1] for r in rs if r["k"][i] and r["k"][-1]] for i in range(SPARK_DAYS)]
        idx_line = [statistics.median(v) if v else None for v in base]
        top = max(rs, key=lambda r: r["p"])
        tiles.append(tile("Hottest set · 7d", top, statistics.median(r["d7"] for r in rs), spark(idx_line, 90, 40), name,
                          f'#set={E(rs[0]["ss"])}'))
    else:
        tiles.append(tile("Hottest set · 7d", None, None, "", "", ""))
    tick = "".join(f'<a class="tick" href="#card={E(r["s"])}">{art(r)}<span class="nm">{E(r["t"])}</span>'
                   f'<span class="num">{money(r["p"])}</span>{chg(r["d7"])}</a>' for r in ticker)
    sets = sorted({(r["set"], r["ss"]) for r in rows})
    set_opts = "".join(f'<option value="{E(ss)}">{E(s)}</option>' for s, ss in sets)
    first = "".join(row_html(i, r) for i, r in enumerate(rows[:FIRST_ROWS], 1))
    data = json.dumps({"as_of": as_of.isoformat(), "rows": rows}, separators=(",", ":")).replace("</", "<\\/")
    as_of_label = f"{as_of:%b} {as_of.day}, {as_of.year}"
    n = len(rows)
    show_html = ""
    if show and show["items"]:
        sd = json.dumps(show, separators=(",", ":")).replace("</", "<\\/")
        ups = sum(1 for x in show["items"] if x["ch"] > 0)
        show_html = (f'<section class="wk" id="weekly" aria-label="Biggest movers this week">'
                     f'<div class="wk-head"><div><div class="wk-eye">TCGplayer · last 7 days · updated nightly</div>'
                     f'<h2 class="wk-title">Biggest movers</h2></div>'
                     f'<div class="wk-ctl" role="group" aria-label="Show"><button class="on" data-w="all">All {len(show["items"])}</button>'
                     f'<button data-w="up">Rises {ups}</button><button data-w="down">Falls {len(show["items"]) - ups}</button></div></div>'
                     f'<div class="wk-rail" id="wk-rail"></div>'
                     f'<div class="wk-stage" id="wk-stage" aria-live="polite"></div>'
                     f'<div class="wk-bar"><button class="wk-nav" id="wk-prev" aria-label="Previous card">‹</button>'
                     f'<div class="wk-prog"><i id="wk-prog"></i></div><span class="wk-count num" id="wk-count"></span>'
                     f'<button class="wk-nav" id="wk-play" aria-label="Pause">❚❚</button>'
                     f'<button class="wk-nav" id="wk-next" aria-label="Next card">›</button></div>'
                     f'<p class="wk-note">Week start and week end are the median of 3 days at each end, so a one-day spike can\'t make the list. '
                     f'Unconfirmed means no checked sale is behind the move yet. Not financial advice.</p>'
                     f'<script id="wk-data" type="application/json">{sd}</script></section>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Astronaut Time · Pokémon card market</title>
<meta name="description" content="Pokémon card prices: {n} cards, 7 and 30 day moves, charts. TCGplayer market prices as of {as_of_label}.">
<meta property="og:title" content="Astronaut Time · Pokémon card market">
<meta property="og:description" content="Pokémon card prices, every day.">
<meta property="og:url" content="https://board.jacknbauhs.com/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Astronaut Time">
<meta property="og:image" content="https://board.jacknbauhs.com/assets/og.png?v={og_v or as_of}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Astronaut Time: Pokémon card prices.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="Astronaut Time · Pokémon card market">
<meta name="twitter:description" content="Pokémon card prices, every day.">
<meta name="twitter:image" content="https://board.jacknbauhs.com/assets/og.png?v={og_v or as_of}">
<meta name="theme-color" content="#07081D">
<link rel="icon" href="/assets/favicon-helmet.png" type="image/png">
<link rel="preload" href="share/fonts/geist-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="share/fonts/roboto-mono-latin-wght.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preconnect" href="https://tcgplayer-cdn.tcgplayer.com">
<link rel="preconnect" href="https://use.typekit.net" crossorigin>
<link rel="stylesheet" href="https://use.typekit.net/aif8qoj.css">
<link rel="stylesheet" href="assets/home.css?v={ASSET_V}">
</head>
<body data-tab="market">
<header class="site"><a class="site-mark" href="https://jacknbauhs.com/">JACK BAUHS</a><nav class="site-links" id="site-links" aria-label="Site"><a href="https://jacknbauhs.com/astronaut-time/">Astronaut Time</a><a href="/" class="on" aria-current="page">Mission Control</a><a href="https://jacknbauhs.com/sell-your-collection/">Sell Your Cards</a><a href="https://jacknbauhs.com/film/">Film</a><a href="https://jacknbauhs.com/about/">About</a><a href="https://jacknbauhs.com/contact/">Contact</a></nav><button class="site-menu" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="site-links" onclick="var n=document.getElementById('site-links'),o=n.classList.toggle('open');this.setAttribute('aria-expanded',o)"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg></button></header>
<header class="top">
  <a class="brand" href="/" aria-label="Astronaut Time home"><img class="logo-px" src="/assets/logo-helmet.png" width="34" height="31" alt=""><span>ASTRONAUT TIME</span></a>
  <label class="search"><svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M20 20l-4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><input id="q" type="search" placeholder="Search {n} cards" autocomplete="off" aria-label="Search cards"><kbd>/</kbd></label>
  <nav class="tabs" aria-label="Views"><a href="#" data-tab="market" class="on">Market</a><a href="#sets" data-tab="sets">Sets</a><a href="#movers" data-tab="movers">Movers</a><a href="graded.html">Graded</a><a href="research.html#rip-ev">Rip EV</a></nav>
</header>
<section class="hero" aria-label="Astronaut Time"><div class="hero-in"><div class="hero-eye"><img class="hg" src="/assets/hourglass.svg" width="26" height="30" alt=""><span>Pokémon card market</span></div><h1 class="px-word">Astronaut<br>Time</h1><p>Every move labeled by the sales behind it. Prices, dated calls and research, each with its source and its date.</p></div><img class="mars" src="/assets/favicon-helmet.png" width="150" height="150" alt=""></section>
{show_html}
<div class="ticker" aria-label="Biggest 7 day moves"><div class="track">{tick}{tick.replace('class="tick"', 'class="tick" aria-hidden="true" tabindex="-1"')}</div></div>
<section class="gr" id="graded" aria-labelledby="gr-h" hidden><div class="wk-eye" id="gr-date">PriceCharting</div><h2 class="wk-title" id="gr-h">Graded prices</h2><p class="gr-lede">What this week's movers go for in a slab, estimated by PriceCharting. Tap a card for its page there. <a class="gr-more" href="graded.html">Graded ranking →</a></p><div class="gr-grid" id="gr-grid"></div><p class="gr-note">Grade 8 and Grade 9 are from any grading company. PSA 10 is PSA only. Prices can lag the market. Not financial advice.</p></section>
<section class="tiles">{"".join(tiles)}</section>
<div class="bar">
  <div class="chips" role="group" aria-label="Filter"><button class="chip on" data-f="all">All</button><button class="chip" data-f="v">Vintage</button><button class="chip" data-f="m">Modern</button><button class="chip" data-f="promo">Promos</button><button class="chip" data-f="lt50">Under $50</button><button class="chip" data-f="gt100">$100+</button>
  <select id="set" aria-label="Set"><option value="">All sets</option>{set_opts}</select></div>
  <span class="count num" id="count">{n}</span>
  <div class="view" role="group" aria-label="Layout"><button data-v="table" class="on" title="Table">▤</button><button data-v="grid" title="Grid">▦</button></div>
</div>
<main id="main">
<table class="mkt" id="tbl">
<thead><tr><th class="rank" data-k="rank">#</th><th class="l" data-k="t">Card</th><th data-k="p" class="sorted desc" title="TCGplayer market price">Price</th><th data-k="d7">7d</th><th class="hm" data-k="d30">30d</th><th class="hm sp">30 days</th><th class="cf" data-k="c" title="Confidence"><a href="how.html#confidence" aria-label="Confidence">◎</a></th></tr></thead>
<tbody id="rows">{first}</tbody>
</table>
<div class="grid" id="grid" hidden></div>
<div class="setview" id="setview" hidden></div>
<p class="empty" id="empty" hidden><img class="px" src="/assets/favicon-helmet.png" width="96" height="96" alt="" loading="lazy">No cards match that search.</p>
<button class="more" id="more" hidden>Show more</button>
</main>
<aside class="panel" id="panel" aria-hidden="true" aria-label="Card"><div class="panel-in" id="panel-in"></div></aside>
<div class="scrim" id="scrim" hidden></div>
<footer class="foot">
  <span class="num">Prices as of {as_of_label}</span>
  <nav><a href="graded.html">Graded</a><a href="research.html">Research</a><a href="how.html">How we price</a><a href="/pokemon/">All cards</a><a href="https://jacknbauhs.com/astronaut-time/">Astronaut Time</a></nav>
  <span>Not financial advice</span>
</footer>
<script id="mkt-data" type="application/json">{data}</script>
<script src="assets/chart.js?v={ASSET_V}" defer></script>
<script src="assets/home.js?v={ASSET_V}" defer></script>
<script src="assets/movers.js?v={ASSET_V}" defer></script>
<script src="assets/graded.js?v={ASSET_V}" defer></script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Write index.html from the market data.")
    ap.add_argument("--check", action="store_true", help="exit 1 when index.html would change; write nothing")
    args = ap.parse_args()
    if not INDEX.exists():
        print("no data/market/index.json; index.html left alone")
        return 0
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    series = {}
    for f in SETS.glob("*.json"):
        for slug, v in (json.loads(f.read_text(encoding="utf-8")).get("cards") or {}).items():
            series[slug] = [(date.fromisoformat(d), p) for d, p in v.get("series") or []]
    as_of, rows = build_rows(idx, series)
    meta = ROOT / "data/meta.json"
    og_v = str(json.loads(meta.read_text(encoding="utf-8")).get("generated_at") or "")[:10] if meta.exists() else ""
    text = page(as_of, rows, og_v, build_showcase(idx, series))
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    if text == old:
        print("index.html unchanged")
        return 0
    if args.check:
        print("index.html would change")
        return 1
    OUT.write_text(text, encoding="utf-8")
    thin = sum(r["c"] == "thin" for r in rows)
    print(f"index.html written: {len(rows)} cards as of {as_of}, {thin} thin, {sum(r['c'] == 'stale' for r in rows)} stale, {sum(r['c'] == 'check' for r in rows)} check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
