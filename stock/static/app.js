'use strict';
/* A股图鉴 · 看股 */
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
let STOCKS = [], D = null, CUR = null, SEQ = 0, SUG = [], SUG_IDX = -1;
let WATCH_QUOTES = {};
let MA_CACHE = null, VMA_CACHE = null, MACD_CACHE = null, CHART_DRAG = null;
const state = { period: 'd', range: '1y', view: null };
const RANGE_BARS = { d: { '1y': 252, '3y': 756 }, w: { '1y': 52, '3y': 156 }, m: { '1y': 12, '3y': 36 } };
const _cv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const C = { up: _cv('--up') || '#be3627', down: _cv('--down') || '#0b7a63', accent: _cv('--accent') || '#1f4b8c', grid: `rgba(${_cv('--ink-rgb')}, .075)`, axis: `rgba(${_cv('--ink-rgb')}, .46)`, muted: _cv('--muted') || '#645f53', text: _cv('--text') || '#191713', violet: _cv('--violet') || '#5b4a9e', gold: _cv('--gold') || '#8a671c', ma5: _cv('--c-ma5') || '#b86a00', ma10: _cv('--c-ma10') || '#1d7bae', gridFaint: `rgba(${_cv('--ink-rgb')}, .035)`, gridSoft: `rgba(${_cv('--ink-rgb')}, .07)`, zero: `rgba(${_cv('--ink-rgb')}, .16)`, lineMid: `rgba(${_cv('--ink-rgb')}, .48)`, crossBg: _cv('--c-cross-bg') || '#fffdf7', accentSoft: `rgba(${_cv('--accent-rgb')}, .55)` };
const CW = 1280, CPADL = 64, CPADR = 54;

function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
/* 审计修复 #15：外链只放行 http(s)，防上游数据注入 javascript: 等 scheme */
function safeUrl(u) { u = String(u == null ? '' : u).trim(); return /^https?:\/\//i.test(u) ? u : ''; }
function escUrl(u) { return esc(safeUrl(u)); }
function fnum(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : Number(x).toFixed(nd); }
function fpct(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : (Number(x) > 0 ? '+' : '') + Number(x).toFixed(nd) + '%'; }
function fvol(v) { if (v == null || !Number.isFinite(Number(v))) return '—'; v = Number(v); if (v >= 1e8) return (v / 1e8).toFixed(2) + '亿'; if (v >= 1e4) return (v / 1e4).toFixed(1) + '万'; return v.toFixed(0); }
function cls(v) { return v == null ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : ''); }
function mkName(m) { return m === 'us' ? 'US' : 'CN'; }
function dateLabel(d, period) { return period === 'm' ? String(d).slice(0, 7) : String(d).slice(2); }

function _emaArr(vals, span) {
  const out = new Array(vals.length).fill(null), a = 2 / (span + 1);
  let prev = null;
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i];
    if (v == null || !Number.isFinite(v)) continue;
    prev = prev == null ? v : a * v + (1 - a) * prev;
    out[i] = prev;
  }
  return out;
}
function _maArr(vals, n) {
  const out = new Array(vals.length).fill(null);
  let sum = 0, cnt = 0;
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i];
    if (v != null && Number.isFinite(v)) { sum += v; cnt++; }
    if (i >= n) {
      const old = vals[i - n];
      if (old != null && Number.isFinite(old)) { sum -= old; cnt--; }
    }
    if (i >= n - 1 && cnt === n) out[i] = sum / n;
  }
  return out;
}
function buildIndCaches() {
  /* 审计修复 #8：日线优先用后端 /api/stock 的 series（与指标卡同口径，停牌压缩后计算）；
     周/月线后端不给 series，退回本地按「有效收盘压缩」计算，与后端 _stats 口径一致。 */
  const se = (state.period === 'd' && D.series) ? D.series : null;
  const validIdx = [];
  for (let i = 0; i < D.c.length; i++) if (D.c[i] != null && Number.isFinite(D.c[i])) validIdx.push(i);
  const closes = validIdx.map(i => D.c[i]);
  const expand = (vals, nd) => {
    const out = new Array(D.c.length).fill(null);
    for (let k = 0; k < vals.length; k++) {
      const v = vals[k];
      if (v != null && Number.isFinite(v)) out[validIdx[k]] = nd == null ? v : Number(v.toFixed(nd));
    }
    return out;
  };
  const maCompact = n => {
    const vals = new Array(closes.length).fill(null);
    if (closes.length >= n) {
      let sum = 0;
      for (let i = 0; i < closes.length; i++) {
        sum += closes[i];
        if (i >= n) sum -= closes[i - n];
        if (i >= n - 1) vals[i] = sum / n;
      }
    }
    return expand(vals, 2);
  };
  MA_CACHE = {};
  [5, 10, 20, 60].forEach(n => { MA_CACHE[n] = se ? se['ma' + n] : maCompact(n); });
  VMA_CACHE = _maArr(D.v, 5);   // 量均5 保持原口径（按日历 bar）
  if (se && se.macd) {
    MACD_CACHE = { dif: se.macd.dif, dea: se.macd.dea, hist: se.macd.hist };
  } else {
    const e12 = _emaArr(closes, 12), e26 = _emaArr(closes, 26);
    const dif = closes.map((v, i) => (e12[i] != null && e26[i] != null) ? e12[i] - e26[i] : null);
    const dea = _emaArr(dif, 9);
    const hist = dif.map((v, i) => (v != null && dea[i] != null) ? (v - dea[i]) * 2 : null);
    MACD_CACHE = { dif: expand(dif, 3), dea: expand(dea, 3), hist: expand(hist, 3) };
  }
}
function baseView() {
  const cnt = state.range === 'all' ? 0 : (RANGE_BARS[state.period] && RANGE_BARS[state.period][state.range] || 0);
  return { i0: cnt ? Math.max(D.first, D.last - cnt + 1) : D.first, i1: D.last };
}
function zoomChart(factor, frac) {
  if (!D) return;
  const total = D.last - D.first + 1;
  const b = state.view || baseView();
  const span = Math.min(total, b.i1 - b.i0 + 1);
  const minBars = Math.min(total, state.period === 'm' ? 6 : 20);
  const nspan = Math.max(minBars, Math.min(total, Math.round(span * factor)));
  const f = Math.max(0, Math.min(1, frac == null ? 0.5 : frac));
  const anchor = b.i0 + f * (span - 1);
  let i0 = Math.round(anchor - f * (nspan - 1));
  i0 = Math.max(D.first, Math.min(D.last - nspan + 1, i0));
  const i1 = i0 + nspan - 1;
  if (span === nspan && i0 === b.i0 && i1 === b.i1) return;
  state.view = { i0, i1 };
  drawChart();
}

function closeSug() { const b = $('#sug'); if (b) { b.classList.remove('on'); b.innerHTML = ''; } SUG = []; SUG_IDX = -1; $('#q').setAttribute('aria-expanded', 'false'); }
function renderSug() {
  const q = $('#q').value.trim().toLowerCase(); const box = $('#sug');
  if (!q) { closeSug(); return; }
  SUG = STOCKS.filter(s => s.code.toLowerCase().includes(q) || String(s.name).toLowerCase().includes(q)).slice(0, 20);
  if (!SUG.length) { box.innerHTML = '<li class="sug-empty">没有匹配的股票</li>'; box.classList.add('on'); $('#q').setAttribute('aria-expanded', 'true'); return; }
  box.innerHTML = SUG.map((s, i) => `<li role="option" aria-selected="false" data-i="${i}"><span class="sug-name">${esc(s.name)}</span><span class="sug-meta"><span class="sug-code">${esc(s.code.replace(/^us/i, ''))}</span><span class="sug-mkt">${esc(mkName(s.market))}</span></span></li>`).join('');
  box.classList.add('on'); $('#q').setAttribute('aria-expanded', 'true'); SUG_IDX = -1;
}
function setSugIdx(n) {
  if (!SUG.length) return; SUG_IDX = (n + SUG.length) % SUG.length;
  Array.from($('#sug').children).forEach((li, i) => li.classList.toggle('active', i === SUG_IDX));
  $('#q').setAttribute('aria-activedescendant', 'sug-' + SUG_IDX);
}
function choose(s) {
  if (!s) return;
  CUR = s;
  $('#q').value = s.name + ' ' + s.code.replace(/^us/i, '');
  closeSug();
  try { history.replaceState(null, '', '?code=' + encodeURIComponent(s.code) + '&period=' + state.period); } catch (e) {}
  loadStock();
}

function setSeg(id, value) {
  $$(id + ' button').forEach(b => { const on = b.dataset.v === value; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
}

function statCard(label, value, klass, small) {
  return `<div class="stat"><span>${esc(label)}</span><b class="${klass || ''}">${esc(value)}</b>${small ? `<small>${esc(small)}</small>` : ''}</div>`;
}

function indCard(label, value, klass, small) {
  return `<div class="ind"><span>${esc(label)}</span><b class="${klass || ''}">${esc(value)}</b>${small ? `<small>${esc(small)}</small>` : ''}</div>`;
}

const RECENT_KEY = 'atlas_stock_recent_v1';
function readRecent() {
  try { const a = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); return Array.isArray(a) ? a : []; } catch (e) { return []; }
}
function addRecent(code, name, market) {
  try {
    const list = readRecent().filter(x => x && x.code !== code);
    list.unshift({ code, name, market });
    localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, 6)));
  } catch (e) {}
  renderRecent();
}
function renderRecent() {
  const el = $('#stockRecent'); if (!el) return;
  const list = readRecent();
  el.hidden = !list.length;
  el.innerHTML = list.length ? '<span>最近查看</span>' + list.map(s =>
    `<button type="button" data-code="${esc(s.code)}" data-name="${esc(s.name)}" data-market="${esc(s.market)}">${esc(s.name)}</button>`).join('') : '';
}

/* ---------------- P4 · 我的关注（共享存储 AtlasWatch：分组 / 顺序 / 去重 / 行情缓存） ---------------- */
function aw() { return window.AtlasWatch || null; }
function readWatch() {
  const A = aw(); if (!A) return [];
  return A.allEntries().map(e => ({ code: e.code, name: A.nameOf(e.code), market: (A.meta(e.code) || {}).market || (String(e.code).startsWith('us') ? 'us' : 'cn') }));
}
function isWatched(code) { const A = aw(); return !!A && A.isWatched(code); }
function quoteOfD() {
  const s = (D && D.stats) || {};
  const ind = (D && D.industry && D.industry.available) ? D.industry : {};
  return { code: D.code, name: D.name, market: D.market, price: s.price, chg_pct: s.chg_pct, ret5: s.ret5, ret20: s.ret20,
           date: D.last_date, industry: ind.sw1 || null, sw2: ind.sw2 || null };
}
function updateWatchBtn() {
  const b = $('#watchBtn'); if (!b) return;
  if (!D) { b.hidden = true; return; }
  b.hidden = false;
  const A = aw();
  const on = isWatched(D.code);
  b.classList.toggle('on', on);
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  b.textContent = on ? '★ 已关注' : '☆ 加关注';
  b.title = on ? '从我的关注移出' : ('加入我的关注（' + (A ? A.targetGroup().name : '重点关注') + '）');
}
function watchItemHtml(code) {
  const A = aw();
  const m = A.meta(code) || {};
  const q = A.getQuote(code) || {};
  const name = q.name || m.name || code;
  const market = m.market || (String(code).startsWith('us') ? 'us' : 'cn');
  return `<div class="watch-item${D && D.code === code ? ' on' : ''}" data-code="${esc(code)}">
      <button type="button" class="watch-main" data-pick="${esc(code)}" title="查看 ${esc(name)}">
        <span class="watch-name">${esc(name)}<em>${esc(mkName(market))} · ${esc(String(code).replace(/^us/i, ''))}</em></span>
        <span class="watch-quote"><b>${q.price == null ? '—' : fnum(q.price, 2)}</b><i class="${cls(q.chg_pct)}">${q.chg_pct == null ? '—' : fpct(q.chg_pct)}</i><small>20日 <span class="${cls(q.ret20)}">${q.ret20 == null ? '—' : fpct(q.ret20)}</span></small></span>
      </button>
      <button type="button" class="watch-del" data-del="${esc(code)}" aria-label="从我的关注移出 ${esc(name)}" title="从我的关注移出">×</button>
    </div>`;
}
function renderWatch() {
  const box = $('#stockWatch'), cnt = $('#watchCount'); if (!box) return;
  const A = aw();
  if (!A) { box.innerHTML = '<div class="watch-empty">关注组件未载入（atlas-watch.js 缺失）。</div>'; return; }
  const total = A.total();
  const panel = $('#watchPanel'); if (panel) panel.classList.toggle('is-empty', !total);
  if (cnt) cnt.textContent = total + ' 只';
  if (!total) {
    box.innerHTML = '<div class="watch-empty">还没有关注。打开一只股票，点名称旁的「☆ 加关注」。</div>';
    return;
  }
  box.innerHTML = A.groups().map(g => g.codes.length
    ? `<div class="wg-label">${esc(g.name)}<span>${g.codes.length}</span></div>` + g.codes.map(watchItemHtml).join('')
    : '').join('');
}
async function refreshWatchQuotes() {
  const A = aw(); if (!A) return;
  const codes = A.allCodes(); if (!codes.length) return;
  try {
    const j = await fetch('api/quotes?codes=' + encodeURIComponent(codes.join(',')), { cache: 'no-store' }).then(r => r.json());
    if (!j || !j.ok) return;
    const map = {};
    (j.quotes || []).forEach(q => { map[q.code] = q; });
    A.saveQuotes(map);
    renderWatch();
  } catch (e) {}
}
function syncWatchQuote() {
  const A = aw(); if (!D || !A || !A.isWatched(D.code)) return;
  const merged = Object.assign({}, A.getQuote(D.code) || {}, quoteOfD());
  A.saveQuotes({ [D.code]: merged });
  renderWatch();
}
function toggleWatch() {
  const A = aw(); if (!D || !A) return;
  const res = A.toggle(D.code, D.name);
  if (!res.ok && res.why === 'max') {
    const b = $('#watchBtn');
    if (b) { b.textContent = '最多 80 只'; setTimeout(() => { if (b.isConnected) updateWatchBtn(); }, 1500); }
  }
  renderWatch(); updateWatchBtn();
  if (res.ok) refreshWatchQuotes();
}

function renderDeep() {
  const s = D.stats || {};
  const rows = [
    ['5日', s.ret5, s.rel5], ['20日', s.ret20, s.rel20], ['60日', s.ret60, s.rel60],
    ['120日', s.ret120, s.rel120], ['1年', s.ret252, s.rel252], ['年初至今', s.ytd, s.rel_ytd]
  ];
  $('#stockPerf').innerHTML = rows.map(([label, v, rel]) =>
    `<div class="perf-row"><span>${esc(label)}</span><b class="${cls(v)}">${fpct(v)}</b><i class="${cls(rel)}">${rel == null ? '—' : fpct(rel)}</i></div>`).join('');
  $('#stkIndMeta').textContent = `日线 · 截至 ${D.last_date}`;
  const bias = m => (s.price != null && m != null && m > 0) ? (s.price / m - 1) * 100 : null;
  const maCard = n => {
    const v = s['ma' + n], b = bias(v);
    return indCard('MA' + n, fnum(v, 2), '', b == null ? '' : `乖离 ${fpct(b, 1)}`);
  };
  const rsi = s.rsi14;
  const rsiState = rsi == null ? '' : rsi >= 70 ? '超买区' : rsi <= 30 ? '超卖区' : '中性区';
  const rsiCls = rsi == null ? '' : rsi >= 70 ? 'up' : rsi <= 30 ? 'down' : '';
  const m = s.macd || {}, k = s.kdj || {};
  const mh = m.hist;
  $('#stockIndicators').innerHTML = [
    maCard(5), maCard(10), maCard(20), maCard(60),
    indCard('RSI14', fnum(rsi, 1), rsiCls, rsiState),
    indCard('量比', s.vol_ratio == null ? '—' : fnum(s.vol_ratio, 2) + 'x', '', '当日量 / 20日均量'),
    indCard('MACD', m.dif == null ? '—' : fnum(m.dif, 3), mh == null ? '' : (mh >= 0 ? 'up' : 'down'),
      `DEA ${fnum(m.dea, 3)} · HIST ${mh == null ? '—' : (mh > 0 ? '+' : '') + fnum(mh, 3)}`),
    indCard('KDJ', k.k == null ? '—' : fnum(k.k, 1), '', `D ${fnum(k.d, 1)} · J ${fnum(k.j, 1)}`)
  ].join('');
}

const _gp = (k, o) => (window.AtlasGuide ? AtlasGuide.pop(k, o) : '');

/* ---------------- V1.0 一眼看懂（第一层：趋势 / 相对大盘 / 风险 / 位置） ---------------- */
function trendState(s) {
  s = s || {};
  if (s.price == null || s.ma20 == null || s.ma60 == null || s.ret20 == null) {
    return { label: '—', tone: '', text: '数据不足，暂不判断趋势。' };
  }
  if (s.price > s.ma20 && s.ma20 > s.ma60 && s.ret20 > 0) {
    return { label: '偏强', tone: 'up', text: '现价在 MA20 上方，MA20 在 MA60 上方，20 日收益为正。' };
  }
  if (s.price < s.ma20 && s.ma20 < s.ma60 && s.ret20 < 0) {
    return { label: '偏弱', tone: 'down', text: '现价在 MA20 下方，MA20 在 MA60 下方，20 日收益为负。' };
  }
  return { label: '震荡', tone: '', text: '价格 / 均线 / 20 日收益没有同向排列。' };
}

function renderVerdict() {
  const box = $('#stockVerdict'); if (!box || !D) return;
  const s = D.stats || {};
  const tr = trendState(s);
  const rel = s.rel20;
  const vol = s.vol20_pct, mdd = s.mdd1y_pct, pos = s.range_pos;
  const relWord = rel == null ? '—' : (rel > 0 ? '跑赢' : rel < 0 ? '跑输' : '持平');
  const v = rel == null ? '—' : (rel > 0 ? '+' : '') + Number(rel).toFixed(1) + 'pt';
  box.innerHTML = `<div class="verdict-grid">
    <div class="vcard"><span class="v-k">趋势状态</span><b class="v-v ${tr.tone}">${tr.label}</b><p>${esc(tr.text)}</p>
      ${_gp('trend_state', { value: tr.label, state: tr.tone === 'up' ? '偏强' : tr.tone === 'down' ? '偏弱' : '震荡', label: '趋势状态怎么读' })}</div>
    <div class="vcard"><span class="v-k">相对大盘 · 20日</span><b class="v-v ${cls(rel)}">${v}</b>
      <p>${rel == null ? '—' : '20 日' + relWord + '等权全市场 ' + Math.abs(Number(rel)).toFixed(1) + ' 个百分点'}</p>
      ${_gp('rel_market', { value: v, state: relWord, label: '相对大盘怎么读' })}</div>
    <div class="vcard"><span class="v-k">风险 · 近1年最大回撤</span><b class="v-v down">${mdd == null ? '—' : fnum(mdd, 1) + '%'}</b>
      <p>20日年化波动 ${vol == null ? '—' : fnum(vol, 1) + '%'} · 52周位置 ${pos == null ? '—' : fnum(pos, 1) + '%'}</p>
      ${_gp('mdd1y', { value: mdd == null ? '—' : fnum(mdd, 1) + '%', state: '历史已发生', label: '最大回撤怎么读' })}</div>
    <div class="vcard"><span class="v-k">价格位置 · 52周</span><b class="v-v">${pos == null ? '—' : fnum(pos, 1) + '%'}</b>
      <p>距高 ${fpct(s.dist_high, 1)} · 距低 ${fpct(s.dist_low, 1)}</p>
      ${_gp('range_pos', { value: pos == null ? '—' : fnum(pos, 1) + '%', state: '0% 低 / 100% 高', label: '52周位置怎么读' })}</div>
  </div>`;
}

function renderRisk() {
  const box = $('#stockRisk'); if (!box || !D) return;
  const s = D.stats || {};
  box.innerHTML = `<div class="ind-grid">
      ${indCard('20日年化波动', s.vol20_pct == null ? '—' : fnum(s.vol20_pct, 1) + '%', '', '对数收益 × √252')}
      ${indCard('60日年化波动', s.vol60_pct == null ? '—' : fnum(s.vol60_pct, 1) + '%', '', s.vol20_pct != null && s.vol60_pct != null ? (s.vol20_pct >= s.vol60_pct ? '短期比中期更晃' : '短期比中期安静') : '')}
      ${indCard('近1年最大回撤', s.mdd1y_pct == null ? '—' : fnum(s.mdd1y_pct, 1) + '%', 'down', s.mdd1y_peak ? `峰 ${String(s.mdd1y_peak).slice(2)} → 谷 ${String(s.mdd1y_trough).slice(2)}` : '')}
      ${indCard('52周区间位置', s.range_pos == null ? '—' : fnum(s.range_pos, 1) + '%', '', `距高 ${fpct(s.dist_high, 1)} · 距低 ${fpct(s.dist_low, 1)}`)}
      ${indCard('距52周高点', fpct(s.dist_high, 1), cls(s.dist_high), '负数 = 在一年高点下方')}
      ${indCard('距52周低点', fpct(s.dist_low, 1), cls(s.dist_low), '正数 = 在一年低点上方')}
    </div>
    <div class="guide-row">
      ${_gp('vol20_stock', { value: s.vol20_pct == null ? '—' : fnum(s.vol20_pct, 1) + '%', state: '', label: '20日波动' })}
      ${_gp('vol60_stock', { value: s.vol60_pct == null ? '—' : fnum(s.vol60_pct, 1) + '%', state: '', label: '60日波动' })}
      ${_gp('mdd1y', { value: s.mdd1y_pct == null ? '—' : fnum(s.mdd1y_pct, 1) + '%', state: '', label: '最大回撤' })}
      ${_gp('range_pos', { value: s.range_pos == null ? '—' : fnum(s.range_pos, 1) + '%', state: '', label: '52周位置' })}
    </div>
    <p class="deep-note">风险分析 = 把已经发生的「晃动力度 / 最坏回撤 / 现在的位置」摆出来，不是对未来下跌的预测。波动率水平对「未来已实现波动」有历史验证（docs/regime-validation.md），但不判断涨跌方向。</p>`;
}

/* ---------------- V1.0 行业位置（申万一级） ---------------- */
function renderIndustry() {
  const box = $('#stockIndustry'); if (!box || !D) return;
  const meta = $('#stkIndusMeta');
  const ind = D.industry || {};
  if (!ind.available) {
    if (meta) meta.textContent = '—';
    box.innerHTML = `<div class="warn">${esc(ind.reason || '暂无同行业数据（美股暂不提供行业分类）')}</div>`;
    return;
  }
  if (meta) meta.textContent = `申万一级 · ${ind.sw1 || '—'}${ind.sw2 ? ' / ' + ind.sw2 : ''}`;
  const rows = (ind.items || []).filter(it => it && it.available).map(it =>
    `<div class="indb-row"><span class="indb-w">近 ${it.window} 日</span>
      <b class="${cls(it.ret_pct)}">${fpct(it.ret_pct, 1)}</b>
      <span>行业中位 <b class="${cls(it.ind_median_pct)}">${fpct(it.ind_median_pct, 1)}</b></span>
      <span>行业平均 <b class="${cls(it.ind_avg_pct)}">${fpct(it.ind_avg_pct, 1)}</b></span>
      <span>排名 <b>${it.rank}/${it.n}</b> · 强于 ${fnum(it.pct, 0)}% 同行</span></div>`).join('');
  const r0 = (ind.items || [])[0] || {};
  box.innerHTML = (rows || '<div class="warn">同行业样本太少</div>')
    + `<div class="guide-row">${_gp('industry_rank', { value: r0.available ? r0.rank + '/' + r0.n : '—', state: '', label: '同行业相对强弱' })}</div>
       <p class="deep-note">同行业 = 申万一级行业（近 20 / 60 日等权收益排名）。只用价格算，不含基本面 / 事件。</p>`;
}

/* ---------------- V1.0 历史相似走势（调「形态对比」的 /api/analog） ---------------- */
let SIM_SEQ = 0;
async function loadSimilar() {
  const box = $('#stockSimilar'); if (!box || !D) return;
  const meta = $('#stkSimMeta');
  const seq = ++SIM_SEQ;
  const L = state.period === 'd' ? 20 : (state.period === 'w' ? 12 : 6);
  const H = state.period === 'd' ? 20 : (state.period === 'w' ? 8 : 3);
  const i1 = D.last, i0 = Math.max(D.first, i1 - L + 1);
  if (i1 - i0 + 1 < 6) { box.innerHTML = '<div class="warn">历史太短，无法检索相似走势。</div>'; return; }
  const url = '../compare/api/analog?period=' + encodeURIComponent(state.period) + '&code=' + encodeURIComponent(D.code) + '&i0=' + i0 + '&i1=' + i1 + '&H=' + H;
  try {
    const a = await fetch(url, { cache: 'no-store' }).then(r => r.json());
    if (seq !== SIM_SEQ) return;
    if (!a || a.error) throw new Error((a && a.error) || 'no data');
    const ms = a.matches || [];
    if (meta) meta.textContent = `最近 ${i1 - i0 + 1} ${D.unit || ''}窗口 · 看未来 ${H} ${D.unit || ''} · 样本 ${a.n_kept != null ? a.n_kept : ms.length} 段`;
    if (!ms.length) { box.innerHTML = '<div class="warn">没有找到形态足够相似的片段。</div>'; return; }
    const top = ms.slice(0, 3).map(m => `<div class="sim-row">
        <span class="sim-name">${esc(m.name)}<small>${esc(String(m.code || '').replace(/^us/i, ''))}</small></span>
        <span class="sim-date">${esc(m.start)} → ${esc(m.end)}</span>
        <span class="sim-fwd ${cls(m.fwd_ret_pct)}">之后 ${H} ${esc(D.unit || '')} ${fpct(m.fwd_ret_pct, 1)}</span>
      </div>`).join('');
    box.innerHTML = `<div class="sim-list">${top}</div>
      <p class="deep-note">历史相似 ≠ 未来重演；样本 ${a.n_kept != null ? a.n_kept : ms.length} 段（候选 ${a.n_cand != null ? a.n_cand : '—'}）。这里只摆「后来实际发生了什么」，不预测方向。</p>
      <a class="btn btn-ghost btn-sm" href="/compare/?code=${encodeURIComponent(D.code)}&period=${encodeURIComponent(state.period)}&i0=${i0}&i1=${i1}&H=${H}">去「形态对比」看完整版 →</a>`;
  } catch (e) {
    if (seq !== SIM_SEQ) return;
    box.innerHTML = '<div class="warn">相似走势暂不可用（需要「形态对比」服务在线）。</div>';
  }
}

/* ---------------- P4 · 个股研究记录（AtlasWatch.records：时间线 / 可选标签 / 编辑 / 删除） ---------------- */
let NOTE_EDIT = null;     /* 正在编辑的记录 id；null = 新记一条 */
let NOTE_TAGS = [];       /* 编辑器里选中的标签 */
function fmtRecTime(iso) {
  try { return new Date(iso).toLocaleString('zh-CN', { hour12: false }); } catch (e) { return String(iso || '').slice(0, 16).replace('T', ' '); }
}
function paintNoteTags() {
  const box = $('#noteTags'); if (!box) return;
  const A = aw(); if (!A) { box.innerHTML = ''; return; }
  box.innerHTML = A.TAGS.map(t => `<button type="button" class="wtag${NOTE_TAGS.indexOf(t[0]) >= 0 ? ' on' : ''}" data-ntag="${t[0]}" aria-pressed="${NOTE_TAGS.indexOf(t[0]) >= 0}">${esc(t[1])}</button>`).join('');
}
function renderNotes() {
  const box = $('#stockNotes'); if (!box || !D) return;
  const A = aw();
  if (!A) { box.innerHTML = '<div class="notes-empty">研究记录组件未载入。</div>'; return; }
  const list = A.recordsOf(D.code);
  if (!list.length) { box.innerHTML = '<div class="notes-empty">还没有记录。想到什么就记一笔（只存在本机，也出现在「我的关注」和「我的研究」）。</div>'; return; }
  box.innerHTML = list.map(r => `<article class="note-item" data-id="${esc(r.id)}">
      <div class="note-meta"><time>${esc(fmtRecTime(r.at))}</time>${r.upd ? `<span>修改于 ${esc(fmtRecTime(r.upd))}</span>` : ''}${(r.tags || []).map(t => `<i class="wtag">${esc(A.tagLabel(t))}</i>`).join('')}</div>
      ${r.ann ? `<div class="note-ann">关联公告：<a href="${escUrl(r.ann.url) || '#'}" target="_blank" rel="noopener">${esc(r.ann.title || '')}</a>${r.ann.date ? ' · ' + esc(r.ann.date) : ''}</div>` : ''}
      <p>${esc(r.text).replace(/\n/g, '<br>')}</p>
      <div class="note-acts"><button type="button" class="wlink" data-nedit="${esc(r.id)}">编辑</button><button type="button" class="wlink note-del" data-id="${esc(r.id)}">删除</button></div>
    </article>`).join('');
}
function resetNoteEditor() {
  NOTE_EDIT = null; NOTE_TAGS = []; PENDING_ANN = null;
  const ta = $('#noteText'); if (ta) ta.value = '';
  const b = $('#noteSave'); if (b) b.textContent = '记一笔';
  const c = $('#noteCancel'); if (c) c.hidden = true;
  paintNoteTags();
}
function saveNote() {
  if (!D) return;
  const A = aw(); if (!A) return;
  const ta = $('#noteText'), btn = $('#noteSave');
  const text = (ta && ta.value || '').trim();
  if (!text) { if (btn) { btn.textContent = '先写点什么'; setTimeout(() => { if (btn.isConnected) btn.textContent = NOTE_EDIT ? '保存修改' : '记一笔'; }, 1400); } return; }
  if (NOTE_EDIT) {
    A.updateRecord(NOTE_EDIT, { text: text, tags: NOTE_TAGS.slice() });
    resetNoteEditor(); renderNotes();
    if (btn) { btn.textContent = '已保存修改 ✓'; setTimeout(() => { if (btn.isConnected) btn.textContent = '记一笔'; }, 1400); }
  } else {
    A.addRecord(D.code, D.name, text, NOTE_TAGS.slice(), PENDING_ANN);
    resetNoteEditor(); renderNotes();
    if (btn) { btn.textContent = '已记下 ✓'; setTimeout(() => { if (btn.isConnected) btn.textContent = '记一笔'; }, 1400); }
  }
}

function renderMeta() {
  const s = D.stats || {};
  $('#lastDate').textContent = D.last_date || '—';
  $('#stockName').textContent = D.name;
  $('#stockCode').textContent = `${mkName(D.market)} · ${D.code.replace(/^us/i, '')} · ${D.period_cn}`;
  $('#stockPrice').textContent = fnum(s.price ?? D.c[D.last], 2);
  const chg = s.chg_pct;
  $('#stockChg').textContent = fpct(chg, 2);
  $('#stockChg').className = cls(chg);
  $('#stockMeta').innerHTML = `截至 <b>${esc(D.last_date)}</b>　·　昨收 ${fnum(s.prev ?? D.c[D.last - 1], 2)}　·　52周 ${fnum(s.low52, 2)} — ${fnum(s.high52, 2)}`;
  $('#stkDate').textContent = state.range === 'all' ? `${D.dates[D.first]} → ${D.dates[D.last]}` : `${D.period_cn} · 最近${state.range === '1y' ? '1' : '3'}年`;
  const statsMeta = $('#stkStatsMeta'); if (statsMeta) statsMeta.textContent = `日线口径 · 截至 ${D.last_date}`;
  $('#stockStats').innerHTML = [
    statCard('5日涨跌', fpct(s.ret5), cls(s.ret5)),
    statCard('20日涨跌', fpct(s.ret20), cls(s.ret20)),
    statCard('60日涨跌', fpct(s.ret60), cls(s.ret60)),
    statCard('年初至今', fpct(s.ytd), cls(s.ytd)),
    statCard('52周区间', s.low52 == null ? '—' : `${fnum(s.low52, 2)} – ${fnum(s.high52, 2)}`, '',
      s.range_pos == null ? '' : `位置 ${fnum(s.range_pos, 1)}% · 距高 ${fpct(s.dist_high, 1)} · 距低 ${fpct(s.dist_low, 1)}`),
    statCard('20日年化波动', s.vol20_pct == null ? '—' : fnum(s.vol20_pct, 1) + '%', '', `60日 ${s.vol60_pct == null ? '—' : fnum(s.vol60_pct, 1) + '%'} · 对数收益 × √252`),
    statCard('近1年最大回撤', s.mdd1y_pct == null ? '—' : fnum(s.mdd1y_pct, 1) + '%', 'down',
      s.mdd1y_peak ? `峰 ${String(s.mdd1y_peak).slice(2)} → 谷 ${String(s.mdd1y_trough).slice(2)}` : ''),
    statCard('20日均量', s.avg_vol20 == null ? '—' : fvol(s.avg_vol20), '', '成交量（股/份）')
  ].join('');
  renderDeep();
  const cmp = '/compare/?code=' + encodeURIComponent(D.code) + '&period=' + encodeURIComponent(state.period);
  $('#toCompare').href = cmp;
  $$('.topnav a[href^="/compare"], .toplink[href^="/compare"]').forEach(a => a.setAttribute('href', cmp));
  try {
    localStorage.setItem('atlas_last_stock_v1', JSON.stringify({
      code: D.code, name: D.name, market: D.market, period: state.period, via: 'stock'
    }));
  } catch (e) {}
  updateWatchBtn();
  renderVerdict();
  renderRisk();
  renderIndustry();
  renderNotes();
  loadSimilar();
}

function drawChart() {
  const box = $('#stockChart'); if (!box || !D) return;
  if (!MA_CACHE) buildIndCaches();
  const bnds = state.view || baseView();
  const start = Math.max(D.first, Math.min(bnds.i0, D.last));
  const end = Math.max(start, Math.min(bnds.i1, D.last));
  const idx = []; for (let i = start; i <= end; i++) if (D.c[i] != null && D.o[i] != null) idx.push(i);
  if (!idx.length) { box.innerHTML = '<div class="stock-empty">没有可画的 K 线</div>'; return; }
  const dateEl = $('#stkDate');
  if (dateEl) dateEl.textContent = state.view
    ? `${D.dates[idx[0]]} → ${D.dates[idx[idx.length - 1]]} · ${idx.length} ${D.unit}`
    : (state.range === 'all' ? `${D.dates[D.first]} → ${D.dates[D.last]}` : `${D.period_cn} · 最近${state.range === '1y' ? '1' : '3'}年`);
  const resetBtn = $('#stkReset'); if (resetBtn) resetBtn.hidden = !state.view;

  const W = CW, HH = 552, pad = { l: CPADL, r: CPADR, t: 22, b: 26 };
  const VH = 58, MH = 76, gap = 10;
  const mBottom = HH - pad.b, mTop = mBottom - MH;
  const vBottom = mTop - gap, vTop = vBottom - VH;
  const priceBottom = vTop - gap;
  let lo = Infinity, hi = -Infinity, vmax = 1;
  idx.forEach(i => { lo = Math.min(lo, D.l[i]); hi = Math.max(hi, D.h[i]); vmax = Math.max(vmax, D.v[i] || 0); });
  [5, 10, 20, 60].forEach(n => {
    const arr = MA_CACHE[n];
    idx.forEach(i => {
      const v = arr[i];
      if (v != null && Number.isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    });
  });
  idx.forEach(i => {
    const v = VMA_CACHE && VMA_CACHE[i];
    if (v != null && Number.isFinite(v)) vmax = Math.max(vmax, v);
  });
  const padv = (hi - lo) * 0.06 || 1; lo -= padv; hi += padv;
  const Y = v => pad.t + (1 - (v - lo) / (hi - lo)) * (priceBottom - pad.t);
  const vY = v => vBottom - (v / vmax) * VH;
  let mmax = 0;
  idx.forEach(i => {
    ['dif', 'dea', 'hist'].forEach(k => {
      const v = MACD_CACHE[k][i];
      if (v != null && Number.isFinite(v)) mmax = Math.max(mmax, Math.abs(v));
    });
  });
  if (!mmax) mmax = 1;
  const mZero = (mTop + mBottom) / 2, mScale = MH / 2 - 8;
  const mY = v => mZero - (v / mmax) * mScale;
  const step = (W - pad.l - pad.r) / idx.length;
  const X = k => pad.l + (k + 0.5) * step;
  const bw = Math.max(1, step * 0.62);
  let s = `<svg viewBox="0 0 ${W} ${HH}" role="img" aria-label="${esc(D.name)} ${esc(D.period_cn)} K 线，支持滚轮缩放与拖动平移">`;
  for (let g = 0; g <= 4; g++) {
    const v = lo + (hi - lo) * g / 4, yy = Y(v);
    s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${yy}" y2="${yy}" stroke="${C.grid}"/><text x="${pad.l - 7}" y="${yy + 4}" text-anchor="end" font-size="10.5" fill="${C.axis}">${fnum(v, 2)}</text>`;
  }
  // 横轴日期
  const ticks = Array.from(new Set([0, Math.floor((idx.length - 1) / 4), Math.floor((idx.length - 1) / 2), Math.floor(3 * (idx.length - 1) / 4), idx.length - 1]));
  ticks.forEach((k, ti) => {
    const i = idx[k], x = X(k), an = ti === 0 ? 'start' : ti === ticks.length - 1 ? 'end' : 'middle';
    s += `<line x1="${x}" x2="${x}" y1="${pad.t}" y2="${mBottom}" stroke="${C.gridFaint}"/><text x="${x}" y="${HH - 7}" font-size="10.5" fill="${C.axis}" text-anchor="${an}">${esc(dateLabel(D.dates[i], state.period))}</text>`;
  });
  // P5 · 公告标记（重要公告按日期聚合；画在价格区底部，点一下看对应公告）
  if (ANN_DATES && ANN_DATES.length) {
    const d0 = D.dates[idx[0]], d1 = D.dates[idx[idx.length - 1]];
    ANN_DATES.forEach(a => {
      if (a.date < d0 || a.date > d1) return;
      let lo = 0, hi = idx.length - 1, pos = -1;
      while (lo <= hi) { const mid = (lo + hi) >> 1; if (D.dates[idx[mid]] <= a.date) { pos = mid; lo = mid + 1; } else hi = mid - 1; }
      if (pos < 0) return;
      const mx = X(pos), my = priceBottom - 2;
      s += `<path class="ann-mark" data-anndate="${a.date}" d="M ${mx.toFixed(1)} ${(my - 7).toFixed(1)} L ${(mx + 4.5).toFixed(1)} ${my.toFixed(1)} L ${(mx - 4.5).toFixed(1)} ${my.toFixed(1)} Z" fill="${C.accent}"><title>${a.date} · ${a.n} 条重要公告（点一下看）</title></path>`;
    });
  }
  // 成交量 pane
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${vTop}" y2="${vTop}" stroke="${C.gridSoft}"/>`;
  s += `<text x="${pad.l + 2}" y="${vTop + 11}" font-size="9.5" fill="${C.axis}" opacity=".8">成交量</text>`;
  for (let k = 0; k < idx.length; k++) {
    const i = idx[k], up = D.c[i] >= D.o[i], h = Math.max(1, vBottom - vY(D.v[i] || 0));
    s += `<rect x="${X(k) - bw / 2}" y="${vY(D.v[i] || 0)}" width="${bw}" height="${h}" fill="${up ? C.up : C.down}" opacity=".22"/>`;
  }
  // 量均5
  {
    let d = '', on = false;
    for (let k = 0; k < idx.length; k++) {
      const v = VMA_CACHE[idx[k]];
      if (v == null || !Number.isFinite(v)) { on = false; continue; }
      d += (on ? ' L ' : 'M ') + X(k).toFixed(1) + ' ' + vY(v).toFixed(1); on = true;
    }
    if (d) s += `<path d="${d}" fill="none" stroke="${C.lineMid}" stroke-width="1" opacity=".8"/>`;
  }
  // 均线 MA5 / MA10 / MA20 / MA60
  [[5, C.ma5, .72, 1.05], [10, C.ma10, .68, 1.0], [20, C.accent, .8, 1.2], [60, C.gold, .6, 1.1]].forEach(([n, col, op, sw]) => {
    const arr = MA_CACHE[n]; let d = '', on = false;
    for (let k = 0; k < idx.length; k++) {
      const v = arr[idx[k]];
      if (v == null || !Number.isFinite(v)) { on = false; continue; }
      d += (on ? ' L ' : 'M ') + X(k).toFixed(1) + ' ' + Y(v).toFixed(1); on = true;
    }
    if (d) s += `<path d="${d}" fill="none" stroke="${col}" stroke-width="${sw}" opacity="${op}"/>`;
  });
  // K 线
  for (let k = 0; k < idx.length; k++) {
    const i = idx[k], up = D.c[i] >= D.o[i], col = up ? C.up : C.down, x = X(k);
    s += `<line x1="${x}" x2="${x}" y1="${Y(D.h[i])}" y2="${Y(D.l[i])}" stroke="${col}" stroke-width="${Math.max(0.8, step * 0.13)}"/>`;
    const yt = Y(Math.max(D.o[i], D.c[i])), yb = Y(Math.min(D.o[i], D.c[i]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.8, yb - yt)}" fill="${col}"/>`;
  }
  // MACD pane
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${mTop}" y2="${mTop}" stroke="${C.gridSoft}"/>`;
  s += `<text x="${pad.l + 2}" y="${mTop + 12}" font-size="9.5" fill="${C.axis}" opacity=".8">MACD (12,26,9)</text>`;
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${mZero}" y2="${mZero}" stroke="${C.zero}" stroke-dasharray="2 3"/>`;
  s += `<text x="${pad.l - 7}" y="${mTop + 10}" text-anchor="end" font-size="9.5" fill="${C.axis}">+${fnum(mmax, 2)}</text>`;
  s += `<text x="${pad.l - 7}" y="${mZero + 3}" text-anchor="end" font-size="9.5" fill="${C.axis}">0</text>`;
  s += `<text x="${pad.l - 7}" y="${mBottom - 2}" text-anchor="end" font-size="9.5" fill="${C.axis}">-${fnum(mmax, 2)}</text>`;
  for (let k = 0; k < idx.length; k++) {
    const v = MACD_CACHE.hist[idx[k]]; if (v == null || !Number.isFinite(v)) continue;
    const y0 = mZero, y1 = mY(v), x = X(k);
    s += `<rect x="${(x - bw * 0.35).toFixed(1)}" y="${Math.min(y0, y1).toFixed(1)}" width="${Math.max(1, bw * 0.7).toFixed(1)}" height="${Math.max(1, Math.abs(y1 - y0)).toFixed(1)}" fill="${v >= 0 ? C.up : C.down}" opacity=".38"/>`;
  }
  [[MACD_CACHE.dif, C.accent, .9], [MACD_CACHE.dea, C.gold, .75]].forEach(([arr, col, op]) => {
    let d = '', on = false;
    for (let k = 0; k < idx.length; k++) {
      const v = arr[idx[k]]; if (v == null || !Number.isFinite(v)) { on = false; continue; }
      d += (on ? ' L ' : 'M ') + X(k).toFixed(1) + ' ' + mY(v).toFixed(1); on = true;
    }
    if (d) s += `<path d="${d}" fill="none" stroke="${col}" stroke-width="1" opacity="${op}"/>`;
  });
  // 十字线 + 右侧价格标签
  s += `<g id="stockCross" style="display:none" pointer-events="none">`
    + `<line id="stockCrossV" x1="0" x2="0" y1="${pad.t}" y2="${mBottom}" stroke="${C.accent}" stroke-dasharray="3 3" opacity=".62"/>`
    + `<line id="stockCrossH" x1="${pad.l}" x2="${W - pad.r}" y1="0" y2="0" stroke="${C.accent}" stroke-dasharray="3 3" opacity=".42"/>`
    + `<circle id="stockDot" cx="0" cy="0" r="3.2" fill="${C.accent}" opacity=".92"/>`
    + `<rect id="stockCrossBg" x="${W - pad.r + 3}" y="0" width="48" height="18" rx="2" fill="${C.crossBg}" stroke="${C.accentSoft}"/>`
    + `<text id="stockCrossTag" x="${W - pad.r + 7}" y="0" font-size="10.5" fill="${C.accent}"></text>`
    + `</g>`;
  s += `<rect id="stockHit" x="${pad.l}" y="${pad.t}" width="${W - pad.l - pad.r}" height="${mBottom - pad.t}" fill="transparent" style="cursor:crosshair"/>`;
  s += '</svg>';
  box.innerHTML = s;
  const svg = box.querySelector('svg'), cross = box.querySelector('#stockCross'), read = $('#stockReadout');
  const vline = box.querySelector('#stockCrossV'), hline = box.querySelector('#stockCrossH');
  const dot = box.querySelector('#stockDot'), bg = box.querySelector('#stockCrossBg'), tag = box.querySelector('#stockCrossTag');
  const hint = '移动鼠标查看每根 K 线';
  if (read) read.textContent = hint;
  const hideCross = () => { cross.style.display = 'none'; };
  svg.addEventListener('pointermove', ev => {
    if (CHART_DRAG) return;
    const r = svg.getBoundingClientRect();
    const x = (ev.clientX - r.left) / r.width * W;
    const y = (ev.clientY - r.top) / r.height * HH;
    let k = Math.floor((x - pad.l) / step); k = Math.max(0, Math.min(idx.length - 1, k)); const i = idx[k];
    cross.style.display = '';
    const xx = X(k).toFixed(1); vline.setAttribute('x1', xx); vline.setAttribute('x2', xx);
    const inPrice = y >= pad.t && y <= priceBottom;
    if (inPrice) {
      const yy = y.toFixed(1);
      hline.style.display = ''; bg.style.display = ''; tag.style.display = '';
      hline.setAttribute('y1', yy); hline.setAttribute('y2', yy);
      const pv = lo + (priceBottom - y) / (priceBottom - pad.t) * (hi - lo);
      bg.setAttribute('y', (y - 9).toFixed(1)); tag.setAttribute('y', (y + 3.2).toFixed(1));
      tag.textContent = fnum(pv, 2);
    } else { hline.style.display = 'none'; bg.style.display = 'none'; tag.style.display = 'none'; }
    const cy = Y(D.c[i]);
    if (Number.isFinite(cy)) { dot.style.display = ''; dot.setAttribute('cx', xx); dot.setAttribute('cy', cy.toFixed(1)); }
    else dot.style.display = 'none';
    const prev = i > 0 && D.c[i - 1] != null && D.c[i - 1] > 0 ? (D.c[i] / D.c[i - 1] - 1) * 100 : null;
    const ch = D.c[i] / D.o[i] - 1;
    read.innerHTML = `<b class="shr-date">${esc(D.dates[i])}</b><span>开 <b>${fnum(D.o[i], 2)}</b></span><span>高 <b>${fnum(D.h[i], 2)}</b></span><span>低 <b>${fnum(D.l[i], 2)}</b></span><span>收 <b class="shr-val ${cls(ch)}">${fnum(D.c[i], 2)}</b></span><span>涨跌 <b class="${cls(prev)}">${fpct(prev)}</b></span><span>量 <b>${fvol(D.v[i])}</b></span>`;
  });
  svg.addEventListener('pointerleave', () => { if (!CHART_DRAG) { hideCross(); if (read) read.textContent = hint; } });
  svg.addEventListener('dblclick', () => { state.view = null; drawChart(); });
  svg.addEventListener('wheel', ev => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect();
    const x = (ev.clientX - r.left) / r.width * W;
    const f = Math.max(0, Math.min(1, (x - pad.l) / (W - pad.l - pad.r)));
    zoomChart(ev.deltaY > 0 ? 1.25 : 0.8, f);
  }, { passive: false });
  svg.addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || ev.pointerType === 'touch') return;
    const cur = state.view || baseView();
    CHART_DRAG = { x: ev.clientX, i0: cur.i0, i1: cur.i1, pxWidth: svg.getBoundingClientRect().width * (W - pad.l - pad.r) / W };
    hideCross();
    document.body.classList.add('is-chart-drag');
  });
  /* P5 · 点 K 线上的公告标记（#stockHit 透明层盖住了 path，所以按 x 找最近的标记） */
  svg.addEventListener('click', ev => {
    if (!ANN_DATES || !ANN_DATES.length) return;
    const r = svg.getBoundingClientRect();
    const x = (ev.clientX - r.left) / r.width * W;
    const y = (ev.clientY - r.top) / r.height * HH;
    if (y < priceBottom - 26) return;                    /* 只认价格区底部那一条 */
    const k = Math.max(0, Math.min(idx.length - 1, Math.floor((x - pad.l) / step)));
    let best = null, bd = 99;
    ANN_DATES.forEach(a => {
      if (a.date < D.dates[idx[0]] || a.date > D.dates[idx[idx.length - 1]]) return;
      let lo2 = 0, hi2 = idx.length - 1, pos = -1;
      while (lo2 <= hi2) { const mid = (lo2 + hi2) >> 1; if (D.dates[idx[mid]] <= a.date) { pos = mid; lo2 = mid + 1; } else hi2 = mid - 1; }
      if (pos < 0) return;
      const dd = Math.abs(pos - k);
      if (dd < bd) { bd = dd; best = a; }
    });
    if (best && bd <= 1) annOpenDate(best.date);
  });
}

async function loadStock() {
  if (!CUR) return;
  const seq = ++SEQ;
  $('#stockEmpty').hidden = false; $('#stockEmpty').textContent = '正在载入 K 线…'; $('#stockContent').hidden = true;
  try {
    const d = await fetch('api/stock?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period, { cache: 'no-store' }).then(r => r.json());
    if (seq !== SEQ) return;
    if (!d || d.error || d.ok === false) throw new Error((d && d.error) || '没有数据');
    D = d;
    state.view = null; MA_CACHE = null; VMA_CACHE = null; MACD_CACHE = null;
    $('#stockEmpty').hidden = true; $('#stockContent').hidden = false;
    renderMeta(); drawChart();
    addRecent(d.code, d.name, d.market);
    syncWatchQuote();
    annOnStock();
    finOnStock();
  } catch (e) {
    if (seq !== SEQ) return;
    $('#stockEmpty').hidden = false; $('#stockEmpty').textContent = '读取失败：' + e.message;
  }
}

async function init() {
  renderRecent();
  renderWatch();
  refreshWatchQuotes();
  try {
    const j = await fetch('api/stocks', { cache: 'no-store' }).then(r => r.json());
    STOCKS = j.stocks || [];
    const params = new URLSearchParams(location.search);
    const code = params.get('code');
    const p = params.get('period');
    if (p && ['d', 'w', 'm'].indexOf(p) >= 0) { state.period = p; setSeg('#stkPeriods', state.period); }
    CUR = (code && STOCKS.find(s => s.code === code)) || STOCKS.find(s => s.code === 'sz300979') || STOCKS[0];
    if (!CUR) throw new Error('股票列表为空');
    $('#q').value = CUR.name + ' ' + CUR.code.replace(/^us/i, '');
    if (code) { try {
      let annq = ''; const _an = new URLSearchParams(location.search).get('ann');
      if (_an) annq = '&ann=' + encodeURIComponent(_an);          /* P5：从公告动态点进来的锚点不能丢 */
      history.replaceState(null, '', '?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period + annq);
    } catch (e) {} }
    await loadStock();
  } catch (e) {
    $('#stockEmpty').textContent = '加载失败：' + e.message;
  }
}

$('#q').addEventListener('input', renderSug);
$('#q').addEventListener('focus', () => { const q = $('#q'); if (q.value) renderSug(); });
$('#q').addEventListener('keydown', e => {
  if (e.key === 'ArrowDown') { e.preventDefault(); setSugIdx(SUG_IDX + 1); return; }
  if (e.key === 'ArrowUp') { e.preventDefault(); setSugIdx(SUG_IDX - 1); return; }
  if (e.key === 'Enter') { if (SUGGEST_PICK()) return; e.preventDefault(); }
  if (e.key === 'Escape') { closeSug(); $('#q').blur(); }
});
function SUGGEST_PICK() { if (SUG_IDX >= 0 && SUG[SUG_IDX]) { choose(SUG[SUG_IDX]); return true; } if (SUG.length) { choose(SUG[0]); return true; } return false; }
$('#sug').addEventListener('click', e => { const li = e.target.closest('li[data-i]'); if (li) choose(SUG[Number(li.dataset.i)]); });
document.addEventListener('click', e => { if (!e.target.closest || !e.target.closest('.search')) closeSug(); });
document.addEventListener('keydown', e => {
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  const typing = ['input', 'textarea', 'select'].indexOf(tag) >= 0 || (e.target && e.target.isContentEditable);
  if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); $('#q').focus(); $('#q').select(); }
});
$('.stock-samples').addEventListener('click', e => { const b = e.target.closest('button[data-code]'); if (!b) return; const s = STOCKS.find(x => x.code === b.dataset.code); if (s) choose(s); });
$('#stockRecent').addEventListener('click', e => { const b = e.target.closest('button[data-code]'); if (!b) return; const s = STOCKS.find(x => x.code === b.dataset.code) || { code: b.dataset.code, name: b.dataset.name, market: b.dataset.market }; choose(s); });
$('#watchBtn').addEventListener('click', toggleWatch);
$('#stockWatch').addEventListener('click', e => {
  const del = e.target.closest('[data-del]');
  if (del) { const A = aw(); if (A) { A.remove(del.dataset.del); renderWatch(); updateWatchBtn(); } return; }
  const pick = e.target.closest('[data-pick]');
  if (!pick) return;
  const A = aw();
  const pc = pick.dataset.pick;
  const s = STOCKS.find(x => x.code === pc) || { code: pc, name: A ? A.nameOf(pc) : pc, market: pc.startsWith('us') ? 'us' : 'cn' };
  if (s) choose({ code: s.code, name: s.name, market: s.market });
});
$('#stkPeriods').addEventListener('click', e => {
  const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === state.period) return;
  state.period = b.dataset.v; state.view = null; setSeg('#stkPeriods', state.period);
  if (CUR) {
    try { history.replaceState(null, '', '?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period); } catch (er) {}
    loadStock();
  }
});
$('#stkRanges').addEventListener('click', e => {
  const b = e.target.closest('button[data-v]'); if (!b) return;
  if (b.dataset.v === state.range && !state.view) return;
  state.range = b.dataset.v; state.view = null; setSeg('#stkRanges', state.range);
  if (D) { renderMeta(); drawChart(); }
});
$('#stkZoomIn').addEventListener('click', () => zoomChart(0.8, 0.5));
$('#stkZoomOut').addEventListener('click', () => zoomChart(1.25, 0.5));
$('#stkReset').addEventListener('click', () => { state.view = null; drawChart(); });

window.addEventListener('pointermove', ev => {
  if (!CHART_DRAG || !D) return;
  const dg = CHART_DRAG;
  const span = dg.i1 - dg.i0 + 1;
  const shift = Math.round(-(ev.clientX - dg.x) / Math.max(1, dg.pxWidth) * span);
  const i0 = Math.max(D.first, Math.min(D.last - span + 1, dg.i0 + shift));
  const i1 = i0 + span - 1;
  if (!state.view && shift === 0) return;
  if (state.view && state.view.i0 === i0 && state.view.i1 === i1) return;
  state.view = { i0, i1 };
  drawChart();
});
function endChartDrag() {
  if (!CHART_DRAG) return;
  CHART_DRAG = null;
  document.body.classList.remove('is-chart-drag');
  const cross = document.querySelector('#stockCross'); if (cross) cross.style.display = 'none';
}
window.addEventListener('pointerup', endChartDrag);
window.addEventListener('pointercancel', endChartDrag);

let stockTab = 'data';
function setStockTab(name) {
  stockTab = name;
  document.querySelectorAll('#stockTabs .tab-btn').forEach(b => {
    const on = b.getAttribute('data-stab') === name;
    b.classList.toggle('on', on); b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  document.querySelectorAll('.stock-pane').forEach(pn => { pn.hidden = pn.getAttribute('data-stab-pane') !== name; });
}
document.addEventListener('click', e => {
  const b = e.target && e.target.closest ? e.target.closest('[data-stab]') : null;
  if (b) setStockTab(b.getAttribute('data-stab'));
});
setStockTab('data');

(function bindNotes() {
  const b = $('#noteSave'); if (b) b.addEventListener('click', saveNote);
  const c = $('#noteCancel'); if (c) c.addEventListener('click', () => { resetNoteEditor(); });
  const tags = $('#noteTags');
  if (tags) tags.addEventListener('click', e => {
    const t = e.target.closest('[data-ntag]'); if (!t) return;
    const id = t.getAttribute('data-ntag');
    const i = NOTE_TAGS.indexOf(id);
    if (i >= 0) NOTE_TAGS.splice(i, 1); else NOTE_TAGS.push(id);
    paintNoteTags();
  });
  const box = $('#stockNotes');
  if (box) box.addEventListener('click', e => {
    const A = aw();
    const del = e.target.closest('.note-del');
    if (del) {
      if (!A) return;
      const id = del.getAttribute('data-id');
      if (!window.confirm('删除这条研究记录？')) return;
      A.deleteRecord(id);
      if (NOTE_EDIT === id) resetNoteEditor();
      renderNotes();
      return;
    }
    const ed = e.target.closest('[data-nedit]');
    if (ed && A) {
      const r = A.records().filter(x => x.id === ed.getAttribute('data-nedit'))[0];
      if (!r) return;
      NOTE_EDIT = r.id; NOTE_TAGS = (r.tags || []).slice();
      const ta = $('#noteText'); if (ta) { ta.value = r.text; ta.focus(); }
      paintNoteTags();
      const b2 = $('#noteSave'); if (b2) b2.textContent = '保存修改';
      const c2 = $('#noteCancel'); if (c2) c2.hidden = false;
    }
  });
  paintNoteTags();
})();

/* ============================================================
   P5 · 公告 · 事件（数据：/api/announce|detail|digest ← stock/announce.py）
   只做「按披露时间摆出原始公告 + 规则分类 + 抽取式摘要 + 原文链接」；
   不判断利好利空，不把公告日附近股价变化说成因果。
   ============================================================ */
const ANN = { code: '', page: 1, size: 20, cat: 'all', q: '', range: '12', date: '', anchor: '', data: null, seq: 0, busy: false };
let ANN_DATES = null;            /* K 线标记：[{date,n,ids,titles}] */
let PENDING_ANN = null;          /* 「写研究记录」时挂上的公告引用 */
const ANN_SEQ = { cur: 0 };

function annRangeFrom() {
  const m = Number(ANN.range || 0);
  if (!m) return '';
  const d = new Date(Date.now() - m * 30.4 * 86400000);
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
function annSrcName(s) { return ({ cninfo: '巨潮', sse: '上交所', szse: '深交所' })[s] || s || ''; }
function annApiNoSrc() { return '<span class="ann-src-off">—</span>'; }

function annQuery(extra) {
  const p = new URLSearchParams();
  p.set('code', D.code);
  p.set('page', String(ANN.page)); p.set('page_size', String(ANN.size));
  if (ANN.cat && ANN.cat !== 'all') p.set('category', ANN.cat);
  if (ANN.q) p.set('q', ANN.q);
  const from = annRangeFrom(); if (from) p.set('from', from);
  if (ANN.date) p.set('date', ANN.date);
  if (ANN.anchor) p.set('anchor', ANN.anchor);
  if (extra) for (const k in extra) p.set(k, extra[k]);
  return p.toString();
}

function annOnStock() {
  ANN.code = D ? D.code : '';
  ANN.page = 1; ANN.cat = 'all'; ANN.q = ''; ANN.date = ''; ANN.data = null; ANN_DATES = null;
  let anchor = '';
  try { anchor = new URLSearchParams(location.search).get('ann') || ''; } catch (e) {}
  ANN.anchor = anchor;
  if (anchor) setStockTab('ann');
  loadAnnounce();
  loadAnnMarkers();
}

function loadAnnounce(extra) {
  if (!D) return;
  const my = ++ANN_SEQ.cur;
  const wantAnchor = ANN.anchor || '';
  $('#annList').innerHTML = '<div class="warn">正在读取公告…</div>';
  fetch('api/announce?' + annQuery(extra), { cache: 'no-store' })
    .then(r => r.json())
    .then(j => {
      if (my !== ANN_SEQ.cur) return;
      ANN.data = j;
      if (j && j.ok) {
        ANN.page = j.page;
        if (ANN.anchor) {  /* 锚点只用一次 */
          ANN.anchor = '';
          try { history.replaceState(null, '', '?code=' + encodeURIComponent(D.code) + '&period=' + state.period + '&tab=ann'); } catch (e) {}
        }
      }
      renderAnn();
      if (wantAnchor) {   /* 从 /watch 公告动态点进来：定位到这条公告 */
        let el = null;
        try { el = document.querySelector('#annList .ann-item[data-id="' + (window.CSS && CSS.escape ? CSS.escape(wantAnchor) : wantAnchor) + '"]'); } catch (e) {}
        if (el) { el.classList.add('hit'); try { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (e) {} }
      }
    })
    .catch(() => { if (my === ANN_SEQ.cur) { ANN.data = { ok: false, error: '公告接口暂时不可用' }; renderAnn(); } });
}

function loadAnnMarkers() {
  if (!D) return;
  const code = D.code;
  fetch('api/announce?code=' + encodeURIComponent(code) + '&markers=1', { cache: 'no-store' })
    .then(r => r.json())
    .then(j => { if (!D || D.code !== code) return; ANN_DATES = (j && j.ok) ? (j.dates || []) : null; drawChart(); })
    .catch(() => { ANN_DATES = null; });
}

function annCatsHtml(j) {
  const c = (j && j.counts) || {};
  const order = [['all', '全部'], ['fin', '财务与业绩'], ['biz', '重大经营'], ['equity', '股权与资本运作'], ['dividend', '分红与股本'], ['gov', '公司治理'], ['risk', '风险事项'], ['other', '其他重要事项']];
  return order.map(([k, lab]) => {
    const n = k === 'all' ? (c.all || 0) : (c[k] || 0);
    if (k !== 'all' && !n) return '';
    return `<button type="button" role="button" class="ann-catbtn${ANN.cat === k ? ' on' : ''}" data-ancat="${k}" aria-pressed="${ANN.cat === k}">${lab}<span>${n}</span></button>`;
  }).join('');
}

function annOverviewHtml(j) {
  const latest = j.latest || null, lm = j.latest_major || null;
  const src = j.sources || {};
  const srcBits = Object.keys(src).map(k => `<span class="ann-srcst ${src[k].ok ? 'ok' : 'bad'}" title="${esc(src[k].error || ('抓取 ' + (src[k].fetched || 0) + ' 条 / 共 ' + (src[k].total == null ? '—' : src[k].total)))}">${annSrcName(k)} ${src[k].ok ? '✓' : '✗'}</span>`).join('');
  return `<div class="ann-ov-grid">
      <div><span class="ann-ov-k">最近公告日期</span><b>${latest ? esc(latest.published_date) : '—'}</b>${latest ? `<small>${esc(latest.title)}</small>` : ''}</div>
      <div><span class="ann-ov-k">最近一次重要事件</span><b class="ann-ov-t">${lm ? esc(lm.title) : '—'}</b>${lm ? `<small>${esc(lm.published_date)} · ${esc(lm.category_cn)}</small>` : ''}</div>
      <div><span class="ann-ov-k">近期公告数量</span><b>${j.recent30}<small> 条 · 近 30 天</small></b><small>已抓取 ${j.all_total} 条（巨潮总计见右）</small></div>
      <div><span class="ann-ov-k">数据更新</span><b class="ann-ov-t">${esc((j.updated || '').replace('T', ' ').slice(0, 16))}</b><small>${srcBits || '—'}</small></div>
    </div>`;
}

function annItemHtml(it) {
  const dt = (it.published_at || '');
  const hm = dt.length >= 16 ? dt.slice(11, 16) : '';
  const tier = it.tier === 'major' ? ' major' : '';
  const links = [];
  if (safeUrl(it.url)) links.push(`<a href="${escUrl(it.url)}" target="_blank" rel="noopener">原文 PDF ↗</a>`);
  if (safeUrl(it.page_url)) links.push(`<a href="${escUrl(it.page_url)}" target="_blank" rel="noopener">披露页 ↗</a>`);
  links.push(`<button type="button" class="wlink" data-ann-sum="${esc(it.id)}">看摘要</button>`);
  links.push(`<button type="button" class="wlink" data-ann-note="${esc(it.id)}">写研究记录</button>`);
  if (it.event_date) links.push(`<span class="ann-ev">事件日期 ${esc(it.event_date)}</span>`);
  return `<article class="ann-item${tier}" data-id="${esc(it.id)}">
      <div class="ann-date"><b>${esc((it.published_date || '').slice(5))}</b><span>${esc((it.published_date || '').slice(0, 4))}${hm ? ' ' + esc(hm) : ''}</span></div>
      <div class="ann-body">
        <div class="ann-tags"><span class="ann-cat c-${esc(it.category)}">${esc(it.category_cn)}</span><span class="ann-sub">${esc(it.subtype || '')}</span>${it.tier === 'major' ? '<span class="ann-major">重大</span>' : ''}<span class="ann-src">${esc(annSrcName(it.src))}</span></div>
        <h4 class="ann-t"><a href="${escUrl(it.page_url) || escUrl(it.url) || '#'}" target="_blank" rel="noopener">${esc(it.title)}</a></h4>
        <div class="ann-links">${links.join('')}</div>
        <div class="ann-sum" data-ann-sum-box="${esc(it.id)}" hidden></div>
      </div>
    </article>`;
}

function renderAnn() {
  const j = ANN.data;
  const ov = $('#annOverview'), cats = $('#annCats'), list = $('#annList'), pg = $('#annPager'), act = $('#annActive'), meta = $('#annMeta');
  if (!j) return;
  if (meta) meta.textContent = j.ok ? ((j.updated || '').slice(0, 16).replace('T', ' ')) : '—';
  if (!j.ok) {
    if (ov) ov.innerHTML = '';
    if (cats) cats.innerHTML = '';
    if (pg) pg.innerHTML = '';
    if (act) act.hidden = true;
    list.innerHTML = `<div class="warn">${esc(j.error || '公告暂时不可用')}　${D && D.code ? `<a href="/stock/api/announce?code=${encodeURIComponent(D.code)}&refresh=1" target="_blank">重试</a>` : ''}</div>`;
    return;
  }
  if (ov) ov.innerHTML = annOverviewHtml(j);
  if (cats) cats.innerHTML = annCatsHtml(j);
  if (act) {
    const bits = [];
    if (ANN.date) bits.push(`<span class="ann-chip">日期 ${esc(ANN.date)} <button type="button" class="wlink" data-ann-clear="date">✕</button></span>`);
    if (ANN.q) bits.push(`<span class="ann-chip">关键词「${esc(ANN.q)}」 <button type="button" class="wlink" data-ann-clear="q">✕</button></span>`);
    act.innerHTML = bits.join('');
    act.hidden = !bits.length;
  }
  if (!j.total) {
    list.innerHTML = '<div class="warn">没有符合条件的公告。' + (ANN.q || ANN.cat !== 'all' || ANN.date ? ' 换个筛选试试。' : '') + '</div>';
  } else {
    list.innerHTML = j.items.map(annItemHtml).join('');
  }
  if (pg) pg.innerHTML = j.pages > 1 ? `<button type="button" class="btn btn-ghost btn-sm" data-annpage="${j.page - 1}"${j.page <= 1 ? ' disabled' : ''}>← 上一页</button><span>第 ${j.page} / ${j.pages} 页 · 共 ${j.total} 条</span><button type="button" class="btn btn-ghost btn-sm" data-annpage="${j.page + 1}"${j.page >= j.pages ? ' disabled' : ''}>下一页 →</button>` : `<span>共 ${j.total} 条</span>`;
}

function annFindItem(id) {
  const j = ANN.data; if (!j || !j.items) return null;
  for (const it of j.items) if (it.id === id) return it;
  return null;
}

function annToggleSummary(id, btn) {
  const box = document.querySelector('[data-ann-sum-box="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]');
  if (!box) return;
  if (!box.hidden) { box.hidden = true; btn.textContent = '看摘要'; return; }
  box.hidden = false; btn.textContent = '收起摘要';
  if (box.getAttribute('data-load') === '1') return;
  box.innerHTML = '<div class="ann-sum-note">正在读取原文 PDF 并抽取…（第一次要下载 PDF）</div>';
  fetch('api/announce/detail?code=' + encodeURIComponent(D.code) + '&id=' + encodeURIComponent(id), { cache: 'no-store' })
    .then(r => r.json())
    .then(j => { box.setAttribute('data-load', '1'); box.innerHTML = annSumHtml(j, id); })
    .catch(() => { box.innerHTML = '<div class="ann-sum-fail">摘要接口暂时不可用；请看原文。</div>'; });
}

function annSumHtml(j, id) {
  const srcBtn = `<a href="${escUrl((annFindItem(id) || {}).url) || '#'}" target="_blank" rel="noopener">看原文 PDF ↗</a>`;
  if (!j || !j.ok) {
    return `<div class="ann-sum-fail"><b>无法自动解析这份公告的 PDF：</b>${esc((j && j.reason) || '解析失败')}。<br>没有生成摘要 —— 请直接看原文：${srcBtn}</div>`;
  }
  const s = j.summary || {};
  const hl = (s.highlights || []).map(x => `<li>${esc(x)}</li>`).join('');
  const figs = (s.figures || []).length ? '<div class="ann-sum-row"><span class="ann-sum-k">关键数字</span><span class="ann-figs">' + s.figures.map(f => `<span class="ann-fig"><i>${esc(f.kind)}</i>${esc(f.value)}</span>`).join('') + '</span></div>' : '';
  const parties = (s.parties || []).length ? `<div class="ann-sum-row"><span class="ann-sum-k">涉及主体</span><span>${s.parties.map(esc).join(' · ')}</span></div>` : '';
  const stage = s.stage ? `<div class="ann-sum-row"><span class="ann-sum-k">进展阶段</span><span><b>${esc(s.stage)}</b>${s.stage_quote ? `　<i class="ann-q">「${esc(s.stage_quote)}」</i>` : ''}</span></div>` : '';
  const unc = (s.uncertain || []).length ? '<div class="ann-sum-row"><span class="ann-sum-k">尚未确定</span><span><ul class="ann-unc">' + s.uncertain.map(x => `<li>${esc(x)}</li>`).join('') + '</ul></span></div>' : '';
  return `<div class="ann-sum-note">机器抽取 · 规则 ${esc(s.method || 'extract-v1')} · 每句都是原文片段 · <b>一切以原文为准</b>${s.pages ? ' · 原文 ' + s.pages + ' 页' : ''}</div>
    ${hl ? `<div class="ann-sum-row"><span class="ann-sum-k">要点</span><span><ul class="ann-hl">${hl}</ul></span></div>` : ''}
    ${stage}${figs}${parties}${unc}
    <div class="ann-sum-row"><span class="ann-sum-k">原文</span><span>${srcBtn}</span></div>`;
}

function annToNote(id) {
  const it = annFindItem(id); if (!it) return;
  NOTE_EDIT = null; NOTE_TAGS = ['data'];
  PENDING_ANN = { id: it.id, title: it.title, date: it.published_date || '', url: it.page_url || it.url || '' };
  paintNoteTags();
  const ta = $('#noteText');
  if (ta) { ta.value = '【公告】' + it.title + '（' + (it.published_date || '') + '）\n'; ta.focus(); }
  const b = $('#noteSave'); if (b) b.textContent = '记一笔';
  const c = $('#noteCancel'); if (c) c.hidden = false;
  const card = $('#stockNotesCard');
  if (card && card.scrollIntoView) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

function annOpenDate(date) {
  setStockTab('ann');
  ANN.date = date; ANN.cat = 'all'; ANN.q = ''; ANN.page = 1; ANN.anchor = '';
  loadAnnounce();
  const list = $('#annList'); if (list) list.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

(function bindAnn() {
  const box = $('#annCard'); if (!box) return;
  box.addEventListener('click', e => {
    const t = e.target;
    const cat = t.closest('[data-ancat]');
    if (cat) { ANN.cat = cat.getAttribute('data-ancat'); ANN.page = 1; loadAnnounce(); return; }
    const pg = t.closest('[data-annpage]');
    if (pg && !pg.disabled) { const n = Number(pg.getAttribute('data-annpage')); if (n >= 1) { ANN.page = n; loadAnnounce(); } return; }
    const sum = t.closest('[data-ann-sum]');
    if (sum) { annToggleSummary(sum.getAttribute('data-ann-sum'), sum); return; }
    const nt = t.closest('[data-ann-note]');
    if (nt) { annToNote(nt.getAttribute('data-ann-note')); return; }
    const cl = t.closest('[data-ann-clear]');
    if (cl) { const k = cl.getAttribute('data-ann-clear'); if (k === 'date') ANN.date = ''; if (k === 'q') { ANN.q = ''; const q = $('#annQ'); if (q) q.value = ''; } ANN.page = 1; loadAnnounce(); return; }
    if (t.id === 'annRefresh') { ANN.page = 1; loadAnnounce({ refresh: '1' }); return; }
  });
  let tmr = null;
  const qEl = $('#annQ');
  if (qEl) qEl.addEventListener('input', () => { clearTimeout(tmr); tmr = setTimeout(() => { ANN.q = qEl.value.trim(); ANN.page = 1; loadAnnounce(); }, 320); });
  const rEl = $('#annRange');
  if (rEl) rEl.addEventListener('change', () => { ANN.range = rEl.value; ANN.page = 1; loadAnnounce(); });
})();



/* ============================================================
   P6 · 基本面（/api/finance + /api/finance/peer ← stock/finance.py）
   只摆事实：合并报表 / 年初至今累计 / 单季=累计差 / 缺失 — / 不评级不预测
   ============================================================ */
const FIN = { code: '', data: null, pane: 'overview', peer: null, peerErr: '', peerLoading: false, seq: 0 };

function finY(v) { return v == null || !isFinite(v) ? '—' : (Math.abs(v) >= 1e8 ? (v / 1e8).toFixed(2) + ' 亿' : (Math.abs(v) >= 1e4 ? (v / 1e4).toFixed(1) + ' 万' : Number(v).toFixed(2))); }
function finN(v, n) { return v == null || !isFinite(v) ? '—' : Number(v).toFixed(n == null ? 2 : n); }
function finP(v, n) { return v == null || !isFinite(v) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(n == null ? 1 : n) + '%'; }
function finC(v) { return v == null ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : 'flat'); }
function finFlagCls(k) { return k === 'warn' ? 'warn' : 'info'; }

function finOnStock() {
  FIN.code = D ? D.code : ''; FIN.data = null; FIN.peer = null; FIN.pane = 'overview'; FIN.peerErr = ''; FIN.peerLoading = false;
  if (!D) return;
  if (!(D.code.indexOf('sh') === 0 || D.code.indexOf('sz') === 0)) {
    $('#finMeta').textContent = '—';
    $('#finHead').innerHTML = '';
    $('#finOverview').innerHTML = '<div class="warn">基本面目前只覆盖 A 股（沪深）。美股暂不支持。</div>';
    return;
  }
  $('#finOverview').innerHTML = '<div class="warn">正在读取财务数据…（首次约 1~3 秒）</div>';
  loadFinance();
}

function loadFinance(force) {
  if (!D) return;
  const my = ++FIN.seq;
  fetch('api/finance?code=' + encodeURIComponent(D.code) + (force ? '&refresh=1' : ''), { cache: 'no-store' })
    .then(r => r.json())
    .then(j => { if (my !== FIN.seq) return; FIN.data = j; renderFinance(); })
    .catch(() => { if (my !== FIN.seq) return; FIN.data = { ok: false, error: '基本面接口暂时不可用' }; renderFinance(); });
}

function finTbl(head, rows, cls) {
  return '<div class="fin-tw"><table class="fin-tbl ' + (cls || '') + '"><thead><tr>' + head.map(h => '<th>' + h + '</th>').join('') + '</tr></thead><tbody>'
    + rows.map(r => '<tr>' + r.map(c => '<td>' + c + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>';
}

function renderFinance() {
  const j = FIN.data;
  if (!j) return;
  const meta = $('#finMeta');
  if (!j.ok) {
    if (meta) meta.textContent = '—';
    if ($('#finHead')) $('#finHead').innerHTML = '';
    $('#finOverview').innerHTML = '<div class="warn">' + esc(j.error || '财务数据暂缺') + '</div>';
    return;
  }
  const staleNote = j.stale ? '<div class="warn">缓存已超过 24 小时，正在后台刷新；当前展示的是上次抓取的数据。</div>' : '';
  const L = j.latest || {};
  const ind = j.industry || {};
  if (meta) meta.textContent = (j.updated || '').slice(0, 16).replace('T', ' ') + ' 更新 · 共 ' + j.periods_n + ' 期（' + String(j.first_period || '').slice(0, 4) + ' 年起）';
  // ---- 头部 4 格：最新一期
  $('#finHead').innerHTML = '<div class="fin-ov4">'
    + '<div><span>最新报告期</span><b>' + esc(L.d || '') + ' ' + esc(L.type || '') + '</b><small>披露 ' + esc(L.notice || '—') + '</small></div>'
    + '<div><span>营业总收入（年初至今）</span><b>' + finY(L.rev) + '</b><small class="' + finC(L.rev_yoy) + '">同比 ' + finP(L.rev_yoy) + '</small></div>'
    + '<div><span>归母净利润（年初至今）</span><b>' + finY(L.np) + '</b><small class="' + finC(L.np_yoy) + '">同比 ' + finP(L.np_yoy) + '</small></div>'
    + '<div><span>ROE（加权）· 毛利率</span><b>' + finN(L.roe, 1) + '% · ' + finN(L.gross, 1) + '%</b><small>净利率 ' + finN(L.net_margin, 1) + '% · 资产负债率 ' + finN(L.debt_ratio, 1) + '%</small></div>'
    + '</div>';

  // ---- 概览
  const A = j.annual || [], Q = j.quarters || [], S = j.single_q || [];
  let h = staleNote + '<div class="fin-block"><h4>公司概况</h4><dl class="fin-kv">'
    + '<div><dt>公司</dt><dd>' + esc(j.name || '') + '（' + esc(j.code) + '）</dd></div>'
    + '<div><dt>申万行业</dt><dd>' + esc(ind.sw1 || '—') + (ind.sw2 ? ' / ' + esc(ind.sw2) : '') + '</dd></div>'
    + '<div><dt>报表口径</dt><dd>合并报表 · 币种 ' + esc(L.cur || 'CNY') + ' · 金额单位 元</dd></div>'
    + '<div><dt>数据覆盖</dt><dd>' + j.periods_n + ' 个报告期（' + esc(j.first_period || '—') + ' 起）· 来源：东方财富 F10 财务数据</dd></div>'
    + '</dl></div>';
  // 异常提示
  if ((j.flags || []).length) {
    h += '<div class="fin-block"><h4>规则提示 <small>只看数字变化，不是结论</small></h4><ul class="fin-flags">'
      + j.flags.map(f => '<li class="' + finFlagCls(f.level) + '"><b>' + esc(f.d || '') + '</b>' + esc(f.text) + '</li>').join('') + '</ul></div>';
  } else {
    h += '<div class="fin-block"><h4>规则提示</h4><p class="fin-note">按固定阈值扫描（同比 ±20~50%、毛利率 ±5pct、净利同比 ±30~100%、经营现金流为负、净现比 <0.5 或 >3、资产负债率 ≥70%、商誉/权益 ≥20%、应收增速比营收快 20pct）—— 没有命中，不等于没有问题。</p></div>';
  }
  // 5 年趋势（年报）
  if (A.length) {
    h += '<div class="fin-block"><h4>近 ' + A.length + ' 年年度趋势 <small>年报 · 新→旧</small></h4>'
      + finTbl(['年度', '披露日', '营业总收入', '营收同比', '归母净利润', '净利同比', 'ROE', '毛利率'],
        A.map(r => [esc(r.d.slice(0, 4)), esc(r.notice || '—'), finY(r.rev), '<span class="' + finC(r.rev_yoy) + '">' + finP(r.rev_yoy) + '</span>',
          finY(r.np), '<span class="' + finC(r.np_yoy) + '">' + finP(r.np_yoy) + '</span>', finN(r.roe, 1) + '%', finN(r.gross, 1) + '%']), 'fin-tbl-num')
      + (j.cagr_rev != null ? '<p class="fin-note">营业总收入 ' + esc(A[A.length - 1].d.slice(0, 4)) + '→' + esc(A[0].d.slice(0, 4)) + ' 年复合增速 ' + finP(j.cagr_rev) + '（按首尾两期算，仅作长期变化的参照）。</p>' : '')
      + '</div>';
  }
  // 主营构成
  const mo = j.mainop;
  if (mo && mo.by) {
    const labs = { '1': '按行业', '2': '按产品', '3': '按地区' };
    h += '<div class="fin-block"><h4>经营结构 · 主营构成 <small>最近一期 ' + esc(mo.d || '') + '（原样披露）</small></h4>';
    Object.keys(mo.by).sort().forEach(k => {
      const rows = mo.by[k] || [];
      if (!rows.length) return;
      h += '<h5 class="fin-h5">' + (labs[k] || ('类型' + k)) + '</h5>'
        + finTbl(['项目', '主营收入', '占比', '毛利率'],
          rows.map(r => [esc(r.name || ''), finY(r.inc), r.ratio == null ? '—' : (Number(r.ratio) * 100).toFixed(1) + '%', r.gm == null ? '—' : (Number(r.gm) * 100).toFixed(1) + '%'])
            .sort((a, b) => 0), 'fin-tbl-num');
    });
    h += '</div>';
  } else {
    h += '<div class="fin-block"><h4>经营结构 · 主营构成</h4><p class="fin-note">数据源没有这只股票的主营构成（按产品 / 地区）披露数据 —— 不展示、不推测。</p></div>';
  }
  $('#finOverview').innerHTML = h;

  // ---- 盈利 · 成长
  let p = '';
  if (A.length) {
    p += '<div class="fin-block"><h4>年报 · 盈利与成长（近 ' + A.length + ' 年）</h4>'
      + finTbl(['年度', '披露日', '营收', '营收同比', '归母净利', '净利同比', '扣非净利', '扣非同比', '毛利率', '净利率', 'ROE'],
        A.map(r => [esc(r.d.slice(0, 4)), esc(r.notice || '—'), finY(r.rev), '<span class="' + finC(r.rev_yoy) + '">' + finP(r.rev_yoy) + '</span>',
          finY(r.np), '<span class="' + finC(r.np_yoy) + '">' + finP(r.np_yoy) + '</span>', finY(r.kcf),
          '<span class="' + finC(r.kcf_yoy) + '">' + finP(r.kcf_yoy) + '</span>', finN(r.gross, 1) + '%', finN(r.net_margin, 1) + '%', finN(r.roe, 1) + '%']), 'fin-tbl-num')
      + '<p class="fin-note">同比为披露口径（归母 / 扣非 / 营收的同比增长率）。扣非净利 = 扣除非经常性损益后的归母净利润 —— 看「扣非 / 归母」差多少，能大致判断利润里有多少来自非经常项。</p></div>';
  }
  if (Q.length) {
    p += '<div class="fin-block"><h4>近 ' + Q.length + ' 个季度 · 累计值 <small>一季报=Q1，中报=H1，三季报=前三个季度，年报=全年</small></h4>'
      + finTbl(['报告期', '披露日', '营收(累计)', '营收同比', '归母净利(累计)', '净利同比', '毛利率', 'ROE'],
        Q.map(r => [esc(r.d) + ' <small>' + esc(r.tcn) + '</small>', esc(r.notice || '—'), finY(r.rev), '<span class="' + finC(r.rev_yoy) + '">' + finP(r.rev_yoy) + '</span>',
          finY(r.np), '<span class="' + finC(r.np_yoy) + '">' + finP(r.np_yoy) + '</span>', finN(r.gross, 1) + '%', finN(r.roe, 1) + '%']), 'fin-tbl-num')
      + '</div>';
  }
  if (S.length) {
    p += '<div class="fin-block"><h4>近 ' + S.length + ' 个季度 · 单季度 <small>单季 = 本期累计 − 上期累计（Q1 即累计）；单季同比 = 与去年同季单季比；环比 = 与上一季单季比</small></h4>'
      + finTbl(['单季', '报告期', '单季营收', '单季营收同比', '单季营收环比', '单季归母净利', '单季净利同比', '单季净利环比'],
        S.map(r => [esc(r.label), esc(r.d), finY(r.rev), '<span class="' + finC(r.rev_yoy) + '">' + finP(r.rev_yoy) + '</span>', '<span class="' + finC(r.rev_qoq) + '">' + finP(r.rev_qoq) + '</span>',
          finY(r.np), '<span class="' + finC(r.np_yoy) + '">' + finP(r.np_yoy) + '</span>', '<span class="' + finC(r.np_qoq) + '">' + finP(r.np_qoq) + '</span>']), 'fin-tbl-num')
      + '<p class="fin-note">⚠ 累计值不能和单季值直接比较：比如「中报营收」是半年累计，要和「去年同期半年累计」比；单季只和去年同季单季、或上一季单季比。Q4 单季 = 年报 − 三季报（含年末计提，波动通常最大）。</p></div>';
  }
  $('#finProfit').innerHTML = p || '<div class="warn">没有可用的盈利数据。</div>';

  // ---- 现金流 · 健康
  let c = '';
  if (A.length) {
    c += '<div class="fin-block"><h4>现金流质量（年报）</h4>'
      + finTbl(['年度', '经营现金流净额', '归母净利润', '净现比(经营现金流÷归母)', '购建长期资产', '自由现金流(经营现金流 − 购建长期资产)'],
        A.map(r => {
          const ratio = (r.ocf != null && r.np != null && r.np > 0) ? (r.ocf / r.np) : null;
          return [esc(r.d.slice(0, 4)), finY(r.ocf), finY(r.np), ratio == null ? '—' : ratio.toFixed(2), finY(r.capex), finY(r.fcf)];
        }), 'fin-tbl-num')
      + '<p class="fin-note">净现比 = 经营活动现金流净额 ÷ 归母净利润（>1 说明利润收到了现金，<1 说明有利润没收到现金；为负要具体看原因 —— 只作线索，不下结论）。自由现金流 = 经营现金流净额 − 购建固定资产、无形资产和其他长期资产支付的现金。</p></div>';
  }
  if (A.length) {
    const y = A[0], q = L;
    c += '<div class="fin-block"><h4>偿债与资产质量 <small>最新年报 + 最新一期</small></h4>'
      + finTbl(['项目', '最新年报（' + esc(y.d) + '）', '最新一期（' + esc(q.d || '—') + '）'],
        [['资产负债率', finN(y.debt_ratio, 1) + '%', finN(q.debt_ratio, 1) + '%'],
         ['流动比率', finN(y.cr, 2), finN(q.cr, 2)],
         ['速动比率', finN(y.qr, 2), finN(q.qr, 2)],
         ['应收账款', finY(y.ar), finY(q.ar)],
         ['存货', finY(y.inv), finY(q.inv)],
         ['商誉', finY(y.goodwill), finY(q.goodwill)],
         ['短期借款', finY(y.short_loan), finY(q.short_loan)],
         ['货币资金', finY(y.cash), finY(q.cash)],
         ['总资产', finY(y.assets), finY(q.assets)]], 'fin-tbl-num')
      + '<p class="fin-note">资产负债率 = 总负债 ÷ 总资产；流动比率 = 流动资产 ÷ 流动负债；速动比率 = (流动资产 − 存货) ÷ 流动负债。商誉、应收账款、存货来自资产负债表原值。</p></div>';
  }
  $('#finCash').innerHTML = c || '<div class="warn">没有可用的现金流 / 资产负债数据。</div>';

  // ---- 报告 · 出处
  const P = (j.periods || []);
  let s = '<div class="fin-block"><h4>最近报告期与披露日 <small>报告期结束日 ≠ 披露日</small></h4>'
    + finTbl(['报告期', '类型', '披露日', '数据更新日', '定期报告公告'], P.map(r => [esc(r.d), esc(r.type || '—'), esc(r.notice || '—'), esc(r.update || '—'),
      r.ann_url ? '<a href="' + (escUrl(r.ann_url) || '#') + '" target="_blank" rel="noopener">' + esc((r.ann_title || '公告').slice(0, 26)) + ' ↗</a>' : '—']), 'fin-tbl-num')
    + '<p class="fin-note">披露日 = 数据源的 NOTICE_DATE；原始公告链接来自「巨潮资讯网」定期报告公告（按披露日 ±6 天 + 标题匹配，匹配不上就显示 —）。</p></div>';
  s += '<div class="fin-block"><h4>口径与出处</h4><ul class="fin-src">'
    + '<li>数据来源：东方财富 F10 财务数据（主要指标 / 利润表 / 现金流量表 / 资产负债表 / 主营构成），按报告期原始披露值。</li>'
    + '<li>报表口径：<b>合并报表</b>；币种 CNY；金额单位 <b>元</b>（表格里折成 亿 / 万显示）。</li>'
    + '<li>利润表、现金流量表为<b>年初至今累计</b>；单季度由「本期累计 − 上期累计」得到，不是数据源直接给的。</li>'
    + '<li>是否追溯调整：数据源没有明确标记。若某期「数据更新日」晚于「披露日」，可能被修订过 —— 请点上面的公告回原文核对。</li>'
    + '<li>报告期结束日 ≠ 市场知道它的日子：按时间回看，请用每张表的「披露日」。</li>'
    + '<li>缺失值显示「—」，不补 0；不把累计当单季；不把不同口径混在一起。</li></ul></div>';
  $('#finSource').innerHTML = s;

  // 子标签显示
  finShowPane(FIN.pane);
}

function finShowPane(name) {
  FIN.pane = name;
  $$('#finTabs .fin-tab').forEach(b => { const on = b.getAttribute('data-fin') === name; b.classList.toggle('on', on); b.setAttribute('aria-selected', on ? 'true' : 'false'); });
  $$('.fin-pane').forEach(p => { p.hidden = p.getAttribute('data-fin-pane') !== name; });
  if (name === 'peer') loadPeer();
}

function loadPeer() {
  if (!FIN.data || !FIN.data.ok) return;
  if (FIN.peer || FIN.peerLoading) { if (FIN.peer) renderPeer(); return; }
  FIN.peerLoading = true; FIN.peerErr = '';
  $('#finPeer').innerHTML = '<div class="warn">正在比较同行业（申万一级）公司…首次需要几秒</div>';
  fetch('api/finance/peer?code=' + encodeURIComponent(FIN.code), { cache: 'no-store' })
    .then(r => r.json()).then(j => { FIN.peerLoading = false; if (j && j.ok) FIN.peer = j; else FIN.peerErr = (j && j.error) || '同行比较暂缺'; renderPeer(); })
    .catch(() => { FIN.peerLoading = false; FIN.peerErr = '同行比较接口暂时不可用'; renderPeer(); });
}

function renderPeer() {
  const box = $('#finPeer');
  if (FIN.peerErr) { box.innerHTML = '<div class="warn">' + esc(FIN.peerErr) + '</div>'; return; }
  const p = FIN.peer; if (!p) return;
  const M = p.metrics || {};
  const rows = Object.keys(M).map(k => {
    const m = M[k];
    return m;
  });
  let h = '<div class="fin-block"><h4>同行比较 · ' + esc(p.sw1 || '') + ' <small>同一申万一级行业 · 报告期 ' + esc(p.report_date || '—') + ' · 行业共 ' + p.n_total + ' 家，样本 ' + p.sample_n + ' 家' + (p.sample_n < p.n_total ? '（行业过大，等距抽样）' : '') + (p.mixed_periods_n ? ' · ' + p.mixed_periods_n + ' 家最新年报为其他报告期（混期，比较仅供参考）' : '') + '</small></h4>'
    + '<div class="fin-tw"><table class="fin-tbl fin-tbl-num"><thead><tr><th>指标</th><th>本股</th><th>行业中位</th><th>中间 50% 区间（P25–P75）</th><th>全样本范围</th><th>本股位置</th><th>样本</th></tr></thead><tbody>';
  [['rev_yoy', '营收同比'], ['np_yoy', '归母净利润同比'], ['gross', '毛利率'], ['net_margin', '净利率'], ['roe', 'ROE（加权）'], ['ocf_ps', '每股经营现金流'], ['debt_ratio', '资产负债率']].forEach(([k, lab]) => {
    const m = M[k]; if (!m) return;
    const u = m.unit === '%' ? '%' : '';
    const f = v => v == null ? '—' : (Number(v).toFixed(m.unit === '元' ? 2 : 1) + u);
    const pos = m.below_pct == null ? '—' : ('高于 ' + m.below_pct + '% 的样本');
    h += '<tr><td>' + lab + '</td><td><b>' + f(m.me) + '</b></td><td>' + f(m.median) + '</td><td>' + f(m.p25) + ' ~ ' + f(m.p75) + '</td><td>' + f(m.min) + ' ~ ' + f(m.max) + '</td><td>' + pos + '</td><td>' + m.n + '</td></tr>';
  });
  h += '</tbody></table></div>';
  h += '<p class="fin-note">位置 = 样本里「低于本股」的比例（分布对照，不是排名，更不是选股建议）。不同行业的盈利指标不能直接比；ROE / 净利率会被杠杆、会计政策影响。每股经营现金流为「经营活动现金流净额 ÷ 总股本」口径（数据源 MGJYXJJE）。</p></div>';

  // 样本公司表
  const peers = p.peers || [];
  if (peers.length) {
    h += '<div class="fin-block"><h4>样本公司 <small>按名称排（不按任何指标排）</small></h4>'
      + finTbl(['公司', '营收同比', '净利同比', '毛利率', '净利率', 'ROE', '每股经营现金流', '资产负债率'],
        peers.map(x => {
          const me = x.code === p.code;
          return [me ? '<b>' + esc(x.name) + '（本股）</b>' : esc(x.name),
            finP(x.rev_yoy), finP(x.np_yoy), finN(x.gross, 1) + '%', finN(x.net_margin, 1) + '%', finN(x.roe, 1) + '%', finN(x.ocf_ps, 2), finN(x.debt_ratio, 1) + '%'];
        }), 'fin-tbl-num') + '</div>';
  }
  box.innerHTML = h;
}

(function bindFin() {
  const tabs = $('#finTabs');
  if (tabs) tabs.addEventListener('click', e => {
    const b = e.target.closest('[data-fin]'); if (!b) return;
    finShowPane(b.getAttribute('data-fin'));
  });
})();

init();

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
