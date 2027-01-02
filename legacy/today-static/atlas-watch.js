'use strict';
/* ============================================================
   A股图鉴 · 我的关注 / 个股研究记录 —— 共享存储层（P4）
   ------------------------------------------------------------
   五个页面共用：A股·今日 / 看股 / 形态对比 / 我的关注 / 我的研究。
   localStorage 分键存（行情、结构、记录互不混写）：
     atlas_watch_v2         自选分组：groups[{id,name,codes}] · meta{code:{name,market,added}} · view{group,sort,sel}
     atlas_watch_quotes_v1  行情缓存：{v,at,map:{code:{price,chg_pct,ret5,ret20,industry,amt_yi,date,…}}}
     atlas_records_v2       个股研究记录：[{id,code,name,text,tags,at,upd}]
     ssim_saved_v1          形态对比的「历史分析档案」（原样；只在备份里带上）
   只读的旧键（第一次加载时迁移一次，之后不写）：
     atlas_stock_watch_v1   旧扁平自选
     atlas_stock_notes_v1   旧观察记录
   localStorage 不可用（隐私模式等）→ 退回本页内存，不抛错。
   ============================================================ */
(function (global) {
  var K_WATCH = 'atlas_watch_v2';
  var K_QUOTES = 'atlas_watch_quotes_v1';
  var K_RECORDS = 'atlas_records_v2';
  var K_SAVED = 'ssim_saved_v1';
  var K_OLD_WATCH = 'atlas_stock_watch_v1';
  var K_OLD_NOTES = 'atlas_stock_notes_v1';

  var DEFAULT_GROUPS = ['重点关注', '长期观察', '短期观察'];
  var TAGS = [
    ['why', '为什么关注'],
    ['now', '当前观察'],
    ['data', '数据事实'],
    ['risk', '风险'],
    ['revisit', '复检条件'],
    ['follow', '后续跟踪']
  ];
  var SORTS = ['manual', 'chg', 'ret5', 'ret20', 'name'];
  var MAX_STOCKS = 80;
  var MAX_GROUPS = 12;

  var mem = {};        /* localStorage 不可用时的内存兜底（本页有效） */
  var state = null;    /* { watch, records, quotes } 内存镜像 */

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }
  function nowISO() { return new Date().toISOString(); }
  function uid(p) { return (p || '') + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function isArr(x) { return Object.prototype.toString.call(x) === '[object Array]'; }
  function isObj(x) { return !!x && typeof x === 'object' && !isArr(x); }
  function marketOf(code) { return /^us/i.test(String(code || '')) ? 'us' : 'cn'; }

  function lsGet(key) {
    try { return global.localStorage.getItem(key); } catch (e) { return Object.prototype.hasOwnProperty.call(mem, key) ? mem[key] : null; }
  }
  function lsSet(key, val) {
    try { global.localStorage.setItem(key, val); return true; } catch (e) { mem[key] = val; return false; }
  }
  function lsJSON(key, dflt) { try { var v = JSON.parse(lsGet(key) || 'null'); return v == null ? dflt : v; } catch (e) { return dflt; } }

  /* ---------------- 结构校验 / 修复 ---------------- */

  function freshWatch() {
    return {
      v: 2,
      groups: DEFAULT_GROUPS.map(function (n, i) { return { id: 'g' + (i + 1), name: n, codes: [] }; }),
      meta: {},
      view: { group: 'all', sort: 'manual', sel: '' },
      updated: nowISO()
    };
  }

  function cleanWatch(w) {
    if (!isObj(w) || !isArr(w.groups)) return null;
    var out = freshWatch();
    out.groups = [];
    var seen = {};
    var totalSeen = 0;
    w.groups.forEach(function (g) {
      if (!isObj(g)) return;
      var id = String(g.id || uid('g'));
      while (out.groups.some(function (x) { return x.id === id; })) id = uid('g');
      var codes = [];
      (isArr(g.codes) ? g.codes : []).forEach(function (c) {
        c = String(c == null ? '' : c).trim();
        if (!c || seen[c] || totalSeen >= MAX_STOCKS) return;
        seen[c] = 1; totalSeen += 1; codes.push(c);
      });
      out.groups.push({ id: id, name: String(g.name || '未命名分组').slice(0, 16), codes: codes });
    });
    if (!out.groups.length) out.groups = freshWatch().groups;
    if (out.groups.length > MAX_GROUPS) out.groups = out.groups.slice(0, MAX_GROUPS);
    /* 被截掉的分组里的 code 不算 */
    seen = {};
    out.groups.forEach(function (g) { g.codes.forEach(function (c) { seen[c] = 1; }); });
    var meta = isObj(w.meta) ? w.meta : {};
    Object.keys(seen).forEach(function (c) {
      var m = isObj(meta[c]) ? meta[c] : {};
      out.meta[c] = {
        name: String(m.name || c),
        market: m.market === 'us' ? 'us' : marketOf(c),
        added: typeof m.added === 'string' && m.added ? m.added : nowISO()
      };
    });
    var v = isObj(w.view) ? w.view : {};
    out.view = {
      group: (v.group === 'all' || out.groups.some(function (g) { return g.id === v.group; })) ? v.group : 'all',
      sort: SORTS.indexOf(v.sort) >= 0 ? v.sort : 'manual',
      sel: typeof v.sel === 'string' && seen[v.sel] ? v.sel : ''
    };
    out.updated = typeof w.updated === 'string' ? w.updated : nowISO();
    return out;
  }

  function loadWatch() {
    var raw = lsJSON(K_WATCH, null);
    var w = cleanWatch(raw);
    if (w) return w;
    /* 第一次：建默认分组 + 迁移旧版扁平自选（只读） */
    w = freshWatch();
    var old = lsJSON(K_OLD_WATCH, []);
    if (isArr(old)) {
      old.forEach(function (x) {
        if (!isObj(x) || !x.code) return;
        var c = String(x.code).trim();
        if (!c || w.groups[0].codes.indexOf(c) >= 0 || Object.keys(w.meta).length >= MAX_STOCKS) return;
        w.groups[0].codes.push(c);
        w.meta[c] = {
          name: String(x.name || c),
          market: x.market === 'us' ? 'us' : marketOf(c),
          added: x.added ? new Date(x.added).toISOString() : nowISO()
        };
      });
    }
    lsSet(K_WATCH, JSON.stringify(w));
    return w;
  }

  function cleanTags(tags) {
    if (!isArr(tags)) return [];
    var ok = TAGS.map(function (t) { return t[0]; });
    var out = [];
    tags.forEach(function (t) { if (ok.indexOf(t) >= 0 && out.indexOf(t) < 0) out.push(t); });
    return out;
  }

  /* P5：记录可挂一条公告引用 {id,title,date,url}（来自 /stock 公告「写研究记录」）；老记录没有 ann 也照常 */
  function cleanAnn(a) {
    if (!isObj(a) || !a.title) return null;
    return { id: String(a.id || ''), title: String(a.title).slice(0, 200), date: String(a.date || '').slice(0, 10), url: String(a.url || '').slice(0, 500) };
  }
  function cleanRecords(list) {
    if (!isArr(list)) return null;
    var out = [];
    list.forEach(function (r) {
      if (!isObj(r) || typeof r.text !== 'string' || !r.text.trim()) return;
      var rec = {
        id: String(r.id || uid('r')),
        code: String(r.code || ''),
        name: String(r.name || ''),
        text: String(r.text),
        tags: cleanTags(r.tags),
        at: typeof r.at === 'string' && r.at ? r.at : nowISO(),
        upd: typeof r.upd === 'string' && r.upd ? r.upd : null
      };
      var an = cleanAnn(r.ann); if (an) rec.ann = an;
      out.push(rec);
    });
    return out;
  }

  function loadRecords() {
    var raw = lsJSON(K_RECORDS, null);
    var rec = cleanRecords(raw);
    if (rec) return rec;
    /* 第一次：把旧版观察记录迁进来（只读旧键） */
    rec = [];
    var old = lsJSON(K_OLD_NOTES, []);
    if (isArr(old)) {
      old.forEach(function (n) {
        if (!isObj(n) || !n.text) return;
        rec.push({
          id: String(n.id || uid('r')), code: String(n.code || ''), name: String(n.name || ''),
          text: String(n.text), tags: [], at: typeof n.at === 'string' && n.at ? n.at : nowISO(), upd: null
        });
      });
    }
    lsSet(K_RECORDS, JSON.stringify(rec));
    return rec;
  }

  function loadQuotes() {
    var q = lsJSON(K_QUOTES, null);
    if (!isObj(q) || !isObj(q.map)) q = { v: 1, at: '', map: {} };
    return q;
  }

  function ensure() {
    if (!state) state = { watch: loadWatch(), records: loadRecords(), quotes: loadQuotes() };
    return state;
  }
  function saveWatch() { var s = ensure(); s.watch.updated = nowISO(); lsSet(K_WATCH, JSON.stringify(s.watch)); }
  function saveRecords() { lsSet(K_RECORDS, JSON.stringify(ensure().records)); }
  function saveQuotesAll() { lsSet(K_QUOTES, JSON.stringify(ensure().quotes)); }

  /* ---------------- 自选 ---------------- */

  function groupById(id) {
    var gs = ensure().watch.groups;
    for (var i = 0; i < gs.length; i++) if (gs[i].id === id) return gs[i];
    return null;
  }
  function groupOf(code) {
    var gs = ensure().watch.groups;
    for (var i = 0; i < gs.length; i++) if (gs[i].codes.indexOf(code) >= 0) return gs[i];
    return null;
  }
  function total() {
    return ensure().watch.groups.reduce(function (n, g) { return n + g.codes.length; }, 0);
  }
  function targetGroup() {
    var v = ensure().watch.view;
    return (v.group !== 'all' && groupById(v.group)) || ensure().watch.groups[0];
  }
  function allEntries() {
    var out = [];
    ensure().watch.groups.forEach(function (g) {
      g.codes.forEach(function (c) { out.push({ code: c, groupId: g.id, groupName: g.name }); });
    });
    return out;
  }
  function allCodes() { return allEntries().map(function (e) { return e.code; }); }

  function add(code, name, opts) {
    code = String(code == null ? '' : code).trim();
    if (!code) return { ok: false, why: 'empty' };
    opts = opts || {};
    var w = ensure().watch;
    var g = (opts.groupId && groupById(opts.groupId)) || targetGroup();
    var cur = groupOf(code);
    if (cur && cur.id === g.id) {
      if (name && w.meta[code] && w.meta[code].name === code) w.meta[code].name = String(name);
      saveWatch();
      return { ok: false, why: 'dup', group: cur };
    }
    if (!cur && total() >= MAX_STOCKS) return { ok: false, why: 'max', max: MAX_STOCKS };
    if (cur) cur.codes = cur.codes.filter(function (c) { return c !== code; });
    g.codes.unshift(code);
    var m = w.meta[code] || {};
    w.meta[code] = {
      name: String(name || m.name || code),
      market: marketOf(code),
      added: m.added || nowISO()
    };
    if (!cur) w.view.sel = code;
    saveWatch();
    return { ok: true, moved: !!cur, from: cur || null, group: g };
  }

  function remove(code) {
    var w = ensure().watch;
    var g = groupOf(code);
    if (!g) return { ok: false, why: 'missing' };
    g.codes = g.codes.filter(function (c) { return c !== code; });
    delete w.meta[code];
    if (w.view.sel === code) {
      var first = null;
      w.groups.forEach(function (x) { if (!first && x.codes.length) first = x.codes[0]; });
      w.view.sel = first || '';
    }
    saveWatch();
    return { ok: true, group: g };
  }

  function move(code, dir) {
    var g = groupOf(code);
    if (!g) return { ok: false };
    var i = g.codes.indexOf(code);
    var j = i + (dir < 0 ? -1 : 1);
    if (i < 0 || j < 0 || j >= g.codes.length) return { ok: false, edge: true };
    g.codes.splice(i, 1); g.codes.splice(j, 0, code);
    saveWatch();
    return { ok: true, index: j };
  }

  function setGroup(code, gid) {
    var g = groupById(gid);
    if (!g) return { ok: false, why: 'no-group' };
    var cur = groupOf(code);
    if (!cur) return { ok: false, why: 'missing' };
    if (cur.id === g.id) return { ok: false, why: 'dup', group: cur };
    cur.codes = cur.codes.filter(function (c) { return c !== code; });
    g.codes.unshift(code);
    saveWatch();
    return { ok: true, group: g, from: cur };
  }

  function addGroup(name) {
    name = String(name == null ? '' : name).trim().slice(0, 16);
    if (!name) return { ok: false, why: 'empty' };
    var w = ensure().watch;
    if (w.groups.some(function (g) { return g.name === name; })) return { ok: false, why: 'dup' };
    if (w.groups.length >= MAX_GROUPS) return { ok: false, why: 'max', max: MAX_GROUPS };
    var g = { id: uid('g'), name: name, codes: [] };
    w.groups.push(g);
    saveWatch();
    return { ok: true, group: g };
  }

  function renameGroup(id, name) {
    name = String(name == null ? '' : name).trim().slice(0, 16);
    var g = groupById(id);
    if (!g) return { ok: false, why: 'missing' };
    if (!name) return { ok: false, why: 'empty' };
    if (ensure().watch.groups.some(function (x) { return x.id !== id && x.name === name; })) return { ok: false, why: 'dup' };
    g.name = name;
    saveWatch();
    return { ok: true, group: g };
  }

  function moveGroup(id, dir) {
    var gs = ensure().watch.groups;
    var i = gs.map(function (g) { return g.id; }).indexOf(id);
    var j = i + (dir < 0 ? -1 : 1);
    if (i < 0 || j < 0 || j >= gs.length) return { ok: false, edge: true };
    var t = gs[i]; gs[i] = gs[j]; gs[j] = t;
    saveWatch();
    return { ok: true, index: j };
  }

  function removeGroup(id) {
    var w = ensure().watch;
    if (w.groups.length <= 1) return { ok: false, why: 'last' };
    var g = groupById(id);
    if (!g) return { ok: false, why: 'missing' };
    var rest = w.groups.filter(function (x) { return x.id !== id; });
    var dest = rest[0];
    var moved = g.codes.slice();
    if (moved.length) dest.codes = moved.concat(dest.codes);
    w.groups = rest;
    if (w.view.group === id) w.view.group = 'all';
    saveWatch();
    return { ok: true, moved: moved.length, to: dest.name };
  }

  function setView(patch) {
    var v = ensure().watch.view;
    if (isObj(patch)) {
      if (patch.group === 'all' || groupById(patch.group)) v.group = patch.group;
      if (SORTS.indexOf(patch.sort) >= 0) v.sort = patch.sort;
      if (typeof patch.sel === 'string') v.sel = patch.sel;
    }
    saveWatch();
    return v;
  }

  /* ---------------- 研究记录 ---------------- */

  function recordsOf(code) {
    return ensure().records.filter(function (r) { return r.code === code; })
      .sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
  }
  function allRecords() {
    return ensure().records.slice().sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
  }
  function recordCount(code) { return recordsOf(code).length; }

  function addRecord(code, name, text, tags, ann) {
    text = String(text == null ? '' : text).trim();
    if (!text) return null;
    var rec = { id: uid('r'), code: String(code || ''), name: String(name || ''), text: text,
                tags: cleanTags(tags), at: nowISO(), upd: null };
    var an = cleanAnn(ann); if (an) rec.ann = an;
    ensure().records.unshift(rec);
    saveRecords();
    return rec;
  }
  function updateRecord(id, patch) {
    var r = ensure().records.filter(function (x) { return x.id === id; })[0];
    if (!r) return null;
    if (patch && typeof patch.text === 'string') { var t = patch.text.trim(); if (t) r.text = t; }
    if (patch && 'tags' in patch) r.tags = cleanTags(patch.tags);
    if (patch && 'ann' in patch) { var an = cleanAnn(patch.ann); if (an) r.ann = an; else delete r.ann; }
    r.upd = nowISO();
    saveRecords();
    return r;
  }
  function deleteRecord(id) {
    var list = ensure().records;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) { var r = list[i]; list.splice(i, 1); saveRecords(); return r; }
    return null;
  }
  function restoreRecord(rec) {
    if (!rec || !rec.id) return false;
    var list = ensure().records;
    if (list.some(function (x) { return x.id === rec.id; })) return false;
    list.push(rec);
    list.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    saveRecords();
    return true;
  }

  /* ---------------- 行情缓存 ---------------- */

  function quotes() { return ensure().quotes.map; }
  function quotesAt() { return ensure().quotes.at || ''; }
  function getQuote(code) { return ensure().quotes.map[code] || null; }
  function saveQuotes(map) {
    var q = ensure().quotes;
    if (isObj(map)) Object.keys(map).forEach(function (c) { if (map[c]) q.map[c] = map[c]; });
    q.at = nowISO();
    saveQuotesAll();
    return q;
  }
  function dropQuotes(codes) {
    var q = ensure().quotes;
    (isArr(codes) ? codes : []).forEach(function (c) { delete q.map[c]; });
    saveQuotesAll();
  }

  /* ---------------- 备份 / 恢复 ---------------- */

  function exportObject() {
    var s = ensure();
    return {
      app: 'a-share-atlas', kind: 'atlas-backup', version: 2, exportedAt: nowISO(),
      watch: s.watch, records: s.records, saved: lsJSON(K_SAVED, [])
    };
  }
  function validateBackup(o) {
    if (!isObj(o) || o.kind !== 'atlas-backup') return { ok: false, why: '这不是 A股图鉴 的备份文件（缺 kind=atlas-backup）' };
    if (!isObj(o.watch) || !isArr(o.watch.groups)) return { ok: false, why: '备份里没有自选分组数据' };
    if (!isArr(o.records)) return { ok: false, why: '备份里没有研究记录数据' };
    return { ok: true };
  }
  function importObject(o) {
    var v = validateBackup(o);
    if (!v.ok) return v;
    var w = cleanWatch(o.watch); if (!w) return { ok: false, why: '自选分组数据无法解析' };
    var rec = cleanRecords(o.records); if (!rec) rec = [];
    lsSet(K_WATCH, JSON.stringify(w));
    lsSet(K_RECORDS, JSON.stringify(rec));
    if (isArr(o.saved)) lsSet(K_SAVED, JSON.stringify(o.saved));
    state = null; ensure();
    var stocks = 0; w.groups.forEach(function (g) { stocks += g.codes.length; });
    return { ok: true, groups: w.groups.length, stocks: stocks, records: rec.length, saved: isArr(o.saved) ? o.saved.length : 0 };
  }
  function reload() { state = null; return ensure(); }

  /* ---------------- 通用「☆ 加关注」按钮 ---------------- */
  /* 任何页面：<button data-wadd="sz300979" data-wname="华利集团">☆</button> */
  function syncAdd(root) {
    var els = (root || document).querySelectorAll('[data-wadd]');
    Array.prototype.forEach.call(els, function (b) {
      var on = !!groupOf(String(b.getAttribute('data-wadd')));
      var lab = b.getAttribute('data-wlabel') || '';
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.textContent = (on ? '★' : '☆') + (lab ? ' ' + lab : '');
      b.title = on ? '已在我的关注（点一下移出）' : '加入我的关注';
    });
  }
  function toggle(code, name, opts) {
    opts = opts || {};
    code = String(code || '').trim(); if (!code) return { ok: false, why: 'empty' };
    if (groupOf(code)) { var r = remove(code); r.removed = true; return r; }
    return add(code, name, opts);
  }
  function addMessage(res, name) {
    if (!res) return '';
    if (res.removed) return '已从我的关注移出 ' + (name || '');
    if (res.ok) return (res.moved ? '已移到「' + res.group.name + '」' : '已加入「' + res.group.name + '」');
    if (res.why === 'dup') return '已在「' + (res.group ? res.group.name : '我的关注') + '」里';
    if (res.why === 'max') return '最多关注 ' + (res.max || MAX_STOCKS) + ' 只';
    return '没有加上';
  }
  function bindAdd(root, opts) {
    opts = opts || {};
    var host = root || document;
    if (host.__atlasWaddBound) return;
    host.__atlasWaddBound = true;
    host.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-wadd]') : null;
      if (!b) return;
      if (opts.filter && !opts.filter(b, e)) return;
      e.preventDefault(); e.stopPropagation();
      var code = b.getAttribute('data-wadd');
      var name = b.getAttribute('data-wname') || '';
      var res = toggle(code, name, { groupId: b.getAttribute('data-wgroup') || '' });
      syncAdd(document);
      if (opts.toast) opts.toast(addMessage(res, name), { undo: res.removed ? code : '', name: name });
      if (opts.onChange) opts.onChange(res);
    });
  }

  var api = {
    K: { WATCH: K_WATCH, QUOTES: K_QUOTES, RECORDS: K_RECORDS, SAVED: K_SAVED, OLD_WATCH: K_OLD_WATCH, OLD_NOTES: K_OLD_NOTES },
    TAGS: TAGS, SORTS: SORTS, DEFAULT_GROUPS: DEFAULT_GROUPS, MAX_STOCKS: MAX_STOCKS, MAX_GROUPS: MAX_GROUPS,
    esc: esc, uid: uid, nowISO: nowISO, marketOf: marketOf, tagLabel: function (id) { for (var i = 0; i < TAGS.length; i++) if (TAGS[i][0] === id) return TAGS[i][1]; return id; },

    /* 自选 */
    groups: function () { return ensure().watch.groups; },
    groupById: groupById,
    groupOf: groupOf,
    meta: function (code) { return ensure().watch.meta[code] || null; },
    nameOf: function (code) { var m = ensure().watch.meta[code]; return m && m.name ? m.name : code; },
    isWatched: function (code) { return !!groupOf(code); },
    total: total,
    allCodes: allCodes,
    allEntries: allEntries,
    targetGroup: targetGroup,
    add: add, remove: remove, move: move, setGroup: setGroup,
    addGroup: addGroup, renameGroup: renameGroup, moveGroup: moveGroup, removeGroup: removeGroup,

    /* 视图记忆 */
    view: function () { return ensure().watch.view; },
    setView: setView,

    /* 研究记录 */
    records: function () { return ensure().records; },
    recordsOf: recordsOf, allRecords: allRecords, recordCount: recordCount,
    addRecord: addRecord, updateRecord: updateRecord, deleteRecord: deleteRecord, restoreRecord: restoreRecord,

    /* 行情缓存 */
    quotes: quotes, quotesAt: quotesAt, getQuote: getQuote, saveQuotes: saveQuotes, dropQuotes: dropQuotes,

    /* 备份 */
    exportObject: exportObject, validateBackup: validateBackup, importObject: importObject,
    reload: reload,

    /* 按钮 */
    syncAdd: syncAdd, bindAdd: bindAdd, toggle: toggle, addMessage: addMessage
  };

  global.AtlasWatch = api;
})(typeof window !== 'undefined' ? window : this);
