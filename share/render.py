#!/usr/bin/env python3
"""Share kit: turns the board's JSON into ready-to-post images.

Reads the same files the board reads (data/file.json, data/cards/*.json, data/flags.json,
data/calls.json, data/movers.json, data/meta.json), fills the templates in share/templates, and screenshots
each one with headless Chromium. Nothing on an image is typed in by hand: change the JSON,
run this again.

What it makes (share/out):
  file-<date>-cover.png            The File (Tue / Thu / Sat): every card in it and the flags headline
                                   (a market File: its TCGplayer moves as bars and the flags tally)
  file-<date>-<card>.png           one per card: the sales chart and the clean move (a card File only)
  flags-<date>-cover.png           "what got caught": every flagged record on one image
  flag-<sale date>-<card>-<label>.png   one per flagged record (hand-checked file and nightly feed)
  calls-<date>-cover.png           every call on the record, on one image
  call-<id>-<dated>.png            one per call (open, hit or miss)
  moving-<YYYY>-W<ww>.png          what's moving: the TCGplayer movers, named by ISO week (the Thursday market post)
  monday-<YYYY>-W<ww>.png          the Monday tile (1080x1080): the week's top 10 up and top 10 down, 7d and 30d change
  site/movers-web.png              the carousel cover for jacknbauhs.com: no slide count or Swipe, a "See the live board" line
  movers-<YYYY>-W<ww>-NN.png       the weekly movers carousel: a cover, one slide per mover (card, 30-day chart, 7-day
                                   change between 3-day medians), a closing slide
  og-board.png                     1200x630 link preview, also copied to assets/og.png
  site/tile-*.png                  four 1080x1080 tiles at stable names (file, flags, calls, next drop)
  site/latest-*.png                the newest file, flags, calls and moving images at stable names
  site/squarespace.md              ready-to-paste Markdown for jacknbauhs.com image blocks
  captions.md                      a caption and alt text for every image
  html/*.html                      the filled templates, open in a browser to tweak the look

The site/ files never change name, so an image block on jacknbauhs.com that points at
https://board.jacknbauhs.com/share/out/site/<name>.png shows the newest render without
anyone touching the site. .github/workflows/render.yml runs this after every data push.

Setup (once):  pip install jinja2 playwright  &&  playwright install chromium
Run:           python share/render.py                 (everything)
               python share/render.py --only calls    (file, flags, calls, moving, monday, movers, og or site)
               python share/render.py --html-only     (no screenshots, just the HTML)
               python share/render.py --scale 2       (2160x2700 images)
               python share/render.py --changed-only  (skip images whose filled HTML didn't change)
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import threading
import datetime as dt
import hashlib
import json
import math
import random
import re
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent  # the board repo
SHARE = ROOT / "share"
DATA = ROOT / "data"
FONTS = SHARE / "fonts"
SITE = "board.jacknbauhs.com"
OG_URL = f"https://{SITE}/assets/og.png"
# The renderer serves the board repo here while it screenshots: the Adobe Fonts kit (Abolition) only answers
# pages on the domains it lists, and localhost:8765 is one of them; a file:// page gets the fallback face.
RENDER_PORT = 8765

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]

# Sale Integrity labels, same words as assets/board.js.
LABELS = {
    "ORGANIC": ("Clean", "chip-ok", "okc", "#6EE7B7", "A real sale of the right card. Counts in full."),
    "BEST_OFFER": ("Best offer", "chip-info", "infoc", "#7DD3FC", "Shown at the accepted price, not the asking price."),
    "RELIST": ("Relist", "chip-warn", "warnc", "#FCD34D", "The same listing sold more than once. The first sale may not have gone through. Left out of the clean median."),
    "DUPLICATE": ("Duplicate", "chip-neutral", "neutralc", "#A69C8E", "One sale recorded twice. Counted once."),
    "DATA_ERROR": ("Doesn't belong", "chip-flag", "flagc", "#F472B6", "Wrong card, wrong grade, or a price no real copy sells for. Left out."),
    "EVENT_DRIVEN": ("Event", "chip-info", "infoc", "#7DD3FC", "A jump tied to news, like a reprint or a viral pull. Left out of the clean median."),
    "SUPPLY_SHOCK": ("Supply shock", "chip-warn", "warnc", "#FCD34D", "More copies selling while the price sits flat or falls."),
    "THIN_SPIKE": ("Thin spike", "chip-warn", "warnc", "#FCD34D", "Up on a handful of sales, with no volume behind it."),
    "SUSPECT_PUMP": ("Suspect pump", "chip-flag", "flagc", "#F472B6", "A spike with warning signs, like one seller doing most of the selling. Left out."),
    "SUSPECT_WASH": ("Suspect wash", "chip-flag", "flagc", "#F472B6", "The same slab selling in a loop, or bidding that looks staged. Left out."),
    "UNCONFIRMED": ("Unconfirmed", "chip-neutral", "neutralc", "#A69C8E", "No checked sales behind the move yet."),
}
# The File's stance: a closed set, same as assets/board.js. Any other value is not shown. A stance is a read, not advice.
STANCES = {"STRONG WATCH": "chip-accent", "WATCH": "chip-info", "NEUTRAL": "chip-neutral", "CAUTION": "chip-warn", "PASS": "chip-down"}
SLOTS = ("Tue story", "Thu market", "Sat build")
# What Mission Control's movers lists cover: window label -> (lowest price in $, smallest move in %). Keep in step with
# its config/board.py (MOVER_MIN_CENTS and MOVER_MIN_PCT for 7d; the one_day list for 1d).
MOVER_RULES = {"7d": (20, 5), "1d": (20, 3)}
# Both lists also leave out big unbacked jumps: a move with checked sales always shows; an Unconfirmed one only up to
# this size, only on a card that trades (its price changed on 3+ of the last 14 days) and only when TCGplayer's lowest
# listing moved the same way by at least a quarter as much; in the 7-day list its price also changed in the last 2 days.
# UNCONFIRMED_RULE says it in the one sentence the image's foot has room for. Keep in step with config/board.py and
# ONE_DAY, WEEK and ACTIVE in assets/board.js.
DAY_UNCONFIRMED_MAX_PCT = 40
WEEK_UNCONFIRMED_MAX_PCT = 60
UNCONFIRMED_MAX_PCT = {"7d": WEEK_UNCONFIRMED_MAX_PCT, "1d": DAY_UNCONFIRMED_MAX_PCT}
MOVING_ROWS = 7
# The Monday tile: the 7-day list's top rises and top falls, this many each, side by side on one 1080x1080 square
# (Mission Control keeps up to 10 each way in movers.json items since 2026-12-14, config/board.py MOVERS_PER_SIDE).
MONDAY_ROWS = 10
# Longest name and second line the Monday tile shows whole (characters; at 1080 px a half-width
# row cuts off a little past these). Longer, a trailing "(…)" moves from the name to the second line,
# and the second line drops its last parts (variant, then set) until it fits; CSS still clips the rest.
MONDAY_NAME_MAX = 24
MONDAY_LINE2_MAX = 40


def monday_lines(name, set_name=None, variant=None):
    """(name, line2) for a Monday row, shortened so neither line is cut off mid-word on the tile.
    'Kyogre (What's Your Favorite Stamp)', 'Miscellaneous Cards & Products', 'Holofoil'
    -> ('Kyogre', "What's Your Favorite Stamp")."""
    name = str(name)
    parts = [str(x) for x in (set_name, variant) if x]
    paren = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", name)
    if len(name) > MONDAY_NAME_MAX and paren:
        name = paren.group(1).strip()
        parts.insert(0, paren.group(2).strip())
    while len(parts) > 1 and len(" · ".join(parts)) > MONDAY_LINE2_MAX:
        parts.pop()
    return name, " · ".join(parts)
UNCONFIRMED_RULE = {
    "1d": "Unconfirmed: no checked sales; shown only if {cap}% or less, actively traded and the lowest listing agreed.",
    "7d": "Unconfirmed: no checked sales; shown only if ≤{cap}%, actively traded, low listing agreed, priced within 2 days.",
}
# The 7-day list's freshness rule (config/board.py WEEK_MAX_STALE_DAYS), for the pre-post check in captions.md.
WEEK_MAX_STALE_DAYS = 2
# On a mover, a label speaks to the move, so two read differently than on a single sale.
MOVER_MEANINGS = {"ORGANIC": "the sales checked in the window hold up.", "UNCONFIRMED": "no checked sales speak to the move yet."}
# A market File ("kind": "market" in file.json): TCGplayer price moves instead of a graded card's sales. Its cover shows
# this many rows as bars and its flags cover lists this many moves, one line each; the board shows them all.
MARKET_ROWS = 6
MARKET_FLAG_ROWS = 15
# Its flags are moves no checked sale backs yet; some may be real, so nothing about them says "caught" or "fake".
MARKET_FLAGS_TITLE = "What we couldn't confirm"
POST_W, POST_H = 1080, 1350
OG_W, OG_H = 1200, 630
TILE = 1080
SITE_URL = f"https://{SITE}/share/out/site"
# The newest render of each kind is copied to share/out/site/latest-<kind>.png, a name that never changes.
LATEST = (("file", "file-*-cover.png", "file cover"), ("flags", "flags-*-cover.png", "flags cover"),
          ("calls", "calls-*-cover.png", "calls cover"), ("moving", "moving-*.png", "What's moving image"),
          ("monday", "monday-*.png", "Monday movers tile"), ("movers", "movers-*-01.png", "weekly movers carousel cover"))


CAROUSEL_EACH_WAY = 5  # the weekly movers carousel: this many rises and this many falls, one slide each
# The carousel keeps to the AT logo's four colors (cream #FDEDD2, purple #55109A, navy #07081D, sand #DEAF6D) except rises and falls:
# the board's green and red, so a move reads at a glance (Jack put them back, 2026-12-22); everything else stays in logo colors.
MOVERS_UP, MOVERS_DOWN = "#34D399", "#F87171"


def card_image(pid) -> str:
    return f"https://tcgplayer-cdn.tcgplayer.com/product/{pid}_in_1000x1000.jpg" if pid else ""


def _price_on(series, day: dt.date):
    """The stored market price in force on a day (a point is stored only when the price changed)."""
    before = [p for d, p in series if parse_date(d) <= day]
    return before[-1] if before else None


def week_ends(series, end_day: dt.date):
    """(start, end): the medians of the market price over the 3 days ending a week before end_day and ending on it,
    the board's 7-day rule (config/board.py WEEK_SMOOTH_DAYS). None when the history doesn't reach back."""
    import statistics
    ends = []
    for back in (7, 0):
        vals = [_price_on(series, end_day - dt.timedelta(days=back + i)) for i in range(3)]
        if None in vals:
            return None
        ends.append(statistics.median(vals))
    return tuple(ends)


def mover_chart(series, end_day: dt.date, up: bool, last: dict, W: int = 480, H: int = 568) -> str:
    """The card's TCGplayer market price over the last 30 days as a step line (a price holds until it changes), the
    last 7 days shaded, the latest price marked."""
    first_day = end_day - dt.timedelta(days=30)
    pts = [(parse_date(d), p) for d, p in series if parse_date(d) <= end_day]
    if not pts:
        return ""
    start = _price_on(series, first_day)
    inside = [(d, p) for d, p in pts if d > first_day]
    path = ([(first_day, start)] if start is not None else []) + inside
    if not path:
        path = [pts[-1]]
    path = path + [(end_day, path[-1][1])]
    lo, hi = min(p for _, p in path), max(p for _, p in path)
    if hi - lo < max(hi * 0.04, 0.5):
        lo, hi = lo - max(hi * 0.02, 0.25), hi + max(hi * 0.02, 0.25)
    pad = (hi - lo) * 0.14
    lo, hi = max(lo - pad, 0), hi + pad
    L, R, T, B = 86, 30, 70, 64
    span_days = max((end_day - path[0][0]).days, 1)
    def x(d): return L + (W - L - R) * ((d - path[0][0]).days / span_days)
    def y(p): return T + (H - T - B) * (1 - (p - lo) / (hi - lo))
    col = MOVERS_UP if up else MOVERS_DOWN
    out = [f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           f'<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{col}" stop-opacity="0.32"/>'
           f'<stop offset="1" stop-color="{col}" stop-opacity="0"/></linearGradient></defs>']
    wx = x(end_day - dt.timedelta(days=7))
    out.append(f'<rect x="{wx:.1f}" y="{T - 18}" width="{W - R - wx:.1f}" height="{H - B - T + 18}" fill="rgba(253,237,210,0.06)" stroke="rgba(85,16,154,0.9)" stroke-dasharray="6 6"/>')
    out.append(f'<text x="{(wx + W - R) / 2:.1f}" y="{T - 26}" text-anchor="middle" font-family="Roboto Mono" font-size="17" fill="#DEAF6D" letter-spacing="1.5">7 DAYS</text>')
    raw = (hi - lo) / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    ticks = [k * step for k in range(math.ceil(lo / step), math.floor(hi / step) + 1)]
    for v in ticks:
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="rgba(85,16,154,0.55)"/>')
        out.append(f'<text x="{L - 12}" y="{y(v) + 6:.1f}" text-anchor="end" font-family="Roboto Mono" font-size="17" fill="#CFC3AE">{money_short(v) if v >= 1000 else money(v)}</text>')
    d = f"M{x(path[0][0]):.1f} {y(path[0][1]):.1f}"
    for (d0, p0), (d1, p1) in zip(path, path[1:]):
        d += f" H{x(d1):.1f} V{y(p1):.1f}"
    out.append(f'<path d="{d} V{H - B} H{x(path[0][0]):.1f} Z" fill="url(#fill)"/>')
    out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="4" stroke-linejoin="round"/>')
    lp = last.get("price") if last else None
    if lp is not None:
        out.append(f'<rect x="{x(end_day) - 8:.1f}" y="{y(lp) - 8:.1f}" width="16" height="16" fill="{col}" stroke="#FDEDD2" stroke-width="3"/>')
        ty = y(lp) - 20 if y(lp) > T + 30 else y(lp) + 36
        out.append(f'<text x="{x(end_day) - 4:.1f}" y="{ty:.1f}" text-anchor="end" font-family="Geist" font-weight="600" font-size="26" fill="#FDEDD2">{money(lp)}</text>')
    out.append(f'<text x="{L}" y="{H - 22}" font-family="Roboto Mono" font-size="17" fill="#A69C8E">{fmt_date(path[0][0].isoformat())}</text>')
    out.append(f'<text x="{W - R}" y="{H - 22}" text-anchor="end" font-family="Roboto Mono" font-size="17" fill="#A69C8E">{fmt_date(end_day.isoformat())}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------- helpers ----------
def post_checks(movers: dict | None, meta: dict | None, today: dt.date) -> list[str]:
    """What to know before posting today's movers, as lines for the top of
    captions.md: whether any move has a checked sale behind it, how old the
    prices are, and any 7-day row whose price is older than the list allows
    (a sign the Mission Control deploy is behind). Plain facts; an empty
    board reads as such."""
    movers, meta = movers or {}, meta or {}
    out = []
    as_of = movers.get("as_of")
    tcg = next((x.get("as_of") for x in meta.get("sources") or [] if x.get("id") == "tcgcsv"), None) or as_of
    if tcg:
        age = (today - parse_date(tcg)).days
        out.append(f"{'⚠️' if age > 2 else '✅'} Prices are from {fmt_date_year(tcg)}"
                   + (f", {age} days old: don't call them today's." if age > 2 else "."))
    for key, name in (("items", "7-day list"), ("one_day", "since-yesterday list")):
        rows = [m for m in movers.get(key) or [] if isinstance(m, dict)]
        if not rows:
            out.append(f"• The {name} is empty: nothing passed the rules. Say so, or skip the movers post.")
            continue
        unc = sum(1 for m in rows if m.get("label") == "UNCONFIRMED")
        if unc == len(rows):
            out.append(f"⚠️ All {len(rows)} on the {name} are unconfirmed: no checked sale behind any. Keep "
                       "\"unconfirmed\" in the post and call them price moves, not sales.")
        else:
            out.append(f"✅ {len(rows) - unc} of {len(rows)} on the {name} have checked sales behind them"
                       + (f"; {unc} are unconfirmed and must say so." if unc else "."))
        if key == "items" and as_of:
            old = [m.get("name") for m in rows if m.get("label") == "UNCONFIRMED" and (m.get("last") or {}).get("date")
                   and (parse_date(as_of) - parse_date(m["last"]["date"])).days > WEEK_MAX_STALE_DAYS]
            if old:
                out.append(f"⚠️ {len(old)} unconfirmed 7-day row(s) carry a price older than {WEEK_MAX_STALE_DAYS} days "
                           f"({', '.join(map(str, old[:3]))}): Mission Control may not have deployed the 2026-10-13 rules. "
                           "Don't post them.")
    return out


def load(name: str):
    p = DATA / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def parse_date(s) -> dt.date:
    return dt.date.fromisoformat(str(s)[:10])


def fmt_date(s) -> str:
    d = parse_date(s)
    return f"{MONTHS[d.month - 1]} {d.day}"


def fmt_date_year(s) -> str:
    d = parse_date(s)
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def month_name(key: str) -> str:
    return MONTHS_LONG[int(key[5:7]) - 1]


def money(n) -> str:
    if n is None:
        return "—"
    whole = abs(n - round(n)) < 0.005
    return f"${n:,.0f}" if whole else f"${n:,.2f}"


def money_short(n) -> str:
    if n >= 1000:
        k = round(n / 100) / 10
        return f"${k:,.0f}k" if k == int(k) else f"${k:,.1f}k"
    return money(n)


def pct(n, digits=0) -> str:
    if n is None:
        return "—"
    sign = "+" if n > 0 else ("−" if n < 0 else "")
    return f"{sign}{abs(n):.{digits}f}%"


def slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return s or "x"


def label_info(label: str):
    if label in LABELS:
        return LABELS[label]
    text = str(label or "").lower().replace("_", " ").capitalize()
    return (text, "chip-neutral", "neutralc", "#A69C8E", "")


def sentence(t: str) -> str:
    t = str(t or "").strip()
    if not t:
        return ""
    t = t[0].upper() + t[1:]
    return t if t[-1] in ".!?" else t + "."


def change_months(card: dict):
    """The two monthly_clean keys the card's change_pct compares, read from its change_label
    ("June to September, clean median"). Falls back to the first and last months."""
    keys = list(card.get("monthly_clean", {}).keys())
    label = str(card.get("change_label", "")).lower()
    found = []
    for word in re.findall(r"[a-z]+", label):
        for i, m in enumerate(MONTHS_LONG):
            if word == m.lower() or word == MONTHS[i].lower() or word == "sept" and i == 8:
                key = next((k for k in keys if int(k[5:7]) == i + 1), None)
                if key and key not in found:
                    found.append(key)
    if len(found) >= 2:
        return found[0], found[-1]
    return (keys[0], keys[-1]) if keys else (None, None)


def sky(w: int, h: int, seed: int = 7) -> str:
    """The share kit's starfield, sized to the frame: two soft nebula glows in the logo colors, a dense field of
    small stars, a few bright four-point stars, and two orbits with a small ringed planet. Everything sits behind
    the text and stays dim enough to read over. Same seed, same sky, every run."""
    rnd = random.Random(seed)
    cx, cy = w * 0.7, h * 0.22
    parts = [f'<svg class="sky" width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">',
             '<defs>'
             '<radialGradient id="neb1"><stop offset="0" stop-color="#55109A" stop-opacity="0.42"/>'
             '<stop offset="0.55" stop-color="#55109A" stop-opacity="0.12"/><stop offset="1" stop-color="#55109A" stop-opacity="0"/></radialGradient>'
             '<radialGradient id="neb2"><stop offset="0" stop-color="#DEAF6D" stop-opacity="0.10"/>'
             '<stop offset="1" stop-color="#DEAF6D" stop-opacity="0"/></radialGradient>'
             '<radialGradient id="glint"><stop offset="0" stop-color="#FDEDD2" stop-opacity="0.9"/>'
             '<stop offset="1" stop-color="#FDEDD2" stop-opacity="0"/></radialGradient>'
             '</defs>']
    # nebula glows: purple top right, faint sand bottom left
    parts.append(f'<ellipse cx="{w * 0.86:.0f}" cy="{h * 0.08:.0f}" rx="{w * 0.62:.0f}" ry="{h * 0.36:.0f}" fill="url(#neb1)"/>')
    parts.append(f'<ellipse cx="{w * 0.08:.0f}" cy="{h * 0.92:.0f}" rx="{w * 0.55:.0f}" ry="{h * 0.3:.0f}" fill="url(#neb2)"/>')
    # orbits, the outer one dashed, and a small ringed planet riding the inner one
    parts.append(f'<ellipse cx="{cx:.0f}" cy="{cy:.0f}" rx="{w * 0.48:.0f}" ry="{h * 0.11:.0f}" fill="none" '
                 f'stroke="rgba(155,106,214,0.26)" stroke-width="1.6" transform="rotate(-8 {cx:.0f} {cy:.0f})"/>')
    parts.append(f'<ellipse cx="{cx:.0f}" cy="{cy:.0f}" rx="{w * 0.66:.0f}" ry="{h * 0.17:.0f}" fill="none" '
                 f'stroke="rgba(155,106,214,0.14)" stroke-width="1.2" stroke-dasharray="3 9" transform="rotate(-8 {cx:.0f} {cy:.0f})"/>')
    import math
    rot = math.radians(-8)

    def on_orbit(deg):
        px, py = cx + w * 0.48 * math.cos(math.radians(deg)), cy + h * 0.11 * math.sin(math.radians(deg))
        return (cx + (px - cx) * math.cos(rot) - (py - cy) * math.sin(rot),
                cy + (px - cx) * math.sin(rot) + (py - cy) * math.cos(rot))
    # the point on the upper arc that sits in the right-hand margin, clear of the kicker and the text
    qx, qy = min((on_orbit(d) for d in range(-90, 1)), key=lambda q: abs(q[0] - (w - 30)))
    parts.append(f'<g transform="translate({qx:.0f} {qy:.0f})" opacity="0.8">'
                 f'<circle r="9" fill="#2A1660" stroke="#9B6AD6" stroke-width="1.5"/>'
                 f'<ellipse rx="17" ry="4.5" fill="none" stroke="#DEAF6D" stroke-width="1.4" transform="rotate(-18)"/></g>')
    # the star field: many faint, some medium
    n = int(110 * (w * h) / (1080 * 1350))
    for _ in range(max(n, 40)):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.choice([0.6, 0.7, 0.8, 0.8, 1.0, 1.0, 1.2, 1.5])
        o = rnd.choice([0.18, 0.25, 0.3, 0.4, 0.5, 0.65])
        fill = "#DEAF6D" if rnd.random() < 0.12 else "#FDEDD2"
        parts.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" opacity="{o}"/>')
    # a few bright four-point stars with a soft glow, kept near the edges
    for _ in range(5):
        x = rnd.choice([rnd.randint(14, 44), rnd.randint(w - 44, w - 14)])  # the side margins, clear of the text
        y = rnd.randint(int(h * 0.05), int(h * 0.95))
        L = rnd.choice([7, 9, 12])
        parts.append(f'<g transform="translate({x} {y})" opacity="0.75"><circle r="{L * 1.4}" fill="url(#glint)" opacity="0.35"/>'
                     f'<path d="M0 {-L}L1.2 -1.2L{L} 0L1.2 1.2L0 {L}L-1.2 1.2L{-L} 0L-1.2 -1.2Z" fill="#FDEDD2"/></g>')
    parts.append("</svg>")
    return "".join(parts)


def count_word(n: int) -> str:
    return {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}.get(n, str(n))


def stance_of(src: dict):
    """The stance chip for a file or card, or None when it has none or one outside the closed set."""
    key = re.sub(r"\s+", " ", str(src.get("stance") or "")).strip().upper()
    return {"text": key, "chip": STANCES[key]} if key in STANCES else None


def story_of(src: dict) -> list:
    """Why now, what could break it, what we're watching: the labeled lines a file or card has, in that order."""
    rows = [("Why now", src.get("why_now")), ("What could break it", src.get("risk")), ("What we're watching", src.get("what_to_watch"))]
    return [{"label": label, "text": sentence(t)} for label, t in rows if isinstance(t, str) and t.strip()]


def is_market(f) -> bool:
    """A market File is about TCGplayer price moves: no featured card, no card files, no 130point sales.
    A file.json without "kind" is a card File and renders as it always has."""
    return str((f or {}).get("kind") or "").strip().lower() == "market"


def is_auto(f) -> bool:
    """A File Mission Control wrote from the nightly feed, between the hand-written ones (file.json "selection")."""
    return str((f or {}).get("selection") or "").strip() == "AUTO_SELECTED"


def market_rows(f: dict) -> list:
    return [r for r in f.get("rows") or [] if isinstance(r, dict) and str(r.get("name") or "").strip()
            and isinstance(r.get("change_pct"), (int, float))]


def date_span(dates, year: bool = True) -> str:
    """"Oct 2 to Oct 4, 2026" (or the one date) for a list of YYYY-MM-DD dates; year=False leaves the year off."""
    ds = sorted({str(d)[:10] for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d or "")[:10])})
    if not ds:
        return ""
    a, b = ds[0], ds[-1]
    end = fmt_date_year(b) if year else fmt_date(b)
    if a == b:
        return end
    return f"{fmt_date(a) if a[:4] == b[:4] or not year else fmt_date_year(a)} to {end}"


def market_window(rows) -> str:
    """A market File's window: "7d" when every row is a 7-day move (its window_label, as movers.json has it), else "1d",
    which is how every market File read before the 7-day list (rows without window_label are one-day moves)."""
    return "7d" if rows and all(str(r.get("window_label") or "").strip() == "7d" for r in rows) else "1d"


# How a market File says its window: the adjective for its moves and the phrase after a change.
MARKET_WINDOW_WORDS = {"1d": {"adj": "one-day", "span": "in a day"}, "7d": {"adj": "7-day", "span": "in 7 days"}}


def market_span(rows, year: bool = False) -> str:
    """The days a market File's moves cover: its rows' last dates ("Oct 2 to Oct 4"), and for 7-day moves the week's start
    too ("Sep 28 to Oct 5"), since every row of a 7-day File compares against the same day a week back."""
    dates = [(r.get("last") or {}).get("date") for r in rows]
    if not rows or market_window(rows) == "7d":
        dates += [(r.get("prev") or {}).get("date") for r in rows]
    return date_span(dates, year=year)


def tally_of(f) -> str:
    """The File's flags tally as it shows it ("15 of 30"), or "" when it has none."""
    head = ((f or {}).get("flags") or {}).get("headline") or {}
    return f"{head['value']} of {head['of']}" if head.get("value") is not None and head.get("of") is not None else ""


def tone(v, f) -> str:
    """How a figure reads, the same rule as tone() in assets/board.js: a signed percentage is up or down,
    the File's flags tally is a flag, anything else is plain."""
    v = str(v or "").strip()
    if re.match(r"\+\d", v):
        return "up"
    if re.match(r"[\u2212-]\d", v):
        return "down"
    return "flagc" if v and v == tally_of(f) else ""


def split_figure(v):
    """"15 of 30" -> ("15", "of 30"), so the number and its "of" can sit at two sizes; anything else stays whole."""
    m = re.fullmatch(r"(\S+)\s+(of\s+.+)", str(v or "").strip())
    return (m.group(1), m.group(2)) if m else (str(v or "").strip(), "")


def market_hero(f: dict, rows: list):
    """A market File's hero title, figure and note: file.json "hero", else the headline and the first row's change."""
    hero = f.get("hero") if isinstance(f.get("hero"), dict) else {}
    title = str(hero.get("title") or "").strip() or str(f.get("headline") or "").strip() or str(f.get("title") or "")
    value = str(hero.get("value") or "").strip() or (pct(rows[0]["change_pct"], 1) if rows else "")
    span = MARKET_WINDOW_WORDS[market_window(rows)]["span"]
    note = str(hero.get("note") or "").strip() or ("" if hero.get("value") or not rows else f"{span}, {rows[0]['name']}")
    return title, value, note


def big_size(v) -> str:
    """The tile's big figure steps down a size as it gets longer, so "+235.6%" fits the frame like "+62%" does."""
    n = len(str(v))
    return "" if n <= 5 else "md" if n <= 7 else "sm"


def esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


# ---------- the sales chart (a port of salesChart in assets/board.js, sized for the post) ----------
def sales_chart(card: dict, W: int = 936, H: int = 430, highlight=None) -> str:
    """highlight: (date, price) of one sold record to ring and label."""
    L, R, T, B = 96, 30, 48, 58
    start = parse_date(card["window"]["start"]).toordinal()
    end = parse_date(card["window"]["end"]).toordinal()
    in_scale = [s["price"] for s in card["sales"] if (s.get("weight") or 0) > 0]
    lo, hi = min(in_scale), max(in_scale)
    step = 10000 if hi - lo > 20000 else 5000
    y_min = max(0, math.floor((lo * 0.9) / step) * step)
    y_max = math.ceil((hi * 1.06) / step) * step

    def x(iso):
        return L + (parse_date(iso).toordinal() - start) * (W - L - R) / (end - start)

    def y(v):
        return T + (y_max - v) * (H - T - B) / (y_max - y_min)

    mono = 'font-family="Roboto Mono, ui-monospace, monospace"'
    keys = list(card["monthly_clean"].keys())
    first, last = card["monthly_clean"][keys[0]], card["monthly_clean"][keys[-1]]
    alt = (f'{card["name"]} {card["tier"]}: every sold record from {fmt_date(card["window"]["start"])} with the clean '
           f'monthly median, from {money(first)} to {money(last)}. Flagged sales are marked.')
    out = [f'<svg class="chart" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(alt)}">']

    v = y_min
    while v <= y_max:
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="rgba(85,16,154,0.55)"/>')
        out.append(f'<text x="{L - 14}" y="{y(v) + 6:.1f}" text-anchor="end" font-size="18" fill="#A69C8E" {mono}>${v / 1000:g}k</text>')
        v += step

    d = parse_date(card["window"]["start"]).replace(day=1)
    end_date = parse_date(card["window"]["end"])
    while d <= end_date:
        mid = d.replace(day=15).isoformat()
        out.append(f'<text x="{x(mid):.1f}" y="{H - 18}" text-anchor="middle" font-size="18" fill="#A69C8E" letter-spacing="1.5" {mono}>'
                   f'{MONTHS[d.month - 1].upper()}</text>')
        if d.isoformat() != card["window"]["start"]:
            out.append(f'<line x1="{x(d.isoformat()):.1f}" x2="{x(d.isoformat()):.1f}" y1="{T}" y2="{H - B}" '
                       f'stroke="rgba(253,237,210,0.08)" stroke-dasharray="2 6"/>')
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)

    if card.get("event"):
        ex = x(card["event"]["date"])
        out.append(f'<line x1="{ex:.1f}" x2="{ex:.1f}" y1="{T - 10}" y2="{H - B}" stroke="#DEAF6D" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{ex - 10:.1f}" y="{T + 8}" text-anchor="end" font-size="17" fill="#DEAF6D" {mono}>'
                   f'{fmt_date(card["event"]["date"]).upper()} · REPRINT ON SHELVES</text>')

    hl_month = str(highlight[0])[:7] if highlight else None
    for m, val in card["monthly_clean"].items():
        ms = dt.date(int(m[:4]), int(m[5:7]), 1)
        me = (ms.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        xs = L + (max(ms.toordinal(), start) - start) * (W - L - R) / (end - start)
        xe = L + (min(me.toordinal(), end) - start) * (W - L - R) / (end - start)
        yy = y(val)
        out.append(f'<line x1="{xs + 5:.1f}" x2="{xe - 5:.1f}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#9B6AD6" stroke-width="5" stroke-linecap="round"/>')
        if m != hl_month:  # the ringed record's month carries its clean median in the ring label instead
            out.append(f'<text x="{(xs + xe) / 2:.1f}" y="{yy - 14:.1f}" text-anchor="middle" font-size="18" fill="#DEAF6D" {mono} '
                       f'paint-order="stroke" stroke="#07081D" stroke-width="6">{money_short(val)}</text>')

    floor_y = H - B - 8
    for s in card["sales"]:
        cx = x(s["date"])
        off = s["price"] < y_min
        cy = floor_y if off else y(s["price"])
        lab = s.get("label")
        color = {"DATA_ERROR": "#F472B6", "RELIST": "#FCD34D", "DUPLICATE": "#A69C8E"}.get(lab, "#FDEDD2")
        clean = lab == "ORGANIC"
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{6 if clean else 8}" fill="{"#07081D" if clean else color}" '
                   f'stroke="{color}" stroke-width="2.5"/>')
        hit = highlight and s["date"] == highlight[0] and abs(s["price"] - highlight[1]) < 0.01
        if off and not hit:
            near_right = cx > W - R - 150
            out.append(f'<text x="{cx - 14 if near_right else cx + 13:.1f}" y="{cy + 6:.1f}" text-anchor="{"end" if near_right else "start"}" '
                       f'font-size="16" fill="#F9A8D4" {mono}>↓ {money(s["price"])}</text>')
        if hit:
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="17" fill="none" stroke="{color}" stroke-width="2.5" stroke-dasharray="4 4"/>')
            label = f'THIS RECORD · {money(s["price"])}' + (" (OFF THE CHART)" if off else "")
            if hl_month in card["monthly_clean"]:
                label += f' · CLEAN {MONTHS[int(hl_month[5:7]) - 1].upper()} {money_short(card["monthly_clean"][hl_month])}'
            half = len(label) * 10.3 / 2
            tx = min(max(cx, L + half), W - R - half)
            ty = cy - 30 if cy - 30 > T + 26 else cy + 42
            out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="17" fill="{color}" {mono} '
                       f'paint-order="stroke" stroke="#07081D" stroke-width="6">{label}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------- build the pages ----------
class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Kit:
    def __init__(self, out: Path, scale: int):
        self.out = out
        self.html_dir = out / "html"
        self.html_dir.mkdir(parents=True, exist_ok=True)
        self.scale = scale
        self.env = Environment(loader=FileSystemLoader(str(SHARE / "templates")),
                               autoescape=select_autoescape(["html"]))
        self.pages: list[dict] = []      # {name, html, png, w, h, caption, alt}

    def page(self, template: str, name: str, ctx: dict, caption: str, alt: str, w=POST_W, h=POST_H):
        ctx = dict(ctx)
        ctx.setdefault("title", name)
        html_path = self.html_dir / f"{name}.html"
        html_path.parent.mkdir(parents=True, exist_ok=True)
        # Relative, so the filled HTML finds the fonts both from the local server and opened as a file.
        fonts_rel = os.path.relpath(FONTS, html_path.parent).replace(os.sep, "/")
        ctx["fonts"] = fonts_rel
        assets_rel = os.path.relpath(ROOT / "assets", html_path.parent).replace(os.sep, "/")
        ctx["assets"] = assets_rel
        ctx["sky"] = sky(w, h)
        html = self.env.get_template(template).render(**ctx)
        html_path.write_text(html, encoding="utf-8")
        # The hash ignores the fonts path, so the same data renders to the same hash on any machine.
        digest = hashlib.sha256(html.replace(fonts_rel, "FONTS").replace(assets_rel, "ASSETS").encode("utf-8")).hexdigest()
        self.pages.append({"name": name, "html": html_path, "png": self.out / f"{name}.png",
                           "w": w, "h": h, "caption": caption, "alt": alt, "hash": digest})

    # --- site tiles: four square images at stable names, for image blocks on jacknbauhs.com ---
    def build_site(self):
        (self.out / "site").mkdir(parents=True, exist_ok=True)
        f = load("file.json") or {}
        as_of = f.get("as_of") or f.get("pulled")
        self.site_alts: dict[str, str] = {}

        def tile(name, kicker, tag, tag_class, ctx, alt):
            ctx = dict(ctx, frame_class="tile", kicker=kicker, tag=tag, tag_class=tag_class)
            self.page("tile.html", f"site/{name}", ctx, caption="", alt=alt, w=TILE, h=TILE)
            self.site_alts[name] = alt

        # 1. The File: the featured card's clean move (a market File: its own figure, see market_tile).
        featured = f.get("featured")
        row = next((r for r in f.get("rows", []) if r.get("id") == featured), None) or (f.get("rows") or [None])[0]
        mtile = self.market_tile(f) if is_market(f) and as_of else None
        if mtile:
            # Dated by its moves, as the cover is: its figures come from more than one day, none of them as_of itself.
            span = market_span(market_rows(f))
            tile("tile-file", "The File", f"TCGplayer · {span or fmt_date(as_of)}", "", mtile[0], alt=mtile[1])
        elif row and as_of and not is_market(f):
            up = (row.get("change_pct") or 0) >= 0
            tile("tile-file", "The File", f"130point · {fmt_date(as_of)}", "",
                 {"eyebrow": f"{row['name']} {row['tier']}", "big": pct(row.get("change_pct")),
                  "big_class": "up" if up else "down",
                  "l1": sentence(row.get("window_label", "")),
                  "l2": f"{row.get('sales')} sold records, {row.get('flagged')} kept out. "
                        + (f"{row['note']}." if row.get("note") else "")},
                 alt=f"The File: {row['name']} {row['tier']}, {pct(row.get('change_pct'))} on the clean median "
                     f"({row.get('window_label', '')}). {row.get('sales')} sold records, {row.get('flagged')} kept out.")
        elif is_market(f) and as_of:
            # A market File with no rows (a quiet week on the nightly File): say so, not the placeholder.
            hl = str(f.get("headline") or f.get("title") or "").strip()
            tile("tile-file", "The File", f"TCGplayer · {fmt_date(as_of)}", "",
                 {"eyebrow": hl, "big": "0", "big_size": "", "l1": "No move passed the board's 7-day rule this week.",
                  "l2": sentence(f.get("dek")) or ""},
                 alt=f"The File on the Astronaut Time board: {sentence(hl)} No move passed the board's 7-day rule this week.")
        else:
            tile("tile-file", "The File", "Card Market", "",
                 {"eyebrow": "Every sale checked before it counts", "big": "—", "big_size": "md",
                  "l1": "The file starts with the first hand-checked card.", "l2": ""},
                 alt="The File on the Astronaut Time board starts with the first hand-checked card.")

        # 2. What got caught: the hand-checked file first, the nightly feed once it has a week.
        head = (f.get("flags") or {}).get("headline") or {}
        feed = load("flags.json") or {}
        feed_head = feed.get("headline") or {}
        if head.get("value") is not None and as_of and is_market(f):
            # A market File's flags are moves no checked sale backs yet, not records thrown out: a neutral title, and the
            # days the moves are from.
            span = date_span([it.get("date") for it in (f.get("flags") or {}).get("items") or []], year=False)
            tile("tile-flags", MARKET_FLAGS_TITLE, f"TCGplayer · {span or fmt_date(as_of)}", "flag",
                 {"eyebrow": f.get("title", "The File"), "big": str(head["value"]), "small": f"of {head.get('of')}",
                  "big_class": "flagc", "l1": sentence(head.get("label", "")),
                  "l2": "Each one is labeled on the board with the reason."},
                 alt=f"{MARKET_FLAGS_TITLE}: {head['value']} of {head.get('of')} {head.get('label', '')}, each labeled with the reason.")
        elif head.get("value") is not None and as_of:
            tile("tile-flags", "What got caught", f"130point · {fmt_date(as_of)}", "flag",
                 {"eyebrow": f.get("title", "The File"), "big": str(head["value"]), "small": f"of {head.get('of')}",
                  "big_class": "flagc", "l1": sentence(head.get("label", "")),
                  "l2": "Each one is labeled on the board with the reason."},
                 alt=f"What got caught: {head['value']} of {head.get('of')} {head.get('label', '')}, each labeled with the reason.")
        elif feed_head.get("value") is not None and not feed.get("pending"):
            tile("tile-flags", "What got caught", f"Card Market · {fmt_date(feed.get('as_of'))}", "flag",
                 {"eyebrow": "Last complete week", "big": pct(feed_head["value"]).lstrip("+"), "big_class": "flagc",
                  "l1": sentence(feed_head.get("label", "of sold dollar volume flagged")),
                  "l2": "Suspect pumps, washes and data errors, taken out before the math."},
                 alt=f"What got caught last week: {pct(feed_head['value'])} {feed_head.get('label', '')}.")
        else:
            tile("tile-flags", "What got caught", "Card Market", "flag",
                 {"eyebrow": "Sale Integrity Layer", "big": "—", "big_size": "md", "big_class": "flagc",
                  "l1": "Flags start with the first checked sales.", "l2": ""},
                 alt="Flags on the Astronaut Time board start with the first checked sales.")

        # 3. Calls on the record.
        c = load("calls.json") or {}
        calls = [i for i in c.get("items", []) if i.get("on_record", True) and i.get("status") != "withdrawn"]
        if calls:
            n = len(calls)
            open_ = [i for i in calls if i.get("status", "open") == "open"]
            hits = sum(1 for i in calls if i.get("status") == "hit")
            misses = sum(1 for i in calls if i.get("status") == "miss")
            dated = max(i["dated"] for i in calls)
            if open_:
                nxt = min(i["check_date"] for i in open_)
                l1 = f"Check me {fmt_date(nxt)}." if len(open_) == n else f"{len(open_)} open, check {fmt_date(nxt)}."
            else:
                l1 = "All checked."
            record = f"{hits} hit, {misses} missed so far. " if (hits or misses) else ""
            tile("tile-calls", "Calls on the record", f"Dated {fmt_date(dated)}", "warn",
                 {"eyebrow": "Dated the day they went public", "big": str(n),
                  "small": "call" if n == 1 else "calls", "l1": l1, "l2": record + "Misses stay up."},
                 alt=f"{n} call{'s' if n != 1 else ''} on the record, dated the day they went public. {l1} Misses stay up.")
        else:
            tile("tile-calls", "Calls on the record", "Card Market", "warn",
                 {"eyebrow": "Dated, then checked in public", "big": "0", "small": "calls",
                  "l1": "The first call goes up the day it goes public.", "l2": "Misses stay up."},
                 alt="No calls on the record yet. The first goes up the day it goes public; misses stay up.")

        # 4. Next drop: the first release on or after the data's as_of date.
        d = load("drops.json") or {}
        d_as_of = d.get("as_of") or dt.date.today().isoformat()
        upcoming = sorted((i for i in d.get("items", []) if str(i.get("date", ""))[:10] >= d_as_of[:10]), key=lambda i: i["date"])
        if upcoming:
            nd = upcoming[0]
            month_only = nd.get("date_precision") == "month"
            when = MONTHS_LONG[parse_date(nd["date"]).month - 1] if month_only else fmt_date(nd["date"])
            tile("tile-drop", "Next drop", f"Checked {fmt_date(d_as_of)}", "",
                 {"eyebrow": nd.get("game", ""), "big": when, "big_size": "sm", "big_class": "accentc",
                  "l1": nd["name"], "l2": nd.get("detail", "")},
                 alt=f"Next drop: {nd['name']} ({nd.get('game', '')}), {when}. {nd.get('detail', '')}")
        else:
            tile("tile-drop", "Next drop", "Card Market", "",
                 {"eyebrow": "Release calendar", "big": "—", "big_size": "md", "big_class": "accentc",
                  "l1": "Nothing dated on the calendar right now.", "l2": ""},
                 alt="Nothing dated on the release calendar right now.")

    def market_tile(self, f):
        """A market File's tile: its hero figure, unless that is the flags tally the flags tile already shows; then the
        File's next own figure ("stats"), then its first row's change. (ctx, alt), or None when it has no rows."""
        rows = market_rows(f)
        if not rows:
            return None
        title, value, note = market_hero(f, rows)
        picks = [(value, f"{title}, {note}" if note else title)]
        picks += [(str(s["value"]).strip(), str(s.get("label") or "").strip()) for s in f.get("stats") or []
                  if isinstance(s, dict) and s.get("value") is not None and str(s.get("label") or "").strip()]
        r0 = rows[0]
        picks.append((pct(r0["change_pct"], 1), r0["name"] + (", " + r0["set"] if r0.get("set") else "") + ", "
                      + MARKET_WINDOW_WORDS[market_window(rows)]["span"]))
        tally = tally_of(f)
        big, label = next(((v, t) for v, t in picks if v and v != tally), picks[0])
        num, small = split_figure(big)
        headline = str(f.get("headline") or f.get("title") or "").strip()
        l2 = sentence((f.get("flags") or {}).get("stat")) or str(f.get("dek") or "").strip()
        return ({"eyebrow": headline, "big": num, "small": small, "big_class": tone(big, f), "big_size": big_size(num),
                 "l1": sentence(label), "l2": l2},
                f"The File: {sentence(headline)} {big}: {sentence(label)} {l2}".strip())

    def place_latest(self, kinds) -> dict:
        """Copy the newest render of each of these kinds to site/latest-<kind>.png, or drop that copy when the kind has none."""
        site = self.out / "site"
        site.mkdir(parents=True, exist_ok=True)
        stable = {}
        for kind, pattern, _ in LATEST:
            if kind not in kinds:
                continue
            found = sorted(self.out.glob(pattern))
            # The File's newest cover is the one for the File that is up (the nightly one has no date in its name).
            current = getattr(self, "current_cover", None)
            if kind == "file" and current and (self.out / current).exists():
                found = [p for p in found if p.name != current] + [self.out / current]
            dest = site / f"latest-{kind}.png"
            if found:
                shutil.copyfile(found[-1], dest)
                stable[kind] = dest
                print(f"copied {found[-1].name} -> {dest.relative_to(ROOT)}")
            elif dest.exists():
                dest.unlink()
        return stable

    def place_site(self):
        """Copy the newest covers to stable names and write the Markdown that jacknbauhs.com pastes in."""
        site = self.out / "site"
        stable = self.place_latest({kind for kind, _, _ in LATEST})
        alts = getattr(self, "site_alts", {})
        lines = ["<!-- Paste into a Markdown block on jacknbauhs.com. Written by share/render.py; the images refresh with the board. -->", ""]
        lines += ["## Four tiles (one Markdown block per column, or all four in one block)", ""]
        for name in ("tile-file", "tile-flags", "tile-calls", "tile-drop"):
            if (site / f"{name}.png").exists():
                lines.append(f"[![{alts.get(name, name)}]({SITE_URL}/{name}.png)](https://{SITE})")
                lines.append("")
        if (site / "movers-web.png").exists():
            lines += ["## Weekly movers, for the website (4:5; links to the live showcase)", "",
                      f"[![{getattr(self, 'movers_web_alt', 'This week’s biggest Pokémon card movers')}]({SITE_URL}/movers-web.png)](https://{SITE}/#weekly)", ""]
        lines += ["## The newest covers (4:5) and the Monday tile (square)", ""]
        names = {kind: name for kind, _, name in LATEST}
        for kind, dest in stable.items():
            lines.append(f"[![The newest {names[kind]} from the Astronaut Time board]({SITE_URL}/{dest.name})](https://{SITE})")
            lines.append("")
        (site / "squarespace.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"wrote {(site / 'squarespace.md').relative_to(ROOT)}")

    # --- The File (Tue / Thu / Sat): the cover and one image per card ---
    def build_file(self):
        f = load("file.json")
        if not f or not f.get("rows"):
            print("file.json: nothing to render")
            return
        as_of = f.get("as_of") or f.get("pulled")
        # The day it is The File for, when Jack dates it (YYYY-MM-DD; anything else falls back to as_of).
        day = f["date"] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(f.get("date") or "")) else as_of
        # The cover of the File that is up, so place_latest copies it to latest-file.png whatever sorts last.
        self.current_cover = f"file-{day}-cover.png"
        kicker = f"The File · {fmt_date(day)}"
        tag = f"130point · pulled {fmt_date(f.get('pulled') or as_of)}"
        # The optional story fields (share/README.md): none of them is needed, and an unknown stance or slot isn't shown.
        stance, story = stance_of(f), story_of(f)
        slot = f.get("slot") if f.get("slot") in SLOTS else None
        headline, dek = str(f.get("headline") or "").strip(), str(f.get("dek") or "").strip()
        if is_market(f):
            self.build_file_market(f, day, kicker, stance, slot, headline, dek)
            return
        rows = []
        for r in f["rows"]:
            up = (r.get("change_pct") or 0) >= 0
            card = load(f"cards/{r.get('id')}.json") if r.get("id") else None
            if card and card.get("monthly_clean"):
                k0, k1 = change_months(card)
                line3 = (f"Clean median {money(card['monthly_clean'][k1])} in {month_name(k1)}, "
                         f"from {money(card['monthly_clean'][k0])} in {month_name(k0)}. ")
            else:
                line3 = f"Clean median {money(r.get('clean_median'))} ({r.get('window_label', '')}). "
            line3 += (f"Last sale {money(r['last']['price'])} on {fmt_date(r['last']['date'])}. "
                      f"{r.get('sales')} sold records, {r.get('flagged')} kept out.")
            rows.append({
                "name": r["name"], "tier": r["tier"],
                "line2": f"{r['set']} · {r['note']}" if r.get("note") else r["set"],
                "pct": pct(r.get("change_pct")), "pct_class": "up" if up else "down",
                "line3": line3,
            })
        fl = f.get("flags") or {}
        head = fl.get("headline") or {}
        flags_ctx = None
        if head.get("value") is not None:
            flags_ctx = {"value": head["value"], "of": head.get("of"), "text": sentence(fl.get("stat") or head.get("label"))}
        n = len(f["rows"])
        lede = f"{n} card{'s' if n != 1 else ''}, every sold record since {month_name(min(load('cards/' + c + '.json')['window']['start'] for c in f['cards']) ) if f.get('cards') else 'the start of the window'}, each one checked before it counts."
        self.page("file-cover.html", f"file-{day}-cover", {
            "kicker": kicker, "tag": tag, "file_title": headline or f["title"], "lede": dek or lede, "rows": rows, "flags": flags_ctx,
            "foot": f.get("foot", ""), "slot": slot, "stance": stance, "story": story,
            "frame_class": "storied" if story else "",
        }, caption=(f"The File, {fmt_date(day)}{f' ({slot})' if slot else ''}: {sentence(headline) if headline else f['title'] + '.'} " +
                    (f"{dek} " if dek else "") +
                    " ".join(f"{r['name']} {r['tier']} {r['pct']}: {r['line3'].split('. ')[0][:1].lower()}{r['line3'].split('. ')[0][1:]}." for r in rows) +
                    (f" {head['value']} of {head.get('of')} sold records don't belong in the math." if flags_ctx else "") +
                    "".join(f" {s_['label']}: {s_['text']}" for s_ in story) +
                    (f" Stance: {stance['text'].capitalize()}, a read on the numbers, not advice." if stance else "") +
                    f" Source: 130point, pulled {fmt_date(f.get('pulled') or as_of)}. {SITE}"),
            alt=f"The File on the Astronaut Time board: {headline or f['title']}, with each card's clean move and how many records were kept out.")

        for cid in f.get("cards", []):
            card = load(f"cards/{cid}.json")
            row = next((r for r in f["rows"] if r.get("id") == cid), None)
            if not card:
                print(f"cards/{cid}.json missing, skipped")
                continue
            k0, k1 = change_months(card)
            up = (card.get("change_pct") or 0) >= 0
            present = {s.get("label") for s in card["sales"]}
            legend = [{"text": label_info(k)[0].lower(), "color": label_info(k)[3]}
                      for k in ["DATA_ERROR", "RELIST", "DUPLICATE"] if k in present]
            set_line = f"{card['set']} {card.get('number', '')}".strip()
            c_stance, c_story = stance_of(card), story_of(card)
            self.page("file-card.html", f"file-{day}-{cid}", {
                "kicker": kicker, "tag": tag, "name": card["name"], "tier": card["tier"], "set": set_line,
                "note": (row or {}).get("note"), "big": pct(card.get("change_pct")), "big_class": "up" if up else "down",
                "beside_1": f"{month_name(k0)} to {month_name(k1)},",
                "beside_2": "clean median.",
                # With a stance or story lines the chart gives up some height so they fit above the footer.
                "chart": sales_chart(card, H=330 if c_story else 390 if c_stance else 430), "legend": legend, "take": card.get("summary", ""),
                "stance": c_stance, "story": c_story, "frame_class": "storied" if c_story else "",
            }, caption=(f"{card['name']} {card['tier']}: {pct(card.get('change_pct'))} on the clean median, "
                        f"{month_name(k0)} to {month_name(k1)} ({money(card['monthly_clean'][k0])} to "
                        f"{money(card['monthly_clean'][k1])}). {card.get('summary', '')} " +
                        "".join(f"{s_['label']}: {s_['text']} " for s_ in c_story) +
                        (f"Stance: {c_stance['text'].capitalize()}, a read on the numbers, not advice. " if c_stance else "") +
                        f"Every dot is a sold record; the flagged ones are marked. Source: 130point, pulled {fmt_date(f.get('pulled') or as_of)}. {SITE}"),
                alt=f"{card['name']} {card['tier']}, {pct(card.get('change_pct'))} on the clean monthly median from {month_name(k0)} to {month_name(k1)}, with every sold record plotted and the flagged ones marked.")

    # --- a market File: the cover only. Its rows are TCGplayer moves, so there are no card files and no per-card images. ---
    def build_file_market(self, f, day, kicker, stance, slot, headline, dek):
        rows = market_rows(f)
        if not rows:
            print("file.json: a market File with no rows, nothing to render")
            return
        span, window = market_span(rows), market_window(rows)
        source = str(f.get("source") or "TCGplayer market prices via tcgcsv.com").strip()
        shown = rows[:MARKET_ROWS]
        # Bars from zero on one scale: the biggest move fills the track, a drop runs left of zero.
        lo = min(0.0, min(r["change_pct"] for r in shown))
        span_pct = (max(0.0, max(r["change_pct"] for r in shown)) - lo) or 1.0
        bars, present = [], []
        for r in shown:
            v = r["change_pct"]
            text, chip = label_info(r["label"])[:2] if r.get("label") else ("", "")
            if r.get("label") and r["label"] not in present:
                present.append(r["label"])
            bars.append({"name": r["name"], "set": r.get("set", ""), "pct": pct(v, 1), "pct_class": "up" if v >= 0 else "down",
                         "price": money((r.get("last") or {}).get("price")), "chip": chip, "label_text": text,
                         "left": f"{(min(v, 0.0) - lo) / span_pct * 100:.2f}", "width": f"{max(abs(v) / span_pct * 100, 0.6):.2f}"})
        fl = f.get("flags") or {}
        head = fl.get("headline") or {}
        flags_ctx = None
        if head.get("value") is not None:
            flags_ctx = {"value": head["value"], "of": head.get("of"), "text": sentence(fl.get("stat") or head.get("label"))}
        hero_title, hero_value, hero_note = market_hero(f, rows)
        more = f"The first {len(shown)} are here; all {len(rows)} are on the board." if len(rows) > len(shown) else ""
        meanings = {k: MOVER_MEANINGS.get(k) or (label_info(k)[4][:1].lower() + label_info(k)[4][1:]) for k in present}
        legend = " ".join(f"{label_info(k)[0]}: {meanings[k]}" for k in present if meanings[k])
        title = headline or str(f.get("title") or "")

        def move(r):
            # "Manectric ex (EX Deoxys 101/107): $74.49 the day before to $250 on Oct 3, +235.6%, unconfirmed."
            # "The day before", not a date: the feed compares against the newest stored price on or before that day.
            # A 7-day move: "Lugia (...): TCGplayer market price $211.23 on Oct 5, −45.7% in 7 days, unconfirmed." The move is
            # TCGplayer's figure, said so on every line, since a caption gets pasted on its own. movers.json publishes no
            # start price, so a File's is worked back from the rounded change; the caption leaves it out.
            prev, last = r.get("prev") or {}, r.get("last") or {}
            week = window == "7d"
            return (r["name"] + (f" ({r['set']})" if r.get("set") else "") + ": " + ("TCGplayer market price " if week else "") +
                    (f"{money(prev['price'])} the day before to " if prev.get("price") is not None and not week else "") +
                    money(last.get("price")) + (f" on {fmt_date(last['date'])}" if last.get("date") else "") +
                    f", {pct(r['change_pct'], 1)}" + (" in 7 days" if week else "") +
                    (f", {label_info(r['label'])[0].lower()}." if r.get("label") else "."))

        # Mission Control's nightly File (file.json "selection": "AUTO_SELECTED") renders at one stable name, so the
        # repo doesn't gain a cover a day; a hand-written File keeps its dated name (git history is the archive: main()
        # removes covers that are no longer in the set).
        if is_auto(f):
            self.current_cover = "file-nightly-cover.png"
        self.page("file-market-cover.html", self.current_cover[:-4], {
            "kicker": kicker, "tag": f"TCGplayer · {span}" if span else "TCGplayer", "file_title": title, "lede": dek,
            "rows": bars, "more": more, "flags": flags_ctx, "slot": slot, "stance": stance, "frame_class": "market",
        }, caption=(f"The File, {fmt_date(day)}{f' ({slot})' if slot else ''}: {sentence(title)} " +
                    (f"{dek} " if dek else "") + " ".join(move(r) for r in rows) +
                    (f" {head['value']} of {head.get('of')} {head.get('label', '')}." if flags_ctx else "") +
                    "".join(f" {s_['label']}: {s_['text']}" for s_ in story_of(f)) +
                    (f" {legend}" if legend else "") +
                    (f" Stance: {stance['text'].capitalize()}, a read on the numbers, not advice." if stance else "") +
                    f" Source: {source}. {SITE}"),
            alt=(f"The File on the Astronaut Time board: {sentence(title)} {hero_title}: {hero_value}"
                 f"{f', {hero_note}' if hero_note else ''}. "
                 f"{count_word(len(shown))} {MARKET_WINDOW_WORDS[window]['adj']} TCGplayer moves as bars, each with its change, price and label" +
                 (f", and the flags tally, {head['value']} of {head.get('of')}." if flags_ctx else ".")))

    # --- flags: the hand-checked file plus the nightly feed ---
    def build_flags(self):
        f = load("file.json") or {}
        as_of = f.get("as_of") or f.get("pulled")
        # A market File's rows carry no tier the share kit uses (and a hand-written one may leave it out): no lookup.
        rows_by_card = {} if is_market(f) else {f"{r['name']} {r['tier']}": r for r in f.get("rows", [])}
        cards_by_name = {}
        for cid in f.get("cards", []):
            c = load(f"cards/{cid}.json")
            if c:
                cards_by_name[f"{c['name']} {c['tier']}"] = c
        fl = f.get("flags") or {}
        items = fl.get("items") or []
        head = fl.get("headline") or {}
        pulled = fmt_date(f.get("pulled") or as_of) if as_of else ""
        # A market File's flags are TCGplayer moves, not sold records: a cover in the File's order, and no per-record images.
        market = is_market(f)
        if market and items and head.get("value") is not None:
            self.build_flags_market(f, fl, items, head, as_of)

        if items and head.get("value") is not None and not market:
            cover_items = []
            for it in sorted(items, key=lambda i: i["date"], reverse=True):
                text, chip, color, _, _ = label_info(it["label"])
                cover_items.append({"date": fmt_date(it["date"]), "name": it["card"], "chip": chip, "label_text": text,
                                    "price": money(it["price"]), "color": color, "why": it["why"]})
            self.page("flags-cover.html", f"flags-{as_of}-cover", {
                "kicker": f"What got caught · {fmt_date(as_of)}", "tag": f"130point · pulled {pulled}",
                "eyebrow": f.get("title", "The File"),
                "value": head["value"], "of": head.get("of"), "headline": head.get("label", ""),
                "text": fl.get("text", ""), "items": cover_items,
            }, caption=(f"{head['value']} of {head.get('of')} {head.get('label', '')}. {fl.get('text', '')} "
                        f"Every one is labeled on the board with the reason. Source: 130point, pulled {pulled}. {SITE}"),
                alt=f"What got caught: {head['value']} of {head.get('of')} sold records that don't belong in the math, listed with dates, prices and labels.")

        for it in ([] if market else items):
            text, chip, color, _, meaning = label_info(it["label"])
            row = rows_by_card.get(it["card"])
            big = money(it["price"])
            size = "md" if len(big) <= 9 else "sm"
            compare, chart, legend = None, None, []
            card = cards_by_name.get(it["card"])
            if card:
                chart = sales_chart(card, H=350, highlight=(it["date"], it["price"]))
                present = {s_.get("label") for s_ in card["sales"]}
                legend = [{"text": label_info(k)[0].lower(), "color": label_info(k)[3]}
                          for k in ["DATA_ERROR", "RELIST", "DUPLICATE"] if k in present]
            elif row and row.get("clean_median"):
                cm_month = MONTHS_LONG[int(str(row.get("last", {}).get("date", as_of))[5:7]) - 1]
                compare = {"left_label": "This record", "left": big, "left_note": f"Sold {fmt_date_year(it['date'])}",
                           "right_label": "Clean median", "right": money(row["clean_median"]),
                           "right_note": f"{cm_month}, confirmed sales only"}
            self.page("flag.html", f"flag-{it['date']}-{slug(it['card'])}-{slug(text)}", {
                "kicker": f"Flagged · {fmt_date(it['date'])}", "tag": f"130point · pulled {pulled}", "tag_class": "flag",
                "name": it["card"], "sub": f"One sold record, {fmt_date_year(it['date'])}",
                "big": big, "big_size": size, "big_class": color,
                "beside_1": "is what it", "beside_2": "sold for.",
                "chip": chip, "label_text": text, "meaning": meaning, "why": sentence(it["why"]), "compare": compare,
                "chart": chart, "legend": legend,
            }, caption=(f"{it['card']}, sold {fmt_date_year(it['date'])} for {big}. {sentence(it['why'])} "
                        f"Label: {text.lower()}. {meaning} Source: 130point, pulled {pulled}. {SITE}"),
                alt=f"Flagged sold record: {it['card']} for {big} on {fmt_date_year(it['date'])}, labeled {text.lower()}. {sentence(it['why'])}")

        feed = load("flags.json")
        if feed and not feed.get("pending") and feed.get("items"):
            fas = feed.get("as_of") or as_of
            for i, it in enumerate(feed["items"], 1):
                text, chip, color, _, meaning = label_info(it["label"])
                big = pct(it.get("claimed_change_pct"))
                self.page("flag.html", f"flag-{fas}-feed-{i:02d}-{slug(it['name'])}-{slug(text)}", {
                    "kicker": f"Flagged · {fmt_date(fas)}", "tag": f"Card Market · {fmt_date(fas)}", "tag_class": "flag",
                    "name": it["name"], "sub": it.get("set", ""),
                    "big": big, "big_size": "" if len(big) <= 6 else "md", "big_class": color,
                    "beside_1": "is what the", "beside_2": "chart claims.",
                    "chip": chip, "label_text": text, "meaning": meaning, "why": sentence(it.get("why")), "compare": None,
                    "chart": None, "legend": [],
                }, caption=(f"{it['name']} ({it.get('set', '')}): the chart says {big}. {sentence(it.get('why'))} "
                            f"Label: {text.lower()}. {meaning} {SITE}"),
                    alt=f"Flagged move: {it['name']}, a claimed {big}, labeled {text.lower()}. {sentence(it.get('why'))}")

    def build_flags_market(self, f, fl, items, head, as_of):
        """A market File's flags cover: the tally, then its moves one line each, in the File's order (biggest first).
        Each item's price is the market price after the move, not a sale, so it gets no per-record image and nothing
        on it says "sold". One label for all of them is said once under the list instead of on every line."""
        source = str(f.get("source") or "TCGplayer market prices via tcgcsv.com").strip()
        span = date_span([it.get("date") for it in items], year=False)
        shown = items[:MARKET_FLAG_ROWS]
        labels = {it.get("label") for it in shown}
        one = labels.pop() if len(labels) == 1 else None
        cover_items = []
        for it in shown:
            text, chip = label_info(it["label"])[:2]
            cover_items.append({"date": fmt_date(it["date"]), "name": it["card"], "chip": chip,
                                "label_text": "" if one else text, "price": money(it["price"]), "why": it["why"]})
        legend = []
        if one:
            meaning = MOVER_MEANINGS.get(one) or (label_info(one)[4][:1].lower() + label_info(one)[4][1:])
            legend.append(f"All {len(shown)} labeled {label_info(one)[0]}: {meaning}" if len(shown) > 1 else f"{label_info(one)[0]}: {meaning}")
        legend.append("Price: TCGplayer's market price after the move.")
        if len(items) > len(shown):
            legend.append(f"The first {len(shown)} are here; all {len(items)} are on the board.")
        label = str(head.get("label") or "").strip()
        # The nightly File's as_of advances every morning; one stable name keeps the repo from gaining a cover a day.
        self.page("flags-market-cover.html", f"flags-{'nightly' if is_auto(f) else as_of}-cover", {
            "kicker": f"{MARKET_FLAGS_TITLE} · {fmt_date(as_of)}", "tag": f"TCGplayer · {span}" if span else "TCGplayer", "tag_class": "flag",
            "eyebrow": f.get("title", "The File"), "frame_class": "market-flags",
            "value": head["value"], "of": head.get("of"), "headline": label,
            "text": fl.get("text", ""), "items": cover_items, "legend": " ".join(legend),
        }, caption=(f"{head['value']} of {head.get('of')} {label}. {fl.get('text', '')} " +
                    " ".join(f"{it['card']}, {fmt_date(it['date'])}: {money(it['price'])}, {sentence(it['why'])}" for it in items) +
                    f" Every one is on the board with its label. Prices are TCGplayer's market price after the move. Source: {source}. {SITE}"),
            alt=(f"{MARKET_FLAGS_TITLE}: {head['value']} of {head.get('of')} {label}, "
                 f"{'all ' + str(len(shown)) if len(shown) == len(items) else 'the first ' + str(len(shown))} listed one per line "
                 f"with the day, the card, the change and the TCGplayer market price after it."))

    # --- calls ---
    def build_calls(self):
        c = load("calls.json")
        items = [i for i in (c or {}).get("items", []) if i.get("on_record", True) and i.get("status") != "withdrawn"]
        if not items:
            print("calls.json: nothing on the record")
            return
        items.sort(key=lambda i: i["id"])

        def status_of(i):
            st = i.get("status", "open")
            chk = i.get("check_date")
            if st == "hit":
                return st, "chip-ok", f"Hit · checked {fmt_date(chk)}", "Hit", "up", f"Hit · checked {fmt_date(chk)}"
            if st == "miss":
                return st, "chip-down", f"Miss · checked {fmt_date(chk)}", "Miss", "down", f"Miss · checked {fmt_date(chk)}"
            return "open", "chip-warn", f"Open · check {fmt_date(chk)}", f"Check {fmt_date(chk)}", "warn", f"Check {fmt_date(chk)}"

        for i in items:
            st, chip, status_text, status_short, tag_class, tag = status_of(i)
            self.page("call.html", f"call-{i['id']}-{i['dated']}", {
                "kicker": f"Call #{i['id']} · {fmt_date(i['dated'])}", "tag": tag, "tag_class": tag_class,
                "id": i["id"], "status": st, "status_chip": chip, "status_text": status_text,
                "dated_long": fmt_date_year(i["dated"]), "text": i["text"], "start": i.get("start", ""),
                "method": i.get("method", ""), "latest": i.get("latest", ""),
                "verdict": i.get("verdict_note") if st in ("hit", "miss") else None,
                "checked_long": fmt_date_year(i.get("checked") or i.get("check_date")),
                "check_long": fmt_date_year(i.get("check_date")),
                "note": (c or {}).get("note", ""),
            }, caption=(f"Call #{i['id']}, on the record {fmt_date_year(i['dated'])}: {i['text']} Start: {i.get('start', '')} "
                        f"Rule: {i.get('method', '')} " +
                        (f"Verdict ({st}): {i.get('verdict_note', '')} " if st in ("hit", "miss") else f"Check me {fmt_date(i['check_date'])}. ") +
                        f"Misses stay up. {SITE}"),
                alt=f"Call #{i['id']}, {status_text.lower()}: {i['text']}")

        dated = max(i["dated"] for i in items)
        checks = sorted({i["check_date"] for i in items if i.get("status", "open") == "open"})
        n = len(items)
        words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}.get(n, str(n))
        headline = f"{words} call{'s' if n != 1 else ''} on the record."
        lede = (f"Dated the day they went public. Check me {fmt_date(checks[0])}. Misses stay up." if checks
                else "Dated the day they went public. Misses stay up.")
        cover_items = []
        for i in items:
            st, chip, status_text, status_short, _, _ = status_of(i)
            cover_items.append({"id": i["id"], "text": i["text"], "start": i.get("start", ""), "status_chip": chip, "status_short": status_short})
        self.page("calls-cover.html", f"calls-{dated}-cover", {
            "kicker": f"On the record · {fmt_date(dated)}", "tag": f"Check {fmt_date(checks[0])}" if checks else "Checked", "tag_class": "warn",
            "headline": headline, "lede": lede, "items": cover_items,
        }, caption=(f"{headline} " + " ".join(f"#{i['id']}: {i['text']}" for i in items) +
                    (f" Check me {fmt_date(checks[0])}." if checks else "") + f" Misses stay up. {SITE}"),
            alt=f"{headline} " + " ".join(f"Number {i['id']}: {i['text']}" for i in items))

    # --- what's moving: the TCGplayer movers, for the Thursday market post and the weekly video's raw material ---
    def build_moving(self):
        mv = load("movers.json") or {}
        items = [m for m in (mv.get("items") or []) if m and m.get("name")]
        window = (items[0].get("window_label") if items else None) or "7d"
        if not items:  # no 7-day movers yet: since yesterday stands in, said as such
            items = [m for m in (mv.get("one_day") or []) if m and m.get("name")]
            window = "1d"
        if not items:
            why = "no 7-day movers and nothing since yesterday" if "one_day" in mv else "no 7-day movers, and no one_day list in the file yet"
            print(f"movers.json: {why}, so no What's moving image")
            return
        as_of = mv.get("as_of") or items[0].get("observed")
        if not as_of:
            print("movers.json: no as_of date, so no What's moving image")
            return
        year, week, _ = parse_date(as_of).isocalendar()
        days = re.fullmatch(r"(\d+)d", str(window))
        when = "since yesterday" if window == "1d" else f"in the last {days.group(1)} days" if days else "lately"
        n, shown = len(items), items[:MOVING_ROWS]
        rule = MOVER_RULES.get(window)
        # The headline and the alt text count the list, never the market: Mission Control caps each list and leaves out
        # the big unbacked jumps, so more cards can clear the floor than make the list.
        if rule:
            headline = f"{count_word(n)} move{'s' if n != 1 else ''} of {rule[1]}% or more made the list {when}."
            lede = f"Pokémon cards worth ${rule[0]} or more on TCGplayer. Each label says what the checked sales show."
        else:
            headline = f"{count_word(n)} card{'s' if n != 1 else ''} made the list {when}."
            lede = "Pokémon cards on TCGplayer. Each label says what the checked sales show."
        if n > len(shown):
            lede += f" The {len(shown)} biggest are here; all {n} are on the board."
        listed = (f"the {len(shown)} biggest of the {n} TCGplayer moves on the list {when}" if n > len(shown)
                  else f"the {n} TCGplayer move{'s' if n != 1 else ''} on the list {when}")
        rows, present = [], []
        for m in shown:
            text, chip, _, _, _ = label_info(m.get("label"))
            if m.get("label") and m["label"] not in present:
                present.append(m["label"])
            chg = m.get("change_pct")
            rows.append({"name": m["name"], "line2": " · ".join(str(x) for x in (m.get("set"), m.get("number"), m.get("variant")) if x),
                         "price": money((m.get("last") or {}).get("price")), "pct": pct(chg, 1),
                         "pct_class": "" if chg is None else ("up" if chg >= 0 else "down"),
                         "chip": chip, "label_text": text, "has_label": bool(m.get("label"))})
        # Each list leaves out big unbacked jumps, so its rule is said, and it says what Unconfirmed means in one sentence
        # (two would push the foot into the footer on a full image).
        cap = UNCONFIRMED_MAX_PCT.get(window)
        list_rule = ""
        if cap:
            list_rule = UNCONFIRMED_RULE[window].format(cap=cap)
        meanings = {k: MOVER_MEANINGS.get(k) or (label_info(k)[4][:1].lower() + label_info(k)[4][1:]) for k in present}
        legend = " ".join(f"{label_info(k)[0]}: {meanings[k]}" for k in present if meanings[k] and not (list_rule and k == "UNCONFIRMED"))
        # The image says what Unconfirmed means; the caption carries every label's meaning, the board explains them all.
        source = items[0].get("source") or "TCGplayer market prices via tcgcsv.com"
        foot = f"{source}, as of {fmt_date_year(as_of)}."
        if list_rule:
            foot += f" {list_rule}"
        elif "UNCONFIRMED" in present:
            foot += f" Unconfirmed: {MOVER_MEANINGS['UNCONFIRMED']}"
        self.page("moving.html", f"moving-{year}-W{week:02d}", {
            "kicker": f"What's moving · {fmt_date(as_of)}", "tag": f"TCGplayer · {fmt_date(as_of)}",
            "eyebrow": f"TCGplayer · {'since yesterday' if window == '1d' else 'last ' + (days.group(1) + ' days' if days else str(window))}",
            "headline": headline, "lede": lede, "rows": rows, "dense": len(rows) > 5, "foot": foot,
        }, caption=(f"What's moving on TCGplayer, as of {fmt_date_year(as_of)}. {headline} " +
                    " ".join(f"{r['name']}" + (f" ({r['line2']})" if r["line2"] else "") + f": {r['price']}, {r['pct']}" +
                             (f", {r['label_text'].lower()}." if r["has_label"] else ".") for r in rows) +
                    (f" {legend}" if legend else "") + (f" {list_rule}" if list_rule else "") +
                    f" Source: {source}, as of {fmt_date_year(as_of)}. {SITE}"),
            alt=f"What's moving: {listed}, {'each ' if len(shown) != 1 else ''}with its market price, its change and the label for what "
                "checked sales show.")

    # --- the Monday tile: the week's top rises and falls, for the Monday post ---
    def build_monday(self):
        mv = load("movers.json") or {}
        items = [m for m in (mv.get("items") or []) if m and m.get("name") and isinstance(m.get("change_pct"), (int, float))]
        as_of = mv.get("as_of") or (items[0].get("observed") if items else None)
        if not items or not as_of:
            print("movers.json: no 7-day movers" + ("" if items else " this week") + ", so no Monday tile")
            return
        window = items[0].get("window_label") or "7d"
        days = re.fullmatch(r"(\d+)d", str(window))
        span = f"{days.group(1)} days" if days else str(window)
        ups = sorted((m for m in items if m["change_pct"] > 0), key=lambda m: -m["change_pct"])[:MONDAY_ROWS]
        downs = sorted((m for m in items if m["change_pct"] < 0), key=lambda m: m["change_pct"])[:MONDAY_ROWS]
        present = []

        def row(m):
            if m.get("label") and m["label"] not in present:
                present.append(m["label"])
            name, line2 = monday_lines(m["name"], m.get("set"), m.get("variant"))
            return {"name": name, "line2": line2, "full": m["name"],
                    "pct": pct(m["change_pct"], 1), "pct30": "30d " + pct(m.get("change_30d_pct"), 1),
                    "price": money((m.get("last") or {}).get("price")),
                    "dot": label_info(m.get("label"))[3]}

        sides = [{"title": "▲ Up", "cls": "up", "rows": [row(m) for m in ups], "empty": "No rise made the list this week."},
                 {"title": "▼ Down", "cls": "down", "rows": [row(m) for m in downs], "empty": "No fall made the list this week."}]
        year, week, _ = parse_date(as_of).isocalendar()
        rule = MOVER_RULES.get(window)
        headline = "The week on TCGplayer: biggest moves each way."
        legend = " ".join(f"{label_info(k)[0]}: {MOVER_MEANINGS.get(k) or label_info(k)[4]}" for k in present)
        source = items[0].get("source") or "TCGplayer market prices via tcgcsv.com"
        foot = (f"{source}, as of {fmt_date_year(as_of)}. Cards worth ${rule[0]}+ that moved {rule[1]}%+ in {span}; "
                if rule else f"{source}, as of {fmt_date_year(as_of)}. ")
        foot += "7d and 30d: market price, median of 3 days at each end. "
        cap = UNCONFIRMED_MAX_PCT.get(window)
        if cap and "UNCONFIRMED" in present:
            foot += UNCONFIRMED_RULE[window].format(cap=cap)
        def said(rs):
            return "; ".join(f"{r['full']} {r['price']}, {r['pct']} ({r['pct30']})" for r in rs) or "none"
        self.page("monday.html", f"monday-{year}-W{week:02d}", {
            "frame_class": "tile monday", "kicker": f"Monday movers · {fmt_date(as_of)}", "tag": f"TCGplayer · {fmt_date(as_of)}",
            "eyebrow": f"TCGplayer · last {span}", "headline": headline, "sides": sides, "foot": foot,
            "legend": [{"text": label_info(k)[0], "color": label_info(k)[3]} for k in present],
        }, caption=(f"The week's biggest moves on TCGplayer, as of {fmt_date_year(as_of)}. "
                    f"Up: {said(sides[0]['rows'])}. Down: {said(sides[1]['rows'])}. " + (f"{legend} " if legend else "") +
                    f"Source: {source}. Not advice; every move is labeled by the sales behind it. {SITE}"),
            alt=(f"Monday movers: the top {len(ups)} rises and top {len(downs)} falls among Pokémon cards on TCGplayer over the "
                 f"last {span}, each with its 7-day and 30-day change."), w=TILE, h=TILE)

    # --- the weekly movers carousel: a cover, one slide per mover, a closing slide (for the Instagram carousel) ---
    def build_movers(self):
        mv = load("movers.json") or {}
        items = [m for m in (mv.get("items") or []) if m and m.get("name") and isinstance(m.get("change_pct"), (int, float))]
        as_of = mv.get("as_of")
        if not items or not as_of:
            print("movers.json: no 7-day movers, so no weekly carousel")
            return
        index = {c.get("id"): c for c in ((load("market/index.json") or {}).get("cards") or [])}
        sets: dict = {}

        def series_of(m):
            c = index.get(m.get("id"))
            if not c:
                return c, []
            if c["set_slug"] not in sets:
                sets[c["set_slug"]] = load(f"market/sets/{c['set_slug']}.json") or {}
            return c, ((sets[c["set_slug"]].get("cards") or {}).get(c["slug"]) or {}).get("series") or []

        ups = sorted((m for m in items if m["change_pct"] > 0), key=lambda m: -m["change_pct"])[:CAROUSEL_EACH_WAY]
        downs = sorted((m for m in items if m["change_pct"] < 0), key=lambda m: m["change_pct"])[:CAROUSEL_EACH_WAY]
        movers = ups + downs
        end_day = parse_date(as_of)
        start_day = end_day - dt.timedelta(days=7)
        year, week, _ = end_day.isocalendar()
        stem = f"movers-{year}-W{week:02d}"
        source = items[0].get("source") or "TCGplayer market prices via tcgcsv.com"
        span = f"{fmt_date(start_day.isoformat())} to {fmt_date(as_of)}"
        n = len(movers) + 2
        all_unc = all(m.get("label") == "UNCONFIRMED" for m in movers)
        tag = f"TCGplayer · {fmt_date(as_of)}"
        self.page("movers-cover.html", f"{stem}-01", {
            "frame_class": "movers", "kicker": f"Weekly movers · 1/{n}", "tag": tag,
            "eyebrow": f"Pokémon cards on TCGplayer · {span}",
            "sub": f"The {len(ups)} biggest rises and {len(downs)} biggest falls of the week, by TCGplayer market price.",
            "thumbs": [{"img": card_image(m.get("id")), "pct": pct(m["change_pct"], 1), "cls": "up" if m["change_pct"] > 0 else "down"}
                       for m in movers],
        }, caption=(f"Biggest movers of the week on TCGplayer, {span}. Up: " +
                    "; ".join(f"{m['name']} {pct(m['change_pct'], 1)}" for m in ups) + ". Down: " +
                    "; ".join(f"{m['name']} {pct(m['change_pct'], 1)}" for m in downs) + ". " +
                    ("None has a checked sale behind it yet: these are market-price moves, labeled Unconfirmed. " if all_unc else "") +
                    f"Source: {source}. Not financial advice. Every card, every night: {SITE}"),
            alt=f"Cover: biggest movers of the week on TCGplayer, {span}, with the {len(movers)} cards and their 7-day changes.")
        # The website version: the same cover at a name that never changes, with a link line in place of the
        # carousel's slide count and Swipe (jacknbauhs.com shows it in a Markdown image block linked to /#weekly).
        self.page("movers-cover.html", "site/movers-web", {
            "frame_class": "movers", "kicker": "Weekly movers", "tag": tag, "web": True,
            "eyebrow": f"Pokémon cards on TCGplayer · {span}",
            "sub": f"The biggest rises and falls of the week by TCGplayer market price. Every mover, live: {SITE}.",
            "thumbs": [{"img": card_image(m.get("id")), "pct": pct(m["change_pct"], 1), "cls": "up" if m["change_pct"] > 0 else "down"}
                       for m in movers],
        }, caption="", alt=f"This week's biggest Pokémon card movers on TCGplayer, {span}: the {len(movers)} cards and their 7-day changes.")
        self.movers_web_alt = f"This week's biggest Pokémon card movers on TCGplayer, from the Astronaut Time board"
        for i, m in enumerate(movers, start=2):
            c, ser = series_of(m)
            ends = week_ends(ser, end_day)
            # Show the medians only when they give back the board's own number; otherwise a dash, never a different figure.
            if ends and abs((ends[1] / ends[0] - 1) * 100 - m["change_pct"]) > 0.15:
                ends = None
            up = m["change_pct"] > 0
            name, line2 = monday_lines(m["name"], m.get("set"), m.get("variant"))
            name = re.sub(r"\s*\(([^()]+)\)", r" · \1", name)  # Pixelify draws parentheses like braces
            num = (c or {}).get("number") or m.get("number")
            parts = [m.get("set"), f"#{num}" if num else None, m.get("variant")]
            line = " · ".join(str(x) for x in parts if x)
            if line2 and m.get("set") and m["set"] not in line2:
                line = f"{line2} · {line}"
            info = label_info(m.get("label"))
            last = m.get("last") or {}
            rank = (i - 1) if up else (i - 1 - len(ups))
            self.page("movers-card.html", f"{stem}-{i:02d}", {
                "frame_class": "movers", "kicker": f"Weekly movers · {i}/{n}", "tag": tag,
                "eyebrow": f"{'Rise' if up else 'Fall'} no. {rank} · last 7 days",
                "name": name, "long": len(name) > 18, "line2": line,
                "img": card_image(m.get("id")),
                "chart": mover_chart(ser, end_day, up, last),
                "start": money(ends[0]) if ends else "—", "end": money(ends[1]) if ends else "—",
                "start_note": f"median · {fmt_date((start_day - dt.timedelta(days=2)).isoformat())}–{start_day.day}",
                "end_note": f"median · {fmt_date((end_day - dt.timedelta(days=2)).isoformat())}–{end_day.day}",
                "pct": pct(abs(m["change_pct"]), 1).lstrip("+"), "arrow": "▲" if up else "▼", "cls": "up" if up else "down",
                "delta": (("+" if up else "−") + money(abs(ends[1] - ends[0])) + " in 7 days") if ends else "in 7 days",
                "label": info[0], "chip": info[1],
                "label_note": f"{MOVER_MEANINGS.get(m.get('label')) or info[4]} Latest {money(last.get('price'))} · {fmt_date(last.get('date'))}."
                              if last.get("price") else (MOVER_MEANINGS.get(m.get("label")) or info[4]),
            }, caption="", alt=(f"{m['name']}, {m.get('set') or ''}: TCGplayer market price {pct(m['change_pct'], 1)} over 7 days"
                                + (f", from a {money(ends[0])} median to {money(ends[1])}" if ends else "") +
                                f"; latest {money(last.get('price'))}. {info[0]}."))
        rule = MOVER_RULES.get("7d")
        lines = [f"Every number here is TCGplayer's market price for that exact printing, as Mission Control stored it each night.",
                 "Week start and week end are the median of 3 days at each end, so a one-day spike can't make the list."]
        if all_unc:
            lines.append("Unconfirmed: no checked sale is behind these moves yet. They are price moves, not sales.")
        foot = (f"{source}, as of {fmt_date_year(as_of)}. " +
                (f"The list: cards worth ${rule[0]}+ that moved {rule[1]}%+ in 7 days. " if rule else "") +
                (UNCONFIRMED_RULE["7d"].format(cap=WEEK_UNCONFIRMED_MAX_PCT) + " " if any(m.get("label") == "UNCONFIRMED" for m in movers) else "") +
                "Not financial advice.")
        self.page("movers-end.html", f"{stem}-{n:02d}", {
            "frame_class": "movers movers-end", "kicker": f"Weekly movers · {n}/{n}", "tag": tag,
            "eyebrow": "How to read these", "lines": lines, "foot": foot,
        }, caption="", alt="How to read the weekly movers: TCGplayer market prices, 3-day medians at each end of the week, and the board link.")

    # --- link preview ---
    def build_og(self):
        f = load("file.json") or {}
        meta = load("meta.json") or {}
        updated = (meta.get("generated_at") or f.get("as_of") or dt.date.today().isoformat())[:10]
        stat = None
        featured = f.get("featured")
        row = next((r for r in f.get("rows", []) if r.get("id") == featured), None) or (f.get("rows") or [None])[0]
        if is_market(f):
            # A market File's hero figure, its "of" smaller ("15 of 30"), with what it counts beside it.
            rows = market_rows(f)
            if rows:
                title, value, note = market_hero(f, rows)
                num, small = split_figure(value)
                label = (((f.get("flags") or {}).get("headline") or {}).get("label") if value == tally_of(f) else None) or title
                stat = {"name": str(f.get("headline") or f.get("title") or "").strip(), "pct": num, "small": small,
                        "pct_class": tone(value, f), "line2": sentence(label)}
                # A long headline sits on one line and pushes the box across the lead ("The +211% that wasn't." never
                # does): past 32 characters the box keeps to 470px and wraps it.
                if len(stat["name"]) > 32:
                    stat["max"] = 470
        elif row:
            stat = {"name": f"{row['name']} {row['tier']}", "pct": pct(row.get("change_pct")),
                    "pct_class": "up" if (row.get("change_pct") or 0) >= 0 else "down",
                    "line2": f"{row.get('window_label', '')}. {row.get('sales')} sold records, {row.get('flagged')} kept out."}
        # No headline claims fake sales are taken out (retired 2026-12-21): the sale checks reach a few cards only.
        if is_market(f):
            headline = "The card market, every move labeled by the sales behind it."
            lede = "Market moves with their sale labels, dated calls, release dates. Every number carries its source and its date."
        else:
            headline = "The card market, every number dated and sourced."
            lede = "Prices, dated calls, release dates. Every number carries its source and its date."
        self.page("og.html", "og-board", {
            "frame_class": "og", "kicker": "Card Market", "tag": f"Updated {fmt_date(updated)}",
            "headline": headline, "lede": lede, "stat": stat,
        }, caption="", alt=f"Astronaut Time: {headline[:1].lower()}{headline[1:]}", w=OG_W, h=OG_H)

    # --- render ---
    def screenshot(self, changed_only: bool = False):
        from playwright.sync_api import sync_playwright
        problems = []
        hashes_path = self.out / ".hashes.json"
        old_hashes = {}
        if hashes_path.exists():
            try:
                old_hashes = json.loads(hashes_path.read_text(encoding="utf-8"))
            except ValueError:
                old_hashes = {}
        todo = [pg for pg in self.pages
                if not (changed_only and pg["png"].exists() and old_hashes.get(pg["name"]) == pg["hash"])]
        skipped = len(self.pages) - len(todo)
        if skipped:
            print(f"{skipped} unchanged image{'s' if skipped != 1 else ''} kept as is")
        handler = functools.partial(_QuietHandler, directory=str(ROOT))
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", RENDER_PORT), handler)
        except OSError:  # the port is taken: any free one (the Adobe kit may then refuse, and headlines fall back)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://localhost:{server.server_address[1]}/"
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": POST_W, "height": POST_H}, device_scale_factor=self.scale)
            page = ctx.new_page()
            for pg in todo:
                pg["png"].parent.mkdir(parents=True, exist_ok=True)
                page.set_viewport_size({"width": pg["w"], "height": pg["h"]})
                page.goto(base + pg["html"].resolve().relative_to(ROOT).as_posix())
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(120)
                try:  # card art comes from TCGplayer's CDN: give it time to arrive
                    page.wait_for_function("[...document.images].every(i => i.complete)", timeout=15000)
                except Exception:
                    problems.append(f"{pg['name']}: an image did not load in 15 s")
                report = page.evaluate("""() => {
                    const frame = document.querySelector('.frame').getBoundingClientRect();
                    const pad = parseFloat(getComputedStyle(document.querySelector('.frame')).paddingRight);
                    const bottom = document.querySelector('.bottom').getBoundingClientRect();
                    const out = [];
                    document.querySelectorAll('.body *').forEach(el => {
                        if (el.closest('.watermark')) return;
                        const r = el.getBoundingClientRect();
                        if (r.width === 0 || r.height === 0) return;
                        if (r.bottom > bottom.top - 4) out.push('overlaps the footer: ' + el.className + ' "' + (el.textContent || '').trim().slice(0, 40) + '"');
                        if (r.right > frame.right - pad + 1) out.push('runs off the right edge: ' + el.className + ' "' + (el.textContent || '').trim().slice(0, 40) + '"');
                    });
                    const fonts = [...document.fonts].filter(f => f.status === 'error').map(f => f.family + ' ' + f.weight);
                    const display = [...document.fonts].some(f => f.family.replace(/"/g, '') === 'abolition' && f.status === 'loaded');
                    return {out, fonts, display};
                }""")
                for msg in report["out"]:
                    problems.append(f"{pg['name']}: {msg}")
                if report["fonts"]:
                    problems.append(f"{pg['name']}: fonts not loaded: {', '.join(report['fonts'])}")
                if not report["display"]:
                    problems.append(f"{pg['name']}: Abolition (Adobe Fonts kit aif8qoj) did not load; headlines used the fallback face")
                page.screenshot(path=str(pg["png"]), clip={"x": 0, "y": 0, "width": pg["w"], "height": pg["h"]})
                print(f"wrote {pg['png'].relative_to(ROOT)}")
            browser.close()
        server.shutdown()
        # Remember every rendered page's hash (unchanged pages keep theirs), so --changed-only can skip them next time.
        new_hashes = {k: v for k, v in old_hashes.items() if (self.out / f"{k}.png").exists()}
        new_hashes.update({pg["name"]: pg["hash"] for pg in self.pages})
        hashes_path.write_text(json.dumps(dict(sorted(new_hashes.items())), indent=1) + "\n", encoding="utf-8")
        return problems

    def write_captions(self):
        # Dated by the data, not the clock, so a re-render of the same data writes the same file.
        stamp = str((load("meta.json") or {}).get("generated_at") or (load("file.json") or {}).get("as_of") or dt.date.today())[:10]
        lines = [f"# Captions, board data of {stamp}", "",
                 "One block per image. Caption first, alt text second. Plain facts, the source and the board link; nothing here is a buy.", ""]
        checks = post_checks(load("movers.json"), load("meta.json"), parse_date(stamp) if stamp[:4].isdigit() else dt.date.today())
        if checks:
            lines += ["## Before you post", ""] + [f"- {c}" for c in checks] + [""]
        for pg in self.pages:
            if not pg["caption"]:
                continue
            lines += [f"## {pg['png'].name}", "", pg["caption"], "", f"Alt: {pg['alt']}", ""]
        (self.out / "captions.md").write_text("\n".join(lines), encoding="utf-8")

    def place_og(self):
        src = self.out / "og-board.png"
        if not src.exists():
            return
        dest = ROOT / "assets" / "og.png"
        shutil.copyfile(src, dest)
        print(f"copied {dest.relative_to(ROOT)}")
        stamp = (load("meta.json") or {}).get("generated_at") or (load("file.json") or {}).get("as_of") or dt.date.today().isoformat()
        stamp = str(stamp)[:10]
        for name in ("index.html", "card.html", "404.html"):
            p = ROOT / name
            if not p.exists():
                continue
            text = p.read_text(encoding="utf-8")
            new = re.sub(r"(https://board\.jacknbauhs\.com/assets/og\.png)(\?v=[0-9-]+)?", rf"\1?v={stamp}", text)
            if new != text:
                p.write_text(new, encoding="utf-8")
                print(f"stamped og:image in {name} (?v={stamp})")


def main():
    ap = argparse.ArgumentParser(description="Render the share kit from the board's JSON.")
    ap.add_argument("--only", default="file,flags,calls,moving,monday,movers,og,site",
                    help="comma list of file,flags,calls,moving,monday,movers,og,site")
    ap.add_argument("--out", default=str(SHARE / "out"))
    ap.add_argument("--scale", type=int, default=1, help="device scale factor: 2 gives 2160x2700")
    ap.add_argument("--html-only", action="store_true", help="write the HTML, skip the screenshots")
    ap.add_argument("--changed-only", action="store_true",
                    help="skip the screenshot of any image whose filled HTML is the same as last time (what the nightly workflow uses)")
    args = ap.parse_args()

    kit = Kit(Path(args.out), args.scale)
    wanted = {w.strip() for w in args.only.split(",")}
    if "file" in wanted:
        kit.build_file()
    if "flags" in wanted:
        kit.build_flags()
    if "calls" in wanted:
        kit.build_calls()
    if "moving" in wanted:
        kit.build_moving()
    if "monday" in wanted:
        kit.build_monday()
    if "movers" in wanted:
        kit.build_movers()
    if "og" in wanted:
        kit.build_og()
    if "site" in wanted:
        kit.build_site()
    kit.write_captions()
    print(f"{len(kit.pages)} pages filled in {kit.html_dir.relative_to(ROOT)}")
    # Only the current set lives in out/: renders of the kinds being rendered whose name isn't in this set go
    # (a call that was withdrawn, the last File). Git history keeps them.
    prefixes = {"file": ("file-",), "flags": ("flags-", "flag-"), "calls": ("calls-", "call-"), "moving": ("moving-",), "monday": ("monday-",), "movers": ("movers-",),
                "og": ("og-",), "site": ("site/tile-",)}
    keep = {pg["png"].resolve() for pg in kit.pages} | {pg["html"].resolve() for pg in kit.pages}
    for kind in wanted:
        for pre in prefixes.get(kind, ()):
            for old in list(kit.out.glob(f"{pre}*.png")) + list(kit.html_dir.glob(f"{pre}*.html")):
                if old.resolve() not in keep:
                    old.unlink()
                    print(f"removed {old.relative_to(ROOT)} (no longer in the set)")
    if args.html_only:
        return
    problems = kit.screenshot(changed_only=args.changed_only)
    if "og" in wanted:
        kit.place_og()
    if "site" in wanted:
        kit.place_site()
    else:  # a single kind still refreshes its own stable copy
        kit.place_latest(wanted)
    if problems:
        print("\nLook at these before posting:")
        for pr in problems:
            print("  " + pr)
        sys.exit(2)
    print("\nclean: nothing overlaps or runs off an edge")


if __name__ == "__main__":
    main()
