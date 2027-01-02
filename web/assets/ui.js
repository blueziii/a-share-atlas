/* ==========================================================================
   A股图鉴 · v4 正式版 — UI 组件 helper（零依赖）
   与图表组件一样：页面只写配置，不重复造控件 DOM/事件。
   ========================================================================== */
(function (global) {
  'use strict';

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }
  /* 外链白名单：只放行 http/https 与站内相对路径，拦 javascript:/data: 等协议 */
  function safeUrl(u) {
    var s = String(u == null ? '' : u).trim();
    if (!s) return '#';
    if (/^https?:\/\//i.test(s)) return s;
    if (s.charAt(0) === '/' && s.charAt(1) !== '/') return s;   // 站内绝对路径（排除 // 协议相对外链）
    return '#';
  }
  function el(tag, attrs, parent) {
    var n = document.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k === 'html') n.innerHTML = attrs[k];
      else if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    }
    if (parent) parent.appendChild(n);
    return n;
  }

  /* ---- 分段按钮组：options [{key,label,disabled,title}] ---- */
  function seg(host, options, onChange, value) {
    if (typeof host === 'string') host = $(host);
    if (!host) return null;
    host.classList.add('seg');
    host.setAttribute('role', 'group');
    host.innerHTML = '';
    var current = value || (options[0] && options[0].key);
    options.forEach(function (o) {
      var b = el('button', { type: 'button', 'data-v': o.key, text: o.label }, host);
      if (o.disabled) { b.disabled = true; b.classList.add('na'); }
      if (o.title) b.title = o.title;
      b.classList.toggle('on', o.key === current);
      b.setAttribute('aria-pressed', o.key === current ? 'true' : 'false');
      b.addEventListener('click', function () {
        if (o.disabled) return;
        current = o.key;
        $$('button', host).forEach(function (x) {
          x.classList.toggle('on', x.dataset.v === current);
          x.setAttribute('aria-pressed', x.dataset.v === current ? 'true' : 'false');
        });
        if (onChange) onChange(current, o);
      });
    });
    return {
      get: function () { return current; },
      set: function (k) {
        current = k;
        $$('button', host).forEach(function (x) {
          x.classList.toggle('on', x.dataset.v === current);
          x.setAttribute('aria-pressed', x.dataset.v === current ? 'true' : 'false');
        });
        return k;
      }
    };
  }

  /* ---- 标签页 ---- */
  function tabs(host, options, onChange, value) {
    if (typeof host === 'string') host = $(host);
    if (!host) return null;
    host.classList.add('ui-tabs');
    host.innerHTML = '';
    var current = value || options[0].key;
    options.forEach(function (o) {
      var b = el('button', { type: 'button', 'data-v': o.key, text: o.label }, host);
      b.classList.toggle('on', o.key === current);
      b.addEventListener('click', function () {
        current = o.key;
        $$('button', host).forEach(function (x) { x.classList.toggle('on', x.dataset.v === current); });
        if (onChange) onChange(current, o);
      });
    });
    return { get: function () { return current; } };
  }

  /* ---- 表格：cols [{key,label,fmt}] ---- */
  function table(host, cols, rows, caption) {
    if (typeof host === 'string') host = $(host);
    if (!host) return null;
    host.innerHTML = '';
    var wrap = el('div', { class: 'ui-table-wrap' }, host);
    var t = el('table', { class: 'ui-table' }, wrap);
    if (caption) el('caption', { text: caption, style: 'text-align:left;font-size:11px;color:var(--ink-4);padding-bottom:6px' }, t);
    var th = el('thead', {}, t), tr = el('tr', {}, th);
    cols.forEach(function (c) { el('th', { text: c.label, scope: 'col' }, tr); });
    var tb = el('tbody', {}, t);
    rows.forEach(function (r) {
      var line = el('tr', {}, tb);
      cols.forEach(function (c) {
        var v = r[c.key];
        el('td', { html: c.fmt ? c.fmt(v, r) : esc(v == null ? '—' : v) }, line);
      });
    });
    return t;
  }

  /* ---- 读数条 ---- */
  function kpis(host, items) {
    if (typeof host === 'string') host = $(host);
    if (!host) return null;
    host.classList.add('ui-kpis');
    host.innerHTML = '';
    items.forEach(function (it) {
      var d = el('div', { class: 'ui-kpi' }, host);
      el('div', { class: 'k', text: it.k }, d);
      el('div', { class: 'v ' + (it.cls || ''), text: it.v }, d);
      if (it.s) el('div', { class: 's', text: it.s }, d);
    });
    return host;
  }

  /* ---- toast ---- */
  var toastTimer = null;
  function toast(msg) {
    var t = $('#toast');
    if (!t) { t = el('div', { id: 'toast', class: 'toast' }, document.body); }
    t.textContent = msg; t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('on'); }, 2200);
  }

  /* ---- 术语气泡：data-gloss="词" + 可选 data-gloss-text ---- */
  var GLOSS = {
    '市场温度': '上涨家数占比：面板 5,149 只样本里当天上涨的比例。只是描述当天广度，不是综合指数，也不含权重推断。',
    '归一化': '把所选区间第一个共同交易日的收盘价记为 100，其后按涨跌幅换算。只对所选区间有效。',
    '历史分位': '当前估值在过去 N 年（5/10 年）月度序列里所处的位置，0–100。窗口不足时显示「历史不足」，不给分位值。',
    '缺失': '数据缺失时不补零、不跨缺口连线，图上断开，读数显示「—」，图脚写明缺失点数。',
    '描述性经验阈值': '65% / 35% 只是历史描述用的经验刻度，不是概率、模型或预测。',
    '口径': '样本范围与计算方式。不同口径（如面板 5,149 只 vs 全市场快照 5,586 只）分开显示，不并线、不进均线。'
  };
  function initGloss() {
    var pop = $('.ui-gloss-pop');
    if (!pop) pop = el('div', { class: 'ui-gloss-pop', hidden: '' }, document.body);
    function resolveGloss(key) {
      var G = global.ATLAS_GLOSS || {};
      if (G[key]) { var e = G[key]; return e.name + '：' + e.what + (e.cannot ? '（' + e.cannot + '）' : ''); }
      // 按中文名模糊匹配全量词条
      for (var id in G) { if (G[id].name && G[id].name.indexOf(key) >= 0) { var f = G[id]; return f.name + '：' + f.what + (f.cannot ? '（' + f.cannot + '）' : ''); } }
      return GLOSS[key] || key;
    }
    function show(node, ev) {
      var key = node.getAttribute('data-gloss');
      var txt = node.getAttribute('data-gloss-text') || resolveGloss(key);
      pop.textContent = txt; pop.hidden = false;
      var r = node.getBoundingClientRect();
      var x = Math.min(window.innerWidth - 310, Math.max(8, r.left));
      var y = r.bottom + 8;
      if (y + pop.offsetHeight > window.innerHeight - 8) y = r.top - pop.offsetHeight - 8;
      pop.style.left = x + 'px'; pop.style.top = Math.max(8, y) + 'px';
    }
    function hide() { pop.hidden = true; }
    $$('[data-gloss]').forEach(function (n) {
      if (n._glossBound) return;   // 幂等：多页多次调用 initGloss 不重复绑定
      n._glossBound = true;
      n.classList.add('ui-gloss');
      if (!n.getAttribute('tabindex')) n.setAttribute('tabindex', '0');
      n.addEventListener('pointerenter', function (e) { show(n, e); });
      n.addEventListener('focus', function (e) { show(n, e); });
      n.addEventListener('pointerleave', hide);
      n.addEventListener('blur', hide);
    });
  }

  global.AtlasUI = {
    $: $, $$: $$, el: el, esc: esc, safeUrl: safeUrl,
    seg: seg, tabs: tabs, table: table, kpis: kpis, toast: toast,
    initGloss: initGloss, GLOSS: GLOSS
  };
})(window);
