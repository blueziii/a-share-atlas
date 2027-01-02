/* ==========================================================================
   A股图鉴 · Atlas — 轻量 SVG 图表工具（零依赖，原型与后续正式版共用）
   支持：折线/面积/双轴/区间带/参考线、柱状、直方图、迷你走势、树状图、排名带、K线
   ========================================================================== */
(function (global) {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';

  function $(sel, root) { return (root || document).querySelector(sel); }
  function cssv(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  function colors() {
    return {
      up: cssv('--up'), down: cssv('--down'), flat: cssv('--flat'), accent: cssv('--accent'),
      ink: cssv('--ink'), ink2: cssv('--ink-2'), ink3: cssv('--ink-3'), ink4: cssv('--ink-4'),
      line: cssv('--line'), line2: cssv('--line-2'), surface: cssv('--surface'),
      surface2: cssv('--surface-2'), surface3: cssv('--surface-3'), amber: cssv('--amber')
    };
  }
  function palette() {
    return [1, 2, 3, 4, 5, 6, 7, 8].map(function (i) { return cssv('--mark-' + i); });
  }

  function el(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    if (attrs) for (var k in attrs) if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, str, attrs) {
    var t = el('text', Object.assign({ x: x, y: y }, attrs || {}), parent);
    t.textContent = str;
    return t;
  }
  function clean(a) { return a.map(function (v) { return (v === null || v === undefined || !isFinite(v)) ? null : +v; }); }
  function extent(arr) {
    var mn = Infinity, mx = -Infinity;
    for (var i = 0; i < arr.length; i++) { var v = arr[i]; if (v !== null && isFinite(v)) { if (v < mn) mn = v; if (v > mx) mx = v; } }
    if (mn === Infinity) return [0, 1];
    return [mn, mx];
  }
  function nice(min, max, n) {
    n = n || 4;
    // 病态输入兜底：非有限值 / min > max 时不让 NaN / 负跨度进入刻度计算
    if (!isFinite(min)) min = 0;
    if (!isFinite(max)) max = min + 1;
    if (min > max) { var swapT = min; min = max; max = swapT; }
    if (min === max) { max = min + (Math.abs(min) || 1) * 0.1; min = min - (Math.abs(min) || 1) * 0.1; }
    var span = max - min, step = Math.pow(10, Math.floor(Math.log10(span / n)));
    var err = span / n / step;
    if (err > 5) step *= 10; else if (err > 2) step *= 5; else if (err > 1) step *= 2;
    var lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    var ticks = [];
    for (var v = lo; v <= hi + step * 1e-6; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
    return { min: lo, max: hi, ticks: ticks, step: step };
  }
  function pathFrom(vals, X, Y) {
    // 断点：null 单独成段（不连线、不补零）
    var d = '', open = false;
    for (var i = 0; i < vals.length; i++) {
      var v = vals[i];
      if (v === null || !isFinite(v)) { open = false; continue; }
      d += (open ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1);
      open = true;
    }
    return d;
  }
  function pathArea(vals, X, Y, baseY) {
    var segs = [], cur = [];
    for (var i = 0; i < vals.length; i++) {
      var v = vals[i];
      if (v === null || !isFinite(v)) { if (cur.length) segs.push(cur); cur = []; continue; }
      cur.push(i);
    }
    if (cur.length) segs.push(cur);
    var d = '';
    segs.forEach(function (seg) {
      d += 'M' + X(seg[0]).toFixed(1) + ',' + Y(vals[seg[0]]).toFixed(1);
      for (var k = 1; k < seg.length; k++) d += 'L' + X(seg[k]).toFixed(1) + ',' + Y(vals[seg[k]]).toFixed(1);
      d += 'L' + X(seg[seg.length - 1]).toFixed(1) + ',' + baseY.toFixed(1);
      d += 'L' + X(seg[0]).toFixed(1) + ',' + baseY.toFixed(1) + 'Z';
    });
    return d;
  }

  /* ---------------- tooltip ---------------- */
  var tipEl = null;
  function tip() {
    if (!tipEl) { tipEl = document.createElement('div'); tipEl.className = 'tip'; tipEl.id = 'atlas-tip'; document.body.appendChild(tipEl); }
    return tipEl;
  }
  function showTip(html, clientX, clientY) {
    var t = tip(); t.innerHTML = html; t.classList.add('on');
    var r = t.getBoundingClientRect();
    var x = clientX + 16, y = clientY - r.height - 12;
    if (x + r.width > window.innerWidth - 8) x = clientX - r.width - 16;
    if (y < 8) y = clientY + 18;
    if (x < 8) x = 8;
    t.style.left = x + 'px'; t.style.top = y + 'px';
  }
  function hideTip() { if (tipEl) tipEl.classList.remove('on'); }
  document.addEventListener('scroll', hideTip, true);

  /* ---------------- resize registry ---------------- */
  var ro = null, watching = new Set();
  function watch(host, fn) {
    host.__render = fn;
    if (!ro) {
      ro = new ResizeObserver(function (entries) {
        entries.forEach(function (e) {
          var w = Math.round(e.contentRect.width);
          if (w && w !== e.target.__w) { e.target.__w = w; if (e.target.__render) e.target.__render(); }
        });
      });
    }
    if (!watching.has(host)) { watching.add(host); ro.observe(host); }
    if (!host.__w) host.__w = Math.round(host.clientWidth) || 600;
    fn();
  }

  /* ======================================================================
     lineChart
     ====================================================================== */
  function lineChart(host, cfg) {
    watch(host, function () { drawLine(host, cfg); });
  }

  function drawLine(host, cfg) {
    var C = colors();
    var W = Math.max(260, host.clientWidth || 600);
    var H = cfg.height || 300;
    var pad = Object.assign({ t: 14, r: 54, b: 26, l: 46 }, cfg.pad || {});
    var n = cfg.x.length;
    var series = (cfg.series || []).filter(function (s) { return !s.hidden; });
    var hasR = series.some(function (s) { return s.axis === 'r'; });
    if (!hasR) pad.r = cfg.pad && cfg.pad.r !== undefined ? cfg.pad.r : 18;

    host.innerHTML = '';
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img' }, host);
    var g = el('g', null, svg);
    var iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
    var X = function (i) { return pad.l + (n <= 1 ? iw / 2 : iw * i / (n - 1)); };
    setPlot(host, W, pad.l, pad.r, n, 'linear');

    // y scales
    var lv = [], rv = [];
    series.forEach(function (s) {
      clean(s.values).forEach(function (v) { if (v !== null) (s.axis === 'r' ? rv : lv).push(v); });
    });
    (cfg.hlines || []).forEach(function (h) { if (h.axis !== 'r') lv.push(h.value); });
    // 区间带上下界也参与左轴范围，避免带画出轴外
    (cfg.bands || []).forEach(function (bd) {
      clean(bd.hi || []).forEach(function (v) { if (v !== null) lv.push(v); });
      clean(bd.lo || []).forEach(function (v) { if (v !== null) lv.push(v); });
    });
    var lExt = extent(lv); var rExt = extent(rv);
    var lPct = cfg.yLeft && cfg.yLeft.percent;
    var lMin = cfg.yLeft && cfg.yLeft.min !== undefined ? cfg.yLeft.min : undefined;
    var lMax = cfg.yLeft && cfg.yLeft.max !== undefined ? cfg.yLeft.max : undefined;
    var lsc = nice(lMin !== undefined ? lMin : lExt[0], lMax !== undefined ? lMax : lExt[1], cfg.yLeft && cfg.yLeft.ticks || 4);
    if (lMin !== undefined) lsc.min = lMin; if (lMax !== undefined) lsc.max = lMax;
    // 显式 min==max / min>max 兜底：避免 Y 换算除零产生 Infinity/NaN 坐标
    if (!isFinite(lsc.min)) lsc.min = 0;
    if (!isFinite(lsc.max)) lsc.max = lsc.min + 1;
    if (lsc.min > lsc.max) { var lt = lsc.min; lsc.min = lsc.max; lsc.max = lt; }
    if (lsc.min === lsc.max) { var ld = (Math.abs(lsc.min) || 1) * 0.1; lsc.min -= ld; lsc.max += ld; }
    // 显式刻度（用于对数纵轴：调用方先 log10 变换并给出刻度）
    if (cfg.yLeft && cfg.yLeft.tickValues && cfg.yLeft.tickValues.length) lsc.ticks = cfg.yLeft.tickValues.slice();
    var rsc = hasR ? nice(cfg.yRight && cfg.yRight.min !== undefined ? cfg.yRight.min : rExt[0], cfg.yRight && cfg.yRight.max !== undefined ? cfg.yRight.max : rExt[1], 4) : null;
    if (rsc && cfg.yRight && cfg.yRight.min !== undefined) rsc.min = cfg.yRight.min;
    if (rsc && cfg.yRight && cfg.yRight.max !== undefined) rsc.max = cfg.yRight.max;
    if (rsc) {
      if (!isFinite(rsc.min)) rsc.min = 0;
      if (!isFinite(rsc.max)) rsc.max = rsc.min + 1;
      if (rsc.min > rsc.max) { var rt = rsc.min; rsc.min = rsc.max; rsc.max = rt; }
      if (rsc.min === rsc.max) { var rd = (Math.abs(rsc.min) || 1) * 0.1; rsc.min -= rd; rsc.max += rd; }
    }

    function YL(v) { return pad.t + ih - (v - lsc.min) / (lsc.max - lsc.min) * ih; }
    function YR(v) { return pad.t + ih - (v - rsc.min) / (rsc.max - rsc.min) * ih; }

    // grid + left labels
    var fmtL = (cfg.yLeft && cfg.yLeft.fmt) || function (v) { return v; };
    lsc.ticks.forEach(function (t) {
      var y = YL(t);
      el('line', { x1: pad.l, x2: W - pad.r, y1: y, y2: y, stroke: C.line2, 'stroke-width': 1 }, g);
      text(g, pad.l - 7, y + 3.5, fmtL(t), { 'text-anchor': 'end', 'font-size': 10.5, fill: C.ink4 });
    });
    if (rsc) {
      var fmtR = (cfg.yRight && cfg.yRight.fmt) || function (v) { return v; };
      rsc.ticks.forEach(function (t) {
        text(g, W - pad.r + 7, YR(t) + 3.5, fmtR(t), { 'text-anchor': 'start', 'font-size': 10.5, fill: C.ink4 });
      });
    }

    // horizontal band (e.g. 20–80 percentile band)
    (cfg.hbands || []).forEach(function (b) {
      var y1 = YL(b.hi), y2 = YL(b.lo);
      el('rect', { x: pad.l, y: Math.min(y1, y2), width: iw, height: Math.max(1, Math.abs(y2 - y1)), fill: b.color || C.accent, opacity: b.opacity || .07 }, g);
      if (b.label) text(g, pad.l + 6, Math.min(y1, y2) + 12, b.label, { 'font-size': 10, fill: b.color || C.ink3 });
    });

    // vertical bands
    (cfg.vbands || []).forEach(function (b) {
      var x0 = X(b.from), x1 = X(b.to);
      el('rect', { x: x0, y: pad.t, width: Math.max(1, x1 - x0), height: ih, fill: b.color || C.accent, opacity: b.opacity || 0.06 }, g);
    });

    // 区间带：上下界之间的填充（如 80% 参考区间）；缺失处断段，不补零、不跨缺口连线
    (cfg.bands || []).forEach(function (bd) {
      var hi = bd.hi || [], lo = bd.lo || [], seg = [];
      function flush() {
        if (seg.length >= 2) {
          var d = '';
          seg.forEach(function (i, k) { d += (k ? 'L' : 'M') + X(i).toFixed(1) + ',' + YL(hi[i]).toFixed(1); });
          for (var k = seg.length - 1; k >= 0; k--) d += 'L' + X(seg[k]).toFixed(1) + ',' + YL(lo[seg[k]]).toFixed(1);
          el('path', { d: d + 'Z', fill: bd.color || C.accent, opacity: bd.opacity !== undefined ? bd.opacity : .10, stroke: 'none' }, g);
        }
        seg = [];
      }
      for (var i = 0; i < hi.length; i++) {
        if (isNum(hi[i]) && isNum(lo[i])) seg.push(i); else flush();
      }
      flush();
    });

    // hlines
    (cfg.hlines || []).forEach(function (h) {
      var y = h.axis === 'r' ? YR(h.value) : YL(h.value);
      el('line', { x1: pad.l, x2: W - pad.r, y1: y, y2: y, stroke: h.color || C.ink4, 'stroke-width': 1, 'stroke-dasharray': h.dash || '4 4', opacity: .7 }, g);
      if (h.label) text(g, W - pad.r - 4, y - 4, h.label, { 'text-anchor': 'end', 'font-size': 10, fill: h.color || C.ink3 });
    });

    // series draw order: areas first, then lines
    var drawOrder = series.slice().sort(function (a, b) { return (a.area ? 0 : 1) - (b.area ? 0 : 1); });
    drawOrder.forEach(function (s) {
      var Y = s.axis === 'r' ? YR : YL;
      var vals = clean(s.values);
      if (s.area) {
        var base = s.axis === 'r' ? Y(rsc.min) : Y(lsc.min);
        el('path', { d: pathArea(vals, X, Y, base), fill: s.color, opacity: s.areaOpacity !== undefined ? s.areaOpacity : .13 }, g);
      }
      el('path', { d: pathFrom(vals, X, Y), fill: 'none', stroke: s.color, 'stroke-width': s.width || 1.7, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'stroke-dasharray': s.dash || null, opacity: s.opacity || 1 }, g);
    });

    // x labels
    var xl = cfg.xLabels || [];
    var cnt = Math.min(cfg.xTicks || 6, n);
    var idxs = [];
    for (var k = 0; k < cnt; k++) idxs.push(Math.round(k * (n - 1) / Math.max(1, cnt - 1)));
    idxs = idxs.filter(function (v, i, a) { return a.indexOf(v) === i; });
    idxs.forEach(function (i) {
      var lab = xl[i] !== undefined ? xl[i] : String(cfg.x[i]).slice(cfg.xSlice || 0, cfg.xSlice ? cfg.xSlice + 5 : undefined);
      var anchor = i === 0 ? 'start' : (i === n - 1 ? 'end' : 'middle');
      text(g, X(i), H - 8, lab, { 'text-anchor': anchor, 'font-size': 10.5, fill: C.ink4 });
    });

    // last value labels (optional)
    if (cfg.endLabels) {
      series.forEach(function (s) {
        if (s.hidden || s.noEnd) return;
        var last = null, li = -1;
        for (var i = n - 1; i >= 0; i--) { var v = s.values[i]; if (v !== null && isFinite(v)) { last = v; li = i; break; } }
        if (last === null) return;
        var Y = s.axis === 'r' ? YR : YL;
        el('circle', { cx: X(li), cy: Y(last), r: s.endR || 3, fill: s.color }, g);
      });
    }

    // crosshair + hover
    var ch = el('g', { opacity: 0 }, g);
    var chLine = el('line', { y1: pad.t, y2: pad.t + ih, stroke: C.ink3, 'stroke-width': 1, 'stroke-dasharray': '3 3' }, ch);
    var dots = series.map(function (s) { return el('circle', { r: 3.4, fill: s.color, stroke: C.surface, 'stroke-width': 1.5 }, ch); });
    var overlay = el('rect', { x: pad.l, y: pad.t, width: iw, height: ih, fill: 'transparent', style: 'cursor:crosshair' }, g);

    function onMove(ev) {
      var r = svg.getBoundingClientRect();
      var px = (ev.clientX - r.left) * (W / r.width);
      var i = Math.round((px - pad.l) / iw * (n - 1));
      i = Math.max(0, Math.min(n - 1, i));
      ch.setAttribute('opacity', 1);
      chLine.setAttribute('x1', X(i)); chLine.setAttribute('x2', X(i));
      series.forEach(function (s, si) {
        var v = s.values[i];
        if (v === null || v === undefined || !isFinite(v)) { dots[si].setAttribute('opacity', 0); return; }
        dots[si].setAttribute('opacity', 1);
        dots[si].setAttribute('cx', X(i));
        dots[si].setAttribute('cy', (s.axis === 'r' ? YR : YL)(v));
      });
      var html = cfg.tip ? cfg.tip(i) : null;
      if (html) showTip(html, ev.clientX, ev.clientY); else hideTip();
    }
    overlay.addEventListener('pointermove', onMove);
    overlay.addEventListener('pointerdown', onMove);
    overlay.addEventListener('pointerleave', function () { ch.setAttribute('opacity', 0); hideTip(); });

    if (cfg.empty) {
      text(g, W / 2, H / 2, '暂无数据', { 'text-anchor': 'middle', 'font-size': 12, fill: C.ink4 });
    }
  }

  /* ======================================================================
     barChart（支持正负、悬停）
     ====================================================================== */
  function barChart(host, cfg) {
    watch(host, function () {
      var C = colors();
      var W = Math.max(240, host.clientWidth || 500), H = cfg.height || 180;
      var pad = Object.assign({ t: 12, r: 10, b: 26, l: 36 }, cfg.pad || {});
      var vals = clean(cfg.values);
      var n = vals.length;
      host.innerHTML = '';
      var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img' }, host);
      var iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
      var ext = extent(vals.concat([0]));
      var sc = nice(ext[0], ext[1], 4);
      var Y = function (v) { return pad.t + ih - (v - sc.min) / (sc.max - sc.min) * ih; };
      var bw = iw / n;
      setPlot(host, W, pad.l, pad.r, n, 'band');

      sc.ticks.forEach(function (t) {
        el('line', { x1: pad.l, x2: W - pad.r, y1: Y(t), y2: Y(t), stroke: t === 0 ? C.line : C.line2, 'stroke-width': 1 }, svg);
        text(svg, pad.l - 6, Y(t) + 3.5, (cfg.yfmt || String)(t), { 'text-anchor': 'end', 'font-size': 10, fill: C.ink4 });
      });

      vals.forEach(function (v, i) {
        var col = cfg.color ? cfg.color(v, i) : (v >= 0 ? C.up : C.down);
        var x = pad.l + i * bw + bw * 0.16, w = Math.max(2, bw * 0.68);
        var y0 = Y(0), y1 = Y(v);
        var rect = el('rect', { x: x, y: Math.min(y0, y1), width: w, height: Math.max(1, Math.abs(y1 - y0)), fill: col, rx: 1.5, opacity: .88 }, svg);
        rect.style.cursor = 'crosshair';
        rect.addEventListener('pointerenter', function (ev) { if (cfg.tip) showTip(cfg.tip(i), ev.clientX, ev.clientY); });
        rect.addEventListener('pointermove', function (ev) { if (cfg.tip) showTip(cfg.tip(i), ev.clientX, ev.clientY); });
        rect.addEventListener('pointerleave', hideTip);
        if (cfg.showValues && bw > 26) {
          text(svg, x + w / 2, v >= 0 ? y1 - 4 : y1 + 11, (cfg.vfmt || String)(v), { 'text-anchor': 'middle', 'font-size': 10, fill: C.ink2 });
        }
      });

      (cfg.labels || []).forEach(function (lab, i) {
        var every = cfg.labelEvery || 1;
        if (i % every !== 0) return;
        text(svg, pad.l + i * bw + bw / 2, H - 8, lab, { 'text-anchor': 'middle', 'font-size': 10, fill: C.ink4 });
      });
    });
  }

  /* ======================================================================
     sparkline
     ====================================================================== */
  function sparkline(host, values, opts) {
    function draw() {
      var C = colors(); opts = opts || {};
      var W = Math.max(40, host.clientWidth || 120), H = opts.height || host.clientHeight || 26;
      var vals = clean(values);
      var ex = extent(vals);
      var pad = opts.pad !== undefined ? opts.pad : 2;
      var X = function (i) { return pad + (W - 2 * pad) * i / Math.max(1, vals.length - 1); };
      var Y = function (v) { return H - pad - (v - ex[0]) / (ex[1] - ex[0] || 1) * (H - 2 * pad); };
      host.innerHTML = '';
      var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H }, host);
      var col = opts.color || C.accent;
      if (opts.area !== false) el('path', { d: pathArea(vals, X, Y, H), fill: col, opacity: .1 }, svg);
      el('path', { d: pathFrom(vals, X, Y), fill: 'none', stroke: col, 'stroke-width': opts.width || 1.4, 'stroke-linejoin': 'round' }, svg);
      if (opts.dot) {
        var i = vals.length - 1; while (i >= 0 && vals[i] === null) i--;
        if (i >= 0) el('circle', { cx: X(i), cy: Y(vals[i]), r: 2.4, fill: col }, svg);
      }
    }
    watch(host, draw);
  }

  /* ======================================================================
     treemap（squarified）
     ====================================================================== */
  function squarify(items, x, y, w, h, out) {
    var rest = items.slice();
    while (rest.length) {
      var side = Math.min(w, h), row = [], best = Infinity;
      while (rest.length) {
        var cand = row.concat([rest[0]]);
        var s = cand.reduce(function (a, b) { return a + b.value; }, 0);
        var mx = Math.max.apply(null, cand.map(function (d) { return d.value; }));
        var mn = Math.min.apply(null, cand.map(function (d) { return d.value; }));
        var wst = Math.max(side * side * mx / (s * s), (s * s) / (side * side * mn));
        if (row.length && wst > best) break;
        row = cand; best = wst; rest.shift();
      }
      var total = row.reduce(function (a, b) { return a + b.value; }, 0);
      var frac = total / (w * h);
      if (w >= h) {
        var cw = frac * w, yy = y;
        row.forEach(function (d) { var hh = d.value / total * h; out.push(Object.assign({}, d, { x: x, y: yy, w: cw, h: hh })); yy += hh; });
        x += cw; w -= cw;
      } else {
        var chh = frac * h, xx = x;
        row.forEach(function (d) { var ww = d.value / total * w; out.push(Object.assign({}, d, { x: xx, y: y, w: ww, h: chh })); xx += ww; });
        y += chh; h -= chh;
      }
    }
  }

  function treemap(host, items, cfg) {
    function draw() {
      var C = colors(); cfg = cfg || {};
      var W = host.clientWidth || 600, H = cfg.height || host.clientHeight || 360;
      host.innerHTML = '';
      host.style.position = 'relative';
      var total = items.reduce(function (a, b) { return a + (b.value || 0); }, 0) || 1;
      // squarify 要求 value 与像素面积同量纲：先归一化到 W*H，避免窄容器下格子越界
      var scale = (W * H) / total;
      var norm = items.map(function (d) {
        return Object.assign({}, d, { value: Math.max(1, (d.value || 0) * scale), orig: d.value });
      });
      var rects = [];
      squarify(norm.slice().sort(function (a, b) { return b.value - a.value; }),
        0, 0, W, H, rects);
      var maxAbs = cfg.maxAbs || Math.max.apply(null, items.map(function (d) { return Math.abs(d.pct || 0); }).concat([1]));
      rects.forEach(function (r) {
        if (r.orig != null) r.value = r.orig;   // tooltip 仍显示原始规模
        var d = document.createElement('div');
        d.className = 'tm-cell' + ((r.w < 54 || r.h < 34) ? ' small' : '');
        d.style.left = (r.x / W * 100) + '%'; d.style.top = (r.y / H * 100) + '%';
        d.style.width = (r.w / W * 100) + '%'; d.style.height = (r.h / H * 100) + '%';
        var t = Math.max(-1, Math.min(1, (r.pct || 0) / maxAbs));
        var alpha = 0.12 + Math.abs(t) * 0.58;
        var col = t >= 0 ? 'var(--up)' : 'var(--down)';
        d.style.background = 'color-mix(in srgb, ' + col + ' ' + Math.round(alpha * 100) + '%, var(--surface-2))';
        d.style.color = Math.abs(t) > 0.55 ? '#fff' : 'var(--ink)';
        var pv = +r.pct;
        d.innerHTML = '<span>' + esc(r.name) + '</span><em>' +
          (isFinite(pv) ? (pv > 0 ? '+' : '') + pv.toFixed(2) + '%' : '—') + '</em>';
        d.addEventListener('pointerenter', function (ev) { showTip(cfg.tip ? cfg.tip(r) : r.name, ev.clientX, ev.clientY); });
        d.addEventListener('pointermove', function (ev) { showTip(cfg.tip ? cfg.tip(r) : r.name, ev.clientX, ev.clientY); });
        d.addEventListener('pointerleave', hideTip);
        d.addEventListener('click', function () { if (cfg.onClick) cfg.onClick(r); });
        host.appendChild(d);
      });
    }
    watch(host, draw);
  }

  /* ======================================================================
     bumpChart（行业排名带）
     ====================================================================== */
  function bumpChart(host, cfg) {
    watch(host, function () {
      var C = colors();
      var W = Math.max(280, host.clientWidth || 600), H = cfg.height || 300;
      var pad = { t: 16, r: 120, b: 24, l: 34 };
      var n = cfg.x.length;
      host.innerHTML = '';
      var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H }, host);
      var iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
      var X = function (i) { return pad.l + iw * i / Math.max(1, n - 1); };
      setPlot(host, W, pad.l, pad.r, n, 'linear');
      var maxRank = cfg.maxRank || 12;
      var Y = function (r) { return pad.t + ih * (r - 1) / Math.max(1, maxRank - 1); };
      // grid
      var gr = cfg.gridRanks || [1, Math.round(maxRank / 2), maxRank];
      gr.forEach(function (r) {
        if (r < 1 || r > maxRank) return;
        el('line', { x1: pad.l, x2: pad.l + iw, y1: Y(r), y2: Y(r), stroke: C.line2 }, svg);
        text(svg, pad.l - 8, Y(r) + 3.5, r, { 'text-anchor': 'end', 'font-size': 10, fill: C.ink4 });
      });
      var idxs = [0, Math.round((n - 1) / 2), n - 1];
      idxs.forEach(function (i) { text(svg, X(i), H - 6, cfg.x[i], { 'text-anchor': i === 0 ? 'start' : (i === n - 1 ? 'end' : 'middle'), 'font-size': 10, fill: C.ink4 }); });

      var ends = [];
      cfg.series.forEach(function (s) {
        var d = '', open = false;
        // 缺失断段：null / 非数值处断开，不补零、不跨缺口连线（与 line 的 pathFrom 同约定）
        s.ranks.forEach(function (rk, i) {
          if (rk === null || rk === undefined || !isFinite(rk)) { open = false; return; }
          d += (open ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(rk).toFixed(1);
          open = true;
        });
        el('path', { d: d, fill: 'none', stroke: s.color, 'stroke-width': 2, 'stroke-linejoin': 'round', opacity: .95 }, svg);
        var last = null, li = 0;
        for (var i = s.ranks.length - 1; i >= 0; i--) { if (s.ranks[i] !== null) { last = s.ranks[i]; li = i; break; } }
        if (last !== null) {
          el('circle', { cx: X(li), cy: Y(last), r: 3.2, fill: s.color }, svg);
          ends.push({ y: Y(last), name: s.name, rank: last, color: s.color });
        }
      });
      // 右端标签避让
      ends.sort(function (a, b) { return a.y - b.y; });
      for (var e = 1; e < ends.length; e++) if (ends[e].y - ends[e - 1].y < 14) ends[e].y = ends[e - 1].y + 14;
      if (ends.length && ends[ends.length - 1].y > pad.t + ih) {
        var over = ends[ends.length - 1].y - (pad.t + ih);
        for (var e2 = 0; e2 < ends.length; e2++) ends[e2].y -= over;
      }
      ends.forEach(function (it) {
        text(svg, pad.l + iw + 8, it.y + 4, it.name + ' #' + it.rank, { 'font-size': 11, fill: it.color, 'font-weight': 600 });
      });

      // hover
      var line = el('line', { y1: pad.t, y2: pad.t + ih, stroke: C.ink3, 'stroke-dasharray': '3 3', opacity: 0 }, svg);
      var ov = el('rect', { x: pad.l, y: pad.t, width: iw, height: ih, fill: 'transparent', style: 'cursor:crosshair' }, svg);
      ov.addEventListener('pointermove', function (ev) {
        var rc = svg.getBoundingClientRect();
        var px = (ev.clientX - rc.left) * (W / rc.width);
        var i = Math.max(0, Math.min(n - 1, Math.round((px - pad.l) / iw * (n - 1))));
        line.setAttribute('x1', X(i)); line.setAttribute('x2', X(i)); line.setAttribute('opacity', 1);
        showTip(cfg.tip(i), ev.clientX, ev.clientY);
      });
      ov.addEventListener('pointerleave', function () { line.setAttribute('opacity', 0); hideTip(); });
    });
  }

  /* ======================================================================
     klineChart（蜡烛 + MA + 成交量 + 副指标）
     cfg: { dates, o,h,l,c,v, ma:{ma5:[],...}, maOn:{ma5:true}, sub:'macd'|'rsi'|'kdj'|'none',
            ind:{macd:{dif,dea,hist}, rsi14:[], kdj:{k,d,j}}, height, tip }
     ====================================================================== */
  function klineChart(host, cfg) {
    watch(host, function () { drawKline(host, cfg); });
  }

  function drawKline(host, cfg) {
    var C = colors();
    var W = Math.max(300, host.clientWidth || 800);
    var H = cfg.height || 560;
    var padL = 8, padR = 58, padT = 8, padB = 20;
    var n = cfg.dates.length;
    host.innerHTML = '';
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H }, host);
    var iw = W - padL - padR;
    var sub = cfg.sub || 'macd';
    var hasSub = sub !== 'none';
    var subH = hasSub ? Math.round(H * 0.19) : 0;
    var gap = 14;
    var volH = Math.round(H * 0.13);
    var mainH = H - padT - padB - subH - volH - gap * (hasSub ? 2 : 1);
    var mainTop = padT, mainBot = mainTop + mainH;
    var volTop = mainBot + gap, volBot = volTop + volH;
    var subTop = volBot + gap, subBot = subTop + subH;

    var bw = iw / Math.max(1, n);
    var cw = Math.max(1, Math.min(9, bw * 0.62));
    var X = function (i) { return padL + bw * (i + 0.5); };
    setPlot(host, W, padL, padR, n, 'band');

    var hi = -Infinity, lo = Infinity;
    for (var i = 0; i < n; i++) {
      if (cfg.h[i] != null) hi = Math.max(hi, cfg.h[i]);
      if (cfg.l[i] != null) lo = Math.min(lo, cfg.l[i]);
      ['ma5', 'ma10', 'ma20', 'ma60'].forEach(function (k) {
        if (cfg.maOn && cfg.maOn[k] && cfg.ma && cfg.ma[k]) { var v = cfg.ma[k][i]; if (v != null) { hi = Math.max(hi, v); lo = Math.min(lo, v); } }
      });
    }
    if (!isFinite(hi) || !isFinite(lo)) { hi = 1; lo = 0; }
    var padY = (hi - lo) * 0.06 || 1;
    hi += padY; lo -= padY;
    var Y = function (v) { return mainTop + (hi - v) / (hi - lo) * mainH; };

    // grid & right labels
    var sc = nice(lo, hi, 4);
    sc.ticks.forEach(function (t) {
      if (t < lo || t > hi) return;
      el('line', { x1: padL, x2: padL + iw, y1: Y(t), y2: Y(t), stroke: C.line2 }, svg);
      text(svg, padL + iw + 6, Y(t) + 3.5, cfg.fmtPx ? cfg.fmtPx(t) : t.toFixed(2), { 'font-size': 10, fill: C.ink4 });
    });

    // candles
    for (var i = 0; i < n; i++) {
      var o = cfg.o[i], c = cfg.c[i], h = cfg.h[i], l = cfg.l[i];
      if (o == null || c == null) continue;
      var up = c >= o;
      var col = up ? C.up : C.down;
      var x = X(i);
      el('line', { x1: x, x2: x, y1: Y(h), y2: Y(l), stroke: col, 'stroke-width': Math.max(1, cw * 0.16) }, svg);
      var y1 = Y(Math.max(o, c)), y2 = Y(Math.min(o, c));
      if (up) el('rect', { x: x - cw / 2, y: y1, width: cw, height: Math.max(1, y2 - y1), fill: C.surface, stroke: col, 'stroke-width': 1 }, svg);
      else el('rect', { x: x - cw / 2, y: y1, width: cw, height: Math.max(1, y2 - y1), fill: col, stroke: col, 'stroke-width': 1 }, svg);
    }

    // MA
    var maCols = { ma5: C.mark5 || cssv('--mark-4'), ma10: cssv('--mark-1'), ma20: cssv('--mark-5'), ma60: cssv('--mark-6') };
    ['ma5', 'ma10', 'ma20', 'ma60'].forEach(function (k) {
      if (!(cfg.maOn && cfg.maOn[k]) || !cfg.ma || !cfg.ma[k]) return;
      el('path', { d: pathFrom(clean(cfg.ma[k]), X, Y), fill: 'none', stroke: maCols[k], 'stroke-width': 1.2, opacity: .95, 'stroke-linejoin': 'round' }, svg);
    });

    // volume
    var vmax = 0;
    for (var i = 0; i < n; i++) if (cfg.v[i] != null) vmax = Math.max(vmax, cfg.v[i]);
    vmax = vmax || 1;
    for (var i = 0; i < n; i++) {
      var v = cfg.v[i]; if (v == null) continue;
      var up2 = cfg.c[i] != null && cfg.o[i] != null ? cfg.c[i] >= cfg.o[i] : true;   // 开/收缺失时不恒判绿，按中性偏涨处理
      var vh = (v / vmax) * volH;
      el('rect', { x: X(i) - cw / 2, y: volBot - vh, width: cw, height: Math.max(0.6, vh), fill: up2 ? C.up : C.down, opacity: .55 }, svg);
    }
    el('line', { x1: padL, x2: padL + iw, y1: volBot, y2: volBot, stroke: C.line2 }, svg);
    text(svg, padL + 2, volTop + 10, '成交量', { 'font-size': 10, fill: C.ink4 });

    // sub indicator
    if (hasSub) {
      el('line', { x1: padL, x2: padL + iw, y1: subBot, y2: subBot, stroke: C.line2 }, svg);
      if (sub === 'macd' && cfg.ind && cfg.ind.macd) {
        var m = cfg.ind.macd, hh = [];
        for (var i = 0; i < n; i++) hh.push(m.hist[i]);
        var ex = extent(clean(hh).concat(clean(m.dif)).concat(clean(m.dea)));
        var mid = (ex[0] + ex[1]) / 2, rng = Math.max(Math.abs(ex[0]), Math.abs(ex[1])) || 1;
        var mm = nice(-rng, rng, 4);
        var SY = function (v) { return subTop + (mm.max - v) / (mm.max - mm.min) * subH; };
        el('line', { x1: padL, x2: padL + iw, y1: SY(0), y2: SY(0), stroke: C.line2 }, svg);
        for (var i = 0; i < n; i++) {
          var hv = m.hist[i]; if (hv == null) continue;
          var yy0 = SY(0), yy1 = SY(hv);
          el('rect', { x: X(i) - cw / 2, y: Math.min(yy0, yy1), width: cw, height: Math.max(0.6, Math.abs(yy1 - yy0)), fill: hv >= 0 ? C.up : C.down, opacity: .65 }, svg);
        }
        el('path', { d: pathFrom(clean(m.dif), X, SY), fill: 'none', stroke: cssv('--mark-1'), 'stroke-width': 1.3 }, svg);
        el('path', { d: pathFrom(clean(m.dea), X, SY), fill: 'none', stroke: cssv('--mark-4'), 'stroke-width': 1.3 }, svg);
        text(svg, padL + 2, subTop + 11, 'MACD(12,26,9)  DIF / DEA / 柱', { 'font-size': 10, fill: C.ink4 });
        text(svg, padL + iw + 6, SY(mm.max) + 10, mm.max.toFixed(1), { 'font-size': 9.5, fill: C.ink4 });
        text(svg, padL + iw + 6, SY(mm.min) - 2, mm.min.toFixed(1), { 'font-size': 9.5, fill: C.ink4 });
      } else if (sub === 'rsi' && cfg.ind) {
        var SY = function (v) { return subTop + (100 - v) / 100 * subH; };
        [30, 50, 70].forEach(function (t) {
          el('line', { x1: padL, x2: padL + iw, y1: SY(t), y2: SY(t), stroke: C.line2, 'stroke-dasharray': t === 50 ? '' : '3 4' }, svg);
          text(svg, padL + iw + 6, SY(t) + 3.5, t, { 'font-size': 9.5, fill: C.ink4 });
        });
        el('rect', { x: padL, y: SY(70), width: iw, height: SY(30) - SY(70), fill: C.accent, opacity: .04 }, svg);
        el('path', { d: pathFrom(clean(cfg.ind.rsi14), X, SY), fill: 'none', stroke: cssv('--mark-5'), 'stroke-width': 1.4 }, svg);
        text(svg, padL + 2, subTop + 11, 'RSI(14)', { 'font-size': 10, fill: C.ink4 });
      } else if (sub === 'kdj' && cfg.ind && cfg.ind.kdj) {
        var SY = function (v) { return subTop + (100 - Math.max(-10, Math.min(110, v))) / 120 * subH + (subH - subH) / 2; };
        var SY2 = function (v) { return subTop + (115 - Math.max(-10, Math.min(115, v))) / 125 * subH; };
        [20, 80].forEach(function (t) {
          el('line', { x1: padL, x2: padL + iw, y1: SY2(t), y2: SY2(t), stroke: C.line2, 'stroke-dasharray': '3 4' }, svg);
          text(svg, padL + iw + 6, SY2(t) + 3.5, t, { 'font-size': 9.5, fill: C.ink4 });
        });
        el('path', { d: pathFrom(clean(cfg.ind.kdj.k), X, SY2), fill: 'none', stroke: cssv('--mark-1'), 'stroke-width': 1.3 }, svg);
        el('path', { d: pathFrom(clean(cfg.ind.kdj.d), X, SY2), fill: 'none', stroke: cssv('--mark-4'), 'stroke-width': 1.3 }, svg);
        el('path', { d: pathFrom(clean(cfg.ind.kdj.j), X, SY2), fill: 'none', stroke: cssv('--mark-5'), 'stroke-width': 1.1, opacity: .85 }, svg);
        text(svg, padL + 2, subTop + 11, 'KDJ(9,3,3)  K / D / J', { 'font-size': 10, fill: C.ink4 });
      }
    }

    // x labels
    var ticks = Math.min(6, n);
    for (var k = 0; k < ticks; k++) {
      var i = Math.round(k * (n - 1) / Math.max(1, ticks - 1));
      el('line', { x1: X(i), x2: X(i), y1: mainBot, y2: mainBot + 3, stroke: C.ink4 }, svg);
      text(svg, X(i), H - 6, cfg.dates[i], { 'text-anchor': k === 0 ? 'start' : (k === ticks - 1 ? 'end' : 'middle'), 'font-size': 10, fill: C.ink4 });
    }

    // crosshair
    var vline = el('line', { x1: 0, x2: 0, y1: padT, y2: H - padB, stroke: C.ink3, 'stroke-width': 1, 'stroke-dasharray': '3 3', opacity: 0 }, svg);
    var hline = el('line', { x1: padL, x2: padL + iw, y1: 0, y2: 0, stroke: C.ink3, 'stroke-width': 1, 'stroke-dasharray': '3 3', opacity: 0 }, svg);
    var pxTag = el('g', { opacity: 0 }, svg);
    var pxRect = el('rect', { x: padL + iw + 1, y: 0, width: padR - 3, height: 16, rx: 2, fill: C.ink }, pxTag);
    var pxText = text(pxTag, padL + iw + 5, 11.5, '', { 'font-size': 10, fill: C.surface, 'font-weight': 600 });
    var ov = el('rect', { x: padL, y: mainTop, width: iw, height: H - padT - padB, fill: 'transparent', style: 'cursor:crosshair' }, svg);
    var last = n - 1;
    function nearestClose(i) {   // 缺口日：向左/右找最近的有效收盘，十字线吸附
      for (var d = 0; d < n; d++) {
        if (i - d >= 0 && cfg.c[i - d] != null && isFinite(cfg.c[i - d])) return cfg.c[i - d];
        if (i + d < n && cfg.c[i + d] != null && isFinite(cfg.c[i + d])) return cfg.c[i + d];
      }
      return null;
    }
    function move(ev) {
      var rc = svg.getBoundingClientRect();
      var px = (ev.clientX - rc.left) * (W / rc.width);
      var i = Math.max(0, Math.min(n - 1, Math.floor((px - padL) / bw)));
      last = i;
      vline.setAttribute('x1', X(i)); vline.setAttribute('x2', X(i)); vline.setAttribute('opacity', 1);
      var hv = cfg.h[i], lv = cfg.l[i], cv = cfg.c[i];
      if (hv != null && lv != null && isFinite(hv) && isFinite(lv)) {
        hline.setAttribute('y1', Y((hv + lv) / 2)); hline.setAttribute('y2', Y((hv + lv) / 2)); hline.setAttribute('opacity', 1);
      } else hline.setAttribute('opacity', 0);
      if (cv != null && isFinite(cv)) {
        var py = Y(cv);
        pxTag.setAttribute('opacity', 1);
        pxRect.setAttribute('y', Math.max(padT, Math.min(mainBot - 16, py - 8)));
        pxText.setAttribute('y', Math.max(padT, Math.min(mainBot - 16, py - 8)) + 11.5);
        pxText.textContent = cfg.fmtPx ? cfg.fmtPx(cv) : Number(cv).toFixed(2);
      } else {
        var nc = nearestClose(i);
        if (nc !== null) {
          var py2 = Y(nc);
          pxTag.setAttribute('opacity', 1);
          pxRect.setAttribute('y', Math.max(padT, Math.min(mainBot - 16, py2 - 8)));
          pxText.setAttribute('y', Math.max(padT, Math.min(mainBot - 16, py2 - 8)) + 11.5);
          pxText.textContent = '—';
        } else pxTag.setAttribute('opacity', 0);
      }
      if (cfg.onHover) cfg.onHover(i);
      if (cfg.tip) showTip(cfg.tip(i), ev.clientX, ev.clientY);
    }
    ov.addEventListener('pointermove', move);
    ov.addEventListener('pointerdown', move);
    ov.addEventListener('pointerleave', function () {
      vline.setAttribute('opacity', 0); hline.setAttribute('opacity', 0); pxTag.setAttribute('opacity', 0);
      if (cfg.onHover) cfg.onHover(null);
      hideTip();
    });
  }

  /* ======================================================================
     AtlasChart 组件层（Step 2B 正式版）
     ----------------------------------------------------------------------
     设计：上面 6 个 renderer 保持「数据驱动的 API 不变」，组件层只做三件事
       1) 统一声明式入口：AtlasChart.mount(host, spec) —— 页面只写配置，不写坐标轴
       2) 统一交互：range 时间切换 / hover 悬停 / zoom 缩放 / legend 图例 / missing 缺失
       3) 统一外壳：控件条 / 图例 / 图脚（来源·日期·口径）/ 人话解释 / 空态

     spec（配置即文档）：
       type      line | bars | spark | treemap | bump | kline
       title, subtitle, unit, source, asof, scope, note, empty, height
       x, xLabels, series[], values, labels, items, dates/o/h/l/c/v, ma, ind, sub, maOn
         ...其余字段原样透传给 renderer（hlines / hbands / yLeft / fmtPx / pad ...）
       range   { options:[{key,label,n}], default:'1y' }   n=末往前取的点数，Infinity=全部
       legend  true|false（多系列自动生成 chip，至少保留 1 条，关闭后重算坐标）
       zoom    true|false（拖拽框选 / 滚轮 / 双击或按钮复位；只改可视窗口，不改数据）
       tip     function(i, vx, absStart) -> html   vx=当前窗口的 x 数组；不写则用默认读数
       onHover function(i, vx, absStart)

     实例 API：inst.setRange(key) / toggleLegend(name) / zoomTo(i0,i1) / resetZoom()
               inst.setData(spec) / render() / destroy() / state
     全局：AtlasChart.refreshAll()（切主题后无刷新重绘）、AtlasChart.registry()
     ====================================================================== */
  var instances = [];
  var chartSeq = 0;
  var RENDERERS = { line: lineChart, bars: barChart, spark: sparkline,
                    treemap: treemap, bump: bumpChart, kline: klineChart };
  var COMPONENT_KEYS = ['type', 'title', 'subtitle', 'unit', 'source', 'asof', 'scope',
    'note', 'empty', 'range', 'legend', 'zoom', 'tip', 'onHover', 'series', 'items', 'normalize'];

  function compHost(sel, root) { return (root || document).querySelector(sel); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }
  function isNum(v) { return v !== null && v !== undefined && isFinite(+v); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function fmtVal(v) {
    return (v === null || v === undefined || !isFinite(+v)) ? '—' : AtlasChartProbe.num(v);
  }

  // fmt 的引用（下面导出后才可用，故延迟取）
  function AtlasChartProbe() {}
  AtlasChartProbe.num = function (v) {
    return Number(v).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };

  function dataLen(spec) {
    if (spec.type === 'spark') return (spec.values || []).length;
    if (spec.type === 'bars') return (spec.values || []).length;
    if (spec.type === 'kline') return (spec.dates || []).length;
    if (spec.type === 'treemap') return 0;
    return (spec.x || []).length;
  }

  function sliceArr(a, s, e) { return (a || []).slice(s, e); }

  /* 把真实绘图区（viewBox 坐标）写到 canvas 宿主 dataset，供缩放/框选做精确像素↔索引映射。
     各图型边距不同（line 46/18、kline 8/58、bars 36/10、bump 34/120），不能用固定比例估算。
     mode='band'：K线/柱状按等宽槽位中心定位（i+0.5）；其余按端点线性（i/(n-1)）。 */
  function setPlot(host, W, padL, padR, n, mode) {
    if (!host || !host.dataset) return;
    host.dataset.plotW = String(W);
    host.dataset.plotL = String(padL);
    host.dataset.plotR = String(padR);
    host.dataset.plotN = String(n);
    host.dataset.plotMode = mode || 'linear';
  }

  /* 按图型把全量 cfg 切成可视窗口 cfg，并包装 tip / onHover 的索引 */
  function sliceCfg(spec, a, b) {
    var cfg = {};
    for (var k in spec) if (COMPONENT_KEYS.indexOf(k) === -1 && Object.prototype.hasOwnProperty.call(spec, k)) cfg[k] = spec[k];

    function wrap(fn) {
      if (!fn) return null;
      return function (j) { return fn(j, viewX, a); };
    }
    var viewX = (spec.x || spec.dates || spec.labels || []).slice(a, b);

    // 树状图无时间轴：tip 收到的是格子对象，不走索引包装
    if (spec.type === 'treemap') {
      cfg.tip = spec.tip || function (r) {
        return '<div class="th">' + esc(r.name) + '</div>' +
          '<div class="tr"><span class="lbl">涨跌</span><b>' + (r.pct > 0 ? '+' : '') + Number(r.pct).toFixed(2) + '%</b></div>' +
          '<div class="tr"><span class="lbl">规模</span><b>' + fmtVal(r.value) + '</b></div>';
      };
      cfg.onClick = spec.onClick || null;
      return cfg;
    }

    if (spec.type === 'line' || spec.type === 'bump') {
      cfg.x = sliceArr(spec.x, a, b);
      cfg.xLabels = sliceArr(spec.xLabels, a, b);
      cfg.series = (spec.series || []).map(function (s) {
        var o = Object.assign({}, s);
        var key = spec.type === 'bump' ? 'ranks' : 'values';
        o[key] = sliceArr(s[key], a, b);
        return o;
      });
      if (spec.bands) cfg.bands = spec.bands.map(function (bd) {
        return { hi: sliceArr(bd.hi, a, b), lo: sliceArr(bd.lo, a, b), color: bd.color, opacity: bd.opacity };
      });
    } else if (spec.type === 'bars') {
      cfg.values = sliceArr(spec.values, a, b);
      cfg.labels = sliceArr(spec.labels, a, b);
    } else if (spec.type === 'spark') {
      cfg.values = sliceArr(spec.values, a, b);
    } else if (spec.type === 'kline') {
      ['dates', 'o', 'h', 'l', 'c', 'v'].forEach(function (k) { cfg[k] = sliceArr(spec[k], a, b); });
      if (spec.ma) {
        cfg.ma = {};
        for (var mk in spec.ma) cfg.ma[mk] = sliceArr(spec.ma[mk], a, b);
      }
      if (spec.ind) {
        cfg.ind = {};
        for (var ik in spec.ind) {
          var v = spec.ind[ik];
          if (Array.isArray(v)) cfg.ind[ik] = sliceArr(v, a, b);
          else { cfg.ind[ik] = {}; for (var jk in v) cfg.ind[ik][jk] = sliceArr(v[jk], a, b); }
        }
      }
    }
    cfg.tip = wrap(spec.tip) || wrap(defaultTip(spec, a, b));
    cfg.onHover = wrap(spec.onHover);
    if (spec.type === 'spark') cfg.dot = spec.dot !== false;
    return cfg;
  }

  /* 默认 tooltip：页面不写 tip 也能悬停读数 */
  function defaultTip(spec, a, b) {
    return function (j, vx) {
      var date = (vx && vx[j]) || (spec.xLabels && spec.xLabels[a + j]) || String(a + j);
      var html = '<div class="th">' + esc(date) + '</div>';
      var ss = (spec.series || []).filter(function (s) { return !s.hidden; });
      function row(label, val, color) {
        return '<div class="tr"><span class="lbl">' +
          (color ? '<span class="sw" style="background:' + color + '"></span>' : '') +
          esc(label) + '</span><b>' + val + '</b></div>';
      }
      if (spec.type === 'kline') {
        var o = spec.o[a + j], c = spec.c[a + j], h = spec.h[a + j], l = spec.l[a + j];
        html += row('开 / 收', fmtVal(o) + ' / ' + fmtVal(c));
        html += row('高 / 低', fmtVal(h) + ' / ' + fmtVal(l));
        html += row('成交量', fmtVal((spec.v || [])[a + j]));
      } else if (spec.type === 'bars' || spec.type === 'spark') {
        var v = (spec.values || [])[a + j];
        html += row(spec.unit || '数值', fmtVal(v));
      } else if (spec.type === 'bump') {
        ss.forEach(function (s) { html += row(s.name, '#' + fmtVal((s.ranks || [])[a + j]), s.color); });
      } else {
        ss.forEach(function (s) {
          var v = (s.values || [])[a + j];
          html += row(s.name, fmtVal(v) + (spec.unit ? ' ' + esc(spec.unit) : ''), s.color || cssv('--accent'));
        });
      }
      return html;
    };
  }

  /* 归一化组件能力：区间起点 = 100，区间/缩放切换后基线重算（只对可视窗口有效） */
  function applyNormalize(cfg, spec) {
    var base = (spec.normalize && spec.normalize.base) || 100;
    (cfg.series || []).forEach(function (s) {
      var v0 = null;
      for (var i = 0; i < (s.values || []).length; i++) if (isNum(s.values[i])) { v0 = +s.values[i]; break; }
      if (v0 === null || v0 === 0) return;
      s.values = (s.values || []).map(function (v) { return isNum(v) ? +(v / v0 * base).toFixed(2) : null; });
    });
    cfg.unit = '点（起点=' + base + '）';
    cfg.hlines = (cfg.hlines || []).concat([{ value: base, label: '起点 ' + base, color: 'var(--ink-4)' }]);
    if (!spec.tip) cfg.tip = defaultTipFrom(cfg);
    cfg.normalized = true;
  }

  /* 基于「切片后 cfg」的默认 tooltip（归一化图用它，读数与图形一致） */
  function defaultTipFrom(cfg) {
    return function (j, vx) {
      var html = '<div class="th">' + esc((vx && vx[j]) || j) + '</div>';
      (cfg.series || []).filter(function (s) { return !s.hidden; }).forEach(function (s) {
        html += '<div class="tr"><span class="lbl"><span class="sw" style="background:' +
          (s.color || cssv('--accent')) + '"></span>' + esc(s.name) + '</span><b>' +
          fmtVal((s.values || [])[j]) + (cfg.unit ? ' ' + esc(cfg.unit) : '') + '</b></div>';
      });
      return html;
    };
  }

  /* 统计窗口内缺失点（不补零、不连线） */
  function countMissing(spec, a, b) {
    var arrs = [];
    if (spec.type === 'bars' || spec.type === 'spark') arrs.push(spec.values || []);
    else if (spec.type === 'kline') arrs.push(spec.c || []);
    else (spec.series || []).forEach(function (s) { arrs.push(s.values || s.ranks || []); });
    var miss = 0, total = 0;
    arrs.forEach(function (v) {
      for (var i = a; i < b; i++) { total++; if (!isNum(v[i])) miss++; }
    });
    return { miss: miss, total: total };
  }

  function rangeOptions(spec) {
    return (spec.range && spec.range.options) || [];
  }
  function rangeByKey(spec, key) {
    var opts = rangeOptions(spec);
    for (var i = 0; i < opts.length; i++) if (opts[i].key === key) return opts[i];
    return opts[0] || null;
  }
  function rangeBounds(spec, key) {
    var N = dataLen(spec), opt = rangeByKey(spec, key);
    var n = opt && opt.n !== undefined ? opt.n : N;
    if (!isFinite(n) || n >= N) return [0, N];
    return [Math.max(0, N - n), N];
  }

  /* ---------- 组件外壳 ---------- */
  function buildShell(host, spec, inst) {
    host.classList.add('atlas-chart');
    host.dataset.chartType = spec.type;
    host.dataset.chartId = 'c' + (++chartSeq);
    host.innerHTML =
      '<div class="chart-bar">' +
        '<div class="chart-range seg" role="group" aria-label="时间范围"></div>' +
        '<div class="chart-zoom-state"><span class="chart-zoom-label">缩放</span>' +
          '<button type="button" class="btn mini chart-reset" hidden>复位</button></div>' +
      '</div>' +
      '<div class="chart-legend" role="group" aria-label="图例"></div>' +
      '<div class="chart-head"><h3></h3><p></p></div>' +
      '<div class="chart-canvas-wrap"><div class="chart-canvas"></div><div class="chart-brush" hidden></div></div>' +
      '<div class="chart-empty" hidden></div>' +
      '<div class="chart-foot"></div>' +
      '<div class="chart-note"></div>';
    inst.bar = compHost('.chart-bar', host);
    inst.rangeBox = compHost('.chart-range', host);
    inst.legendBox = compHost('.chart-legend', host);
    inst.canvasWrap = compHost('.chart-canvas-wrap', host);
    inst.canvas = compHost('.chart-canvas', host);
    inst.brush = compHost('.chart-brush', host);
    inst.emptyBox = compHost('.chart-empty', host);
    inst.foot = compHost('.chart-foot', host);
    inst.zoomLabel = compHost('.chart-zoom-label', host);
    inst.resetBtn = compHost('.chart-reset', host);
    compHost('.chart-head h3', host).textContent = spec.title || '';
    compHost('.chart-head p', host).textContent = spec.subtitle || '';
    compHost('.chart-note', host).textContent = spec.note || '';
    if (!spec.note) compHost('.chart-note', host).hidden = true;
  }

  function buildRangeUI(inst) {
    var spec = inst.spec, box = inst.rangeBox;
    var opts = rangeOptions(spec), N = dataLen(spec);
    box.innerHTML = '';
    if (!opts.length) { box.hidden = true; return; }
    box.hidden = false;
    opts.forEach(function (o) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'seg-btn'; b.dataset.rangeKey = o.key;
      b.textContent = o.label;
      var short = o.n !== undefined && isFinite(o.n) && o.n > N;
      if (short) {
        b.disabled = true; b.classList.add('na');
        b.title = '历史不足：可用 ' + N + ' 点，该窗口需要 ' + o.n + ' 点';
        b.dataset.reason = 'insufficient_history';
      }
      b.addEventListener('click', function () { inst.setRange(o.key); });
      box.appendChild(b);
    });
  }

  function buildLegendUI(inst) {
    var spec = inst.spec, box = inst.legendBox;
    var ss = spec.series || [];
    if (spec.legend === false || ss.length < 2 || spec.type === 'treemap') { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = '';
    ss.forEach(function (s) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'lg'; b.dataset.legend = s.name;
      b.setAttribute('aria-pressed', inst.state.hidden.has(s.name) ? 'false' : 'true');
      b.innerHTML = '<i style="background:' + (s.color || cssv('--accent')) + '"></i><span>' + esc(s.name) + '</span>';
      b.addEventListener('click', function () { inst.toggleLegend(s.name); });
      box.appendChild(b);
    });
  }

  function syncUI(inst, view, missing) {
    var spec = inst.spec, st = inst.state, host = inst.host;
    Array.prototype.forEach.call(inst.rangeBox.children, function (b) {
      b.classList.toggle('on', b.dataset.rangeKey === st.range);
      b.setAttribute('aria-pressed', b.dataset.rangeKey === st.range ? 'true' : 'false');
    });
    Array.prototype.forEach.call(inst.legendBox.children, function (b) {
      var off = st.hidden.has(b.dataset.legend);
      b.classList.toggle('off', off);
      b.setAttribute('aria-pressed', off ? 'false' : 'true');
    });
    var z = st.zoom;
    inst.zoomLabel.textContent = z ? '缩放 ' + (view.b - view.a) + ' 点' : '拖拽框选 / 滚轮缩放';
    inst.resetBtn.hidden = !z;
    inst.canvasWrap.classList.toggle('zoomable', spec.zoom !== false);

    host.dataset.range = st.range || 'none';
    host.dataset.zoom = z ? z[0] + '-' + z[1] : 'none';
    host.dataset.visible = view.a + '-' + view.b;
    host.dataset.hidden = Array.from(st.hidden).join(',');
    host.dataset.missing = String(missing.miss);
    host.dataset.points = String(view.b - view.a);

    var foot = [];
    if (spec.source) foot.push('◈ 来源 ' + esc(spec.source));
    if (spec.asof) foot.push('数据日期 ' + esc(spec.asof));
    if (spec.scope) foot.push('口径 ' + esc(spec.scope));
    if (spec.unit) foot.push('单位 ' + esc(spec.unit));
    if (missing.miss) foot.push(spec.missingNote || ('缺失 ' + missing.miss + ' 点（未补零 / 未连线）'));
    var insuff = Array.prototype.filter.call(inst.rangeBox.children, function (b) { return b.dataset.reason === 'insufficient_history'; });
    if (insuff.length) foot.push('历史不足：' + insuff.length + ' 档窗口超出可用 ' + dataLen(spec) + ' 点');
    inst.foot.innerHTML = foot.join(' · ');
    inst.foot.hidden = !foot.length;
  }

  function viewOf(inst) {
    var spec = inst.spec, st = inst.state;
    var rb = rangeBounds(spec, st.range);
    var a = rb[0], b = rb[1];
    if (st.zoom) { a = Math.max(a, st.zoom[0]); b = Math.min(b, st.zoom[1]); }
    if (b - a < 2) { a = rb[0]; b = rb[1]; }
    return { a: a, b: b, n: b - a, rangeStart: rb[0], rangeEnd: rb[1] };
  }

  function render(inst) {
    var spec = inst.spec, st = inst.state;
    if (!spec.type || !RENDERERS[spec.type]) throw new Error('AtlasChart.mount: 未知图型 ' + spec.type);
    var view = viewOf(inst);
    var missing = countMissing(spec, view.a, view.b);
    var empty = spec.empty || '暂无数据';
    var noData = spec.type === 'treemap' ? !(spec.items || []).length
      : (view.n <= 0 || (missing.total > 0 && missing.miss === missing.total));

    inst.canvasWrap.hidden = noData;
    inst.emptyBox.hidden = !noData;
    inst.emptyBox.textContent = empty;
    syncUI(inst, view, missing);
    if (noData) { inst.canvas.innerHTML = ''; return inst; }

    var cfg = sliceCfg(spec, view.a, view.b);
    if (spec.normalize) applyNormalize(cfg, spec);
    cfg.series = (cfg.series || []).map(function (s) {
      var o = Object.assign({}, s); o.hidden = st.hidden.has(s.name); return o;
    });
    if (!cfg.series.length) delete cfg.series;
    if (cfg.normalized && !spec.tip) cfg.tip = defaultTipFrom(cfg);

    if (spec.type === 'treemap') inst.canvas.style.height = (cfg.height || 320) + 'px';
    if (spec.type === 'spark') RENDERERS.spark(inst.canvas, cfg.values, cfg);
    else if (spec.type === 'treemap') RENDERERS.treemap(inst.canvas, spec.items || [], cfg);
    else RENDERERS[spec.type](inst.canvas, cfg);

    // 图例开关后重算坐标：底层 renderer 已按 hidden 过滤 series 并重算 y 轴，
    // 这里把「可见系列数」写进 dataset 供验收断言。
    inst.host.dataset.visibleSeries = String((cfg.series || []).filter(function (s) { return !s.hidden; }).length);
    inst.host.dataset.drawn = '1';
    return inst;
  }

  /* ---------- 缩放交互（统一组件能力，对所有时序图型生效） ---------- */
  function initZoom(inst) {
    var wrap = inst.canvasWrap, brush = inst.brush, st = inst.state;
    var dragging = false, x0 = 0, x1 = 0;

    function idxAt(clientX, view) {
      var r = wrap.getBoundingClientRect();
      var canvas = inst.canvas, ds = canvas.dataset;
      var n = view.n;
      if (n <= 1) return view.a;
      var plotW = +ds.plotW, padL = +ds.plotL, padR = +ds.plotR;
      var f;
      if (plotW > 0 && isFinite(padL) && isFinite(padR)) {
        // 真实绘图区：viewBox 按宽度等比缩放铺满 wrap，故 sx = r.width / plotW
        var iw = plotW - padL - padR;
        var sx = r.width / plotW;
        var px = (clientX - r.left) / sx;          // 换算到 viewBox 坐标
        if (ds.plotMode === 'band') {
          // 等宽槽位（K线/柱）：第 i 槽中心 padL + (i+0.5)*iw/n
          f = (px - padL) / iw * n - 0.5;
        } else {
          f = (px - padL) / iw * (n - 1);
        }
      } else {
        f = (clientX - r.left) / r.width * (n - 1);   // 兜底
      }
      return view.a + clamp(Math.round(f), 0, n - 1);
    }
    function brushBox() {
      var r = wrap.getBoundingClientRect();
      var left = Math.min(x0, x1) - r.left, w = Math.abs(x1 - x0);
      brush.style.left = left + 'px'; brush.style.width = w + 'px';
    }
    wrap.addEventListener('pointerdown', function (ev) {
      if (inst.spec.zoom === false || ev.button !== 0) return;
      dragging = true; x0 = x1 = ev.clientX;
      brush.hidden = false; brushBox();
    }, true);
    function onWinMove(ev) {
      if (!dragging) return;
      x1 = ev.clientX; brushBox();
    }
    function onWinUp() {
      if (!dragging) return;
      dragging = false; brush.hidden = true;
      if (Math.abs(x1 - x0) < 24) return;      // 点击/悬停交给底层处理
      var view = viewOf(inst);
      var i0 = idxAt(Math.min(x0, x1), view), i1 = idxAt(Math.max(x0, x1), view);
      if (i1 - i0 < 8) return;
      st.zoom = [i0, i1]; render(inst);
    }
    window.addEventListener('pointermove', onWinMove);
    window.addEventListener('pointerup', onWinUp);
    inst._zoomCleanup = function () {
      window.removeEventListener('pointermove', onWinMove);
      window.removeEventListener('pointerup', onWinUp);
    };
    wrap.addEventListener('wheel', function (ev) {
      if (inst.spec.zoom === false) return;
      ev.preventDefault();
      var view = viewOf(inst);
      var center = idxAt(ev.clientX, view);
      var k = ev.deltaY > 0 ? 1.25 : 0.8;
      var half = Math.max(8, Math.round(view.n / 2 * k));
      var a = clamp(center - half, view.rangeStart, view.rangeEnd);
      var b = clamp(center + half, view.rangeStart, view.rangeEnd);
      if (b - a < 8) return;
      st.zoom = [a, b]; render(inst);
    }, { passive: false });
    wrap.addEventListener('dblclick', function () {
      if (inst.spec.zoom === false || !st.zoom) return;
      st.zoom = null; render(inst);
    });
    inst.resetBtn.addEventListener('click', function () { st.zoom = null; render(inst); });
  }

  /* ---------- 实例 ---------- */
  function mount(host, spec) {
    if (typeof host === 'string') host = document.querySelector(host);
    if (!host) throw new Error('AtlasChart.mount: host 不存在');
    if (host.__atlasChart) host.__atlasChart.destroy();

    var spec2 = Object.assign({}, spec);
    var inst = {
      host: host, spec: spec2, state: { range: null, zoom: null, hidden: new Set() },
      render: function () { return render(inst); },
      setRange: function (key) {
        if (!rangeByKey(spec2, key)) return inst;
        inst.state.range = key; inst.state.zoom = null; return render(inst);
      },
      toggleLegend: function (name) {
        var ss = spec2.series || [];
        if (ss.length < 2) return inst;
        if (inst.state.hidden.has(name)) inst.state.hidden.delete(name);
        else {
          if (inst.state.hidden.size >= ss.length - 1) return inst;   // 至少保留 1 条
          inst.state.hidden.add(name);
        }
        return render(inst);
      },
      zoomTo: function (i0, i1) {
        var view = viewOf(inst);
        i0 = clamp(i0, view.rangeStart, view.rangeEnd);
        i1 = clamp(i1, view.rangeStart, view.rangeEnd);
        if (i1 - i0 < 8) return inst;
        inst.state.zoom = [i0, i1]; return render(inst);
      },
      resetZoom: function () { inst.state.zoom = null; return render(inst); },
      setData: function (next) {
        inst.spec = Object.assign({}, inst.spec, next);
        inst.state.zoom = null;
        // 换数据时外壳文案也要跟着换（页面不需要手动改 DOM）
        var h = compHost('.chart-head h3', host), p = compHost('.chart-head p', host);
        if (h) h.textContent = inst.spec.title || '';
        if (p) p.textContent = inst.spec.subtitle || '';
        var note = compHost('.chart-note', host);
        if (note) { note.textContent = inst.spec.note || ''; note.hidden = !inst.spec.note; }
        if (inst.state.range && !rangeByKey(inst.spec, inst.state.range)) {
          var o = rangeOptions(inst.spec)[0];
          inst.state.range = o ? o.key : 'all';
        }
        inst.state.hidden = new Set();
        buildRangeUI(inst); buildLegendUI(inst);
        return render(inst);
      },
      destroy: function () {
        var k = instances.indexOf(inst); if (k >= 0) instances.splice(k, 1);
        if (watching.has(inst.canvas)) { watching.delete(inst.canvas); if (ro) ro.unobserve(inst.canvas); }
        if (inst._zoomCleanup) { inst._zoomCleanup(); inst._zoomCleanup = null; }
        host.innerHTML = ''; delete host.__atlasChart;
      }
    };
    host.__atlasChart = inst;
    buildShell(host, spec2, inst);
    buildRangeUI(inst);
    buildLegendUI(inst);
    var opts = rangeOptions(spec2), N = dataLen(spec2);
    var def = (spec2.range && spec2.range.default) || (opts[0] && opts[0].key) || 'all';
    var chosen = rangeByKey(spec2, def);
    if (chosen && chosen.n !== undefined && isFinite(chosen.n) && chosen.n > N) {
      var usable = opts.filter(function (o) { return o.n === undefined || !isFinite(o.n) || o.n <= N; });
      def = (usable.length ? usable[usable.length - 1] : opts[opts.length - 1]).key;
    }
    inst.state.range = def;
    initZoom(inst);
    instances.push(inst);
    return render(inst);
  }

  global.AtlasChart = {
    /* 底层 renderer：数据驱动 API 冻结，与原型一致 */
    line: lineChart, bars: barChart, spark: sparkline, treemap: treemap, bump: bumpChart,
    kline: klineChart,
    /* 组件层：新页面统一入口 */
    mount: mount, create: mount,
    registry: function () { return instances.slice(); },
    version: '2.0-step2b',
    colors: colors, palette: palette, showTip: showTip, hideTip: hideTip,
    refreshAll: function () {
      instances.forEach(function (i) { render(i); });
      watching.forEach(function (h) { if (h.__render && !h.closest('.atlas-chart')) h.__render(); });
    },
    fmt: {
      num: function (v, d) { if (v === null || v === undefined || !isFinite(v)) return '—'; return Number(v).toLocaleString('zh-CN', { minimumFractionDigits: d === undefined ? 2 : d, maximumFractionDigits: d === undefined ? 2 : d }); },
      pct: function (v, d) { if (v === null || v === undefined || !isFinite(v)) return '—'; var x = Number(v); return (x > 0 ? '+' : '') + x.toFixed(d === undefined ? 2 : d) + '%'; },
      sign: function (v) { return v === null || v === undefined || !isFinite(v) ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : 'flat'); },
      short: function (v) { if (v === null || v === undefined) return '—'; var a = Math.abs(v); if (a >= 1e8) return (v / 1e8).toFixed(2) + '亿'; if (a >= 1e4) return (v / 1e4).toFixed(1) + '万'; return String(Math.round(v)); }
    }
  };
})(window);
