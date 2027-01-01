'use strict';
/* ============================================================
   A股图鉴 · 我的研究（P4）
   01 自选股摘要（→ 我的关注）· 02 全部个股研究记录 · 03 历史分析记录 · 04 备份与恢复
   数据：atlas-watch.js（AtlasWatch：atlas_watch_v2 / atlas_records_v2 / ssim_saved_v1）
   ============================================================ */
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const K_SAVED = 'ssim_saved_v1';
const AW = window.AtlasWatch || null;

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
  clearTimeout(toast._tm); toast._tm = setTimeout(() => t.classList.remove('on'), 2400);
}
function fpct(x, nd = 2) { return x == null || !Number.isFinite(Number(x)) ? '—' : (Number(x) > 0 ? '+' : '') + Number(x).toFixed(nd) + '%'; }
function fmtTime(iso) {
  if (!iso) return '';
  try { return new Date(iso).toLocaleString('zh-CN', { hour12: false }); } catch (e) { return String(iso).slice(0, 16).replace('T', ' '); }
}
function pname(p) { return ({ d: '日线', w: '周线', m: '月线' })[p] || p || '—'; }

/* ---------------- 计数 ---------------- */
function renderCounts() {
  const el = $('#rCounts'); if (!el) return;
  const w = AW ? AW.total() : 0, n = AW ? AW.records().length : 0, s = readArr(K_SAVED).length;
  el.innerHTML = `<span><b>${w}</b> 只自选</span><span><b>${n}</b> 条研究记录</span><span><b>${s}</b> 条分析档案</span>`;
}

/* ---------------- 01 自选股摘要 ---------------- */
function renderWatchSummary() {
  const box = $('#rWatch'); if (!box) return;
  if (!AW) { box.innerHTML = '<div class="warn">关注组件未载入（atlas-watch.js 缺失）。</div>'; return; }
  const gs = AW.groups();
  const total = AW.total();
  const chips = gs.map(g => `<span class="r-wg-chip">${esc(g.name)} <b>${g.codes.length}</b></span>`).join('');
  if (!total) {
    box.innerHTML = `<div class="r-wg-empty">
      <p>还没有自选股。去 <a href="/watch">我的关注</a> 搜一只股票加进来，或在 <a href="/home">A股·今日</a> 涨跌榜、<a href="/stock/">看股</a>、<a href="/compare/">形态对比</a> 的个股行点 ☆。</p>
      <p><a class="btn btn-accent btn-sm" href="/watch">去「我的关注」添加 →</a></p></div>`;
    return;
  }
  box.innerHTML = `<div class="r-wg-chips">${chips}</div>
    <div class="r-wg-act"><a class="btn btn-accent btn-sm" href="/watch">打开「我的关注」→</a>
    <span class="hint">共 ${total} 只 · 行情、分组、排序、研究记录都在那一页</span></div>`;
}

/* ---------------- 02 全部个股观察记录（研究记录时间线） ---------------- */
function renderNotes() {
  const box = $('#rNotes'); if (!box) return;
  if (!AW) { box.innerHTML = '<div class="warn">研究记录组件未载入。</div>'; return; }
  const list = AW.allRecords();
  if (!list.length) {
    box.innerHTML = '<div class="warn">还没有研究记录。去 <a href="/watch">我的关注</a> 或 <a href="/stock/">看股</a> 打开一只股票，在「研究记录 / 我的观察」里记一笔：为什么关注、看到了什么、需要注意什么。</div>';
    return;
  }
  box.innerHTML = list.map(n => `<div class="r-item r-note">
      <div class="r-note-body">
        <div class="r-note-top"><a href="/watch?code=${encodeURIComponent(n.code)}"><b>${esc(n.name || n.code)}</b><small>${esc(String(n.code || '').replace(/^us/i, ''))}</small></a>
          ${(n.tags || []).map(t => `<i class="wtag">${esc(AW.tagLabel(t))}</i>`).join('')}
          <time>${esc(fmtTime(n.at))}${n.upd ? ' · 修改于 ' + esc(fmtTime(n.upd)) : ''}</time></div>
        ${n.ann ? `<div class="r-note-ann">关联公告：<a href="${esc(n.ann.url || '#')}" target="_blank" rel="noopener">${esc(n.ann.title || '')}</a>${n.ann.date ? ' · ' + esc(n.ann.date) : ''}</div>` : ''}
        <p>${esc(n.text || '')}</p>
        <div class="r-note-acts"><a href="/watch?code=${encodeURIComponent(n.code)}">去「我的关注」看这只 →</a></div>
      </div>
      <button type="button" class="r-del" data-ndel="${esc(n.id)}" aria-label="删除这条研究记录" title="删除">×</button>
    </div>`).join('');
}

/* ---------------- 03 历史分析记录（形态对比档案） ---------------- */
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

/* ---------------- 04 备份 / 恢复 ---------------- */
function stamp() {
  const d = new Date(), p = n => (n < 10 ? '0' + n : '' + n);
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes());
}
function doExport() {
  if (!AW) return;
  try {
    const obj = AW.exportObject();
    const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'atlas-backup-' + stamp() + '.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    const note = $('#bkExportNote');
    if (note) note.textContent = '已导出：' + obj.watch.groups.reduce((n, g) => n + g.codes.length, 0) + ' 只关注 · ' + obj.records.length + ' 条研究记录 · ' + (obj.saved || []).length + ' 条历史分析';
    toast('已导出备份 JSON');
  } catch (e) { toast('导出失败：' + e.message); }
}
function doImport(file) {
  if (!AW || !file) return;
  const note = $('#bkNote');
  const reader = new FileReader();
  reader.onload = function () {
    let obj = null;
    try { obj = JSON.parse(String(reader.result || '')); } catch (e) { if (note) note.textContent = '不是有效的 JSON 文件'; toast('不是有效的 JSON 文件'); return; }
    const v = AW.validateBackup(obj);
    if (!v.ok) { if (note) note.textContent = v.why; toast(v.why); return; }
    const gs = (obj.watch.groups || []);
    const stocks = gs.reduce((n, g) => n + ((g && g.codes) || []).length, 0);
    const recs = (obj.records || []).length;
    const sv = Array.isArray(obj.saved) ? obj.saved.length : 0;
    const msg = '用这个备份覆盖当前数据？\n\n备份里：' + gs.length + ' 个分组 · ' + stocks + ' 只关注 · ' + recs + ' 条研究记录 · ' + sv + ' 条历史分析'
      + '\n导出时间：' + (obj.exportedAt ? fmtTime(obj.exportedAt) : '—')
      + '\n\n当前的自选分组与研究记录会被覆盖。';
    if (!window.confirm(msg)) return;
    const r = AW.importObject(obj);
    if (!r.ok) { if (note) note.textContent = r.why || '导入失败'; return; }
    if (note) note.textContent = '已恢复：' + r.groups + ' 个分组 · ' + r.stocks + ' 只关注 · ' + r.records + ' 条研究记录';
    toast('已从备份恢复');
    setTimeout(() => location.reload(), 500);
  };
  reader.onerror = function () { if (note) note.textContent = '读取文件失败'; };
  reader.readAsText(file, 'utf-8');
}

/* ---------------- 绑定 ---------------- */
function bind() {
  const w = $('#rWatch');
  if (w) w.addEventListener('click', e => { if (e.target.closest('a')) return; });
  const n = $('#rNotes');
  if (n) n.addEventListener('click', e => {
    const b = e.target.closest('[data-ndel]'); if (!b) return;
    if (!AW) return;
    const id = b.getAttribute('data-ndel');
    if (!window.confirm('删除这条研究记录？')) return;
    AW.deleteRecord(id);
    renderNotes(); renderCounts(); toast('已删除这条研究记录');
  });
  const s = $('#rSaved');
  if (s) s.addEventListener('click', e => {
    const b = e.target.closest('[data-sdel]'); if (!b) return;
    const id = b.getAttribute('data-sdel');
    writeArr(K_SAVED, readArr(K_SAVED).filter(x => String(x.id) !== id));
    renderSaved(); renderCounts(); toast('已删除这条分析档案');
  });
  const ex = $('#bkExport');
  if (ex) ex.addEventListener('click', doExport);
  const fi = $('#bkFile');
  if (fi) fi.addEventListener('change', e => {
    const f = e.target.files && e.target.files[0];
    if (f) doImport(f);
    e.target.value = '';
  });
}

function initThemeToggle() {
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
}

renderCounts();
renderWatchSummary();
renderNotes();
renderSaved();
bind();
initThemeToggle();
window.addEventListener('storage', () => { if (AW) AW.reload(); renderCounts(); renderWatchSummary(); renderNotes(); renderSaved(); });
