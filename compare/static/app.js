'use strict';
/* ============================================================
   形态对比 · 前端
   选股 → 选窗口（拖动 / 快捷 / 平移 / 键盘）→ 对照 → 研究档案
   ============================================================ */

const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const VIEW = { W: 1280, H: 430, PAD: { l: 64, r: 64, t: 20, b: 34 } };
const _cv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const _cva = (n, a) => `rgba(${_cv(n)}, ${a})`;
const COL = {
  bg: _cv('--chart-bg') || '#faf6ea',
  up: _cv('--up') || '#be3627',
  down: _cv('--down') || '#0b7a63',
  path: _cv('--violet') || '#5b4a9e',
  pathSoft: _cv('--violet-soft') || '#8d7cc0',
  band: _cv('--c-band') || '#5b4a9e',
  alt: _cv('--violet-soft') || '#8d7cc0',
  accent: _cv('--accent') || '#1f4b8c',
  gold: _cv('--gold') || '#8a671c',
  grid: _cva('--ink-rgb', '.075'),
  gridStrong: _cva('--ink-rgb', '.13'),
  axis: _cva('--ink-rgb', '.46'),
  axisFaint: _cva('--ink-rgb', '.30'),
  text: _cv('--text') || '#191713',
  bandText: _cv('--c-band-text') || '#4a3b8c',
  legendBg: _cv('--c-legend-bg') || '#faf6ea'
};
const DIMS = [
  ['price', '价形'], ['vol', '量能'], ['amp', '振幅'],
  ['kdj', 'KDJ'], ['macd', 'MACD'], ['mkt', '大盘']
];
const _gp = (k, o) => (window.AtlasGuide ? AtlasGuide.pop(k, o) : '');

let STOCKS = [], CUR = null, PERIOD = 'w';
let OV = null, SEL = { i0: 0, i1: 0 }, H = 26;
let ANALOG = null, TREND = null;
let SEQ = 0;
let PICKER_GEOM = null, dragging = false, dragFrom = 0;
let DRAG_START_SEL = null;
let CHART_INFO = null;
let URLQ = new URLSearchParams(location.search);
let APPLY_URL = true;
const ATLAS_CTX_KEY = 'atlas_last_stock_v1';
const LS = readJson('ssim_last', {});
let PENDING_SEL = null, PENDING_H = null;
let SUG_IDX = -1, SUG_ITEMS = [];
function codeMarket(code) { return String(code || '').startsWith('us') ? 'us' : 'cn'; }
let SAVED = readJson('ssim_saved_v1', []);
if (!Array.isArray(SAVED)) SAVED = [];
let TOAST_TIMER = null;

/* 单端口挂载（/compare/…）时，把 /api/... 请求自动带上 /compare 前缀 */
(function () {
  if (!/^\/compare(\/|$)/.test(location.pathname)) return;
  const of = window.fetch.bind(window);
  window.fetch = (u, o) => (typeof u === 'string' && u.indexOf('/api/') === 0)
    ? of('/compare' + u, o) : of(u, o);
})();

function readJson(key, fallback) {
  try {
    const v = JSON.parse(localStorage.getItem(key) || 'null');
    return v == null ? fallback : v;
  } catch (e) { return fallback; }
}
function writeJson(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}
function fmtPct(x, nd) {
  if (x == null || !Number.isFinite(Number(x))) return '—';
  nd = (nd == null) ? 1 : nd;
  const n = Number(x);
  return (n > 0 ? '+' : '') + n.toFixed(nd) + '%';
}
function fmtPrice(x) {
  if (x == null || !Number.isFinite(Number(x))) return '—';
  const n = Number(x);
  return n.toFixed(Math.abs(n) < 100 ? 2 : 1);
}
function fmtAxis(x) {
  if (x == null || !Number.isFinite(Number(x))) return '—';
  const n = Number(x);
  return n.toFixed(n < 20 ? 2 : 1);
}
function fmtVol(v) {
  if (v == null || !Number.isFinite(Number(v))) return '—';
  const n = Number(v);
  if (n >= 1e8) return (n / 1e8).toFixed(2) + '亿';
  if (n >= 1e4) return (n / 1e4).toFixed(1) + '万';
  return n.toFixed(0);
}
function mktOf(code) { return String(code || '').slice(0, 2).toUpperCase(); }
function periodCN(p) { return ({ d: '日线', w: '周线', m: '月线' })[p] || p; }
function unitOf(p) { return ({ d: '天', w: '周', m: '月' })[p] || ''; }
function plainCode(code) { return String(code || '').slice(2); }

function toast(msg) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = msg;
  el.classList.add('on');
  clearTimeout(TOAST_TIMER);
  TOAST_TIMER = setTimeout(() => el.classList.remove('on'), 2300);
}

function syncUrl() {
  if (!CUR || !OV) return;
  try {
    const u = new URL(location.href);
    u.searchParams.set('code', CUR.code);
    u.searchParams.set('period', PERIOD);
    u.searchParams.set('i0', SEL.i0);
    u.searchParams.set('i1', SEL.i1);
    u.searchParams.set('H', H);
    history.replaceState(null, '', u.toString());
    writeJson('ssim_last', { code: CUR.code, period: PERIOD, H: H });
    writeJson(ATLAS_CTX_KEY, { code: CUR.code, name: CUR.name, market: codeMarket(CUR.code), period: PERIOD, via: 'compare' });
    updateStockNav();
  } catch (e) {}
}

function updateStockNav() {
  if (!CUR) return;
  const href = '/stock/?code=' + encodeURIComponent(CUR.code) + '&period=' + encodeURIComponent(PERIOD);
  $$('.topnav a[href^="/stock"]').forEach(a => a.setAttribute('href', href));
}
function readAtlasCtx() {
  const c = readJson(ATLAS_CTX_KEY, null);
  return c && c.code ? c : null;
}

function setSegUI() {
  $$('#segP button').forEach(b => {
    const on = b.dataset.v === PERIOD;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

function loadingHtml(msg, sub) {
  return `<div class="loading" role="status"><div class="loading-mark" aria-hidden="true"></div><div>${esc(msg)}</div><small>${esc(sub || 'LOADING')}</small></div>`;
}
function errorHtml(msg) {
  return `<div class="error-state"><b>读取失败</b> · ${esc(msg)}</div>`;
}

async function jget(u) {
  const r = await fetch(u);
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}

/* ---------------- 小走势线 ---------------- */
function sparkSvg(vals) {
  if (!vals || vals.length < 2) return '';
  const W = 200, HH = 34, p = 4;
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const rng = (hi - lo) || 1;
  const X = i => p + i / (vals.length - 1) * (W - p * 2);
  const Y = v => p + (1 - (v - lo) / rng) * (HH - p * 2);
  let d = '';
  vals.forEach((v, i) => { d += (i ? ' L ' : 'M ') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); });
  const col = vals[vals.length - 1] >= 0 ? COL.up : COL.down;
  const last = vals.length - 1;
  const area = `${d} L ${X(last).toFixed(1)} ${Y(0).toFixed(1)} L ${X(0).toFixed(1)} ${Y(0).toFixed(1)} Z`;
  return `<svg viewBox="0 0 ${W} ${HH}" preserveAspectRatio="none" aria-hidden="true">
    <line x1="0" x2="${W}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" stroke="${COL.gridStrong}" stroke-dasharray="2 3"/>
    <path d="${area}" fill="${col}" opacity=".085"/>
    <path d="${d}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${X(last).toFixed(1)}" cy="${Y(vals[last]).toFixed(1)}" r="2.1" fill="${col}"/>
  </svg>`;
}

/* ---------------- 股票列表 / 搜索 ---------------- */
async function loadStocks() {
  const j = await jget('/api/stocks?period=' + PERIOD);
  STOCKS = j.stocks || [];
  $('#lastDate').textContent = j.last || '—';
}

function closeSug() {
  const box = $('#sug');
  if (box) box.classList.remove('on');
  const q = $('#q');
  if (q) {
    q.setAttribute('aria-expanded', 'false');
    q.removeAttribute('aria-activedescendant');
  }
  SUG_IDX = -1;
}

function renderSug() {
  const qEl = $('#q'), box = $('#sug');
  if (!qEl || !box) return;
  const q = qEl.value.trim().toLowerCase();
  if (!q) { SUG_ITEMS = []; closeSug(); return; }
  SUG_ITEMS = STOCKS.filter(s => s.code.toLowerCase().includes(q) || String(s.name).toLowerCase().includes(q)).slice(0, 20);
  SUG_IDX = -1;
  if (!SUG_ITEMS.length) {
    box.innerHTML = '<li class="sug-empty" role="option" aria-disabled="true">没有匹配的股票</li>';
    box.classList.add('on');
    qEl.setAttribute('aria-expanded', 'true');
    qEl.removeAttribute('aria-activedescendant');
    return;
  }
  box.innerHTML = SUG_ITEMS.map((s, i) => `
    <li role="option" id="sug-opt-${i}" data-idx="${i}" aria-selected="false">
      <span class="sug-name">${esc(s.name)}</span>
      <span class="sug-meta"><span class="sug-code">${esc(plainCode(s.code))}</span><span class="sug-mkt">${esc(mktOf(s.code))}</span></span>
    </li>`).join('');
  box.classList.add('on');
  qEl.setAttribute('aria-expanded', 'true');
}

function setSugIdx(i) {
  if (!SUG_ITEMS.length) return;
  SUG_IDX = (i + SUG_ITEMS.length) % SUG_ITEMS.length;
  const box = $('#sug');
  Array.from(box.children).forEach((li, j) => {
    if (!li.dataset.idx) return;
    const on = j === SUG_IDX;
    li.classList.toggle('active', on);
    li.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  const el = box.children[SUG_IDX];
  if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  $('#q').setAttribute('aria-activedescendant', 'sug-opt-' + SUG_IDX);
}

function chooseStock(s) {
  if (!s) return;
  CUR = s;
  $('#q').value = s.name + ' ' + plainCode(s.code);
  closeSug();
  loadOverview();
}

/* ---------------- 研究档案（localStorage） ---------------- */
function persistSaved() {
  writeJson('ssim_saved_v1', SAVED.slice(0, 30));
  renderArchive();
}

function renderArchive() {
  const badge = $('#archiveBadge'), count = $('#archiveCount'), list = $('#archiveList');
  if (badge) badge.textContent = String(SAVED.length);
  if (count) count.textContent = String(SAVED.length);
  if (!list) return;
  if (!SAVED.length) {
    list.innerHTML = '<div class="archive-empty">还没有档案。<br>看到想回头复核的窗口时，点「存入档案」。</div>';
    return;
  }
  list.innerHTML = SAVED.map(m => `
    <div class="archive-item">
      <div class="archive-item-top">
        <span class="code">${esc(mktOf(m.code))} ${esc(plainCode(m.code))}</span>
        <span>${esc(periodCN(m.period))} · 未来 ${esc(m.H)} ${esc(unitOf(m.period))}</span>
      </div>
      <h3>${esc(m.name)}</h3>
      <div class="archive-item-dates">${esc(m.date0)} → ${esc(m.date1)}</div>
      <div class="archive-figs">
        <span>80% 区间 <b>${fmtPct(m.lo, 0)} ~ ${fmtPct(m.hi, 0)}</b></span>
        <span>覆盖 <b>${m.cov != null ? Number(m.cov).toFixed(1) + '%' : '—'}</b></span>
        <span>波动 <b>${m.vol != null ? Number(m.vol).toFixed(1) + '%' : '—'}</b></span>
      </div>
      <div class="archive-actions">
        <button type="button" class="btn btn-accent" data-open="${esc(m.id)}">打开对照</button>
        <button type="button" class="icon-btn" data-del="${esc(m.id)}" title="删除这条档案" aria-label="删除 ${esc(m.name)} 的档案">×</button>
      </div>
    </div>`).join('');
}

function openArchive() {
  document.body.classList.add('archive-open');
  $('#archiveDrawer').setAttribute('aria-hidden', 'false');
  $('#archiveScrim').setAttribute('aria-hidden', 'false');
  $('#archiveBtn').setAttribute('aria-expanded', 'true');
  setTimeout(() => {
    if (!document.body.classList.contains('archive-open')) return;
    const b = $('#archiveClose'); if (b) b.focus();
  }, 240);
}
function closeArchive(restoreFocus) {
  document.body.classList.remove('archive-open');
  $('#archiveDrawer').setAttribute('aria-hidden', 'true');
  $('#archiveScrim').setAttribute('aria-hidden', 'true');
  $('#archiveBtn').setAttribute('aria-expanded', 'false');
  if (restoreFocus) $('#archiveBtn').focus();
}

async function restoreSaved(id) {
  const item = SAVED.find(x => x.id === id);
  if (!item) return;
  closeArchive(false);
  if (item.period !== PERIOD) {
    PERIOD = item.period;
    setSegUI();
    try { await loadStocks(); } catch (e) { toast('切换周期失败：' + e.message); return; }
  }
  const s = STOCKS.find(x => x.code === item.code);
  if (!s) { toast('这条档案对应的股票已不在当前列表中'); return; }
  PENDING_SEL = { i0: Number(item.i0), i1: Number(item.i1) };
  PENDING_H = Number(item.H);
  CUR = s;
  $('#q').value = s.name + ' ' + plainCode(s.code);
  closeSug();
  await loadOverview();
  toast('已打开档案：' + item.name);
}

function saveStudy(btn) {
  if (!ANALOG || !TREND || !OV || !TREND.band) return;
  const band = TREND.band;
  const bp = (band.points || [])[band.points.length - 1] || { lo: band.price, hi: band.price };
  const lo = (bp.lo / band.price - 1) * 100, hi = (bp.hi / band.price - 1) * 100;
  const rk = ANALOG.risk || {};
  const item = {
    id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
    code: OV.code, name: OV.name, period: PERIOD, H: H,
    i0: SEL.i0, i1: SEL.i1,
    date0: OV.dates[SEL.i0], date1: OV.dates[SEL.i1],
    price: band.price,
    lo: Number.isFinite(lo) ? +lo.toFixed(1) : null,
    hi: Number.isFinite(hi) ? +hi.toFixed(1) : null,
    cov: band.measured_cov_pct,
    vol: rk.vol_pct,
    savedAt: new Date().toISOString()
  };
  const key = x => [x.code, x.period, x.i0, x.i1, x.H].join('|');
  SAVED = SAVED.filter(x => key(x) !== key(item));
  SAVED.unshift(item);
  SAVED = SAVED.slice(0, 30);
  persistSaved();
  if (btn) {
    btn.textContent = '已存入 ✓';
    setTimeout(() => { if (btn.isConnected) btn.textContent = '存入档案'; }, 1600);
  }
  toast('已存入研究档案 · 可在右上角打开');
}

/* ---------------- 一只股票的全历史 ---------------- */
async function loadOverview() {
  if (!CUR) return;
  const seq = ++SEQ;
  $('#result').innerHTML = loadingHtml('载入历史行情…', 'LOADING OVERVIEW');
  try {
    const d = await jget('/api/overview?period=' + PERIOD + '&code=' + encodeURIComponent(CUR.code));
    if (seq !== SEQ) return;
    OV = d;
    let first = 0, last = d.T - 1;
    while (first <= last && d.c[first] == null) first++;
    while (last >= first && d.c[last] == null) last--;
    if (first > last) { first = 0; last = d.T - 1; }   // 整段都空（异常）时退回全轴
    OV.first = first; OV.last = last;
    $('#cur').innerHTML = `<b>${esc(d.name)}</b><span>${esc(plainCode(d.code))}</span><i>${esc(d.dates[first])} → ${esc(d.dates[last])}</i>`;
    let H0 = d.defaultH;
    const qh = URLQ.get('H') || (LS && LS.H);
    if (APPLY_URL && qh && d.horizons.indexOf(+qh) >= 0) H0 = +qh;
    if (PENDING_H && d.horizons.indexOf(+PENDING_H) >= 0) H0 = +PENDING_H;
    PENDING_H = null;
    $('#hsel').innerHTML = d.horizons
      .map(h => `<option value="${h}"${h === H0 ? ' selected' : ''}>${h} ${esc(d.unit)}</option>`).join('');
    H = H0;
    const avail = last - first + 1;
    const L = Math.min(d.defaultL, avail);
    SEL = { i0: last - L + 1, i1: last };
    if (APPLY_URL) {
      const a = Number(URLQ.get('i0')), b = Number(URLQ.get('i1'));
      if (Number.isInteger(a) && Number.isInteger(b) && a >= first && b <= last && b - a + 1 >= 5) {
        SEL = { i0: a, i1: b };
      }
    }
    if (PENDING_SEL) {
      const a = Number(PENDING_SEL.i0), b = Number(PENDING_SEL.i1);
      PENDING_SEL = null;
      if (Number.isInteger(a) && Number.isInteger(b) && a >= first && b <= last && b - a + 1 >= 5) SEL = { i0: a, i1: b };
    }
    APPLY_URL = false;
    renderQuickLens(d);
    syncUrl();
    drawPicker();
    updateSelInfo();
    runAnalysis();
  } catch (e) {
    if (seq === SEQ) $('#result').innerHTML = errorHtml(e.message);
  }
}

function renderQuickLens(d) {
  const box = $('#quickLens');
  if (!box) return;
  const avail = OV && OV.first != null ? OV.last - OV.first + 1 : d.T;
  const lens = Array.from(new Set([
    Math.max(5, Math.round(d.defaultL / 4)),
    Math.round(d.defaultL / 2),
    d.defaultL
  ])).filter(n => n <= avail).sort((a, b) => a - b);
  box.innerHTML = '<span class="tool-label">快捷窗口</span>' + lens.map(n =>
    `<button type="button" class="pill-btn" data-len="${n}" title="选中最近 ${n} ${esc(d.unit)}">${n} ${esc(d.unit)}</button>`).join('');
}

/* ---------------- 选区间图 ---------------- */
function drawPicker() {
  const box = $('#picker');
  if (!box || !OV) return;
  const w = 1280, h = 342, pad = { l: 64, r: 22, t: 20, b: 32 };
  const first = OV.first != null ? OV.first : 0;
  const last = OV.last != null ? OV.last : OV.T - 1;
  const T = last - first + 1;
  if (!T) { box.innerHTML = '<div class="idle">这个周期没有可画的 K 线</div>'; return; }
  const step = (w - pad.l - pad.r) / T;
  const X = i => pad.l + (i - first + 0.5) * step;
  let ys = [];
  for (let i = first; i <= last; i++) if (OV.h[i] != null && OV.l[i] != null) ys.push(OV.h[i], OV.l[i]);
  if (!ys.length) { box.innerHTML = '<div class="idle">这个周期没有可画的 K 线</div>'; return; }
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .05 || 1;
  const ylo = Math.max(0, y0 - pd), yhi = y1 + pd;
  const Y = v => pad.t + (1 - (v - ylo) / (yhi - ylo)) * (h - pad.t - pad.b);
  const gridCol = _cva('--ink-rgb', '.065');
  const axisCol = _cva('--ink-rgb', '.42');
  const tickCol = _cva('--ink-rgb', '.34');

  let s = `<svg viewBox="0 0 ${w} ${h}" id="psvg" role="img" aria-label="该股全历史 K 线，拖动选择要比对的区间">`;
  s += `<defs><linearGradient id="selFill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="${COL.accent}" stop-opacity=".14"/>
      <stop offset="1" stop-color="${COL.accent}" stop-opacity=".04"/>
    </linearGradient></defs>`;
  for (let k = 0; k <= 4; k++) {
    const v = ylo + (yhi - ylo) * k / 4;
    s += `<line x1="${pad.l}" x2="${w - pad.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${gridCol}"/>`
      + `<text x="${pad.l - 7}" y="${Y(v) + 3.5}" font-size="11" fill="${axisCol}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtAxis(v)}</text>`;
  }
  const xTicks = Array.from(new Set([0, Math.floor((T - 1) / 4), Math.floor((T - 1) / 2), Math.floor(3 * (T - 1) / 4), T - 1])).map(k => first + k);
  xTicks.forEach((i, idx) => {
    const an = idx === 0 ? 'start' : (idx === xTicks.length - 1 ? 'end' : 'middle');
    s += `<line x1="${X(i)}" x2="${X(i)}" y1="${pad.t}" y2="${h - pad.b}" stroke="${_cva('--ink-rgb', '.035')}"/>`
      + `<text x="${X(i)}" y="${h - 7}" font-size="11" fill="${tickCol}" text-anchor="${an}" font-family="Bahnschrift, sans-serif">${OV.dates[i]}</text>`;
  });

  const bw = Math.max(0.6, step * .64);
  for (let i = first; i <= last; i++) {
    if (OV.c[i] == null || OV.o[i] == null) continue;
    const up = OV.c[i] >= OV.o[i], col = up ? COL.up : COL.down, x = X(i);
    s += `<line x1="${x}" x2="${x}" y1="${Y(OV.h[i])}" y2="${Y(OV.l[i])}" stroke="${col}" stroke-width="${Math.max(0.6, step * 0.13)}"/>`;
    const yt = Y(Math.max(OV.o[i], OV.c[i])), yb = Y(Math.min(OV.o[i], OV.c[i]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.8, yb - yt)}" fill="${col}"/>`;
  }

  const xa = X(SEL.i0) - step / 2, xb = X(SEL.i1) + step / 2;
  s += `<rect id="selrect" x="${xa}" y="${pad.t}" width="${Math.max(1, xb - xa)}" height="${h - pad.t - pad.b}" fill="url(#selFill)"/>`
    + `<line id="sell" x1="${xa}" x2="${xa}" y1="${pad.t}" y2="${h - pad.b}" stroke="${COL.accent}" stroke-width="1.2"/>`
    + `<line id="selr" x1="${xb}" x2="${xb}" y1="${pad.t}" y2="${h - pad.b}" stroke="${COL.accent}" stroke-width="1.2"/>`;
  s += `<g id="pickGuide" visibility="hidden" pointer-events="none">
      <line id="pickGline" x1="0" x2="0" y1="${pad.t}" y2="${h - pad.b}" stroke="${COL.accent}" stroke-width="1" stroke-dasharray="3 3" opacity=".55"/>
      <circle id="pickGdot" r="3" fill="${COL.accent}" stroke="${COL.bg}" stroke-width="1.5"/>
    </g>`;
  s += `<rect id="hit" x="${pad.l}" y="${pad.t}" width="${w - pad.l - pad.r}" height="${h - pad.t - pad.b}" fill="transparent" style="cursor:crosshair;touch-action:none"/>`;
  s += '</svg>';
  box.innerHTML = s;
  requestAnimationFrame(() => {
    if (box.scrollWidth > box.clientWidth + 2) box.scrollLeft = box.scrollWidth - box.clientWidth;
  });
  PICKER_GEOM = { step: step, pad: pad, w: w, h: h, Y: Y, hit: document.getElementById('hit'), first: first, last: last };
  const hit = document.getElementById('hit');
  if (hit) {
    hit.addEventListener('pointerdown', e => {
      if (!OV) return;
      dragging = true;
      dragFrom = idxAt(e.clientX);
      DRAG_START_SEL = { i0: SEL.i0, i1: SEL.i1 };
      try { hit.setPointerCapture(e.pointerId); } catch (err) {}
      showPickerHover(dragFrom);
      e.preventDefault();
    });
    hit.addEventListener('pointermove', e => {
      if (dragging) return;
      showPickerHover(idxAt(e.clientX));
    });
    hit.addEventListener('pointerleave', () => {
      if (dragging) return;
      hidePickerHover();
    });
  }
  const pr = $('#pickRead');
  if (pr) pr.textContent = '移动查看每根 K 线 · 按住左右拖动改选';
  updateSelInfo();
}

function idxAt(clientX) {
  const svg = document.getElementById('psvg');
  if (!svg || !PICKER_GEOM || !OV) return 0;
  const r = svg.getBoundingClientRect();
  if (!r.width) return 0;
  const x = (clientX - r.left) / r.width * PICKER_GEOM.w;
  const i = Math.round((x - PICKER_GEOM.pad.l) / PICKER_GEOM.step - 0.5) + PICKER_GEOM.first;
  return Math.max(PICKER_GEOM.first, Math.min(PICKER_GEOM.last, i));
}

function showPickerHover(i) {
  if (!OV || !PICKER_GEOM) return;
  const g = PICKER_GEOM;
  const guide = document.getElementById('pickGuide');
  if (!guide) return;
  const x = g.pad.l + (i - g.first + 0.5) * g.step;
  const y = g.Y(OV.c[i]);
  const gl = document.getElementById('pickGline'), gd = document.getElementById('pickGdot');
  if (gl) { gl.setAttribute('x1', x); gl.setAttribute('x2', x); }
  if (gd) { gd.setAttribute('cx', x); gd.setAttribute('cy', y); }
  guide.setAttribute('visibility', 'visible');
  const o = OV.o[i], hi = OV.h[i], lo = OV.l[i], c = OV.c[i], v = OV.v[i];
  if (o == null || c == null) {
    $('#pickRead').textContent = OV.dates[i] + ' · 暂无 K 线';
    return;
  }
  const cls = c >= o ? 'read-up' : 'read-down';
  $('#pickRead').innerHTML = `<b>${esc(OV.dates[i])}</b><span>开 ${fmtPrice(o)}</span><span>高 ${fmtPrice(hi)}</span><span>低 ${fmtPrice(lo)}</span><span>收 <b class="${cls}">${fmtPrice(c)}</b></span><span>量 ${fmtVol(v)}</span>`;
}
function hidePickerHover() {
  const guide = document.getElementById('pickGuide');
  if (guide) guide.setAttribute('visibility', 'hidden');
  const pr = $('#pickRead');
  if (pr) pr.textContent = '移动查看每根 K 线 · 按住左右拖动改选';
}

function paintSel() {
  const g = PICKER_GEOM;
  if (!g) return;
  const X = i => g.pad.l + (i - g.first + 0.5) * g.step;
  const xa = X(SEL.i0) - g.step / 2, xb = X(SEL.i1) + g.step / 2;
  const rx = document.getElementById('selrect');
  if (rx) { rx.setAttribute('x', xa); rx.setAttribute('width', Math.max(1, xb - xa)); }
  const l = document.getElementById('sell'), r = document.getElementById('selr');
  if (l) { l.setAttribute('x1', xa); l.setAttribute('x2', xa); }
  if (r) { r.setAttribute('x1', xb); r.setAttribute('x2', xb); }
  updateSelInfo();
}

function updateSelInfo() {
  if (!OV) return;
  const n = SEL.i1 - SEL.i0 + 1;
  const a = OV.dates[SEL.i0], b = OV.dates[SEL.i1];
  const el = $('#selInfo');
  if (el) el.innerHTML = `已选 <b>${n}</b> ${esc(OV.unit)}：<b>${esc(a)} → ${esc(b)}</b><em>· 在图上左右拖动改选</em>`;
  $$('#quickLens .pill-btn').forEach(btn => {
    btn.classList.toggle('on', Number(btn.dataset.len) === n && SEL.i1 === OV.last);
  });
  const prev = $('#selPrev'), next = $('#selNext');
  if (prev) prev.disabled = SEL.i0 <= OV.first;
  if (next) next.disabled = SEL.i1 >= OV.last;
}

/* 全局拖动（鼠标 / 触屏） */
window.addEventListener('pointermove', e => {
  if (!dragging || !OV) return;
  const i = idxAt(e.clientX);
  SEL = { i0: Math.min(dragFrom, i), i1: Math.max(dragFrom, i) };
  paintSel();
  showPickerHover(i);
});
window.addEventListener('pointerup', () => {
  if (!dragging) return;
  dragging = false;
  const len = SEL.i1 - SEL.i0 + 1;
  if (len < 5) {
    if (DRAG_START_SEL) SEL = { i0: DRAG_START_SEL.i0, i1: DRAG_START_SEL.i1 };
    DRAG_START_SEL = null;
    paintSel();
    return;
  }
  DRAG_START_SEL = null;
  runAnalysis();
});
window.addEventListener('pointercancel', () => {
  if (!dragging) return;
  dragging = false;
  if (DRAG_START_SEL) SEL = { i0: DRAG_START_SEL.i0, i1: DRAG_START_SEL.i1 };
  DRAG_START_SEL = null;
  paintSel();
});

/* ---------------- 分析 ---------------- */
async function runAnalysis() {
  if (!OV || !CUR) return;
  const seq = ++SEQ;
  const L = SEL.i1 - SEL.i0 + 1;
  syncUrl();
  $('#result').innerHTML = loadingHtml('正在全市场寻找相似形态…', 'SEARCHING 5,000+ STOCKS');
  try {
    const [an, tr] = await Promise.all([
      jget(`/api/analog?period=${PERIOD}&code=${encodeURIComponent(CUR.code)}&i0=${SEL.i0}&i1=${SEL.i1}&H=${H}`),
      jget(`/api/trend?period=${PERIOD}&code=${encodeURIComponent(CUR.code)}&i1=${SEL.i1}&L=${L}&H=${H}`)
    ]);
    if (seq !== SEQ) return;
    ANALOG = an; TREND = tr;
    renderResult();
  } catch (e) {
    if (seq === SEQ) $('#result').innerHTML = errorHtml(e.message);
  }
}

/* ---------------- 结果 ---------------- */
function dimsRow(m) {
  if (!m || !m.dims) return '';
  const bits = DIMS.map(([k, label]) => {
    const v = Math.max(0, Math.min(1, Number(m.dims[k]) || 0));
    return `<span style="height:${Math.max(4, Math.round(v * 18))}px"></span>`;
  }).join('');
  const title = DIMS.map(([k, label]) => `${label} ${Number(m.dims[k] || 0).toFixed(2)}`).join(' · ');
  return `<div class="dims-row" title="${esc(title)}" aria-label="六维分：${esc(title)}"><span class="dims-label">六维</span><div class="dims">${bits}</div></div>`;
}

function renderResult() {
  const a = ANALOG, tr = TREND, d = OV;
  if (!a || !tr || !d) return;
  const L = SEL.i1 - SEL.i0 + 1;
  const rk = a.risk || {};
  const band = tr.band || {};
  const bandPts = band.points || [];
  const bp = bandPts[bandPts.length - 1] || { lo: band.price, hi: band.price };
  const loPct = (bp.lo / band.price - 1) * 100, hiPct = (bp.hi / band.price - 1) * 100;
  const endDay = d.dates[SEL.i1];
  const path = tr.path || {};
  const pathPts = path.main || [];
  const pathEnd = pathPts.length ? (pathPts[pathPts.length - 1].price / band.price - 1) * 100 : null;
  const cov = band.measured_cov_pct != null ? Number(band.measured_cov_pct).toFixed(1) + '%' : '—';
  const nScen = path.n_scen != null ? path.n_scen : (a.n_kept != null ? a.n_kept : '—');
  const unit = d.unit;
  const capTxt = path.step_capped
    ? `已把 ${path.step_capped} 期 >${path.step_cap_sigma}σ 的单期跳动压回`
    : '未触发单期跳动上限';
  const matches = a.matches || [];
  const scanRows = a.scan || [];

  const stat = (idx, label, val, desc, cls) => `
    <div class="metric">
      <div class="metric-top"><span class="metric-idx">${idx}</span><span>${label}</span></div>
      <div class="metric-val ${cls || ''}">${val}</div>
      <div class="metric-desc">${desc}</div>
    </div>`;

  const mtfHtml = ((a.mtf && a.mtf.items) || []).map(it => {
    const cls = it.trend === '上涨' ? 'up' : (it.trend === '下跌' ? 'down' : 'flat');
    const pos = Math.max(0, Math.min(100, Number(it.pos_pct) || 0));
    const arrow = cls === 'up' ? '↗' : (cls === 'down' ? '↘' : '→');
    return `<div class="mtfcard ${cls}">
      <div class="mtf-head"><span>${esc(it.label)} · ${esc(it.bars)} ${esc(unit)}</span><span class="trend ${cls}">${arrow} ${esc(it.trend)}</span></div>
      <div class="mtf-ret ${cls}">${fmtPct(it.ret_pct)}</div>
      <div class="pos-track"><span class="pos-fill" style="width:${pos.toFixed(1)}%"></span><i style="left:${pos.toFixed(1)}%"></i></div>
      <div class="mtf-foot"><span>区间位置</span><b>${it.pos_pct != null ? Number(it.pos_pct).toFixed(1) + '%' : '—'}</b></div>
    </div>`;
  }).join('');
  const mtfVerdict = (a.mtf && a.mtf.verdict) ? `${esc(a.mtf.verdict)}<span> · 不预测转折</span>` : '只说明当前处在什么位置，不预测转折。';

  let industryHtml = '';
  if (a.industry && a.industry.available) {
    const ind = a.industry;
    const ucls = v => v >= 0 ? 'up' : 'down';
    industryHtml = `<div class="context-block industry-card">
      <div class="industry-top"><span class="tag">同行业</span><span>申万一级 · ${esc(ind.sw1)}${ind.sw2 ? ' / ' + esc(ind.sw2) : ''}</span></div>
      <div class="industry-body">
        <div class="industry-rank"><span class="big">${esc(ind.rank)}</span><small>/ ${esc(ind.n)} 只</small></div>
        <div class="industry-pct">近 ${esc(ind.window)} ${esc(unit)} · 本股 <b class="${ucls(ind.ret_pct)}">${fmtPct(ind.ret_pct)}</b><br>强于 <b>${Number(ind.pct).toFixed(1)}%</b> 同行</div>
      </div>
      <div class="industry-facts">
        <div><span>行业中位</span><b class="${ucls(ind.ind_median_pct)}">${fmtPct(ind.ind_median_pct)}</b></div>
        <div><span>行业平均</span><b class="${ucls(ind.ind_avg_pct)}">${fmtPct(ind.ind_avg_pct)}</b></div>
        <div><span>本股表现</span><b class="${ucls(ind.ret_pct)}">${fmtPct(ind.ret_pct)}</b></div>
      </div>
      <p class="industry-note">只用价格算，不含基本面 / 事件。</p>
      <div class="reading-note"><span>READING NOTE</span><p>区间越宽 = 不确定性越大；当前位置 ≠ 未来方向。</p></div>
    </div>`;
  } else {
    industryHtml = `<div class="context-block">
      <div class="block-head"><p class="eyebrow">READING NOTE</p><h3>读图提示</h3></div>
      <div class="reading-note"><span>READING NOTE</span><p>区间越宽 = 不确定性越大；当前位置 ≠ 未来方向。</p></div>
    </div>`;
  }

  const cases = matches.map((m, i) => `
    <article class="case">
      <div class="case-top"><span class="case-idx">${String(i + 1).padStart(2, '0')}</span><span class="case-score">相似度 <b>${Number(m.score).toFixed(2)}</b></span><button type="button" class="wadd" data-wadd="${esc(m.code)}" data-wname="${esc(m.name)}" aria-label="把 ${esc(m.name)} 加入我的关注" title="加入 / 移出「我的关注」">☆</button></div>
      <div class="cname">${esc(m.name)}<span>${esc(plainCode(m.code))}</span></div>
      <div class="cdate">${esc(m.start)} → ${esc(m.end)}</div>
      <div class="cfwd ${m.fwd_ret_pct >= 0 ? 'up' : 'down'}"><span>之后 ${H} ${esc(unit)}</span><b>${fmtPct(m.fwd_ret_pct)}</b></div>
      <div class="spark">${sparkSvg(m.fwd_path || [])}</div>
      <div class="pro-only">${dimsRow(m)}</div>
    </article>`).join('');

  const scans = scanRows.map((s2, i) => `
    <li class="scan-item" role="button" tabindex="0" data-code="${esc(s2.code)}" aria-label="切换到 ${esc(s2.name)} 的当前走势">
      <span class="scan-rank">${String(i + 1).padStart(2, '0')}</span>
      <span class="scan-main">
        <span class="scan-name">${esc(s2.name)}<small>${esc(plainCode(s2.code))}</small></span>
        <span class="scan-sub">${esc(s2.end)} 止 · ${esc(s2.window)} ${esc(unit)} <b class="${s2.chg_pct >= 0 ? 'up' : 'down'}">${fmtPct(s2.chg_pct)}</b></span>
      </span>
      <span class="scan-score"><b>${Number(s2.score).toFixed(2)}</b><i style="--w:${Math.max(0, Math.min(100, Number(s2.score) * 100)).toFixed(0)}%"></i></span>
      <button type="button" class="wadd" data-wadd="${esc(s2.code)}" data-wname="${esc(s2.name)}" aria-label="把 ${esc(s2.name)} 加入我的关注" title="加入 / 移出「我的关注」">☆</button>
    </li>`).join('');

  $('#result').innerHTML = `
    <div class="section-head result-head">
      <span class="section-num" aria-hidden="true">02</span>
      <div class="head-copy"><p class="eyebrow">THE ANALOGUE</p><h2>对照结果</h2></div>
      <div class="head-actions">
        <button type="button" id="watchbtn" class="btn btn-ghost" data-wadd="${esc(d.code)}" data-wname="${esc(d.name)}" data-wlabel="关注" title="加入 / 移出「我的关注」">☆ 关注</button>
        <button type="button" id="sharebtn" class="btn btn-ghost" title="复制当前视图链接">复制链接</button>
        <a class="btn btn-ghost" href="/stock/?code=${encodeURIComponent(d.code)}&period=${encodeURIComponent(PERIOD)}" title="去「看股」看它的 K 线、区间与回撤">看股 <span aria-hidden="true">↗</span></a>
        <button type="button" id="savebtn" class="btn btn-ghost" title="把当前窗口存入研究档案">存入档案</button>
        <button type="button" id="csvbtn" class="btn btn-accent" title="把当前结果导出为 CSV">导出 CSV <span aria-hidden="true">↗</span></button>
      </div>
    </div>

    <div class="quote-row">
      <div class="quote-id">
        <div class="quote-code">${esc(mktOf(d.code))} · ${esc(plainCode(d.code))} <i>/</i> ${esc(periodCN(PERIOD))} · ${L} ${esc(unit)}</div>
        <div class="quote-name"><h3>${esc(d.name)}</h3></div>
      </div>
      <div class="quote-price"><span>区间末价</span><strong>${fmtPrice(band.price)}</strong><small>截至 ${esc(endDay)}</small></div>
      <div class="quote-facts">
        <div><span>比对窗口</span><b>${L} ${esc(unit)}</b></div>
        <div><span>观察未来</span><b>${H} ${esc(unit)}</b></div>
        <div><span>数据截至</span><b>${esc(band.as_of)}</b></div>
        <div><span>相似样本</span><b>${esc(nScen)} 段</b></div>
      </div>
    </div>

    <div class="verdict">
      <div class="range-box">
        <p class="eyebrow">80% RANGE <i>/</i> 以现价为轴</p>
        <div class="range-values"><span class="range-lo">${fmtPct(loPct, 0)}</span><span class="range-sep">—</span><span class="range-hi">${fmtPct(hiPct, 0)}</span></div>
        <p>从 ${fmtPrice(band.price)} 出发，未来 ${H} ${esc(unit)}的标定区间；只描述幅度，不判断方向。</p>
      </div>
      <div class="coverage-box">
        <p class="eyebrow">OUT-OF-SAMPLE</p>
        <b>${cov}</b>
        <p>该档样本外实测覆盖<br><span>名义 80% · 不是胜率</span></p>
      </div>
      <div class="verdict-notes">
        <p class="note-line"><i class="swatch sw-path"></i><span><b>紫线</b> = 相似片段未来路径的 medoid（“可能的样子”），<em>不是目标价</em>。</span></p>
        <p class="note-line"><i class="swatch sw-band"></i><span>区间以<strong>现价</strong>为轴上下张开，不是跟随紫线的通道。</span></p>
        <p class="note-line"><i class="swatch sw-now"></i><span>样本外体检：紫线逐期误差并不优于「不涨不跌」平线。</span></p>
        <div class="meta-row">
          <span>EWMA σ <b>${band.sigma_pct != null ? Number(band.sigma_pct).toFixed(2) + '%' : '—'}</b></span>
          <span>紫线终点 <b>${fmtPct(pathEnd)}</b></span>
          <span>相似路径 <b>${esc(nScen)} 条</b></span>
          <span>${esc(capTxt)}</span>
        </div>
      </div>
    </div>

    <div class="guide-row">
      ${_gp('band80', { value: fmtPct(loPct, 0) + ' ~ ' + fmtPct(hiPct, 0), state: '名义 80% · 实测 ' + cov, label: '80% 区间' })}
      ${_gp('purple_line', { value: pathEnd == null ? '—' : fmtPct(pathEnd, 1), state: 'medoid', label: '紫线' })}
      ${_gp('sample_n', { value: String(nScen) + ' 段（候选 ' + (a.n_cand != null ? a.n_cand : '—') + '）', state: '', label: '相似样本数量' })}
      ${_gp('coverage_measured', { value: cov, state: '名义 80%', label: '样本外覆盖率' })}
      ${_gp('vol_est', { value: rk.vol_pct != null ? Number(rk.vol_pct).toFixed(1) + '%' : '—', state: '', label: '近期波动估计' })}
      ${_gp('mdd_dist', { value: rk.mdd2 ? Number(rk.mdd2.p50).toFixed(1) + '%' : '—', state: '', label: '最大回撤分布' })}
      ${_gp('similarity', { value: '', state: '', label: '相似度（六维分）' })}
    </div>

    <div class="chart-card">
      <div class="chart-bar">
        <div class="legend">
          <span><i class="sw-band"></i>80% 区间</span>
          <span><i class="sw-path"></i>紫线 · 可能的样子</span>
          <span><i class="sw-alt"></i>其他可能</span>
          <span><i class="sw-base"></i>现价基线</span>
        </div>
        <div class="zdread" id="zdread">鼠标移到右侧未来区：查看每一期的紫线与 80% 区间读数</div>
      </div>
      <div id="chart"></div>
      <div class="chart-foot"><span class="scroll-hint">← 左右滑动查看全图 →</span><span>${esc(nScen)} 条相似路径的 medoid · ${esc(capTxt)}</span><span>${esc(band.as_of)} · EWMA σ ${band.sigma_pct != null ? Number(band.sigma_pct).toFixed(2) + '%' : '—'}</span></div>
    </div>

    <div class="res-tabs" id="resTabs" role="tablist" aria-label="对照结果分区">
      <button type="button" role="tab" class="tab-btn on" data-res="stats" aria-selected="true">统计区间</button>
      <button type="button" role="tab" class="tab-btn" data-res="context" aria-selected="false">多周期 · 行业</button>
      <button type="button" role="tab" class="tab-btn" data-res="cases" aria-selected="false">历史相似片段 · ${matches.length}</button>
      <button type="button" role="tab" class="tab-btn" data-res="replay" aria-selected="false">回放验证</button>
    </div>

    <div class="res-pane" data-res-pane="stats">
    <div class="metrics">
      ${stat('A', '近期波动', rk.vol_pct != null ? Number(rk.vol_pct).toFixed(1) + '%' : '—',
        `未来 ${H} ${esc(unit)}的波动估计<br><small>越大 = 晃得越厉害；它平时约 <b>${rk.vol_p50 != null ? Number(rk.vol_p50).toFixed(1) + '%' : '—'}</b></small>`)}
      ${stat('B', '最坏能跌多深', rk.mdd2 ? Number(rk.mdd2.p50).toFixed(1) + '%' : '—',
        `从阶段高点到低点，多在 <b>${rk.mdd2 ? fmtPct(rk.mdd2.p10) : '—'}</b> ~ <b>${rk.mdd2 ? fmtPct(rk.mdd2.p90) : '—'}</b><small>历史 ${rk.n_windows != null ? rk.n_windows : '—'} 段 · P50</small>`, 'is-down')}
      ${stat('C', '从今天算起的回撤', rk.mdd1 ? Number(rk.mdd1.p50).toFixed(1) + '%' : '—',
        `假设现在买入，未来 ${H} ${esc(unit)}内最低点相对现价<br><small>P10–P90：<b>${rk.mdd1 ? fmtPct(rk.mdd1.p10) : '—'}</b> ~ <b>${rk.mdd1 ? fmtPct(rk.mdd1.p90) : '—'}</b></small>`, 'is-down')}
    </div>

    </div>

    <div class="res-pane" data-res-pane="context" hidden>
    <div class="context-grid">
      <div class="context-block">
        <div class="block-head"><p class="eyebrow">MULTI-TIMEFRAME</p><h3>多周期位置</h3><span class="block-note">只说明现在处在什么位置</span></div>
        <div class="mtf">${mtfHtml || '<div class="case-empty">暂无多周期数据</div>'}</div>
        <p class="mtf-verdict">${mtfVerdict}</p>
      </div>
      ${industryHtml}
    </div>

    </div>

    <div class="res-pane" data-res-pane="cases" hidden>
    <div class="sect">
      <div class="sect-head"><h3>历史相似片段</h3><span class="count-pill">${matches.length} 段</span></div>
      <p class="sectnote">候选 <b>${a.n_cand != null ? a.n_cand : '—'}</b> 段 → 同股重叠去重后 <b>${a.n_kept != null ? a.n_kept : '—'}</b> 段。历史相似 ≠ 未来重演；这里只摆“后来真的发生了什么”（仅展示，点击不会切换检索）。</p>
      <div class="cases">${cases || '<div class="case-empty">没有找到形态足够相似的片段。</div>'}</div>
    </div>

    ${scanRows.length ? `
    <div class="sect pro-only">
      <div class="sect-head"><h3>全市场扫描 <span class="pro-tag">PRO</span></h3><span class="count-pill">${scanRows.length} 只</span></div>
      <p class="sectnote">截至 <b>${esc(endDay)}</b>，还有谁和这段形态像：同一天收尾的窗口横向比出来的六维分（横截面，不是历史检索）。点击切换。</p>
      <ol class="scanlist">${scans}</ol>
    </div>` : ''}

    </div>

    <div class="res-pane" data-res-pane="replay" hidden>
    <details class="fold replay-fold" id="replayFold">
      <summary><span class="eyebrow">REPLAY</span><b>把时钟拨回 N 期前</b><span class="sum-hint">当时的「紫线 + 80% 区间」vs 后来实际</span></summary>
      <div class="fold-body">
        <div class="rprow"><label for="rpback">回看</label><select id="rpback">${(d.horizons || []).map(k => `<option value="${k}"${k === H ? ' selected' : ''}>${k} ${esc(unit)}前</option>`).join('')}</select><span class="sum-hint">看当时的区间与紫线，在后来是否对得上。</span></div>
        <div id="trackstat" class="rpstat"></div>
        <div id="rpchart"><div class="idle">展开后加载回放…</div></div>
      </div>
    </details>

    </div>

    <details class="method pro-only">
      <summary><span class="eyebrow">METHOD</span><b>这些数字怎么来的</b></summary>
      <div class="method-body"><ol>
      <li><b>相似度</b>：六维加权——价格形态 0.60 / 量能 0.12 / 振幅 0.06 / KDJ 0.06 / MACD 0.06 / 大盘 0.10；形态通道低于 0.70、涨跌节奏低于 0.20 的候选不要。</li>
        <li><b>全因果</b>：候选窗口及其之后 ${H} ${esc(unit)}都必须早于或等于查询日，不使用查询日之后的任何数据。</li>
        <li><b>紫线</b>：把相似片段当时之后 ${H} ${esc(unit)}的真实走势摆出来，取最中间的一条（medoid）；相邻两期的对数增量夹到 ±2σ。</li>
        <li><b>80% 区间</b>：以现价为轴上下张开（p0·exp(z·σ·√k)）；z 表由更早的历史标定，再在后面折上数覆盖率。</li>
        <li><b>三个数字</b>只用这只股票自己的历史：EWMA σ / 自己的最大回撤分布；相似案例不参与。</li>
        <li><b>不提供</b>：目标价、上涨概率、买卖信号。方向与幅度的预测力没有通过样本外体检。</li>
      </ol><span class="note">完整口径与验证表见「方法与验证」页；数据一变，以重跑验证脚本的结果为准。</span></div>
    </details>`;

  drawChart();
  bindResult();
  setResTab('stats');
  if (window.AtlasWatch) AtlasWatch.syncAdd(document);
}

let resTab = 'stats';
function setResTab(name) {
  resTab = name;
  $$('#result .res-tabs .tab-btn').forEach(b => {
    const on = b.getAttribute('data-res') === name;
    b.classList.toggle('on', on); b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  $$('#result .res-pane').forEach(pn => { pn.hidden = pn.getAttribute('data-res-pane') !== name; });
}

function bindResult() {
  $$('#result .scan-item').forEach(el => {
    const go = (ev) => {
      if (ev && ev.target && ev.target.closest && ev.target.closest('[data-wadd]')) return;  /* 点 ☆ 不切换股票 */
      const s = STOCKS.find(x => x.code === el.dataset.code);
      if (!s) { toast('这只股票不在当前列表'); return; }
      PENDING_SEL = null;
      CUR = s;
      $('#q').value = s.name + ' ' + plainCode(s.code);
      closeSug();
      loadOverview();
    };
    el.addEventListener('click', go);
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
  const csvb = $('#csvbtn');
  if (csvb) csvb.addEventListener('click', exportCsv);
  const shareb = $('#sharebtn');
  if (shareb) shareb.addEventListener('click', () => copyLink(shareb));
  const saveb = $('#savebtn');
  if (saveb) saveb.addEventListener('click', () => saveStudy(saveb));
  $$('#result .res-tabs .tab-btn').forEach(b => b.addEventListener('click', () => setResTab(b.getAttribute('data-res'))));
  const fold = $('#replayFold');
  if (fold) fold.addEventListener('toggle', () => { if (fold.open) loadReplay(); });
  const rpb = $('#rpback');
  if (rpb) rpb.addEventListener('change', loadReplay);
}

async function copyLink(btn) {
  syncUrl();
  const url = location.href;
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(url);
      ok = true;
    }
  } catch (e) {}
  if (!ok) {
    const ta = document.createElement('textarea');
    ta.value = url;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    try { ok = document.execCommand('copy'); } catch (e) {}
    ta.remove();
  }
  if (btn) {
    btn.textContent = ok ? '已复制 ✓' : '复制失败';
    setTimeout(() => { if (btn.isConnected) btn.textContent = '复制链接'; }, 1600);
  }
  toast(ok ? '当前视图链接已复制' : '复制失败，请手动复制地址栏链接');
}

/* 导出当前结果 CSV（带 BOM，Excel 直接打开中文不乱码） */
function exportCsv() {
  if (!ANALOG || !TREND || !OV) return;
  const a = ANALOG, tr = TREND, d = OV;
  const rows = [];
  rows.push(['形态对比导出', d.code, d.name, 'period=' + PERIOD, 'H=' + H,
    'L=' + a.L, 'i0=' + a.i0, 'i1=' + a.i1, 'as_of=' + tr.band.as_of]);
  rows.push(['区间末价', tr.band.price]);
  const bp = tr.band.points[tr.band.points.length - 1];
  rows.push(['80%区间下沿', bp.lo], ['80%区间上沿', bp.hi],
    ['下沿%', ((bp.lo / tr.band.price - 1) * 100).toFixed(2)],
    ['上沿%', ((bp.hi / tr.band.price - 1) * 100).toFixed(2)],
    ['该档样本外覆盖%', tr.band.measured_cov_pct]);
  const rk = a.risk || {};
  rows.push(['近期波动%', rk.vol_pct],
    ['最坏能跌多深p50', rk.mdd2 ? rk.mdd2.p50 : ''],
    ['从今天算起回撤p50', rk.mdd1 ? rk.mdd1.p50 : '']);
  if (a.industry && a.industry.available) {
    rows.push(['同行业', a.industry.sw1, '第' + a.industry.rank + '/' + a.industry.n]);
  }
  rows.push([]);
  rows.push(['相似片段']);
  rows.push(['name', 'code', 'start', 'end', 'score', 'fwd_ret_pct', 'fwd_peak_pct', 'fwd_mdd_pct']);
  (a.matches || []).forEach(m => rows.push([m.name, m.code, m.start, m.end, m.score,
    m.fwd_ret_pct, m.fwd_peak_pct, m.fwd_mdd_pct]));
  rows.push([]);
  rows.push(['全市场扫描']);
  rows.push(['name', 'code', 'end', 'window', 'chg_pct', 'score']);
  (a.scan || []).forEach(s2 => rows.push([s2.name, s2.code, s2.end, s2.window, s2.chg_pct, s2.score]));
  const csv = '\ufeff' + rows.map(r => r.map(x => {
    let t = (x == null) ? '' : String(x);
    if (/^[=+@]/.test(t) || (/^-/.test(t) && !/^-?\d+(\.\d+)?$/.test(t))) t = "'" + t; // 公式注入防护（负数保留）
    return /[",\n\r]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
  }).join(',')).join('\r\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a2 = document.createElement('a');
  a2.href = url;
  a2.download = `形态对比_${d.code}_${PERIOD}${H}.csv`;
  document.body.appendChild(a2); a2.click(); a2.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast('CSV 已开始下载');
}

/* ---------------- 主图：K 线 + 现价轴 + 80% 区间 + 紫线 ---------------- */
function drawChart() {
  const box = document.getElementById('chart');
  if (!box) return;
  const d = OV, tr = TREND;
  if (!d || !tr || !tr.band) { box.innerHTML = '<div class="idle">无数据</div>'; return; }
  const W = VIEW.W, HH = VIEW.H, PAD = VIEW.PAD;
  const L = SEL.i1 - SEL.i0 + 1, Hn = H;
  const bars = [];
  for (let i = SEL.i0; i <= SEL.i1; i++) bars.push([d.o[i], d.h[i], d.l[i], d.c[i]]);
  const band = tr.band, path = tr.path || {};
  const p0 = band.price;
  const xmin = -(L - 1), xmax = Hn;
  const X = i => PAD.l + (i - xmin) / (xmax - xmin) * (W - PAD.l - PAD.r);
  const step = (W - PAD.l - PAD.r) / (xmax - xmin);

  let ys = [];
  bars.forEach(b => { if (b[1] != null && b[2] != null) ys.push(b[1], b[2]); });
  (band.points || []).forEach(q => { if (q.lo != null && q.hi != null) ys.push(q.lo, q.hi); });
  if (path.available) {
    (path.main || []).forEach(q => { if (q.price != null) ys.push(q.price); });
    (path.alts || []).forEach(al => (al || []).forEach(q => { if (q.price != null) ys.push(q.price); }));
  }
  ys = ys.filter(v => Number.isFinite(v));
  if (!ys.length) { box.innerHTML = '<div class="idle">无数据</div>'; return; }
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .08 || 1;
  const ylo = Math.max(0, y0 - pd), yhi = y1 + pd;
  const Y = v => PAD.t + (1 - (v - ylo) / (yhi - ylo)) * (HH - PAD.t - PAD.b);

  let s = `<svg viewBox="0 0 ${W} ${HH}" role="img" aria-label="选中窗口 K 线、未来 80% 区间与紫线">`;
  s += `<defs>
    <clipPath id="chartClip"><rect x="${PAD.l}" y="${PAD.t}" width="${W - PAD.l - PAD.r}" height="${HH - PAD.t - PAD.b}"/></clipPath>
    <pattern id="futureHatch" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="10" height="10" fill="${COL.legendBg}"/>
      <line x1="0" y1="0" x2="0" y2="10" stroke="${_cva('--ink-rgb', '.055')}" stroke-width="1"/>
    </pattern>
    <linearGradient id="bandFill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="${COL.band}" stop-opacity=".15"/>
      <stop offset="1" stop-color="${COL.band}" stop-opacity=".055"/>
    </linearGradient>
  </defs>`;

  for (let t = 0; t <= 5; t++) {
    const v = ylo + (yhi - ylo) * t / 5;
    const pc = (v / p0 - 1) * 100;
    s += `<line x1="${PAD.l}" x2="${W - PAD.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${COL.grid}"/>`
      + `<text x="${PAD.l - 7}" y="${Y(v) + 3.5}" font-size="11" fill="${COL.axis}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtAxis(v)}</text>`
      + `<text x="${W - PAD.r + 6}" y="${Y(v) + 3.5}" font-size="10.5" fill="${COL.axisFaint}" font-family="Bahnschrift, sans-serif">${pc > 0 ? '+' : ''}${pc.toFixed(0)}%</text>`;
  }

  s += `<g clip-path="url(#chartClip)">`;
  s += `<rect x="${X(0)}" y="${PAD.t}" width="${W - PAD.r - X(0)}" height="${HH - PAD.t - PAD.b}" fill="url(#futureHatch)"/>`;

  s += `<line x1="${X(0)}" x2="${X(Hn)}" y1="${Y(p0)}" y2="${Y(p0)}" stroke="${_cva('--ink-rgb', '.44')}" stroke-width="1" stroke-dasharray="2 4"/>`;
  s += `<text x="${X(Hn)}" y="${Y(p0) + 17}" font-size="10.5" fill="${COL.axis}" text-anchor="end" paint-order="stroke" stroke="${COL.bg}" stroke-width="4" stroke-linejoin="round" font-family="Noto Sans SC, Microsoft YaHei, sans-serif">现价 ${fmtPrice(p0)} · 80% 区间的轴</text>`;

  const BP = [{ step: 0, lo: p0, hi: p0 }].concat(band.points || []);
  let da = `M ${X(BP[0].step)} ${Y(BP[0].hi)}`;
  for (let i = 1; i < BP.length; i++) da += ` L ${X(BP[i].step)} ${Y(BP[i].hi)}`;
  for (let i = BP.length - 1; i >= 0; i--) da += ` L ${X(BP[i].step)} ${Y(BP[i].lo)}`;
  s += `<path d="${da} Z" fill="url(#bandFill)"/>`;
  ['hi', 'lo'].forEach(kk => {
    let dp = `M ${X(BP[0].step)} ${Y(BP[0][kk])}`;
    for (let i = 1; i < BP.length; i++) dp += ` L ${X(BP[i].step)} ${Y(BP[i][kk])}`;
    s += `<path d="${dp}" fill="none" stroke="${COL.band}" stroke-width="1.1" stroke-dasharray="4 3" opacity=".8"/>`;
  });
  const zl = BP[BP.length - 1];
  s += `<text x="${X(zl.step)}" y="${Y(zl.hi) - 7}" font-size="10.5" fill="${COL.bandText}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtPct((zl.hi / p0 - 1) * 100, 0)}</text>`
    + `<text x="${X(zl.step)}" y="${Y(zl.lo) + 14}" font-size="10.5" fill="${COL.bandText}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtPct((zl.lo / p0 - 1) * 100, 0)}</text>`;

  if (path.available) {
    (path.alts || []).forEach(al => {
      const pts = [{ step: 0, price: p0 }].concat(al || []);
      if (pts.length < 2) return;
      let dd = `M ${X(0)} ${Y(p0)}`;
      for (let i = 1; i < pts.length; i++) dd += ` L ${X(pts[i].step)} ${Y(pts[i].price)}`;
      s += `<path d="${dd}" fill="none" stroke="${COL.alt}" stroke-width="1.2" opacity=".48"/>`;
    });
  }

  let mainPts = null;
  if (path.available && path.main && path.main.length) {
    mainPts = [{ step: 0, price: p0 }].concat(path.main);
    let dm = `M ${X(0)} ${Y(p0)}`;
    for (let i = 1; i < mainPts.length; i++) dm += ` L ${X(mainPts[i].step)} ${Y(mainPts[i].price)}`;
    s += `<path d="${dm}" fill="none" stroke="${COL.path}" stroke-width="5" opacity=".11" stroke-linejoin="round" stroke-linecap="round"/>`;
    s += `<path d="${dm}" fill="none" stroke="${COL.path}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
    const last = mainPts[mainPts.length - 1];
    s += `<circle cx="${X(last.step)}" cy="${Y(last.price)}" r="2.6" fill="${COL.path}" stroke="${COL.bg}" stroke-width="1.4"/>`;
    s += `<text x="${X(last.step)}" y="${Y(last.price) - 14}" font-size="10.5" fill="${COL.bandText}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtPct((last.price / p0 - 1) * 100)}</text>`;
  }

  const bw = Math.max(1.4, step * .62);
  for (let k = 0; k < L; k++) {
    const b = bars[k];
    if (!b || b[3] == null) continue;
    const up = b[3] >= b[0], col = up ? COL.up : COL.down;
    const x = X(k - (L - 1));
    s += `<line x1="${x}" x2="${x}" y1="${Y(b[1])}" y2="${Y(b[2])}" stroke="${col}" stroke-width="${Math.max(0.8, step * 0.12)}"/>`;
    const yt = Y(Math.max(b[0], b[3])), yb2 = Y(Math.min(b[0], b[3]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.8, yb2 - yt)}" fill="${col}"/>`;
  }

  s += `<line x1="${X(0)}" x2="${X(0)}" y1="${PAD.t}" y2="${HH - PAD.b}" stroke="${COL.accent}" stroke-width="1" stroke-dasharray="4 4" opacity=".6"/>`;
  s += `<text x="${X(0) + 5}" y="${PAD.t + 13}" font-size="11" fill="${COL.accent}" font-family="Bahnschrift, Noto Sans SC, sans-serif">此时 →</text>`;
  s += `<text x="${X(0) + 5}" y="${PAD.t + 27}" font-size="10" fill="${COL.axis}" font-family="Bahnschrift, sans-serif">${esc(d.dates[SEL.i1])}</text>`;

  const rows = [];
  if (path.available && mainPts) {
    for (let k = 1; k < mainPts.length; k++) {
      const bq = BP[k] || null;
      rows.push({
        k: k,
        midPct: (mainPts[k].price / p0 - 1) * 100,
        loPct: bq ? (bq.lo / p0 - 1) * 100 : null,
        hiPct: bq ? (bq.hi / p0 - 1) * 100 : null,
        x: X(k), y: Y(mainPts[k].price)
      });
    }
  }
  if (rows.length) {
    s += `<g id="zdGuide" visibility="hidden" pointer-events="none">
        <line id="zdGline" x1="0" x2="0" y1="${PAD.t}" y2="${HH - PAD.b}" stroke="${COL.accent}" stroke-width="1" stroke-dasharray="3 3" opacity=".55"/>
        <circle id="zdGdot" r="3.2" fill="${COL.accent}" stroke="${COL.bg}" stroke-width="1.4"/>
      </g>
      <rect id="zdHit" x="${X(0)}" y="${PAD.t}" width="${W - PAD.r - X(0)}" height="${HH - PAD.t - PAD.b}" fill="transparent" style="cursor:crosshair"/>`;
  }
  s += '</g>';

  s += `<text x="${X(xmin)}" y="${HH - 6}" font-size="11" fill="${COL.axis}" font-family="Bahnschrift, sans-serif">${esc(d.dates[SEL.i0])}</text>`;
  Array.from(new Set([Math.round(Hn / 4), Math.round(Hn / 2), Math.round(3 * Hn / 4), Hn])).forEach(k => {
    if (k >= 1) s += `<text x="${X(k)}" y="${HH - 6}" font-size="10.5" fill="${COL.axisFaint}" text-anchor="middle" font-family="Bahnschrift, sans-serif">+${k}${esc(d.unit)}</text>`;
  });
  s += '</svg>';

  box.innerHTML = s;
  requestAnimationFrame(() => {
    if (box.scrollWidth > box.clientWidth + 2) box.scrollLeft = box.scrollWidth - box.clientWidth;
  });
  CHART_INFO = { rows: rows, p0: p0 };

  const hit = document.getElementById('zdHit');
  if (hit && rows.length) {
    const guide = document.getElementById('zdGuide');
    const gl = document.getElementById('zdGline');
    const gd = document.getElementById('zdGdot');
    const rd = document.getElementById('zdread');
    const defaultText = '鼠标移到右侧未来区：查看每一期的紫线与 80% 区间读数';
    hit.addEventListener('mousemove', ev => {
      const svg = box.querySelector('svg');
      const r = svg.getBoundingClientRect();
      if (!r.width) return;
      const vx = (ev.clientX - r.left) / r.width * W;
      let best = rows[0];
      rows.forEach(q => { if (Math.abs(q.x - vx) < Math.abs(best.x - vx)) best = q; });
      if (gl) { gl.setAttribute('x1', best.x); gl.setAttribute('x2', best.x); }
      if (gd) { gd.setAttribute('cx', best.x); gd.setAttribute('cy', best.y); }
      let t = `第 ${best.k} ${d.unit}后　｜　紫线 ${fmtPct(best.midPct)}`;
      if (best.loPct != null) t += `　｜　80% 区间 ${fmtPct(best.loPct)} ~ ${fmtPct(best.hiPct)}`;
      if (rd) rd.innerHTML = `<b>${esc(t)}</b>`;
      if (guide) guide.setAttribute('visibility', 'visible');
    });
    hit.addEventListener('mouseleave', () => {
      if (guide) guide.setAttribute('visibility', 'hidden');
      if (rd) rd.textContent = defaultText;
    });
  }
}

/* ---------------- 回放 ---------------- */
async function loadReplay() {
  const box = document.getElementById('rpchart');
  if (!box || !CUR) return;
  const sel = document.getElementById('rpback');
  const back = sel ? +sel.value : H;
  const L = SEL.i1 - SEL.i0 + 1;
  box.innerHTML = '<div class="idle">回放中…</div>';
  loadTrackStat();
  try {
    const j = await jget(`/api/replay?period=${PERIOD}&code=${encodeURIComponent(CUR.code)}&i1=${SEL.i1}&back=${back}&H=${H}&L=${L}`);
    drawReplay(box, j);
  } catch (e) {
    box.innerHTML = `<div class="error-state">回放不可用：${esc(e.message)}</div>`;
  }
}

async function loadTrackStat() {
  const el = document.getElementById('trackstat');
  if (!el) return;
  el.innerHTML = '';
  try {
    const j = await jget('/api/track?period=' + PERIOD + '&H=' + H + '&details=1&market=' + codeMarket(CUR && CUR.code));
    if (!j.available) return;
    let html = `<div class="track-grid">
      <div class="track-cell"><span>过去 ${esc(j.n)} 次回放</span><b>${esc(j.mae_pred_pt)}<small>pt</small></b><em>紫线逐期误差</em></div>
      <div class="track-cell"><span>不涨不跌平线</span><b>${esc(j.mae_flat_pt)}<small>pt</small></b><em>紫线更准 ${esc(j.win_pct)}%</em></div>
      <div class="track-cell"><span>80% 区间命中</span><b>${esc(j.cover_pct)}<small>%</small></b><em>终点方向命中 ${j.dir_hit_pct != null ? esc(j.dir_hit_pct) + '%' : '—'}</em></div>
    </div>`;
    const rows = j.rows || [];
    if (rows.length) {
      html += `<details class="rptable"><summary>展开 ${rows.length} 个历史时点的明细</summary>
        <div class="table-wrap"><table>
          <tr><th>股票</th><th>as_of</th><th>紫线误差 pt</th><th>平线 pt</th><th>区间覆盖</th><th>方向</th></tr>
          ${rows.map(r => `<tr><td>${esc(r.code)}</td><td>${esc(r.as_of)}</td><td>${esc(r.mae_pred_pt)}</td><td>${esc(r.mae_flat_pt)}</td><td>${esc(r.cover_pct)}%</td><td>${r.dir_hit ? '对' : '错'}</td></tr>`).join('')}
        </table></div></details>`;
    }
    el.innerHTML = html;
  } catch (e) { /* 没有汇总就算了 */ }
}

function drawReplay(box, r) {
  if (!r || !r.available) {
    box.innerHTML = `<div class="idle">回放不可用：${esc((r && r.reason) || '该时点算不出紫线')}</div>`;
    return;
  }
  const unit = unitOf(r.period);
  const n = r.avail;
  const W = 1180, HH = 216, pad = { l: 52, r: 24, t: 14, b: 28 };
  const X = i => pad.l + i / n * (W - pad.l - pad.r);
  const lo = [0].concat(r.band_lo), hi = [0].concat(r.band_hi);
  const pred = [0].concat(r.pred), act = [0].concat(r.actual);
  const ys = lo.concat(hi, pred, act).filter(Number.isFinite);
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .15 || 1;
  const Y = v => pad.t + (1 - (v - (y0 - pd)) / ((y1 + pd) - (y0 - pd))) * (HH - pad.t - pad.b);

  let s = `<div class="legend rplegend">
      <span><i class="sw-path"></i>当时紫线</span>
      <span><i class="sw-band"></i>当时 80% 区间</span>
      <span><i class="sw-actual"></i>后来实际</span>
    </div>`;
  s += `<svg viewBox="0 0 ${W} ${HH}" role="img" aria-label="回放：当时紫线与 80% 区间对后来实际走势">`;
  for (let t = 0; t <= 2; t++) {
    const v = (y0 - pd) + ((y1 + pd) - (y0 - pd)) * t / 2;
    s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${COL.grid}"/>`
      + `<text x="${pad.l - 6}" y="${Y(v) + 3.5}" font-size="10.5" fill="${COL.axis}" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmtPct(v, 0)}</text>`;
  }
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="${_cva('--ink-rgb', '.32')}" stroke-dasharray="2 4"/>`;
  let da = `M ${X(0)} ${Y(hi[0])}`;
  for (let i = 1; i <= n; i++) da += ` L ${X(i)} ${Y(hi[i])}`;
  for (let i = n; i >= 0; i--) da += ` L ${X(i)} ${Y(lo[i])}`;
  s += `<path d="${da} Z" fill="${_cva('--violet-deep-rgb', '.10')}"/>`;
  let d1 = `M ${X(0)} ${Y(hi[0])}`, d2 = `M ${X(0)} ${Y(lo[0])}`;
  for (let i = 1; i <= n; i++) { d1 += ` L ${X(i)} ${Y(hi[i])}`; d2 += ` L ${X(i)} ${Y(lo[i])}`; }
  s += `<path d="${d1}" fill="none" stroke="${COL.band}" stroke-width="1" stroke-dasharray="4 3" opacity=".78"/>`;
  s += `<path d="${d2}" fill="none" stroke="${COL.band}" stroke-width="1" stroke-dasharray="4 3" opacity=".78"/>`;
  let dp = `M ${X(0)} ${Y(0)}`;
  for (let i = 1; i <= n; i++) dp += ` L ${X(i)} ${Y(pred[i])}`;
  s += `<path d="${dp}" fill="none" stroke="${COL.path}" stroke-width="2.2" stroke-linejoin="round"/>`;
  let dact = `M ${X(0)} ${Y(0)}`;
  for (let i = 1; i <= n; i++) dact += ` L ${X(i)} ${Y(act[i])}`;
  s += `<path d="${dact}" fill="none" stroke="${COL.gold}" stroke-width="2.2" stroke-linejoin="round"/>`;
  s += `<text x="${pad.l}" y="${HH - 5}" font-size="10.5" fill="${COL.axis}" font-family="Bahnschrift, sans-serif">${esc(r.as_of)}（当时）</text>`;
  s += `<text x="${W - pad.r}" y="${HH - 5}" font-size="10.5" fill="${COL.axis}" text-anchor="end" font-family="Bahnschrift, sans-serif">之后 ${n} ${esc(unit)}</text>`;
  s += '</svg>';
  box.innerHTML = s + `<div class="rpstat">回看 <b>${esc(r.back)} ${esc(unit)}</b>（当时 ${esc(r.as_of)} · 现价 ${fmtPrice(r.price)}）：紫线逐期误差 <b>${esc(r.mae_pred_pt)}pt</b>，不涨不跌平线 ${esc(r.mae_flat_pt)}pt → ${r.better_than_flat ? '紫线略好' : '紫线更差'}；80% 区间命中 <b>${esc(r.cover_pct)}%</b>；紫线终点 ${fmtPct(r.pred_end_pct)}，实际 ${fmtPct(r.act_end_pct)} <span class="muted">（紫线＝可能的样子，不是预测）</span></div>`;
}

/* ---------------- 核对最新数据（只抓当前这一只） ---------------- */
const _updbtn = document.getElementById('updbtn');
if (_updbtn) _updbtn.addEventListener('click', async () => {
  if (!CUR) return;
  const tip = document.getElementById('updtip');
  _updbtn.disabled = true; tip.textContent = '核对中…';
  try {
    const r = await fetch('/api/update?code=' + encodeURIComponent(CUR.code), { method: 'POST' });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
    for (;;) {
      await new Promise(res => setTimeout(res, 1000));
      const st = await _updStatus();
      if (st.running) continue;
      tip.textContent = st.msg || (st.ok ? '完成' : '失败');
      if (st.changed) { await loadStocks(); await loadOverview(); }
      break;
    }
  } catch (e) {
    tip.textContent = '失败：' + e.message;
    if (typeof _updResume === 'function') _updResume();
  } finally {
    _updbtn.disabled = false;
  }
});

/* ---------------- 更新全市场：进度面板 / 重复点击接上现有任务 ---------------- */
const _updall = document.getElementById('updallbtn');
const _updpanel = document.getElementById('updpanel');
let _updWatchRunning = false;
let _updHideTimer = 0;
let _updMarket = 'cn';

function _updSleep(ms) { return new Promise(r => setTimeout(r, ms)); }
function _updFmtElapsed(s) {
  if (s == null) return '—';
  s = Math.max(0, Number(s));
  return s >= 60 ? Math.floor(s / 60) + 'm ' + Math.round(s % 60) + 's' : Math.round(s) + 's';
}
function _updSetBtn(busy, label) {
  if (!_updall) return;
  _updall.disabled = !!busy;
  _updall.textContent = label || (busy ? '更新中…' : '更新全市场');
}
function _updHidePanel() { if (_updpanel) _updpanel.hidden = true; }

function _updShowPanel(st) {
  if (!_updpanel) return;
  clearTimeout(_updHideTimer);
  _updpanel.hidden = false;
  _updpanel.classList.toggle('is-error', st.ok === false && !st.running);
  const pct = Math.max(0, Math.min(100, Number(st.percent) || 0));
  let title = '全市场更新';
  let pctText = Math.round(pct) + '%';
  let msg = st.detail || '正在更新全市场…';
  let sub = '';
  if (st.running && st.mode === 'all') {
    if (st.phase === 'universe') { title = '全市场更新 · 准备'; msg = '正在抓取股票清单…'; }
    else if (st.phase === 'fetch') {
      title = '全市场更新 · 抓取日线';
      msg = st.total ? `已抓 ${st.done || 0} / ${st.total} 只 · 成功 ${st.ok_count || 0} · 失败 ${st.fail_count || 0}` : (st.detail || '正在抓取日线…');
    } else if (st.phase === 'panel') { title = '全市场更新 · 重建面板'; msg = '日线已抓完，正在重建日 / 周 / 月面板（约 10–30 秒）…'; }
    else if (st.phase === 'cache') { title = '全市场更新 · 收尾'; msg = '清理旧缓存…'; }
    sub = `已用时 ${_updFmtElapsed(st.elapsed_sec)} · 离开本页也会继续`;
  } else if (st.running) {
    title = '等待前面的任务'; pctText = '—';
    msg = st.mode === 'one' ? '正在核对单只股票，结束后会自动开始全市场更新…' : '正在处理另一个任务，结束后会自动开始全市场更新…';
    sub = '不用重复点击，页面会自动接上';
  } else {
    title = st.ok === false ? '全市场更新失败' : '全市场更新完成';
    pctText = st.ok === false ? '—' : '100%';
    msg = st.msg || (st.ok === false ? '全市场更新失败' : '全市场更新完成');
    sub = st.elapsed_sec != null ? `总用时 ${_updFmtElapsed(st.elapsed_sec)}` : '';
  }
  const set = (id, txt) => { const e = document.getElementById(id); if (e) e.textContent = txt; };
  set('updTitle', title); set('updPct', pctText); set('updMsg', msg); set('updSub', sub);
  const bar = document.getElementById('updBar'), fill = document.getElementById('updFill');
  if (bar) bar.setAttribute('aria-valuenow', String(Math.round(pct)));
  if (fill) fill.style.width = pct + '%';
}

function _updShowError(msg) {
  if (!_updpanel) return;
  _updpanel.hidden = false;
  _updpanel.classList.add('is-error');
  const set = (id, txt) => { const e = document.getElementById(id); if (e) e.textContent = txt; };
  set('updTitle', '全市场更新失败'); set('updPct', '—'); set('updMsg', '失败：' + msg);
  set('updSub', '可以再点一次「更新全市场」重试');
  const bar = document.getElementById('updBar'), fill = document.getElementById('updFill');
  if (bar) bar.setAttribute('aria-valuenow', '0');
  if (fill) fill.style.width = '0%';
  clearTimeout(_updHideTimer);
  _updHideTimer = setTimeout(_updHidePanel, 18000);
}

async function _updStatus() {
  return await (await fetch('/api/update/status', { cache: 'no-store' })).json();
}
async function _updPostAll(market) {
  const mk = market || _updMarket || 'cn';
  const r = await fetch('/api/update_all?market=' + encodeURIComponent(mk), { method: 'POST' });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}

async function _updWatchAll(waitThenStart) {
  if (_updWatchRunning) return;
  _updWatchRunning = true;
  let sawAll = false;
  let pendingStart = !!waitThenStart;
  let netFail = 0;
  try {
    for (;;) {
      let st;
      try { st = await _updStatus(); netFail = 0; }
      catch (e) { if (++netFail >= 5) throw e; await _updSleep(1500); continue; }
      if (st.running) {
        const ours = st.mode === 'all' && (!st.market || st.market === _updMarket);
        if (ours) { sawAll = true; pendingStart = false; _updShowPanel(st); _updSetBtn(true, '更新中…'); }
        else { _updShowPanel(st); _updSetBtn(true, '等待中…'); }
        await _updSleep(1200); continue;
      }
      if (sawAll) {
        _updShowPanel(st); _updSetBtn(false);
        if (st.ok) { try { await loadStocks(); await loadOverview(); } catch (e) {} }
        _updHideTimer = setTimeout(_updHidePanel, st.ok ? 14000 : 20000);
        break;
      }
      if (pendingStart) {
        pendingStart = false;
        let jj;
        try { jj = await _updPostAll(_updMarket); }
        catch (e) { _updShowError(e.message); _updSetBtn(false); break; }
        if (jj.started) { sawAll = true; await _updSleep(500); continue; }
        if (jj.already) {
          const ss = jj.status || {};
          if (ss.mode === 'all' && (!ss.market || ss.market === _updMarket)) sawAll = true;
          else if (ss.running) pendingStart = true;
          await _updSleep(700); continue;
        }
        await _updSleep(500); continue;
      }
      _updSetBtn(false); break;
    }
  } catch (e) {
    _updShowError(e.message); _updSetBtn(false);
  } finally {
    _updWatchRunning = false;
  }
}

async function _updStartAll() {
  if (_updWatchRunning) return;
  _updMarket = codeMarket(CUR && CUR.code);
  clearTimeout(_updHideTimer);
  _updSetBtn(true, '更新中…');
  const tip = document.getElementById('updtip'); if (tip) tip.textContent = '';
  let jj;
  try { jj = await _updPostAll(_updMarket); }
  catch (e) { _updShowError(e.message); _updSetBtn(false); return; }
  if (jj.started) {
    _updShowPanel({ running: true, mode: 'all', phase: 'universe', percent: 0, elapsed_sec: 0 });
    await _updWatchAll(false);
  } else if (jj.already) {
    const st = jj.status || {};
    _updShowPanel(st);
    // 别的市场正在跑全市场任务时，也要等它结束后再启动当前市场，不能把它当成自己的任务
    const waitThenStart = st.mode === 'one' || (st.mode === 'all' && st.market && st.market !== _updMarket);
    await _updWatchAll(waitThenStart);
  } else {
    await _updWatchAll(false);
  }
}

async function _updResume() {
  if (!_updall) return;
  try {
    const st = await _updStatus();
    if (st.running) {
      if (st.mode === 'all') { _updMarket = st.market || 'cn'; _updShowPanel(st); _updSetBtn(true, '更新中…'); _updWatchAll(false); }
      else { const tip = document.getElementById('updtip'); if (tip) tip.textContent = '正在核对最新…'; }
      return;
    }
    if (st.mode === 'all' && st.finished_at && st.ok && (Date.now() / 1000 - st.finished_at) < 180) {
      _updShowPanel(st);
      _updHideTimer = setTimeout(_updHidePanel, 9000);
    }
  } catch (e) {}
}

if (_updall) _updall.addEventListener('click', _updStartAll);

/* ---------------- 事件绑定 ---------------- */
$('#q').addEventListener('input', renderSug);
$('#q').addEventListener('focus', () => {
  if (CUR && $('#q').value === CUR.name + ' ' + plainCode(CUR.code)) {
    setTimeout(() => { try { $('#q').select(); } catch (e) {} }, 0);
  }
});
$('#q').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { e.preventDefault(); setSugIdx(SUG_IDX + 1); return; }
  if (e.key === 'ArrowUp') { e.preventDefault(); setSugIdx(SUG_IDX - 1); return; }
  if (e.key === 'Enter') {
    if (SUG_IDX >= 0 && SUG_ITEMS[SUG_IDX]) { e.preventDefault(); chooseStock(SUG_ITEMS[SUG_IDX]); }
    else if (SUG_ITEMS.length && $('#sug').classList.contains('on')) { e.preventDefault(); chooseStock(SUG_ITEMS[0]); }
    return;
  }
  if (e.key === 'Escape') { closeSug(); $('#q').blur(); }
});
$('#sug').addEventListener('click', e => {
  const li = e.target.closest('li[data-idx]');
  if (!li) return;
  chooseStock(SUG_ITEMS[Number(li.dataset.idx)]);
});
$('#sug').addEventListener('mousemove', e => {
  const li = e.target.closest('li[data-idx]');
  if (li && Number(li.dataset.idx) !== SUG_IDX) setSugIdx(Number(li.dataset.idx));
});
document.addEventListener('click', e => {
  if (!e.target.closest || !e.target.closest('.search')) closeSug();
});

$('#segP').addEventListener('click', async e => {
  const b = e.target.closest('button[data-v]');
  if (!b || b.dataset.v === PERIOD) return;
  PERIOD = b.dataset.v;
  setSegUI();
  closeSug();
  try {
    await loadStocks();
    await loadOverview();
  } catch (err) {
    $('#result').innerHTML = errorHtml(err.message);
  }
});
$('#hsel').addEventListener('change', () => {
  H = +$('#hsel').value;
  runAnalysis();
});

$('#quickLens').addEventListener('click', e => {
  const b = e.target.closest('button[data-len]');
  if (!b || !OV) return;
  const n = Math.min(Number(b.dataset.len), OV.last - OV.first + 1);
  SEL = { i0: OV.last - n + 1, i1: OV.last };
  drawPicker();
  updateSelInfo();
  runAnalysis();
});
$('#selPrev').addEventListener('click', () => {
  if (!OV || SEL.i0 <= OV.first) return;
  SEL.i0 -= 1; SEL.i1 -= 1;
  paintSel();
  runAnalysis();
});
$('#selNext').addEventListener('click', () => {
  if (!OV || SEL.i1 >= OV.last) return;
  SEL.i0 += 1; SEL.i1 += 1;
  paintSel();
  runAnalysis();
});

$('#archiveBtn').addEventListener('click', openArchive);
$('#archiveClose').addEventListener('click', () => closeArchive(true));
$('#archiveScrim').addEventListener('click', () => closeArchive(true));
$('#archiveList').addEventListener('click', async e => {
  const open = e.target.closest('[data-open]');
  if (open) { await restoreSaved(open.dataset.open); return; }
  const del = e.target.closest('[data-del]');
  if (del) {
    SAVED = SAVED.filter(x => x.id !== del.dataset.del);
    persistSaved();
    toast('已删除这条档案');
  }
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && document.body.classList.contains('archive-open')) { closeArchive(true); return; }
  const tag = (e.target && e.target.tagName ? e.target.tagName : '').toLowerCase();
  const typing = ['input', 'textarea', 'select'].indexOf(tag) >= 0 || (e.target && e.target.isContentEditable);
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    const q = $('#q'); if (q) { q.focus(); q.select(); }
    return;
  }
  if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    const q = $('#q'); if (q) { q.focus(); q.select(); }
  }
});

window.addEventListener('scroll', () => {
  const tb = $('#toolbar');
  if (tb) tb.classList.toggle('is-stuck', window.scrollY > 36);
}, { passive: true });

/* ---------------- 健康状态 ---------------- */
async function loadHealth() {
  try {
    const h = await jget('/api/health?market=all');
    if (!h || !h.ok) return;
    const nTxt = h.N != null ? Number(h.N).toLocaleString('en-US') : '—';
    const statN = $('#statN'), statT = $('#statT'), fi = $('#footinfo');
    if (statN) statN.textContent = nTxt;
    if (statT) statT.textContent = h.T != null ? String(h.T) : '—';
    if (fi) fi.textContent = `周线面板 ${h.T} 根 × ${nTxt} 只 · 区间标定 ${h.band_z} 档`;
  } catch (e) {}
}

/* ---------------- 启动 ---------------- */
if (window.AtlasWatch) AtlasWatch.bindAdd(document, { toast: msg => toast(msg) });
(async function init() {
  renderArchive();
  try {
    const shared = readAtlasCtx();
    const wp = URLQ.get('period') || (shared && shared.period) || (LS && LS.period);
    if (wp && ['d', 'w', 'm'].indexOf(wp) >= 0) PERIOD = wp;
    setSegUI();
    await loadStocks();
    const want = URLQ.get('code') || (shared && shared.code) || (LS && LS.code);
    CUR = (want && STOCKS.find(s => s.code === want))
      || STOCKS.find(s => s.code === 'sz300979') || STOCKS[0];
    if (!CUR) throw new Error('股票列表为空，请先更新数据');
    $('#q').value = CUR.name + ' ' + plainCode(CUR.code);
    loadHealth();
    _updResume();
    await loadOverview();
  } catch (e) {
    $('#result').innerHTML = errorHtml(e.message);
  }
})();

/* ---------- 主题切换：纸本浅色 / 夜版（localStorage 持久化；切换后重载让 SVG 图表用新配色重画） ---------- */
(function themeToggle() {
  var rootEl = document.documentElement;
  var btn = document.getElementById('themeToggle');
  if (!btn) return;
  function label() {
    var dark = rootEl.getAttribute('data-theme') === 'dark';
    btn.textContent = dark ? '☀ 白色' : '☾ 深色';
    btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
  }
  label();
  btn.addEventListener('click', function () {
    var next = rootEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('atlas-theme', next); } catch (e) {}
    if (next === 'dark') rootEl.setAttribute('data-theme', 'dark');
    else rootEl.removeAttribute('data-theme');
    location.reload();
  });
})();
