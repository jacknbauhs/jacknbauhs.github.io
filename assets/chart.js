/* MCChart: the board's price chart (homepage side panel and card pages). A step line, since the data keeps a point
   only when the price changed: the price holds until the next point. Hover or drag shows the date and price.
   Also the shared number helpers, so the homepage and the card pages print the same way. */
(function () {
  "use strict";
  function money(v) {
    if (v == null) return "—";
    return v >= 1000 ? "$" + Math.round(v).toLocaleString("en-US")
      : "$" + v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function chg(v) {
    if (v == null) return '<span class="na">—</span>';
    if (Math.abs(v) < 0.05) return '<span class="flat">0.0%</span>';
    return '<span class="' + (v > 0 ? "up" : "down") + '">' + (v > 0 ? "▲ " : "▼ ") +
      Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%</span>";
  }
  function dayNum(s) { return Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / 864e5; }
  function dayStr(n) { return new Date(n * 864e5).toISOString().slice(0, 10); }
  function fmtDay(s) { return new Date(s + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }); }
  function fmtDayYear(s) { return new Date(s + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" }); }

  /* The last price on or before `day` (YYYY-MM-DD), or null before the first point. */
  function priceOn(series, day) {
    var out = null, t = dayNum(day);
    for (var i = 0; i < series.length; i++) { if (dayNum(series[i][0]) > t) break; out = series[i][1]; }
    return out;
  }
  function pct(a, b) { return a && b ? Math.round((a / b - 1) * 1000) / 10 : null; }
  /* The same numbers and confidence pages/home.py writes for the homepage. */
  function facts(series, asOf, staleDays, jump) {
    staleDays = staleDays || 14; jump = jump || 3;
    var end = dayNum(asOf), now = priceOn(series, asOf);
    var at = function (d) { return priceOn(series, dayStr(end - d)); };
    var start = end - 90, steps = [], before = null;
    series.forEach(function (p) { var d = dayNum(p[0]); if (d <= start) before = p[1]; else if (d <= end) steps.push(p[1]); });
    if (before != null) steps.unshift(before);
    var thin = false;
    for (var i = 1; i < steps.length; i++) if (steps[i] && steps[i - 1] && Math.max(steps[i], steps[i - 1]) / Math.min(steps[i], steps[i - 1]) >= jump) thin = true;
    var last = null;
    series.forEach(function (p) { if (dayNum(p[0]) <= end) last = p[0]; });
    var stale = last ? end - dayNum(last) > staleDays : true;
    return { price: now, priceDate: last, d1: pct(now, at(1)), d7: pct(now, at(7)), d30: pct(now, at(30)),
             first: series.length ? series[0][0] : null, conf: thin ? "thin" : (stale ? "stale" : "ok") };
  }

  function draw(box, series, asOf, range) {
    var end = dayNum(asOf), start = range === "all" ? dayNum(series[0][0]) : end - range + 1;
    var pts = [], last = null;
    series.forEach(function (p) { if (dayNum(p[0]) <= start) last = p[1]; });
    if (last != null) pts.push([start, last]);
    series.forEach(function (p) { var d = dayNum(p[0]); if (d > start && d <= end) pts.push([d, p[1]]); });
    if (!pts.length) { box.innerHTML = '<p class="empty">—</p>'; return; }
    start = pts[0][0];
    pts.push([end, pts[pts.length - 1][1]]);
    var W = 600, H = 230, L = 8, R = 58, T = 14, B = 22;
    var vals = pts.map(function (p) { return p[1]; });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (hi === lo) { hi *= 1.05; lo *= 0.95; }
    var span = Math.max(end - start, 1);
    var X = function (d) { return L + (d - start) / span * (W - L - R); };
    var Y = function (v) { return T + (hi - v) / (hi - lo) * (H - T - B); };
    var d = "";
    pts.forEach(function (p, i) { d += i ? "H" + X(p[0]).toFixed(1) + "V" + Y(p[1]).toFixed(1) : "M" + X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1); });
    var area = d + "V" + (H - B) + "H" + X(start).toFixed(1) + "Z";
    var grid = [hi, (hi + lo) / 2, lo].map(function (v) {
      return '<line class="gl" x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '"/>' +
        '<text class="ax" x="' + (W - R + 6) + '" y="' + (Y(v) + 4).toFixed(1) + '">' + money(v) + "</text>";
    }).join("");
    box.innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Price chart">' +
      '<defs><linearGradient id="mcg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9B6AD6" stop-opacity=".35"/><stop offset="1" stop-color="#9B6AD6" stop-opacity="0"/></linearGradient></defs>' +
      grid + '<path class="ar" d="' + area + '"/><path class="ln" d="' + d + '"/>' +
      '<text class="ax" x="' + L + '" y="' + (H - 6) + '">' + fmtDay(dayStr(start)) + '</text>' +
      '<text class="ax" x="' + (W - R) + '" y="' + (H - 6) + '" text-anchor="end">' + fmtDay(asOf) + "</text>" +
      '<line class="hv" y1="' + T + '" y2="' + (H - B) + '" visibility="hidden"/><circle class="dot" r="4" visibility="hidden"/>' +
      '<rect class="hit" x="' + L + '" y="0" width="' + (W - L - R) + '" height="' + H + '" fill="transparent"/></svg><div class="tip" hidden></div>';
    var svg = box.querySelector("svg"), hv = box.querySelector(".hv"), dot = box.querySelector(".dot"), tip = box.querySelector(".tip");
    function move(e) {
      var r = svg.getBoundingClientRect(), cx = ((e.touches ? e.touches[0].clientX : e.clientX) - r.left) / r.width * W;
      var day = Math.round(start + (cx - L) / (W - L - R) * span);
      day = Math.max(start, Math.min(end, day));
      var v = pts[0][1];
      for (var i = 0; i < pts.length; i++) if (pts[i][0] <= day) v = pts[i][1];
      var x = X(day);
      hv.setAttribute("x1", x); hv.setAttribute("x2", x); hv.setAttribute("visibility", "visible");
      dot.setAttribute("cx", x); dot.setAttribute("cy", Y(v)); dot.setAttribute("visibility", "visible");
      tip.hidden = false; tip.textContent = fmtDay(dayStr(day)) + " · " + money(v);
      tip.style.left = Math.max(60, Math.min(r.width - 60, x / W * r.width)) + "px";
    }
    function hide() { hv.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); tip.hidden = true; }
    var hit = box.querySelector(".hit");
    hit.addEventListener("mousemove", move);
    hit.addEventListener("touchstart", move, { passive: true });
    hit.addEventListener("touchmove", move, { passive: true });
    hit.addEventListener("mouseleave", hide);
    hit.addEventListener("touchend", hide);
  }

  /* Range buttons (`.rng button[data-r]`) inside `root` drive the chart in `box`. */
  function mount(root, box, series, asOf, range) {
    function set(r) {
      root.querySelectorAll(".rng button").forEach(function (b) { b.classList.toggle("on", b.dataset.r === String(r)); });
      draw(box, series, asOf, r === "all" ? "all" : +r);
    }
    root.querySelectorAll(".rng button").forEach(function (b) { b.onclick = function () { set(b.dataset.r); }; });
    set(range || "all");
  }

  window.MCChart = { money: money, chg: chg, fmtDay: fmtDay, fmtDayYear: fmtDayYear, priceOn: priceOn, facts: facts, draw: draw, mount: mount };
})();
