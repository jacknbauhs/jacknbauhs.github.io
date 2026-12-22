/* The live movers showcase on the home page (#weekly): every card on Mission Control's 7-day list, one at a time.
   pages/home.py bakes the data into #wk-data each night (data/movers.json plus 30 days of TCGplayer market price), so
   the showcase follows the board with no request of its own. It advances by itself every SHOW_MS, pauses while the
   pointer or focus is on it or the tab is hidden, and stays still for anyone who asks for reduced motion. */
(function () {
  "use strict";
  var el = document.getElementById("wk-data");
  if (!el) return;
  var D = JSON.parse(el.textContent), ALL = D.items || [];
  if (!ALL.length) return;
  var SHOW_MS = 6000;
  var still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (id) { return document.getElementById(id); };
  var stage = $("wk-stage"), rail = $("wk-rail"), prog = $("wk-prog"), count = $("wk-count"), play = $("wk-play");
  var root = document.getElementById("weekly");
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var LABEL = { UNCONFIRMED: ["Unconfirmed", "No checked sale is behind this move yet."],
                ORGANIC: ["Clean", "The sales checked in the window hold up."] };
  var list = ALL, at = 0, paused = still, hold = false, t0 = 0, raf = 0;

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(v) { return v == null ? "—" : "$" + (v >= 1000 ? Math.round(v).toLocaleString("en-US") : v.toFixed(2)); }
  function day(iso) { if (!iso) return ""; var p = iso.split("-"); return MON[+p[1] - 1] + " " + (+p[2]); }
  function addDays(iso, n) { var d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }

  function chart(m, W) {
    var H = 220;
    W = Math.max(Math.round(W || 560), 240);
    var L = 58, R = 14, T = 26, B = 30, pts = m.line.slice();
    if (!pts.length) return "";
    pts.push([D.days, pts[pts.length - 1][1]]);
    var lo = Infinity, hi = -Infinity;
    pts.forEach(function (p) { lo = Math.min(lo, p[1]); hi = Math.max(hi, p[1]); });
    if (hi - lo < Math.max(hi * 0.04, 0.5)) { lo -= Math.max(hi * 0.02, 0.25); hi += Math.max(hi * 0.02, 0.25); }
    var pad = (hi - lo) * 0.14; lo = Math.max(lo - pad, 0); hi += pad;
    var x = function (d) { return L + (W - L - R) * d / D.days; }, y = function (v) { return T + (H - T - B) * (1 - (v - lo) / (hi - lo)); };
    var raw = (hi - lo) / 4, mag = Math.pow(10, Math.floor(Math.log10(raw))), step = [1, 2, 2.5, 5, 10].map(function (k) { return k * mag; }).filter(function (s) { return s >= raw; })[0];
    var up = m.ch > 0, col = up ? "var(--up)" : "var(--down)", g = "";
    var wx = x(D.days - 7);
    g += '<rect x="' + wx.toFixed(1) + '" y="' + (T - 14) + '" width="' + (W - R - wx).toFixed(1) + '" height="' + (H - B - T + 14) + '" class="wk-win"/>';
    g += '<text x="' + ((wx + W - R) / 2).toFixed(1) + '" y="' + (T - 18) + '" text-anchor="middle" class="wk-wl">7 DAYS</text>';
    for (var v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v).toFixed(1) + '" y2="' + y(v).toFixed(1) + '" class="wk-grid"/>';
      g += '<text x="' + (L - 8) + '" y="' + (y(v) + 4).toFixed(1) + '" text-anchor="end" class="wk-ax">' + (v >= 1000 ? "$" + (v / 1000).toFixed(v % 1000 ? 1 : 0) + "k" : "$" + (v % 1 ? v.toFixed(2) : v)) + "</text>";
    }
    var d = "M" + x(pts[0][0]).toFixed(1) + " " + y(pts[0][1]).toFixed(1);
    for (var i = 1; i < pts.length; i++) d += " H" + x(pts[i][0]).toFixed(1) + " V" + y(pts[i][1]).toFixed(1);
    g += '<path d="' + d + " V" + (H - B) + " H" + x(pts[0][0]).toFixed(1) + ' Z" fill="' + col + '" opacity=".14"/>';
    g += '<path d="' + d + '" class="wk-line" style="stroke:' + col + '" pathLength="1"/>';
    if (m.lp != null) g += '<rect x="' + (x(D.days) - 6).toFixed(1) + '" y="' + (y(m.lp) - 6).toFixed(1) + '" width="12" height="12" class="wk-dot" style="fill:' + col + '"/>';
    g += '<text x="' + L + '" y="' + (H - 8) + '" class="wk-ax">' + day(addDays(D.as_of, -D.days)) + '</text><text x="' + (W - R) + '" y="' + (H - 8) + '" text-anchor="end" class="wk-ax">' + day(D.as_of) + "</text>";
    return '<svg width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="TCGplayer market price, last ' + D.days + ' days">' + g + "</svg>";
  }

  function slide(m, idx) {
    var up = m.ch > 0, lab = LABEL[m.lab] || [m.lab, ""], cls = up ? "up" : "down";
    var href = m.s ? "/pokemon/" + encodeURIComponent(m.s) + ".html" : "#card=";
    var line = [m.set, m.n ? "#" + m.n : "", m.v].filter(Boolean).join(" · ");
    var delta = m.a != null ? (up ? "+" : "−") + money(Math.abs(m.b - m.a)) + " in 7 days" : "in 7 days";
    return '<article class="wk-slide">' +
      '<a class="wk-art" href="' + href + '"><img src="' + esc(m.i) + '" alt="' + esc(m.t) + '" width="300" height="412" onerror="this.style.visibility=\'hidden\'"></a>' +
      '<div class="wk-info">' +
      '<div class="wk-rank">' + (up ? "Rise" : "Fall") + " · " + (idx + 1) + " of " + list.length + "</div>" +
      '<h3 class="wk-name"><a href="' + href + '">' + esc(m.t) + "</a></h3>" +
      '<div class="wk-set">' + esc(line) + "</div>" +
      '<div class="wk-big ' + cls + '"><span class="num">' + (up ? "▲ " : "▼ ") + Math.abs(m.ch).toFixed(1) + '%</span><span class="wk-delta">' + delta + "</span></div>" +
      '<div class="wk-chart"></div>' +
      '<div class="wk-stats"><div><span>Week start</span><b class="num">' + money(m.a) + "</b><i><em>median · </em>" + day(addDays(D.start, -2)) + "–" + (+D.start.slice(8)) + "</i></div>" +
      "<div><span>Week end</span><b class=\"num\">" + money(m.b) + "</b><i><em>median · </em>" + day(addDays(D.as_of, -2)) + "–" + (+D.as_of.slice(8)) + "</i></div>" +
      "<div><span>Latest</span><b class=\"num\">" + money(m.lp) + "</b><i>" + day(m.ld) + "</i></div></div>" +
      '<div class="wk-lab"><span class="wk-chip">' + esc(lab[0]) + "</span>" + esc(lab[1]) + "</div>" +
      "</div></article>";
  }

  function drawChart() {
    var box = stage.querySelector(".wk-chart");
    if (box) box.innerHTML = chart(list[at], box.clientWidth - 6);
  }
  var rt;
  window.addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(drawChart, 120); });

  function drawRail() {
    rail.innerHTML = list.map(function (m, i) {
      return '<button class="wk-th' + (i === at ? " on" : "") + '" data-i="' + i + '" aria-label="' + esc(m.t) + '"><img src="' + esc(m.i) + '" alt="" loading="lazy" width="60" height="82"><span class="num ' + (m.ch > 0 ? "up" : "down") + '">' + (m.ch > 0 ? "+" : "−") + Math.abs(m.ch).toFixed(1) + "%</span></button>";
    }).join("");
  }

  function show(i, dir) {
    at = (i + list.length) % list.length;
    var old = stage.firstChild, html = slide(list[at], at);
    var tmp = document.createElement("div"); tmp.innerHTML = html; var nu = tmp.firstChild;
    if (!still && old) nu.classList.add(dir < 0 ? "in-l" : "in-r");
    stage.innerHTML = ""; stage.appendChild(nu);
    drawChart();
    count.textContent = (at + 1) + " / " + list.length;
    rail.querySelectorAll(".wk-th").forEach(function (b, k) { b.classList.toggle("on", k === at); });
    var th = rail.children[at];
    if (th) rail.scrollTo({ left: th.offsetLeft - rail.clientWidth / 2 + th.clientWidth / 2, behavior: still ? "auto" : "smooth" });
    t0 = performance.now();
    var nx = list[(at + 1) % list.length]; if (nx) { var im = new Image(); im.src = nx.i; }
  }

  function tick(now) {
    if (!paused && !hold && !document.hidden) {
      var f = (now - t0) / SHOW_MS;
      prog.style.transform = "scaleX(" + Math.min(f, 1) + ")";
      if (f >= 1) show(at + 1, 1);
    } else t0 = now - (parseFloat((prog.style.transform.match(/[\d.]+/) || [0])[0]) * SHOW_MS);
    raf = requestAnimationFrame(tick);
  }

  function setPaused(p) { paused = p; play.textContent = p ? "▶" : "❚❚"; play.setAttribute("aria-label", p ? "Play" : "Pause"); }

  $("wk-prev").addEventListener("click", function () { show(at - 1, -1); });
  $("wk-next").addEventListener("click", function () { show(at + 1, 1); });
  play.addEventListener("click", function () { setPaused(!paused); });
  rail.addEventListener("click", function (e) { var b = e.target.closest(".wk-th"); if (b) { var i = +b.dataset.i; show(i, i < at ? -1 : 1); } });
  root.querySelectorAll(".wk-ctl button").forEach(function (b) {
    b.addEventListener("click", function () {
      root.querySelectorAll(".wk-ctl button").forEach(function (x) { x.classList.toggle("on", x === b); });
      var w = b.dataset.w;
      list = ALL.filter(function (m) { return w === "all" || (w === "up" ? m.ch > 0 : m.ch < 0); });
      if (w === "down") list = list.slice().sort(function (p, q) { return p.ch - q.ch; });
      at = 0; drawRail(); show(0, 1);
    });
  });
  stage.addEventListener("pointerenter", function () { hold = true; });
  stage.addEventListener("pointerleave", function () { hold = false; });
  root.addEventListener("focusin", function () { hold = true; });
  root.addEventListener("focusout", function () { hold = false; });
  var sx = null;
  stage.addEventListener("touchstart", function (e) { sx = e.touches[0].clientX; hold = true; }, { passive: true });
  stage.addEventListener("touchend", function (e) {
    hold = false;
    if (sx == null) return; var dx = e.changedTouches[0].clientX - sx; sx = null;
    if (Math.abs(dx) > 40) show(at + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
  });
  root.addEventListener("keydown", function (e) {
    if (e.key === "ArrowRight") { show(at + 1, 1); e.preventDefault(); }
    else if (e.key === "ArrowLeft") { show(at - 1, -1); e.preventDefault(); }
  });

  drawRail(); show(0, 1); setPaused(still);
  if (still) prog.style.transform = "scaleX(0)";
  raf = requestAnimationFrame(tick);
})();
