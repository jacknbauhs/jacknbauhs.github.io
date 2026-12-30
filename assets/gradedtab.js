/* The Graded tab (graded.html, written by pages/graded.py) and the graded chart on a card page.
   The ranking is already in the page. This adds: a tapped block's cards on top of the page, the week's graded movers,
   and one price chart per card. The movers and charts are PriceCharting's prices, which Mission Control serves as
   pictures and answers 404 for while they are switched off or not ready. No price or percent from them is kept in
   this repo, in a file name or in an alt text. Every picture credits PriceCharting and links to the card's page there. */
(function () {
  "use strict";
  var API = "https://mission-control-production-35ea.up.railway.app/public/graded-tab";
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAY = /^\d{4}-\d\d-\d\d$/, NUM = /^\d+$/;
  var $ = function (id) { return document.getElementById(id); };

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
  function get(path) {
    if (!window.fetch) return Promise.resolve(null);
    return fetch(API + path, { credentials: "omit" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function pcLink(pcId) {
    var a = el("a");
    a.href = "https://www.pricecharting.com/game/" + pcId; a.target = "_blank"; a.rel = "noopener";
    return a;
  }
  /* The charts Mission Control has for one TCGplayer product: [{printing, pc_id}], or none. */
  function charts(productId) {
    if (!NUM.test(String(productId || ""))) return Promise.resolve([]);
    return get("/card/" + productId + ".json").then(function (d) {
      return ((d && d.charts) || []).filter(function (c) { return NUM.test(String(c.pc_id)); });
    });
  }
  function chartLink(c, name) {
    var a = pcLink(c.pc_id);
    var pic = img("", API + "/chart/" + c.pc_id + ".png",
      "Chart of graded prices over time for " + name + ". Exact figures are on its PriceCharting page.", 480, 260);
    a.appendChild(pic); a.appendChild(el("span", "gr-src", "Prices by PriceCharting ↗"));
    return { a: a, pic: pic };
  }

  /* A tapped block opens its cards on top of the page: a copy of its row below, plus its top card's price chart. */
  var gd = $("gd");
  if (gd && gd.showModal) {
    document.querySelectorAll(".gb[data-mon]").forEach(function (a) {
      a.addEventListener("click", function (e) {
        var row = $(a.dataset.mon);
        if (!row || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        var top = el("div", "gd-top"), h = el("h2", "", a.querySelector("b").textContent);
        var x = el("button", "", "×");
        h.id = "gd-h"; x.type = "button"; x.setAttribute("aria-label", "Close");
        x.onclick = function () { gd.close(); };
        top.append(h, el("b", "", a.querySelector("strong").textContent), x);
        gd.style.setProperty("--c", a.style.getPropertyValue("--c"));
        gd.style.setProperty("--ink", a.style.getPropertyValue("--ink"));
        gd.replaceChildren(top, row.querySelector(".gv-cards").cloneNode(true));
        var name = h.textContent, pid = a.dataset.pid;
        charts(pid).then(function (list) {
          if (!list.length || !gd.open || $("gd-h").textContent !== name) return;
          var box = el("div", "gd-ch"), c = chartLink(list[0], name + "'s top card");
          box.appendChild(el("p", "", "Its top card's graded prices")); box.appendChild(c.a);
          c.pic.addEventListener("error", function () { box.remove(); });
          gd.appendChild(box);
        });
        gd.showModal(); gd.scrollTop = 0;
      });
    });
    gd.addEventListener("click", function (e) { if (e.target === gd) gd.close(); });
  }

  /* The week's movers: names and links from the manifest, the move itself only as a picture. */
  var movers = $("movers");
  if (movers) {
    var gone = function () { movers.hidden = true; if ($("mv-jump")) $("mv-jump").hidden = true; };
    var tile = function (c, asOf, grid) {
      var a = pcLink(c.pc_id), top = el("span", "gr-top"), who = el("span");
      a.className = "gr-card";
      who.appendChild(el("b", "", c.name));
      who.appendChild(el("small", "", [c.set, c.number, c.variant].filter(Boolean).join(" · ")));
      top.appendChild(img("gr-art", "https://tcgplayer-cdn.tcgplayer.com/product/" + c.id + "_200w.jpg", "", 60, 84));
      top.appendChild(who);
      var pic = img("gr-pic", API + "/move/" + c.pc_id + ".png?d=" + asOf,
        "This week's graded price move for " + c.name + ". Exact figures are on its PriceCharting page.", 320, 96);
      pic.addEventListener("error", function () { a.remove(); if (!grid.children.length) grid.previousElementSibling.hidden = true; });
      a.appendChild(top); a.appendChild(pic); a.appendChild(el("span", "gr-src", "Prices by PriceCharting ↗"));
      grid.appendChild(a);
    };
    get(".json").then(function (d) {
      if (!d || !DAY.test(d.as_of)) return gone();
      var ok = function (c) { return c && NUM.test(String(c.pc_id)) && NUM.test(String(c.id)) && c.name; };
      var up = (d.up || []).filter(ok), down = (d.down || []).filter(ok);
      if (!up.length && !down.length) {
        if (DAY.test(d.first_night || "")) {
          var p = d.first_night.split("-"), t = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + (+d.days || 7)));
          if (t.getTime() > Date.parse(d.as_of))
            $("mv-note").textContent = "We save graded prices every night. The first weekly movers show on " + MON[t.getUTCMonth()] + " " + t.getUTCDate() + ".";
          else $("mv-note").textContent = "No graded card moved enough this week to list.";
        }
        return;
      }
      up.forEach(function (c) { tile(c, d.as_of, $("mv-up")); });
      down.forEach(function (c) { tile(c, d.as_of, $("mv-down")); });
      $("mv-up-h").hidden = $("mv-up").hidden = !up.length;
      $("mv-down-h").hidden = $("mv-down").hidden = !down.length;
      $("mv-note").textContent = "PriceCharting's graded prices against seven days before.";
      $("mv-lists").hidden = false;
    });
  }

  /* A card page: its graded price chart under the price chart, when Mission Control has one. */
  var data = $("card-data"), main = document.querySelector(".cp-main");
  if (data && main) {
    var m = /\/product\/(\d+)/.exec((JSON.parse(data.textContent) || {}).tcg || "");
    if (m) charts(m[1]).then(function (list) {
      if (!list.length) return;
      var sec = el("section", "cp-gr"), title = (document.querySelector(".cp h1") || {}).textContent || "this card";
      sec.appendChild(el("h2", "", "Graded prices"));
      list.forEach(function (c) {
        var one = chartLink(c, title.trim() + (c.printing ? " (" + c.printing + ")" : ""));
        one.pic.addEventListener("error", function () { one.a.remove(); if (!sec.querySelector("a")) sec.remove(); });
        sec.appendChild(one.a);
      });
      main.appendChild(sec);
    });
  }
})();
