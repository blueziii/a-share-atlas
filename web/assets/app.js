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
    $$('[data-soon]').forEach(function (a) {
      a.addEventListener('click', function (ev) {
        ev.preventDefault();
        UI.toast('「' + (a.getAttribute('data-soon') || '该入口') + '」将在后续页面阶段开放');
      });
    });
  }

  /* ---- 搜索（地基阶段只做输入与提示，不做跳转） ---- */
  function initSearch() {
    $$('.searchbox input').forEach(function (inp) {
      inp.addEventListener('keydown', function (ev) {
        if (ev.key !== 'Enter') return;
        var v = inp.value.trim();
        if (!v) return;
        UI.toast('搜索「' + v + '」：个股页接入在 Step 3');
      });
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
        var inp = $('.searchbox input'); if (inp) { ev.preventDefault(); inp.focus(); }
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
