#!/usr/bin/env python3
"""Card pages: one static page per card in data/market/index.json, the search page and the sitemap.

Mission Control writes the data every night (data/market/index.json and data/market/sets/<set>.json, its
board_publish job, behind BOARD_MARKET_ENABLED). This turns the index into pages a search engine can read and a
link preview can show:

  pokemon/<slug>.html   one per card: name, set, number and printing in the title and preview; the price, the
                        changes and the history chart are drawn by assets/market.js from the data files, so a
                        page's HTML changes only when the card's name or set does
  pokemon/index.html    every card as a plain link (what a crawler follows), searched and sorted by assets/market.js
  sitemap.xml           the board's pages and every card page
  the Cards link        added after Market in the nav of index.html, card.html, calls.html and how.html, the first
                        time there are pages to link to

The header, sky and footer are read from card.html, so the card pages keep the board's chrome when it changes.
A page is never deleted: a card that leaves the index keeps its page, which then says so.

Run:  python pages/build.py            (writes only what changed; prints a count)
      python pages/build.py --check    (exit 1 when something would change; writes nothing)
.github/workflows/render.yml runs it after every data push.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://board.jacknbauhs.com"
INDEX = ROOT / "data" / "market" / "index.json"
OUT = ROOT / "pokemon"
OG = f"{SITE}/assets/og.png"
STATIC_PAGES = ("", "graded.html", "how.html", "calls.html", "pokemon/")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,160}$")
ASSET_V = "2026-12-22zr"


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def chrome() -> dict:
    """The sky, the site header and the footer from card.html, with every relative link made absolute."""
    src = (ROOT / "card.html").read_text(encoding="utf-8")

    def block(pattern):
        m = re.search(pattern, src, re.S)
        if not m:
            raise SystemExit(f"card.html: couldn't find {pattern!r}")
        return m.group(0)

    parts = {"sky": block(r'<div class="sky".*?</svg>\s*</div>'),
             "header": block(r'<header class="site-header">.*?</header>'),
             "footer": block(r'<footer class="site-footer">.*?</footer>')}
    for k, v in parts.items():
        v = re.sub(r'href="\./"', 'href="/"', v)
        v = re.sub(r'href="\./#', 'href="/research.html#', v)
        v = re.sub(r'href="(assets/|how\.html|calls\.html|card\.html)', r'href="/\1', v)
        v = v.replace(' aria-current="page"', "")
        parts[k] = v
    return parts


MC_BAR = """<div class="mc-bar">
  <div class="mc-brand">
    <img class="logo-px" src="/assets/logo-helmet.png" width="34" height="31" alt="">
    <strong>ASTRONAUT TIME</strong><span class="muted" style="font-size:13px">Pokémon card market</span>
  </div>
  <nav class="mc-nav" aria-label="Astronaut Time">
    <a href="/research.html#today">Today</a><a href="/">Market</a><a href="/pokemon/" class="is-active">Cards</a><a href="/research.html#flags">Flags</a><a href="/research.html#rip-ev">Rip EV</a><a href="/research.html#calls">Calls</a><a href="/research.html#drops">Drops</a>
  </nav>
  <span class="status" id="status"></span>
</div>"""


def head(title: str, description: str, url: str, extra: str = "") -> str:
    t, d = esc(title), esc(description)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Astronaut Time">
<meta property="og:image" content="{OG}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{OG}">
<meta name="theme-color" content="#07081D">
<link rel="icon" href="/assets/favicon-helmet.png" type="image/png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="preconnect" href="https://use.typekit.net" crossorigin>
<link rel="stylesheet" href="https://use.typekit.net/aif8qoj.css">
<link rel="stylesheet" href="/assets/board.css?v=2026-12-22zu">
<link rel="stylesheet" href="/assets/market.css?v={ASSET_V}">
{extra}</head>"""


def display_name(c: dict) -> str:
    """The card's name without the number tcgcsv repeats in it (Mission Control's `title`)."""
    return str(c.get("title") or c.get("name") or "Card")


APP_V = "2026-12-30a"   # the app pages' assets (assets/home.css, chart.js, card.js); pages/home.py has its own
ON = ' class="on"'


def app_top() -> str:
    """The app's top bar on a card page: logo, a search that hands off to the homepage, the tabs."""
    # The jacknbauhs.com menu, as on the homepage (pages/home.py); keep the two in step.
    return ('<header class="site"><a class="site-mark" href="https://jacknbauhs.com/">JACK BAUHS</a><nav class="site-links" id="site-links" aria-label="Site"><a href="https://jacknbauhs.com/astronaut-time/">Astronaut Time</a><a href="/" class="on">Mission Control</a><a href="https://jacknbauhs.com/sell-your-collection/">Sell Your Cards</a><a href="https://jacknbauhs.com/film/">Film</a><a href="https://jacknbauhs.com/about/">About</a><a href="https://jacknbauhs.com/contact/">Contact</a></nav><button class="site-menu" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="site-links" onclick="var n=document.getElementById(\'site-links\'),o=n.classList.toggle(\'open\');this.setAttribute(\'aria-expanded\',o)"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg></button></header>'
            '<header class="top"><a class="brand" href="/" aria-label="Astronaut Time home"><img class="logo-px" src="/assets/logo-helmet.png" width="34" height="31" alt=""><span>ASTRONAUT TIME</span></a>'
            '<form class="search" action="/" method="get" role="search"><svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><circle cx="11" cy="11" r="7" '
            'fill="none" stroke="currentColor" stroke-width="2"/><path d="M20 20l-4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>'
            '<input name="q" type="search" placeholder="Search cards" autocomplete="off" aria-label="Search cards"></form>'
            '<nav class="tabs" aria-label="Views"><a href="/">Market</a><a href="/#sets">Sets</a><a href="/#movers">Movers</a>'
            '<a href="/graded.html">Graded</a><a href="/research.html#rip-ev">Rip EV</a></nav></header>')


def card_page(c: dict, ch: dict, same_set: list | None = None) -> str:
    """One card's page: art, price, changes and the chart, drawn by assets/card.js from the card's set file. The
    HTML holds only what changes when the card's name or set does (and the set's other cards), so the nightly
    data push doesn't rewrite 560 pages; the numbers come from data/market/sets/<set>.json, a few KB."""
    name, num, set_ = display_name(c), c.get("number") or "", c.get("set") or ""
    printing = c.get("printing") or ""
    label = " ".join(x for x in (name, num) if x)
    title = f"{label} {printing + ' ' if printing else ''}price history · {set_} · Astronaut Time"
    desc = (f"{label}{' (' + printing + ')' if printing else ''} from {set_}: TCGplayer market price, "
            f"7- and 30-day change and every stored price since Astronaut Time started tracking it.")
    url = f"{SITE}/pokemon/{c['slug']}.html"
    ld = {"@context": "https://schema.org", "@type": "Product", "name": f"{label} {set_}".strip(),
          "category": "Pokémon trading card", "url": url}
    if c.get("image"):
        ld["image"] = c["image"]
    year = str(c.get("released") or "")[:4]
    meta = " · ".join(esc(x) for x in (printing, c.get("rarity"), year) if x)
    big = str(c.get("image") or "").replace("_200w", "_400w")
    img = (f'<img src="{esc(big)}" alt="{esc(label)} card" width="400" height="558" fetchpriority="high">' if big else "")
    rel = [{"s": x["slug"], "t": display_name(x), "n": x.get("number") or "", "i": x.get("image") or ""}
           for x in (same_set or []) if x["slug"] != c["slug"]]
    data = json.dumps({"slug": c["slug"], "ss": c.get("set_slug") or "", "tcg": c.get("tcgplayer") or
                       f"https://www.tcgplayer.com/product/{c.get('id')}", "rel": rel},
                      ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    rng = "".join(f'<button data-r="{r}"{ON if r == "all" else ""}>{l}</button>'
                  for r, l in (("7", "7D"), ("30", "30D"), ("90", "90D"), ("all", "All")))
    kv = "".join(f'<div><div class="k">{k}</div><div class="v" id="{i}">—</div></div>'
                 for k, i in (("24h", "d1"), ("7d", "d7"), ("30d", "d30"), ("Since", "first")))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Astronaut Time">
<meta property="og:image" content="{OG}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{OG}">
<meta name="theme-color" content="#07081D">
<link rel="icon" href="/assets/favicon-helmet.png" type="image/png">
<link rel="preload" href="/share/fonts/geist-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/share/fonts/roboto-mono-latin-wght.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preconnect" href="https://use.typekit.net" crossorigin>
<link rel="stylesheet" href="https://use.typekit.net/aif8qoj.css">
<link rel="stylesheet" href="/assets/home.css?v={APP_V}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body class="cardpage" data-page="market-card" data-slug="{esc(c['slug'])}" data-set="{esc(c.get('set_slug'))}">
{app_top()}
<main class="cp">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="/">Market</a><span>/</span><a href="/#set={esc(c.get('set_slug'))}">{esc(set_)}</a></nav>
  <div class="cp-top">
    <div class="cp-art">{img}</div>
    <div class="cp-main">
      <h1>{esc(name)} <span class="num">{esc(num)}</span></h1>
      <div class="cp-meta">{esc(set_)}{' · ' + meta if meta else ''}</div>
      <div class="cp-px"><span class="num" id="px">—</span><span id="conf"></span></div>
      <div class="kv kv4">{kv}</div>
      <div class="rng">{rng}</div>
      <div class="chart" id="chart"></div>
      <div class="links"><a id="tcg" href="https://www.tcgplayer.com/product/{esc(c.get('id'))}" rel="nofollow noopener" target="_blank">TCGplayer ↗</a><a href="/how.html#confidence">How we price</a></div>
      <p class="empty" id="gone" hidden>Not on the board's index</p>
    </div>
  </div>
  <section class="cp-rel"{' hidden' if not rel else ''}><h2>{esc(set_)}</h2><div class="grid" id="rel"></div></section>
</main>
<footer class="foot"><span class="num" id="asof">Prices as of —</span><nav><a href="/">Market</a><a href="/research.html">Research</a><a href="/how.html">How we price</a></nav><span>Not financial advice</span></footer>
<script id="card-data" type="application/json">{data}</script>
<script src="/assets/chart.js?v={APP_V}" defer></script>
<script src="/assets/card.js?v={APP_V}" defer></script>
<script src="/assets/gradedtab.js?v={APP_V}" defer></script>
</body>
</html>
"""


def search_page(cards: list, ch: dict) -> str:
    url = f"{SITE}/pokemon/"
    desc = ("Search Pokémon card prices: TCGplayer market price, 7- and 30-day change and release date for every "
            "card Astronaut Time tracks, each with its full price history.")
    links = "\n".join(
        f'      <li><a href="/pokemon/{esc(c["slug"])}.html">{esc(display_name(c))} {esc(c.get("number") or "")}'
        f'{" · " + esc(c.get("printing")) if c.get("printing") else ""}</a> <span class="muted">{esc(c.get("set"))}</span></li>'
        for c in cards)
    return f"""{head("Pokémon card prices · Astronaut Time", desc, url)}
<body data-page="market-search">
{ch['sky']}

{ch['header']}

{MC_BAR}

<main id="main">
  <section class="block mk-search-block" aria-labelledby="search-h">
    <div class="block-head"><div><div class="kicker">Card prices</div><h1 id="search-h" class="mk-h1">Every card we track</h1>
      <p>TCGplayer's market price for each card, its 7- and 30-day change and its full stored history. Tick up to four to compare. <span id="mk-count"></span></p></div></div>
    <div class="mk-controls">
      <label class="mk-search"><span class="sr-only">Search</span><input id="mk-q" type="search" placeholder="Search a card, set or number" autocomplete="off"></label>
      <label class="mk-sort">Sort <select id="mk-sort">
        <option value="price">Price</option><option value="ch7">7-day change</option><option value="ch30">30-day change</option>
        <option value="released">Release date</option><option value="name">Name</option></select></label>
    </div>
    <div id="mk-compare" class="card mk-compare" hidden></div>
    <div class="card table-card"><table class="data mk-table">
      <thead><tr><th scope="col"><span class="sr-only">Compare</span></th><th scope="col">Card</th><th scope="col">Set</th><th scope="col">Released</th><th scope="col" class="num">Price</th><th scope="col" class="num">7d</th><th scope="col" class="num">30d</th></tr></thead>
      <tbody id="mk-body"></tbody></table>
      <div class="table-foot" id="mk-source"></div>
    </div>
    <noscript><ul class="mk-links">
{links}
    </ul></noscript>
  </section>
</main>

{ch['footer']}
<script src="/assets/market.js?v={ASSET_V}"></script>
</body>
</html>
"""


def sitemap(cards: list) -> str:
    urls = [f"  <url><loc>{SITE}/{p}</loc></url>" for p in STATIC_PAGES]
    for c in cards:
        lm = f"<lastmod>{esc(c['price_date'])}</lastmod>" if c.get("price_date") else ""
        urls.append(f"  <url><loc>{SITE}/pokemon/{esc(c['slug'])}.html</loc>{lm}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n")


NAV_PAGES = ("index.html", "card.html", "calls.html", "how.html")
NAV_LINK = '<a href="/pokemon/">Cards</a>'
_MARKET_LINK = re.compile(r'(<a href="(?:\./)?#moving"[^>]*>Market</a>)')


def with_nav(text: str) -> str:
    """The board page with a Cards link after Market in its Mission Control nav (once; unchanged when it has one)."""
    if NAV_LINK in text:
        return text
    return _MARKET_LINK.sub(lambda m: m.group(1) + NAV_LINK, text, count=1)


def plan() -> dict:
    """{path: text} for every file this would write."""
    if not INDEX.exists():
        return {}
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    cards = [c for c in idx.get("cards") or [] if SLUG_RE.match(str(c.get("slug") or ""))]
    ch = chrome()
    by_set = {}
    for c in cards:
        by_set.setdefault(c.get("set_slug"), []).append(c)
    out = {OUT / f"{c['slug']}.html": card_page(c, ch, by_set.get(c.get("set_slug"))) for c in cards}
    out[OUT / "index.html"] = search_page(cards, ch)
    out[ROOT / "sitemap.xml"] = sitemap(cards)
    for name in NAV_PAGES:      # the Cards link goes up with the first pages, never before
        p = ROOT / name
        if p.exists():
            out[p] = with_nav(p.read_text(encoding="utf-8"))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 when a page would change; write nothing")
    args = ap.parse_args(argv)
    files = plan()
    if not files:
        print("no data/market/index.json yet: nothing to build")
        return 0
    changed = [p for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    if args.check:
        print(f"{len(changed)} of {len(files)} files would change")
        return 1 if changed else 0
    for p in changed:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(files[p], encoding="utf-8")
    cards = sum(1 for p in files if p.parent == OUT and p.name != "index.html")
    print(f"card pages: {cards} cards, {len(changed)} files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
