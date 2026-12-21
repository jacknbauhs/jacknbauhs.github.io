/* A card page (pokemon/<slug>.html, written by pages/build.py): the price, changes, confidence and chart from the
   card's set file, and the set's other cards with their prices. Uses assets/chart.js. */
(function () {
  "use strict";
  var C = window.MCChart, D = JSON.parse(document.getElementById("card-data").textContent);
  var $ = function (id) { return document.getElementById(id); };
  var CONF = { ok: ["●", "Market price, recent"], thin: ["▲", "Thin: price jumped 3x in one step"], stale: ["◷", "Stale: unchanged 2+ weeks"], held: ["◌", "On hold: TCGplayer's price looks wrong"] };
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  if (D.tcg) $("tcg").href = D.tcg;

  fetch("/data/market/sets/" + encodeURIComponent(D.ss) + ".json").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
    var asOf = j && j.as_of, cards = (j && j.cards) || {}, me = cards[D.slug];
    if (asOf) $("asof").textContent = "Prices as of " + C.fmtDayYear(asOf);
    if (!me || !me.series || !me.series.length || !asOf) { $("gone").hidden = false; $("chart").innerHTML = '<p class="empty">—</p>'; }
    else {
      var f = C.facts(me.series, asOf);
      if (me.held) { f.price = null; f.d1 = f.d7 = f.d30 = null; f.conf = "held"; }   // Mission Control's price hold
      $("px").textContent = C.money(f.price);
      $("conf").innerHTML = '<span class="conf conf-' + f.conf + '" title="' + CONF[f.conf][1] + '">' + CONF[f.conf][0] + '</span> <span class="s">' + CONF[f.conf][1] + "</span>";
      $("d1").innerHTML = C.chg(f.d1); $("d7").innerHTML = C.chg(f.d7); $("d30").innerHTML = C.chg(f.d30);
      if (f.conf === "thin") { $("d30").classList.add("thin"); $("d30").title = "Thin price: this change may not be real"; }
      $("first").textContent = f.first ? C.fmtDay(f.first) : "—";
      C.mount(document.querySelector(".cp-main"), $("chart"), me.series, asOf, "all");
    }
    var rel = D.rel.map(function (x) {
      var s = cards[x.s], f = s && !s.held && s.series && s.series.length && asOf ? C.facts(s.series, asOf) : null;
      return { x: x, f: f };
    }).sort(function (a, b) { return ((b.f && b.f.price) || 0) - ((a.f && a.f.price) || 0); }).slice(0, 12);
    $("rel").innerHTML = rel.map(function (o) {
      var x = o.x, f = o.f || {};
      return '<a class="gc" href="/pokemon/' + esc(x.s) + '.html"><span class="art"><img src="' + esc(x.i.replace("_200w", "_400w")) + '" alt="" loading="lazy" decoding="async">' +
        '<span class="ch">' + C.chg(f.d7) + '</span></span><div class="info"><div class="t">' + esc(x.t) + '</div><div class="s">' + esc(x.n) +
        '</div><div class="row"><span class="p">' + C.money(f.price) + "</span></div></div></a>";
    }).join("");
  }).catch(function () { $("gone").hidden = false; });
})();
