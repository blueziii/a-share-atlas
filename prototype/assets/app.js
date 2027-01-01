/* A股图鉴 · Atlas — 原型公共脚本：主题、导航、toast、通用格式 */
(function () {
  'use strict';

  var F = AtlasChart.fmt;

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]; }); }
  function cls(v) { return F.sign(v); }

  /* ---- toast ---- */
  var toastTimer = null;
  function toast(msg) {
    var el = $('#toast');
    if (!el) { el = document.createElement('div'); el.id = 'toast'; el.className = 'toast'; document.body.appendChild(el); }
    el.textContent = msg; el.classList.add('on');
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el.classList.remove('on'); }, 2200);
  }

  /* ---- theme ---- */
  function applyTheme(t) {
    if (t === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('atlas3-theme', t); } catch (e) {}
    var btn = $('#themeBtn');
    if (btn) { btn.textContent = t === 'dark' ? '☀ 昼' : '☾ 夜'; btn.setAttribute('aria-pressed', t === 'dark' ? 'true' : 'false'); }
  }
  function initTheme() {
    var t = 'light';
    try { t = localStorage.getItem('atlas3-theme') || 'light'; } catch (e) {}
    applyTheme(t);
    var btn = $('#themeBtn');
    if (btn) btn.addEventListener('click', function () {
      t = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(t);
      // 原型：图表用 CSS 变量取色，主题切换后整页重载以重绘（正式版会做无刷新重绘）
      try { location.reload(); } catch (e) {}
    });
  }

  /* ---- placeholder nav ---- */
  function initSoon() {
    $$('[data-soon]').forEach(function (a) {
      a.addEventListener('click', function (ev) {
        ev.preventDefault();
        toast('原型阶段：' + (a.getAttribute('data-soon') || '该入口') + ' 在正式版 P5 重建');
      });
    });
  }

  /* ---- search ---- */
  function initSearch() {
    $$('.searchbox input').forEach(function (inp) {
      inp.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter') {
          var v = inp.value.trim();
          if (!v) return;
          if (document.body.getAttribute('data-page') === 'market') location.href = 'stock.html';
          else toast('原型只含 贵州茅台 的个股详情');
        }
      });
    });
  }

  /* ---- helpers ---- */
  function qs(name) {
    var m = new RegExp('[?&]' + name + '=([^&]+)').exec(location.search);
    return m ? decodeURIComponent(m[1]) : null;
  }
  function pctSpan(v, d) { return '<span class="' + cls(v) + '">' + F.pct(v, d === undefined ? 2 : d) + '</span>'; }
  function fmtDate(d) { return String(d || '').slice(5).replace('-', '/'); }

  window.Atlas = { $: $, $$: $$, esc: esc, cls: cls, toast: toast, qs: qs, pctSpan: pctSpan, fmtDate: fmtDate, F: F };

  document.addEventListener('DOMContentLoaded', function () {
    initTheme();
    initSoon();
    initSearch();
  });
})();
