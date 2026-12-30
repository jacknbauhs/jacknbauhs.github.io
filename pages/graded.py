"""Write graded.html, the board's Graded tab, from data/graded.json.

The ranking: each Pokémon's tracked PSA 10s, valued at the middle price of 30 days of checked sales times
CardVolume's PSA 10 count. Mission Control builds the file (agents/graded_cap.py) and leaves it empty when fewer
than ten cards qualify; this page then says so. It is the value of the tracked cards, never the market's, and
every card links to its CardVolume page.

The page also has room for the week's graded movers and one price chart per card. Those are PriceCharting's
prices, which Mission Control serves as pictures (assets/gradedtab.js asks for them); no price or percent from
them is ever written into this repo.

    python pages/graded.py            write graded.html
    python pages/graded.py --check    exit 1 when it would change
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRADED = ROOT / "data/graded.json"
INDEX = ROOT / "data/market/index.json"
OUT = ROOT / "graded.html"
ASSET_V = "2026-12-30a"   # bump when assets/home.css or assets/gradedtab.js change
ART = "https://tcgplayer-cdn.tcgplayer.com/product/{}_200w.jpg"
WIDE, PHONE = (1088, 600), (370, 600)   # the map's shape on a wide screen and on a phone
MAX_BLOCKS = 11       # past this, the smallest Pokémon share one block
WORDS = {3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}
INK_DARK, INK_LIGHT = "#07081D", "#FDEDD2"
COLORS = {
    "Arceus": "#E6D9A8", "Blastoise": "#4F8FD6", "Bulbasaur": "#6FC7A1", "Celebi": "#9BD36A", "Charizard": "#F0802E",
    "Charmander": "#F5A45B", "Darkrai": "#3A3442", "Deoxys": "#E8674A", "Dialga": "#4C7FB8", "Ditto": "#C9A0E0",
    "Dragonite": "#F2B04C", "Eevee": "#C89A62", "Espeon": "#D98BD0", "Flareon": "#EE6B3B", "Gardevoir": "#8FD8B4",
    "Gengar": "#7150BD", "Giratina": "#9C3F4C", "Glaceon": "#8FD6E8", "Greninja": "#3F6FB0", "Groudon": "#C8473B",
    "Gyarados": "#3E86C6", "Jirachi": "#F3DE6B", "Jolteon": "#F5D547", "Kyogre": "#2F63C0", "Latias": "#E0576B",
    "Latios": "#4D78D0", "Leafeon": "#8CC56A", "Lucario": "#4F7FBF", "Lugia": "#A9CDEB", "Magikarp": "#F08A4B",
    "Mew": "#F2A0C4", "Mewtwo": "#B79AD6", "Mimikyu": "#E3CF7A", "Palkia": "#C58BD0", "Pikachu": "#F4C430",
    "Psyduck": "#F2D060", "Raichu": "#F0A53A", "Rayquaza": "#2FAE74", "Reshiram": "#E9E4F0", "Snorlax": "#3F7F8C",
    "Squirtle": "#7EC3E6", "Sylveon": "#F5A9CF", "Togepi": "#F3E6C0", "Tyranitar": "#7FA56B", "Umbreon": "#414868",
    "Vaporeon": "#58B6DC", "Venusaur": "#4FA88A", "Wailord": "#4A72B8", "Zekrom": "#34373F", "Zoroark": "#8A3B45",
}
FALLBACK = ("#6E7FD6", "#D68A6E", "#6ED6A8", "#D66EB4", "#D6C96E", "#6EBED6")

E = html.escape


def ink(color: str) -> str:
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return INK_DARK if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.38 else INK_LIGHT


def color_of(name: str, i: int) -> str:
    return COLORS.get(name) or FALLBACK[i % len(FALLBACK)]


def big(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:,.2f}B"
    if v >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:,.0f}K"
    return f"${v:,.0f}"


def day(s) -> str:
    try:
        d = date.fromisoformat(str(s)[:10])
    except ValueError:
        return ""
    return f"{d:%b} {d.day}"


def chg(v) -> str:
    """A 30-day change, or nothing when there is none to show."""
    if v is None or abs(v) < 0.05:
        return ""
    return f'<span class="{"up" if v > 0 else "down"}">{"▲" if v > 0 else "▼"} {abs(v):,.1f}%</span>'


def change_of(cards: list):
    """A Pokémon's change in value over 30 days, when every one of its cards has a change."""
    if not cards or any(c.get("change_pct") is None or c["change_pct"] <= -100 for c in cards):
        return None
    now = sum(c["value"] for c in cards)
    then = sum(c["value"] / (1 + c["change_pct"] / 100) for c in cards)
    return (now / then - 1) * 100 if then else None


def strips(values: list, w: float, h: float) -> list:
    """Rectangles (x, y, w, h) in percent of the map for `values`, biggest first: rows across the map, top to
    bottom, each row taking blocks for as long as that keeps its blocks closer to square."""
    total = sum(values)
    if not total:
        return []
    areas = [v / total * w * h for v in values]

    def worst(row):
        thick = sum(row) / w
        return max(max(a / thick / thick, thick * thick / a) for a in row)

    rows, i = [], 0
    while i < len(areas):
        row, j = [areas[i]], i + 1
        while j < len(areas) and worst(row + [areas[j]]) <= worst(row):
            row.append(areas[j])
            j += 1
        rows.append(row)
        i = j
    while len(rows) > 1 and worst(rows[-2] + rows[-1]) < worst(rows[-1]):   # no thin sliver for a last row
        rows[-2:] = [rows[-2] + rows[-1]]
    out, y = [], 0.0
    for row in rows:
        thick, x = sum(row) / w, 0.0
        for a in row:
            out.append((x, y, a / thick, thick))
            x += a / thick
        y += thick
    return [(bx / w * 100, by / h * 100, bw / w * 100, bh / h * 100) for bx, by, bw, bh in out]


def art(pid, lazy=True) -> str:
    if pid is None:
        return '<span class="noart"></span>'
    return f'<img src="{ART.format(int(pid))}" alt=""{' loading="lazy"' if lazy else ""} decoding="async" width="63" height="88">'


def slug_id(name: str) -> str:
    return "mon-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "x")


def set_name(s) -> str:
    return re.sub(r"\s*[—–]\s*", ": ", str(s or ""))


def _norm(v) -> str:
    """A set's name without its code or series ('SWSH07: Evolving Skies' and 'Evolving Skies' are one set)."""
    return re.sub(r"[^a-z0-9]+", "", set_name(v).split(": ")[-1].lower())


def _lead(number) -> str:
    return str(number or "").split("/")[0].strip().lstrip("0").lower()


def board_cards(idx: dict) -> tuple[dict, dict]:
    """({product id: slug}, {(set, number): product id}) from the board's index. The second holds only the
    set-and-number pairs that name one product, for a ranked card the feed sends without its id."""
    pages, seen = {}, {}
    for c in idx.get("cards") or []:
        if c.get("id") is None or not re.fullmatch(r"[a-z0-9-]+", str(c.get("slug") or "")):
            continue
        pages.setdefault(c["id"], c["slug"])
        if _lead(c.get("number")):
            seen.setdefault((_norm(c.get("set")), _lead(c.get("number"))), set()).add(c["id"])
    return pages, {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def with_ids(g: dict, by_number: dict) -> dict:
    """The feed with a product id filled in where the board has exactly one card of that set and number."""
    for it in g.get("items") or []:
        for c in it.get("cards") or []:
            if c.get("id") is None:
                c["id"] = by_number.get((_norm(c.get("set")), _lead(c.get("number"))))
    return g


def card_li(c: dict, pages: dict) -> str:
    name = f'{E(str(c["name"]))} <span class="num">{E(str(c.get("number") or ""))}</span>'
    slug = pages.get(c.get("id"))
    if slug:
        name = f'<a href="/pokemon/{E(slug)}.html">{name}</a>'
    thin = '<em title="3 or 4 sales in 30 days">Thin</em>' if c.get("thin") else ""
    ev = [f'<span>{int(c["sales"])} sales to {day(c.get("last_sale"))}</span>']
    if chg(c.get("change_pct")):
        ev.append(f'<span>{chg(c["change_pct"])} in 30 days</span>')
    url = str(c.get("url") or "")
    if url.startswith("https://cardvolume.com/"):
        ev.append(f'<a href="{E(url)}" target="_blank" rel="noopener">CardVolume ↗</a>')
    return (f'<li><div class="gv-cn">{name}{thin}<small>{E(set_name(c.get("set")))}</small></div>'
            f'<div class="gv-math num">${c["price"]:,.0f} × {int(c["count"]):,} PSA 10s</div>'
            f'<div class="gv-ev">{"".join(ev)}</div></li>')


def ranking(g: dict, pages: dict) -> tuple[str, str]:
    """(the lede's sentence, the ranking section's HTML)."""
    items = [it for it in g.get("items") or [] if it.get("cards") and it.get("value")]
    total = g.get("total") or sum(it["value"] for it in items)
    if not items or not total:
        return ("", '<section id="ranking" aria-label="Ranking"><p class="gv-empty">No ranking today. It needs ten '
                    'tracked cards with enough checked PSA 10 sales, and it comes back when they have them.</p></section>')
    shown = items if len(items) <= MAX_BLOCKS else items[:MAX_BLOCKS - 1]
    rest = items[len(shown):]
    values = [it["value"] for it in shown] + ([sum(it["value"] for it in rest)] if rest else [])
    wide, phone = strips(values, *WIDE), strips(values, *PHONE)

    def place(i):
        (x, y, w, h), (xp, yp, wp, hp) = wide[i], phone[i]
        return (f"--x:{x:.3f}%;--xp:{xp:.3f}%;--y:{y:.3f}%;--yp:{yp:.3f}%;--w:{w:.3f}%;--wp:{wp:.3f}%;"
                f"--h:{h:.3f}%;--hp:{hp:.3f}%")

    blocks, rows = [], []
    for i, it in enumerate(items):
        name, cards = str(it["pokemon"]), sorted(it["cards"], key=lambda c: -c["value"])
        c, mid, ch = color_of(name, i), slug_id(str(it["pokemon"])), change_of(it["cards"])
        top = cards[0].get("id")
        if i < len(shown):
            arts = "".join(art(x["id"], lazy=False) for x in [x for x in cards if x.get("id") is not None][:3]) or art(None)
            move = (f'<small>{"▲" if ch > 0 else "▼"} {abs(ch):,.1f}%<i> in 30 days</i></small>'
                    if ch is not None and abs(ch) >= 0.05 else "")
            pid = f' data-pid="{int(top)}"' if top is not None else ""
            blocks.append(f'<a class="gb" href="#{mid}" data-mon="{mid}"{pid} style="{place(i)};--c:{c};--ink:{ink(c)};'
                          f'--n:{max(len(name), 3)}"><span class="gb-in"><em>#{i + 1}</em><span class="gb-art" '
                          f'aria-hidden="true">{arts}</span><b>{E(name)}</b><strong>{big(it["value"])}</strong>{move}</span></a>')
        n = len(cards)
        rows.append(f'<li><details class="gw" id="{mid}" style="--c:{c}"><summary><span class="gw-n num">{i + 1}</span>'
                    f'<span class="gw-art" aria-hidden="true">{art(next((x["id"] for x in cards if x.get("id") is not None), None))}</span><span class="gw-t"><b>{E(name)}</b>'
                    f'<small>{n} card{"" if n == 1 else "s"} · {it["value"] / total * 100:.0f}% share</small></span>'
                    f'<span class="gw-v"><b class="num">{big(it["value"])}</b><small>{chg(ch)}</small></span></summary>'
                    f'<ul class="gv-cards">{"".join(card_li(x, pages) for x in cards)}</ul></details></li>')
    if rest:
        blocks.append(f'<a class="gb gb-more" href="#rows" style="{place(len(shown))};--n:8"><span class="gb-in">'
                      f'<b>{len(rest)} more</b><strong>{big(values[-1])}</strong></span></a>')
    n_cards = int(g.get("cards") or sum(len(it["cards"]) for it in items))
    k = min(3, len(items))
    lede = (f'{E(str(items[0]["pokemon"]))} leads at {big(items[0]["value"])}. The top {k} hold '
            f'{sum(it["value"] for it in items[:k]) / total * 100:.0f}% of this ranking. It covers {n_cards} tracked '
            f'cards, not the whole market.')
    return (lede, f'<section id="ranking" aria-label="Ranking"><div class="gb-map">{"".join(blocks)}</div>'
                  f'<p class="gb-key">Block size is graded value, and ▲▼ is the price change over 30 days. Tap a block for '
                  f'its cards.</p><h2 class="gw-h">The exact numbers</h2><ol class="gw-list" id="rows">{"".join(rows)}</ol>'
                  f'<dialog class="gd" id="gd" aria-labelledby="gd-h"></dialog></section>')


def counted(g: dict) -> str:
    days = sorted(str(c["counted_on"]) for it in g.get("items") or [] for c in it.get("cards") or [] if c.get("counted_on"))
    if not days:
        return ""
    a, b = day(days[0]), day(days[-1])
    return (f" The counts are from {a}." if a == b else f" The counts are from {a} to {b}.") + " New slabs since then aren't in them."


def page(g: dict, pages: dict) -> str:
    as_of = day(g.get("as_of")) or "today"
    lede, rank = ranking(g, pages)
    window, least = int(g.get("window_days") or 30), int(g.get("min_sales") or 5)
    desc = "Pokémon ranked by the value of their tracked PSA 10 cards: checked sales times how many PSA 10s exist."
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Graded value · Astronaut Time</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="Graded value · Astronaut Time">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="https://board.jacknbauhs.com/graded.html">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Astronaut Time">
<meta property="og:image" content="https://board.jacknbauhs.com/assets/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#07081D">
<link rel="canonical" href="https://board.jacknbauhs.com/graded.html">
<link rel="icon" href="/assets/favicon-helmet.png" type="image/png">
<link rel="preload" href="/share/fonts/geist-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/share/fonts/roboto-mono-latin-wght.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preconnect" href="https://tcgplayer-cdn.tcgplayer.com">
<link rel="preconnect" href="https://use.typekit.net" crossorigin>
<link rel="stylesheet" href="https://use.typekit.net/aif8qoj.css">
<link rel="stylesheet" href="/assets/home.css?v={ASSET_V}">
</head>
<body>
<header class="site"><a class="site-mark" href="https://jacknbauhs.com/">JACK BAUHS</a><nav class="site-links" id="site-links" aria-label="Site"><a href="https://jacknbauhs.com/astronaut-time/">Astronaut Time</a><a href="/" class="on">Mission Control</a><a href="https://jacknbauhs.com/sell-your-collection/">Sell Your Cards</a><a href="https://jacknbauhs.com/film/">Film</a><a href="https://jacknbauhs.com/about/">About</a><a href="https://jacknbauhs.com/contact/">Contact</a></nav><button class="site-menu" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="site-links" onclick="var n=document.getElementById('site-links'),o=n.classList.toggle('open');this.setAttribute('aria-expanded',o)"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg></button></header>
<header class="top">
  <a class="brand" href="/" aria-label="Astronaut Time home"><img class="logo-px" src="/assets/logo-helmet.png" width="34" height="31" alt=""><span>ASTRONAUT TIME</span></a>
  <form class="search" action="/pokemon/" method="get" role="search"><svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M20 20l-4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><input name="q" type="search" placeholder="Search cards" autocomplete="off" aria-label="Search cards"></form>
  <nav class="tabs" aria-label="Views"><a href="/">Market</a><a href="/#sets">Sets</a><a href="/#movers">Movers</a><a href="/graded.html" class="on" aria-current="page">Graded</a><a href="/research.html#rip-ev">Rip EV</a></nav>
</header>
<main class="gv">
  <header class="gv-top"><div class="wk-eye">Tracked PSA 10s · CardVolume · {as_of}</div><h1 class="wk-title">Graded value</h1>
    <p>{lede or "Pokémon ranked by the value of their tracked PSA 10 cards."}</p></header>
  <nav class="gv-jump" aria-label="On this page"><a href="#ranking">Ranking</a><a href="#movers" id="mv-jump">Weekly movers</a><a href="#how">How it's counted</a></nav>
  {rank}
  <section id="movers" class="gv-movers" aria-labelledby="mv-h"><h2 class="wk-title" id="mv-h">Weekly graded movers</h2>
    <p id="mv-note">We save graded prices every night. Weekly movers show once there's a week of them.</p>
    <div id="mv-lists" hidden><h3 id="mv-up-h">Up</h3><div class="gr-grid" id="mv-up"></div><h3 id="mv-down-h">Down</h3><div class="gr-grid" id="mv-down"></div>
    <p class="gr-note">Prices are PriceCharting's estimates, seven days apart. PSA 10, or Grade 9 from any company when there's no PSA 10 price. Cards under $50, moves under 3% and jumps over 60% are left out.</p></div></section>
  <section id="how" class="gv-how" aria-labelledby="how-h"><h2 class="wk-title" id="how-h">How it's counted</h2>
    <dl><div><dt>Graded value</dt><dd>The middle price of a card's PSA 10 sales over {window} days, times how many PSA 10s exist. They couldn't all sell at that price at once.</dd></div>
    <div><dt>Which sales</dt><dd>Completed sales only, up to the card's newest one. {WORDS.get(least, least)} or more rank. Three or four rank and are marked thin. After 90 days with no sale, a card drops out.</dd></div>
    <div><dt>PSA 10 counts</dt><dd>PSA's counts as CardVolume reports them.{counted(g)}</dd></div></dl></section>
</main>
<footer class="foot"><span class="num">As of {as_of}</span><nav><a href="/">Market</a><a href="/research.html">Research</a><a href="/how.html">How we price</a></nav><span>Sales and counts: CardVolume. Not financial advice</span></footer>
<script src="/assets/gradedtab.js?v={ASSET_V}" defer></script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Write graded.html from data/graded.json.")
    ap.add_argument("--check", action="store_true", help="exit 1 when graded.html would change; write nothing")
    args = ap.parse_args()
    g = json.loads(GRADED.read_text(encoding="utf-8")) if GRADED.exists() else {}
    pages, by_number = board_cards(json.loads(INDEX.read_text(encoding="utf-8"))) if INDEX.exists() else ({}, {})
    g = with_ids(g, by_number)
    text = page(g, pages)
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    if text == old:
        print("graded.html unchanged")
        return 0
    if args.check:
        print("graded.html would change")
        return 1
    OUT.write_text(text, encoding="utf-8")
    print(f"graded.html written: {len(g.get('items') or [])} Pokémon, {g.get('cards') or 0} cards as of {g.get('as_of')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
