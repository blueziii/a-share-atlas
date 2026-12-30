/* ============================================================
   A股图鉴 · 统一指标解释（V1.0）
   数据来自页面前端注入的 window.ATLAS_GUIDE（Python: glossary.py）。
   提供：AtlasGuide.pop() 生成「七件套」说明；专业模式开关（localStorage 'atlas-pro'）。
   ============================================================ */
(function () {
  'use strict';
  var G = window.ATLAS_GUIDE || {};

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }
  function md(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>'); }
  function fmtv(v) { return v == null || v === '' ? '—' : String(v); }

  /** 「七件套」说明：指标名称 / 当前数值 / 状态描述 / 通俗解释 / 能说明什么 / 不能说明什么 / 数据来源和口径 */
  function pop(key, opts) {
    opts = opts || {};
    var g = G[key];
    if (!g) return '';
    return '<details class="gi' + (opts.cls ? ' ' + esc(opts.cls) : '') + '">'
      + '<summary><span class="gi-mark" aria-hidden="true">i</span>'
      + '<span>' + esc(opts.label || g.name) + '</span></summary>'
      + '<div class="gi-body">'
      + '<dl class="gi-kv">'
      + '<div><dt>指标名称</dt><dd>' + esc(g.name) + '</dd></div>'
      + '<div><dt>当前数值</dt><dd>' + esc(fmtv(opts.value)) + '</dd></div>'
      + '<div><dt>状态描述</dt><dd>' + esc(fmtv(opts.state)) + '</dd></div>'
      + '</dl>'
      + '<p class="gi-what">' + md(g.what) + '</p>'
      + '<div class="gi-boundary">'
      + '<p><b>能说明什么</b>' + md(g.can) + '</p>'
      + '<p><b>不能说明什么</b>' + md(g.cannot) + '</p>'
      + '</div>'
      + '<p class="gi-src"><b>数据来源 / 口径</b>' + md(g.source) + '；' + esc(g.caliber) + '</p>'
      + '</div></details>';
  }

  /** 当前值 + 状态 的小徽标（可选） */
  function mark(key, value, state) {
    return '<span class="gi-inline" data-guide-key="' + esc(key) + '">' + esc(fmtv(value))
      + (state ? ' <i>' + esc(state) + '</i>' : '') + '</span>';
  }

  // ---- 专业模式（全局偏好）：html[data-pro="1"] 时显示 .pro-only ----
  var pro = false;
  try { pro = localStorage.getItem('atlas-pro') === '1'; } catch (e) {}
  try { document.documentElement.setAttribute('data-pro', pro ? '1' : '0'); } catch (e) {}

  function syncPro() {
    var b = document.getElementById('proToggle');
    if (!b) return;
    var on = document.documentElement.getAttribute('data-pro') === '1';
    b.textContent = on ? '专业模式 · 开' : '专业模式';
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.title = on ? '点击关闭专业模式（隐藏统计口径与验证说明）' : '打开专业模式：显示统计口径、验证结果与参数';
  }
  function bindPro() {
    syncPro();
    var b = document.getElementById('proToggle');
    if (!b) return;
    b.addEventListener('click', function () {
      var next = document.documentElement.getAttribute('data-pro') === '1' ? '0' : '1';
      try { localStorage.setItem('atlas-pro', next === '1' ? '1' : '0'); } catch (e) {}
      document.documentElement.setAttribute('data-pro', next);
      syncPro();
      try { window.dispatchEvent(new CustomEvent('atlas-pro-change', { detail: { on: next === '1' } })); } catch (e) {}
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindPro);
  else bindPro();

  window.AtlasGuide = {
    G: G,
    pop: pop,
    mark: mark,
    has: function (k) { return !!G[k]; },
    pro: function () { return document.documentElement.getAttribute('data-pro') === '1'; }
  };
})();
