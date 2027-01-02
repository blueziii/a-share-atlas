/* ==========================================================================
   A股图鉴 · v4 正式版 — shell 公共脚本
   主题 / 导航 / 搜索 / toast / 术语气泡 / 页面就绪钩子
   与原型不同：切主题走 AtlasChart.refreshAll() 无刷新重绘（不 location.reload）
   ========================================================================== */
(function (global) {
  'use strict';

  var UI = global.AtlasUI;
  var F = global.AtlasChart.fmt;
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  /* ---- theme ---- */
  function applyTheme(t, redraw) {
    if (t === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('atlas3-theme', t); } catch (e) {}
    var btn = $('#themeBtn');
    if (btn) { btn.textContent = t === 'dark' ? '☀ 昼' : '☾ 夜'; btn.setAttribute('aria-pressed', t === 'dark' ? 'true' : 'false'); }
    document.documentElement.dataset.themeName = t;
    if (redraw && global.AtlasChart && global.AtlasChart.refreshAll) global.AtlasChart.refreshAll();
  }
  function initTheme() {
    var t = 'light';
    // 旧键 atlas-theme 幂等迁移到 atlas3-theme（不删旧键）
    try {
      t = localStorage.getItem('atlas3-theme') || localStorage.getItem('atlas-theme') || 'light';
      if (!localStorage.getItem('atlas3-theme') && localStorage.getItem('atlas-theme')) localStorage.setItem('atlas3-theme', t);
    } catch (e) {}
    applyTheme(t, false);
    var btn = $('#themeBtn');
    if (btn) btn.addEventListener('click', function () {
      applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark', true);
    });
  }

  /* ---- 导航当前项 ---- */
  function initNav() {
    var page = document.body.dataset.page || '';
    // 研究子页（估值/行业/资金/形态/阶段）共用侧栏「研究」入口
    var navKey = ['valuation', 'industry', 'flow', 'patterns', 'regimes'].indexOf(page) >= 0 ? 'research' : page;
    $$('.nav a, .tabbar a').forEach(function (a) {
      if (a.dataset.nav === navKey) { a.classList.add('on'); a.setAttribute('aria-current', 'page'); }
    });
  }

  /* ---- 搜索（顶栏全局选股：联想列表 → 个股交易台） ----
     数据 /stock/api/stocks（A股+美股清单，进程内缓存一次）；
     只接管顶栏 #shellQ，页内搜索框（形态页 #pQ / 自选 #wQ）仍由各自页面处理。 */
  var searchStocks = null, searchLoading = null, sugIdx = -1;

  function normCode(v) {
    var s = String(v || '').trim().toLowerCase().replace(/[\s.]/g, '');
    if (/^(sh|sz|bj|us)[a-z0-9\-]+$/.test(s)) return s;
    if (/^\d{6}$/.test(s)) {
      // 6 位裸数字 → 按首位补交易所前缀（600519→sh、000001→sz、430047→bj）
      var c0 = s[0];
      if (c0 === '6' || c0 === '9') return 'sh' + s;
      if (c0 === '0' || c0 === '2' || c0 === '3') return 'sz' + s;
      if (c0 === '4' || c0 === '8') return 'bj' + s;
      return s;
    }
    return s;
  }

  function loadStocks() {
    if (searchStocks) return Promise.resolve(searchStocks);
    if (searchLoading) return searchLoading;
    searchLoading = fetch('/stock/api/stocks', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (j) {
        searchStocks = (j && (j.stocks || j.rows)) || [];
        searchLoading = null;
        return searchStocks;
      })
      .catch(function (e) {
        searchLoading = null;
        UI.toast('股票清单加载失败：' + e.message);
        return [];
      });
    return searchLoading;
  }

  function matchStocks(q, list) {
    var nq = normCode(q);
    var exact = [], head = [], rest = [];
    for (var i = 0; i < list.length; i++) {
      var s = list[i], code = String(s.code || '').toLowerCase();
      var name = String(s.name || '');
      if (code === nq || code === q.toLowerCase()) exact.push(s);
      else if (code.indexOf(nq) >= 0 || code.indexOf(q.toLowerCase()) >= 0) head.push(s);
      else if (name.indexOf(q) >= 0) rest.push(s);
      if (exact.length + head.length + rest.length >= 40) break;
    }
    return exact.concat(head, rest).slice(0, 8);
  }

  function gotoStock(s) {
    location.href = '/stock/?code=' + encodeURIComponent(s.code);
  }

  function initSearch() {
    var inp = $('#shellQ'), box = $('#shellSug'), wrap = $('#shellSearch');
    if (!inp || !box) return;

    function closeSug() {
      box.classList.remove('on'); box.innerHTML = ''; sugIdx = -1;
      inp.setAttribute('aria-expanded', 'false');
    }
    function renderSug() {
      var q = inp.value.trim();
      if (!q) { closeSug(); return; }
      loadStocks().then(function (list) {
        if (inp.value.trim() !== q) return;   // 过期响应
        var hits = matchStocks(q, list);
        if (!hits.length) {
          box.innerHTML = '<li class="empty" role="option">未找到「' + UI.esc(q) + '」· 试试代码如 300979 或名称如 茅台</li>';
          box.classList.add('on'); sugIdx = -1;
          inp.setAttribute('aria-expanded', 'true');
          return;
        }
        box.innerHTML = hits.map(function (s, i) {
          var mkt = s.market === 'us' ? '美股' : 'A股';
          return '<li role="option" data-i="' + i + '" id="shellSug-' + i + '">' +
            '<b>' + UI.esc(s.name || s.code) + '</b>' +
            '<span class="code">' + UI.esc(s.code) + '</span>' +
            '<span class="mkt">' + mkt + '</span></li>';
        }).join('');
        box.classList.add('on'); sugIdx = 0;
        inp.setAttribute('aria-expanded', 'true');
        inp.setAttribute('aria-activedescendant', 'shellSug-0');
        $$('#shellSug li[data-i]').forEach(function (li) {
          li.addEventListener('mousedown', function (ev) {
            ev.preventDefault();   // 防 input blur 先关掉列表
            gotoStock(hits[+li.dataset.i]);
          });
        });
        box._hits = hits;
      });
    }
    function paintIdx() {
      $$('#shellSug li[data-i]').forEach(function (li, i) {
        li.classList.toggle('sel', i === sugIdx);
      });
      if (sugIdx >= 0) inp.setAttribute('aria-activedescendant', 'shellSug-' + sugIdx);
    }

    inp.addEventListener('input', renderSug);
    inp.addEventListener('focus', function () { if (inp.value.trim()) renderSug(); });
    inp.addEventListener('keydown', function (ev) {
      var hits = box._hits || [];
      if (ev.key === 'ArrowDown' && hits.length) {
        ev.preventDefault(); sugIdx = (sugIdx + 1) % hits.length; paintIdx();
      } else if (ev.key === 'ArrowUp' && hits.length) {
        ev.preventDefault(); sugIdx = (sugIdx - 1 + hits.length) % hits.length; paintIdx();
      } else if (ev.key === 'Escape') {
        closeSug(); inp.blur();
      } else if (ev.key === 'Enter') {
        ev.preventDefault();
        var q = inp.value.trim(); if (!q) return;
        if (hits.length && sugIdx >= 0) { gotoStock(hits[sugIdx]); return; }
        loadStocks().then(function (list) {
          var h = matchStocks(q, list);
          if (h.length) gotoStock(h[0]);
          else UI.toast('未找到「' + q + '」· 试试代码如 300979 或名称如 茅台');
        });
      }
    });
    document.addEventListener('click', function (ev) {
      if (wrap && !wrap.contains(ev.target)) closeSug();
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
        ev.preventDefault(); inp.focus(); inp.select();
      }
    });
  }

  /* ---- 页面钩子 ---- */
  function ready(fn) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fn);
    else fn();
  }

  global.Atlas = {
    $: $, $$: $$, F: F, UI: UI,
    toast: function (m) { UI.toast(m); },
    qs: function (name) {
      var m = new RegExp('[?&]' + name + '=([^&]+)').exec(location.search);
      return m ? decodeURIComponent(m[1]) : null;
    },
    pctSpan: function (v, d) { return '<span class="' + F.sign(v) + '">' + F.pct(v, d === undefined ? 2 : d) + '</span>'; },
    fmtDate: function (d) { return String(d || '').slice(5).replace('-', '/'); },
    applyTheme: applyTheme, ready: ready
  };

  ready(function () {
    initTheme();
    initNav();
    initSearch();
    UI.initGloss();
    if (typeof global.onAtlasReady === 'function') global.onAtlasReady();
  });
})(window);
