'use strict';
/* ============================================================
   A股·今日 · 前端
   指数 / 市场温度 / 行业筛选排序 / 国家队 ETF 标签页 / 5 年份额图
   ============================================================ */

const $ = s => document.querySelector(s);
const WD = ['日', '一', '二', '三', '四', '五', '六'];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

const fx = (v, d = 2) => (v == null || !isFinite(v)) ? '—' : Number(v).toFixed(d);
const spct = v => (v == null || !isFinite(v)) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%';
const sgn = (v, d = 1) => (v == null || !isFinite(v)) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(d);
const cls = v => (v == null) ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : 'flat');
const wd = d => WD[new Date(d + 'T00:00:00').getDay()];
const amt = v => v == null ? '—' : (Math.abs(v) >= 10000 ? (v / 10000).toFixed(2) + ' 万亿' : Math.round(v) + ' 亿');

const _cv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const C = {
  grid: `rgba(${_cv('--ink-rgb')}, .075)`,
  gridStrong: `rgba(${_cv('--ink-rgb')}, .14)`,
  axis: `rgba(${_cv('--ink-rgb')}, .46)`,
  axisFaint: `rgba(${_cv('--ink-rgb')}, .30)`,
  share: _cv('--violet') || '#5b4a9e',
  idx: _cv('--gold') || '#8a671c',
  net: _cv('--accent') || '#1f4b8c',
  netNeg: _cv('--c-net-neg') || '#8e8a7c',
  cross: _cv('--accent') || '#1f4b8c'
};

let SECTORS = [];
let SEC_OPEN = '';
const SECX = {};   /* 行业 → 今日快照（'loading' ｜ {ok,rows,snapshot}） */
let secSort = 'pct';
let etfTab = 'core';
const etfSort = { core: '', movers: '', watch: '' };
let LAST_TODAY = null, TOAST_TIMER = null;

const ATLAS_CTX_KEY = 'atlas_last_stock_v1';
function readAtlasCtx() {
  try {
    const c = JSON.parse(localStorage.getItem(ATLAS_CTX_KEY) || 'null');
    // A股·今日 不与形态对比联动：忽略从形态对比写入的股票上下文
    return c && c.code && c.via !== 'compare' ? c : null;
  } catch (e) { return null; }
}
function atlasCtxQuery(c) {
  return '?code=' + encodeURIComponent(c.code) + '&period=' + encodeURIComponent(c.period || 'd');
}
function updateAtlasLinks() {
  const c = readAtlasCtx();
  if (!c) return;
  const qs = atlasCtxQuery(c);
  document.querySelectorAll('.topnav a[href^="/stock"]').forEach(a => a.setAttribute('href', '/stock/' + qs));
}
function renderContinue() {
  const el = document.getElementById('continueBar');
  if (!el) return;
  const c = readAtlasCtx();
  if (!c) { el.hidden = true; return; }
  const qs = atlasCtxQuery(c);
  const plain = String(c.code).replace(/^us/i, '').replace(/^(sh|sz)/i, '');
  el.hidden = false;
  el.innerHTML = `<span class="cb-kicker">CONTINUE / 继续看</span>`
    + `<b>${esc(c.name || c.code)}</b><span class="cb-code">${esc(plain)}</span>`
    + `<span class="cb-actions">`
    + `<a href="/stock/${qs}">看股 K 线 <span aria-hidden="true">→</span></a>`
    + `</span>`;
  updateAtlasLinks();
}

function toast(msg) {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = msg;
  el.classList.add('on');
  clearTimeout(TOAST_TIMER);
  TOAST_TIMER = setTimeout(() => el.classList.remove('on'), 2300);
}

/* ---------------- 01 指数 ---------------- */
function renderIndexes(list) {
  list = list || [];
  let hi = null, lo = null;
  for (const x of list) {
    if (x.pct == null || !isFinite(x.pct)) continue;
    if (!hi || x.pct > hi.pct) hi = x;
    if (!lo || x.pct < lo.pct) lo = x;
  }
  const same = hi && lo && hi.pct === lo.pct;
  const badge = x => same ? '' : (x === hi ? '<em class="ibadge ib-up">最强</em>'
    : (x === lo ? '<em class="ibadge ib-down">最弱</em>' : ''));
  $('#indexes').innerHTML = list.map(x => `
    <div class="icard ${cls(x.pct)}" title="${esc(x.name)}｜开 ${fx(x.open)} · 高 ${fx(x.high)} · 低 ${fx(x.low)} · 昨收 ${fx(x.prev_close)}">
      <div class="iname"><span>${esc(x.name)}</span>${badge(x)}</div>
      <div class="iprice">${fx(x.price)}</div>
      <div class="ipct">${spct(x.pct)}</div>
      <div class="iamt">成交 ${amt(x.amount_yi)}</div>
    </div>`).join('');
}

/* ---------------- 02 市场温度 ---------------- */
function renderBreadth(b) {
  b = b || {};
  /* 15 秒轮询会重建这一块：涨跌榜折叠开着就保持开着（否则点 ☆ 时它会被收起来） */
  const prevBreadth = $('#breadth');
  const foldOpen = !!(prevBreadth && prevBreadth.querySelector('details.fold-ranks[open]'));
  const n = (b.up || 0) + (b.down || 0) + (b.flat || 0) || 1;
  const dist = b.dist || [];
  const mx = Math.max(...dist.map(d => d.n), 1);
  $('#breadthHint').textContent = `全市场 ${b.n} 只 A 股 · 13 桶分布`;
  $('#breadth').innerHTML = `
    <div class="hist">
      ${dist.map(d => {
        const p = (d.n / n * 100).toFixed(1);
        return `<div class="hcol" title="${esc(d.label)}：${d.n} 只（${p}%）">
          <div class="hbar ${d.label.startsWith('-') || d.label.startsWith('≤') ? 'hdown' : (d.label === '平' ? '' : 'hup')}"
               style="height:${Math.max(2, Math.round(d.n / mx * 92))}px"></div>
          <div class="hlabel">${esc(d.label)}</div>
          <div class="hn">${d.n}</div>
        </div>`;
      }).join('')}
    </div>
    <div class="guide-row">
      ${G('market_breadth', { value: (b.up || 0) / n * 100 ? ((b.up || 0) / n * 100).toFixed(1) + '%' : '—', state: '' , label: '上涨家数占比' })}
      ${G('median_return', { value: (b.median_pct == null ? '—' : (b.median_pct > 0 ? '+' : '') + Number(b.median_pct).toFixed(2) + '%'), state: '', label: '涨跌中位数' })}
      ${G('limit_updown', { value: `${b.limit_up ?? '—'} / ${b.limit_down ?? '—'}`, state: '', label: '涨停 / 跌停' })}
      ${G('turnover', { value: amt(b.amount_yi), state: '', label: '全市场成交额' })}
    </div>
    <details class="fold fold-ranks"${foldOpen ? ' open' : ''}>
      <summary><span class="eyebrow">MOVERS</span><b>涨跌幅榜 · 前 10</b><span class="sum-hint">点开看涨幅榜 / 跌幅榜（点名字 →「看股」；点 ☆ 加进「我的关注」）</span></summary>
      <div class="fold-body">${ranksHtml(b)}</div>
    </details>`;
}

/* ---------------- 涨跌幅榜（点名字 → 看股；点 ☆ → 我的关注） ---------------- */
function rankRow(r, i) {
  const inner = `<span class="rkidx">${String((i || 0) + 1).padStart(2, '0')}</span>`
    + (r.sym
      ? `<a class="rkn" href="/stock/?code=${r.sym}&period=d" target="_blank" title="去「看股」看 ${esc(r.name)} 的 K 线">${esc(r.name)}</a>`
      : `<span class="rkn">${esc(r.name)}</span>`)
    + `<span class="rkc">${esc(r.code)}</span>`
    + `<span class="rkp ${cls(r.pct)}">${spct(r.pct)}</span>`
    + `<span class="rka">${amt(r.amount_yi)}</span>`
    + (r.sym
      ? `<button type="button" class="wadd" data-wadd="${esc(r.sym)}" data-wname="${esc(r.name)}" aria-label="把 ${esc(r.name)} 加入我的关注">☆</button>`
      : '<span class="rkstar"></span>');
  return `<div class="rk">${inner}</div>`;
}

function ranksHtml(b) {
  if (!b.gainers || !b.gainers.length) return '';
  return `<div class="rank2">
    <div class="rankcol">
      <div class="h3">涨幅榜 · 前 10 <span class="rknote">点名字 →「看股」看 K 线</span></div>
      ${b.gainers.map((r, i) => rankRow(r, i)).join('')}
    </div>
    <div class="rankcol">
      <div class="h3">跌幅榜 · 前 10</div>
      ${(b.losers || []).map((r, i) => rankRow(r, i)).join('')}
    </div>
  </div>`;
}

/* ---------------- 03 行业：筛选 + 排序 ---------------- */
function renderSectors(list) {
  SECTORS = Array.isArray(list) ? list.slice() : [];
  paintSectors();
}

function paintSectors() {
  const box = $('#sectors');
  if (!box) return;
  const q = ($('#secQ') ? $('#secQ').value : '').trim().toLowerCase();
  let rows = SECTORS.slice();
  if (q) rows = rows.filter(s => String(s.name || '').toLowerCase().includes(q));
  if (secSort === 'up') {
    rows.sort((a, b) => (b.up / (b.n || 1)) - (a.up / (a.n || 1)) || (b.pct || 0) - (a.pct || 0));
  } else {
    rows.sort((a, b) => (b.pct || 0) - (a.pct || 0));
  }
  const mx = Math.max(...rows.map(x => Math.abs(x.pct || 0)), 1);
  const cnt = $('#secCount');
  if (cnt) cnt.textContent = rows.length === SECTORS.length
    ? `共 ${SECTORS.length} 个行业`
    : `${rows.length} / ${SECTORS.length} 个行业`;
  if (!rows.length) {
    box.innerHTML = `<div class="warn">没有匹配的行业：${esc(q)}</div>`;
    return;
  }
  box.innerHTML = `<div class="secgrid">` + rows.map(s => `
    <div class="secrow${SEC_OPEN === s.name ? ' open' : ''}" data-sec="${esc(s.name)}" role="button" tabindex="0"
         aria-expanded="${SEC_OPEN === s.name}" title="点一下看「${esc(s.name)}」今日快照涨幅前 6 只（可 ☆ 加关注）">
      <span class="secname" title="${esc(s.name)}">${esc(s.name)}</span>
      <span class="secbar"><i style="width:${(Math.abs(s.pct || 0) / mx * 100).toFixed(1)}%;background:${(s.pct || 0) >= 0 ? 'var(--up)' : 'var(--down)'}"></i></span>
      <span class="secpct ${cls(s.pct)}">${spct(s.pct)}</span>
      <span class="secn">${s.up}/${s.n}</span>
    </div>${SEC_OPEN === s.name ? secxHtml(s.name) : ''}`).join('') + `</div>`;
}

/* ---------------- 行业排行 → 展开：今日快照涨幅前 6（只读 /api/sector_stocks，可 ☆ 加关注） ---------------- */
function secxHtml(name) {
  const c = SECX[name];
  if (c === 'loading') return `<div class="secx" data-secx="${esc(name)}"><span class="secx-note">载入今日快照…</span></div>`;
  if (!c || c.ok === false) return `<div class="secx" data-secx="${esc(name)}"><span class="secx-note">${esc((c && c.reason) || '今日快照暂缺')}</span></div>`;
  const snap = c.snapshot || {};
  const list = c.rows || [];
  if (!list.length) return `<div class="secx" data-secx="${esc(name)}"><span class="secx-note">今日快照里没有这个行业的股票。</span></div>`;
  const sess = (snap.time && snap.time <= '15:00') ? '盘中快照，不是收盘价' : '收盘后快照';
  return `<div class="secx" data-secx="${esc(name)}">
    <div class="secx-head"><span class="eyebrow">TODAY SNAPSHOT</span><b>${esc(name)} · 今日涨幅前 ${list.length}</b>
      <span class="secx-note">今日快照 ${esc(snap.date || '')} ${esc(snap.time || '')}（${sess}）· 点 ☆ 加进「我的关注」</span></div>
    <div class="secx-rows">${list.map(r => `<div class="secx-row">
      <a class="secx-nm" href="/stock/?code=${encodeURIComponent(r.code)}&period=d" target="_blank" title="去「看股」看 ${esc(r.name)}">${esc(r.name)}<small>${esc(r.code)}</small></a>
      <b class="secx-pct ${cls(r.pct)}">${spct(r.pct)}</b>
      <span class="secx-px">${fx(r.price)}</span>
      <button type="button" class="wadd" data-wadd="${esc(r.code)}" data-wname="${esc(r.name)}" aria-label="把 ${esc(r.name)} 加入我的关注">☆</button>
    </div>`).join('')}</div>
  </div>`;
}
function toggleSector(name) {
  SEC_OPEN = (SEC_OPEN === name) ? '' : name;
  if (SEC_OPEN && !SECX[name]) {
    SECX[name] = 'loading';
    fetch('/api/sector_stocks?name=' + encodeURIComponent(name) + '&n=6', { cache: 'no-store' })
      .then(r => r.json())
      .then(j => { SECX[name] = (j && j.ok) ? j : (j || { ok: false, reason: '今日快照读取失败' }); })
      .catch(() => { SECX[name] = { ok: false, reason: '今日快照读取失败' }; })
      .then(() => { paintSectors(); if (window.AtlasWatch) AtlasWatch.syncAdd(document); });
  }
  paintSectors();
}

/* ---------------- 04 国家队（ETF 份额） ---------------- */
const NAT_SORTS = {
  core: [['', '默认顺序'], ['money_yi', '估算净申购'], ['delta_pct', '份额变动%'], ['delta_yi', '日变动'], ['shares_yi', '份额'], ['pct_chg', '涨跌%']],
  movers: [['', '默认顺序'], ['money_yi', '估算净申购'], ['delta_pct', '增幅'], ['delta_yi', '日变动'], ['shares_yi', '份额']],
  watch: [['', '默认顺序'], ['money_yi', '估算净申购'], ['delta_pct', '份额变动%'], ['delta_yi', '日变动'], ['shares_yi', '份额'], ['pct_chg', '涨跌%']]
};

function renderNational(n) {
  const el = $('#national');
  if (!el) return;
  if (!n || !n.ok) {
    el.innerHTML = `<div class="warn">国家队数据暂缺：${esc((n && n.reason) || '')}</div>`;
    return;
  }
  const rows = { core: n.core || [], movers: n.movers || [], watch: n.watch || [] };
  const tabs = [['core', '核心池'], ['movers', '全市场异动'], ['watch', '观察池']]
    .filter(([id]) => id !== 'watch' || rows.watch.length);
  if (!tabs.some(([id]) => id === etfTab)) etfTab = tabs[0][0];

  const t = n.totals || {};
  const opt = NAT_SORTS[etfTab] || NAT_SORTS.core;
  let sk = etfSort[etfTab] || '';
  if (!opt.some(o => o[0] === sk)) sk = '';
  let data = rows[etfTab].slice();
  if (sk) data.sort((a, b) => (Number(b[sk]) || 0) - (Number(a[sk]) || 0));

  const descs = {
    core: `核心池 ${rows.core.length} 只宽基 ETF · 份额变化 = 一级市场净申购`,
    movers: '份额单日增幅 ≥ 1% 且 ≥ 20 亿份 · 前 15 名',
    watch: `观察池 ${rows.watch.length} 只 · 看看还有谁在放量`
  };
  let tableHtml = '';
  if (!data.length) {
    tableHtml = `<div class="warn">这一栏暂无数据。</div>`;
  } else if (etfTab === 'movers') {
    tableHtml = `<div class="table-wrap"><table class="tbl">
      <thead><tr><th>代码</th><th>名称</th><th>份额(亿份)</th><th>日变动(亿份)</th><th>增幅</th><th>收盘价</th><th>估算净申购(亿元)</th></tr></thead>
      <tbody>${data.map(r => `<tr>
        <td>${esc(r.code)}</td><td>${esc(r.name)}</td>
        <td>${fx(r.shares_yi, 1)}</td>
        <td class="${cls(r.delta_yi)}">${sgn(r.delta_yi, 1)}</td>
        <td class="${cls(r.delta_pct)}">${spct(r.delta_pct)}</td>
        <td>${fx(r.price, 3)}</td>
        <td class="${cls(r.money_yi)}"><b>${sgn(r.money_yi, 1)}</b></td>
      </tr>`).join('')}</tbody>
    </table></div>`;
  } else {
    tableHtml = `<div class="table-wrap"><table class="tbl">
      <thead><tr><th>代码</th><th>名称</th><th>份额(亿份)</th><th>日变动(亿份)</th><th>变动%</th><th>收盘价</th><th>涨跌%</th><th>估算净申购(亿元)</th></tr></thead>
      <tbody>${data.map(r => `<tr>
        <td>${esc(r.code)}</td><td>${esc(r.name)}</td>
        <td>${fx(r.shares_yi, 1)}</td>
        <td class="${cls(r.delta_yi)}">${sgn(r.delta_yi, 2)}</td>
        <td class="${cls(r.delta_pct)}">${spct(r.delta_pct)}</td>
        <td>${fx(r.price, 3)}</td>
        <td class="${cls(r.pct_chg)}">${spct(r.pct_chg)}</td>
        <td class="${cls(r.money_yi)}"><b>${sgn(r.money_yi, 1)}</b></td>
      </tr>`).join('')}</tbody>
    </table></div>`;
  }

  const histRows = n.history || [];
  const hmax = Math.max(...histRows.map(h => Math.abs(h.money_yi)), 1) || 1;
  const hist = histRows.map(h => `
    <div class="nhcol" title="${esc(h.date)}：${sgn(h.money_yi, 1)} 亿元">
      <div class="nhval">${Math.round(h.money_yi)}</div>
      <div class="nhbar ${h.money_yi < 0 ? 'neg' : ''}" style="height:${Math.max(2, Math.round(Math.abs(h.money_yi) / hmax * 70))}px"></div>
      <div class="nhlabel">${esc(String(h.date || '').slice(5))}</div>
    </div>`).join('');

  el.innerHTML = `
    <div class="nhead">
      <span class="tag">ETF 份额法</span>份额公示日 <b>${esc(n.date)}</b>
      （对比前一日 ${esc(n.prev_date)}）　·　核心池 ${rows.core.length} 只宽基 ETF
    </div>
    <div class="nbig">
      <div><span class="k">核心池份额</span><span class="v">${fx(t.shares_yi, 0)} 亿份</span></div>
      <div><span class="k">当日份额变动</span><span class="v ${cls(t.delta_yi)}">${sgn(t.delta_yi, 1)} 亿份（${spct(t.delta_pct)}）</span></div>
      <div><span class="k">当日估算净申购</span><span class="v ${cls(t.money_yi)}">${sgn(t.money_yi, 1)} 亿元</span></div>
      <div><span class="k">近 ${n.n_history_days ?? histRows.length} 个交易日累计</span><span class="v ${cls(n.history_sum_money_yi)}">${sgn(n.history_sum_money_yi, 0)} 亿元</span></div>
    </div>
    <div class="etf-tabs" role="tablist" aria-label="ETF 明细视图">
      ${tabs.map(([id, label]) => `<button type="button" role="tab" class="etf-tab ${id === etfTab ? 'on' : ''}" data-tab="${id}" aria-selected="${id === etfTab ? 'true' : 'false'}">${label}<span>${rows[id].length}</span></button>`).join('')}
    </div>
    <div class="etf-pane">
      <div class="etf-pane-head">
        <span>${esc(descs[etfTab] || '')}</span>
        <span class="shscroll etf-hint">← 左右滑动表格 →</span>
        <label class="etf-sort">排序
          <select id="etfSort" aria-label="ETF 明细排序">
            ${opt.map(([val, lab]) => `<option value="${val}"${val === sk ? ' selected' : ''}>${lab}</option>`).join('')}
          </select>
        </label>
      </div>
      ${tableHtml}
    </div>
    <div class="h3">近 ${histRows.length} 个交易日 · 核心池估算净申购（亿元）</div>
    <div class="nhist">${hist}</div>
    <div class="note">${esc(n.note)}</div>`;

  el.querySelectorAll('.etf-tab').forEach(b => b.addEventListener('click', () => {
    etfTab = b.dataset.tab;
    renderNational(n);
  }));
  const sortSel = el.querySelector('#etfSort');
  if (sortSel) sortSel.addEventListener('change', () => {
    etfSort[etfTab] = sortSel.value;
    renderNational(n);
  });
}

/* ---------------- 05 ETF 份额 × 上证指数（近 5 年） ---------------- */
let SHARE = null, shPeriod = 'w', shSeries = 'core';
let shareZoom = { a: 0, b: 1 };
let sharePan = null, sharePanRaf = 0;

function shareMinSpan(n) { return n <= 1 ? 1 : Math.min(1, Math.max(5 / (n - 1), 0.004)); }

function shareVisible(n) {
  const last = n - 1;
  if (last <= 0) return [0, 0];
  let i0 = Math.max(0, Math.floor(shareZoom.a * last));
  let i1 = Math.min(last, Math.ceil(shareZoom.b * last));
  if (i1 <= i0) {
    i0 = Math.max(0, Math.min(last - 1, Math.round(shareZoom.a * last)));
    i1 = Math.min(last, i0 + 1);
  }
  return [i0, i1];
}

function zoomShare(factor, frac) {
  if (!SHARE || !SHARE.ok) return;
  const D = SHARE.periods[shPeriod];
  const n = D && D.x ? D.x.length : 0;
  if (n < 2) return;
  const span = shareZoom.b - shareZoom.a;
  const ns = Math.max(shareMinSpan(n), Math.min(1, span * factor));
  if (Math.abs(ns - span) < 1e-5) return;
  const f = Math.max(0, Math.min(1, frac == null ? 0.5 : frac));
  let a = shareZoom.a + (span - ns) * f;
  a = Math.max(0, Math.min(1 - ns, a));
  shareZoom = { a: a, b: a + ns };
  drawShareChart();
}

function resetShareZoom() {
  shareZoom = { a: 0, b: 1 };
  drawShareChart();
}

function updateShareZoomUI() {
  const D = SHARE && SHARE.ok ? SHARE.periods[shPeriod] : null;
  const n = D && D.x ? D.x.length : 0;
  const vis = n > 1 ? shareVisible(n) : [0, 0];
  const pct = n > 1 ? Math.max(100, Math.round((n - 1) / Math.max(1, vis[1] - vis[0]) * 100)) : 100;
  const span = shareZoom.b - shareZoom.a;
  document.querySelectorAll('[data-zoom-label]').forEach(e => { e.textContent = pct + '%'; });
  document.querySelectorAll('[data-zoom-ctl]').forEach(ctl => {
    const out = ctl.querySelector('[data-zoom="out"]');
    const inn = ctl.querySelector('[data-zoom="in"]');
    if (out) out.disabled = span >= 0.999;
    if (inn) inn.disabled = n < 2 || span <= shareMinSpan(n) + 1e-5;
  });
}

function shareGeom() {
  return { W: 1280, H: 440, L: 62, R: 62, T: 22, MB: 336, SB: 356, SBB: 420, fs: 11, titleY: 14, dateY: 435, barMax: 7, lineW: 2.1, idxW: 1.4 };
}

function fillShareSelect(id) {
  const sel = document.getElementById(id);
  if (!sel || sel.options.length || !SHARE || !SHARE.ok) return;
  sel.innerHTML = `<option value="core">核心池合计（${SHARE.codes.length} 只）</option>` +
    SHARE.codes.map(c => `<option value="${c}">${esc(SHARE.names[c] || c)}</option>`).join('');
}

function syncShareControls() {
  ['shSeg'].forEach(id => {
    const g = document.getElementById(id);
    if (!g) return;
    [...g.children].forEach(x => {
      const on = x.dataset.v === shPeriod;
      x.classList.toggle('on', on);
      x.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  });
  ['shSel'].forEach(id => {
    const s = document.getElementById(id);
    if (s) s.value = shSeries;
  });
}

async function loadShareHistory() {
  try { SHARE = await fetch('/api/share_history', { cache: 'no-store' }).then(r => r.json()); }
  catch (e) { SHARE = null; }
  const el = document.getElementById('shchart');
  if (!el) return;
  if (!SHARE || !SHARE.ok) {
    const msg = `<div class="warn">ETF 份额近 5 年历史还没生成（先跑 python build_share_history.py）${SHARE && SHARE.error ? '：' + esc(SHARE.error) : ''}</div>`;
    el.innerHTML = msg;
    return;
  }
  fillShareSelect('shSel');
  syncShareControls();
  drawShareChart();
}

function drawShareChartTo(elId, noteId, summaryId) {
  const el = document.getElementById(elId);
  if (!el || !SHARE || !SHARE.ok) return;
  const D = SHARE.periods[shPeriod];
  if (!D || !D.x.length) return;
  const n = D.x.length;
  const [i0, i1] = shareVisible(n);
  const m = i1 - i0 + 1;
  const sv = (shSeries === 'core' ? D.core : (D.etf[shSeries] || D.core)).slice(i0, i1 + 1);
  const iv = D.idx.slice(i0, i1 + 1), nv = D.net.slice(i0, i1 + 1);
  const G = shareGeom();
  const W = G.W, H = G.H, L = G.L, R = G.R, T = G.T, MB = G.MB, SB = G.SB, SBB = G.SBB, fs = G.fs;
  const xs = i => L + ((i - i0) / Math.max(1, i1 - i0)) * (W - L - R);
  const ext = arr => {
    let lo = Infinity, hi = -Infinity;
    for (const v of arr) if (v != null && isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.05 || 1;
    return [lo - pad, hi + pad];
  };
  const [s0, s1] = ext(sv), [idx0, idx1] = ext(iv);
  const yL = v => MB - (v - s0) / (s1 - s0) * (MB - T);
  const yR = v => MB - (v - idx0) / (idx1 - idx0) * (MB - T);
  const nabs = Math.max(...nv.map(v => Math.abs(v)), 1);
  const mid = (SB + SBB) / 2, half = (SBB - SB) / 2;

  let g = '';
  for (let k = 0; k <= 4; k++) {
    const yy = T + (MB - T) * k / 4;
    const lv = s1 - (s1 - s0) * k / 4, rv = idx1 - (idx1 - idx0) * k / 4;
    g += `<line x1="${L}" x2="${W - R}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" stroke="${C.grid}"/>`
      + `<text x="${L - 7}" y="${(yy + 4).toFixed(1)}" text-anchor="end" font-size="${fs}" fill="${C.axis}">${lv.toFixed(0)}</text>`
      + `<text x="${W - R + 7}" y="${(yy + 4).toFixed(1)}" font-size="${fs}" fill="${C.axis}">${rv.toFixed(0)}</text>`;
  }
  g += `<text x="${L}" y="${G.titleY}" font-size="${fs}" fill="${C.share}">份额（亿份）</text>`
    + `<text x="${W - R}" y="${G.titleY}" text-anchor="end" font-size="${fs}" fill="${C.idx}">上证指数</text>`;

  const bw = Math.max(1.2, Math.min(G.barMax, (W - L - R) / Math.max(1, m) * 0.62));
  for (let j = 0; j < m; j++) {
    const v = nv[j], h = Math.abs(v) / nabs * half;
    if (h < 0.4) continue;
    const xx = xs(i0 + j);
    g += `<rect x="${(xx - bw / 2).toFixed(1)}" y="${(v >= 0 ? mid - h : mid).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${v >= 0 ? C.net : C.netNeg}" opacity="${v >= 0 ? 0.62 : 0.5}"/>`;
  }
  g += `<line x1="${L}" x2="${W - R}" y1="${mid}" y2="${mid}" stroke="${C.gridStrong}"/>`;

  const pathOf = (arr, yfn) => arr.map((v, j) => (j ? 'L' : 'M') + xs(i0 + j).toFixed(1) + ' ' + yfn(v).toFixed(1)).join(' ');
  g += `<path d="${pathOf(iv, yR)}" fill="none" stroke="${C.idx}" stroke-width="${G.idxW}" opacity=".9"/>`;
  g += `<path d="${pathOf(sv, yL)}" fill="none" stroke="${C.share}" stroke-width="${G.lineW}" stroke-linejoin="round" stroke-linecap="round"/>`;

  const nt = Math.min(6, m);
  for (let k = 0; k < nt; k++) {
    const i = m === 1 ? i0 : Math.round(i0 + k * (i1 - i0) / (nt - 1));
    const lab = shPeriod === 'm' ? D.x[i].slice(0, 7) : D.x[i].slice(2);
    g += `<text x="${xs(i).toFixed(1)}" y="${G.dateY}" text-anchor="middle" font-size="${fs}" fill="${C.axis}">${esc(lab)}</text>`;
  }
  g += `<line class="sh-cross" x1="0" x2="0" y1="${T}" y2="${SBB}" stroke="${C.cross}" stroke-dasharray="3 3" opacity=".55" style="display:none"/>`;

  el.classList.toggle('is-zoomed', shareZoom.b - shareZoom.a < 0.999);
  el.innerHTML = `<div class="shreadout"><span class="shr-hint">悬停查看每日数值 · 滚轮缩放时间轴 · 放大后拖动平移 · 双击复位</span></div><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="ETF 份额与上证指数近 5 年走势">${g}</svg>`;

  const note = document.getElementById(noteId);
  if (note) {
    note.textContent = `${D.x[i0]} ~ ${D.x[i1]} · ` +
      (shPeriod === 'd' ? m + ' 个交易日' : shPeriod === 'w' ? m + ' 周' : m + ' 个月') +
      ` · 区间末 ${fx(sv[m - 1], 1)} 亿份 · 上证 ${fx(iv[m - 1], 2)}`;
  }

  const sumNet = nv.reduce((acc, v) => acc + (Number(v) || 0), 0);
  const dShare = sv[m - 1] - sv[0];
  const dIdxPct = (iv[m - 1] / iv[0] - 1) * 100;
  const sum = document.getElementById(summaryId);
  if (sum) sum.innerHTML = `
    <div class="shm"><span>区间核心池净申购</span><b class="${cls(sumNet)}">${sgn(sumNet, 0)} <small>亿元</small></b></div>
    <div class="shm"><span>所选份额变化</span><b class="${cls(dShare)}">${sgn(dShare, 1)} <small>亿份</small></b></div>
    <div class="shm"><span>上证指数区间涨跌</span><b class="${cls(dIdxPct)}">${spct(dIdxPct)}</b></div>`;

  const svg = el.querySelector('svg'), cross = el.querySelector('.sh-cross'), readout = el.querySelector('.shreadout');
  const readoutHint = () => { if (readout) readout.innerHTML = '<span class="shr-hint">悬停查看每日数值 · 滚轮缩放时间轴 · 放大后拖动平移 · 双击复位</span>'; };
  svg.addEventListener('mousemove', ev => {
    if (sharePan) return;
    const rect = svg.getBoundingClientRect();
    const px = (ev.clientX - rect.left) / rect.width * W;
    const t = Math.max(0, Math.min(1, (px - L) / (W - L - R)));
    const gi = Math.round(i0 + t * (i1 - i0));
    const j = Math.max(0, Math.min(m - 1, gi - i0));
    const X = xs(i0 + j).toFixed(1);
    cross.setAttribute('x1', X); cross.setAttribute('x2', X); cross.style.display = '';
    if (readout) readout.innerHTML = `<b class="shr-date">${esc(D.x[i0 + j])}</b><span>份额 <b>${fx(sv[j], 1)}</b> 亿份</span><span>上证指数 <b>${fx(iv[j], 2)}</b></span><span>估算净申购 <b class="shr-val ${cls(nv[j])}">${sgn(nv[j], 1)}</b> 亿元</span>`;
  });
  svg.addEventListener('mouseleave', () => { cross.style.display = 'none'; readoutHint(); });
  svg.addEventListener('wheel', ev => {
    if (!SHARE || !SHARE.ok || n < 2) return;
    if (ev.deltaY > 0 && shareZoom.b - shareZoom.a >= 0.999) return;
    ev.preventDefault();
    const rect = svg.getBoundingClientRect();
    const px = (ev.clientX - rect.left) / rect.width * W;
    const frac = Math.max(0, Math.min(1, (px - L) / (W - L - R)));
    const factor = Math.exp(Math.max(-360, Math.min(360, ev.deltaY)) * 0.0015);
    zoomShare(factor, frac);
  }, { passive: false });
  svg.addEventListener('dblclick', () => { if (shareZoom.b - shareZoom.a < 0.999) resetShareZoom(); });
  svg.addEventListener('pointerdown', ev => {
    if (ev.pointerType === 'touch') return;
    if (ev.button != null && ev.button !== 0) return;
    if (shareZoom.b - shareZoom.a >= 0.999) return;
    const rect = svg.getBoundingClientRect();
    sharePan = { x0: ev.clientX, a0: shareZoom.a, span: shareZoom.b - shareZoom.a, plotPx: rect.width * (W - L - R) / W, moved: false };
    document.body.classList.add('is-share-panning');
  });
}

function drawShareChart() {
  drawShareChartTo('shchart', 'shNote', 'shSummary');
  updateShareZoomUI();
}

function setSharePeriod(p) { shPeriod = p; shareZoom = { a: 0, b: 1 }; syncShareControls(); drawShareChart(); }
function setShareSeries(s) { shSeries = s; syncShareControls(); drawShareChart(); }

/* ---------------- 今日速览条 + 盘面深看 标签 ---------------- */
let depthTab = 'state';

function setDepthTab(name) {
  depthTab = name;
  document.querySelectorAll('#depthTabs .tab-btn').forEach(b => {
    const on = b.getAttribute('data-depth') === name;
    b.classList.toggle('on', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  document.querySelectorAll('#todayDepth .depth-pane').forEach(pn => { pn.hidden = pn.getAttribute('data-pane') !== name; });
  if (name === 'history' && typeof drawShareChart === 'function' && SHARE && SHARE.ok) drawShareChart();
}

function renderGlance(j) {
  const el = document.getElementById('glanceStrip'); if (!el) return;
  const r = j.regime || {}, v = j.vol_env || {}, ro = j.rotation_obs || {};
  if (!r.ok) { el.innerHTML = ''; return; }
  const b = r.breadth || {}, vol = r.volatility || {}, ind = r.industry || {}, e = r.etf || {};
  const chips = [
    { d: 'state', k: '广度', v: b.state || '—', s: b.up_ratio == null ? '' : '上涨 ' + Number(b.up_ratio).toFixed(1) + '%' },
    { d: 'p2', k: '波动环境', v: v.ok ? (v.grade || '—') : (vol.state || '—'),
      s: v.ok && v.vol20_percentile != null ? '近5年分位 ' + Number(v.vol20_percentile).toFixed(1) + '%' : '' },
    { d: 'sector', k: '行业结构', v: ind.state || '—', s: ind.leader ? ('当前领涨 ' + ind.leader) : '' },
    { d: 'etf', k: 'ETF 份额', v: e.state || '—', s: e.last5_money_yi == null ? '' : '近5日 ' + sgn(e.last5_money_yi, 1) + ' 亿' },
  ];
  if (ro.ok) chips.push({ d: 'p2', k: '领涨阶段', v: ro.stage_name || ro.stage_label || '—', s: '连续 ' + ro.duration + ' 天' });
  el.innerHTML = chips.map(c => `<button type="button" class="glance-item" data-depth="${c.d}"><span>${esc(c.k)}</span><b>${esc(c.v)}</b>${c.s ? `<small>${esc(c.s)}</small>` : ''}</button>`).join('');
}

document.addEventListener('click', e => {
  const b = e.target && e.target.closest ? e.target.closest('[data-depth]') : null;
  if (b) setDepthTab(b.getAttribute('data-depth'));
});
document.querySelectorAll('#depthTabs .tab-btn').forEach(b => b.addEventListener('click', () => setDepthTab(b.getAttribute('data-depth'))));

/* ---------------- P2：波动环境卡片 + 行业轮动观察 ---------------- */
function _veBar(v, maxv) { return Math.max(4, Math.round((Number(v) || 0) / (maxv || 1) * 100)); }

function renderP2(j) {
  const el = document.getElementById('p2Panel'); if (!el) return;
  const v = j.vol_env || {}, ro = j.rotation_obs || {};
  if (!v.ok && !ro.ok) {
    el.hidden = false;
    el.innerHTML = `<div class="section-head"><span class="section-num" aria-hidden="true">04</span>
      <div class="head-copy"><p class="eyebrow">VOLATILITY ENVIRONMENT · ROTATION WATCH</p><h2 id="p2Title">波动环境 · 行业轮动观察</h2></div>
      <span class="hint">描述性 · 不是预测</span></div>
      <div class="warn">${esc(v.reason || ro.reason || '暂无可用的波动环境数据。')}</div>`;
    return;
  }
  el.hidden = false;
  let vh = '';
  if (v.ok) {
    const maxv = Math.max(...(v.table || []).map(x => Number(x.mean20) || 0), 1);
    const rows = (v.table || []).map((r, i) => `<div class="ve-row${i === v.grade_idx ? ' on' : ''}" title="${esc(r.grade)} ${esc(r.range)} · n=${r.n} · 未来20日均值 ${r.mean20}%">
        <span class="ve-name">${esc(r.grade)}</span><span class="ve-range">${esc(r.range)}</span>
        <span class="ve-bar"><i style="width:${_veBar(r.mean20, maxv)}%"></i></span>
        <b class="ve-mean">${r.mean20 == null ? '—' : Number(r.mean20).toFixed(1) + '%'}</b>
        <span class="ve-n">n=${r.n}</span>
      </div>`).join('');
    vh = `<article class="p2-card" id="volEnvCard">
      <div class="p2-head"><span class="eyebrow">VOLATILITY ENVIRONMENT</span><span class="p2-date">计算日 ${esc(v.calc_date || '—')}</span></div>
      <h3 class="p2-title">市场波动环境 <span class="p2-chip ve-grade">${esc(v.grade)}</span></h3>
      <div class="p2-now">
        <span>20 日年化波动</span><b>${v.vol20_pct == null ? '—' : Number(v.vol20_pct).toFixed(1) + '%'}</b>
        <span>近 5 年分位</span><b>${v.vol20_percentile == null ? '—' : Number(v.vol20_percentile).toFixed(1) + '%'}</b>
        <span class="p2-sub">→ ${esc(v.grade)}（${esc(v.grade_range)} 分位）· ${esc(v.state || '—')}</span>
      </div>
      <div class="ve-table">
        <div class="ve-head"><span>五档</span><span>分位区间</span><span>之后 20 日已实现波动（历史均值）</span><span></span></div>
        ${rows}
      </div>
      <p class="p2-cap">条长 = 该档之后 20 个交易日「已实现波动」的年化均值（历史统计，不是预测）。当前档高亮。</p>
      <dl class="p2-facts">
        <div><dt>当前数据</dt><dd>20 日年化波动 ${v.vol20_pct == null ? '—' : Number(v.vol20_pct).toFixed(1) + '%'} · 近 5 年分位 ${v.vol20_percentile == null ? '—' : Number(v.vol20_percentile).toFixed(1) + '%'} · 五档「${esc(v.grade)}」</dd></div>
        <div><dt>计算日期</dt><dd>${esc(v.calc_date || '—')}</dd></div>
        <div><dt>历史统计依据</dt><dd>${esc(v.basis_text || '')}</dd></div>
        <div><dt>适用范围</dt><dd>${esc(v.scope || '')}</dd></div>
        <div><dt>不能说明什么</dt><dd>${esc(v.cannot || '')}</dd></div>
      </dl>
      <p class="p2-caveat">${esc(v.caveat || '')}</p>
      <div class="guide-row">${G('vol20', { value: v.vol20_pct == null ? '—' : Number(v.vol20_pct).toFixed(1) + '%', state: v.state, label: '20日年化波动' })}
        ${G('vol_percentile', { value: v.vol20_percentile == null ? '—' : Number(v.vol20_percentile).toFixed(1) + '%', state: v.grade, label: '波动历史分位' })}</div>
    </article>`;
  } else {
    vh = `<article class="p2-card"><div class="p2-head"><span class="eyebrow">VOLATILITY ENVIRONMENT</span></div>
      <h3 class="p2-title">市场波动环境</h3><div class="warn">${esc(v.reason || '数据不足，暂不显示')}</div></article>`;
  }

  let rh = '';
  if (ro.ok) {
    const st = (ro.stages || []).map(s => `<span class="rt-stage${s.label === ro.stage_label ? ' on' : ''}" title="n=${s.n} · rot 均值 ${s.rot_mean}">
        <b>${esc(s.label)}</b><i>${Number(s.rot_mean).toFixed(2)}</i><small>n=${s.n}</small></span>`).join('<span class="rt-arrow">→</span>');
    rh = `<article class="p2-card" id="rotationCard">
      <div class="p2-head"><span class="eyebrow">INDUSTRY ROTATION WATCH</span><span class="p2-date">计算日 ${esc(ro.calc_date || '—')}</span></div>
      <h3 class="p2-title">行业轮动观察 <span class="p2-chip rt-stage-chip">${esc(ro.stage_name || ro.stage_label)}</span></h3>
      <div class="p2-now"><span>当前领涨</span><b>${esc(ro.leader || '—')}</b>
        <span>已连续领涨</span><b>${ro.duration == null ? '—' : ro.duration + ' 天'}</b>
        <span class="p2-sub">${ro.leader_ret20 == null ? '' : '20日 ' + (Number(ro.leader_ret20) > 0 ? '+' : '') + Number(ro.leader_ret20).toFixed(1) + '%'}</span></div>
      <div class="rt-stages">${st}</div>
      <p class="p2-cap">阶段 = 领涨行业连续在位天数。右下的数 = 该阶段之后 60 日「行业轮动（1 − 行业收益排名秩相关）」的历史均值，越大 = 排名越容易洗牌。</p>
      <dl class="p2-facts">
        <div><dt>当前数据</dt><dd>${esc(ro.headline || '')}</dd></div>
        <div><dt>计算日期</dt><dd>${esc(ro.calc_date || '—')}</dd></div>
        <div><dt>历史统计依据</dt><dd>${esc(ro.basis_text || '')}</dd></div>
        <div><dt>适用范围</dt><dd>${esc(ro.scope || '')}</dd></div>
        <div><dt>不能说明什么</dt><dd>${esc(ro.cannot || '')}</dd></div>
      </dl>
      <p class="p2-caveat">${esc(ro.caveat || '')}</p>
      <div class="guide-row">${G('leader_duration', { value: ro.duration + ' 天', state: ro.stage_name, label: '领涨持续天数' })}</div>
    </article>`;
  } else {
    rh = `<article class="p2-card"><div class="p2-head"><span class="eyebrow">INDUSTRY ROTATION WATCH</span></div>
      <h3 class="p2-title">行业轮动观察</h3><div class="warn">${esc(ro.reason || '数据不足，暂不显示')}</div></article>`;
  }

  el.innerHTML = `<div class="section-head">
      <span class="section-num" aria-hidden="true">04</span>
      <div class="head-copy"><p class="eyebrow">VOLATILITY ENVIRONMENT · ROTATION WATCH</p><h2 id="p2Title">波动环境 · 行业轮动观察</h2></div>
      <span class="hint">P2 研究产品化 · 只描述，不预测涨跌</span>
    </div>
    <div class="p2-grid">${vh}${rh}</div>`;
}

/* ---------------- 首屏市场温度卡 ---------------- */
function renderPulse(j, clock) {
  const b = j.breadth || {};
  const total = (Number(b.up) || 0) + (Number(b.down) || 0) + (Number(b.flat) || 0) || 1;
  const setText = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
  const setW = (id, v) => { const e = document.getElementById(id); if (e) e.style.width = (Math.max(0, Number(v) || 0) / total * 100).toFixed(2) + '%'; };
  const med = document.getElementById('heroMedian');
  if (med) { med.textContent = spct(b.median_pct); med.className = 'pulse-number ' + cls(b.median_pct); }
  setText('heroDate', j.asof || '—');
  setText('heroClock', clock);
  setText('heroStocks', b.n != null ? Number(b.n).toLocaleString('en-US') : '—');
  setText('heroUp', b.up != null ? b.up : '—');
  setText('heroFlat', b.flat != null ? b.flat : '—');
  setText('heroDown', b.down != null ? b.down : '—');
  setText('heroLimitUp', b.limit_up != null ? b.limit_up : '—');
  setText('heroLimitDown', b.limit_down != null ? b.limit_down : '—');
  setText('heroAmount', amt(b.amount_yi));
  setW('heroBarUp', b.up);
  setW('heroBarFlat', b.flat);
  setW('heroBarDown', b.down);
}

/* ---------------- 汇总渲染 ---------------- */
function renderDataQuality(q) {
  const el = document.getElementById('dataQuality');
  if (!el) return;
  if (!q || !q.modules) { el.hidden = true; return; }
  el.hidden = false;
  const order = ['indexes', 'stocks', 'etf'];
  const items = order.map(k => q.modules[k]).filter(Boolean).map(m => {
    const bits = [m.detail || ''];
    if (m.data_date) bits.push('数据日 ' + m.data_date);
    if (m.fetched_at) bits.push('抓取 ' + m.fetched_at);
    const tip = bits.filter(Boolean).join(' · ');
    return `<span class="dq-item dq-status-${esc(m.status)}" title="${esc(tip)}"><i></i>${esc(m.name)} <b>${esc(m.label)}</b><small>${esc(m.detail || '')}</small></span>`;
  }).join('');
  el.className = 'panel dq-panel reveal' + (q.overall === 'delayed' ? ' is-delayed' :
    (q.overall && q.overall !== 'normal' ? ' is-warn' : ''));
  el.innerHTML = `<div class="dq-in">
    <div class="dq-head">
      <span class="eyebrow">DATA QUALITY</span>
      <span class="dq-overall dq-status-${esc(q.overall)}"><i></i>数据状态 · ${esc(q.overall_label || q.overall || '—')}</span>
      <span class="dq-check">${esc(q.checked_at || '')}</span>
    </div>
    <div class="dq-list">${items}</div>
  </div>`;
}

function _regimeTone(s) {
  const t = String(s || '');
  if (/扩张|扩散|偏强|净申购|集中/.test(t)) return 'pos';
  if (/收缩|偏弱|净赎回|普跌|偏低/.test(t)) return 'neg';
  if (/偏高|中性/.test(t)) return 'warn';
  return 'neu';
}

const G = (k, o) => (window.AtlasGuide ? AtlasGuide.pop(k, o) : '');

/* ---------------- 今日市场解读（后端规则化 insight；事实 / 推断 / 不确定） ---------------- */
function renderInsight(ins) {
  const el = document.getElementById('insightPanel');
  if (!el) return;
  el.hidden = false;
  if (!ins || !ins.ok) {
    el.innerHTML = `<div class="section-head"><span class="section-num" aria-hidden="true">00</span>
        <div class="head-copy"><p class="eyebrow">TODAY'S READ</p><h2 id="insightTitle">今日市场解读</h2></div>
        <span class="hint">规则化生成 · 不是预测</span></div>
      <div class="warn">${esc((ins && ins.reason) || '数据不足，今天不生成解读。')}</div>`;
    return;
  }
  const tone = ins.tone === 'strong' ? 'is-strong' : (ins.tone === 'weak' ? 'is-weak' : 'is-mixed');
  const facts = (ins.facts || []).map(f => `<div><dt>${esc(f.label)}</dt><dd>${esc(f.value)}</dd></div>`).join('');
  const infs = (ins.inferences || []).map(x => `<li><b>${esc(x.title || '')}</b>${esc(x.text || '')}${x.basis ? `<small>依据：${esc(x.basis)}</small>` : ''}</li>`).join('');
  const uncs = (ins.uncertainty || []).map(x => `<li>${esc(x)}</li>`).join('');
  el.innerHTML = `<div class="section-head">
      <span class="section-num" aria-hidden="true">00</span>
      <div class="head-copy"><p class="eyebrow">TODAY'S READ</p><h2 id="insightTitle">今日市场解读</h2></div>
      <span class="hint">规则化生成 · 不是预测</span>
    </div>
    <div class="insight-head ${tone}">
      <p class="insight-kicker">${esc(ins.label || '—')} · 一句话</p>
      <h3>${esc(ins.headline || '')}</h3>
      <p class="insight-sum">${esc(ins.summary || '')}</p>
    </div>
    <div class="insight-grid">
      <div class="insight-block insight-facts">
        <h4><span class="tier-no">1</span>原始事实</h4>
        <p class="insight-tip">直接从当日行情快照取数，没做加工。</p>
        <dl class="insight-fact-list">${facts}</dl>
      </div>
      <div class="insight-block insight-infer">
        <h4><span class="tier-no">2</span>分析推断（规则）</h4>
        <p class="insight-tip">按固定阈值 / 简单比较算出来，阈值都写在句子里。</p>
        <ul>${infs}</ul>
      </div>
      <div class="insight-block insight-unc">
        <h4><span class="tier-no">3</span>不确定 / 不能推出</h4>
        <ul>${uncs}</ul>
      </div>
    </div>`;
}

function renderRegime(r, ro) {
  const el = document.getElementById('regimePanel');
  if (!el) return;
  if (!r || !r.ok) { el.hidden = true; return; }
  el.hidden = false;
  const b = r.breadth || {}, v = r.volatility || {}, ind = r.industry || {}, e = r.etf || {};
  const p1 = (x, nd = 1) => x == null ? '—' : `${Number(x).toFixed(nd)}%`;
  const sgnPct = x => x == null ? '—' : `${Number(x) > 0 ? '+' : ''}${Number(x).toFixed(1)}%`;
  const badge = s => `<span class="rc-state ${_regimeTone(s)}">${esc(s || '—')}</span>`;
  const deltaN = x => x == null ? '—' : `${Number(x) > 0 ? '+' : ''}${Number(x).toFixed(0)}`;

  const top = (ind.top || []);
  const useRo = !!(ro && ro.ok);
  const leader = useRo
    ? { name: ro.leader, ret20: ro.leader_ret20,
        rel20: (ro.leader_ret20 != null && ind.market_ret20 != null) ? +(ro.leader_ret20 - ind.market_ret20).toFixed(2) : null }
    : (top[0] || null);
  const leaderDur = useRo ? ro.duration : ind.leader_duration;
  const topHtml = top.slice(0, 3).map(x =>
    `<span><b>${esc(x.name)}</b><i>${sgnPct(x.ret20)}</i></span>`).join('');
  const bottom = (ind.bottom || []).slice(0, 2).map(x =>
    `<span><b>${esc(x.name)}</b><i>${sgnPct(x.ret20)}</i></span>`).join('');

  const breadthCard = `<article class="regime-card">
    <div class="rc-top"><span class="rc-kicker">01 / BREADTH</span>${badge(b.state)}</div>
    <h3>市场广度</h3>
    <div class="rc-big">${p1(b.up_ratio)}<small>上涨股票占比</small></div>
    <p class="rc-sub">涨跌中位数 ${sgnPct(b.median_pct)} · 5日上涨 ${p1(b.up5_ratio)} · 20日 ${p1(b.up20_ratio)}</p>
    <dl class="rc-facts">
      <div><dt>60日新高 / 新低</dt><dd>${b.new_high_60 ?? '—'} / ${b.new_low_60 ?? '—'} <em>${deltaN(b.new_high_delta)} / ${deltaN(b.new_low_delta)}</em></dd></div>
      <div><dt>涨停 / 跌停</dt><dd>${b.limit_up ?? '—'} / ${b.limit_down ?? '—'} <em>${deltaN(b.limit_up_delta)} / ${deltaN(b.limit_down_delta)}</em></dd></div>
    </dl>
  </article>`;

  const volCard = `<article class="regime-card">
    <div class="rc-top"><span class="rc-kicker">02 / VOLATILITY</span>${badge(v.state)}</div>
    <h3>市场波动</h3>
    <div class="rc-big">${p1(v.vol20_pct)}<small>20日年化波动</small></div>
    <p class="rc-sub">60日 ${p1(v.vol60_pct)} · 近5年分位 ${p1(v.vol20_percentile, 1)} · ${esc(v.vol_trend || '—')}</p>
    <dl class="rc-facts">
      <div><dt>20日波动 5日变化</dt><dd>${v.vol20_delta5_pt == null ? '—' : `${Number(v.vol20_delta5_pt) > 0 ? '+' : ''}${Number(v.vol20_delta5_pt).toFixed(2)}pt`}</dd></div>
      <div><dt>等权指数 5年最大回撤</dt><dd>${p1(v.mdd_5y_pct)} <em>当前 ${p1(v.current_dd_pct)}</em></dd></div>
    </dl>
  </article>`;

  const industryCard = `<article class="regime-card">
    <div class="rc-top"><span class="rc-kicker">03 / STRUCTURE</span>${badge(ind.state)}</div>
    <h3>行业结构</h3>
    <div class="rc-big is-text">${leader ? esc(leader.name) : '—'}<small>${leader ? `20日 ${sgnPct(leader.ret20)}` : '行业'}</small></div>
    <p class="rc-sub">${leader ? `相对大盘 ${sgnPct(leader.rel20)} · 领涨持续 ${leaderDur ?? '—'} 天` : '—'}</p>
    <dl class="rc-facts">
      <div><dt>正收益行业</dt><dd>${ind.positive_n ?? '—'} / ${ind.n ?? '—'}</dd></div>
      <div><dt>前3行业占正收益</dt><dd>${ind.top3_share_pct == null ? '—' : p1(ind.top3_share_pct)} <em>${ind.top3_share_change_pt == null ? '' : `${ind.top3_share_change_pt > 0 ? '+' : ''}${Number(ind.top3_share_change_pt).toFixed(1)}pt`}</em></dd></div>
    </dl>
    <div class="rc-mini"><span class="rc-mini-label">TOP3</span>${topHtml}</div>
    ${bottom ? `<div class="rc-mini rc-mini-bottom"><span class="rc-mini-label">BOTTOM</span>${bottom}</div>` : ''}
  </article>`;

  const etfCard = `<article class="regime-card">
    <div class="rc-top"><span class="rc-kicker">04 / ETF FLOW</span>${badge(e.state)}</div>
    <h3>ETF 资金</h3>
    ${e.available ? `
      <div class="rc-big ${Number(e.last5_money_yi) > 0 ? 'up' : Number(e.last5_money_yi) < 0 ? 'down' : ''}">${e.last5_money_yi == null ? '—' : sgn(e.last5_money_yi, 1)}<small>亿元 / 近5日</small></div>
      <p class="rc-sub">最新 ${sgn(e.today_money_yi, 1)} 亿元 · 连续 ${e.streak_days ?? '—'} 天${esc(e.streak_dir || '')} · 数据 ${esc(e.date || '—')}${e.data_status === 'delayed' ? '（延迟）' : ''}</p>
      <dl class="rc-facts">
        <div><dt>净申购最大</dt><dd>${esc(e.top_inflow ? e.top_inflow.name : '—')} <em>${e.top_inflow ? sgn(e.top_inflow.money_yi, 1) : '—'} 亿</em></dd></div>
        <div><dt>净赎回最大</dt><dd>${esc(e.top_outflow ? e.top_outflow.name : '—')} <em>${e.top_outflow ? sgn(e.top_outflow.money_yi, 1) : '—'} 亿</em></dd></div>
        <div><dt>宽基差异</dt><dd>${e.group_spread_yi == null ? '—' : `${Number(e.group_spread_yi).toFixed(1)} 亿元`}</dd></div>
      </dl>` : `<div class="rc-big">—</div><p class="rc-sub">${esc(e.reason || 'ETF 数据暂不足')}</p>`}
  </article>`;

  el.innerHTML = `
    <div class="section-head regime-head">
      <span class="section-num" aria-hidden="true">03</span>
      <div class="head-copy"><p class="eyebrow">MARKET REGIME ANALYSIS</p><h2 id="regimeTitle">市场状态</h2></div>
      <span class="hint">四维状态 · 基于 ${esc(r.panel_date || r.asof || '—')} 收盘</span>
    </div>
    <div class="regime-summary"><span>当前读数</span><b>${esc(r.summary || '—')}</b></div>
    <div class="regime-grid">${breadthCard}${volCard}${industryCard}${etfCard}</div>
    <div class="guide-row">
      ${G('market_breadth', { value: p1(b.up_ratio), state: b.state, label: '市场广度' })}
      ${G('vol20', { value: p1(v.vol20_pct), state: v.state, label: '市场波动' })}
      ${G('industry_strength', { value: `${ind.positive_n ?? '—'}/${ind.n ?? '—'} 个行业上涨`, state: ind.state, label: '行业结构' })}
      ${G('etf_net', { value: (e.last5_money_yi == null ? '—' : sgn(e.last5_money_yi, 1) + ' 亿（近5日）'), state: e.state, label: 'ETF 资金' })}
    </div>
    <p class="regime-note">历史宽度 / 波动 / 行业收益由 A 股日线面板（约 5,149 只）推算；ETF 用最新已公布份额。只描述当下状态，不预测方向。</p>
    <div class="pro-only regime-pro">
      <b>PRO / 口径与历史验证</b>
      <ul>
        <li>四维 24 个口径 × 5/20/60 日 × 4 类目标 = 288 个检验，BH-FDR 校正、块状 Bootstrap 后，只有 4 条通过全部样本外检验。</li>
        <li>通过：<code>v_vol20 → 未来已实现波动（5日 / 20日）</code>、<code>v_vol_pct → 20日未来波动</code>、<code>i_leader_dur → 60日行业轮动</code>。</li>
        <li>未通过：广度（含改善）、行业集中度、ETF 资金 → 对未来收益 / 回撤没有稳定预测力。</li>
        <li>口径与样本：2019-01-02~2026-12-30（1,940 交易日，5,149 只）；训练 / 测试按时间切分；详见 docs/regime-validation.md。</li>
      </ul>
    </div>`;
}

function render(j) {
  LAST_TODAY = j;
  const clock = (j.asof_time || '') <= '15:00:00' ? '盘中' : '收盘';
  $('#asof').textContent = `${j.asof} 周${wd(j.asof)} · ${clock} ${j.asof_time || ''}`;
  $('#built').textContent = `数据生成 ${j.built_at}`;
  renderInsight(j.insight);
  renderDataQuality(j.data_quality);
  renderRegime(j.regime, j.rotation_obs);
  renderP2(j);
  renderGlance(j);
  setDepthTab(depthTab);
  renderContinue();
  renderPulse(j, clock);
  renderIndexes(j.indexes || []);
  renderBreadth(j.breadth);
  renderSectors(j.sectors || []);
  renderNational(j.national);
  if (window.AtlasWatch) AtlasWatch.syncAdd(document);
}

/* ---------------- 复制今日摘要 ---------------- */
function summaryText(j) {
  const b = j.breadth || {};
  const idx = (j.indexes || []).find(x => x.code === 'sh000001') || (j.indexes || [])[0] || {};
  const secs = (j.sectors || []).slice().sort((a, c) => (c.pct || 0) - (a.pct || 0));
  const top = secs[0], bot = secs[secs.length - 1];
  const t = (j.national && j.national.totals) || {};
  const clock = (j.asof_time || '') <= '15:00:00' ? '盘中' : '收盘';
  return [
    `A股图鉴 · A股·今日｜${j.asof} 周${wd(j.asof)} ${clock}`,
    `上证指数 ${fx(idx.price)} ${spct(idx.pct)}｜涨 ${b.up ?? '—'} / 平 ${b.flat ?? '—'} / 跌 ${b.down ?? '—'}｜涨跌中位数 ${spct(b.median_pct)}`,
    `涨停 ${b.limit_up ?? '—'} / 跌停 ${b.limit_down ?? '—'}｜全部 A 股成交 ${amt(b.amount_yi)}`,
    top && bot ? `行业：领涨 ${top.name} ${spct(top.pct)}；领跌 ${bot.name} ${spct(bot.pct)}` : '',
    `国家队核心池 ETF：份额 ${fx(t.shares_yi, 0)} 亿份，日变动 ${sgn(t.delta_yi, 1)} 亿份（${spct(t.delta_pct)}），估算净申购 ${sgn(t.money_yi, 1)} 亿元`,
    `数据生成 ${j.built_at || '—'}｜仅供研究参考`
  ].filter(Boolean).join('\n');
}

async function copySummary(btn) {
  if (!LAST_TODAY) { toast('数据还在加载中'); return; }
  const text = summaryText(LAST_TODAY);
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      ok = true;
    }
  } catch (e) {}
  if (!ok) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    try { ok = document.execCommand('copy'); } catch (e) {}
    ta.remove();
  }
  if (btn) {
    btn.textContent = ok ? '已复制 ✓' : '复制失败';
    setTimeout(() => { if (btn.isConnected) btn.textContent = '复制摘要'; }, 1600);
  }
  toast(ok ? '今日市场摘要已复制' : '复制失败，请检查浏览器剪贴板权限');
}

/* ---------------- 轮询 / 刷新 ---------------- */
let polling = false;

function setLoading(msg) {
  const t = document.getElementById('loadingText');
  if (t) t.textContent = msg;
  else { const l = document.getElementById('loading'); if (l) l.textContent = msg; }
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    for (;;) {
      const j = await fetch('/api/today', { cache: 'no-store' }).then(r => r.json());
      if (j.ok) {
        $('#loading').hidden = true;
        $('#content').hidden = false;
        render(j);
        if (j.building || j.stale) { await sleep(1500); continue; }
      } else {
        $('#loading').hidden = false;
        setLoading(j.error
          ? ('出错：' + j.error + '，自动重试中…')
          : '正在抓取今日数据…（首次约 15 秒）');
        await sleep(2000);
        continue;
      }
      break;
    }
  } catch (e) {
    await sleep(3000);
    polling = false;
    poll();
    return;
  }
  await loadShareHistory();
  polling = false;
}

$('#copySummary').addEventListener('click', () => copySummary($('#copySummary')));

$('#refresh').addEventListener('click', async () => {
  const b = $('#refresh');
  b.disabled = true; b.textContent = '刷新中…';
  try { await fetch('/api/refresh', { method: 'POST' }); } catch (e) {}
  for (let i = 0; i < 80; i++) {
    await sleep(1500);
    try {
      const j = await fetch('/api/today', { cache: 'no-store' }).then(r => r.json());
      if (j.ok && !j.building && !j.stale) { render(j); break; }
    } catch (e) {}
  }
  await loadShareHistory();
  b.disabled = false; b.textContent = '刷新数据';
});

/* 05 周期 / 标的切换 / 缩放 */
['shSeg'].forEach(id => {
  const g = document.getElementById(id);
  if (g) g.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]');
    if (b) setSharePeriod(b.dataset.v);
  });
});
['shSel'].forEach(id => {
  const s = document.getElementById(id);
  if (s) s.addEventListener('change', e => setShareSeries(e.target.value));
});
document.querySelectorAll('[data-zoom-ctl]').forEach(ctl => {
  ctl.addEventListener('click', e => {
    const b = e.target.closest('button[data-zoom]');
    if (!b || b.disabled) return;
    if (b.dataset.zoom === 'reset') resetShareZoom();
    else zoomShare(b.dataset.zoom === 'in' ? 0.8 : 1.25, 0.5);
  });
});
window.addEventListener('pointermove', ev => {
  if (!sharePan) return;
  const p = sharePan;
  const shift = p.plotPx > 0 ? -(ev.clientX - p.x0) / p.plotPx * p.span : 0;
  const a = Math.max(0, Math.min(1 - p.span, p.a0 + shift));
  if (Math.abs(a - shareZoom.a) > 1e-5) {
    p.moved = true;
    shareZoom = { a: a, b: a + p.span };
    if (!sharePanRaf) sharePanRaf = requestAnimationFrame(() => { sharePanRaf = 0; drawShareChart(); });
  }
});
function endSharePan() {
  if (!sharePan) return;
  const moved = sharePan.moved;
  sharePan = null;
  document.body.classList.remove('is-share-panning');
  if (sharePanRaf) { cancelAnimationFrame(sharePanRaf); sharePanRaf = 0; }
  if (moved) drawShareChart();
}
window.addEventListener('pointerup', endSharePan);
window.addEventListener('pointercancel', endSharePan);

/* 03 行业筛选 / 排序 */
$('#secQ').addEventListener('input', paintSectors);
$('#sectors').addEventListener('click', e => {
  if (e.target.closest('[data-wadd]')) return;
  const row = e.target.closest('.secrow[data-sec]');
  if (row) toggleSector(row.getAttribute('data-sec'));
});
$('#sectors').addEventListener('keydown', e => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  const row = e.target.closest ? e.target.closest('.secrow[data-sec]') : null;
  if (!row) return;
  e.preventDefault();
  toggleSector(row.getAttribute('data-sec'));
});
/* P4 · 全页 ☆ 加关注（涨跌榜 / 行业快照） */
if (window.AtlasWatch) AtlasWatch.bindAdd(document, { toast: msg => toast(msg) });
$('#secSort').addEventListener('click', e => {
  const b = e.target.closest('button[data-sort]');
  if (!b) return;
  secSort = b.dataset.sort;
  [...$('#secSort').children].forEach(x => {
    x.classList.toggle('on', x === b);
    x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
  });
  paintSectors();
});

/* 键盘：/ 聚焦行业筛选 */
document.addEventListener('keydown', e => {
  const tag = (e.target && e.target.tagName ? e.target.tagName : '').toLowerCase();
  const typing = ['input', 'textarea', 'select'].indexOf(tag) >= 0 || (e.target && e.target.isContentEditable);
  if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    const q = $('#secQ'); if (q) { q.focus(); q.select(); }
  }
  if (e.key === 'Escape' && document.activeElement === $('#secQ')) $('#secQ').blur();
});

renderContinue();
poll();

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


/* ============================================================
   P7 · 市场风格估值（申万大盘/中盘/小盘/新股 的 PE 历史）
   数据：/api/style_pe ← today/style_pe.py（申万宏源研究 指数分析日报 字段 pe）
   四条线同一个字段、同一天；纵轴对数刻度；缺失就是空缺（不补 0）
   ============================================================ */
const SP = { data: null, range: '5y', hidden: {}, err: '', hover: -1 };
const SP_COLOR = { '801811': 'var(--accent)', '801812': 'var(--seal)', '801813': 'var(--gold)', '801863': 'var(--violet)' };
const SP_RANGE_CN = { '1y': '近 1 年', '3y': '近 3 年', '5y': '近 5 年', 'all': '全部历史' };
function spPad(n) { return n < 10 ? '0' + n : '' + n; }
function spCut(last, days) {
  const d = new Date(+last.slice(0, 4), +last.slice(5, 7) - 1, +last.slice(8, 10));
  d.setDate(d.getDate() - days);
  return d.getFullYear() + '-' + spPad(d.getMonth() + 1) + '-' + spPad(d.getDate());
}
function spSlice(dates) {
  const days = { '1y': 365, '3y': 1095, '5y': 1826, 'all': 0 }[SP.range] || 0;
  if (!days || !dates.length) return { a: 0, b: dates.length };
  const cut = spCut(dates[dates.length - 1], days);
  let a = 0; while (a < dates.length && dates[a] < cut) a++;
  return { a: a, b: dates.length };
}
function spFmt(v) { return v == null ? '—' : (Math.round(v * 100) / 100).toFixed(2); }

function loadStylePe() {
  fetch('/api/style_pe', { cache: 'no-store' })
    .then(r => r.json())
    .then(j => { SP.data = j; renderStylePe(); })
    .catch(() => { SP.err = '1'; const c = $('#stylePeCards'); if (c) c.innerHTML = '<div class="warn">风格估值接口暂时不可用</div>'; });
}

function renderStylePe() {
  const j = SP.data;
  const cards = $('#stylePeCards'), lg = $('#stylePeLegend'), ch = $('#stylePeChart');
  if (!j || !j.ok) {
    if (cards) cards.innerHTML = '<div class="warn">' + esc((j && j.error) || '风格估值数据暂缺') + '</div>';
    if (lg) lg.innerHTML = ''; if (ch) ch.innerHTML = '';
    return;
  }
  const dates = j.dates, S = j.series, meta = j.indices, st = (j.stats || {})[SP.range] || {};
  const win = spSlice(dates), ds = dates.slice(win.a, win.b);
  const rc = SP_RANGE_CN[SP.range] || '';
  // ---- 图表上方的四张卡
  cards.innerHTML = meta.map((m, i) => {
    const s = st[m.code] || {};
    const col = SP_COLOR[m.code];
    return '<div class="sp-card' + (SP.hidden[m.code] ? ' off' : '') + '" data-code="' + esc(m.code) + '">'
      + '<div class="sp-ct"><i class="sp-dot" style="background:' + col + '"></i><b>申万' + esc(m.name.replace(/^申万/, '')) + '</b><small>' + esc(m.code) + ' · ' + esc(m.short) + '</small></div>'
      + '<div class="sp-cv">' + spFmt(s.latest) + '<small>倍</small><span class="sp-cl">当前 PE</span></div>'
      + '<div class="sp-cr"><span>' + esc(rc) + '分位</span><b>' + (s.pctl == null ? '—' : s.pctl.toFixed(1) + '%') + '</b></div>'
      + '<div class="sp-cr"><span>区间最高 / 最低</span><b>' + spFmt(s.high) + ' / ' + spFmt(s.low) + '</b></div>'
      + '<div class="sp-cr"><span>数据日期</span><b>' + esc(s.date || '—') + '</b></div>'
      + '</div>';
  }).join('');
  // ---- 图例（点一下隐藏/显示）
  lg.innerHTML = meta.map(m => {
    const on = !SP.hidden[m.code];
    return '<button type="button" class="sp-lg' + (on ? '' : ' off') + '" data-spcode="' + esc(m.code) + '" aria-pressed="' + on + '" title="点一下' + (on ? '隐藏' : '显示') + '这条线">'
      + '<i class="sp-dot" style="background:' + SP_COLOR[m.code] + '"></i>' + esc(m.short) + ' <small>' + esc(m.code) + '</small></button>';
  }).join('');
  // ---- 折线图（对数纵轴）
  const vis = meta.filter(m => !SP.hidden[m.code]);
  let vmin = Infinity, vmax = -Infinity;
  vis.forEach(m => { const s = S[m.code]; for (let i = win.a; i < win.b; i++) { const v = s[i]; if (v != null && v > 0) { if (v < vmin) vmin = v; if (v > vmax) vmax = v; } } });
  if (!isFinite(vmin)) { ch.innerHTML = '<div class="warn">这个时间范围内没有可画的数据。</div>'; return; }
  const W = 1280, H = 440, PL = 56, PR = 18, PT = 14, PB = 30;
  const lo = Math.log10(vmin * 0.94), hi = Math.log10(vmax * 1.06);
  const n = ds.length;
  const X = k => PL + (k + 0.5) / n * (W - PL - PR);
  const Y = v => PT + (1 - (Math.log10(v) - lo) / (hi - lo)) * (H - PT - PB);
  let s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="申万大盘、中盘、小盘、新股风格指数历史市盈率折线图（对数纵轴）">';
  [3, 5, 8, 10, 15, 20, 30, 50, 75, 100, 150, 200, 300, 500, 800, 1200].forEach(tk => {
    const ly = Math.log10(tk);
    if (ly < lo || ly > hi) return;
    const y = Y(tk).toFixed(1);
    s += '<line x1="' + PL + '" x2="' + (W - PR) + '" y1="' + y + '" y2="' + y + '" stroke="rgba(var(--ink-rgb), .08)"/>'
      + '<text x="' + (PL - 7) + '" y="' + (+y + 4) + '" text-anchor="end" font-size="10.5" fill="var(--muted)">' + tk + '</text>';
  });
  s += '<text x="' + (PL - 44) + '" y="' + (PT + 10) + '" font-size="10" fill="var(--faint)">PE(倍)·对数</text>';
  const nx = Math.min(6, Math.max(2, n - 1));
  for (let q = 0; q <= nx; q++) {
    const k = Math.round((n - 1) * q / nx), d = ds[k], x = X(k).toFixed(1);
    const lbl = SP.range === '1y' ? d.slice(2, 7) : d.slice(0, 7);
    s += '<line x1="' + x + '" x2="' + x + '" y1="' + PT + '" y2="' + (H - PB) + '" stroke="rgba(var(--ink-rgb), .05)"/>'
      + '<text x="' + x + '" y="' + (H - 9) + '" font-size="10" fill="var(--muted)" text-anchor="' + (q === 0 ? 'start' : q === nx ? 'end' : 'middle') + '">' + esc(lbl) + '</text>';
  }
  vis.forEach(m => {
    const arr = S[m.code]; let d = '', on = false, lastK = -1;
    for (let k = 0; k < n; k++) {
      const v = arr[win.a + k];
      if (v == null || !(v > 0)) { on = false; continue; }
      d += (on ? ' L ' : 'M ') + X(k).toFixed(1) + ' ' + Y(v).toFixed(1); on = true; lastK = k;
    }
    if (d) s += '<path d="' + d + '" fill="none" stroke="' + SP_COLOR[m.code] + '" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" opacity=".92"/>';
    if (lastK >= 0) s += '<circle cx="' + X(lastK).toFixed(1) + '" cy="' + Y(arr[win.a + lastK]).toFixed(1) + '" r="3" fill="' + SP_COLOR[m.code] + '"/>';
  });
  s += '<line id="spCross" x1="0" x2="0" y1="' + PT + '" y2="' + (H - PB) + '" stroke="var(--text)" stroke-dasharray="3 3" opacity="0"/>';
  s += '<rect id="spHit" x="' + PL + '" y="' + PT + '" width="' + (W - PL - PR) + '" height="' + (H - PT - PB) + '" fill="transparent"/>';
  s += '</svg>';
  ch.innerHTML = s;
  const svg = ch.querySelector('svg'), hit = ch.querySelector('#spHit'), cross = ch.querySelector('#spCross'), read = $('#stylePeRead');
  const hint = '把鼠标放到图上：看那一天的四个 PE';
  function show(k) {
    SP.hover = k;
    const d = ds[k];
    if (cross) { cross.setAttribute('x1', X(k).toFixed(1)); cross.setAttribute('x2', X(k).toFixed(1)); cross.setAttribute('opacity', '.5'); }
    if (read) read.innerHTML = '<b>' + esc(d) + '</b>' + meta.map(m => '<span class="' + (SP.hidden[m.code] ? 'off' : '') + '"><i class="sp-dot" style="background:' + SP_COLOR[m.code] + '"></i>' + esc(m.short) + ' <b>' + spFmt(S[m.code][win.a + k]) + '</b></span>').join('');
  }
  function hide() { if (cross) cross.setAttribute('opacity', '0'); if (read) read.textContent = hint; }
  if (hit) {
    hit.addEventListener('pointermove', ev => {
      const r = svg.getBoundingClientRect();
      const x = (ev.clientX - r.left) / r.width * W;
      let k = Math.floor((x - PL) / (W - PL - PR) * n); k = Math.max(0, Math.min(n - 1, k));
      show(k);
    });
    hit.addEventListener('pointerleave', hide);
    hit.addEventListener('pointerdown', ev => {
      const r = svg.getBoundingClientRect(); const x = (ev.clientX - r.left) / r.width * W;
      let k = Math.floor((x - PL) / (W - PL - PR) * n); k = Math.max(0, Math.min(n - 1, k)); show(k);
    });
  }
  if (read) read.textContent = hint;
}

(function bindStylePe() {
  const rg = $('#stylePeRange');
  if (!rg) return;
  rg.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    SP.range = b.getAttribute('data-v');
    Array.prototype.forEach.call(rg.children, x => { const on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    renderStylePe();
  });
  const lg = $('#stylePeLegend');
  if (lg) lg.addEventListener('click', e => {
    const b = e.target.closest('[data-spcode]'); if (!b) return;
    const c = b.getAttribute('data-spcode');
    SP.hidden[c] = !SP.hidden[c];
    renderStylePe();
  });
  const cards = $('#stylePeCards');
  if (cards) cards.addEventListener('click', e => {
    const c = e.target.closest('.sp-card'); if (!c) return;
    const code = c.getAttribute('data-code');
    SP.hidden[code] = !SP.hidden[code];
    renderStylePe();
  });
})();

if (document.getElementById('stylePePanel')) loadStylePe();
