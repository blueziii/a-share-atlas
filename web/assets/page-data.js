/* ==========================================================================
   A股图鉴 · v4 正式前端 — 数据与说明（Step 5）
   来源 / 质量 / 口径 / glossary 全量 / 验证 / 缺口 / 变更记录。
   ========================================================================== */
(function (global) {
  'use strict';
  var UI = global.AtlasUI;
  var $ = UI.$, esc = UI.esc;
  function get(p) { return fetch(p, { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).catch(function (e) { return { ok: false, error: String(e) }; }); }
  function val(v) { return v == null ? '—' : String(v); }

  function build(T, MH, IH, SW, IV, SP, SH, CHH) {
    var asof = (T && T.national && T.national.date) || (SH && SH.end) || '—';
    var panel = (MH && MH.asof) || '—';
    $('#dAsOf').textContent = asof;
    $('#dPanelAsOf').textContent = panel;
    var chip = $('#asofChip'); if (chip) chip.textContent = '快照 ' + asof;
    var rail = $('#railStatus'); if (rail) rail.textContent = '数据与说明 · 快照 ' + asof;
    var G = global.ATLAS_GLOSS || {};
    $('#dGlossCount').textContent = Object.keys(G).length + ' 条';
    $('#dGlossBadge').textContent = Object.keys(G).length + ' 条 · 与气泡同源';
    $('#dHeadPills').innerHTML =
      '<span class="chip accent">缺就写缺 · 不隐藏</span>' +
      '<span class="chip">快照 ' + esc(asof) + ' / 面板 ' + esc(panel) + ' 分列</span>' +
      '<span class="chip amber">未核实标「待核实」</span>';

    /* 01 来源 */
    var srcs = [
      { id: 'today', name: '今日快照（指数/广度/行业/ETF）', api: '/api/today', src: '新浪全市场快照 + 上交所/深交所 ETF 份额', freq: '日快照（收盘清算后）', cov: '约 5,500 只 + 核心池 8 + 观察 13', upd: asof },
      { id: 'market_history', name: '市场广度/波动历史', api: '/api/market_history', src: (MH.source || {}).name || 'A 股日线面板', freq: '日频', cov: (MH.dates || [])[0] + ' → ' + panel, upd: panel },
      { id: 'index_history', name: '宽基指数日线', api: '/api/index_history', src: (IH.source || {}).name || '新浪指数', freq: '日频', cov: (IH.coverage || {}).start + ' → ' + (IH.coverage || {}).end, upd: (IH.asof || '—') },
      { id: 'industry_history', name: '申万一级行业日线', api: '/api/industry_history', src: (SW.source || {}).name || '申万宏源指数分析日报', freq: '日频', cov: (SW.coverage || {}).start + ' → ' + (SW.coverage || {}).end, upd: (SW.asof || '—') },
      { id: 'index_valuation', name: '宽基指数月度 PE/PB', api: '/api/index_valuation', src: (IV.source || {}).name || '乐咕乐股', freq: (IV.source || {}).freq || '月度（月末）', cov: '2005-01 起（各指数起点不同）', upd: (IV.asof || '—') },
      { id: 'style_pe', name: '申万风格 PE/PB', api: '/api/style_pe', src: (SP.source || {}).name || '申万宏源指数分析日报', freq: '日频', cov: (SP.dates || [])[0] + ' → ' + (SP.latest_date || '—'), upd: (SP.latest_date || '—') },
      { id: 'share_history', name: '核心池 ETF 份额历史', api: '/api/share_history', src: '上交所/深交所每日 ETF 份额', freq: '日/周/月', cov: (SH.start || '—') + ' → ' + (SH.end || '—'), upd: (SH.end || '—') },
      { id: 'stock_panel', name: 'A 股+美股 K 线面板', api: '/compare/api/overview', src: '历史 K 线面板（日/周/月）', freq: '日/周/月', cov: '见形态页', upd: (CHH && CHH.last) || '—' },
      { id: 'announce', name: '公告', api: '/stock/api/announce', src: '巨潮/东财公告聚合', freq: '日', cov: '近 180 天重要公告', upd: asof }
    ];
    $('#dSrcCount').textContent = srcs.length + ' 个';
    $('#dSrcBadge').textContent = srcs.length + ' 个 dataset';
    UI.table('#dSources', [
      { key: 'name', label: 'dataset', fmt: function (v, r) { return '<span id="source-' + esc(r.id) + '">' + esc(v) + '</span>'; } },
      { key: 'api', label: '接口' }, { key: 'src', label: '来源' }, { key: 'freq', label: '频率' },
      { key: 'cov', label: '覆盖' }, { key: 'upd', label: '最近更新' }
    ], srcs, '图脚「来源」锚点 #source-<id> · 缺就写缺');

    /* 02 质量 */
    var dq = (T && T.data_quality) || {};
    var mods = dq.modules || {};
    var rows = Object.keys(mods).map(function (k) {
      var m = mods[k];
      return { name: m.name || k, status: m.status || '—', label: m.label || '—', date: m.data_date || '—', detail: m.detail || '' };
    });
    $('#dQualBadge').textContent = rows.length + ' 模块';
    UI.table('#dQuality', [
      { key: 'name', label: '模块' }, { key: 'status', label: '状态' }, { key: 'label', label: '标签' },
      { key: 'date', label: '数据日' }, { key: 'detail', label: '说明' }
    ], rows, 'data_quality · 状态/延迟/缺页/覆盖');
    $('#dQualNote').innerHTML = '<b>快照 vs 面板</b>：快照日 ' + esc(asof) + '（交易所收盘清算后）与面板日 ' + esc(panel) +
      '（日线面板最后完整交易日）可能差一天；两者分列展示，不混算、不互相补全。' +
      (dq.note ? '<br>' + esc(dq.note) : '');

    /* 03 口径 */
    var cal = [
      ['指数', '宽基指数日线为不复权收盘；归一化以所选区间首个共同交易日=100，只对该区间有效。'],
      ['行业', '申万一级行业指数=流通市值加权；「个股等权平均」=每只股票同权。两者不混用、不并线。今日=官方 markup，近20/60日=收盘比。'],
      ['波动', '20 日年化波动率=滚动20日收益率标准差×√252；分位=近5年窗口内位置。描述已实现幅度，不是风险评级。'],
      ['ETF', '估算净申购/净赎回=份额变化×当日收盘价，只是估算，≠实际资金净流入，也不是「国家队」。日/周/月为不同采样末值不混加。'],
      ['估值', 'PE/PB 整体法（加权）与等权是两条线；乐咕月度（月末）与申万日频来源/频率不同，分位各自窗口内算，不混算。样本<12不给分位。'],
      ['形态', '80% 区间=相似片段后续路径分位带（名义80%，实测覆盖率另列）；medoid=最典型路径。只描述已发生，不预测方向、不给涨跌概率。']
    ];
    $('#dCaliber').innerHTML = cal.map(function (c) { return '<dt>' + esc(c[0]) + '</dt><dd>' + esc(c[1]) + '</dd>'; }).join('');

    /* 04 glossary 全量 */
    var ids = Object.keys(G);
    $('#dGloss').innerHTML = ids.map(function (id) {
      var e = G[id];
      return '<div id="gloss-' + esc(id) + '" style="border-bottom:1px solid var(--line-2);padding:10px 0">' +
        '<b style="font-size:13px">' + esc(e.name) + '</b> <span class="ui-badge">' + esc(id) + '</span>' +
        '<p style="font-size:12.5px;margin:6px 0 0;color:var(--ink-2)">' + esc(e.what) + '</p>' +
        '<p style="font-size:11.5px;margin:4px 0 0;color:var(--ink-3)"><b>能</b>：' + esc(e.can) + '</p>' +
        '<p style="font-size:11.5px;margin:2px 0 0;color:var(--amber)"><b>不能</b>：' + esc(e.cannot) + '</p>' +
        '<p style="font-size:11px;margin:2px 0 0;color:var(--ink-4)">来源：' + esc(e.source) + ' · 口径：' + esc(e.caliber) + '</p></div>';
    }).join('');

    /* 05 验证 */
    var vd = [
      ['regime-validation', '288 项检验；仅「波动→已实现波动」通过全部检验；广度/行业/ETF 对未来收益大多不稳健 → 阶段页只回放已实现波动与广度。'],
      ['vol-regime', '五档波动区间为描述刻度；档位→未来已实现波动单调，→收益不稳健。'],
      ['validation（紫线/区间）', '80% 区间实测覆盖率与名义 80% 可能不同；medoid 不保证比持平假设更准（回放 better_than_flat 照实显示）。'],
      ['track', '按 H 档位汇总历史跟踪；样本不足的档位照实写「还没汇总」。']
    ];
    $('#dValid').innerHTML = vd.map(function (c) { return '<dt>' + esc(c[0]) + '</dt><dd>' + esc(c[1]) + '</dd>'; }).join('');

    /* 06 缺口 */
    var gaps = [
      '不做：预测/目标价/北向/两融/成分股权重/指数自算 PE/日频指数估值。',
      '覆盖不足：中证2000 约3.4年、科创50 约6.5年 → 无10年分位；行业日线仅2023起 → 无5/10年分位。',
      '待核实：乐咕指数成分股口径（是否当期成分回溯）、亏损公司处理方式未随接口披露。',
      'ETF 估算≠实际净流入；份额公示收盘清算后（约17:00），盘中看不到。',
      '成交额无日频历史 → 首页不伪造成交额 spark。'
    ];
    $('#dGaps').innerHTML = gaps.map(function (g) { return '<li>' + esc(g) + '</li>'; }).join('');

    /* 07 变更 */
    UI.table('#dChange', [
      { key: 'v', label: '版本' }, { key: 'date', label: '数据日期' }, { key: 'note', label: '说明' }
    ], [
      { v: 'v4 重建', date: panel, note: 'P5 Step 0–5：数据层 + 前端地基 + 市场/个股/研究四页/形态/自选/数据与说明；旧 API 零改动' },
      { v: 'v3 档案', date: '—', note: '旧「纸本晨报」五入口为 v3 档案，保留于 legacy 静态与 docs' }
    ], '变更记录 · 重建进度见 docs/rebuild/README.md');
    document.body.dataset.dataReady = '1';
    UI.initGloss();
  }

  global.Atlas.ready(function () {
    Promise.all([
      get('/api/today'), get('/api/market_history'), get('/api/index_history'), get('/api/industry_history'),
      get('/api/index_valuation'), get('/api/style_pe'), get('/api/share_history'), get('/compare/api/health?market=all')
    ]).then(function (r) {
      try { build.apply(null, r); } catch (e) { console.error(e); }
    });
  });
})(window);
