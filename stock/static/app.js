'use strict';
/* A股图鉴 · 看股 */
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
let STOCKS = [], D = null, CUR = null, SEQ = 0, SUG = [], SUG_IDX = -1;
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
    statCard('52周区间', s.low52 == null ? '—' : `${fnum(s.low52, 2)} – ${fnum(s.high52, 2)}`, '', s.range_pos == null ? '' : `当前位于 ${fnum(s.range_pos, 1)}%`),
    statCard('20日年化波动', s.vol20_pct == null ? '—' : fnum(s.vol20_pct, 1) + '%', '', 'EWMA 以外的实际波动'),
    statCard('近1年最大回撤', s.mdd1y_pct == null ? '—' : fnum(s.mdd1y_pct, 1) + '%', 'down', s.first_date ? `区间 ${s.first_date} → ${s.date}` : ''),
    statCard('20日均量', s.avg_vol20 == null ? '—' : fvol(s.avg_vol20), '', '成交量（股/份）')
  ].join('');
  $('#toCompare').href = '/compare/?code=' + encodeURIComponent(D.code) + '&period=' + encodeURIComponent(state.period);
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
  } catch (e) {
    if (seq !== SEQ) return;
    $('#stockEmpty').hidden = false; $('#stockEmpty').textContent = '读取失败：' + e.message;
  }
}

async function init() {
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
$('#stkPeriods').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === state.period) return; state.period = b.dataset.v; setSeg('#stkPeriods', state.period); if (CUR) { try { history.replaceState(null, '', '?code=' + encodeURIComponent(CUR.code) + '&period=' + state.period); } catch (er) {} loadStock(); } });
$('#stkRanges').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === state.range) return; state.range = b.dataset.v; setSeg('#stkRanges', state.range); if (D) { renderMeta(); drawChart(); } });

init();
