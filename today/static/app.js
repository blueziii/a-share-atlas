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

const C = {
  grid: 'rgba(238,233,220,.075)',
  gridStrong: 'rgba(238,233,220,.14)',
  axis: 'rgba(238,233,220,.46)',
  axisFaint: 'rgba(238,233,220,.30)',
  share: '#c4abff',
  idx: '#e6c989',
  net: '#d7f26b',
  netNeg: '#6f7c74',
  cross: '#d7f26b'
};

let SECTORS = [];
let secSort = 'pct';
let etfTab = 'core';
const etfSort = { core: '', movers: '', watch: '' };
let LAST_TODAY = null, TOAST_TIMER = null;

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
  const n = (b.up || 0) + (b.down || 0) + (b.flat || 0) || 1;
  const w = v => (v / n * 100).toFixed(2) + '%';
  const dist = b.dist || [];
  const mx = Math.max(...dist.map(d => d.n), 1);
  $('#breadthHint').textContent = `全市场 ${b.n} 只 A 股 · 涨跌家数 / 涨跌停 / 分布`;
  $('#breadth').innerHTML = `
    <div class="bbar" role="img" aria-label="全市场上涨 ${b.up} 家、平 ${b.flat} 家、下跌 ${b.down} 家">
      <div class="bup" style="width:${w(b.up)}">上涨 ${b.up}</div>
      <div class="bflat" style="width:${w(b.flat)}">平 ${b.flat}</div>
      <div class="bdown" style="width:${w(b.down)}">下跌 ${b.down}</div>
    </div>
    <div class="bstats">
      <div><span class="k">涨停</span><span class="v up">${b.limit_up}</span></div>
      <div><span class="k">跌停</span><span class="v down">${b.limit_down}</span></div>
      <div><span class="k">涨跌中位数</span><span class="v ${cls(b.median_pct)}">${spct(b.median_pct)}</span></div>
      <div><span class="k">全部 A 股成交</span><span class="v">${amt(b.amount_yi)}</span></div>
      <div><span class="k">股票数</span><span class="v">${b.n}</span></div>
    </div>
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
    ${ranksHtml(b)}`;
}

/* ---------------- 涨跌幅榜（点名字 → 形态对比） ---------------- */
function rankRow(r, i) {
  const inner = `<span class="rkidx">${String((i || 0) + 1).padStart(2, '0')}</span>`
    + `<span class="rkn">${esc(r.name)}</span><span class="rkc">${esc(r.code)}</span>`
    + `<span class="rkp ${cls(r.pct)}">${spct(r.pct)}</span>`
    + `<span class="rka">${amt(r.amount_yi)}</span>`;
  if (r.sym) {
    return `<a class="rk" href="/compare/?code=${r.sym}&period=w" target="_blank"`
      + ` title="去「形态对比」看 ${esc(r.name)} 的历史相似行情">${inner}</a>`;
  }
  return `<span class="rk">${inner}</span>`;
}

function ranksHtml(b) {
  if (!b.gainers || !b.gainers.length) return '';
  return `<div class="rank2">
    <div class="rankcol">
      <div class="h3">涨幅榜 · 前 10 <span class="rknote">点名字 →「形态对比」看它</span></div>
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
    <div class="secrow">
      <span class="secname" title="${esc(s.name)}">${esc(s.name)}</span>
      <span class="secbar"><i style="width:${(Math.abs(s.pct || 0) / mx * 100).toFixed(1)}%;background:${(s.pct || 0) >= 0 ? 'var(--up)' : 'var(--down)'}"></i></span>
      <span class="secpct ${cls(s.pct)}">${spct(s.pct)}</span>
      <span class="secn">${s.up}/${s.n}</span>
    </div>`).join('') + `</div>`;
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

async function loadShareHistory() {
  try { SHARE = await fetch('/api/share_history', { cache: 'no-store' }).then(r => r.json()); }
  catch (e) { SHARE = null; }
  const el = document.getElementById('shchart');
  if (!el) return;
  if (!SHARE || !SHARE.ok) {
    el.innerHTML = `<div class="warn">ETF 份额近 5 年历史还没生成（先跑 python build_share_history.py）${SHARE && SHARE.error ? '：' + esc(SHARE.error) : ''}</div>`;
    return;
  }
  const sel = document.getElementById('shSel');
  if (sel && !sel.options.length) {
    sel.innerHTML = `<option value="core">核心池合计（${SHARE.codes.length} 只）</option>` +
      SHARE.codes.map(c => `<option value="${c}">${esc(SHARE.names[c] || c)}</option>`).join('');
  }
  drawShareChart();
}

function drawShareChart() {
  const el = document.getElementById('shchart');
  if (!el || !SHARE || !SHARE.ok) return;
  const D = SHARE.periods[shPeriod];
  if (!D || !D.x.length) return;
  const n = D.x.length;
  const sv = shSeries === 'core' ? D.core : (D.etf[shSeries] || D.core);
  const iv = D.idx, nv = D.net;
  const W = 1280, H = 440, L = 62, R = 62, T = 22, MB = 336, SB = 356, SBB = 420;

  const xs = i => L + (n <= 1 ? (W - L - R) / 2 : i * (W - L - R) / (n - 1));
  const ext = arr => {
    let lo = Infinity, hi = -Infinity;
    for (const v of arr) if (v != null && isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.05 || 1;
    return [lo - pad, hi + pad];
  };
  const [s0, s1] = ext(sv), [i0, i1] = ext(iv);
  const yL = v => MB - (v - s0) / (s1 - s0) * (MB - T);
  const yR = v => MB - (v - i0) / (i1 - i0) * (MB - T);
  const nabs = Math.max(...nv.map(v => Math.abs(v)), 1);
  const mid = (SB + SBB) / 2, half = (SBB - SB) / 2;

  let g = '';
  for (let k = 0; k <= 4; k++) {
    const yy = T + (MB - T) * k / 4;
    const lv = s1 - (s1 - s0) * k / 4, rv = i1 - (i1 - i0) * k / 4;
    g += `<line x1="${L}" x2="${W - R}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" stroke="${C.grid}"/>`
      + `<text x="${L - 6}" y="${(yy + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="${C.axis}">${lv.toFixed(0)}</text>`
      + `<text x="${W - R + 6}" y="${(yy + 4).toFixed(1)}" font-size="11" fill="${C.axis}">${rv.toFixed(0)}</text>`;
  }
  g += `<text x="${L}" y="14" font-size="11" fill="${C.share}">份额（亿份）</text>`
    + `<text x="${W - R}" y="14" text-anchor="end" font-size="11" fill="${C.idx}">上证指数</text>`;

  const bw = Math.max(1.2, Math.min(7, (W - L - R) / n * 0.62));
  for (let i = 0; i < n; i++) {
    const v = nv[i], h = Math.abs(v) / nabs * half;
    if (h < 0.4) continue;
    g += `<rect x="${(xs(i) - bw / 2).toFixed(1)}" y="${(v >= 0 ? mid - h : mid).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${v >= 0 ? C.net : C.netNeg}" opacity="${v >= 0 ? 0.62 : 0.5}"/>`;
  }
  g += `<line x1="${L}" x2="${W - R}" y1="${mid}" y2="${mid}" stroke="${C.gridStrong}"/>`;

  const pathOf = (arr, yfn) => arr.map((v, i) => (i ? 'L' : 'M') + xs(i).toFixed(1) + ' ' + yfn(v).toFixed(1)).join(' ');
  g += `<path d="${pathOf(iv, yR)}" fill="none" stroke="${C.idx}" stroke-width="1.4" opacity=".9"/>`;
  g += `<path d="${pathOf(sv, yL)}" fill="none" stroke="${C.share}" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round"/>`;

  const nt = Math.min(8, n);
  for (let k = 0; k < nt; k++) {
    const i = n === 1 ? 0 : Math.round(k * (n - 1) / (nt - 1));
    const lab = shPeriod === 'm' ? D.x[i].slice(0, 7) : D.x[i].slice(2);
    g += `<text x="${xs(i).toFixed(1)}" y="${H - 5}" text-anchor="middle" font-size="11" fill="${C.axis}">${esc(lab)}</text>`;
  }
  g += `<line id="shCross" x1="0" x2="0" y1="${T}" y2="${SBB}" stroke="${C.cross}" stroke-dasharray="3 3" opacity=".55" style="display:none"/>`;

  el.innerHTML = `<div class="shtip"></div><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="ETF 份额与上证指数近 5 年走势">${g}</svg>`;

  const note = document.getElementById('shNote');
  if (note) {
    note.textContent = `${SHARE.start} ~ ${SHARE.end} · ` +
      (shPeriod === 'd' ? n + ' 个交易日' : shPeriod === 'w' ? n + ' 周' : n + ' 个月') +
      ` · 最新 ${fx(sv[n - 1], 1)} 亿份 · 上证 ${fx(iv[n - 1], 2)}`;
  }

  const sumNet = nv.reduce((acc, v) => acc + (Number(v) || 0), 0);
  const dShare = sv[n - 1] - sv[0];
  const dIdxPct = (iv[n - 1] / iv[0] - 1) * 100;
  const sum = document.getElementById('shSummary');
  if (sum) sum.innerHTML = `
    <div class="shm"><span>区间核心池净申购</span><b class="${cls(sumNet)}">${sgn(sumNet, 0)} <small>亿元</small></b></div>
    <div class="shm"><span>所选份额变化</span><b class="${cls(dShare)}">${sgn(dShare, 1)} <small>亿份</small></b></div>
    <div class="shm"><span>上证指数区间涨跌</span><b class="${cls(dIdxPct)}">${spct(dIdxPct)}</b></div>`;

  const svg = el.querySelector('svg'), cross = el.querySelector('#shCross'), tip = el.querySelector('.shtip');
  const step = (W - L - R) / (n - 1 || 1);
  svg.addEventListener('mousemove', ev => {
    const rect = svg.getBoundingClientRect();
    const px = (ev.clientX - rect.left) / rect.width * W;
    let i = Math.round((px - L) / step);
    i = Math.max(0, Math.min(n - 1, i));
    const X = xs(i).toFixed(1);
    cross.setAttribute('x1', X); cross.setAttribute('x2', X); cross.style.display = '';
    tip.style.display = 'block';
    tip.style.left = Math.max(8, Math.min(92, xs(i) / W * 100)) + '%';
    tip.innerHTML = `<b>${esc(D.x[i])}</b><br>份额 ${fx(sv[i], 1)} 亿份<br>上证指数 ${fx(iv[i], 2)}<br>估算净申购 ${sgn(nv[i], 1)} 亿元`;
  });
  svg.addEventListener('mouseleave', () => { cross.style.display = 'none'; tip.style.display = 'none'; });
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
function render(j) {
  LAST_TODAY = j;
  const clock = (j.asof_time || '') <= '15:00:00' ? '盘中' : '收盘';
  $('#asof').textContent = `${j.asof} 周${wd(j.asof)} · ${clock} ${j.asof_time || ''}`;
  $('#built').textContent = `数据生成 ${j.built_at}`;
  renderPulse(j, clock);
  renderIndexes(j.indexes || []);
  renderBreadth(j.breadth);
  renderSectors(j.sectors || []);
  renderNational(j.national);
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
  b.disabled = false; b.textContent = '刷新数据';
});

/* 05 周期 / 标的切换 */
$('#shSeg').addEventListener('click', e => {
  const b = e.target.closest('button[data-v]');
  if (!b) return;
  shPeriod = b.dataset.v;
  [...$('#shSeg').children].forEach(x => {
    x.classList.toggle('on', x === b);
    x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
  });
  drawShareChart();
});
$('#shSel').addEventListener('change', e => { shSeries = e.target.value; drawShareChart(); });

/* 03 行业筛选 / 排序 */
$('#secQ').addEventListener('input', paintSectors);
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

poll();
loadShareHistory();
