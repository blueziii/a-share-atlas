'use strict';
/* A股图鉴 · 看股 */
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
let STOCKS = [], D = null, CUR = null, SEQ = 0, SUG = [], SUG_IDX = -1;
let WATCH_QUOTES = {};
const state = { period: 'd', range: '1y' };
const RANGE_BARS = { d: { '1y': 252, '3y': 756 }, w: { '1y': 52, '3y': 156 }, m: { '1y': 12, '3y': 36 } };
const C = { up: '#ff6b52', down: '#3dd6a3', accent: '#d7f26b', grid: 'rgba(238,233,220,.075)', axis: 'rgba(238,233,220,.46)', muted: '#969b90', text: '#eee9dc', violet: '#c4abff', gold: '#e6c989' };

function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
function fnum(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : Number(x).toFixed(nd); }
function fpct(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : (Number(x) > 0 ? '+' : '') + Number(x).toFixed(nd) + '%'; }
function fvol(v) { if (v == null || !Number.isFinite(Number(v))) return '—'; v = Number(v); if (v >= 1e8) return (v / 1e8).toFixed(2) + '亿'; if (v >= 1e4) return (v / 1e4).toFixed(1) + '万'; return v.toFixed(0); }
function cls(v) { return v == null ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : ''); }
function mkName(m) { return m === 'us' ? 'US' : 'CN'; }
function dateLabel(d, period) { return period === 'm' ? String(d).slice(0, 7) : String(d).slice(2); }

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

const WATCH_KEY = 'atlas_stock_watch_v1';
function readWatch() {
  try { const a = JSON.parse(localStorage.getItem(WATCH_KEY) || '[]'); return Array.isArray(a) ? a.filter(x => x && x.code) : []; } catch (e) { return []; }
}
function writeWatch(list) {
  try { localStorage.setItem(WATCH_KEY, JSON.stringify(list.slice(0, 80))); } catch (e) {}
  renderWatch(); updateWatchBtn();
}
function isWatched(code) { return readWatch().some(x => x.code === code); }
function quoteOfD() {
  const s = (D && D.stats) || {};
  return { code: D.code, name: D.name, market: D.market, price: s.price, chg_pct: s.chg_pct, ret20: s.ret20, date: D.last_date };
}
function updateWatchBtn() {
  const b = $('#watchBtn'); if (!b) return;
  if (!D) { b.hidden = true; return; }
  b.hidden = false;
  const on = isWatched(D.code);
  b.classList.toggle('on', on);
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  b.textContent = on ? '★ 已自选' : '☆ 加自选';
  b.title = on ? '从自选移除' : '加入自选';
}
function renderWatch() {
  const box = $('#stockWatch'), cnt = $('#watchCount'); if (!box) return;
  const list = readWatch();
  if (cnt) cnt.textContent = list.length + ' 只';
  if (!list.length) {
    box.innerHTML = '<div class="watch-empty">还没有自选。打开一只股票，点名称旁的「☆ 加自选」。</div>';
    return;
  }
  box.innerHTML = list.map(x => {
    const q = WATCH_QUOTES[x.code] || {};
    const price = q.price != null ? q.price : x.price;
    const chg = q.chg_pct != null ? q.chg_pct : x.chg_pct;
    const ret20 = q.ret20 != null ? q.ret20 : x.ret20;
    const name = q.name || x.name;
    return `<div class="watch-item${D && D.code === x.code ? ' on' : ''}" data-code="${esc(x.code)}">
      <button type="button" class="watch-main" data-pick="${esc(x.code)}" title="查看 ${esc(name)}">
        <span class="watch-name">${esc(name)}<em>${esc(mkName(x.market))} · ${esc(String(x.code).replace(/^us/i, ''))}</em></span>
        <span class="watch-quote"><b>${fnum(price, 2)}</b><i class="${cls(chg)}">${fpct(chg)}</i><small>20日 <span class="${cls(ret20)}">${fpct(ret20)}</span></small></span>
      </button>
      <button type="button" class="watch-del" data-del="${esc(x.code)}" aria-label="移除 ${esc(name)}" title="移除自选">×</button>
    </div>`;
  }).join('');
}
async function refreshWatchQuotes() {
  const list = readWatch(); if (!list.length) return;
  try {
    const j = await fetch('api/quotes?codes=' + encodeURIComponent(list.map(x => x.code).join(',')), { cache: 'no-store' }).then(r => r.json());
    if (!j || !j.ok) return;
    const map = {};
    (j.quotes || []).forEach(q => { map[q.code] = q; });
    WATCH_QUOTES = map;
    let changed = false;
    const next = readWatch().map(x => {
      const q = map[x.code]; if (!q) return x;
      changed = true;
      return Object.assign({}, x, { name: q.name || x.name, price: q.price, chg_pct: q.chg_pct, ret20: q.ret20, date: q.date });
    });
    if (changed) { try { localStorage.setItem(WATCH_KEY, JSON.stringify(next)); } catch (e) {} }
    renderWatch();
  } catch (e) {}
}
function syncWatchQuote() {
  if (!D) return;
  const list = readWatch();
  const i = list.findIndex(x => x.code === D.code);
  if (i < 0) return;
  const q = quoteOfD();
  WATCH_QUOTES[D.code] = q;
  list[i] = Object.assign({}, list[i], q);
  try { localStorage.setItem(WATCH_KEY, JSON.stringify(list)); } catch (e) {}
  renderWatch();
}
function toggleWatch() {
  if (!D) return;
  let list = readWatch();
  const on = list.some(x => x.code === D.code);
  if (on) {
    list = list.filter(x => x.code !== D.code);
    delete WATCH_QUOTES[D.code];
  } else {
    const q = quoteOfD();
    WATCH_QUOTES[D.code] = q;
    list.unshift(Object.assign({ added: Date.now() }, q));
  }
  writeWatch(list);
  if (!on) refreshWatchQuotes();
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
      code: D.code, name: D.name, market: D.market, period: state.period
    }));
  } catch (e) {}
  updateWatchBtn();
}

function drawChart() {
  const box = $('#stockChart'); if (!box || !D) return;
  const cnt = state.range === 'all' ? 0 : (RANGE_BARS[state.period] && RANGE_BARS[state.period][state.range] || 0);
  const start = cnt ? Math.max(D.first, D.last - cnt + 1) : D.first;
  const idx = []; for (let i = start; i <= D.last; i++) if (D.c[i] != null && D.o[i] != null) idx.push(i);
  if (!idx.length) { box.innerHTML = '<div class="stock-empty">没有可画的 K 线</div>'; return; }
  const W = 1280, HH = 430, pad = { l: 64, r: 24, t: 22, b: 30 }, VH = 62, gap = 12;
  const bottom = HH - pad.b - VH, vtop = bottom + gap, vbottom = HH - pad.b;
  let lo = Infinity, hi = -Infinity, vmax = 1;
  idx.forEach(i => { lo = Math.min(lo, D.l[i]); hi = Math.max(hi, D.h[i]); vmax = Math.max(vmax, D.v[i] || 0); });
  const padv = (hi - lo) * 0.06 || 1; lo -= padv; hi += padv;
  const Y = v => pad.t + (1 - (v - lo) / (hi - lo)) * (bottom - pad.t);
  const vY = v => vbottom - (v / vmax) * VH;
  const step = (W - pad.l - pad.r) / idx.length;
  const X = k => pad.l + (k + 0.5) * step;
  const bw = Math.max(1, step * 0.62);
  let s = `<svg viewBox="0 0 ${W} ${HH}" role="img" aria-label="${esc(D.name)} ${esc(D.period_cn)} K 线">`;
  for (let g = 0; g <= 4; g++) {
    const v = lo + (hi - lo) * g / 4, yy = Y(v);
    s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${yy}" y2="${yy}" stroke="${C.grid}"/><text x="${pad.l - 7}" y="${yy + 4}" text-anchor="end" font-size="10.5" fill="${C.axis}">${fnum(v, 2)}</text>`;
  }
  // 横轴日期
  const ticks = Array.from(new Set([0, Math.floor((idx.length - 1) / 4), Math.floor((idx.length - 1) / 2), Math.floor(3 * (idx.length - 1) / 4), idx.length - 1]));
  ticks.forEach((k, ti) => {
    const i = idx[k], x = X(k), an = ti === 0 ? 'start' : ti === ticks.length - 1 ? 'end' : 'middle';
    s += `<line x1="${x}" x2="${x}" y1="${pad.t}" y2="${vbottom}" stroke="rgba(238,233,220,.035)"/><text x="${x}" y="${HH - 6}" font-size="10.5" fill="${C.axis}" text-anchor="${an}">${esc(dateLabel(D.dates[i], state.period))}</text>`;
  });
  // 成交量
  for (let k = 0; k < idx.length; k++) {
    const i = idx[k], up = D.c[i] >= D.o[i], h = Math.max(1, vbottom - vY(D.v[i] || 0));
    s += `<rect x="${X(k) - bw / 2}" y="${vY(D.v[i] || 0)}" width="${bw}" height="${h}" fill="${up ? C.up : C.down}" opacity=".22"/>`;
  }
  // 均线
  const ma = (n) => {
    let out = '', on = false;
    for (let k = 0; k < idx.length; k++) {
      const i = idx[k];
      if (i < n - 1) continue;
      let sum = 0, ct = 0;
      for (let j = i - n + 1; j <= i; j++) if (D.c[j] != null) { sum += D.c[j]; ct++; }
      if (ct < n) continue;
      const yy = Y(sum / n);
      out += (on ? ' L ' : 'M ') + X(k).toFixed(1) + ' ' + yy.toFixed(1); on = true;
    }
    return out;
  };
  const d20 = ma(20), d60 = ma(60);
  if (d20) s += `<path d="${d20}" fill="none" stroke="${C.accent}" stroke-width="1.2" opacity=".7"/>`;
  if (d60) s += `<path d="${d60}" fill="none" stroke="${C.gold}" stroke-width="1.1" opacity=".55"/>`;
  // K 线
  for (let k = 0; k < idx.length; k++) {
    const i = idx[k], up = D.c[i] >= D.o[i], col = up ? C.up : C.down, x = X(k);
    s += `<line x1="${x}" x2="${x}" y1="${Y(D.h[i])}" y2="${Y(D.l[i])}" stroke="${col}" stroke-width="${Math.max(0.8, step * 0.13)}"/>`;
    const yt = Y(Math.max(D.o[i], D.c[i])), yb = Y(Math.min(D.o[i], D.c[i]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.8, yb - yt)}" fill="${col}"/>`;
  }
  s += `<line id="stockCross" x1="0" x2="0" y1="${pad.t}" y2="${vbottom}" stroke="${C.accent}" stroke-dasharray="3 3" opacity=".65" style="display:none"/>`;
  s += `<rect id="stockHit" x="${pad.l}" y="${pad.t}" width="${W - pad.l - pad.r}" height="${vbottom - pad.t}" fill="transparent" style="cursor:crosshair"/>`;
  s += '</svg>';
  box.innerHTML = s;
  const svg = box.querySelector('svg'), cross = box.querySelector('#stockCross'), read = $('#stockReadout');
  const hint = '移动鼠标查看每根 K 线';
  if (read) read.textContent = hint;
  svg.addEventListener('mousemove', ev => {
    const r = svg.getBoundingClientRect(); const x = (ev.clientX - r.left) / r.width * W;
    let k = Math.floor((x - pad.l) / step); k = Math.max(0, Math.min(idx.length - 1, k)); const i = idx[k];
    const xx = X(k).toFixed(1); cross.setAttribute('x1', xx); cross.setAttribute('x2', xx); cross.style.display = '';
    const ch = D.c[i] / D.o[i] - 1;
    read.innerHTML = `<b class="shr-date">${esc(D.dates[i])}</b><span>开 <b>${fnum(D.o[i], 2)}</b></span><span>高 <b>${fnum(D.h[i], 2)}</b></span><span>低 <b>${fnum(D.l[i], 2)}</b></span><span>收 <b class="shr-val ${cls(ch)}">${fnum(D.c[i], 2)}</b></span><span>量 <b>${fvol(D.v[i])}</b></span>`;
  });
  svg.addEventListener('mouseleave', () => { cross.style.display = 'none'; if (read) read.textContent = hint; });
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
    $('#stockEmpty').hidden = true; $('#stockContent').hidden = false;
    renderMeta(); drawChart();
    addRecent(d.code, d.name, d.market);
    syncWatchQuote();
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
    if (code) { try { history.replaceState(null, '', '?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period); } catch (e) {} }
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
  if (del) { writeWatch(readWatch().filter(x => x.code !== del.dataset.del)); return; }
  const pick = e.target.closest('[data-pick]');
  if (!pick) return;
  const s = STOCKS.find(x => x.code === pick.dataset.pick) || readWatch().find(x => x.code === pick.dataset.pick);
  if (s) choose({ code: s.code, name: s.name, market: s.market });
});
$('#stkPeriods').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === state.period) return; state.period = b.dataset.v; setSeg('#stkPeriods', state.period); if (CUR) { try { history.replaceState(null, '', '?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period); } catch (er) {} loadStock(); } });
$('#stkRanges').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === state.range) return; state.range = b.dataset.v; setSeg('#stkRanges', state.range); if (D) { renderMeta(); drawChart(); } });

init();
