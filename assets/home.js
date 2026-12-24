/* The homepage app. index.html (pages/home.py) carries every card in #mkt-data and its first rows as HTML;
   this adds search, sorting, filters, the grid, the Sets and Movers tabs and the side panel. */
(function () {
  "use strict";
  // Old homepage anchors now live on the Research page.
  var OLD = { "#today": 1, "#file": 1, "#flags": 1, "#rip-ev": 1, "#calls": 1, "#drops": 1, "#moving": 1 };
  function goOld() { if (OLD[location.hash]) { location.replace("/research.html" + location.hash); return true; } return false; }
  if (goOld()) return;
  var store = { get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
                set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } } };
  var D = JSON.parse(document.getElementById("mkt-data").textContent);
  var ROWS = D.rows, AS_OF = D.as_of, BY = {};
  ROWS.forEach(function (r, i) { r.rank = i + 1; BY[r.s] = r; });
  var $ = function (id) { return document.getElementById(id); };
  var S = { tab: "market", f: "all", set: "", q: "", k: "p", dir: -1, view: store.get("mc.view") === "grid" ? "grid" : "table", limit: 100 };
  var CONF = { ok: ["●", "Market price, recent"], thin: ["▲", "Thin: odd jumps or short history"], stale: ["◷", "Stale: unchanged 7+ days"], check: ["?", "Check: price looks mismatched"], held: ["◌", "On hold: TCGplayer's price looks wrong"] };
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
  function spark(vals, w, h, thin) {
    w = w || 96; h = h || 28;
    var pts = [];
    vals.forEach(function (v, i) { if (v != null) pts.push([i, v]); });
    if (pts.length < 2) return '<svg class="spark" width="' + w + '" height="' + h + '" aria-hidden="true"><line x1="0" y1="' + h / 2 + '" x2="' + w + '" y2="' + h / 2 + '" class="nodata"/></svg>';
    var lo = Math.min.apply(null, pts.map(function (p) { return p[1]; })), hi = Math.max.apply(null, pts.map(function (p) { return p[1]; }));
    var rng = (hi - lo) || 1, n = vals.length - 1;
    var d = pts.map(function (p, k) { return (k ? "L" : "M") + (p[0] / n * w).toFixed(1) + "," + (h - 2 - (p[1] - lo) / rng * (h - 4)).toFixed(1); }).join(" ");
    var a = pts[0][1], b = pts[pts.length - 1][1];
    return '<svg class="spark ' + (b > a ? "up" : b < a ? "down" : "flat") + (thin ? " thin" : "") + '" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><path d="' + d + '"/></svg>';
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
        case "lt50": if (r.p == null || r.p >= 50) return false; break;
        case "gt100": if (r.p == null || r.p < 100) return false; break;
      }
      if (terms.length) {
        var hay = (r.t + " " + r.set + " " + r.n + " " + r.pr + " " + (r.nk || "")).toLowerCase();
        for (var i = 0; i < terms.length; i++) if (hay.indexOf(terms[i]) < 0) return false;
      }
      return true;
    });
    var k = S.k, dir = S.dir;
    out.sort(function (a, b) {
      var x = k === "rank" ? a.rank : a[k], y = k === "rank" ? b.rank : b[k];
      if (k === "c") { x = { ok: 0, stale: 1, thin: 2, check: 3, held: 4 }[x]; y = { ok: 0, stale: 1, thin: 2, check: 3, held: 4 }[y]; }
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
      '<td class="n pr">' + money(r.p) + '</td><td class="n">' + chg(r.d7) + '</td><td class="n hm' + (r.c === "thin" || r.c === "check" ? ' thin" title="Thin price: this change may not be real' : "") + '">' + chg(r.d30) +
      '</td><td class="hm sp' + (isThin(r) ? ' thin" title="Thin price: this line may not be real' : "") + '">' + spark(r.k, 96, 28, isThin(r)) + '</td><td class="cf">' + conf(r.c) + "</td></tr>";
  }
  function isThin(r) { return r.c === "thin" || r.c === "check"; }
  function cardHtml(r) {
    return '<div class="gc" data-s="' + esc(r.s) + '"><span class="art"><img src="' + esc(r.i.replace("_200w", "_400w")) + '" alt="" loading="lazy" decoding="async">' +
      '<span class="ch">' + chg(r.d7) + "</span>" + conf(r.c) + '</span><div class="info"><div class="t">' + esc(r.t) + '</div><div class="s">' + esc(r.set) +
      '</div><div class="row"><span class="p">' + money(r.p) + "</span>" + spark(r.k, 64, 20, isThin(r)) + "</div></div></div>";
  }
  function median(a) { a = a.slice().sort(function (x, y) { return x - y; }); var m = a.length >> 1; return a.length ? (a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2) : null; }
  /* Sets: a treemap. Area is the set's tracked value (the sum of its cards' prices on the board), colour its median
     7-day move over cards with a recent, non-thin price; a set with none is grey and shows a dash. */
  function setStats() {
    var g = {}, q = S.q.trim().toLowerCase();
    ROWS.forEach(function (r) { (g[r.ss] = g[r.ss] || []).push(r); });
    return Object.keys(g).map(function (ss) {
      var rs = g[ss], ok = rs.filter(function (r) { return r.c === "ok" && r.d7 != null; });
      return { ss: ss, name: rs[0].set, n: rs.length, val: rs.reduce(function (s, r) { return s + r.p; }, 0),
               d7: ok.length ? Math.round(median(ok.map(function (r) { return r.d7; })) * 10) / 10 : null };
    }).filter(function (s) { return !q || s.name.toLowerCase().indexOf(q) >= 0; })
      .sort(function (a, b) { return b.val - a.val; });
  }
  function worst(row, side) {
    var s = 0, mx = 0, mn = Infinity;
    row.forEach(function (r) { s += r.a; mx = Math.max(mx, r.a); mn = Math.min(mn, r.a); });
    return Math.max(side * side * mx / (s * s), s * s / (side * side * mn));
  }
  function squarify(items, x, y, w, h) {
    var out = [];
    items = items.slice();
    while (items.length) {
      var side = Math.min(w, h), row = [items.shift()];
      while (items.length && worst(row.concat(items[0]), side) <= worst(row, side)) row.push(items.shift());
      var sum = row.reduce(function (t, r) { return t + r.a; }, 0);
      if (w >= h) {
        var cw = sum / h, yy = y;
        row.forEach(function (r) { var rh = r.a / cw; out.push({ s: r.s, x: x, y: yy, w: cw, h: rh }); yy += rh; });
        x += cw; w -= cw;
      } else {
        var ch = sum / w, xx = x;
        row.forEach(function (r) { var rw = r.a / ch; out.push({ s: r.s, x: xx, y: y, w: rw, h: ch }); xx += rw; });
        y += ch; h -= ch;
      }
    }
    return out;
  }
  function heatColor(v) {
    if (v == null) return "var(--surface)";
    if (Math.abs(v) < 0.05) return "#1C1F4A";
    var t = Math.min(Math.abs(v) / 10, 1), a = (0.14 + 0.62 * t).toFixed(2);
    return v > 0 ? "rgba(52,211,153," + a + ")" : "rgba(248,113,113," + a + ")";
  }
  function signed(v) { return v == null ? "—" : Math.abs(v) < 0.05 ? "0.0%" : (v > 0 ? "▲ " : "▼ ") + Math.abs(v).toFixed(1) + "%"; }
  function renderHeat() {
    var box = $("setview"), sets = setStats();
    if (!sets.length) { box.innerHTML = ""; return false; }
    var W = box.clientWidth || 360, H = W > 720 ? Math.max(460, Math.min(Math.round(W * 0.5), innerHeight - 230)) : Math.round(W * 1.55);
    var total = sets.reduce(function (t, s) { return t + s.val; }, 0);
    var items = sets.map(function (s) { return { s: s, a: s.val / total * W * H }; });
    var html = squarify(items, 0, 0, W, H).map(function (t) {
      t.x = Math.min(t.x, W - 1); t.y = Math.min(t.y, H - 1);       // float drift at the tail
      t.w = Math.max(1, Math.min(t.w, W - t.x)); t.h = Math.max(1, Math.min(t.h, H - t.y));
      var s = t.s, big = t.w > 92 && t.h > 42, bigger = t.w > 130 && t.h > 72;
      var tip = s.name + " · " + money(s.val) + " · 7d " + signed(s.d7) + " · " + s.n + (s.n === 1 ? " card" : " cards");
      return '<div class="ht' + (Math.min(t.w, t.h) < 16 ? " sm" : "") + '" data-ss="' + esc(s.ss) + '" title="' + esc(tip) + '" style="left:' + t.x.toFixed(1) + "px;top:" + t.y.toFixed(1) +
        "px;width:" + t.w.toFixed(1) + "px;height:" + t.h.toFixed(1) + "px;background:" + heatColor(s.d7) + '">' +
        (big ? '<span class="hn">' + esc(s.name) + '</span><span class="hc">' + signed(s.d7) + "</span>" : "") +
        (bigger ? '<span class="hv num">' + money(s.val) + "</span>" : "") + "</div>";
    }).join("");
    box.style.height = H + "px";
    box.innerHTML = html + '<div class="hlegend" aria-hidden="true"><span>▼ 10%</span><i></i><span>▲ 10%</span><span class="hk">Size: value · Color: 7d</span></div>';
    return true;
  }

  function render() {
    document.body.dataset.tab = S.tab;
    document.querySelectorAll(".tabs a[data-tab]").forEach(function (a) { a.classList.toggle("on", a.dataset.tab === S.tab); });
    var sets = S.tab === "sets";
    $("setview").hidden = !sets;
    if (sets) {
      $("tbl").hidden = true; $("grid").hidden = true; $("more").hidden = true;
      $("empty").hidden = renderHeat(); $("count").textContent = "";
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
      '</div></div><div><div class="k">30d</div><div class="v' + (r.c === "thin" || r.c === "check" ? ' thin" title="Thin price: this change may not be real' : "") + '">' + chg(r.d30) + "</div></div></div>" +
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
      MCChart.mount($("panel-in"), $("chart"), c.series, AS_OF, "all");
    });
  }
  function closePanel() {
    $("panel").classList.remove("open"); $("panel").setAttribute("aria-hidden", "true"); $("scrim").hidden = true; panelState = null;
    document.querySelectorAll(".mkt tr.sel").forEach(function (t) { t.classList.remove("sel"); });
    if (/^#card=/.test(location.hash)) history.replaceState(null, "", location.pathname + location.search);
  }

  /* --- wiring ---------------------------------------------------------------------------------------------------- */
  function fromHash() {
    if (goOld()) return;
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
  document.querySelectorAll(".view button").forEach(function (b) { b.addEventListener("click", function () { S.view = b.dataset.v; store.set("mc.view", S.view); render(); }); });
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
    var rr = e.target.closest(".rel .r"); if (rr) openPanel(rr.dataset.s);
  });
  $("scrim").addEventListener("click", closePanel);
  window.addEventListener("hashchange", fromHash);
  var rt;
  window.addEventListener("resize", function () { if (S.tab === "sets") { clearTimeout(rt); rt = setTimeout(renderHeat, 120); } });
  var q0 = new URLSearchParams(location.search).get("q");
  if (q0) { $("q").value = q0; S.q = q0; }
  if (location.hash) fromHash(); else render();
})();
