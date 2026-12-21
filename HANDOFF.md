# HANDOFF: the board homepage rebuild (board.jacknbauhs.com)

Branch `claude/board-market-app`. Phase 0 (audit and mockup) is approved. **Phase 1 (the real homepage) is approved (2026-12-21), but not deployed. Merging waits for Jack's word.** Phase 2 (the card panel) is approved (2026-12-21). Phase 3 (the Sets heatmap) is approved (2026-12-21). **All three phases are approved. Merging into `main`, which is the deploy, waits for Jack's word.** Nothing is deployed, and `main`, the nightly job and the render workflow are untouched.

## Phase 1: the homepage

- **Files:** `pages/home.py` (builder), `pages/home_template.html` (shell), `assets/home.css`, `assets/home.js`, and the generated `index.html`. The old homepage moved, unchanged apart from its title and nav, to `research.html` (The File, Calls, Drops, Rip EV, method notes).
- **Build:** `python3 pages/home.py` reads `data/market/` and writes `index.html` with the first 50 rows, the ticker and the tiles already in the HTML, plus all 563 cards inlined as JSON. No fetch. The first paint shows Dec 19, not Sep 28. `--check` builds without writing.
- **Old links:** `/#today`, `#file`, `#flags`, `#rip-ev`, `#calls`, `#drops` and `#moving` redirect to the same anchor on `/research.html`.
- **Thin prices** (194 of 563) get a hollow amber dot, and they stay out of the ticker and the tiles. A price is thin if it's stale, unchanged for 7+ days, has 2+ swings of ±50% in 90 days, a 30-day move of ±100% or more, or a series under 45 days old.
- **Aquapolis Lugia +800%:** it isn't a move. Its TCGplayer series whipsaws 4500 → 500 (Oct 9) → 2000 → 500 (Oct 16) → 4500 (Dec 2), and the 30-day base lands on a $500 print. It's marked thin and kept out of the ticker and tiles. The table still shows the real computed number.
- **Tests (2026-12-21, local server, Playwright):**
  - No-JS render: 50 rows, Dec 19 footer, no "Sep 28", no "live".
  - The server HTML matches the JS render exactly.
  - Sorting works up and down.
  - Under $50, search and grid all work, and the grid choice persists after a reload.
  - The old-hash redirect works, `research.html` renders, and there are no JS errors.
  - Fully visible rows: desktop table 10, phone table 9. The phone grid shows 2 large cards above the fold, by design.
- **Screens:** `mockup/screens/p1-*.png`.
- **Nightly refresh (approved 2026-12-21, done):** `pages/build.py` now calls `pages/home.py`, so the existing render workflow rewrites `index.html` each night after `board_publish`. It keeps the `og.png?v=` stamp that `share/render.py` writes. No change to the nightly job or `render.yml`.
- **Not built yet:** the card panel (Phase 2) and the Sets heatmap (Phase 3, the tab is greyed out). Movers sorts by 7d. Rip EV links to the Research page.

## The mockup

- **File:** `mockup/index.html`, one self-contained page with all 563 cards inlined, so the first paint already shows Dec 19 prices.
- **Builder:** `mockup/build_mockup.py` reads `data/market/` and fills `mockup/template.html`.
- **Screens:** `mockup/screens/` holds desktop 1440×900 and phone 390×844, table and grid. Fully visible rows are 10 on desktop and 9 on phone.
- **Works:** search, filter chips, sort (click a header, or the dropdown), the table/grid toggle (remembered in `localStorage`), the ticker (pauses on hover or focus; no motion under reduced-motion), and the three tiles (swipe on phone).
- **Not built yet** (Phase 1 to 3): the card panel, the Sets heatmap, and the Movers and Rip EV tabs. A card click goes to its existing `/pokemon/<slug>.html` page.

## Run

```bash
python3 mockup/build_mockup.py          # rebuilds mockup/index.html from data/market/
python3 -m http.server 8765             # from the repo root
# open http://localhost:8765/mockup/index.html
```

## Deploy, and roll back (not done; needs Jack's approval)

- **How the site deploys:** GitHub Pages serves this repo, with `CNAME` = board.jacknbauhs.com and `.nojekyll`. It most likely publishes from `main`, but the Pages settings weren't readable from this session.
- **Deploy:** merge the phase's PR into `main` on Jack's word.
- **Roll back:** revert that merge commit on `main` (`git revert -m 1 <merge>`). Pages republishes the old homepage. The data files are separate and are unaffected either way.
- **Nightly data:** Mission Control's `board_publish` job (08:15 CT) commits `data/*.json` through the GitHub API. Then `render.yml` rebuilds `index.html`, `card.html`, `pokemon/*` and the share images, and commits them. Phase 1 must keep `index.html` in step with that workflow: the workflow, not a hand edit, should write the current data into the HTML. **That means a change to `pages/build.py` or `render.yml`, which needs Jack's approval first.** The nightly job itself would not change.

## Phase 2: the card panel

- **Opens from:** a table row, a grid card, a ticker item, a tile, or a same-set card. Desktop shows a 480px side panel; phone shows it full screen.
- **Shows:** big art, price, the date the price is from ("Daily price · Dec 6"), and 24h, 7d and 30d changes. A "Thin data" badge appears when it applies (hover shows the reasons).
- **Chart:** 7D, 30D, 90D and All, with a hover or touch crosshair and the date and price under it. 7D and 30D draw at once from the inlined data. 90D and All fetch that set's static file, `data/market/sets/<set>.json`, from the same site on first open, with no new service. History starts Sep 28, so 90D and All are almost the same today.
- **Same set:** up to 8 cards from the same set, by price.
- **Shareable link:** every card has `/?c=<slug>`, which opens the panel directly. Copy link puts it on the clipboard. Back and forward move between cards, and Escape, ×, or a click outside closes the panel. The existing `/pokemon/<slug>.html` page is linked as "Card page". It stays the link that no-JS visitors and link previews use.
- **Tests (2026-12-21, Playwright):** open from a row and from a tile, all four ranges, hover values, same-set navigation, back, Escape, the outside click, deep link, phone full screen, and no JS errors.
- **Screens:** `mockup/screens/p2-*.png`.
- **Known limit:** a shared `/?c=` link previews as the homepage on social sites, because the page is static. The Card page link previews the card.

## Phase 3: the Sets heatmap

- **Where:** the Sets tab, at `/?tab=sets`. It draws in the page from the inlined data, with no fetch. The ticker and tiles stay on screen above it.
- **Tile size:** a set's tracked value, which is the sum of current prices of the cards Mission Control tracks in that set. It's not the whole set's value, so the header says "size = tracked value". There are 136 sets.
- **Tile color:** the set's value-weighted 7-day change. Dark is no change; it goes red or green, reaching full strength at ±10%. Every tile label carries a sign and an arrow, and the smallest tiles show the figures on hover or in their screen-reader label.
- **Clicking a set:** goes back to Market filtered to that set, with a removable set chip. Movers and Market return from Sets, and back and forward work.
- **Read with care:** a set with few tracked cards moves with its biggest card. SM - Team Up's +14.9% is mostly Latias & Latios GX.
- **Tests (2026-12-21, Playwright):** 136 tiles that fill the map exactly, the set filter and clearing it, back, Movers, and no JS errors.
- **Screens:** `mockup/screens/p3-*.png`.

## Audit findings

1. **Stack:**
   - A static site: plain HTML, `assets/board.js`/`board.css` for the homepage and `assets/market.js`/`market.css` for `/pokemon/`. No framework.
   - Python only in CI: `pages/build.py` and `share/render.py`, with jinja2 and Playwright.
   - **Data sources:** TCGplayer market prices via tcgcsv.com, written nightly by Mission Control (`data/market/`), plus `movers.json`, `rip_ev.json`, `file.json`, `calls.json`, `drops.json`, `watching.json`, `flags.json`, `digest.json` and `meta.json`.
2. **Anthropic / Claude:**
   - **The board uses no API key and no Claude service**: nothing in this repo or its workflow calls one.
   - **Mission Control (Railway) does**, through `ANTHROPIC_API_KEY`, on demand only: the daily brief (`POST /api/brief/generate`, `agents/analyst.py`, Sonnet), captions (`/admin/caption` and the Telegram recap, `captions.py`, Haiku), and `agents/catalyst.py` and `agents/news_surface.py`, which nothing calls any more.
   - None of them runs on a schedule, and none feeds the board.
   - Whether the key is set on Railway wasn't checked: it can only be checked by calling the API, which would spend.
3. **Fields we really have**, from `data/market/index.json`, 563 cards, as of 2026-12-19:
   - **Images:** all 563, from TCGplayer's CDN (`_200w`). `_400w` and `_in_1000x1000` exist too, and the grid uses `_400w`. These are hotlinked. If that's ever a problem, a free source is the Pokémon TCG API's image CDN (images.pokemontcg.io, no key).
   - **Daily history:** per-card price points since 2026-09-28 in `data/market/sets/*.json`, recorded **only when the price changed** (median 19 points; 1 to 83). Daily values are a step line, and a 24h change can be derived. The prices are daily, not live.
   - **Volume and sales:** **none on the board.** tcgcsv carries no volume. Mission Control holds sold sales only for 6 graded cards, and that feed has stalled since Nov 27 (MC LOOP LEDGER 112).
   - **Also present:** `ch7`, `ch30`, `stale`, `price_date`, `released`, `rarity`, `printing`, `number` and a TCGplayer link.
   - **Not present:** set value (the heatmap would size sets by the sum of their **tracked** cards' prices, not the whole set), sales counts and confidence beyond `stale`.
4. **Aquapolis Lugia 149/147 at +800% over 30 days is a thin-market artifact.**
   - Its TCGplayer market price jumps $4,500 → $500 (Oct 9) → $2,000 → $500 (Oct 16) → $4,500 (Dec 2) → $3,500 → $4,500 (Dec 6).
   - The 30-day baseline lands on the $500 point, so $500 → $4,500 reads as +800%. Its last change is Dec 6, yet `stale` is false.
   - **Skyridge Gengar H9 has the same problem:** +9,378.6%, from a first point of $3.50 on Nov 18 to $331.75.
5. **Rule for the ticker and tiles** (mockup): a card is "thin" and stays out if any of these holds:
   - Mission Control's `stale` flag;
   - no price change in more than 7 days;
   - two or more ±50% jumps in 90 days;
   - |30d| of 100% or more;
   - a history under 45 days old.

   That marks **194 of 563** (unchanged 7d+ 177, stale 30, new series 16, whipsaw 13, 30d jump 4). Thin cards stay in the table with a hollow amber dot.
6. **The "Sep 28" bug:** the static `index.html` hard-codes "Updated Mon Sep 28, 2026" and Sep 28 captions until `board.js` fetches the data. The mockup inlines the data instead. Phase 1 needs the render workflow to write it (see Deploy).

## Assumptions to confirm

- **Era cutoffs:** "Vintage" = released before 2003-07-01 (the WotC era, 86 cards). "Modern" = released 2020 or later. Everything between shows only under All.
- **"Promos"** = TCGplayer rarity "Promo" (142 cards).
- **"Hottest set"** = the highest median 7-day change among sets with 3 or more steady cards. The tile's chart is that set's top mover, not a set index.

## What's next

- **After Phase 3:** merge `claude/board-market-app` into `main` on Jack's word. That is the deploy; the roll-back steps are above.
