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
    var tr = e.target.closest("tr[data-h]");
    if (tr && !e.target.closest("a")) location.href = tr.getAttribute("data-h");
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

  // The server-rendered table already shows the default view; re-render only if a saved choice differs.
  if (S.view !== "table") render();
})();
