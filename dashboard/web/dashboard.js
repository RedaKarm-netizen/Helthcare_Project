/* dashboard.js - draws the stand-alone dashboard from the data in window.DASH.
   Python describes each chart as a spec; this file turns the specs into SVG. */
(function () {
  "use strict";
  var D = window.DASH;
  var NS = "http://www.w3.org/2000/svg";
  var state = { segment: D.segments[0], tables: {}, page: "evaluation" };
  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    for (var k in (attrs || {})) {
      if (k === "text") n.textContent = attrs[k];
      else if (k === "class") n.className = attrs[k];
      else n.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  function sv(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    for (var k in (attrs || {})) {
      if (k === "text") n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]);
    }
    if (parent) parent.appendChild(n);
    return n;
  }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function fmt(v, f) {
    if (v === null || v === undefined) return "n/a";
    if (f === "pct") return v.toFixed(1) + "%";
    if (f === "int") return Math.round(v).toLocaleString("en-US");
    if (f === "dec3") return v.toFixed(3);
    return String(v);
  }
  function decimalsOf(step) {                       // 0.25 -> 2 decimals, 2.5 -> 1, 5 -> 0
    var d = 0;
    while (d < 4 && Math.abs(step * Math.pow(10, d) - Math.round(step * Math.pow(10, d))) > 1e-9) d++;
    return d;
  }
  function tickFmt(v, f, step) {
    if (f === "int") return Math.round(v).toLocaleString("en-US");
    var s = v.toFixed(decimalsOf(step));
    return f === "pct" ? s + "%" : s;
  }
  function niceScale(max) {
    if (!(max > 0)) max = 1;
    var raw = max / 4, pow = Math.pow(10, Math.floor(Math.log10(raw))), best = pow;
    [1, 2, 2.5, 5, 10].some(function (m) { best = m * pow; return best >= raw; });
    return { step: best, max: Math.ceil(max / best) * best };
  }
  function ticksOf(sc) { var t = [], v; for (v = 0; v <= sc.max + 1e-9; v += sc.step) t.push(+v.toFixed(6)); return t; }
  function dataMax(spec) {
    var m = 0;
    spec.series.forEach(function (s) {
      s.values.forEach(function (v, i) {
        var top = (s.hi && s.hi[i] !== null) ? s.hi[i] : v;
        if (top !== null && top > m) m = top;
      });
    });
    if (spec.ref && spec.ref.value > m) m = spec.ref.value;
    return m;
  }
  function scaleFor(spec) {
    var top = spec.ymax || dataMax(spec) * 1.12;
    return niceScale(top);
  }
  var tip = el("div", { id: "tip", role: "status" });
  document.body.appendChild(tip);
  function tipContent(spec, i) {
    while (tip.firstChild) tip.removeChild(tip.firstChild);
    tip.appendChild(el("div", { class: "th", text: spec.categories[i] }));
    spec.series.forEach(function (s) {
      var key = el("span", { class: "key" });
      key.style.borderTopColor = "var(--s" + slotOf(spec, s, i) + ")";
      tip.appendChild(el("div", { class: "row" }, [key, el("span", { class: "v", text: fmt(s.values[i], spec.format) }), el("span", { class: "sn", text: s.name })]));
      var more = [];
      if (s.n && s.n[i] !== null && s.n[i] !== undefined) more.push("n = " + s.n[i].toLocaleString("en-US"));
      if (s.lo && s.lo[i] !== null && s.lo[i] !== undefined) more.push("95% range " + s.lo[i].toFixed(1) + "-" + s.hi[i].toFixed(1) + "%");
      if (more.length) tip.appendChild(el("div", { class: "mn", text: more.join(" · ") }));
    });
  }
  function showTip(spec, i, x, y) {
    tipContent(spec, i);
    tip.style.display = "block";
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = Math.min(Math.max(8, x + 14), window.innerWidth - w - 8);
    var top = y + 14 + h > window.innerHeight - 8 ? Math.max(8, y - h - 14) : y + 14;
    tip.style.left = left + "px"; tip.style.top = top + "px";
  }
  function hideTip() { tip.style.display = "none"; }
  function slotOf(spec, s, i) {
    if (spec.series.length === 1 && spec.highlight && spec.highlight.indexOf(i) >= 0) return 2;
    return s.slot;
  }
  function barPath(x, y, w, h, horizontal) {
    var r = Math.min(4, (horizontal ? h : w) / 2, horizontal ? w : h);
    if (horizontal) { // x,y = top-left, w = length, h = thickness; grows from the left baseline
      return "M" + x + "," + y + "H" + (x + w - r) + "A" + r + "," + r + " 0 0 1 " + (x + w) + "," + (y + r) + "V" + (y + h - r) +
        "A" + r + "," + r + " 0 0 1 " + (x + w - r) + "," + (y + h) + "H" + x + "Z";
    }
    return "M" + x + "," + (y + h) + "V" + (y + r) + "A" + r + "," + r + " 0 0 1 " + (x + r) + "," + y + "H" + (x + w - r) +
      "A" + r + "," + r + " 0 0 1 " + (x + w) + "," + (y + r) + "V" + (y + h) + "Z";
  }
  function approxWidth(text, px) { return String(text).length * (px || 6.3); }
  function drawBars(host, spec) {
    var W = Math.max(host.clientWidth, 280), n = spec.categories.length, ns = spec.series.length;
    var sc = scaleFor(spec), ticks = ticksOf(sc);
    var hasN = ns === 1 && spec.series[0].n;
    if (hasN) {                                           // drop the "n=" line when the bars are too narrow for it (phones)
      var nw = Math.max.apply(null, spec.series[0].n.map(function (x) { return x === null ? 0 : ("n=" + x.toLocaleString("en-US")).length * 5.8 + 6; }));
      if ((W - 40) / n < nw) hasN = false;
    }
    var m = { t: 28, r: 12, l: 20 + approxWidth(tickFmt(sc.max, spec.format, sc.step), 6.4), b: 10 };
    var band0 = (W - m.l - m.r) / n;
    var maxLab = Math.max.apply(null, spec.categories.map(function (c) { return approxWidth(c, 6.4); }));
    var rotate = maxLab > band0 - 6;
    m.b += rotate ? Math.min(70, maxLab * 0.62 + 8) : 18;
    if (hasN && !rotate) m.b += 13;
    if (spec.xlabel) m.b += 20;
    var H = 250 + m.b - 28;
    var x0 = m.l, x1 = W - m.r, y0 = H - m.b, y1 = m.t, band = (x1 - x0) / n;
    var svg = sv("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": spec.title }, null);
    var yOf = function (v) { return y0 - (v / sc.max) * (y0 - y1); };
    ticks.forEach(function (t) {
      sv("line", { x1: x0, x2: x1, y1: yOf(t), y2: yOf(t), class: t === 0 ? "axis-line" : "grid-line" }, svg);
      sv("text", { x: x0 - 8, y: yOf(t) + 4, "text-anchor": "end", class: "t-tick", text: tickFmt(t, spec.format, sc.step) }, svg);
    });
    var gap = 2, bw = Math.min(24, (band * 0.72 - gap * (ns - 1)) / ns);
    bw = Math.max(bw, 3);
    var groupW = bw * ns + gap * (ns - 1);
    var labelAll = ns === 1 && n <= 14;
    spec.categories.forEach(function (cat, i) {
      var cx = x0 + band * (i + 0.5);
      var g = sv("g", { class: "cat" }, svg);
      sv("rect", { class: "bg", x: x0 + band * i, y: y1 - 6, width: band, height: y0 - y1 + 6, rx: 4 }, g);
      spec.series.forEach(function (s, j) {
        var v = s.values[i];
        if (v === null || v === undefined) return;
        var h = Math.max(0, (v / sc.max) * (y0 - y1)), bx = cx - groupW / 2 + j * (bw + gap);
        if (h > 0.5) sv("path", { class: "bar", d: barPath(bx, y0 - h, bw, h, false), style: "fill:var(--s" + slotOf(spec, s, i) + ")" }, g);
        if (ns === 1 && s.lo && s.lo[i] !== null && s.lo[i] !== undefined) {
          sv("line", { class: "whisker", x1: cx, x2: cx, y1: yOf(s.lo[i]), y2: yOf(s.hi[i]) }, g);
        }
        if (labelAll) {
          var top = (s.hi && s.hi[i] !== null && s.hi[i] !== undefined) ? s.hi[i] : v;
          sv("text", { class: "t-val", x: cx, y: yOf(top) - 6, "text-anchor": "middle", text: fmt(v, spec.format) }, g);
        }
      });
      var ty = y0 + 16;
      if (rotate) {
        sv("text", { class: "t-cat", x: cx + 4, y: ty - 2, "text-anchor": "end", transform: "rotate(-35 " + (cx + 4) + " " + (ty - 2) + ")", text: cat }, g);
      } else {
        sv("text", { class: "t-cat", x: cx, y: ty, "text-anchor": "middle", text: cat }, g);
        if (hasN && !rotate && spec.series[0].n[i] !== null) sv("text", { class: "t-n", x: cx, y: ty + 13, "text-anchor": "middle", text: "n=" + spec.series[0].n[i].toLocaleString("en-US") }, g);
      }
      var hit = sv("rect", { class: "hit", x: x0 + band * i, y: y1 - 6, width: band, height: y0 - y1 + 6, tabindex: 0, role: "img",
        "aria-label": cat + ": " + spec.series.map(function (s) { return s.name + " " + fmt(s.values[i], spec.format); }).join(", ") }, g);
      hover(hit, g, spec, i, band * (i + 0.5) + x0);
    });
    refLine(svg, spec, false, x0, x1, y0, y1, yOf);
    if (spec.xlabel) sv("text", { class: "t-axis", x: (x0 + x1) / 2, y: H - 4, "text-anchor": "middle", text: spec.xlabel }, svg);
    host.appendChild(svg);
  }
  function drawHBars(host, spec) {
    var W = Math.max(host.clientWidth, 280), n = spec.categories.length, ns = spec.series.length;
    var sc = scaleFor(spec), ticks = ticksOf(sc);
    var labW = Math.min(Math.max.apply(null, spec.categories.map(function (c) { return approxWidth(c, 6.4); })) + 14, W * 0.46);
    var m = { t: spec.ref ? 24 : 10, r: 56, l: labW, b: 30 + (spec.xlabel ? 18 : 0) };
    var gap = 2, bw = ns === 1 ? 18 : 12, rowH = ns * bw + gap * (ns - 1) + (ns === 1 ? 12 : 16);
    var H = m.t + m.b + n * rowH;
    var x0 = m.l, x1 = W - m.r, y0 = H - m.b, y1 = m.t;
    var svg = sv("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": spec.title }, null);
    var xOf = function (v) { return x0 + (v / sc.max) * (x1 - x0); };
    ticks.forEach(function (t) {
      sv("line", { x1: xOf(t), x2: xOf(t), y1: y1, y2: y0, class: t === 0 ? "axis-line" : "grid-line" }, svg);
      sv("text", { x: xOf(t), y: y0 + 16, "text-anchor": "middle", class: "t-tick", text: tickFmt(t, spec.format, sc.step) }, svg);
    });
    var label = n * ns <= 24;
    spec.categories.forEach(function (cat, i) {
      var cy = y1 + rowH * (i + 0.5), g = sv("g", { class: "cat" }, svg);
      sv("rect", { class: "bg", x: 0, y: y1 + rowH * i, width: W, height: rowH, rx: 4 }, g);
      var shown = approxWidth(cat, 6.4) > labW - 10 ? cat.slice(0, Math.floor((labW - 10) / 6.4) - 1) + "…" : cat;
      sv("text", { class: "t-cat", x: x0 - 8, y: cy + 4, "text-anchor": "end", text: shown }, g);
      var groupH = ns * bw + gap * (ns - 1);
      spec.series.forEach(function (s, j) {
        var v = s.values[i];
        if (v === null || v === undefined) return;
        var by = cy - groupH / 2 + j * (bw + gap), len = Math.max(0, xOf(v) - x0);
        if (len > 0.5) sv("path", { class: "bar", d: barPath(x0, by, len, bw, true), style: "fill:var(--s" + slotOf(spec, s, i) + ")" }, g);
        var end = xOf(v);
        if (ns === 1 && s.lo && s.lo[i] !== null && s.lo[i] !== undefined) {
          sv("line", { class: "whisker", x1: xOf(s.lo[i]), x2: xOf(s.hi[i]), y1: by + bw / 2, y2: by + bw / 2 }, g);
          end = xOf(s.hi[i]);
        }
        if (label) sv("text", { class: "t-val", x: end + 6, y: by + bw / 2 + 4, text: fmt(v, spec.format), style: ns > 1 ? "font-size:10.5px" : "" }, g);
      });
      var hit = sv("rect", { class: "hit", x: 0, y: y1 + rowH * i, width: W, height: rowH, tabindex: 0, role: "img",
        "aria-label": cat + ": " + spec.series.map(function (s) { return s.name + " " + fmt(s.values[i], spec.format); }).join(", ") }, g);
      hover(hit, g, spec, i, null, y1 + rowH * (i + 0.5));
    });
    refLine(svg, spec, true, x0, x1, y0, y1, xOf);
    if (spec.xlabel) sv("text", { class: "t-axis", x: (x0 + x1) / 2, y: H - 4, "text-anchor": "middle", text: spec.xlabel }, svg);
    host.appendChild(svg);
  }
  function drawLine(host, spec) {
    var W = Math.max(host.clientWidth, 280), n = spec.categories.length, s = spec.series[0];
    var sc = scaleFor(spec), ticks = ticksOf(sc);
    var m = { t: 28, r: 24, l: 20 + approxWidth(tickFmt(sc.max, spec.format, sc.step), 6.4), b: 36 + (spec.xlabel ? 20 : 0) };
    var H = 260 + (spec.xlabel ? 20 : 0), x0 = m.l + 8, x1 = W - m.r, y0 = H - m.b, y1 = m.t;
    var xOf = function (i) { return n === 1 ? (x0 + x1) / 2 : x0 + (x1 - x0) * i / (n - 1); };
    var yOf = function (v) { return y0 - (v / sc.max) * (y0 - y1); };
    var svg = sv("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": spec.title }, null);
    ticks.forEach(function (t) {
      sv("line", { x1: m.l, x2: x1 + 8, y1: yOf(t), y2: yOf(t), class: t === 0 ? "axis-line" : "grid-line" }, svg);
      sv("text", { x: m.l - 8, y: yOf(t) + 4, "text-anchor": "end", class: "t-tick", text: tickFmt(t, spec.format, sc.step) }, svg);
    });
    var idx = []; s.values.forEach(function (v, i) { if (v !== null) idx.push(i); });
    if (s.lo && idx.length > 1) {
      var up = idx.map(function (i) { return xOf(i) + "," + yOf(s.hi[i]); });
      var dn = idx.slice().reverse().map(function (i) { return xOf(i) + "," + yOf(s.lo[i]); });
      sv("polygon", { points: up.concat(dn).join(" "), style: "fill:var(--s1);fill-opacity:.12" }, svg);
    }
    var ref = spec.ref;
    if (ref) {
      sv("line", { class: "ref-line", x1: m.l, x2: x1 + 8, y1: yOf(ref.value), y2: yOf(ref.value) }, svg);
      sv("text", { class: "t-ref", x: x1 + 8, y: y1 - 10, "text-anchor": "end", text: "grey line: " + ref.label }, svg);
    }
    sv("path", { d: "M" + idx.map(function (i) { return xOf(i) + "," + yOf(s.values[i]); }).join("L"), fill: "none", style: "stroke:var(--s1)",
      "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    var maxI = idx.reduce(function (a, i) { return s.values[i] > s.values[a] ? i : a; }, idx[0]);
    var every = Math.ceil(n / Math.max(2, Math.floor((x1 - x0) / 62)));
    idx.forEach(function (i) {
      sv("circle", { cx: xOf(i), cy: yOf(s.values[i]), r: 4, style: "fill:var(--s1);stroke:var(--surface)", "stroke-width": 2 }, svg);
    });
    [maxI, idx[idx.length - 1]].forEach(function (i, k) {
      if (k === 1 && i === maxI) return;
      sv("text", { class: "t-val", x: xOf(i), y: yOf(s.hi && s.hi[i] !== null ? s.hi[i] : s.values[i]) - 8, "text-anchor": "middle", text: fmt(s.values[i], spec.format) }, svg);
    });
    spec.categories.forEach(function (c, i) {
      if (i % every === 0) sv("text", { class: "t-cat", x: xOf(i), y: y0 + 18, "text-anchor": "middle", text: c }, svg);
    });
    if (spec.xlabel) sv("text", { class: "t-axis", x: (x0 + x1) / 2, y: H - 4, "text-anchor": "middle", text: spec.xlabel }, svg);
    var cross = sv("line", { class: "cross", y1: y1, y2: y0, style: "display:none" }, svg);
    var cur = sv("circle", { r: 7, fill: "none", style: "stroke:var(--s1);display:none", "stroke-width": 2 }, svg);
    var overlay = sv("rect", { class: "hit", x: m.l, y: y1 - 8, width: x1 - m.l + 8, height: y0 - y1 + 8, tabindex: 0, role: "img", "aria-label": spec.title + ". Use left and right arrow keys to read each point." }, svg);
    function nearest(px) {
      var best = idx[0], d = 1e9;
      idx.forEach(function (i) { var dd = Math.abs(xOf(i) - px); if (dd < d) { d = dd; best = i; } });
      return best;
    }
    function point(i, clientX, clientY) {
      cross.setAttribute("x1", xOf(i)); cross.setAttribute("x2", xOf(i)); cross.style.display = "";
      cur.setAttribute("cx", xOf(i)); cur.setAttribute("cy", yOf(s.values[i])); cur.style.display = "";
      showTip(spec, i, clientX, clientY);
    }
    function svgX(evt) { var r = svg.getBoundingClientRect(); return (evt.clientX - r.left) * (W / r.width); }
    overlay.addEventListener("pointermove", function (e) { point(nearest(svgX(e)), e.clientX, e.clientY); });
    overlay.addEventListener("pointerleave", function () { cross.style.display = "none"; cur.style.display = "none"; hideTip(); });
    var focusI = idx[0];
    overlay.addEventListener("focus", function () {
      var r = overlay.getBoundingClientRect(); point(focusI, r.left + xOf(focusI) * r.width / W, r.top + 20);
    });
    overlay.addEventListener("keydown", function (e) {
      var p = idx.indexOf(focusI);
      if (e.key === "ArrowRight") p = Math.min(idx.length - 1, p + 1); else if (e.key === "ArrowLeft") p = Math.max(0, p - 1); else return;
      e.preventDefault(); focusI = idx[p];
      var r = overlay.getBoundingClientRect(); point(focusI, r.left + xOf(focusI) * r.width / W, r.top + 20);
    });
    overlay.addEventListener("blur", function () { cross.style.display = "none"; cur.style.display = "none"; hideTip(); });
    host.appendChild(svg);
  }
  function hover(hit, g, spec, i, cx, cy) {
    function on(x, y) { g.classList.add("on"); showTip(spec, i, x, y); }
    function off() { g.classList.remove("on"); hideTip(); }
    hit.addEventListener("pointermove", function (e) { on(e.clientX, e.clientY); });
    hit.addEventListener("pointerleave", off);
    hit.addEventListener("focus", function () { var r = hit.getBoundingClientRect(); on(r.left + r.width / 2, r.top + Math.min(r.height / 2, 40)); });
    hit.addEventListener("blur", off);
  }
  function refLine(svg, spec, horizontal, x0, x1, y0, y1, scale) {
    if (!spec.ref) return;
    var p = scale(spec.ref.value);
    if (horizontal) {
      if (p > x1 + 1) return;
      sv("line", { class: "ref-line", x1: p, x2: p, y1: y1 - 4, y2: y0 }, svg);
      sv("text", { class: "t-ref", x: p + 4, y: y1 - 8, text: "grey line: " + spec.ref.label }, svg);
    } else {
      if (p < y1 - 1) return;
      sv("line", { class: "ref-line", x1: x0, x2: x1, y1: p, y2: p }, svg);
      sv("text", { class: "t-ref", x: x1, y: y1 - 10, "text-anchor": "end", text: "grey line: " + spec.ref.label }, svg);
    }
  }
  function tableFor(spec) {
    var t = el("table", { class: "dt" }), head = el("tr"), cols = [spec.xlabel && spec.kind !== "hbar" ? spec.xlabel : "Category"];
    head.appendChild(el("th", { text: cols[0] }));
    spec.series.forEach(function (s) {
      head.appendChild(el("th", { text: s.name }));
      if (s.n) head.appendChild(el("th", { text: "n" }));
      if (s.lo) head.appendChild(el("th", { text: "95% range" }));
    });
    t.appendChild(el("thead", {}, [head]));
    var body = el("tbody");
    spec.categories.forEach(function (c, i) {
      var tr = el("tr", {}, [el("td", { text: c })]);
      spec.series.forEach(function (s) {
        tr.appendChild(el("td", { text: fmt(s.values[i], spec.format) }));
        if (s.n) tr.appendChild(el("td", { text: s.n[i] === null || s.n[i] === undefined ? "" : s.n[i].toLocaleString("en-US") }));
        if (s.lo) tr.appendChild(el("td", { text: s.lo[i] === null || s.lo[i] === undefined ? "" : s.lo[i].toFixed(1) + "-" + s.hi[i].toFixed(1) + "%" }));
      });
      body.appendChild(tr);
    });
    t.appendChild(body);
    return t;
  }
  function card(spec) {
    var fig = el("figure", { class: "card" + (spec.wide ? " wide" : ""), id: "c-" + spec.id });
    var btn = el("button", { class: "tbtn", type: "button", "aria-pressed": "false", text: "Table view" });
    fig.appendChild(el("div", { class: "head" }, [el("div", {}, [el("h3", { text: spec.title }), el("p", { class: "sub", text: spec.subtitle })]), btn]));
    if (spec.series.length > 1 && !spec.empty) {
      var lg = el("div", { class: "legend" });
      spec.series.forEach(function (s) { var i = el("i"); i.style.background = "var(--s" + s.slot + ")"; lg.appendChild(el("span", {}, [i, document.createTextNode(s.name)])); });
      fig.appendChild(lg);
    }
    var plot = el("div", { class: "plot" });
    fig.appendChild(plot);
    var tbl = el("div", { class: "scroll", hidden: "" });
    fig.appendChild(tbl);
    if (spec.note) fig.appendChild(el("p", { class: "note", text: spec.note }));

    function draw() {
      while (plot.firstChild) plot.removeChild(plot.firstChild);
      if (spec.empty) { plot.appendChild(el("div", { class: "empty", text: "Not enough appointments in this segment to draw this chart." })); return; }
      (spec.kind === "line" ? drawLine : spec.kind === "hbar" ? drawHBars : drawBars)(plot, spec);
    }
    function showTable(open) {
      state.tables[spec.id] = open;
      btn.setAttribute("aria-pressed", open ? "true" : "false");
      btn.textContent = open ? "Chart view" : "Table view";
      plot.hidden = open; if (open) { tbl.hidden = false; while (tbl.firstChild) tbl.removeChild(tbl.firstChild); tbl.appendChild(tableFor(spec)); } else { tbl.hidden = true; draw(); }
    }
    btn.addEventListener("click", function () { showTable(!state.tables[spec.id]); });
    fig._redraw = function () { if (!state.tables[spec.id]) draw(); };
    if (state.tables[spec.id]) { showTable(true); } else { fig._pending = draw; }
    return fig;
  }
  function tiles(list) {
    var box = el("div", { class: "tiles" });
    list.forEach(function (t) { box.appendChild(el("div", { class: "tile" }, [el("div", { class: "label", text: t.label }), el("div", { class: "value", text: t.value }), el("div", { class: "sub", text: t.sub })])); });
    return box;
  }
  function nbTable(rows, minN) {
    var d = el("details", { class: "nbtable" });
    d.appendChild(el("summary", { text: "All " + rows.length + " neighbourhoods (table, click a column to sort)" }));
    var cols = ["Neighbourhood", "Appointments", "No-shows", "No-show rate", "Flagged high-risk"], sortCol = 1, desc = true;
    var wrap = el("div", { class: "scroll" }), t = el("table", { class: "dt sortable" });
    function render() {
      while (t.firstChild) t.removeChild(t.firstChild);
      var tr = el("tr");
      cols.forEach(function (c, k) { var th = el("th", { text: c + (k === sortCol ? (desc ? " ▼" : " ▲") : ""), tabindex: 0 }); var go = function () { desc = (k === sortCol) ? !desc : k !== 0; sortCol = k; render(); }; th.addEventListener("click", go); th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } }); tr.appendChild(th); });
      t.appendChild(el("thead", {}, [tr]));
      var body = el("tbody");
      rows.slice().sort(function (a, b) {
        if (sortCol >= 3 && a[5] !== b[5]) return a[5] ? -1 : 1;          // rates of tiny groups are unreliable: keep them at the bottom
        var x = a[sortCol], y = b[sortCol]; var c = (typeof x === "string") ? x.localeCompare(y) : (x - y); return desc ? -c : c; }).forEach(function (r) {
        var tr2 = el("tr");
        tr2.appendChild(el("td", { text: r[0] + (r[5] ? "" : " (small)"), class: r[5] ? "" : "small" }));
        tr2.appendChild(el("td", { text: r[1].toLocaleString("en-US") })); tr2.appendChild(el("td", { text: r[2].toLocaleString("en-US") }));
        tr2.appendChild(el("td", { text: r[3].toFixed(1) + "%" })); tr2.appendChild(el("td", { text: r[4].toFixed(1) + "%" }));
        body.appendChild(tr2);
      });
      t.appendChild(body);
    }
    render(); wrap.appendChild(t); d.appendChild(wrap);
    d.appendChild(el("p", { class: "note", text: "Neighbourhoods with fewer than " + minN + " appointments are marked (small) and left out of the charts above; their rates are unreliable." }));
    return d;
  }

  var DATA_PAGES = ["trends", "patients", "places", "predictions"];
  var SECTIONS = [
    { id: "evaluation", title: "Model evaluation", blurb: "" },
    { id: "calculator", title: "Risk calculator", blurb: "Start with a sample appointment or enter your own details, press Submit, and the model's prediction report appears here. It runs inside this page, offline." },
    { id: "trends", title: "Trends", blurb: "How the no-show rate and the number of appointments move over the six weeks of data." },
    { id: "patients", title: "Patient and appointment characteristics", blurb: "Who misses appointments, and which booking patterns go with it. Whiskers show the 95% range: wide whiskers mean few appointments, so treat the difference with care." },
    { id: "places", title: "Neighbourhoods", blurb: "A bar chart is used instead of a map because the data has no coordinates. The neighbourhood is the clinic location, not necessarily where the patient lives." },
    { id: "predictions", title: "Prediction results", blurb: "Every appointment has a risk score from the model, made by a model that never saw that appointment. The score ranks appointments; it is not a probability and cannot tell who will miss." }
  ];

  function evalBlock(ev) {
    var wrap = el("div", { class: "eval-wrap" });
    var tbox = tiles(ev.tiles);
    tbox.classList.add("eval-six");
    wrap.appendChild(tbox);
    var conf = ev.confusion, fig = el("figure", { class: "card wide eval-card" });
    fig.appendChild(el("div", { class: "head" }, [el("div", {}, [el("h3", { text: conf.title }), el("p", { class: "sub", text: conf.subtitle })])]));
    var t = el("table", { class: "cm" });
    t.appendChild(el("thead", {}, [el("tr", {}, [
      el("th", { text: conf.head }), el("th", { text: conf.columns[0] }), el("th", { text: conf.columns[1] })
    ])]));
    var body = el("tbody");
    conf.rows.forEach(function (r) {
      var tr = el("tr", {}, [el("th", { scope: "row", text: r.label })]);
      r.cells.forEach(function (c) {
        tr.appendChild(el("td", { class: "cm-cell cm-" + c.tone }, [
          el("span", { class: "cm-n", text: c.value }), el("span", { class: "cm-sub", text: c.sub })
        ]));
      });
      body.appendChild(tr);
    });
    t.appendChild(body);
    fig.appendChild(el("div", { class: "cm-scroll" }, [t]));
    if (conf.note) fig.appendChild(el("p", { class: "note", text: conf.note }));
    wrap.appendChild(fig);
    return wrap;
  }

  var forestCache = null;
  function webForest() {
    if (forestCache) return forestCache;
    var m = D.model_web, bin = atob(m.forest.b64), n = bin.length, buf = new ArrayBuffer(n), u8 = new Uint8Array(buf);
    for (var i = 0; i < n; i++) u8[i] = bin.charCodeAt(i);
    var N = m.n_nodes, featOff = 12 * N, rightOff = featOff + N + (N % 2);
    forestCache = {
      meta: m,
      thr: new Float64Array(buf, 0, N), val: new Float32Array(buf, 8 * N, N),
      feat: new Int8Array(buf, featOff, N), right: new Uint16Array(buf, rightOff, N)
    };
    return forestCache;
  }
  function webAgeGroup(age) {
    var cuts = [12, 17, 34, 49, 64], labels = D.model_web.age_labels;
    for (var i = 0; i < cuts.length; i++) if (age <= cuts[i]) return labels[i];
    return labels[labels.length - 1];
  }
  function webScore(item) {
    var F = webForest(), m = F.meta, x = new Float64Array(m.n_features), xf = m.num_features;
    for (var i = 0; i < xf.length; i++) {
      var name = xf[i], v = item[name];
      if (name === "is_same_day") v = item.lead_days === 0 ? 1 : 0;
      if (v === null || v === undefined || isNaN(v)) v = m.num_median[i];
      x[i] = (v - m.num_mean[i]) / m.num_scale[i];
    }
    m.cats.forEach(function (spec) {
      var key = spec.name === "age_group" ? webAgeGroup(item.age)
        : spec.name === "neighbourhood" ? String(item.neighbourhood).trim().toUpperCase() : String(item[spec.name]);
      var col = Object.prototype.hasOwnProperty.call(spec.values, key) ? spec.values[key] : spec.unknown;
      if (col !== null && col !== undefined) x[spec.offset + col] = 1;
    });
    var total = 0, offs = m.forest.offsets;
    for (var t = 0; t < m.n_trees; t++) {
      var base = offs[t], node = base;
      for (;;) {
        var f = F.feat[node];
        if (f < 0) { total += F.val[node]; break; }
        node = x[f] <= F.thr[node] ? node + 1 : base + F.right[node];
      }
    }
    return total / m.n_trees;
  }
  function webReport(item) {
    var m = D.model_web, score = webScore(item);
    var tier = score >= m.tier_cutoffs.high ? "High" : score >= m.tier_cutoffs.medium ? "Medium" : "Low";
    var warnings = [];
    if (m.known_neighbourhoods.indexOf(String(item.neighbourhood).trim().toUpperCase()) < 0)
      warnings.push("Neighbourhood was not in the training data; it is treated as 'other', so this score is less reliable.");
    if (item.lead_days > m.max_lead_days_seen)
      warnings.push("Lead time is longer than any seen in training (" + m.max_lead_days_seen + " days); treat the score with extra caution.");
    if (item.appointment_weekday === m.rare_weekday)
      warnings.push("Saturday appointments are very rare in the training data (39 of 110,516).");
    return { score: score, tier: tier, flagged: score >= m.threshold, action: m.actions[tier], warnings: warnings };
  }
  function calcValues() {
    if (state.calc && state.calc.keys) return state.calc;
    var m = D.model_web, known = m.known_neighbourhoods;
    var base = { keys: true, age: 34, gender: "F", neighbourhood: known.indexOf("JARDIM CAMBURI") >= 0 ? "JARDIM CAMBURI" : known[0],
      appointment_weekday: "Monday", lead_days: 7, prev_appointments: 0, prev_no_shows: 0, handicap: 0,
      scholarship: 0, hypertension: 0, diabetes: 0, alcoholism: 0, sms_received: 0 };
    if (m.examples && m.examples.length) {
      state.calcExample = 0;
      Object.keys(m.examples[0]).forEach(function (k) { base[k] = m.examples[0][k]; });
    }
    state.calc = base;
    return state.calc;
  }
  function field(label, input, hint) {
    return el("label", { class: "field" }, [el("span", { text: label }), input, hint ? el("small", { text: hint }) : null]);
  }
  function numInput(name, min, max, step) {
    return el("input", { type: "number", name: name, min: min, max: max, step: step, value: calcValues()[name], inputmode: "numeric" });
  }
  function selInput(name, options) {
    var s = el("select", { name: name });
    options.forEach(function (o) { s.appendChild(el("option", { value: o[0], text: o[1] })); });
    s.value = String(calcValues()[name]);
    return s;
  }
  function checkInput(name, label) {
    var box = el("input", { type: "checkbox", name: name });
    box.checked = !!calcValues()[name];
    return el("label", { class: "check" }, [box, el("span", { text: label })]);
  }
  function calcBlock() {
    var m = D.model_web;
    if (!m) return el("p", { class: "note", text: "This dashboard was built without the model data, so the calculator is unavailable." });
    var wrap = el("div", { class: "calc-wrap" });
    var form = el("form", { class: "card calc-form", novalidate: "novalidate" });
    form.appendChild(el("div", { class: "head" }, [el("div", {}, [
      el("h3", { text: "Appointment details" }),
      el("p", { class: "sub", text: "Start with the sample appointment, change any field if you like, then press Submit to get the report. Nothing leaves this page." })
    ])]));
    var grid = el("div", { class: "form-grid" });
    grid.appendChild(field("Age (years)", numInput("age", 0, 110, 1)));
    grid.appendChild(field("Gender", selInput("gender", [["F", "Female"], ["M", "Male"]])));
    grid.appendChild(field("Neighbourhood (clinic location)", selInput("neighbourhood",
      m.known_neighbourhoods.map(function (n) { return [n, n]; }).concat([["__other__", "Other / not in the list"]]))));
    grid.appendChild(field("Appointment weekday", selInput("appointment_weekday", m.weekdays.map(function (d) { return [d, d]; }))));
    grid.appendChild(field("Days between booking and appointment", numInput("lead_days", 0, 365, 1), "0 = booked for the same day"));
    grid.appendChild(field("Earlier appointments", numInput("prev_appointments", 0, 1000, 1), "Booked before this one"));
    grid.appendChild(field("Earlier no-shows", numInput("prev_no_shows", 0, 1000, 1), "Missed out of the earlier ones"));
    grid.appendChild(field("Handicap level", selInput("handicap", [[0, "0 – none"], [1, "1"], [2, "2"], [3, "3"], [4, "4 – very high"]]), "As recorded in the data (0–4)"));
    form.appendChild(grid);
    var checks = el("div", { class: "checks" });
    [["scholarship", "Scholarship"], ["hypertension", "Hypertension"], ["diabetes", "Diabetes"], ["alcoholism", "Alcoholism"], ["sms_received", "SMS reminder sent"]]
      .forEach(function (x) { checks.appendChild(checkInput(x[0], x[1])); });
    form.appendChild(checks);
    var actions = el("div", { class: "calc-actions" });
    var hasExamples = !!(m.examples && m.examples.length);
    var fillBtn = el("button", { type: "button", class: "btn-ghost", text: "Fill data" });
    if (hasExamples) actions.appendChild(fillBtn);
    actions.appendChild(el("button", { type: "submit", class: "btn-primary", text: "Submit" }));
    form.appendChild(actions);
    form.appendChild(el("p", { class: "note", text: "Runs the saved " + D.meta.best_model + " (" + m.n_trees + " trees, trained on " + m.trained_rows.toLocaleString("en-US") + " appointments) inside this page. It is the same model behind the Predictions section." }));

    var result = el("figure", { class: "card calc-result" });
    function drawPlaceholder(msg) {
      while (result.firstChild) result.removeChild(result.firstChild);
      result.classList.remove("is-stale");
      result.appendChild(el("div", { class: "head" }, [el("div", {}, [
        el("h3", { text: "Prediction report" }),
        el("p", { class: "sub", text: "The model's risk score, tier, suggested action and any warnings." })
      ])]));
      result.appendChild(el("p", { class: "calc-empty", text: msg || "Fill in the appointment data and press Submit." }));
    }
    function drawResult(rep, note, stale) {
      while (result.firstChild) result.removeChild(result.firstChild);
      result.classList.toggle("is-stale", !!stale);
      result.appendChild(el("div", { class: "head" }, [el("div", {}, [
        el("h3", { text: "Prediction report" }),
        el("p", { class: "sub", text: "Risk score from 0 to 1: higher means more likely to miss, relative to the other appointments. It ranks; it is not a probability." })
      ])]));
      result.appendChild(el("div", { class: "calc-score-line" }, [
        el("span", { class: "calc-score-num", text: rep.score.toFixed(3) }),
        el("span", { class: "calc-tier tier-" + rep.tier.toLowerCase(), text: rep.tier + " risk tier" })
      ]));
      var fill = el("span", { class: "calc-meter-fill tier-bg-" + rep.tier.toLowerCase() });
      fill.style.width = (Math.max(0, Math.min(1, rep.score)) * 100) + "%";
      var meter = el("div", { class: "calc-meter", role: "img", "aria-label": "Risk score " + rep.score.toFixed(3) + " on a 0 to 1 scale" }, [fill]);
      [m.tier_cutoffs.medium, m.tier_cutoffs.high].forEach(function (cut) {
        var tick = el("i", { class: "calc-tick" });
        tick.style.left = (Math.max(0, Math.min(1, cut)) * 100) + "%";
        meter.appendChild(tick);
      });
      result.appendChild(meter);
      result.appendChild(el("p", { class: "calc-action" }, [el("strong", { text: "Suggested action: " }), document.createTextNode(rep.action)]));
      result.appendChild(el("p", { class: "note", text: "Tier cut-offs from the model card: High ≥ " + m.tier_cutoffs.high.toFixed(3) + " (riskiest 20%), Medium ≥ " + m.tier_cutoffs.medium.toFixed(3) + " (next 30%), Low below that (lowest 50%)." }));
      if (note) result.appendChild(el("p", { class: "calc-warn", text: note }));
      if (rep.warnings.length) {
        var ul = el("ul", { class: "calc-warn" });
        rep.warnings.forEach(function (w) { ul.appendChild(el("li", { text: w })); });
        result.appendChild(ul);
      }
      result.appendChild(el("p", { class: "note", text: m.policy }));
      if (stale) result.appendChild(el("p", { class: "calc-stale", text: "Details changed since this report — press Submit to update it." }));
    }
    function readInputs() {
      var vals = calcValues();
      grid.querySelectorAll("input[type=number]").forEach(function (inp) {
        var v = parseInt(inp.value, 10);
        if (isNaN(v)) v = 0;
        vals[inp.name] = Math.max(parseInt(inp.min, 10), Math.min(parseInt(inp.max, 10), v));
      });
      grid.querySelectorAll("select").forEach(function (s) { vals[s.name] = s.name === "handicap" ? parseInt(s.value, 10) : s.value; });
      checks.querySelectorAll("input[type=checkbox]").forEach(function (b) { vals[b.name] = b.checked ? 1 : 0; });
    }
    function writeInputs(vals) {
      grid.querySelectorAll("input[type=number]").forEach(function (inp) { inp.value = vals[inp.name]; });
      grid.querySelectorAll("select").forEach(function (s) { s.value = String(vals[s.name]); });
      checks.querySelectorAll("input[type=checkbox]").forEach(function (b) { b.checked = !!vals[b.name]; });
    }
    function markStale() {
      if (!state.calcReport) return;
      state.calcStale = true;
      drawResult(state.calcReport.rep, state.calcReport.note, true);
    }
    function submit() {
      readInputs();
      var vals = calcValues(), note = null, item = {};
      Object.keys(vals).forEach(function (k) { if (k !== "keys") item[k] = vals[k]; });
      if (item.prev_no_shows > item.prev_appointments) {
        note = "Earlier no-shows cannot be more than earlier appointments; the score uses " + item.prev_appointments + ".";
        item.prev_no_shows = item.prev_appointments;
      }
      if (item.neighbourhood === "__other__") item.neighbourhood = "__OTHER__";
      state.calcReport = { rep: webReport(item), note: note };
      state.calcStale = false;
      drawResult(state.calcReport.rep, note, false);
    }
    form.addEventListener("submit", function (e) { e.preventDefault(); submit(); });
    form.addEventListener("input", function () { readInputs(); markStale(); });
    form.addEventListener("change", function () { readInputs(); markStale(); });
    fillBtn.addEventListener("click", function () {
      state.calcExample = ((state.calcExample || 0) + 1) % m.examples.length;
      var c = calcValues(), ex = m.examples[state.calcExample];
      Object.keys(ex).forEach(function (k) { c[k] = ex[k]; });
      writeInputs(c);
      state.calcReport = null;
      state.calcStale = false;
      drawPlaceholder("Sample appointment loaded. Press Submit to see the report.");
    });
    wrap.appendChild(form);
    wrap.appendChild(result);
    if (state.calcReport) drawResult(state.calcReport.rep, state.calcReport.note, !!state.calcStale);
    else drawPlaceholder();
    return wrap;
  }

  function pageIds() {
    return SECTIONS.map(function (S) { return S.id; }).concat(["responsible"]);
  }
  function updateTabs() {
    Array.prototype.forEach.call(document.querySelectorAll("nav.anchors a"), function (a) {
      if (a.getAttribute("href") === "#" + state.page) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
  }
  function jumpTop() {
    var root = document.documentElement, prev = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    root.style.scrollBehavior = prev;
  }
  function setPage(id) {
    if (pageIds().indexOf(id) < 0) id = SECTIONS[0].id;
    if (id === state.page) return;
    state.page = id;
    try { window.history.replaceState(null, "", "#" + id); } catch (e) { /* hash-only history can be blocked on file:// */ }
    render();
    jumpTop();
  }
  function render() {
    var v = D.views[state.segment];
    hideTip();
    var host = $("#sections"), resp = $("#responsible");
    while (host.firstChild) host.removeChild(host.firstChild);
    host._cards = [];
    updateTabs();
    var isData = DATA_PAGES.indexOf(state.page) >= 0;
    $(".controls").hidden = !isData;
    var k = $("#kpis");
    k.hidden = !isData;
    if (isData) {
      $("#segnote").textContent = v.note || ("Showing " + v.n.toLocaleString("en-US") + " appointments.");
      while (k.firstChild) k.removeChild(k.firstChild);
      k.appendChild(tiles(v.tiles));
    }
    if (state.page === "responsible") {
      resp.hidden = false;
      return;
    }
    resp.hidden = true;
    var S = SECTIONS.filter(function (x) { return x.id === state.page; })[0];
    if (!S) return;
    var sec = el("section", { class: "page", id: S.id, "aria-labelledby": "h-" + S.id });
    sec.appendChild(el("h2", { id: "h-" + S.id, text: S.title }));
    sec.appendChild(el("p", { class: "blurb", text: S.id === "evaluation" ? D.evaluation.blurb : S.blurb }));
    if (S.id === "evaluation") {
      sec.appendChild(evalBlock(D.evaluation));
      host.appendChild(sec);
      return;
    }
    if (S.id === "calculator") {
      sec.appendChild(calcBlock());
      host.appendChild(sec);
      return;
    }
    if (S.id === "predictions") sec.appendChild(tiles(v.pred_tiles));
    var cards = [], grid = el("div", { class: "grid" });
    v.sections[S.id].forEach(function (spec) { var c = card(spec); cards.push(c); grid.appendChild(c); });
    sec.appendChild(grid);
    if (S.id === "places") sec.appendChild(nbTable(v.neighbourhood_table, D.meta.min_group));
    host.appendChild(sec);
    cards.forEach(function (c) { if (c._pending) c._pending(); });   // draw after the cards are in the page (they need a width)
    host._cards = cards;
  }

  function init() {
    var m = D.meta;
    $("#title").textContent = m.title;
    $("#meta").textContent = m.label + " · " + m.rows.toLocaleString("en-US") + " appointments · appointment dates " + m.date_from + " to " + m.date_to + " · overall no-show rate " + m.overall_rate.toFixed(1) + "%";
    $("#model").textContent = "Model: " + m.best_model + " · on " + m.test_rows.toLocaleString("en-US") + " held-out appointments: ROC-AUC " + m.test_roc_auc.toFixed(3) + ", PR-AUC " + m.test_pr_auc.toFixed(3) + ". " + m.source_note;
    if (m.is_sample) {
      var b = $("#banner"); b.hidden = false;
      b.appendChild(el("strong", { text: "⚠ Sample view: " + m.rows + " appointments. " }));
      b.appendChild(document.createTextNode("These are real appointments picked at random, used to test the layout and the data format. With so few rows the percentages are noisy, so do not draw conclusions from this file. The full-data dashboard (noshow_dashboard.html) uses every appointment."));
    }
    var sel = $("#segment");
    D.segments.forEach(function (s) { sel.appendChild(el("option", { value: s, text: s })); });
    sel.addEventListener("change", function () { state.segment = sel.value; render(); });
    var hashPage = (location.hash || "").replace(/^#/, "");
    if (pageIds().indexOf(hashPage) >= 0) state.page = hashPage;
    Array.prototype.forEach.call(document.querySelectorAll("nav.anchors a"), function (a) {
      a.addEventListener("click", function (e) {
        e.preventDefault();
        setPage(a.getAttribute("href").slice(1));
      });
    });
    window.addEventListener("hashchange", function () { setPage((location.hash || "").replace(/^#/, "")); });
    var tb = $("#themebtn"), modes = ["auto", "light", "dark"], mi = 0;
    tb.addEventListener("click", function () {
      mi = (mi + 1) % 3; var md = modes[mi];
      if (md === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", md);
      tb.textContent = "Theme: " + md;
    });
    var timer = null;
    window.addEventListener("resize", function () { clearTimeout(timer); timer = setTimeout(function () { ($("#sections")._cards || []).forEach(function (c) { c._redraw(); }); }, 120); });
    render();
    jumpTop();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
