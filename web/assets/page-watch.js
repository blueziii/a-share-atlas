/* ==========================================================================
   A股图鉴 · v4 正式前端 — 我的自选（Step 4）
   存储：本机 localStorage atlas3_*（分组/记录/已读/行情缓存），旧键幂等迁移不删。
   数据：/stock/api/quotes | stocks | announce/digest；档案读 ssim_saved_v1。
   ========================================================================== */
(function (global) {
  'use strict';
  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc, safeUrl = UI.safeUrl;
  var API = '/stock/api';
  var K_WATCH = 'atlas3_watch', K_RECORDS = 'atlas3_records', K_ANN = 'atlas3_ann_read', K_QUOTES = 'atlas3_quotes';
  var K_ARCH = 'ssim_saved_v1';
  var OLD = { watch: 'atlas_watch_v2', records: 'atlas_records_v2', flat: 'atlas_stock_watch_v1', notes: 'atlas_stock_notes_v1', ann: 'atlas_ann_read_v1', quotes: 'atlas_watch_quotes_v1' };
  var MAX_GROUPS = 12, MAX_STOCKS = 80;
  var TAGS = ['为什么关注', '当前观察', '数据事实', '风险', '复检条件', '后续跟踪'];
  var SORTS = [{ key: 'chg', label: '当日涨跌' }, { key: 'ret5', label: '5日' }, { key: 'ret20', label: '20日' }, { key: 'amt', label: '成交额' }, { key: 'name', label: '名称' }];

  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function lsSetOrToast(k, v) {
    if (lsSet(k, v)) return true;
    UI.toast('保存失败（存储空间不足或被浏览器禁用），本次改动未持久化');
    return false;
  }
  function lsJSON(k, fb) { try { var v = JSON.parse(lsGet(k)); return v == null ? fb : v; } catch (e) { return fb; } }
  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function pct(v) { return finite(v) ? (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%' : '—'; }
  function cls(v) { return !finite(v) ? 'flat' : v > 0 ? 'up' : v < 0 ? 'down' : 'flat'; }
  function uid(p) { return p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function nowISO() { return new Date().toISOString(); }
  function marketOf(c) { return String(c).indexOf('us') === 0 ? 'us' : 'cn'; }
  function get(p) { return fetch(p, { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).catch(function (e) { return { ok: false, error: String(e) }; }); }

  /* ---------- 迁移（幂等，旧键不删） ---------- */
  function freshWatch() {
    return { v: 3, groups: [
      { id: 'g_focus', name: '重点关注', codes: [] },
      { id: 'g_long', name: '长期观察', codes: [] },
      { id: 'g_short', name: '短期观察', codes: [] }
    ], meta: {}, view: { group: 'g_focus', sort: 'chg' } };
  }
  function cleanWatch(w) {
    if (!w || !Array.isArray(w.groups) || !w.groups.length) return null;
    var out = freshWatch(); out.groups = []; out.meta = w.meta || {};
    w.groups.slice(0, MAX_GROUPS).forEach(function (g) {
      if (!g || !g.name) return;
      out.groups.push({ id: String(g.id || uid('g')), name: String(g.name).slice(0, 20), codes: (g.codes || []).filter(function (c) { return typeof c === 'string'; }).slice(0, MAX_STOCKS) });
    });
    if (!out.groups.length) return null;
    out.view = { group: (w.view || {}).group || out.groups[0].id, sort: (w.view || {}).sort || 'chg' };
    if (!out.groups.some(function (g) { return g.id === out.view.group; })) out.view.group = out.groups[0].id;
    return out;
  }
  function migrate() {
    var report = [];
    if (!lsGet(K_WATCH)) {
      var w = cleanWatch(lsJSON(OLD.watch, null));
      if (!w) {
        w = freshWatch();
        var flat = lsJSON(OLD.flat, []);
        if (Array.isArray(flat)) flat.forEach(function (x) {
          if (!x || !x.code || w.meta[x.code] || Object.keys(w.meta).length >= MAX_STOCKS) return;
          w.groups[0].codes.push(String(x.code));
          w.meta[String(x.code)] = { name: String(x.name || x.code), market: x.market === 'us' ? 'us' : marketOf(x.code), added: x.added || nowISO() };
        });
        report.push('旧扁平自选 → atlas3_watch');
      } else report.push('atlas_watch_v2 → atlas3_watch');
      lsSet(K_WATCH, JSON.stringify(w));
    }
    if (!lsGet(K_RECORDS)) {
      var rec = lsJSON(OLD.records, null);
      if (!Array.isArray(rec)) {
        rec = [];
        var notes = lsJSON(OLD.notes, []);
        if (Array.isArray(notes)) notes.forEach(function (n) {
          if (!n || typeof n.text !== 'string') return;
          rec.push({ id: String(n.id || uid('r')), code: String(n.code || ''), name: String(n.name || ''), text: n.text, tags: Array.isArray(n.tags) ? n.tags : [], at: n.at || nowISO(), upd: null });
        });
        report.push('旧观察记录 → atlas3_records');
      } else report.push('atlas_records_v2 → atlas3_records');
      lsSet(K_RECORDS, JSON.stringify(rec));
    }
    if (!lsGet(K_ANN) && lsGet(OLD.ann)) { lsSet(K_ANN, lsGet(OLD.ann)); report.push('已读标记 → atlas3_ann_read'); }
    if (!lsGet(K_QUOTES) && lsGet(OLD.quotes)) { lsSet(K_QUOTES, lsGet(OLD.quotes)); report.push('行情缓存 → atlas3_quotes'); }
    return report;
  }

  function loadWatch() { return cleanWatch(lsJSON(K_WATCH, null)) || freshWatch(); }
  function saveWatch(w) { return lsSetOrToast(K_WATCH, JSON.stringify(w)); }
  function loadRecords() { var r = lsJSON(K_RECORDS, []); return Array.isArray(r) ? r : []; }
  function saveRecords(r) { return lsSetOrToast(K_RECORDS, JSON.stringify(r)); }
  function loadAnnRead() { var m = lsJSON(K_ANN, {}); return m && typeof m === 'object' && !Array.isArray(m) ? m : {}; }
  function saveAnnRead(m) { return lsSetOrToast(K_ANN, JSON.stringify(m)); }

  function build() {
    var report = migrate();
    var W = loadWatch();
    var state = { quotes: {}, stocks: [], editing: null, annItems: [] };
    var listSeq = 0;   // renderList 竞态守卫
    $('#wMigrateNote').innerHTML = report.length
      ? '<b>已迁移</b>：' + esc(report.join('；')) + '。旧键保留不删；可导出备份。'
      : '<b>无需迁移</b>：atlas3_* 已存在（幂等）。旧键保留不删。';

    function allCodes() { var s = []; W.groups.forEach(function (g) { g.codes.forEach(function (c) { if (s.indexOf(c) < 0) s.push(c); }); }); return s; }
    function curGroup() { return W.groups.filter(function (g) { return g.id === W.view.group; })[0] || W.groups[0]; }

    function refreshMeta() {
      $('#wGroupCount').textContent = W.groups.length + ' / ' + MAX_GROUPS;
      $('#wStockCount').textContent = allCodes().length + ' / ' + MAX_STOCKS;
      $('#wRecordCount').textContent = loadRecords().length;
      var rail = $('#railStatus'); if (rail) rail.textContent = '我的自选 · ' + allCodes().length + ' 只 · 本机存储';
      var chip = $('#asofChip'); if (chip && chip.textContent === '数据加载中…') chip.textContent = '本机存储 · 不上传';
      $('#wHeadPills').innerHTML =
        '<span class="chip accent">本机存储 · 不上传</span>' +
        '<span class="chip">分组 ≤' + MAX_GROUPS + ' · 自选 ≤' + MAX_STOCKS + '</span>' +
        '<span class="chip">旧键幂等迁移 · 不删</span>';
    }

    /* ---------- 分组 tabs + 列表 ---------- */
    function renderTabs() {
      $('#wGroupTabs').innerHTML = W.groups.map(function (g) {
        return '<button type="button" role="tab" data-g="' + esc(g.id) + '" class="' + (g.id === W.view.group ? 'on' : '') + '">' + esc(g.name) + ' (' + g.codes.length + ')</button>';
      }).join('') + '<button type="button" data-gdel="' + esc(W.view.group) + '" title="删除当前分组" style="margin-left:auto;color:var(--ink-4)">删除组</button>';
      $$('#wGroupTabs [data-g]').forEach(function (b) { b.addEventListener('click', function () { W.view.group = b.dataset.g; saveWatch(W); renderTabs(); renderList(); }); });
      var del = $('#wGroupTabs [data-gdel]');
      if (del) del.addEventListener('click', function () {
        if (W.groups.length <= 1) { UI.toast('至少保留一个分组'); return; }
        W.groups = W.groups.filter(function (g) { return g.id !== W.view.group; });
        W.view.group = W.groups[0].id; saveWatch(W); renderTabs(); renderList(); refreshMeta();
      });
    }
    function renderList() {
      var g = curGroup(), codes = g.codes.slice();
      var gid = g.id, my = ++listSeq;   // 只认最后一次请求；移除操作按分组 id 在执行时重解析
      $('#wListBadge').textContent = g.name + ' · ' + codes.length + ' 只';
      if (!codes.length) { $('#wList').innerHTML = '<div class="ui-empty">该分组还没有自选 · 用上方搜索加自选</div>'; $('#wListNote').textContent = '—'; return; }
      get(API + '/quotes?codes=' + encodeURIComponent(codes.join(','))).then(function (Q) {
        if (my !== listSeq) return;   // 已切组/切排序，丢弃旧响应
        var map = {}; ((Q && Q.quotes) || []).forEach(function (q) { map[q.code] = q; state.quotes[q.code] = q; });
        if (Q && Q.quotes && Q.quotes[0]) {
          $('#wQuoteDate').textContent = Q.quotes[0].date || '—';
          var chip = $('#asofChip'); if (chip) chip.textContent = '行情 ' + (Q.quotes[0].date || '—');
        }
        var rows = codes.map(function (c) { return map[c] || { code: c, name: (W.meta[c] || {}).name || c }; });
        var s = W.view.sort;
        rows.sort(function (a, b) {
          if (s === 'name') return String(a.name || '').localeCompare(String(b.name || ''), 'zh');
          var k = s === 'chg' ? 'chg_pct' : s === 'amt' ? 'amt_yi' : s;
          return (finite(b[k]) ? b[k] : -1e9) - (finite(a[k]) ? a[k] : -1e9);
        });
        UI.table('#wList', [
          { key: 'name', label: '股票', fmt: function (v, r) { return '<a href="/stock/?code=' + encodeURIComponent(r.code || '') + '">' + esc(v || r.code) + '</a>'; } },
          { key: 'code', label: '代码' },
          { key: 'price', label: '价格', fmt: function (v) { return num(v, 2); } },
          { key: 'chg_pct', label: '当日', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
          { key: 'ret5', label: '5日', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
          { key: 'ret20', label: '20日', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
          { key: 'industry', label: '行业' },
          { key: 'amt_yi', label: '成交额(亿)', fmt: function (v) { return num(v, 1); } },
          { key: 'act', label: '操作', fmt: function (v, r) { return '<button type="button" class="btn ghost" data-rec="' + esc(r.code) + '" style="padding:2px 7px;font-size:11px">记录</button> <button type="button" class="btn ghost" data-rm="' + esc(r.code) + '" style="padding:2px 7px;font-size:11px">移除</button>'; } }
        ], rows, g.name + ' · 行情快照非收盘');
        $('#wListNote').textContent = '排序：' + (SORTS.filter(function (x) { return x.key === s; })[0] || {}).label;
        $$('#wList [data-rm]').forEach(function (b) { b.addEventListener('click', function () {
          // 按渲染时所属分组 id 重解析，不用闭包旧 g（导入备份后 W.groups 已是新数组）
          var target = W.groups.filter(function (x) { return x.id === gid; })[0];
          if (!target) { UI.toast('该分组已不存在，列表已刷新'); renderTabs(); renderList(); return; }
          target.codes = target.codes.filter(function (c) { return c !== b.dataset.rm; });
          saveWatch(W); renderTabs(); renderList(); refreshMeta();
        }); });
        $$('#wList [data-rec]').forEach(function (b) { b.addEventListener('click', function () {
          $('#wRecCode').value = b.dataset.rec; openEditor(null); renderRecords();
          $('#sec-records').scrollIntoView({ behavior: 'smooth' });
        }); });
      });
    }

    /* ---------- 搜索加自选 ---------- */
    get(API + '/stocks').then(function (S) { state.stocks = (S && (S.stocks || S.rows)) || []; });
    $('#wQ').addEventListener('input', function () {
      var q = this.value.trim(), box = $('#wSug');
      if (!q) { box.style.display = 'none'; return; }
      var hits = state.stocks.filter(function (s) { return s.code.indexOf(q) >= 0 || (s.name || '').indexOf(q) >= 0; }).slice(0, 8);
      box.style.display = hits.length ? 'block' : 'none';
      box.innerHTML = hits.map(function (s) { return '<li data-add="' + esc(s.code) + '" data-name="' + esc(s.name || s.code) + '" style="padding:6px 8px;cursor:pointer;border-bottom:1px solid var(--line-2);font-size:12.5px"><b>' + esc(s.name || s.code) + '</b> <span style="color:var(--ink-4)">' + esc(s.code) + '</span> · 加入当前组</li>'; }).join('');
      $$('#wSug li').forEach(function (li) { li.addEventListener('click', function () { addStock(li.dataset.add, li.dataset.name); box.style.display = 'none'; $('#wQ').value = ''; }); });
    });
    function addStock(code, name) {
      if (allCodes().indexOf(code) >= 0) { UI.toast('已在自选里'); return; }
      if (allCodes().length >= MAX_STOCKS) { UI.toast('自选已达上限 ' + MAX_STOCKS); return; }
      curGroup().codes.push(code);
      W.meta[code] = { name: name || code, market: marketOf(code), added: nowISO() };
      saveWatch(W); renderTabs(); renderList(); refreshMeta(); renderRecSelect();
      UI.toast('已加入「' + curGroup().name + '」');
    }
    $('#wAddGroup').addEventListener('click', function () {
      if (W.groups.length >= MAX_GROUPS) { UI.toast('分组已达上限 ' + MAX_GROUPS); return; }
      var name = prompt('新分组名称（≤20字）'); if (!name) return;
      W.groups.push({ id: uid('g'), name: name.slice(0, 20), codes: [] });
      W.view.group = W.groups[W.groups.length - 1].id; saveWatch(W); renderTabs(); renderList(); refreshMeta();
    });
    UI.seg('#wSort', SORTS, function (k) { W.view.sort = k; saveWatch(W); renderList(); }, W.view.sort);

    /* ---------- 记录 ---------- */
    function renderRecSelect() {
      var codes = allCodes();
      $('#wRecCode').innerHTML = '<option value="all">全部股票</option>' + codes.map(function (c) { return '<option value="' + esc(c) + '">' + esc((W.meta[c] || {}).name || c) + '</option>'; }).join('');
    }
    function renderRecords() {
      var sel = $('#wRecCode').value || 'all';
      var rec = loadRecords().filter(function (r) { return sel === 'all' || r.code === sel; })
        .sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
      $('#wRecords').innerHTML = rec.length ? rec.map(function (r) {
        return '<div style="border-left:2px solid var(--accent);padding:8px 12px;margin:8px 0;background:var(--surface-2);border-radius:0 6px 6px 0">' +
          '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><b style="font-size:13px">' + esc(r.name || r.code) + '</b>' +
          '<span style="color:var(--ink-4);font-size:11px">' + esc(r.code) + ' · ' + esc(String(r.at).slice(0, 16).replace('T', ' ')) + (r.upd ? ' · 改 ' + esc(String(r.upd).slice(0, 10)) : '') + '</span>' +
          (r.tags || []).map(function (t) { return '<span class="chip accent" style="font-size:10px">' + esc(t) + '</span>'; }).join('') +
          '<span style="flex:1"></span><button type="button" class="btn ghost" data-edit="' + esc(r.id) + '" style="padding:2px 7px;font-size:11px">改</button>' +
          '<button type="button" class="btn ghost" data-del="' + esc(r.id) + '" style="padding:2px 7px;font-size:11px">删</button></div>' +
          '<p style="font-size:12.5px;margin:6px 0 0;white-space:pre-wrap">' + esc(r.text) + '</p>' +
          (r.ann ? '<p style="font-size:11px;color:var(--ink-4);margin:4px 0 0">关联公告：<a href="' + esc(safeUrl(r.ann.url)) + '" target="_blank" rel="noopener">' + esc(r.ann.title) + '</a></p>' : '') +
          '</div>';
      }).join('') : '<div class="ui-empty">还没有记录 · 点「+ 写记录」</div>';
      $$('#wRecords [data-edit]').forEach(function (b) { b.addEventListener('click', function () { openEditor(loadRecords().filter(function (r) { return r.id === b.dataset.edit; })[0]); }); });
      $$('#wRecords [data-del]').forEach(function (b) { b.addEventListener('click', function () {
        saveRecords(loadRecords().filter(function (r) { return r.id !== b.dataset.del; })); renderRecords(); refreshMeta();
      }); });
      $('#wRecordCount').textContent = loadRecords().length;
    }
    function openEditor(rec) {
      state.editing = rec || null;
      $('#wRecEditor').hidden = false;
      $('#wRecEditorTitle').textContent = rec ? '改记录 · ' + (rec.name || rec.code) : '写记录 · ' + ($('#wRecCode').value === 'all' ? '选一只股票' : $('#wRecCode').value);
      $('#wRecText').value = rec ? rec.text : '';
      $('#wRecTags').innerHTML = TAGS.map(function (t) {
        var on = rec && (rec.tags || []).indexOf(t) >= 0;
        return '<label class="chip' + (on ? ' accent' : '') + '" style="cursor:pointer"><input type="checkbox" data-tag="' + esc(t) + '"' + (on ? ' checked' : '') + ' style="margin-right:4px">' + esc(t) + '</label>';
      }).join('');
    }
    $('#wRecAdd').addEventListener('click', function () { openEditor(null); });
    $('#wRecCancel').addEventListener('click', function () { $('#wRecEditor').hidden = true; state.editing = null; });
    $('#wRecCode').addEventListener('change', renderRecords);
    $('#wRecSave').addEventListener('click', function () {
      var text = $('#wRecText').value.trim();
      if (!text) { UI.toast('记录内容不能为空'); return; }
      var code = state.editing ? state.editing.code : $('#wRecCode').value;
      if (!code || code === 'all') { UI.toast('先选一只股票'); return; }
      var tags = $$('#wRecTags input:checked').map(function (i) { return i.dataset.tag; });
      var rec = loadRecords();
      if (state.editing) {
        rec = rec.map(function (r) { return r.id === state.editing.id ? Object.assign({}, r, { text: text, tags: tags, upd: nowISO() }) : r; });
      } else {
        rec.unshift({ id: uid('r'), code: code, name: (W.meta[code] || {}).name || code, text: text, tags: tags, at: nowISO(), upd: null });
      }
      var okSave = saveRecords(rec);
      $('#wRecEditor').hidden = true; state.editing = null; renderRecords(); refreshMeta();
      if (okSave) UI.toast('记录已保存（本机）');
    });

    /* ---------- 公告 ---------- */
    function renderAnn() {
      var codes = allCodes();
      if (!codes.length) { $('#wAnn').innerHTML = '<div class="ui-empty">先加自选再看公告</div>'; return; }
      get(API + '/announce/digest?codes=' + encodeURIComponent(codes.join(',')) + '&limit=80&days=180').then(function (D) {
        var items = (D && D.items) || []; state.annItems = items;
        var read = loadAnnRead();
        var unread = items.filter(function (i) { return !read[i.id]; }).length;
        $('#wAnnBadge').textContent = items.length + ' 条 · 未读 ' + unread;
        $('#wAnn').innerHTML = items.length ? items.map(function (i) {
          return '<div style="display:flex;gap:8px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--line-2);font-size:12.5px">' +
            '<span class="chip' + (read[i.id] ? '' : ' amber') + '" style="font-size:10px;flex:none">' + esc(i.category_cn || i.category || '公告') + '</span>' +
            '<div style="flex:1"><a href="' + esc(safeUrl(i.page_url)) + '" target="_blank" rel="noopener">' + esc(i.title || '') + '</a>' +
            '<div style="color:var(--ink-4);font-size:11px">' + esc(i.name || i.code) + ' · ' + esc(String(i.published_at || '').slice(0, 10)) + '</div></div>' +
            '<button type="button" class="btn ghost" data-read="' + esc(i.id) + '" style="padding:2px 7px;font-size:11px;flex:none">' + (read[i.id] ? '已读' : '标已读') + '</button></div>';
        }).join('') : '<div class="ui-empty">近 180 天暂无重要公告</div>';
        $$('#wAnn [data-read]').forEach(function (b) { b.addEventListener('click', function () {
          var m = loadAnnRead(); m[b.dataset.read] = 1; saveAnnRead(m); renderAnn();
        }); });
      });
    }

    /* ---------- 历史分析档案 ---------- */
    function renderArch() {
      var raw = lsJSON(K_ARCH, []); var list = Array.isArray(raw) ? raw : (raw.list || []);
      $('#wArchBadge').textContent = list.length + ' 条';
      $('#wArch').innerHTML = list.length ? list.map(function (r, i) {
        return '<div style="display:flex;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line-2);font-size:12.5px">' +
          '<b>' + esc(r.name || r.code || '分析') + '</b><span style="color:var(--ink-4);font-size:11px">' + esc(r.code || '') + ' · ' + esc(r.period || '') + ' · ' + esc(String(r.at || r.saved_at || '').slice(0, 10)) + '</span>' +
          '<span style="flex:1"></span><a class="btn ghost" style="padding:2px 7px;font-size:11px" href="/research/patterns?code=' + encodeURIComponent(r.code || '') + '&period=' + encodeURIComponent(r.period || 'w') + '&i1=' + encodeURIComponent(r.i1 != null ? r.i1 : '') + '&L=' + encodeURIComponent(r.L != null ? r.L : '') + '&H=' + encodeURIComponent(r.H != null ? r.H : '') + '">打开</a>' +
          '<button type="button" class="btn ghost" data-adel="' + i + '" style="padding:2px 7px;font-size:11px">删除</button></div>';
      }).join('') : '<div class="ui-empty">旧形态对比暂无保存的分析（ssim_saved_v1）</div>';
      $$('#wArch [data-adel]').forEach(function (b) { b.addEventListener('click', function () {
        list.splice(parseInt(b.dataset.adel, 10), 1); lsSetOrToast(K_ARCH, JSON.stringify(list)); renderArch();
      }); });
    }

    /* ---------- 备份 ---------- */
    $('#wExport').addEventListener('click', function () {
      var payload = { app: 'atlas', kind: 'watch-backup', version: 2, at: nowISO(),
                      watch: loadWatch(), records: loadRecords(), ann_read: loadAnnRead() };
      var blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob);
      a.download = 'atlas-watch-backup-' + new Date().toISOString().slice(0, 10) + '.json';
      document.body.appendChild(a); a.click(); a.remove(); UI.toast('已导出备份 JSON');
    });
    $('#wImport').addEventListener('click', function () { $('#wImportFile').click(); });
    $('#wImportFile').addEventListener('change', function () {
      var f = this.files[0]; if (!f) return;
      var rd = new FileReader();
      rd.onload = function () {
        try {
          var J = JSON.parse(rd.result);
          if (!J || J.app !== 'atlas' || !J.watch) throw new Error('不是 atlas 备份');
          var w = cleanWatch(J.watch); if (!w) throw new Error('备份分组无效');
          // 基本 schema 校验：记录必须是数组且元素含 code/text 字符串字段
          var recs = null, recBad = 0;
          if (Array.isArray(J.records)) {
            recs = J.records.filter(function (r) {
              var ok = r && typeof r === 'object' && typeof r.code === 'string' && typeof r.text === 'string';
              if (!ok) recBad++;
              return ok;
            });
          }
          var annOK = J.ann_read && typeof J.ann_read === 'object' && !Array.isArray(J.ann_read);
          var parts = ['分组与自选'];
          if (recs) parts.push('观察记录 ' + recs.length + ' 条' + (recBad ? '（丢弃无效 ' + recBad + ' 条）' : ''));
          if (annOK) parts.push('公告已读标记');
          var missing = [];
          if (!recs) missing.push('records（缺失或非数组，保留现有记录）');
          if (!annOK) missing.push('ann_read（缺失或格式不对，保留现有已读标记）');
          if (!confirm('导入将覆盖现有：' + parts.join('、') + '。' +
              (missing.length ? '\n备份未含/无效：' + missing.join('；') + '。' : '') +
              '\n确定覆盖导入？')) return;
          var okW = saveWatch(w); W = w;
          var okR = recs ? saveRecords(recs) : true;
          var okA = annOK ? saveAnnRead(J.ann_read) : true;
          renderTabs(); renderList(); renderRecords(); renderRecSelect(); renderAnn(); refreshMeta();
          if (okW && okR && okA) UI.toast('备份已导入恢复' + (missing.length ? '；未含字段已保留现状：' + missing.join('；') : ''));
        } catch (e) { UI.toast('导入失败：' + e.message); }
      };
      rd.readAsText(f); this.value = '';
    });

    renderTabs(); renderList(); renderRecSelect(); renderRecords(); renderAnn(); renderArch(); refreshMeta();
    document.body.dataset.watchReady = '1';
    UI.initGloss();
  }

  global.Atlas.ready(build);
})(window);
