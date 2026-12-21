/* Mission Control homepage: the market table and grid.
   The page arrives already rendered by pages/home.py (current data in the HTML);
   this script makes it interactive from the same inlined data, with no fetch. */
(function () {
  "use strict";
  // Old homepage anchors now live on the Research page.
  var OLD = { "#today": 1, "#file": 1, "#flags": 1, "#rip-ev": 1, "#calls": 1, "#drops": 1, "#moving": 1 };
  function goOld() { if (OLD[location.hash]) { location.replace("/research.html" + location.hash); return true; } }
  if (goOld()) return;
  window.addEventListener("hashchange", goOld);

  var node = document.getElementById("mc-data");
  if (!node) return;
  var D = JSON.parse(node.textContent), C = D.cards;
  var $ = function (s) { return document.querySelector(s); };
  var store = { get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
                set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } } };
  var S = { q: "", chip: "all", sort: "price", dir: -1, view: store.get("mc.view") === "grid" ? "grid" : "table", shown: 50 };

  function isN(n) { return typeof n === "number" && isFinite(n); }
  function money(n) { return !isN(n) ? "—" : "$" + (n >= 1000 ? Math.round(n).toLocaleString("en-US") : n.toFixed(2)); }
  function chg(n) {
    if (!isN(n)) return '<span class="dash">—</span>';
    if (n === 0) return '<span class="flat">0.0%</span>';
    return '<span class="' + (n > 0 ? "up" : "down") + '">' + (n > 0 ? "▲ +" : "▼ −") + Math.abs(n).toFixed(1) + "%</span>";
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function spark(v, w, h, fluid) {
    var p = v.filter(isN);
    if (p.length < 2) return '<span class="dash">—</span>';
    var lo = Math.min.apply(0, p), hi = Math.max.apply(0, p), r = hi - lo || 1, pts = [], i;
    for (i = 0; i < v.length; i++) if (isN(v[i])) pts.push((i / (v.length - 1) * w).toFixed(1) + "," + (h - 2 - (v[i] - lo) / r * (h - 4)).toFixed(1));
    var col = p[p.length - 1] > p[0] ? "var(--up)" : p[p.length - 1] < p[0] ? "var(--down)" : "var(--muted)";
    return '<svg width="' + (fluid ? "100%" : w) + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '"' + (fluid ? ' preserveAspectRatio="none"' : "") +
      ' aria-hidden="true"><polyline fill="none" stroke="' + col + '" stroke-width="1.6" points="' + pts.join(" ") + '"/></svg>';
  }
  function href(c) { return "/pokemon/" + c.slug + ".html"; }
  function thinDot(c) { return c.conf === "thin" ? '<i class="tdot" title="Thin data"></i>' : ""; }
  function confIcon(c) { return c.conf === "thin" ? '<i class="thin" title="Thin data: ' + esc(c.why.join(", ")) + '"></i>' : '<i title="Steady data"></i>'; }

  function pass(c) {
    if (S.q && (c.t + " " + c.n + " " + c.set).toLowerCase().indexOf(S.q) < 0) return false;
    switch (S.chip) {
      case "vintage": return c.era === "vintage";
      case "modern": return c.era === "modern";
      case "promo": return c.promo;
      case "u50": return isN(c.price) && c.price < 50;
      case "o100": return isN(c.price) && c.price >= 100;
    }
    return true;
  }
  function sorted() {
    var k = S.sort, d = S.dir;
    return C.filter(pass).sort(function (a, b) {
      var x = k === "name" ? a.t : a[k], y = k === "name" ? b.t : b[k];
      if (k !== "name") { if (!isN(x) && !isN(y)) return 0; if (!isN(x)) return 1; if (!isN(y)) return -1; }
      return d * (x < y ? -1 : x > y ? 1 : 0);
    });
  }
  function nameCell(c) {
    return '<span class="nm1">' + esc(c.t) + ' <span class="dash">' + esc(c.n) + "</span>" + thinDot(c) + '</span><span class="nm2">' +
      esc(c.set) + (c.p && c.p !== "Normal" ? " · " + esc(c.p) : "") + "</span>";
  }
  function th(k, label, cls) {
    var s = S.sort === k ? ' aria-sort="' + (S.dir < 0 ? "descending" : "ascending") + '"' : "";
    return '<th class="' + cls + '" data-k="' + k + '"' + s + ' scope="col">' + label + "</th>";
  }
  function table(rows) {
    var h = "<table><thead><tr>" + th("rank", "#", "rk") + '<th class="art"></th>' + th("name", "Card", "") +
      th("price", "Price", "num") + th("c1", "24h", "num c-24") + th("c7", "7d", "num") + th("c30", "30d", "num c-30") +
      '<th class="c-sp">30d chart</th><th class="conf" title="Data quality"></th></tr></thead><tbody>';
    rows.forEach(function (c) {
      h += '<tr data-h="' + href(c) + '"><td class="rk num">' + c.rank + '</td><td class="art"><img loading="lazy" src="' + c.img +
        '" alt="" width="32" height="44"></td><td><a href="' + href(c) + '">' + nameCell(c) + '</a></td><td class="num">' + money(c.price) +
        '</td><td class="num c-24">' + chg(c.c1) + '</td><td class="num">' + chg(c.c7) + '</td><td class="num c-30">' + chg(c.c30) +
        '</td><td class="c-sp">' + spark(c.spark, 110, 30) + '</td><td class="conf">' + confIcon(c) + "</td></tr>";
    });
    return h + "</tbody></table>";
  }
  function grid(rows) {
    var h = '<div class="grid">';
    rows.forEach(function (c) {
      h += '<a class="gc" href="' + href(c) + '"><img loading="lazy" src="' + c.img + '" alt="' + esc(c.t) + '" width="200" height="280"><span>' +
        '<span class="nm1">' + esc(c.t) + thinDot(c) + '</span><span class="nm2">' + esc(c.set) + " · " + esc(c.n) + '</span></span><span class="row"><b class="num">' +
        money(c.price) + "</b>" + chg(c.c7) + "</span>" + spark(c.spark, 170, 28, true) + "</a>";
    });
    return h + "</div>";
  }
  function render() {
    var all = sorted(), rows = all.slice(0, S.shown), list = $("#list");
    list.innerHTML = (all.length ? (S.view === "grid" ? grid(rows) : table(rows)) : '<p class="empty">No cards</p>') +
      (all.length > S.shown ? '<button class="more" id="more" type="button">More</button>' : "");
    $("#v-table").setAttribute("aria-pressed", S.view === "table");
    $("#v-grid").setAttribute("aria-pressed", S.view === "grid");
    $("#sortsel").value = S.sort;
  }
  function setSort(k) {
    if (S.sort === k) S.dir = -S.dir;
    else { S.sort = k; S.dir = k === "name" || k === "rank" ? 1 : -1; }
    render();
  }

  // events (delegated, so re-rendering keeps them)
  $("#list").addEventListener("click", function (e) {
    var h = e.target.closest("th[data-k]");
    if (h) { setSort(h.getAttribute("data-k")); return; }
    if (e.target.id === "more") { S.shown += 50; render(); return; }
  });
  $("#chips").addEventListener("click", function (e) {
    var b = e.target.closest(".chip");
    if (!b) return;
    S.chip = b.getAttribute("data-c"); S.shown = 50;
    document.querySelectorAll(".chip").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
    render();
  });
  $("#sortsel").addEventListener("change", function () { S.sort = this.value; S.dir = S.sort === "name" || S.sort === "rank" ? 1 : -1; render(); });
  $("#q").addEventListener("input", function () { S.q = this.value.trim().toLowerCase(); S.shown = 50; render(); });
  $("#v-table").addEventListener("click", function () { S.view = "table"; store.set("mc.view", "table"); render(); });
  $("#v-grid").addEventListener("click", function () { S.view = "grid"; store.set("mc.view", "grid"); render(); });
  document.querySelectorAll('[data-tab="movers"]').forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault(); S.sort = "c7"; S.dir = -1; S.chip = "all"; render();
      $("#list").scrollIntoView({ behavior: "smooth" });
    });
  });

  // ---- card panel (Phase 2): opens over the list, one shareable link per card: /?c=<slug> ----
  var BY = {}, SETS = {}, P = { c: null, rng: "30", from: null };
  C.forEach(function (c) { BY[c.slug] = c; });
  var panel = $("#panel"), scrim = $("#scrim");
  function day(s) { return new Date(s + "T00:00:00Z"); }
  function iso(d) { return d.toISOString().slice(0, 10); }
  function fmtDay(s) { var d = day(s); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }); }
  function big(c) { return c.img.replace("_400w", "_in_1000x1000"); }
  function shareUrl(c) { return location.origin + "/?c=" + encodeURIComponent(c.slug); }
  // the daily step series from change points, as_of back to the start of the range
  function daily(series, days) {
    var end = day(D.as_of), first = series.length ? day(series[0][0]) : end, start = days ? new Date(end - days * 864e5) : first, out = [], i = 0, v = null;
    if (start < first) start = first;
    for (var t = new Date(first); t <= end; t = new Date(+t + 864e5)) {
      var k = iso(t);
      while (i < series.length && series[i][0] <= k) v = series[i++][1];
      if (t >= start && isN(v)) out.push([k, v]);
    }
    return out;
  }
  function fromSpark(c, days) {
    var out = [], end = day(D.as_of);
    c.spark.forEach(function (v, i) { if (isN(v) && i >= 30 - days) out.push([iso(new Date(end - (30 - i) * 864e5)), v]); });
    return out;
  }
  function points(c) {
    var d = { "7": 7, "30": 30, "90": 90, all: 0 }[P.rng], s = SETS[c.ss] && SETS[c.ss].cards && SETS[c.ss].cards[c.slug];
    if (s && s.series) return daily(s.series, d);
    return d && d <= 30 ? fromSpark(c, d) : null;   // 90D and All wait for the set file
  }
  function drawChart() {
    var box = $("#pn-chart"), c = P.c; if (!box || !c) return;
    var pts = points(c);
    if (pts === null) { box.innerHTML = '<div class="msg">Loading</div>'; return; }
    if (pts.length < 2) { box.innerHTML = '<div class="msg">—</div>'; return; }
    var W = 1000, H = 300, vals = pts.map(function (p) { return p[1]; }), lo = Math.min.apply(0, vals), hi = Math.max.apply(0, vals), r = hi - lo || 1;
    var X = function (i) { return i / (pts.length - 1) * W; }, Y = function (v) { return H - (v - lo) / r * H; };
    var line = pts.map(function (p, i) { return X(i).toFixed(1) + "," + Y(p[1]).toFixed(1); }).join(" ");
    var col = vals[vals.length - 1] > vals[0] ? "var(--up)" : vals[vals.length - 1] < vals[0] ? "var(--down)" : "var(--muted)";
    box.innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke="' + col +
      '" stroke-width="2.2" vector-effect="non-scaling-stroke" points="' + line + '"/><line id="pn-x" y1="0" y2="' + H +
      '" stroke="var(--muted)" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/></svg>' +
      '<div class="ax"><span>' + fmtDay(pts[0][0]) + "</span><span>" + money(lo) + " – " + money(hi) + "</span><span>" + fmtDay(pts[pts.length - 1][0]) + "</span></div>" +
      '<div class="tip" id="pn-tip" hidden></div>';
    var svg = box.querySelector("svg"), x = $("#pn-x"), tip = $("#pn-tip");
    function at(e) {
      var b = svg.getBoundingClientRect(), cx = (e.touches ? e.touches[0].clientX : e.clientX) - b.left;
      var i = Math.max(0, Math.min(pts.length - 1, Math.round(cx / b.width * (pts.length - 1))));
      x.setAttribute("x1", X(i)); x.setAttribute("x2", X(i)); x.setAttribute("visibility", "visible");
      tip.hidden = false; tip.textContent = fmtDay(pts[i][0]) + " · " + money(pts[i][1]);
      tip.style.left = Math.max(60, Math.min(box.clientWidth - 60, 10 + i / (pts.length - 1) * b.width)) + "px";
    }
    function off() { x.setAttribute("visibility", "hidden"); tip.hidden = true; }
    box.onmousemove = at; box.ontouchstart = at; box.ontouchmove = at; box.onmouseleave = off; box.ontouchend = off;
  }
  function loadSet(c) {
    if (!c.ss || SETS[c.ss]) return;
    SETS[c.ss] = {};
    fetch("/data/market/sets/" + c.ss + ".json").then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { SETS[c.ss] = j || {}; if (P.c && P.c.ss === c.ss) drawChart(); })
      .catch(function () { SETS[c.ss] = { cards: {} }; if (P.c && P.c.ss === c.ss) drawChart(); });
  }
  function sameSet(c) {
    return C.filter(function (x) { return x.set === c.set && x.slug !== c.slug; }).slice(0, 8).map(function (x) {
      return '<a href="' + href(x) + '"><img loading="lazy" src="' + x.img + '" alt=""><span>' + esc(x.t) + '</span><span class="num">' + money(x.price) + "</span></a>";
    }).join("");
  }
  function openCard(slug, push) {
    var c = BY[slug]; if (!c) return false;
    if (!P.c) P.from = document.activeElement;
    P.c = c;
    var same = sameSet(c);
    panel.innerHTML = '<div class="pn-top"><button class="ibtn x" type="button" id="pn-close" aria-label="Close">×</button><span class="sp"></span>' +
      '<button class="ibtn" type="button" id="pn-copy">Copy link</button><a class="ibtn" style="display:grid;place-items:center" href="' + href(c) + '">Card page</a></div>' +
      '<div class="pn-hd"><img class="pn-art" src="' + big(c) + '" alt="' + esc(c.t) + '"><div style="min-width:0"><h2 class="pn-t" id="pn-t">' + esc(c.t) +
      ' <span class="dash">' + esc(c.n) + '</span></h2><div class="pn-s">' + esc(c.set) + (c.p && c.p !== "Normal" ? " · " + esc(c.p) : "") + "</div>" +
      '<div class="pn-p">' + money(c.price) + '</div><div class="pn-d">' + (c.pd ? "Daily price · " + fmtDay(c.pd) : "—") + "</div>" +
      '<dl class="pn-ch"><dt>24h</dt><dt>7d</dt><dt>30d</dt><dd class="num" style="text-align:left">' + chg(c.c1) + '</dd><dd class="num" style="text-align:left">' + chg(c.c7) +
      '</dd><dd class="num" style="text-align:left">' + chg(c.c30) + "</dd></dl>" +
      (c.conf === "thin" ? '<div class="pn-thin" title="' + esc(c.why.join(", ")) + '"><i></i>Thin data</div>' : "") + "</div></div>" +
      '<div class="rng" role="group" aria-label="Range">' + [["7", "7D"], ["30", "30D"], ["90", "90D"], ["all", "All"]].map(function (r) {
        return '<button type="button" data-r="' + r[0] + '" aria-pressed="' + (P.rng === r[0]) + '">' + r[1] + "</button>"; }).join("") + "</div>" +
      '<div class="chart" id="pn-chart"></div>' + (same ? '<h3 class="pn-h">Same set</h3><div class="same">' + same + "</div>" : "");
    panel.hidden = false; scrim.hidden = false; document.body.classList.add("lock");
    panel.scrollTop = 0;
    document.title = c.t + " " + c.n + " · Mission Control";
    if (push) history.pushState({ c: slug }, "", "/?c=" + encodeURIComponent(slug));
    drawChart(); loadSet(c);
    $("#pn-close").focus();
    return true;
  }
  var baseTitle = document.title;
  function closeCard(push) {
    if (!P.c) return;
    P.c = null; panel.hidden = true; scrim.hidden = true; panel.innerHTML = ""; document.body.classList.remove("lock");
    document.title = baseTitle;
    if (push) history.pushState({}, "", "/");
    if (P.from && P.from.focus) P.from.focus();
  }
  function slugOf(a) { var m = /^\/pokemon\/([^/]+)\.html$/.exec(a.getAttribute("href") || ""); return m && BY[m[1]] ? m[1] : null; }
  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (e.target.closest("#pn-close") || e.target === scrim) { closeCard(true); return; }
    var rb = e.target.closest(".rng button");
    if (rb) { P.rng = rb.getAttribute("data-r"); panel.querySelectorAll(".rng button").forEach(function (b) { b.setAttribute("aria-pressed", b === rb); }); drawChart(); return; }
    if (e.target.closest("#pn-copy")) {
      var b = $("#pn-copy"), u = shareUrl(P.c);
      (navigator.clipboard ? navigator.clipboard.writeText(u) : Promise.reject()).then(function () { b.textContent = "Copied"; }, function () { b.textContent = "Copy failed"; });
      return;
    }
    var a = e.target.closest('a[href^="/pokemon/"]'), slug = a && !a.closest(".pn-top") && slugOf(a);
    if (!slug) { var tr = !e.target.closest("a") && e.target.closest("tr[data-h]"); slug = tr && slugOf({ getAttribute: function () { return tr.getAttribute("data-h"); } }); }
    if (slug) { e.preventDefault(); openCard(slug, true); }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && P.c) closeCard(true); });
  window.addEventListener("popstate", function () {
    var s = new URLSearchParams(location.search).get("c");
    if (s && BY[s]) openCard(s, false); else closeCard(false);
  });
  var first = new URLSearchParams(location.search).get("c");
  if (first) openCard(first, false);

  // The server-rendered table already shows the default view; re-render only if a saved choice differs.
  if (S.view !== "table") render();
})();
