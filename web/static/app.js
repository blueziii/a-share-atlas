'use strict';
/* 形态比对 · 前端（2026-12-15 全新实现）
   页面：选股 → 选区间（拖动）→ 结果（主图：现价轴 + 80% 区间 + 紫线；右侧三个数字；相似片段） */

const $ = s => document.querySelector(s);
const W = 1280, HH = 430, PAD = {l: 62, r: 56, t: 16, b: 30};

let STOCKS = [], CUR = null, PERIOD = 'w';
let OV = null, SEL = {i0: 0, i1: 0}, H = 26;
let ANALOG = null, TREND = null;
let SEQ = 0;
let PICKER_GEOM = null, dragging = false, dragFrom = 0;
let CHART_INFO = null;
let URLQ = new URLSearchParams(location.search);
let APPLY_URL = true;
let LS = {};
try { LS = JSON.parse(localStorage.getItem('ssim_last') || '{}') || {}; } catch (e) { LS = {}; }
let PENDING_SEL = null;

/* 单端口挂载（/compare/…）时：把 /api/... 请求自动带上 /compare 前缀（同一进程里的另一个站点） */
(function () {
  if (!/^\/compare(\/|$)/.test(location.pathname)) return;
  const of = window.fetch.bind(window);
  window.fetch = (u, o) => (typeof u === 'string' && u.indexOf('/api/') === 0)
    ? of('/compare' + u, o) : of(u, o);
})();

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
    try {
      localStorage.setItem('ssim_last', JSON.stringify({code: CUR.code, period: PERIOD, H: H}));
    } catch (e2) {}
  } catch (e) {}
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
}
function fmtPct(x, nd) {
  if (x == null || !isFinite(x)) return '—';
  nd = (nd == null) ? 1 : nd;
  return (x > 0 ? '+' : '') + Number(x).toFixed(nd) + '%';
}
/* 小 sparkline：给定一串 % （从 0 起），画一条折线。涨=红、跌=绿（A 股色） */
function sparkSvg(vals) {
  if (!vals || vals.length < 2) return '';
  const W = 180, HH = 30, p = 3;
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const rng = (hi - lo) || 1;
  const X = i => p + i / (vals.length - 1) * (W - p * 2);
  const Y = v => p + (1 - (v - lo) / rng) * (HH - p * 2);
  let d = '';
  vals.forEach((v, i) => { d += (i ? ' L ' : 'M ') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); });
  const col = vals[vals.length - 1] >= 0 ? '#b02a1f' : '#1c6b4a';
  return `<svg viewBox="0 0 ${W} ${HH}" preserveAspectRatio="none" style="width:100%;height:30px;display:block">
    <line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="#e2ddcf"/>
    <path d="${d}" fill="none" stroke="${col}" stroke-width="1.5"/></svg>`;
}
async function jget(u) {
  const r = await fetch(u);
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
  return j;
}

/* ---------------- 股票列表 / 搜索 ---------------- */
async function loadStocks() {
  const j = await jget('/api/stocks?period=' + PERIOD);
  STOCKS = j.stocks;
  $('#lastDate').textContent = j.last;
}

$('#q').addEventListener('input', e => {
  const q = e.target.value.trim().toLowerCase();
  const box = $('#sug');
  if (!q) { box.classList.remove('on'); return; }
  const f = STOCKS.filter(s => s.code.includes(q) || s.name.toLowerCase().includes(q)).slice(0, 20);
  box.innerHTML = f.map(s => `<li data-code="${s.code}">${esc(s.name)} <span>${s.code.slice(2)}</span></li>`).join('');
  box.classList.toggle('on', f.length > 0);
});
$('#sug').addEventListener('click', e => {
  const li = e.target.closest('li'); if (!li) return;
  const s = STOCKS.find(x => x.code === li.dataset.code); if (!s) return;
  CUR = s;
  $('#q').value = s.name + ' ' + s.code.slice(2);
  $('#sug').classList.remove('on');
  loadOverview();
});
document.addEventListener('click', e => {
  if (!e.target.closest || !e.target.closest('.search')) $('#sug').classList.remove('on');
});

$('#segP').addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  [...$('#segP').children].forEach(x => x.classList.toggle('on', x === b));
  PERIOD = b.dataset.v;
  try { await loadStocks(); await loadOverview(); }
  catch (err) { $('#result').innerHTML = `<div class="err">${esc(err.message)}</div>`; }
});
$('#hsel').addEventListener('change', () => {
  H = +$('#hsel').value;
  runAnalysis();
});

/* ---------------- 一只股票的全历史 ---------------- */
async function loadOverview() {
  const seq = ++SEQ;
  $('#result').innerHTML = '<div class="idle">加载中…</div>';
  const d = await jget(`/api/overview?period=${PERIOD}&code=${CUR.code}`);
  if (seq !== SEQ) return;
  OV = d;
  $('#cur').textContent = `${d.name} ${d.code.slice(2)}　${d.dates[0]} ~ ${d.dates[d.T - 1]}`;
  let H0 = d.defaultH;
  const qh = URLQ.get('H') || (LS && LS.H);
  if (APPLY_URL && qh && d.horizons.indexOf(+qh) >= 0) H0 = +qh;
  $('#hsel').innerHTML = d.horizons
    .map(h => `<option value="${h}"${h === H0 ? ' selected' : ''}>${h} ${d.unit}</option>`).join('');
  H = H0;
  const L = Math.min(d.defaultL, d.T);
  SEL = {i0: d.T - L, i1: d.T - 1};
  if (APPLY_URL) {
    const a = Number(URLQ.get('i0')), b = Number(URLQ.get('i1'));
    if (Number.isInteger(a) && Number.isInteger(b) && a >= 0 && b < d.T && b - a + 1 >= 5) {
      SEL = {i0: a, i1: b};
    }
  }
  if (PENDING_SEL) {
    const a = PENDING_SEL.i0, b = PENDING_SEL.i1;
    PENDING_SEL = null;
    if (a >= 0 && b < d.T && b > a && b - a + 1 >= 5) SEL = {i0: a, i1: b};
  }
  APPLY_URL = false;
  syncUrl();
  drawPicker();
  runAnalysis();
}

/* ---------------- 选区间图 ---------------- */
function drawPicker() {
  const box = $('#picker');
  const T = OV.T, w = 1280, h = 320, pad = {l: 58, r: 14, t: 12, b: 26};
  const step = (w - pad.l - pad.r) / T;
  const X = i => pad.l + (i + 0.5) * step;
  let ys = [];
  for (let i = 0; i < T; i++) if (OV.h[i] != null) ys.push(OV.h[i], OV.l[i]);
  if (!ys.length) { box.innerHTML = '<div class="idle">这个周期没有可画的 K 线</div>'; return; }
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .05 || 1;
  const ylo = Math.max(0, y0 - pd), yhi = y1 + pd;
  const Y = v => pad.t + (1 - (v - ylo) / (yhi - ylo)) * (h - pad.t - pad.b);

  let s = `<svg viewBox="0 0 ${w} ${h}" id="psvg">`;
  for (let k = 0; k <= 4; k++) {
    const v = ylo + (yhi - ylo) * k / 4;
    s += `<line x1="${pad.l}" x2="${w - pad.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#ece7db"/>`
      + `<text x="${pad.l - 6}" y="${Y(v) + 3.5}" font-size="11" fill="#a9a294" text-anchor="end">${v.toFixed(v < 20 ? 2 : 1)}</text>`;
  }
  const bw = Math.max(0.5, step * .7);
  for (let i = 0; i < T; i++) {
    if (OV.c[i] == null) continue;
    const up = OV.c[i] >= OV.o[i], col = up ? '#b02a1f' : '#1c6b4a', x = X(i);
    s += `<line x1="${x}" x2="${x}" y1="${Y(OV.h[i])}" y2="${Y(OV.l[i])}" stroke="${col}" stroke-width="${Math.max(0.5, step * 0.14)}"/>`;
    const yt = Y(Math.max(OV.o[i], OV.c[i])), yb = Y(Math.min(OV.o[i], OV.c[i]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.6, yb - yt)}" fill="${col}"/>`;
  }
  const xa = X(SEL.i0) - step / 2, xb = X(SEL.i1) + step / 2;
  s += `<rect id="selrect" x="${xa}" y="${pad.t}" width="${Math.max(1, xb - xa)}" height="${h - pad.t - pad.b}" fill="#2f5d8a" opacity=".14"/>`
    + `<line id="sell" x1="${xa}" x2="${xa}" y1="${pad.t}" y2="${h - pad.b}" stroke="#2f5d8a" stroke-width="1.2"/>`
    + `<line id="selr" x1="${xb}" x2="${xb}" y1="${pad.t}" y2="${h - pad.b}" stroke="#2f5d8a" stroke-width="1.2"/>`;
  [0, Math.floor(T / 2), T - 1].forEach(i => {
    const an = i === 0 ? 'start' : (i === T - 1 ? 'end' : 'middle');
    s += `<text x="${X(i)}" y="${h - 6}" font-size="11" fill="#a9a294" text-anchor="${an}">${OV.dates[i]}</text>`;
  });
  s += `<rect id="hit" x="${pad.l}" y="${pad.t}" width="${w - pad.l - pad.r}" height="${h - pad.t - pad.b}" fill="transparent" style="cursor:crosshair"/>`;
  s += `</svg>`;
  box.innerHTML = s;
  PICKER_GEOM = {step: step, pad: pad, w: w};
  document.getElementById('hit').addEventListener('mousedown', e => {
    dragging = true; dragFrom = idxAt(e.clientX);
    SEL = {i0: dragFrom, i1: dragFrom};
    paintSel();
  });
  updateSelInfo();
}

function idxAt(clientX) {
  const svg = document.getElementById('psvg');
  if (!svg || !PICKER_GEOM) return 0;
  const r = svg.getBoundingClientRect();
  const x = (clientX - r.left) / r.width * PICKER_GEOM.w;
  const i = Math.round((x - PICKER_GEOM.pad.l) / PICKER_GEOM.step - 0.5);
  return Math.max(0, Math.min(OV.T - 1, i));
}
function paintSel() {
  const g = PICKER_GEOM; if (!g) return;
  const X = i => g.pad.l + (i + 0.5) * g.step;
  const xa = X(SEL.i0) - g.step / 2, xb = X(SEL.i1) + g.step / 2;
  const rx = document.getElementById('selrect');
  if (rx) { rx.setAttribute('x', xa); rx.setAttribute('width', Math.max(1, xb - xa)); }
  const l = document.getElementById('sell'), r = document.getElementById('selr');
  if (l) { l.setAttribute('x1', xa); l.setAttribute('x2', xa); }
  if (r) { r.setAttribute('x1', xb); r.setAttribute('x2', xb); }
  updateSelInfo();
}
function updateSelInfo() {
  const n = SEL.i1 - SEL.i0 + 1;
  const a = OV.dates[SEL.i0], b = OV.dates[SEL.i1];
  const el = $('#selInfo');
  if (el) el.innerHTML = `已选 <b>${n}</b> ${OV.unit}：<b>${a} ~ ${b}</b>　·　在图上左右拖动可改选`;
}
window.addEventListener('mousemove', e => {
  if (!dragging) return;
  const i = idxAt(e.clientX);
  SEL = {i0: Math.min(dragFrom, i), i1: Math.max(dragFrom, i)};
  paintSel();
});
window.addEventListener('mouseup', () => {
  if (!dragging) return;
  dragging = false;
  if (SEL.i1 - SEL.i0 + 1 < 5) {
    const L = Math.min(OV.defaultL, OV.T);
    SEL = {i0: OV.T - L, i1: OV.T - 1};
    drawPicker();
    return;
  }
  runAnalysis();
});

/* ---------------- 分析 ---------------- */
async function runAnalysis() {
  if (!OV || !CUR) return;
  const seq = ++SEQ;
  const L = SEL.i1 - SEL.i0 + 1;
  syncUrl();
  $('#result').innerHTML = '<div class="idle">正在全市场找相似形态…</div>';
  try {
    const [an, tr] = await Promise.all([
      jget(`/api/analog?period=${PERIOD}&code=${CUR.code}&i0=${SEL.i0}&i1=${SEL.i1}&H=${H}`),
      jget(`/api/trend?period=${PERIOD}&code=${CUR.code}&i1=${SEL.i1}&L=${L}&H=${H}`),
    ]);
    if (seq !== SEQ) return;
    ANALOG = an; TREND = tr;
    renderResult();
  } catch (e) {
    if (seq === SEQ) $('#result').innerHTML = `<div class="err">${esc(e.message)}</div>`;
  }
}

function renderResult() {
  const a = ANALOG, tr = TREND, d = OV;
  const L = SEL.i1 - SEL.i0 + 1;
  const rk = a.risk || {};
  const band = tr.band;
  const bp = band.points[band.points.length - 1];
  const loPct = (bp.lo / band.price - 1) * 100, hiPct = (bp.hi / band.price - 1) * 100;
  const endDay = d.dates[SEL.i1];

  const cases = (a.matches || []).map(m => `
    <div class="case pick" data-code="${m.code}" data-i0="${m.t_start}" data-i1="${m.t}" title="点开这只股票在当时的走势">
      <div class="cname">${esc(m.name)}<span>${m.code.slice(2)}</span></div>
      <div class="cdate">${m.start} ~ ${m.end}</div>
      <div class="cscore">相似度 ${Number(m.score).toFixed(2)}</div>
      <div class="cfwd ${m.fwd_ret_pct >= 0 ? 'up' : 'down'}">之后 ${H} ${d.unit} ${fmtPct(m.fwd_ret_pct)}</div>
      <div class="spark">${sparkSvg(m.fwd_path || [])}</div>
    </div>`).join('');

  const stat = (v, k, s, cls) => `
    <div class="stat">
      <div class="v ${cls || ''}">${v}</div>
      <div class="k">${k}</div>
      <div class="s">${s}</div>
    </div>`;

  $('#result').innerHTML = `
    <div class="cardhd"><span class="no">02</span><h2>结果</h2></div>
    <div class="rephead">
      <b>${esc(d.name)}</b><span class="code">${d.code.slice(2)}</span>
      <span class="metaline">截至 ${endDay}　区间末价 <b>${band.price}</b></span>
      <span class="metaline">比对 ${L} ${d.unit}　·　看未来 ${H} ${d.unit}</span>
      <button id="csvbtn" class="ghost" style="margin-left:auto">导出 CSV</button>
    </div>
    <div class="caption">
      <div class="cap1"><b>80% 区间（以现价为轴，不跟紫线走）</b>　${fmtPct(loPct, 0)} ~ ${fmtPct(hiPct, 0)}
        　·　该档样本外实测覆盖 <b>${band.measured_cov_pct != null ? Number(band.measured_cov_pct).toFixed(1) + '%' : '—'}</b>
        　·　<b>紫线</b> = 可能的样子，不是目标价</div>
      <div class="cap2">${({d: '日线', w: '周线', m: '月线'})[PERIOD]} ${H} ${d.unit}
        　·　数据截至 ${band.as_of}　·　现价 ${band.price}　·　EWMA σ ${band.sigma_pct}%
        ${tr.path && tr.path.step_capped ? `　·　已把 ${tr.path.step_capped} 期 >${tr.path.step_cap_sigma}σ 的单期跳动压回` : ''}</div>
      <div class="zdread" id="zdread">鼠标在右侧未来区移动：竖线指到哪一期，这里显示那一期的紫线与 80% 区间读数</div>
    </div>
    <div id="chart"></div>
    <div class="legend">
      <span><i style="background:#c9bcd8"></i>80% 区间（以现价为轴）</span>
      <span><i style="background:#6b3fa0"></i>紫线（可能的样子）</span>
      <span><i style="background:#cbbfe0"></i>其他可能</span>
    </div>

    <div class="stats">
      ${stat(rk.vol_pct != null ? rk.vol_pct.toFixed(1) + '%' : '—', `近期波动（未来 ${H} ${d.unit}）`,
        `越大＝晃得越厉害；它平时约 ${rk.vol_p50 != null ? rk.vol_p50.toFixed(1) + '%' : '—'}`)}
      ${stat(rk.mdd2 ? rk.mdd2.p50.toFixed(1) + '%' : '—', '最坏能跌多深',
        rk.mdd2 ? `从阶段高点到低点，多在 ${rk.mdd2.p10}% ~ ${rk.mdd2.p90}%（历史 ${rk.n_windows} 段）` : '样本不足', 'neg')}
      ${stat(rk.mdd1 ? rk.mdd1.p50.toFixed(1) + '%' : '—', '从今天算起的回撤',
        `现在买入后，${H} ${d.unit}内最可能先跌这么多`, 'neg')}
    </div>

    <div class="mtfwrap">
      <div class="mtf">
        ${(a.mtf && a.mtf.items || []).map(it => `
          <div class="mtfcard">
            <div class="h">${it.label} · ${it.bars} ${d.unit}</div>
            <div class="t ${it.trend === '上涨' ? 'up' : (it.trend === '下跌' ? 'down' : 'flat')}">${it.trend}</div>
            <div class="n">${it.ret_pct != null ? fmtPct(it.ret_pct) : '—'}　位置 ${it.pos_pct != null ? it.pos_pct + '%' : '—'}</div>
          </div>`).join('')}
      </div>
      <div class="mtfv">${esc((a.mtf && a.mtf.verdict) || '')}　·　只说明现在处在什么位置，不预测转折</div>
    </div>

    ${a.industry && a.industry.available ? `
    <div class="industry">
      <span class="ilabel">同行业</span>
      申万一级 <b>${esc(a.industry.sw1)}</b>${a.industry.sw2 ? '（' + esc(a.industry.sw2) + '）' : ''}
      · ${a.industry.n} 只　·　近 ${a.industry.window} ${d.unit}：本股 <b>${fmtPct(a.industry.ret_pct)}</b>，
      行业第 <b>${a.industry.rank} / ${a.industry.n}</b>（强于 ${a.industry.pct}% 的同行），
      行业平均 ${fmtPct(a.industry.ind_avg_pct)}
      <span class="imuted">　只用价格算，不含基本面 / 事件</span>
    </div>` : ''}

    <details class="fold"><summary><b>回放</b>：把时钟拨回 N 期前，那次的「紫线 + 80% 区间」vs 后来实际</summary>
      <div class="rprow">回看 <select id="rpback">${(d.horizons || []).map(k =>
        `<option value="${k}"${k === H ? ' selected' : ''}>${k} ${d.unit}前</option>`).join('')}</select></div>
      <div id="trackstat" class="rpstat"></div>
      <div id="rpchart"><div class="idle">回放中…</div></div>
    </details>

    <div class="sect"><h3>历史相似片段（${(a.matches || []).length} 段 · 候选 ${a.n_cand} 段 / 去重后 ${a.n_kept} 段）</h3>
      <p class="sectnote">历史相似 ≠ 未来重演。这里只摆「后来真的发生了什么」，不当预测用。</p>
      <div class="cases">${cases || '<div class="idle">没有找到形态足够相似的片段</div>'}</div>
    </div>

    ${(a.scan && a.scan.length) ? `
    <div class="sect">
      <h3>全市场扫描：截至 ${endDay}，还有谁和这段形态像</h3>
      <p class="sectnote">同一天收尾的窗口横向比出来的（横截面，不是历史检索）。点卡片切过去看它。</p>
      <div class="cases">
        ${a.scan.map(s2 => `
          <div class="case scan" data-code="${s2.code}">
            <div class="cname">${esc(s2.name)}<span>${s2.code.slice(2)}</span></div>
            <div class="cdate">${s2.end} 止 · ${s2.window} ${d.unit} ${fmtPct(s2.chg_pct)}</div>
            <div class="cscore">相似度 ${Number(s2.score).toFixed(2)}</div>
          </div>`).join('')}
      </div>
    </div>` : ''}

    <details class="method"><summary>这些数字怎么来的（口径）</summary>
      <ul>
        <li><b>相似度</b>：六维加权 —— 价格形态 0.45 / 量能 0.18 / 振幅 0.09 / KDJ 0.09 / MACD 0.09 / 大盘 0.10；形态通道低于 0.70 的片段不要。</li>
        <li><b>全因果</b>：候选只用「截至 ${endDay} 之前的历史」，且要求窗口之后 ${H} 期也已经走完——不使用查询日之后的任何数据。</li>
        <li><b>紫线</b>：把这些相似片段当时之后 ${H} ${d.unit}的真实走势摆出来，取最中间的一条（medoid）；相邻两期的跳动夹到 ±2σ。</li>
        <li><b>80% 区间</b>：以现价为轴上下张开（p0·exp(z·σ·√k)）；z 表由历史标定，样本外实测覆盖 ${band.measured_cov_pct != null ? band.measured_cov_pct.toFixed(1) + '%' : '—'}。</li>
        <li><b>三个数字</b>只用这只股票自己的历史算（EWMA 波动 / 自己的最大回撤分布），相似案例不参与。</li>
        <li><b>不提供</b>：目标价、上涨概率、买卖信号。价位的方向与幅度没有可验证的预测力。</li>
      </ul>
    </details>`;

  drawChart();
  const rpb = document.getElementById('rpback');
  if (rpb) rpb.onchange = loadReplay;
  loadReplay();
  const csvb = document.getElementById('csvbtn');
  if (csvb) csvb.onclick = exportCsv;
  document.querySelectorAll('#result .case.pick').forEach(el => {
    el.style.cursor = 'pointer';
    el.onclick = () => {
      const s = STOCKS.find(x => x.code === el.dataset.code);
      if (!s) return;
      PENDING_SEL = {i0: +el.dataset.i0, i1: +el.dataset.i1};
      CUR = s; $('#q').value = s.name + ' ' + s.code.slice(2);
      loadOverview();
    };
  });
  document.querySelectorAll('#result .case.scan').forEach(el => {
    el.style.cursor = 'pointer';
    el.onclick = () => {
      const s = STOCKS.find(x => x.code === el.dataset.code);
      if (s) { CUR = s; $('#q').value = s.name + ' ' + s.code.slice(2); loadOverview(); }
    };
  });
}

/* 导出当前结果 CSV（带 BOM，Excel 直接打开中文不乱码） */
function exportCsv() {
  if (!ANALOG || !TREND || !OV) return;
  const a = ANALOG, tr = TREND, d = OV;
  const rows = [];
  rows.push(['形态比对导出', d.code, d.name, 'period=' + PERIOD, 'H=' + H,
    'L=' + a.L, 'i0=' + a.i0, 'i1=' + a.i1, 'as_of=' + tr.band.as_of]);
  rows.push(['现价', tr.band.price]);
  const bp = tr.band.points[tr.band.points.length - 1];
  rows.push(['80%区间下沿', bp.lo], ['80%区间上沿', bp.hi],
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
    const t = (x == null) ? '' : String(x);
    return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
  }).join(',')).join('\r\n');
  const blob = new Blob([csv], {type: 'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a2 = document.createElement('a');
  a2.href = url;
  a2.download = `形态比对_${d.code}_${PERIOD}${H}.csv`;
  document.body.appendChild(a2); a2.click(); a2.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ---------------- 主图：K 线 + 现价轴 + 80% 区间 + 紫线 ---------------- */
function drawChart() {
  const box = document.getElementById('chart');
  const d = OV, tr = TREND;
  const L = SEL.i1 - SEL.i0 + 1, Hn = H;
  const bars = [];
  for (let i = SEL.i0; i <= SEL.i1; i++) bars.push([d.o[i], d.h[i], d.l[i], d.c[i]]);
  const band = tr.band, path = tr.path;
  const p0 = band.price;
  const xmin = -(L - 1), xmax = Hn;
  const X = i => PAD.l + (i - xmin) / (xmax - xmin) * (W - PAD.l - PAD.r);
  const step = (W - PAD.l - PAD.r) / (xmax - xmin);

  let ys = [];
  bars.forEach(b => { ys.push(b[1], b[2]); });
  band.points.forEach(q => { ys.push(q.lo, q.hi); });
  if (path.available) {
    path.main.forEach(q => ys.push(q.price));
    (path.alts || []).forEach(al => al.forEach(q => ys.push(q.price)));
  }
  ys = ys.filter(v => Number.isFinite(v));
  if (!ys.length) { box.innerHTML = '<div class="idle">无数据</div>'; return; }
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .08 || 1;
  const ylo = Math.max(0, y0 - pd), yhi = y1 + pd;
  const Y = v => PAD.t + (1 - (v - ylo) / (yhi - ylo)) * (HH - PAD.t - PAD.b);

  let s = `<svg viewBox="0 0 ${W} ${HH}">`;
  s += `<defs><clipPath id="cm"><rect x="${PAD.l}" y="${PAD.t}" width="${W - PAD.l - PAD.r}" height="${HH - PAD.t - PAD.b}"/></clipPath>`
    + `<pattern id="hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">`
    + `<rect width="12" height="12" fill="#f9f6ee"/><line x1="0" y1="0" x2="0" y2="12" stroke="#ece5d4" stroke-width="1.2"/></pattern></defs>`;

  for (let t = 0; t <= 5; t++) {
    const v = ylo + (yhi - ylo) * t / 5;
    const pc = (v / p0 - 1) * 100;
    s += `<line x1="${PAD.l}" x2="${W - PAD.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#ece7db"/>`
      + `<text x="${PAD.l - 6}" y="${Y(v) + 3.5}" font-size="11" fill="#a9a294" text-anchor="end">${v.toFixed(v < 20 ? 2 : 1)}</text>`
      + `<text x="${W - PAD.r + 5}" y="${Y(v) + 3.5}" font-size="10.5" fill="#b3ab9b">${pc > 0 ? '+' : ''}${pc.toFixed(0)}%</text>`;
  }

  s += `<g clip-path="url(#cm)">`;
  s += `<rect x="${X(0)}" y="${PAD.t}" width="${W - PAD.r - X(0)}" height="${HH - PAD.t - PAD.b}" fill="url(#hatch)"/>`;

  // ⓪ 现价基准线（= 80% 区间的轴）
  s += `<line x1="${X(0)}" x2="${X(Hn)}" y1="${Y(p0)}" y2="${Y(p0)}" stroke="#8b8272" stroke-width="1" stroke-dasharray="1 4"/>`;
  s += `<text x="${X(Hn)}" y="${Y(p0) + 17}" font-size="10.5" fill="#7c7465" text-anchor="end"
    paint-order="stroke" stroke="#fffdf7" stroke-width="3" stroke-linejoin="round">现价 ${p0}（80% 区间的轴）</text>`;

  // ① 80% 区间（以现价为轴，上下张开）
  const BP = [{step: 0, lo: p0, hi: p0}].concat(band.points);
  let da = `M ${X(BP[0].step)} ${Y(BP[0].hi)}`;
  for (let i = 1; i < BP.length; i++) da += ` L ${X(BP[i].step)} ${Y(BP[i].hi)}`;
  for (let i = BP.length - 1; i >= 0; i--) da += ` L ${X(BP[i].step)} ${Y(BP[i].lo)}`;
  s += `<path d="${da} Z" fill="#8d6bb0" opacity=".10"/>`;
  ['hi', 'lo'].forEach(kk => {
    let dp = `M ${X(BP[0].step)} ${Y(BP[0][kk])}`;
    for (let i = 1; i < BP.length; i++) dp += ` L ${X(BP[i].step)} ${Y(BP[i][kk])}`;
    s += `<path d="${dp}" fill="none" stroke="#8d6bb0" stroke-width="1.1" stroke-dasharray="4 3" opacity=".9"/>`;
  });
  const zl = BP[BP.length - 1];
  s += `<text x="${X(zl.step)}" y="${Y(zl.hi) - 7}" font-size="10.5" fill="#6b4a9a" text-anchor="end">${fmtPct((zl.hi / p0 - 1) * 100, 0)}</text>`
    + `<text x="${X(zl.step)}" y="${Y(zl.lo) + 13}" font-size="10.5" fill="#6b4a9a" text-anchor="end">${fmtPct((zl.lo / p0 - 1) * 100, 0)}</text>`;

  // ③ 其他可能（淡色）
  let altPaths = [];
  if (path.available) {
    (path.alts || []).forEach((al, ai) => {
      const pts = [{step: 0, price: p0}].concat(al);
      if (pts.length < 2) return;
      let dd = `M ${X(0)} ${Y(p0)}`;
      for (let i = 1; i < pts.length; i++) dd += ` L ${X(pts[i].step)} ${Y(pts[i].price)}`;
      s += `<path d="${dd}" fill="none" stroke="#b9a8d4" stroke-width="1.3" opacity=".55"/>`;
    });
  }

  // ② 紫线
  let mainPts = null;
  if (path.available && path.main && path.main.length) {
    mainPts = [{step: 0, price: p0}].concat(path.main);
    let dm = `M ${X(0)} ${Y(p0)}`;
    for (let i = 1; i < mainPts.length; i++) dm += ` L ${X(mainPts[i].step)} ${Y(mainPts[i].price)}`;
    s += `<path d="${dm}" fill="none" stroke="#6b3fa0" stroke-width="2.2"/>`;
    const last = mainPts[mainPts.length - 1];
    s += `<text x="${X(last.step)}" y="${Y(last.price) - 14}" font-size="10.5" fill="#4f2c74" text-anchor="end">${fmtPct((last.price / p0 - 1) * 100)}</text>`;
  }

  // K 线
  const bw = Math.max(1.5, step * .66);
  for (let k = 0; k < L; k++) {
    const b = bars[k];
    if (!b || b[3] == null) continue;
    const up = b[3] >= b[0], col = up ? '#b02a1f' : '#1c6b4a';
    const x = X(k - (L - 1));
    s += `<line x1="${x}" x2="${x}" y1="${Y(b[1])}" y2="${Y(b[2])}" stroke="${col}" stroke-width="1"/>`;
    const yt = Y(Math.max(b[0], b[3])), yb2 = Y(Math.min(b[0], b[3]));
    s += `<rect x="${x - bw / 2}" y="${yt}" width="${bw}" height="${Math.max(0.8, yb2 - yt)}" fill="${col}"/>`;
  }

  // 悬停层：准星 + 提示（读数写在标题条 #zdread）
  const rows = [];
  if (path.available && mainPts) {
    for (let k = 1; k < mainPts.length; k++) {
      const bq = BP[k] || null;
      rows.push({
        k: k,
        midPct: (mainPts[k].price / p0 - 1) * 100,
        loPct: bq ? (bq.lo / p0 - 1) * 100 : null,
        hiPct: bq ? (bq.hi / p0 - 1) * 100 : null,
        x: X(k), y: Y(mainPts[k].price),
      });
    }
  }
  if (rows.length) {
    s += `<g id="zdGuide" visibility="hidden">`
      + `<line id="zdGline" y1="${PAD.t}" y2="${HH - PAD.b}" stroke="#6b3fa0" stroke-width="1" stroke-dasharray="3 3" opacity=".55"/>`
      + `<circle id="zdGdot" r="3.2" fill="#6b3fa0" stroke="#fff" stroke-width="1.4"/></g>`
      + `<rect id="zdHit" x="${X(0)}" y="${PAD.t}" width="${W - PAD.r - X(0)}" height="${HH - PAD.t - PAD.b}" fill="transparent" style="cursor:crosshair"/>`;
  }
  s += `</g>`;

  // 「此时」竖线 + 日期
  s += `<line x1="${X(0)}" x2="${X(0)}" y1="${PAD.t}" y2="${HH - PAD.b}" stroke="#555" stroke-dasharray="4 3"/>`;
  s += `<text x="${X(0) + 4}" y="${PAD.t + 12}" font-size="11.5" fill="#555">此时 →</text>`;
  s += `<text x="${X(0) + 4}" y="${PAD.t + 25}" font-size="10" fill="#a9a294">${d.dates[SEL.i1]}</text>`;
  s += `<text x="${X(xmin)}" y="${HH - 5}" font-size="11.5" fill="#a9a294">${d.dates[SEL.i0]}</text>`;
  [Math.round(Hn / 4), Math.round(Hn / 2), Math.round(3 * Hn / 4), Hn].forEach(k => {
    if (k >= 1) s += `<text x="${X(k)}" y="${HH - 5}" font-size="10.5" fill="#8d8878" text-anchor="middle">+${k}${d.unit}</text>`;
  });
  s += `</svg>`;

  box.innerHTML = s;
  CHART_INFO = {rows: rows, p0: p0};

  const hit = document.getElementById('zdHit');
  if (hit && rows.length) {
    const guide = document.getElementById('zdGuide');
    const gl = document.getElementById('zdGline');
    const gd = document.getElementById('zdGdot');
    hit.addEventListener('mousemove', ev => {
      const svg = box.querySelector('svg');
      const r = svg.getBoundingClientRect();
      if (!r.width) return;
      const vx = (ev.clientX - r.left) / r.width * W;
      let best = rows[0];
      rows.forEach(q => { if (Math.abs(q.x - vx) < Math.abs(best.x - vx)) best = q; });
      gl.setAttribute('x1', best.x); gl.setAttribute('x2', best.x);
      gd.setAttribute('cx', best.x); gd.setAttribute('cy', best.y);
      let t = `第 ${best.k} ${d.unit}后　｜　紫线 ${fmtPct(best.midPct)}`;
      if (best.loPct != null) t += `　｜　80% 区间 ${fmtPct(best.loPct)} ~ ${fmtPct(best.hiPct)}`;
      const rd = document.getElementById('zdread');
      if (rd) rd.innerHTML = `<b style="color:#2f2c26">${t}</b>`;
      guide.setAttribute('visibility', 'visible');
    });
    hit.addEventListener('mouseleave', () => {
      guide.setAttribute('visibility', 'hidden');
      const rd = document.getElementById('zdread');
      if (rd) rd.textContent = '鼠标在右侧未来区移动：竖线指到哪一期，这里显示那一期的紫线与 80% 区间读数';
    });
  }
}

/* ---------------- 回放：N 期前的「紫线 + 80% 区间」 vs 后来实际 ---------------- */
async function loadReplay() {
  const box = document.getElementById('rpchart');
  if (!box || !CUR) return;
  const sel = document.getElementById('rpback');
  const back = sel ? +sel.value : H;
  const L = SEL.i1 - SEL.i0 + 1;
  box.innerHTML = '<div class="idle">回放中…</div>';
  loadTrackStat();
  try {
    const j = await jget(`/api/replay?period=${PERIOD}&code=${CUR.code}&i1=${SEL.i1}&back=${back}&H=${H}&L=${L}`);
    drawReplay(box, j);
  } catch (e) {
    box.innerHTML = `<div class="err">回放不可用：${esc(e.message)}</div>`;
  }
}

async function loadTrackStat() {
  const el = document.getElementById('trackstat');
  if (!el) return;
  el.textContent = '';
  try {
    const j = await jget(`/api/track?period=${PERIOD}&H=${H}&details=1`);
    if (!j.available) return;
    let html = `过去 ${j.n} 次回放（同一档位，随机时点）：紫线逐期误差 <b>${j.mae_pred_pt}pt</b>，
      不涨不跌平线 ${j.mae_flat_pt}pt（紫线更准的比例 ${j.win_pct}%）；80% 区间平均命中 ${j.cover_pct}%；
      紫线终点方向命中 ${j.dir_hit_pct != null ? j.dir_hit_pct + '%' : '—'}`;
    const rows = j.rows || [];
    if (rows.length) {
      html += `<details class="rptable"><summary>明细（${rows.length} 个时点）</summary>
        <table><tr><th>股票</th><th>as_of</th><th>紫线误差 pt</th><th>平线 pt</th><th>区间覆盖</th><th>方向</th></tr>
        ${rows.map(r => `<tr><td>${esc(r.code)}</td><td>${r.as_of}</td><td>${r.mae_pred_pt}</td>
          <td>${r.mae_flat_pt}</td><td>${r.cover_pct}%</td><td>${r.dir_hit ? '对' : '错'}</td></tr>`).join('')}
        </table></details>`;
    }
    el.innerHTML = html;
  } catch (e) { /* 没有汇总就算了 */ }
}

function drawReplay(box, r) {
  if (!r || !r.available) {
    box.innerHTML = `<div class="idle">回放不可用：${esc((r && r.reason) || '该时点算不出紫线')}</div>`;
    return;
  }
  const unit = ({d: '天', w: '周', m: '月'})[r.period] || '';
  const n = r.avail;
  const W = 1180, HH = 210, pad = {l: 52, r: 18, t: 12, b: 24};
  const X = i => pad.l + i / n * (W - pad.l - pad.r);
  const lo = [0].concat(r.band_lo), hi = [0].concat(r.band_hi);
  const pred = [0].concat(r.pred), act = [0].concat(r.actual);
  const ys = lo.concat(hi, pred, act).filter(Number.isFinite);
  const y0 = Math.min(...ys), y1 = Math.max(...ys), pd = (y1 - y0) * .15 || 1;
  const Y = v => pad.t + (1 - (v - (y0 - pd)) / ((y1 + pd) - (y0 - pd))) * (HH - pad.t - pad.b);
  let s = `<svg viewBox="0 0 ${W} ${HH}">`;
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="#cfc8b6" stroke-dasharray="2 4"/>`;
  let da = `M ${X(0)} ${Y(hi[0])}`;
  for (let i = 1; i <= n; i++) da += ` L ${X(i)} ${Y(hi[i])}`;
  for (let i = n; i >= 0; i--) da += ` L ${X(i)} ${Y(lo[i])}`;
  s += `<path d="${da} Z" fill="#8d6bb0" opacity=".10"/>`;
  let d1 = `M ${X(0)} ${Y(hi[0])}`;
  let d2 = `M ${X(0)} ${Y(lo[0])}`;
  for (let i = 1; i <= n; i++) {
    d1 += ` L ${X(i)} ${Y(hi[i])}`; d2 += ` L ${X(i)} ${Y(lo[i])}`;
  }
  s += `<path d="${d1}" fill="none" stroke="#8d6bb0" stroke-width="1" stroke-dasharray="4 3" opacity=".9"/>`;
  s += `<path d="${d2}" fill="none" stroke="#8d6bb0" stroke-width="1" stroke-dasharray="4 3" opacity=".9"/>`;
  let dp = `M ${X(0)} ${Y(0)}`;
  for (let i = 1; i <= n; i++) dp += ` L ${X(i)} ${Y(pred[i])}`;
  s += `<path d="${dp}" fill="none" stroke="#6b3fa0" stroke-width="2"/>`;
  let dact = `M ${X(0)} ${Y(0)}`;
  for (let i = 1; i <= n; i++) dact += ` L ${X(i)} ${Y(act[i])}`;
  s += `<path d="${dact}" fill="none" stroke="#3c3931" stroke-width="2"/>`;
  s += `<text x="${pad.l}" y="${HH - 4}" font-size="10.5" fill="#a9a294">${r.as_of}（当时）</text>`;
  s += `<text x="${W - pad.r}" y="${HH - 4}" font-size="10.5" fill="#a9a294" text-anchor="end">之后 ${n} ${unit}</text>`;
  s += `</svg>`;
  box.innerHTML = s + `<div class="rpstat">回看 ${r.back} ${unit}（当时 ${r.as_of}，现价 ${r.price}）：
    <b>紫线逐期误差 ${r.mae_pred_pt}pt</b>，不涨不跌平线 ${r.mae_flat_pt}pt → ${r.better_than_flat ? '略好' : '更差'}；
    80% 区间命中 ${r.cover_pct}%；紫线终点 ${fmtPct(r.pred_end_pct)}，实际 ${fmtPct(r.act_end_pct)}
    <span class="muted">（紫线＝可能的样子，不是预测）</span></div>`;
}

/* ---------------- 核对最新数据（只抓当前这一只） ---------------- */
const _updbtn = document.getElementById('updbtn');
if (_updbtn) _updbtn.addEventListener('click', async () => {
  if (!CUR) return;
  const tip = document.getElementById('updtip');
  _updbtn.disabled = true; tip.textContent = '核对中…';
  try {
    const r = await fetch('/api/update?code=' + encodeURIComponent(CUR.code), {method: 'POST'});
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
    for (;;) {
      await new Promise(res => setTimeout(res, 1000));
      const st = await (await fetch('/api/update/status')).json();
      if (st.running) continue;
      tip.textContent = st.msg || (st.ok ? '完成' : '失败');
      if (st.changed) { await loadStocks(); await loadOverview(); }
      break;
    }
  } catch (e) {
    tip.textContent = '失败：' + e.message;
  } finally {
    _updbtn.disabled = false;
  }
});

const _updall = document.getElementById('updallbtn');
if (_updall) _updall.addEventListener('click', async () => {
  const tip = document.getElementById('updtip');
  _updall.disabled = true; tip.textContent = '更新全市场：启动…';
  try {
    const r = await fetch('/api/update_all', {method: 'POST'});
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw new Error(j.error || ('HTTP ' + r.status));
    for (;;) {
      await new Promise(res => setTimeout(res, 1500));
      const st = await (await fetch('/api/update/status')).json();
      if (st.running) {
        tip.textContent = '全市场更新 ' + (st.percent != null ? st.percent.toFixed(0) + '% ' : '')
          + (st.detail || '');
        continue;
      }
      tip.textContent = st.msg || (st.ok ? '完成' : '失败');
      if (st.ok) { await loadStocks(); await loadOverview(); }
      break;
    }
  } catch (e) {
    tip.textContent = '失败：' + e.message;
  } finally {
    _updall.disabled = false;
  }
});

/* ---------------- 启动 ---------------- */
(async function init() {
  try {
    const wp = URLQ.get('period') || (LS && LS.period);
    if (wp && ['d', 'w', 'm'].indexOf(wp) >= 0) {
      PERIOD = wp;
      [...$('#segP').children].forEach(x => x.classList.toggle('on', x.dataset.v === PERIOD));
    }
    await loadStocks();
    const want = URLQ.get('code') || (LS && LS.code);
    CUR = (want && STOCKS.find(s => s.code === want))
      || STOCKS.find(s => s.code === 'sz300979') || STOCKS[0];
    $('#q').value = CUR.name + ' ' + CUR.code.slice(2);
    await loadOverview();
    try {
      const h = await jget('/api/health');
      const fi = document.getElementById('footinfo');
      if (fi && h.ok) {
        fi.textContent = `　·　周线面板 ${h.T} 根 × ${h.N} 只 · 区间标定 ${h.band_z} 档`;
      }
    } catch (e2) {}
  } catch (e) {
    $('#result').innerHTML = `<div class="err">${esc(e.message)}</div>`;
  }
})();
