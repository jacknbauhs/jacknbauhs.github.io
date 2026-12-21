/* The homepage app. index.html (pages/home.py) carries every card in #mkt-data and its first rows as HTML;
   this adds search, sorting, filters, the grid, the Sets and Movers tabs and the side panel. */
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("mkt-data").textContent);
  var ROWS = D.rows, AS_OF = D.as_of, BY = {};
  ROWS.forEach(function (r, i) { r.rank = i + 1; BY[r.s] = r; });
  var $ = function (id) { return document.getElementById(id); };
  var S = { tab: "market", f: "all", set: "", q: "", k: "p", dir: -1, view: "table", limit: 100 };
  var CONF = { ok: ["●", "Market price, recent"], thin: ["▲", "Thin: price jumped 3x in one step"], stale: ["◷", "Stale: unchanged 2+ weeks"] };
  var setCache = {};

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function money(v) {
    if (v == null) return "—";
    return v >= 1000 ? "$" + Math.round(v).toLocaleString("en-US")
      : "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function chg(v) {
    if (v == null) return '<span class="na">—</span>';
    if (Math.abs(v) < 0.05) return '<span class="flat">0.0%</span>';
    return '<span class="' + (v > 0 ? "up" : "down") + '">' + (v > 0 ? "▲ " : "▼ ") + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%</span>";
  }
  function spark(vals, w, h) {
    w = w || 96; h = h || 28;
    var pts = [];
    vals.forEach(function (v, i) { if (v != null) pts.push([i, v]); });
    if (pts.length < 2) return '<svg class="spark" width="' + w + '" height="' + h + '" aria-hidden="true"><line x1="0" y1="' + h / 2 + '" x2="' + w + '" y2="' + h / 2 + '" class="nodata"/></svg>';
    var lo = Math.min.apply(null, pts.map(function (p) { return p[1]; })), hi = Math.max.apply(null, pts.map(function (p) { return p[1]; }));
    var rng = (hi - lo) || 1, n = vals.length - 1;
    var d = pts.map(function (p, k) { return (k ? "L" : "M") + (p[0] / n * w).toFixed(1) + "," + (h - 2 - (p[1] - lo) / rng * (h - 4)).toFixed(1); }).join(" ");
    var a = pts[0][1], b = pts[pts.length - 1][1];
    return '<svg class="spark ' + (b > a ? "up" : b < a ? "down" : "flat") + '" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><path d="' + d + '"/></svg>';
  }
  function conf(c) { return '<span class="conf conf-' + c + '" title="' + CONF[c][1] + '" aria-label="' + CONF[c][1] + '">' + CONF[c][0] + "</span>"; }
  function thumb(r, big) {
    var src = big ? r.i.replace("_200w", "_400w") : r.i;
    return '<span class="thumb"><img src="' + esc(src) + '" alt="" loading="lazy" decoding="async"></span>';
  }

  /* --- what to show ------------------------------------------------------------------------------------------- */
  function pick() {
    var q = S.q.trim().toLowerCase(), terms = q ? q.split(/\s+/) : [];
    var out = ROWS.filter(function (r) {
      if (S.tab === "movers" && (r.c !== "ok" || r.p < 20 || r.d7 == null)) return false;
      if (S.set && r.ss !== S.set) return false;
      switch (S.f) {
        case "v": if (r.e !== "v") return false; break;
        case "m": if (r.e !== "m") return false; break;
        case "promo": if (!r.promo) return false; break;
        case "lt50": if (r.p >= 50) return false; break;
        case "gt100": if (r.p < 100) return false; break;
      }
      if (terms.length) {
        var hay = (r.t + " " + r.set + " " + r.n + " " + r.pr).toLowerCase();
        for (var i = 0; i < terms.length; i++) if (hay.indexOf(terms[i]) < 0) return false;
      }
      return true;
    });
    var k = S.k, dir = S.dir;
    out.sort(function (a, b) {
      var x = k === "rank" ? a.rank : a[k], y = k === "rank" ? b.rank : b[k];
      if (k === "c") { x = { ok: 0, stale: 1, thin: 2 }[x]; y = { ok: 0, stale: 1, thin: 2 }[y]; }
      if (x == null && y == null) return a.rank - b.rank;
      if (x == null) return 1;
      if (y == null) return -1;
      if (typeof x === "string") return dir * x.localeCompare(y);
      return dir * (x - y) || a.rank - b.rank;
    });
    return out;
  }

  function rowHtml(r, i) {
    return '<tr data-s="' + esc(r.s) + '"><td class="rank">' + (i + 1) + '</td><td class="l"><div class="cn">' + thumb(r) +
      '<div><a class="t" href="/pokemon/' + esc(r.s) + '.html">' + esc(r.t) + '</a><span class="s">' + esc(r.set) + " · " + esc(r.n) + "</span></div></div></td>" +
      '<td class="n">' + money(r.p) + '</td><td class="n hm">' + chg(r.d1) + '</td><td class="n">' + chg(r.d7) + '</td><td class="n hm">' + chg(r.d30) +
      '</td><td class="hm sp">' + spark(r.k) + '</td><td class="cf">' + conf(r.c) + "</td></tr>";
  }
  function cardHtml(r) {
    return '<div class="gc" data-s="' + esc(r.s) + '"><span class="art"><img src="' + esc(r.i.replace("_200w", "_400w")) + '" alt="" loading="lazy" decoding="async">' +
      '<span class="ch">' + chg(r.d7) + "</span>" + conf(r.c) + '</span><div class="info"><div class="t">' + esc(r.t) + '</div><div class="s">' + esc(r.set) +
      '</div><div class="row"><span class="p">' + money(r.p) + "</span>" + spark(r.k, 64, 20) + "</div></div></div>";
  }
  function median(a) { a = a.slice().sort(function (x, y) { return x - y; }); var m = a.length >> 1; return a.length ? (a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2) : null; }
  function setsHtml() {
    var g = {};
    ROWS.forEach(function (r) { (g[r.ss] = g[r.ss] || []).push(r); });
    var q = S.q.trim().toLowerCase();
    return Object.keys(g).map(function (ss) {
      var rs = g[ss], ok = rs.filter(function (r) { return r.c === "ok" && r.d7 != null; });
      return { ss: ss, name: rs[0].set, n: rs.length, val: rs.reduce(function (s, r) { return s + r.p; }, 0),
               d7: ok.length ? Math.round(median(ok.map(function (r) { return r.d7; })) * 10) / 10 : null,
               top: rs.reduce(function (a, b) { return b.p > a.p ? b : a; }) };
    }).filter(function (s) { return !q || s.name.toLowerCase().indexOf(q) >= 0; })
      .sort(function (a, b) { return b.val - a.val; })
      .map(function (s) {
        return '<div class="sv" data-ss="' + esc(s.ss) + '">' + thumb(s.top) + '<div class="b"><div class="t">' + esc(s.name) + '</div><div class="s">' +
          s.n + (s.n === 1 ? " card" : " cards") + '</div></div><div class="r"><div>' + money(s.val) + "</div><div>" + chg(s.d7) + "</div></div></div>";
      }).join("");
  }

  function render() {
    document.body.dataset.tab = S.tab;
    document.querySelectorAll(".tabs a[data-tab]").forEach(function (a) { a.classList.toggle("on", a.dataset.tab === S.tab); });
    var sets = S.tab === "sets";
    $("setview").hidden = !sets;
    if (sets) {
      $("tbl").hidden = true; $("grid").hidden = true; $("more").hidden = true;
      var h = setsHtml();
      $("setview").innerHTML = h; $("empty").hidden = !!h; $("count").textContent = "";
      return;
    }
    var list = pick(), shown = list.slice(0, S.limit);
    $("count").textContent = list.length;
    $("empty").hidden = list.length > 0;
    $("more").hidden = list.length <= S.limit;
    var grid = S.view === "grid";
    $("tbl").hidden = grid; $("grid").hidden = !grid;
    if (grid) $("grid").innerHTML = shown.map(cardHtml).join("");
    else $("rows").innerHTML = shown.map(rowHtml).join("");
    document.querySelectorAll(".mkt th[data-k]").forEach(function (th) {
      var on = th.dataset.k === S.k;
      th.classList.toggle("sorted", on); th.classList.toggle("desc", on && S.dir < 0); th.classList.toggle("asc", on && S.dir > 0);
    });
    document.querySelectorAll(".view button").forEach(function (b) { b.classList.toggle("on", b.dataset.v === S.view); });
  }

  /* --- side panel ------------------------------------------------------------------------------------------------ */
  var panelState = null;
  function loadSeries(r) {
    if (setCache[r.ss]) return Promise.resolve(setCache[r.ss]);
    return fetch("data/market/sets/" + encodeURIComponent(r.ss) + ".json").then(function (x) { return x.ok ? x.json() : null; })
      .then(function (j) { setCache[r.ss] = j; return j; }).catch(function () { return null; });
  }
  function dayNum(s) { return Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / 864e5; }
  function dayStr(n) { return new Date(n * 864e5).toISOString().slice(0, 10); }
  function fmtDay(s) { var d = new Date(s + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }); }

  function drawChart(series, range) {
    var end = dayNum(AS_OF), start = range === "all" ? dayNum(series[0][0]) : end - range + 1;
    var pts = [], last = null;
    series.forEach(function (p) { if (dayNum(p[0]) <= start) last = p[1]; });
    if (last != null) pts.push([start, last]);
    series.forEach(function (p) { var d = dayNum(p[0]); if (d > start && d <= end) pts.push([d, p[1]]); });
    if (!pts.length) return '<p class="empty">No price in this window</p>';
    start = pts[0][0];
    pts.push([end, pts[pts.length - 1][1]]);
    var W = 600, H = 230, L = 8, R = 56, T = 14, B = 22;
    var lo = Math.min.apply(null, pts.map(function (p) { return p[1]; })), hi = Math.max.apply(null, pts.map(function (p) { return p[1]; }));
    if (hi === lo) { hi *= 1.05; lo *= 0.95; }
    var span = Math.max(end - start, 1);
    var X = function (d) { return L + (d - start) / span * (W - L - R); }, Y = function (v) { return T + (hi - v) / (hi - lo) * (H - T - B); };
    var d = "";   // a step line: the price holds until the next change
    pts.forEach(function (p, i) { d += i ? "H" + X(p[0]).toFixed(1) + "V" + Y(p[1]).toFixed(1) : "M" + X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1); });
    var area = d + "V" + (H - B) + "H" + X(start).toFixed(1) + "Z";
    var grid = [hi, (hi + lo) / 2, lo].map(function (v) {
      return '<line class="gl" x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '"/><text class="ax" x="' + (W - R + 6) + '" y="' + (Y(v) + 4).toFixed(1) + '">' + money(v) + "</text>";
    }).join("");
    panelState.pts = pts; panelState.X = X; panelState.Y = Y; panelState.dims = [W, H, L, R, T, B];
    return '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Price chart"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8B5CF6" stop-opacity=".35"/><stop offset="1" stop-color="#8B5CF6" stop-opacity="0"/></linearGradient></defs>' +
      grid + '<path class="ar" d="' + area + '"/><path class="ln" d="' + d + '"/>' +
      '<text class="ax" x="' + L + '" y="' + (H - 6) + '">' + fmtDay(dayStr(start)) + '</text><text class="ax" x="' + (W - R) + '" y="' + (H - 6) + '" text-anchor="end">' + fmtDay(AS_OF) + "</text>" +
      '<line class="hv" id="hv" y1="' + T + '" y2="' + (H - B) + '" visibility="hidden"/><circle class="dot" id="hd" r="4" visibility="hidden"/>' +
      '<rect id="hit" x="' + L + '" y="0" width="' + (W - L - R) + '" height="' + H + '" fill="transparent"/></svg><div class="tip" id="tip" hidden></div>';
  }
  function hover(e) {
    var ps = panelState; if (!ps || !ps.pts) return;
    var svg = e.currentTarget.ownerSVGElement, box = svg.getBoundingClientRect(), W = ps.dims[0];
    var cx = ((e.touches ? e.touches[0].clientX : e.clientX) - box.left) / box.width * W;
    var day = null, val = null;
    for (var i = 0; i < ps.pts.length; i++) { if (ps.X(ps.pts[i][0]) <= cx + 0.01) { val = ps.pts[i][1]; } }
    var start = ps.pts[0][0], end = ps.pts[ps.pts.length - 1][0];
    day = Math.round(start + (cx - ps.dims[2]) / (W - ps.dims[2] - ps.dims[3]) * (end - start));
    day = Math.max(start, Math.min(end, day));
    if (val == null) val = ps.pts[0][1];
    var x = ps.X(day), y = ps.Y(val);
    var hv = $("hv"), hd = $("hd"), tip = $("tip");
    hv.setAttribute("x1", x); hv.setAttribute("x2", x); hv.setAttribute("visibility", "visible");
    hd.setAttribute("cx", x); hd.setAttribute("cy", y); hd.setAttribute("visibility", "visible");
    tip.hidden = false; tip.textContent = fmtDay(dayStr(day)) + " · " + money(val);
    tip.style.left = Math.max(60, Math.min(box.width - 60, x / W * box.width)) + "px";
  }
  function unhover() { ["hv", "hd"].forEach(function (id) { var el = $(id); if (el) el.setAttribute("visibility", "hidden"); }); var t = $("tip"); if (t) t.hidden = true; }

  function setRange(range) {
    if (!panelState || !panelState.series) return;
    panelState.range = range;
    document.querySelectorAll(".rng button").forEach(function (b) { b.classList.toggle("on", b.dataset.r === String(range)); });
    $("chart").innerHTML = drawChart(panelState.series, range === "all" ? "all" : +range);
    var hit = $("hit");
    if (hit) { hit.addEventListener("mousemove", hover); hit.addEventListener("touchmove", hover, { passive: true }); hit.addEventListener("mouseleave", unhover); }
  }

  function openPanel(slug, push) {
    var r = BY[slug]; if (!r) return;
    panelState = { slug: slug, range: "all" };
    document.querySelectorAll(".mkt tr.sel").forEach(function (t) { t.classList.remove("sel"); });
    var tr = document.querySelector('.mkt tr[data-s="' + CSS.escape(slug) + '"]'); if (tr) tr.classList.add("sel");
    var rel = ROWS.filter(function (x) { return x.ss === r.ss && x.s !== r.s; }).slice(0, 8);
    $("panel-in").innerHTML =
      '<div class="ph"><span class="art"><img src="' + esc(r.i.replace("_200w", "_400w")) + '" alt="' + esc(r.t) + '"></span><div style="min-width:0"><h2>' + esc(r.t) + "</h2>" +
      '<div class="s">' + esc(r.set) + " · " + esc(r.n) + (r.pr ? " · " + esc(r.pr) : "") + '</div><div class="px">' + money(r.p) + "</div><div>" + conf(r.c) +
      ' <span class="s">' + CONF[r.c][1] + '</span></div></div><button class="x" id="x" aria-label="Close">✕</button></div>' +
      '<div class="kv"><div><div class="k">24h</div><div class="v">' + chg(r.d1) + '</div></div><div><div class="k">7d</div><div class="v">' + chg(r.d7) +
      '</div></div><div><div class="k">30d</div><div class="v">' + chg(r.d30) + "</div></div></div>" +
      '<div class="rng"><button data-r="7">7D</button><button data-r="30">30D</button><button data-r="90">90D</button><button data-r="all" class="on">All</button></div>' +
      '<div class="chart" id="chart"><p class="empty">Loading</p></div>' +
      '<div class="links"><a href="/pokemon/' + esc(r.s) + '.html">Card page</a>' + (r.tcg ? '<a href="' + esc(r.tcg) + '" rel="noopener" target="_blank">TCGplayer ↗</a>' : "") + "</div>" +
      (rel.length ? '<div class="rel"><h3>' + esc(r.set) + "</h3>" + rel.map(function (x) {
        return '<div class="r" data-s="' + esc(x.s) + '">' + thumb(x) + '<span class="t">' + esc(x.t) + '</span><span class="num">' + money(x.p) + '</span><span class="num">' + chg(x.d7) + "</span></div>";
      }).join("") + "</div>" : "");
    $("panel").classList.add("open"); $("panel").setAttribute("aria-hidden", "false"); $("scrim").hidden = false;
    $("panel").scrollTop = 0;
    if (push !== false) history.replaceState(null, "", "#card=" + encodeURIComponent(slug));
    loadSeries(r).then(function (j) {
      if (!panelState || panelState.slug !== slug) return;
      var c = j && j.cards && j.cards[slug];
      if (!c || !c.series || !c.series.length) { $("chart").innerHTML = '<p class="empty">—</p>'; return; }
      panelState.series = c.series;
      setRange("all");
    });
  }
  function closePanel() {
    $("panel").classList.remove("open"); $("panel").setAttribute("aria-hidden", "true"); $("scrim").hidden = true; panelState = null;
    document.querySelectorAll(".mkt tr.sel").forEach(function (t) { t.classList.remove("sel"); });
    if (/^#card=/.test(location.hash)) history.replaceState(null, "", location.pathname + location.search);
  }

  /* --- wiring ---------------------------------------------------------------------------------------------------- */
  function fromHash() {
    var h = decodeURIComponent(location.hash.slice(1));
    if (h.indexOf("card=") === 0) { render(); openPanel(h.slice(5), false); return; }
    if (h.indexOf("set=") === 0) { S.tab = "market"; S.set = h.slice(4); $("set").value = S.set; }
    else if (h === "sets" || h === "movers") S.tab = h;
    else if (!h) S.tab = "market";
    if (S.tab === "movers") { S.k = "d7"; S.dir = -1; }
    S.limit = 100; render();
  }
  var qt;
  $("q").addEventListener("input", function (e) { clearTimeout(qt); qt = setTimeout(function () { S.q = e.target.value; S.limit = 100; render(); }, 60); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== $("q")) { e.preventDefault(); $("q").focus(); }
    else if (e.key === "Escape") { if (panelState) closePanel(); else if (document.activeElement === $("q")) $("q").blur(); }
  });
  document.querySelectorAll(".chip").forEach(function (b) {
    b.addEventListener("click", function () {
      S.f = b.dataset.f; S.limit = 100;
      document.querySelectorAll(".chip").forEach(function (x) { x.classList.toggle("on", x === b); });
      if (S.tab === "sets") { S.tab = "market"; history.replaceState(null, "", location.pathname); }
      render();
    });
  });
  $("set").addEventListener("change", function () { S.set = this.value; S.limit = 100; if (S.tab === "sets") S.tab = "market"; render(); });
  document.querySelectorAll(".view button").forEach(function (b) { b.addEventListener("click", function () { S.view = b.dataset.v; render(); }); });
  document.querySelectorAll(".mkt th[data-k]").forEach(function (th) {
    th.addEventListener("click", function (e) {
      if (e.target.closest("a")) return;
      var k = th.dataset.k;
      if (S.k === k) S.dir = -S.dir; else { S.k = k; S.dir = (k === "t" || k === "rank" || k === "c") ? 1 : -1; }
      render();
    });
  });
  document.querySelectorAll(".tabs a[data-tab]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault(); S.tab = a.dataset.tab; S.limit = 100;
      if (S.tab === "movers") { S.k = "d7"; S.dir = -1; } else if (S.tab === "market") { S.k = "p"; S.dir = -1; }
      history.replaceState(null, "", S.tab === "market" ? location.pathname : "#" + S.tab);
      render();
    });
  });
  $("more").addEventListener("click", function () { S.limit += 200; render(); });
  function onCard(e) {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
    var el = e.target.closest("[data-s]"); if (!el) return;
    e.preventDefault(); openPanel(el.dataset.s);
  }
  $("rows").addEventListener("click", onCard);
  $("grid").addEventListener("click", onCard);
  $("setview").addEventListener("click", function (e) {
    var el = e.target.closest("[data-ss]"); if (!el) return;
    S.tab = "market"; S.set = el.dataset.ss; $("set").value = S.set; S.limit = 100;
    history.replaceState(null, "", "#set=" + encodeURIComponent(S.set)); render(); window.scrollTo({ top: 0, behavior: "smooth" });
  });
  document.querySelectorAll(".ticker a[href^='#card='], .tiles a[href^='#card=']").forEach(function (a) {
    a.addEventListener("click", function (e) { e.preventDefault(); openPanel(decodeURIComponent(a.getAttribute("href").slice(6))); });
  });
  document.querySelectorAll(".tiles a[href^='#set=']").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault(); S.tab = "market"; S.set = decodeURIComponent(a.getAttribute("href").slice(5)); $("set").value = S.set; S.limit = 100;
      history.replaceState(null, "", a.getAttribute("href")); render();
      $("tbl").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
  $("panel").addEventListener("click", function (e) {
    if (e.target.closest("#x")) { closePanel(); return; }
    var b = e.target.closest(".rng button"); if (b) { setRange(b.dataset.r); return; }
    var rr = e.target.closest(".rel .r"); if (rr) openPanel(rr.dataset.s);
  });
  $("scrim").addEventListener("click", closePanel);
  window.addEventListener("hashchange", fromHash);
  if (location.hash) fromHash(); else render();
})();
