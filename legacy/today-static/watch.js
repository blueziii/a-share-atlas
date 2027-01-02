'use strict';
/* ============================================================
   A股图鉴 · 我的关注（P4）
   自选分组 / 自选股列表 / 选中股票摘要 / 个股研究记录
   存储全部走 /static/atlas-watch.js（AtlasWatch），本文件只管这一页的渲染与交互。
   ============================================================ */
(function () {
  var AW = window.AtlasWatch;
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var esc = AW.esc;

  var STOCK_IDX = null;     /* 股票清单索引（懒加载）：[{code,name,market,lc,lcc}] */
  var STOCK_WAIT = null;    /* 清单加载中的回调队列 */
  var SUG = [];             /* 当前搜索结果 */
  var SUG_IDX = -1;
  var ED = { open: false, id: null, text: '', tags: [] };   /* 研究记录编辑器状态 */
  var QUOTES_FAILED = false;
  var QUOTES_LOADING = false;
  var TOAST_TN = null;

  /* ---------------- 小工具 ---------------- */
  function fpct(v) { return v == null || !isFinite(v) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%'; }
  function fnum(v) { return v == null || !isFinite(v) ? '—' : Number(v).toFixed(2); }
  function cls(v) { return v == null ? '' : (v > 0 ? 'up' : v < 0 ? 'down' : 'flat'); }
  function famt(v) {
    if (v == null || !isFinite(v)) return '—';
    v = Number(v);
    if (v >= 100) return v.toFixed(0) + ' 亿';
    if (v >= 10) return v.toFixed(1) + ' 亿';
    return v.toFixed(2) + ' 亿';
  }
  function pad(n) { return n < 10 ? '0' + n : '' + n; }
  function fmtDT(iso) {
    if (!iso) return '';
    var d = new Date(iso); if (isNaN(d.getTime())) return String(iso).slice(0, 16).replace('T', ' ');
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }
  function fmtDay(iso) { var s = fmtDT(iso); return s ? s.slice(0, 10) : ''; }
  function fmtHHMM(iso) {
    if (!iso) return '';
    var d = new Date(iso); if (isNaN(d.getTime())) return '';
    return pad(d.getHours()) + ':' + pad(d.getMinutes());
  }
  function toast(msg, opts) {
    var el = $('#toast'); if (!el) return;
    opts = opts || {};
    el.innerHTML = esc(msg) + (opts.undo ? ' <button type="button" class="toast-undo">撤销</button>' : '');
    el.classList.add('on');
    clearTimeout(TOAST_TN);
    if (opts.undo) {
      var b = el.querySelector('.toast-undo');
      if (b) b.addEventListener('click', function () { el.classList.remove('on'); if (opts.onUndo) opts.onUndo(); });
    }
    TOAST_TN = setTimeout(function () { el.classList.remove('on'); }, opts.undo ? 6000 : 2400);
  }

  /* ---------------- 视图状态 ---------------- */
  function view() { return AW.view(); }
  function visible() {
    var g = view().group, out = [];
    AW.groups().forEach(function (gr) {
      if (g !== 'all' && gr.id !== g) return;
      gr.codes.forEach(function (c) { out.push({ code: c, group: gr }); });
    });
    return out;
  }
  function sortedVisible() {
    var arr = visible();
    var sort = view().sort;
    if (sort === 'name') {
      arr.sort(function (a, b) { return String(AW.nameOf(a.code)).localeCompare(String(AW.nameOf(b.code)), 'zh'); });
    } else if (sort !== 'manual') {
      var key = sort === 'chg' ? 'chg_pct' : (sort === 'ret5' ? 'ret5' : 'ret20');
      arr.sort(function (a, b) {
        var qa = AW.getQuote(a.code), qb = AW.getQuote(b.code);
        var va = qa && qa[key] != null ? Number(qa[key]) : null;
        var vb = qb && qb[key] != null ? Number(qb[key]) : null;
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        return vb - va;
      });
    }
    return arr;
  }
  function sel() {
    var v = view();
    if (v.sel && AW.isWatched(v.sel)) return v.sel;
    var list = visible();
    return list.length ? list[0].code : (AW.allCodes()[0] || '');
  }
  function latestDate() {
    var q = AW.quotes(), ds = [];
    Object.keys(q).forEach(function (c) { if (q[c] && q[c].date) ds.push(q[c].date); });
    ds.sort();
    return ds.length ? ds[ds.length - 1] : '';
  }

  /* ---------------- 计数 / 分组标签 ---------------- */
  function renderCounts() {
    var el = $('#watchCounts'); if (!el) return;
    el.innerHTML = '<span><b>' + AW.total() + '</b> 只关注</span>'
      + '<span><b>' + AW.groups().length + '</b> 个分组</span>'
      + '<span><b>' + AW.records().length + '</b> 条研究记录</span>';
  }

  function renderTabs() {
    var box = $('#wgTabs'); if (!box) return;
    var v = view();
    var html = '<button type="button" role="tab" class="wg-tab' + (v.group === 'all' ? ' on' : '') + '" data-g="all" aria-selected="' + (v.group === 'all') + '">全部 <span>' + AW.total() + '</span></button>';
    AW.groups().forEach(function (g) {
      var on = v.group === g.id;
      html += '<button type="button" role="tab" class="wg-tab' + (on ? ' on' : '') + '" data-g="' + esc(g.id) + '" aria-selected="' + on + '">' + esc(g.name) + ' <span>' + g.codes.length + '</span></button>';
    });
    box.innerHTML = html;
  }

  function renderGroupSel() {
    var selEl = $('#wGroupSel'); if (!selEl) return;
    var v = view();
    var cur = selEl.value;
    var want = (cur && AW.groupById(cur)) ? cur : ((v.group !== 'all' && AW.groupById(v.group)) ? v.group : AW.targetGroup().id);
    selEl.innerHTML = AW.groups().map(function (g) {
      return '<option value="' + esc(g.id) + '">' + esc(g.name) + '</option>';
    }).join('');
    if (AW.groupById(want)) selEl.value = want;
  }

  /* ---------------- 分组管理（内联展开） ---------------- */
  function renderManage() {
    var box = $('#wgManage'); if (!box || box.hidden) return;
    var gs = AW.groups();
    box.innerHTML = '<p class="wg-tip">分组顺序 = 这里的顺序（↑↓ 调）；改名直接改输入框；删除分组时，组内股票会移到第一个分组，不会丢。</p>'
      + '<div class="wg-list">' + gs.map(function (g, i) {
        return '<div class="wg-mrow" data-gid="' + esc(g.id) + '">'
          + '<input class="wg-name" type="text" maxlength="16" value="' + esc(g.name) + '" data-rename="' + esc(g.id) + '" aria-label="分组名称">'
          + '<span class="wg-n">' + g.codes.length + ' 只</span>'
          + '<button type="button" class="wmove" data-gmove="-1" data-gid="' + esc(g.id) + '" title="上移分组" aria-label="上移分组 ' + esc(g.name) + '"' + (i === 0 ? ' disabled' : '') + '>↑</button>'
          + '<button type="button" class="wmove" data-gmove="1" data-gid="' + esc(g.id) + '" title="下移分组" aria-label="下移分组 ' + esc(g.name) + '"' + (i === gs.length - 1 ? ' disabled' : '') + '>↓</button>'
          + '<button type="button" class="wlink wlink-danger" data-gdel="' + esc(g.id) + '">删除</button>'
          + '</div>';
      }).join('') + '</div>'
      + '<div class="wg-new"><input id="wgNewName" type="text" maxlength="16" placeholder="新分组名称，如：右侧观察" aria-label="新分组名称"><button type="button" class="btn btn-sm" id="wgNewBtn">新建分组</button></div>';
  }

  /* ---------------- 行情行 ---------------- */
  function renderMeta() {
    var el = $('#wMeta'); if (!el) return;
    if (!AW.total()) { el.innerHTML = ''; return; }
    var q = AW.quotes();
    var at = AW.quotesAt();
    var latest = latestDate();
    var missing = 0;
    AW.allCodes().forEach(function (c) { if (!q[c]) missing += 1; });
    var bits = ['<span>行情截至 <b>' + esc(latest || '—') + '</b> 收盘</span>'];
    if (at) bits.push('<span>刷新于 ' + esc(fmtDT(at)) + '</span>');
    if (QUOTES_LOADING) bits.push('<span>刷新中…</span>');
    if (QUOTES_FAILED) bits.push('<span class="w-fail">刷新失败，显示的是上次缓存</span>');
    if (missing) bits.push('<span class="w-miss">' + missing + ' 只暂无行情（显示 —）</span>');
    bits.push('<span class="w-meta-tip">点表头可排序 · ↑↓ 调组内顺序 · ★ 已关注</span>');
    el.innerHTML = bits.join('');
  }

  function rowHtml(e) {
    var code = e.code;
    var m = AW.meta(code) || { name: code };
    var q = AW.getQuote(code);
    var name = (q && q.name) || m.name || code;
    var latest = latestDate();
    var stale = !!(q && q.date && latest && q.date !== latest);
    var manual = view().sort === 'manual';
    var acts = '';
    if (manual) {
      acts += '<button type="button" class="wmove" data-move="-1" data-code="' + esc(code) + '" title="在本组内上移" aria-label="上移 ' + esc(name) + '">↑</button>'
        + '<button type="button" class="wmove" data-move="1" data-code="' + esc(code) + '" title="在本组内下移" aria-label="下移 ' + esc(name) + '">↓</button>';
    }
    acts += '<button type="button" class="wadd" data-wadd="' + esc(code) + '" data-wname="' + esc(name) + '" aria-label="关注 ' + esc(name) + '">☆</button>';
    return '<div class="wrow' + (code === sel() ? ' sel' : '') + '" data-code="' + esc(code) + '" role="button" tabindex="0" aria-pressed="' + (code === sel()) + '" title="点击查看摘要与研究记录">'
      + '<span class="w-name"><a class="w-nm" href="/stock/?code=' + encodeURIComponent(code) + '&period=d" target="_blank" title="去「看股」看 ' + esc(name) + ' 的 K 线与指标">' + esc(name) + '</a><small>' + esc(code) + (view().group === 'all' ? ' · ' + esc(e.group.name) : '') + '</small></span>'
      + '<span class="w-price">' + (q ? fnum(q.price) : '—') + (stale ? '<i class="w-stale" title="该股行情日期 ' + esc(q.date) + '，不是最新日期">数据 ' + esc(String(q.date).slice(5)) + '</i>' : '') + '</span>'
      + '<span class="w-chg ' + cls(q && q.chg_pct) + '">' + (q ? fpct(q.chg_pct) : '—') + '</span>'
      + '<span class="w-r5 ' + cls(q && q.ret5) + '">' + (q ? fpct(q.ret5) : '—') + '</span>'
      + '<span class="w-r20 ' + cls(q && q.ret20) + '">' + (q ? fpct(q.ret20) : '—') + '</span>'
      + '<span class="w-ind">' + (q && q.industry ? esc(q.industry) : '—') + '</span>'
      + '<span class="w-amt">' + (q && q.amt_yi != null ? famt(q.amt_yi) : '—') + '</span>'
      + '<span class="w-act">' + acts + '</span>'
      + '</div>';
  }

  function renderTable() {
    var box = $('#wTable'); if (!box) return;
    if (!AW.total()) {
      box.innerHTML = '<div class="w-empty">'
        + '<p class="w-empty-t">还没有关注任何股票。</p>'
        + '<p>从这三处开始都行：</p>'
        + '<ol>'
        + '<li>在上面的搜索框里搜一只股票（代码或名称），点「＋ 加入」；</li>'
        + '<li>或在 <a href="/home">A股·今日</a> 的涨跌榜 / 行业排行、<a href="/stock/">看股</a>、<a href="/compare/">形态对比</a> 的个股行点 ☆；</li>'
        + '<li>加进来以后，在右侧（或看股页）给它记一条研究记录。</li>'
        + '</ol></div>';
      return;
    }
    var list = sortedVisible();
    if (!list.length) {
      var g = AW.groupById(view().group);
      box.innerHTML = '<div class="w-empty"><p class="w-empty-t">「' + esc(g ? g.name : '这个分组') + '」里还没有股票。</p>'
        + '<p>用上面的搜索框把股票加进这个分组 —— 或者点上面的「全部」看看其它分组。</p></div>';
      return;
    }
    var sort = view().sort;
    function th(key, label, extraCls) {
      var on = sort === key;
      return '<button type="button" class="wh' + (on ? ' on' : '') + ' ' + (extraCls || '') + '" data-sort="' + key + '" title="' + (on ? '再点一下：恢复手动顺序' : '按' + label + '排序（从高到低）') + '">' + label + (on ? ' ▾' : '') + '</button>';
    }
    var head = '<div class="wrow whead" aria-hidden="true">'
      + '<span class="w-name">' + th('name', '股票') + '</span>'
      + '<span class="w-price">现价</span>'
      + '<span class="w-chg">' + th('chg', '当日') + '</span>'
      + '<span class="w-r5">' + th('ret5', '5日') + '</span>'
      + '<span class="w-r20">' + th('ret20', '20日') + '</span>'
      + '<span class="w-ind">行业</span>'
      + '<span class="w-amt">成交额<small>估</small></span>'
      + '<span class="w-act"></span>'
      + '</div>';
    box.innerHTML = head + list.map(rowHtml).join('');
  }

  /* ---------------- 详情栏（摘要 + 研究记录） ---------------- */
  function tagChips(selected) {
    return AW.TAGS.map(function (t) {
      var on = selected.indexOf(t[0]) >= 0;
      return '<button type="button" class="wtag' + (on ? ' on' : '') + '" data-tag="' + t[0] + '" aria-pressed="' + on + '">' + esc(t[1]) + '</button>';
    }).join('');
  }

  function recHtml(r) {
    var tags = (r.tags || []).map(function (t) { return '<i class="wtag">' + esc(AW.tagLabel(t)) + '</i>'; }).join('');
    return '<article class="wrec" data-id="' + esc(r.id) + '">'
      + '<div class="wrec-meta"><time datetime="' + esc(r.at) + '">' + esc(fmtDT(r.at)) + '</time>'
      + (r.upd ? '<span class="wrec-upd">修改于 ' + esc(fmtDT(r.upd)) + '</span>' : '')
      + tags + '</div>'
      + (r.ann ? '<div class="wrec-ann">公告：<a href="' + esc(r.ann.url || '#') + '" target="_blank" rel="noopener">' + esc(r.ann.title || '') + '</a>' + (r.ann.date ? ' · ' + esc(r.ann.date) : '') + '</div>' : '')
      + '<p class="wrec-text">' + esc(r.text).replace(/\n/g, '<br>') + '</p>'
      + '<div class="wrec-acts"><button type="button" class="wlink" data-edit="' + esc(r.id) + '">编辑</button>'
      + '<button type="button" class="wlink" data-delrec="' + esc(r.id) + '">删除</button></div>'
      + '</article>';
  }

  function renderDetail() {
    var box = $('#wDetail'); if (!box) return;
    var code = sel();
    if (!code) {
      box.innerHTML = '<div class="w-detail-empty"><p>这里会显示<b>选中股票的摘要</b>和它的<b>研究记录</b>。</p><p>先在左边加一只股票 →</p></div>';
      return;
    }
    var m = AW.meta(code) || { name: code };
    var q = AW.getQuote(code);
    var g = AW.groupOf(code);
    var recs = AW.recordsOf(code);
    var name = (q && q.name) || m.name || code;
    var latest = latestDate();
    var stale = !!(q && q.date && latest && q.date !== latest);
    var at = AW.quotesAt();
    var groupOpts = AW.groups().map(function (x) {
      return '<option value="' + esc(x.id) + '"' + (g && g.id === x.id ? ' selected' : '') + '>' + esc(x.name) + '</option>';
    }).join('');

    var h = '<div class="wd-head">'
      + '<div class="wd-id"><h2 class="wd-name">' + esc(name) + '</h2>'
      + '<p class="wd-sub">' + esc(code) + (q && q.industry ? ' · ' + esc(q.industry) + (q.sw2 ? ' / ' + esc(q.sw2) : '') : '') + '</p></div>'
      + '<button type="button" class="btn btn-ghost btn-sm" data-remove="' + esc(code) + '" title="从我的关注移出">移出</button>'
      + '</div>';

    h += '<div class="wd-price"><b>' + (q ? fnum(q.price) : '—') + '</b>'
      + '<span class="' + cls(q && q.chg_pct) + '">' + (q ? fpct(q.chg_pct) : '—') + '</span></div>';
    h += '<p class="wd-date">' + (q && q.date
      ? '行情截至 ' + esc(q.date) + ' 收盘' + (at ? ' · 更新于 ' + esc(fmtHHMM(at)) : '') + (stale ? ' · <em>该股数据日不是最新</em>' : '')
      : '暂无行情（缺行情时不补 0）') + '</p>';

    h += '<dl class="wd-facts">'
      + '<div><dt>5日</dt><dd class="' + cls(q && q.ret5) + '">' + (q ? fpct(q.ret5) : '—') + '</dd></div>'
      + '<div><dt>20日</dt><dd class="' + cls(q && q.ret20) + '">' + (q ? fpct(q.ret20) : '—') + '</dd></div>'
      + '<div><dt>成交额（估）</dt><dd>' + (q && q.amt_yi != null ? famt(q.amt_yi) : '—') + '</dd></div>'
      + '<div><dt>关注于</dt><dd>' + esc(fmtDay(m.added)) + '</dd></div>'
      + '</dl>';

    h += '<label class="wd-group"><span>分组</span><select id="wdGroupSel" aria-label="这只股票所在的分组">' + groupOpts + '</select></label>';

    h += '<div class="wd-acts">'
      + '<a class="btn btn-ghost btn-sm" href="/stock/?code=' + encodeURIComponent(code) + '&period=d">看股详细 <span aria-hidden="true">→</span></a>'
      + '<a class="btn btn-ghost btn-sm" href="/compare/?code=' + encodeURIComponent(code) + '&period=d">形态对比 <span aria-hidden="true">→</span></a>'
      + '</div>';

    h += '<div class="wd-rec">'
      + '<div class="wd-rec-head"><h3>研究记录 <span>' + recs.length + ' 条</span></h3>'
      + '<button type="button" class="btn btn-accent btn-sm" id="wdRecNew">＋ 记一条</button></div>'
      + '<p class="wd-rec-tip">只存在本机 · 只是你自己的观察，不是系统建议。</p>'
      + '<div class="w-editor" id="wdEditor"' + (ED.open ? '' : ' hidden') + '>'
      + '<textarea id="wdText" rows="3" maxlength="1200" placeholder="为什么关注它？现在看到了什么？…（想到什么写什么，标签可不选）" aria-label="研究记录正文">' + (ED.open ? esc(ED.text) : '') + '</textarea>'
      + '<div class="wtag-row" id="wdTagRow" role="group" aria-label="可选标签">' + tagChips(ED.open ? ED.tags : []) + '</div>'
      + '<div class="w-ed-acts"><button type="button" class="btn btn-accent btn-sm" id="wdSave">' + (ED.id ? '保存修改' : '保存') + '</button>'
      + '<button type="button" class="btn btn-ghost btn-sm" id="wdCancel">取消</button>'
      + (ED.id ? '<span class="w-ed-hint">正在编辑 ' + esc(fmtDT((recs.filter(function (r) { return r.id === ED.id; })[0] || {}).at)) + ' 那条</span>' : '')
      + '</div></div>';

    if (!recs.length) {
      h += '<div class="wrec-empty">还没有研究记录。点「＋ 记一条」写第一笔：为什么关注它？</div>';
    } else {
      h += '<div class="wrec-list" id="wdRecs">' + recs.map(recHtml).join('') + '</div>';
    }
    h += '</div>';
    box.innerHTML = h;
  }

  function renderAll() {
    renderCounts();
    renderMeta();
    renderTabs();
    renderGroupSel();
    renderTable();
    renderDetail();
    renderManage();
    AW.syncAdd(document);
    loadWatchAnn();
  }

  /* ---------------- 行情刷新 ---------------- */
  function refreshQuotes() {
    var codes = AW.allCodes();
    if (!codes.length) { QUOTES_FAILED = false; renderMeta(); return; }
    QUOTES_LOADING = true; renderMeta();
    fetch('/stock/api/quotes?codes=' + encodeURIComponent(codes.join(',')), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j || !j.ok) throw new Error('bad');
        var map = {};
        (j.quotes || []).forEach(function (q) { map[q.code] = q; });
        AW.saveQuotes(map);
        QUOTES_LOADING = false; QUOTES_FAILED = false;
        renderAll();
      })
      .catch(function () {
        QUOTES_LOADING = false; QUOTES_FAILED = true;
        renderMeta(); renderTable(); renderDetail();
      });
  }

  /* ---------------- 搜索加入 ---------------- */
  function loadStocks(cb) {
    if (STOCK_IDX) { cb(); return; }
    if (STOCK_WAIT) { STOCK_WAIT.push(cb); return; }
    STOCK_WAIT = [cb];
    fetch('/stock/api/stocks', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j || !j.ok || !j.stocks) throw new Error('bad');
        STOCK_IDX = j.stocks.map(function (s) {
          return { code: s.code, name: s.name || s.code, market: s.market || '', lc: String(s.name || '').toLowerCase(), lcc: String(s.code || '').toLowerCase() };
        });
        var w = STOCK_WAIT || []; STOCK_WAIT = null;
        w.forEach(function (f) { try { f(); } catch (e) {} });
      })
      .catch(function () { STOCK_WAIT = null; toast('股票清单加载失败（需要主站 /stock/ 服务在线）'); });
  }

  function renderSug() {
    var ul = $('#wSug'); var inp = $('#wQ');
    if (!ul) return;
    var q = (inp.value || '').trim().toLowerCase();
    if (!q) { ul.hidden = true; ul.innerHTML = ''; SUG = []; inp.setAttribute('aria-expanded', 'false'); return; }
    var hits = [];
    for (var i = 0; i < STOCK_IDX.length && hits.length < 8; i++) {
      var s = STOCK_IDX[i];
      if (s.lcc.indexOf(q) >= 0 || s.lc.indexOf(q) >= 0) hits.push(s);
    }
    SUG = hits; SUG_IDX = hits.length ? 0 : -1;
    var gid = $('#wGroupSel').value;
    var gname = (AW.groupById(gid) || AW.targetGroup()).name;
    ul.innerHTML = hits.length ? hits.map(function (s, i) {
      var cur = AW.groupOf(s.code);
      var right = cur
        ? (cur.id === gid ? '已在「' + esc(cur.name) + '」' : '由「' + esc(cur.name) + '」移入')
        : '＋ 加入「' + esc(gname) + '」';
      return '<li class="wsug-item' + (i === SUG_IDX ? ' active' : '') + '" role="option" data-i="' + i + '" aria-selected="' + (i === SUG_IDX) + '">'
        + '<span class="wsug-nm">' + esc(s.name) + '</span><span class="wsug-cd">' + esc(s.code) + '</span><span class="wsug-go">' + right + '</span></li>';
    }).join('') : '<li class="wsug-empty">没搜到「' + esc(q) + '」</li>';
    ul.hidden = false; inp.setAttribute('aria-expanded', 'true');
  }

  function pickSug(i) {
    var s = SUG[i]; if (!s) return;
    var gid = $('#wGroupSel').value;
    var res = AW.add(s.code, s.name, { groupId: gid });
    toast(AW.addMessage(res, s.name));
    var ul = $('#wSug'); if (ul) { ul.hidden = true; ul.innerHTML = ''; }
    $('#wQ').value = ''; SUG = [];
    AW.setView({ sel: s.code });
    renderAll();
    if (res.ok) refreshQuotes(); else renderAll();
  }

  /* ---------------- 事件绑定 ---------------- */
  function bind() {
    /* 分组标签 */
    $('#wgTabs').addEventListener('click', function (e) {
      var b = e.target.closest('[data-g]'); if (!b) return;
      var gid = b.getAttribute('data-g');
      AW.setView({ group: gid, sel: '' });
      if (gid !== 'all') { var gs = $('#wGroupSel'); if (gs) gs.value = gid; }
      ED.open = false; ED.id = null;
      renderAll();
    });

    /* 管理分组开关 */
    $('#wgManageBtn').addEventListener('click', function () {
      var box = $('#wgManage');
      box.hidden = !box.hidden;
      this.setAttribute('aria-expanded', String(!box.hidden));
      this.textContent = box.hidden ? '管理分组' : '收起分组管理';
      renderManage();
    });

    /* 管理分组：改名 / 移动 / 删除 / 新建 */
    $('#wgManage').addEventListener('change', function (e) {
      var inp = e.target.closest('[data-rename]'); if (!inp) return;
      var r = AW.renameGroup(inp.getAttribute('data-rename'), inp.value);
      if (r.ok) { toast('分组已改名'); renderAll(); }
      else { toast(r.why === 'dup' ? '已有同名分组' : (r.why === 'empty' ? '分组名不能为空' : '改不了')); renderAll(); }
    });
    $('#wgManage').addEventListener('click', function (e) {
      var mv = e.target.closest('[data-gmove]');
      if (mv) {
        var r = AW.moveGroup(mv.getAttribute('data-gid'), Number(mv.getAttribute('data-gmove')));
        if (r.ok) renderAll(); else toast('已经到头了');
        return;
      }
      var del = e.target.closest('[data-gdel]');
      if (del) {
        var g = AW.groupById(del.getAttribute('data-gdel')); if (!g) return;
        var msg = g.codes.length ? ('删除分组「' + g.name + '」？组内 ' + g.codes.length + ' 只股票会移到第一个分组（不会丢）。') : ('删除空分组「' + g.name + '」？');
        if (!window.confirm(msg)) return;
        var rr = AW.removeGroup(g.id);
        if (rr.ok) { toast(rr.moved ? ('已删除分组 · ' + rr.moved + ' 只股票移到「' + rr.to + '」') : '已删除分组'); renderAll(); }
        else toast(rr.why === 'last' ? '至少要保留一个分组' : '删不了');
        return;
      }
      if (e.target.id === 'wgNewBtn') {
        var ni = $('#wgNewName');
        var res = AW.addGroup(ni ? ni.value : '');
        if (res.ok) { toast('已新建分组「' + res.group.name + '」'); renderAll(); var n2 = $('#wgNewName'); if (n2) n2.focus(); }
        else toast(res.why === 'dup' ? '已有同名分组' : (res.why === 'max' ? ('最多 ' + AW.MAX_GROUPS + ' 个分组') : '先写个分组名'));
      }
    });

    /* 表头排序 */
    $('#wTable').addEventListener('click', function (e) {
      var th = e.target.closest('[data-sort]');
      if (th) {
        var k = th.getAttribute('data-sort');
        AW.setView({ sort: view().sort === k ? 'manual' : k });
        renderAll();
        return;
      }
      var mv = e.target.closest('[data-move]');
      if (mv) {
        var rr = AW.move(mv.getAttribute('data-code'), Number(mv.getAttribute('data-move')));
        if (!rr.ok) toast('已经到头了'); else renderAll();
        return;
      }
      if (e.target.closest('[data-wadd]')) return;  /* 交给 AtlasWatch.bindAdd */
      var row = e.target.closest('.wrow[data-code]');
      if (row) {
        AW.setView({ sel: row.getAttribute('data-code') });
        ED.open = false; ED.id = null;
        renderTable(); renderDetail();
      }
    });
    $('#wTable').addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var row = e.target.closest && e.target.closest('.wrow[data-code]');
      if (!row || e.target.closest('[data-wadd]') || e.target.closest('button')) return;
      e.preventDefault();
      AW.setView({ sel: row.getAttribute('data-code') });
      ED.open = false; ED.id = null;
      renderTable(); renderDetail();
    });

    /* 详情栏：分组切换 / 移出 / 编辑器 / 记录操作 */
    $('#wDetail').addEventListener('change', function (e) {
      var s = e.target.closest('#wdGroupSel'); if (!s) return;
      var code = sel(); if (!code) return;
      var r = AW.setGroup(code, s.value);
      if (r.ok) { toast('已移到「' + r.group.name + '」'); renderAll(); }
      else if (r.why === 'dup') toast('已经在这个分组里了');
      renderDetail();
    });
    $('#wDetail').addEventListener('click', function (e) {
      var code = sel();
      var rm = e.target.closest('[data-remove]');
      if (rm) {
        var rc = rm.getAttribute('data-remove');
        var prevName = (AW.meta(rc) || {}).name || rc;
        var rr = AW.remove(rc);
        if (rr.ok) {
          toast('已从我的关注移出 ' + prevName, { undo: true, onUndo: function () { AW.add(rc, prevName, { groupId: rr.group.id }); AW.setView({ sel: rc }); renderAll(); } });
          ED.open = false; ED.id = null; restoreSel(); renderAll();
        }
        return;
      }
      if (e.target.id === 'wdRecNew') {
        ED = { open: true, id: null, text: '', tags: [] };
        renderDetail();
        var ta = $('#wdText'); if (ta) ta.focus();
        return;
      }
      if (e.target.id === 'wdCancel') { ED = { open: false, id: null, text: '', tags: [] }; renderDetail(); return; }
      if (e.target.id === 'wdSave') { saveEditor(); return; }
      var tg = e.target.closest('[data-tag]');
      if (tg && ED.open) {
        var t = tg.getAttribute('data-tag');
        var i = ED.tags.indexOf(t);
        if (i >= 0) ED.tags.splice(i, 1); else ED.tags.push(t);
        tg.classList.toggle('on', ED.tags.indexOf(t) >= 0);
        tg.setAttribute('aria-pressed', String(ED.tags.indexOf(t) >= 0));
        return;
      }
      var ed = e.target.closest('[data-edit]');
      if (ed) {
        var id = ed.getAttribute('data-edit');
        var rec = AW.records().filter(function (r) { return r.id === id; })[0];
        if (!rec) return;
        ED = { open: true, id: id, text: rec.text, tags: (rec.tags || []).slice() };
        renderDetail();
        var ta2 = $('#wdText'); if (ta2) { ta2.focus(); try { ta2.setSelectionRange(ta2.value.length, ta2.value.length); } catch (er) {} }
        var edEl = $('#wdEditor'); if (edEl && edEl.scrollIntoView) try { edEl.scrollIntoView({ block: 'nearest' }); } catch (er) {}
        return;
      }
      var dl = e.target.closest('[data-delrec]');
      if (dl) {
        var id2 = dl.getAttribute('data-delrec');
        if (!window.confirm('删除这条研究记录？（删除后 6 秒内可以点「撤销」）')) return;
        var removed = AW.deleteRecord(id2);
        if (removed) {
          if (ED.id === id2) { ED = { open: false, id: null, text: '', tags: [] }; }
          renderAll();
          toast('已删除这条研究记录', { undo: true, onUndo: function () { AW.restoreRecord(removed); renderAll(); toast('已恢复'); } });
        }
        return;
      }
    });
    $('#wDetail').addEventListener('input', function (e) {
      if (e.target && e.target.id === 'wdText') ED.text = e.target.value;
    });

    /* 搜索框 */
    var inp = $('#wQ');
    inp.addEventListener('input', function () {
      if (!STOCK_IDX) { loadStocks(renderSug); return; }
      renderSug();
    });
    inp.addEventListener('focus', function () { if (inp.value && STOCK_IDX) renderSug(); });
    inp.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); if (SUG.length) { SUG_IDX = (SUG_IDX + 1) % SUG.length; paintSugActive(); } return; }
      if (e.key === 'ArrowUp') { e.preventDefault(); if (SUG.length) { SUG_IDX = (SUG_IDX - 1 + SUG.length) % SUG.length; paintSugActive(); } return; }
      if (e.key === 'Enter') { e.preventDefault(); if (SUG_IDX >= 0 && SUG[SUG_IDX]) pickSug(SUG_IDX); else if (SUG.length) pickSug(0); return; }
      if (e.key === 'Escape') { $('#wSug').hidden = true; inp.blur(); }
    });
    $('#wSug').addEventListener('mousedown', function (e) {
      /* mousedown：先于 input 的 blur 处理，点一下就能选中 */
      var li = e.target.closest('li[data-i]'); if (!li) return;
      e.preventDefault();
      pickSug(Number(li.getAttribute('data-i')));
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest || !e.target.closest('.w-search')) { var ul = $('#wSug'); if (ul) ul.hidden = true; }
    });

    /* 所有 ☆ 按钮（本页列表 + 详情）统一走 AtlasWatch */
    AW.bindAdd(document, {
      toast: function (msg, o) {
        if (o && o.undo) {
          var c = o.undo, nm = o.name || c;
          toast(msg, { undo: true, onUndo: function () { var g = AW.targetGroup(); AW.add(c, nm, { groupId: g.id }); renderAll(); refreshQuotes(); } });
        } else toast(msg);
      },
      onChange: function () { restoreSel(); renderAll(); refreshQuotes(); }
    });
  }

  function paintSugActive() {
    $$('#wSug li[data-i]').forEach(function (li) {
      var on = Number(li.getAttribute('data-i')) === SUG_IDX;
      li.classList.toggle('active', on); li.setAttribute('aria-selected', String(on));
    });
  }

  function saveEditor() {
    var code = sel(); if (!code) return;
    var text = (ED.text || '').trim();
    if (!text) { toast('先写点什么'); var ta = $('#wdText'); if (ta) ta.focus(); return; }
    var name = (AW.getQuote(code) || {}).name || AW.nameOf(code);
    if (ED.id) {
      AW.updateRecord(ED.id, { text: text, tags: ED.tags.slice() });
      ED = { open: false, id: null, text: '', tags: [] };
      renderAll(); toast('已保存修改');
    } else {
      AW.addRecord(code, name, text, ED.tags.slice());
      ED = { open: false, id: null, text: '', tags: [] };
      renderAll(); toast('已记下这条研究记录');
    }
  }

  function restoreSel() {
    var v = view();
    if (v.sel && AW.isWatched(v.sel)) return;
    var list = visible();
    AW.setView({ sel: list.length ? list[0].code : (AW.allCodes()[0] || '') });
  }

  /* ---------------- P5 · 公告动态：自选股最近的重要公告 ---------------- */
  var K_ANN_READ = 'atlas_ann_read_v1';
  var WANN = { data: null, stock: '', cat: '', at: 0, loading: false, fillTimes: 0 };

  function annReadMap() { try { var o = JSON.parse(localStorage.getItem(K_ANN_READ) || '{}'); return (o && typeof o === 'object') ? o : {}; } catch (e) { return {}; } }
  function annIsRead(id) { return !!annReadMap()[id]; }
  function annMarkRead(id) { try { var o = annReadMap(); o[id] = new Date().toISOString(); localStorage.setItem(K_ANN_READ, JSON.stringify(o)); } catch (e) {} }

  function loadWatchAnn(force) {
    var box = $('#watchAnn'); if (!box) return;
    var codes = AW.allCodes();
    if (!codes.length) { box.hidden = true; return; }
    if (WANN.loading) return;
    if (!force && WANN.data && Date.now() - WANN.at < 20000) { renderWatchAnn(); return; }
    WANN.loading = true;
    var fill = (force || WANN.fillTimes < 3) ? '&fill=1' : '';
    if (fill) WANN.fillTimes += 1;
    fetch('/stock/api/announce/digest?codes=' + encodeURIComponent(codes.join(',')) + '&limit=80&days=180' + fill, { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        WANN.loading = false; WANN.data = j || { ok: false }; WANN.at = Date.now();
        box.hidden = false; renderWatchAnn();
      })
      .catch(function () { WANN.loading = false; box.hidden = false; $('#wannList').innerHTML = '<div class="warn">公告动态暂时不可用（需要主站 /stock/ 服务在线）。</div>'; });
  }

  function renderWatchAnn() {
    var d = WANN.data, box = $('#watchAnn'); if (!box || !d) return;
    var list = $('#wannList');
    if (!d.ok) { list.innerHTML = '<div class="warn">公告动态读取失败。</div>'; return; }
    var items = d.items || [];
    var have = d.have || [];
    if (!items.length) {
      list.innerHTML = '<div class="wann-empty">最近 180 天，自选股里还没有抓到「重要公告」。' + (d.missing && d.missing.length ? '（还有 ' + d.missing.length + ' 只没抓过：' + d.missing.map(esc).join('、') + '，点「刷新」）' : '') + '</div>';
      return;
    }
    var stocks = {};
    AW.allCodes().forEach(function (c) { stocks[c] = AW.nameOf(c); });
    have.forEach(function (c) { if (!stocks[c]) stocks[c] = c; });
    items.forEach(function (it) { if (it.name) stocks[it.code] = it.name; });
    var selS = $('#wannStock'), selC = $('#wannCat');
    if (selS) {
      selS.innerHTML = '<option value="">全部股票</option>' + Object.keys(stocks).map(function (c) {
        return '<option value="' + esc(c) + '"' + (WANN.stock === c ? ' selected' : '') + '>' + esc(stocks[c]) + '</option>';
      }).join('');
      if (WANN.stock && !stocks[WANN.stock]) WANN.stock = '';
      selS.value = WANN.stock;
    }
    if (selC) {
      var cats = {};
      items.forEach(function (it) { cats[it.category] = it.category_cn || it.category; });
      if (WANN.cat && !cats[WANN.cat]) WANN.cat = '';
      selC.innerHTML = '<option value="">全部类型</option>' + Object.keys(cats).map(function (k) {
        return '<option value="' + esc(k) + '"' + (WANN.cat === k ? ' selected' : '') + '>' + esc(cats[k]) + '</option>';
      }).join('');
      selC.value = WANN.cat;
    }
    var rows = items.filter(function (it) {
      return (!WANN.stock || it.code === WANN.stock) && (!WANN.cat || it.category === WANN.cat);
    });
    var read = annReadMap();
    if (!rows.length) { list.innerHTML = '<div class="wann-empty">这个筛选下没有公告。</div>'; return; }
    list.innerHTML = rows.map(function (it) {
      var hm = (it.published_at || '').length >= 16 ? it.published_at.slice(11, 16) : '';
      var isRead = !!read[it.id];
      var href = '/stock/?code=' + encodeURIComponent(it.code) + '&ann=' + encodeURIComponent(it.id) + '&period=d';
      return '<article class="wann-item' + (isRead ? ' read' : '') + '" data-id="' + esc(it.id) + '">'
        + '<div class="wann-when"><b>' + esc((it.published_date || '').slice(5)) + '</b><span>' + esc(hm) + '</span></div>'
        + '<div class="wann-main">'
        + '<div class="wann-top"><span class="ann-cat c-' + esc(it.category) + '">' + esc(it.category_cn) + '</span>'
        + '<a class="wann-stock" href="' + href + '">' + esc(it.name || it.code) + '</a>'
        + '<span class="wann-sub">' + esc(it.subtype || '') + '</span>'
        + (isRead ? '<span class="wann-read">已读</span>' : '<span class="wann-unread">新</span>')
        + '</div>'
        + '<a class="wann-title" href="' + href + '" data-wann-go="' + esc(it.id) + '">' + esc(it.title) + '</a>'
        + '</div></article>';
    }).join('');
  }

  function bindWatchAnn() {
    var box = $('#watchAnn'); if (!box) return;
    box.addEventListener('click', function (e) {
      var a = e.target.closest ? e.target.closest('a[data-wann-go],a.wann-stock') : null;
      if (a) {
        var it = a.closest('.wann-item');
        if (it) annMarkRead(it.getAttribute('data-id'));
        setTimeout(function () { if (WANN.data) renderWatchAnn(); }, 60);
        return;
      }
      var rf = e.target.closest('#wannRefresh');
      if (rf) { WANN.at = 0; loadWatchAnn(true); }
    });
    var s = $('#wannStock'); if (s) s.addEventListener('change', function () { WANN.stock = s.value; renderWatchAnn(); });
    var c = $('#wannCat'); if (c) c.addEventListener('change', function () { WANN.cat = c.value; renderWatchAnn(); });
  }

  /* ---------------- 启动 ---------------- */
  function init() {
    /* 支持 /watch?code=sz300979 直接选中一只（从我的研究 / 其它页带过来） */
    try {
      var q = new URLSearchParams(location.search).get('code');
      if (q) {
        if (AW.isWatched(q)) AW.setView({ sel: q, group: 'all' });
      }
    } catch (e) {}

    renderAll();
    bind();
    bindWatchAnn();
    renderAll();
    refreshQuotes();
    /* 其它标签页改了 localStorage → 同步 */
    window.addEventListener('storage', function () { AW.reload(); renderAll(); });
    /* 主题切换 */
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
  }

  init();
})();
