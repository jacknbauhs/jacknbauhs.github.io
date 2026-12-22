/* Graded prices (#graded) on the home page: PriceCharting's Grade 8, Grade 9 and PSA 10 prices for this week's movers.
   Mission Control serves the card list and one picture per card, and answers 404 while the section is switched off, so
   the section stays hidden unless there is something current to show. Prices exist only inside the pictures, and none is
   kept in this repo. Every card credits PriceCharting and links to its page there. */
(function () {
  "use strict";
  var API = "https://mission-control-production-35ea.up.railway.app/public/graded";
  var root = document.getElementById("graded"), grid = document.getElementById("gr-grid");
  if (!root || !grid || !window.fetch) return;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }
  function img(cls, src, alt, w, h) {
    var n = el("img", cls);
    n.alt = alt; n.width = w; n.height = h; n.loading = "lazy"; n.decoding = "async"; n.src = src;
    return n;
  }
  function card(c, asOf) {
    var a = el("a", "gr-card"), top = el("span", "gr-top"), who = el("span");
    a.href = "https://www.pricecharting.com/game/" + c.pc_id;
    a.target = "_blank"; a.rel = "noopener";
    who.appendChild(el("b", "", c.name));
    who.appendChild(el("small", "", [c.set, c.number, c.variant].filter(Boolean).join(" · ")));
    top.appendChild(img("gr-art", "https://tcgplayer-cdn.tcgplayer.com/product/" + c.id + "_200w.jpg", "", 60, 84));
    top.appendChild(who);
    var pic = img("gr-pic", API + "/" + c.pc_id + ".png?d=" + asOf,
      "Chart of Grade 8, Grade 9 and PSA 10 prices for " + c.name + ". Exact figures are on its PriceCharting page.", 320, 120);
    pic.addEventListener("error", function () { a.remove(); if (!grid.children.length) root.hidden = true; });
    a.appendChild(top); a.appendChild(pic); a.appendChild(el("span", "gr-src", "Prices by PriceCharting ↗"));
    return a;
  }

  fetch(API + ".json", { credentials: "omit" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    if (!d || !/^\d{4}-\d\d-\d\d$/.test(d.as_of)) return;
    var cards = (d.cards || []).filter(function (c) { return /^\d+$/.test(c.pc_id) && /^\d+$/.test(c.id) && c.name; });
    if (!cards.length) return;
    cards.forEach(function (c) { grid.appendChild(card(c, d.as_of)); });
    var p = d.as_of.split("-");
    document.getElementById("gr-date").textContent = "PriceCharting · " + MON[+p[1] - 1] + " " + (+p[2]);
    root.hidden = false;
  }).catch(function () { /* no section today */ });
})();
