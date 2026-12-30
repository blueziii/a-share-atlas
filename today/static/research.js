'use strict';
/* ============================================================
   A股图鉴 · 我的研究（V1.0）
   只读 localStorage：自选股 / 个股观察记录 / 历史分析记录
   ============================================================ */
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const K_WATCH = 'atlas_stock_watch_v1';
const K_NOTES = 'atlas_stock_notes_v1';
const K_SAVED = 'ssim_saved_v1';

function readArr(key) {
  try {
    const a = JSON.parse(localStorage.getItem(key) || '[]');
    return Array.isArray(a) ? a.filter(Boolean) : [];
  } catch (e) { return []; }
}
function writeArr(key, arr) { try { localStorage.setItem(key, JSON.stringify(arr)); } catch (e) {} }
function toast(msg) {
  const t = $('#toast'); if (!t) return;
  t.textContent = msg; t.classList.add('on');
  clearTimeout(toast._tm); toast._tm = setTimeout(() => t.classList.remove('on'), 2000);
}
function fpct(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : (Number(x) > 0 ? '+' : '') + Number(x).toFixed(nd) + '%'; }
function fnum(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : Number(x).toFixed(nd); }
function cls(x) { return x == null ? '' : (x > 0 ? 'up' : x < 0 ? 'down' : ''); }
function fmtTime(iso) {
  if (!iso) return '';
  try { return new Date(iso).toLocaleString('zh-CN', { hour12: false }); } catch (e) { return String(iso).slice(0, 16).replace('T', ' '); }
}
function pname(p) { return ({ d: '日线', w: '周线', m: '月线' })[p] || p || '—'; }

let WQ = {};

function renderCounts() {
  const el = $('#rCounts'); if (!el) return;
  const w = readArr(K_WATCH).length, n = readArr(K_NOTES).length, s = readArr(K_SAVED).length;
  el.innerHTML = `<span><b>${w}</b> 只自选</span><span><b>${n}</b> 条观察记录</span><span><b>${s}</b> 条分析档案</span>`;
}

function renderWatch() {
  const box = $('#rWatch'); if (!box) return;
  const list = readArr(K_WATCH);
  if (!list.length) {
    box.innerHTML = '<div class="warn">还没有自选。去 <a href="/stock/">看股</a> 打开一只股票，点名称旁的「☆ 加自选」。</div>';
    return;
  }
  box.innerHTML = list.map(x => {
    const q = WQ[x.code] || {};
    const price = q.price != null ? q.price : x.price;
    const chg = q.chg_pct != null ? q.chg_pct : x.chg_pct;
    const r20 = q.ret20 != null ? q.ret20 : x.ret20;
    const name = q.name || x.name || x.code;
    return `<div class="r-item" data-code="${esc(x.code)}">
      <a class="r-main" href="/stock/?code=${encodeURIComponent(x.code)}&period=d" title="去「看股」看 ${esc(name)}">
        <span class="r-name">${esc(name)}<small>${esc(String(x.code).replace(/^us/i, ''))}</small></span>
        <span class="r-quote"><b>${fnum(price, 2)}</b><i class="${cls(chg)}">${fpct(chg)}</i>
          <em>20日 <span class="${cls(r20)}">${fpct(r20)}</span></em></span>
      </a>
      <button type="button" class="r-del" data-del="${esc(x.code)}" aria-label="从自选移除 ${esc(name)}" title="从自选移除">×</button>
    </div>`;
  }).join('');
}

async function refreshQuotes() {
  const list = readArr(K_WATCH);
  const note = $('#rQuoteNote');
  if (!list.length) { if (note) note.textContent = ''; return; }
  if (note) note.textContent = '刷新中…';
  try {
    const r = await fetch('/stock/api/quotes?codes=' + encodeURIComponent(list.map(x => x.code).join(',')), { cache: 'no-store' });
    const j = await r.json();
    if (!j || !j.ok) throw new Error('quotes');
    (j.quotes || []).forEach(q => { WQ[q.code] = q; });
    const next = list.map(x => Object.assign({}, x, WQ[x.code] ? {
      name: WQ[x.code].name || x.name, price: WQ[x.code].price, chg_pct: WQ[x.code].chg_pct,
      ret20: WQ[x.code].ret20, date: WQ[x.code].date
    } : {}));
    writeArr(K_WATCH, next);
    if (note) note.textContent = '已更新 · ' + new Date().toLocaleTimeString('zh-CN', { hour12: false });
    renderWatch();
  } catch (e) {
    if (note) note.textContent = '刷新失败（需要主站 /stock/ 服务在线）';
  }
}

function renderNotes() {
  const box = $('#rNotes'); if (!box) return;
  const list = readArr(K_NOTES).slice().sort((a, b) => String(b.at || '').localeCompare(String(a.at || '')));
  if (!list.length) {
    box.innerHTML = '<div class="warn">还没有观察记录。去 <a href="/stock/">看股</a> 打开一只股票，在「我的观察」里记一笔：当时看到了什么、为什么放进自选。</div>';
    return;
  }
  box.innerHTML = list.map((n, i) => `<div class="r-item r-note">
      <div class="r-note-body">
        <div class="r-note-top"><a href="/stock/?code=${encodeURIComponent(n.code)}&period=d"><b>${esc(n.name || n.code)}</b><small>${esc(String(n.code || '').replace(/^us/i, ''))}</small></a>
          <time>${esc(fmtTime(n.at))}</time></div>
        <p>${esc(n.text || '')}</p>
      </div>
      <button type="button" class="r-del" data-ndel="${esc(n.id || i)}" aria-label="删除这条观察记录" title="删除">×</button>
    </div>`).join('');
}

function renderSaved() {
  const box = $('#rSaved'); if (!box) return;
  const list = readArr(K_SAVED);
  if (!list.length) {
    box.innerHTML = '<div class="warn">还没有分析档案。去 <a href="/compare/">形态对比</a> 选一段走势，在结果里点「存入档案」。</div>';
    return;
  }
  box.innerHTML = list.map(m => {
    const q = new URLSearchParams({
      code: m.code || '', period: m.period || 'w', i0: m.i0, i1: m.i1, H: m.H
    }).toString();
    return `<div class="r-item r-saved">
      <div class="r-saved-body">
        <div class="r-note-top"><b>${esc(m.name || m.code)}</b><small>${esc(String(m.code || '').replace(/^us/i, ''))} · ${esc(pname(m.period))} · 看未来 ${esc(m.H)}</small>
          <time>${esc(fmtTime(m.savedAt))}</time></div>
        <div class="r-saved-figs">
          <span>比对窗口 <b>${esc(m.date0 || '')} → ${esc(m.date1 || '')}</b></span>
          <span>80% 区间 <b>${m.lo == null ? '—' : fpct(m.lo, 0)} ~ ${m.hi == null ? '—' : fpct(m.hi, 0)}</b></span>
          <span>覆盖 <b>${m.cov == null ? '—' : Number(m.cov).toFixed(1) + '%'}</b></span>
          <span>波动 <b>${m.vol == null ? '—' : Number(m.vol).toFixed(1) + '%'}</b></span>
        </div>
        <a class="btn btn-ghost btn-sm" href="/compare/?${q}">打开对照 →</a>
      </div>
      <button type="button" class="r-del" data-sdel="${esc(m.id)}" aria-label="删除这条分析档案" title="删除">×</button>
    </div>`;
  }).join('');
}

function bind() {
  const w = $('#rWatch');
  if (w) w.addEventListener('click', e => {
    const b = e.target.closest('[data-del]'); if (!b) return;
    const code = b.getAttribute('data-del');
    writeArr(K_WATCH, readArr(K_WATCH).filter(x => x.code !== code));
    delete WQ[code]; renderWatch(); renderCounts(); toast('已从自选移除');
  });
  const n = $('#rNotes');
  if (n) n.addEventListener('click', e => {
    const b = e.target.closest('[data-ndel]'); if (!b) return;
    const id = b.getAttribute('data-ndel');
    writeArr(K_NOTES, readArr(K_NOTES).filter((x, i) => String(x.id || i) !== id));
    renderNotes(); renderCounts(); toast('已删除这条观察记录');
  });
  const s = $('#rSaved');
  if (s) s.addEventListener('click', e => {
    const b = e.target.closest('[data-sdel]'); if (!b) return;
    const id = b.getAttribute('data-sdel');
    writeArr(K_SAVED, readArr(K_SAVED).filter(x => String(x.id) !== id));
    renderSaved(); renderCounts(); toast('已删除这条分析档案');
  });
  const qb = $('#rQuoteBtn');
  if (qb) qb.addEventListener('click', refreshQuotes);
}

function initThemeToggle() {
  var rootEl = document.documentElement;
  var btn = document.getElementById('themeToggle');
  if (!btn) return;
  function label() {
    var light = rootEl.getAttribute('data-theme') === 'light';
    btn.textContent = light ? '☾ 深色' : '☀ 白色';
    btn.setAttribute('aria-pressed', light ? 'true' : 'false');
  }
  label();
  btn.addEventListener('click', function () {
    var next = rootEl.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    try { localStorage.setItem('atlas-theme', next); } catch (e) {}
    if (next === 'light') rootEl.setAttribute('data-theme', 'light');
    else rootEl.removeAttribute('data-theme');
    location.reload();
  });
}

renderCounts();
renderWatch();
renderNotes();
renderSaved();
bind();
initThemeToggle();
refreshQuotes();
