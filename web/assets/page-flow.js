/* ==========================================================================
   A股图鉴 · v4 正式前端 — 资金研究（Step 3 第 4 页）
   数据：/api/share_history（日/周/月：份额 × 上证 × 估算净申购）
         /api/today（national：核心 8 / 观察 13 / 异动 15 / 9 天历史；regime.etf：5 组 / 连续天数）
   约定：页面只整理 spec，坐标轴 / 时间范围 / 悬停 / 缩放 / 图例 / 缺失全部由
         AtlasChart.mount 组件层负责。
   口径：估算净申购 = 份额变化 × 当日收盘价；只是估算，不等于实际资金净流入，
         也不是「国家队」。日/周/月为不同采样末值，不混加。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc;

  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function sign(v, d) { return finite(v) ? (v > 0 ? '+' : '') + Number(v).toFixed(d === undefined ? 1 : d) : '—'; }
  function pct(v) { return finite(v) ? (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%' : '—'; }
  function cls(v) { return !finite(v) ? 'flat' : v > 0 ? 'up' : v < 0 ? 'down' : 'flat'; }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function updown(v) { return v >= 0 ? 'var(--up)' : 'var(--down)'; }
  function dstr(s) { return String(s || '').slice(0, 10); }
  function md(s) { return String(s || '').slice(5, 10); }
  function fail(sel, msg) { var e = $(sel); if (e) e.innerHTML = '<div class="ui-empty">' + esc(msg || '数据暂不可用') + '</div>'; }
  function get(p) {
    return fetch(p, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).catch(function (e) { return { ok: false, error: String(e) }; });
  }

  var PERIODS = [{ key: 'd', label: '日' }, { key: 'w', label: '周' }, { key: 'm', label: '月' }];
  var PLABEL = { d: '日频', w: '周频末值', m: '月频末值' };
  /* 不同采样频率下「近 1/3/5 年」对应的点数不同；历史只有 5 年整，
     日频 1216 < 1250、周频 256 < 260 → 「近5年」档历史不足，由组件层禁用并写明 */
  var RANGE_N = { d: { '1y': 250, '3y': 750, '5y': 1250 },
                  w: { '1y': 52, '3y': 156, '5y': 260 },
                  m: { '1y': 12, '3y': 36, '5y': 60 } };
  function rangeSpec(period) {
    var n = RANGE_N[period] || RANGE_N.w;
    return { options: [{ key: '1y', label: '近1年', n: n['1y'] }, { key: '3y', label: '近3年', n: n['3y'] },
                       { key: '5y', label: '近5年', n: n['5y'] },
                       { key: 'all', label: '全部', n: Infinity }], default: '3y' };
  }

  function build(SH, T) {
    var periods = (SH && SH.ok !== false && SH.periods) || {};
    var names = (SH && SH.names) || {}, codes = (SH && SH.codes) || [];
    var N = (T || {}).national || {}, E = ((T || {}).regime || {}).etf || {};
    if (!periods.w || !(periods.w.x || []).length) { fail('#f-share', 'ETF 份额历史暂不可用'); return; }
    var state = { period: 'w', pool: 'watch', charts: {} };
    function P() { return periods[state.period] || periods.w; }

    /* ---------- 页头 ---------- */
    $('#fCoreCount').textContent = codes.length + ' 只宽基';
    $('#fHist').textContent = (SH.start || '—') + ' → ' + (SH.end || '—') + ' · ' + (SH.n_days || '—') + ' 个交易日';
    $('#fAsOf').textContent = N.date || SH.end || '—';
    $('#fPrev').textContent = N.prev_date || '—';
    var chip = $('#asofChip'); if (chip) chip.textContent = '份额公示 ' + (N.date || SH.end || '—');
    var rail = $('#railStatus'); if (rail) rail.textContent = '资金研究 · 份额公示 ' + (N.date || SH.end || '—');
    var cov = (N.data_status || {}).core_coverage || {};
    $('#fHeadPills').innerHTML =
      '<span class="chip accent">核心池 ' + codes.length + ' 只 · ' + (cov.complete ? '公示完整' : '公示有缺') + '</span>' +
      '<span class="chip">估算净申购 · 不是实际净流入</span>' +
      '<span class="chip amber">不是「国家队」· 收盘清算后公布</span>' +
      '<span class="chip" data-gloss="口径">描述已发生 · 不做预测</span>';
    $('#fScopeNote').innerHTML = '<b>口径</b>：' + esc(N.note || '份额变化 = 一级市场净申购；金额 ≈ 份额变动 × 当日收盘价（近似）。') +
      '<br><b>数据状态</b>：' + esc((N.data_status || {}).detail || '—') + '（核心池 ' + (cov.actual || '—') + '/' + (cov.expected || '—') + '）。';

    /* ---------- 01 份额 × 上证 ---------- */
    function shareSpec() {
      var p = P(), xs = p.x || [];
      return {
        type: 'line', title: '核心池 ETF 总份额 × 上证指数 · ' + PLABEL[state.period],
        subtitle: '左轴 = 总份额（亿份）· 右轴 = 上证指数（点）· ' + xs.length + ' 个采样点',
        height: 320, endLabels: true, x: xs, xLabels: xs.map(dstr), xTicks: 7,
        series: [
          { name: '核心池总份额', color: mk(0), width: 1.9, area: true, areaOpacity: .10, values: p.core || [] },
          { name: '上证指数（右轴）', color: mk(3), width: 1.4, axis: 'r', values: p.idx || [] }
        ],
        yLeft: { fmt: function (v) { return num(v, 0); }, ticks: 4 },
        yRight: { fmt: function (v) { return num(v, 0); }, ticks: 4 },
        range: rangeSpec(state.period), legend: true, zoom: true,
        tip: function (j, vx, a) {
          var k = a + j, c = (p.core || [])[k], i2 = (p.idx || [])[k], n2 = (p.net || [])[k];
          return '<div class="th">' + esc(xs[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(0) + '"></span>总份额</span><b>' + num(c, 1) + ' 亿份</b></div>' +
            '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(3) + '"></span>上证指数</span><b>' + num(i2, 2) + '</b></div>' +
            '<div class="tr"><span class="lbl">估算净申购</span><b>' + sign(n2, 1) + ' 亿</b></div>';
        },
        source: '上交所 / 深交所 每日 ETF 份额 · 新浪指数', asof: SH.end,
        scope: '核心池 ' + codes.length + ' 只 · ' + PLABEL[state.period] + ' · ' + xs.length + ' 点',
        note: '份额与点位放一起只看「是否同步」，不代表资金推动指数；二级市场买卖不改变份额。日/周/月是不同采样末值，不混加。'
      };
    }

    /* ---------- 02 估算净申购 ---------- */
    function netSpec() {
      var p = P(), xs = p.x || [], net = p.net || [];
      var every = xs.length > 120 ? Math.ceil(xs.length / 12) : (xs.length > 40 ? 4 : 1);
      return {
        type: 'bars', title: '估算净申购 / 净赎回 · ' + PLABEL[state.period],
        subtitle: '份额变化 × 当日收盘价（亿元）· 红 = 净申购、绿 = 净赎回 · 只是估算',
        height: 300, values: net, labels: xs.map(state.period === 'd' ? md : dstr), labelEvery: every,
        color: function (v) { return updown(v); },
        yfmt: function (v) { return num(v, 0); },
        range: rangeSpec(state.period), zoom: true,
        tip: function (j, vx, a) {
          var k = a + j;
          return '<div class="th">' + esc(xs[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl">' + (net[k] >= 0 ? '估算净申购' : '估算净赎回') + '</span><b>' + sign(net[k], 1) + ' 亿</b></div>' +
            '<div class="tr"><span class="lbl">总份额</span><b>' + num((p.core || [])[k], 1) + ' 亿份</b></div>';
        },
        source: '上交所 / 深交所 每日 ETF 份额', asof: SH.end,
        scope: '估算口径 · ' + PLABEL[state.period] + ' · 不是实际资金净流入',
        note: '估算 = 份额变化 × 当日收盘价，只是近似；份额增加也可能是套利 / 机构 / 险资，不是「国家队」。'
      };
    }
    function histSpec() {
      var h = N.history || [];
      return {
        type: 'bars', title: '近 ' + h.length + ' 个公示日 · 估算净申购',
        subtitle: '核心池合计（亿元）· 缺日不补零、不连线',
        height: 210, values: h.map(function (d) { return d.money_yi; }), labels: h.map(function (d) { return md(d.date); }),
        color: function (v) { return updown(v); }, showValues: true,
        yfmt: function (v) { return num(v, 0); }, vfmt: function (v) { return sign(v, 0); },
        tip: function (i) {
          var d = h[i];
          return '<div class="th">' + esc(d.date) + '</div>' +
            '<div class="tr"><span class="lbl">估算净申购</span><b>' + sign(d.money_yi, 1) + ' 亿</b></div>' +
            '<div class="tr"><span class="lbl">份额变动</span><b>' + sign(d.delta_yi, 1) + ' 亿份</b></div>';
        },
        source: '上交所 / 深交所 每日 ETF 份额', asof: N.date,
        scope: '核心池合计 · 公示日 · 估算口径',
        note: '连续天数按「估算金额 > 0」的连续公示日计；中间若有净赎回日会重新计数。'
      };
    }
    function renderStreak() {
      $('#fStreakDays').textContent = E.streak_days || '—';
      $('#fStreakSub').textContent = '状态：' + (E.state || '—') + ' · 方向：' + (E.streak_dir || '—') + ' · 截至 ' + (E.date || '—');
      $('#fStreakStats').innerHTML =
        '<div><span>近 5 日合计</span><b class="' + cls(E.last5_money_yi) + '">' + sign(E.last5_money_yi, 1) + ' 亿</b></div>' +
        '<div><span>当日估算</span><b class="' + cls(E.today_money_yi) + '">' + sign(E.today_money_yi, 1) + ' 亿</b></div>' +
        '<div><span>分组结构差</span><b>' + num(E.group_spread_yi, 1) + ' 亿</b></div>';
      $('#fNetBadge').textContent = '公示日 ' + (N.date || '—') + ' · 连续 ' + (E.streak_days || '—') + ' 天';
      $('#fHistSrc').textContent = '近 ' + (N.n_history_days || (N.history || []).length) + ' 个公示日 · 合计 ' + sign(N.history_sum_money_yi, 1) + ' 亿';
      $('#fNetNote').innerHTML = '<b>进出首位</b>：估算净申购最多 ' + esc((E.top_inflow || {}).name || '—') +
        '（' + sign((E.top_inflow || {}).money_yi, 1) + ' 亿）；净赎回最多 ' + esc((E.top_outflow || {}).name || '—') +
        '（' + sign((E.top_outflow || {}).money_yi, 1) + ' 亿）。<b>这只是份额变化的估算</b>，不能据此判断谁在买、也不能当买卖信号。';
    }

    /* ---------- 03 核心池 8 只 ---------- */
    function coreSpec() {
      var p = P(), xs = p.x || [], etf = p.etf || {};
      return {
        type: 'line', title: '核心池 ' + codes.length + ' 只 · 各自份额（亿份）· ' + PLABEL[state.period],
        subtitle: '图例可开关单只 · 悬停看当日 8 只份额',
        height: 320, endLabels: true, x: xs, xLabels: xs.map(dstr), xTicks: 7,
        series: codes.map(function (c, k) {
          return { name: names[c] || c, color: mk(k), width: 1.5, values: etf[c] || [] };
        }),
        yLeft: { fmt: function (v) { return num(v, 0); }, ticks: 4 },
        range: rangeSpec(state.period), legend: true, zoom: true,
        tip: function (j, vx, a) {
          var k = a + j;
          return '<div class="th">' + esc(xs[k] || '') + '</div>' + codes.map(function (c, q) {
            var v = (etf[c] || [])[k];
            return '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(q) + '"></span>' +
              esc(names[c] || c) + '</span><b>' + (finite(v) ? num(v, 1) + ' 亿份' : '—') + '</b></div>';
          }).join('');
        },
        source: '上交所 / 深交所 每日 ETF 份额', asof: SH.end,
        scope: '核心池 ' + codes.length + ' 只 · ' + PLABEL[state.period],
        note: '各只份额独立披露；缺失不补零、不跨缺口连线。份额单位亿份，不是金额。'
      };
    }
    function renderCoreTable() {
      var rows = N.core || [];
      $('#fCoreBadge').textContent = '公示日 ' + (N.date || '—');
      $('#fCoreSub').textContent = '份额 / 变动 / 估算金额 / 当日涨跌 · 公示日 ' + (N.date || '—') + '（前一日 ' + (N.prev_date || '—') + '）';
      $('#fCoreCoverage').textContent = '核心池覆盖 ' + (cov.actual || rows.length) + '/' + (cov.expected || codes.length) +
        ((cov.missing || []).length ? ' · 缺：' + cov.missing.join(',') : ' · 完整');
      UI.table('#fCoreTable', [
        { key: 'name', label: 'ETF' }, { key: 'code', label: '代码' },
        { key: 'shares_yi', label: '份额(亿份)' },
        { key: 'delta_yi', label: '变动(亿份)', fmt: function (v) { return '<span class="' + cls(v) + '">' + sign(v, 2) + '</span>'; } },
        { key: 'delta_pct', label: '变动%', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
        { key: 'money_yi', label: '估算金额(亿)', fmt: function (v) { return '<span class="' + cls(v) + '">' + sign(v, 1) + '</span>'; } },
        { key: 'pct_chg', label: '当日涨跌', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } }
      ], rows.map(function (r) {
        return { name: r.name, code: r.code, shares_yi: num(r.shares_yi, 1), delta_yi: r.delta_yi,
                 delta_pct: r.delta_pct, money_yi: r.money_yi, pct_chg: r.pct_chg };
      }), '核心池 ' + rows.length + ' 只 · 估算金额 = 份额变动 × 当日收盘价（近似）');
    }

    /* ---------- 04 分组结构 ---------- */
    function groupsSpec() {
      var g = E.groups || [];
      return {
        type: 'bars', title: '按跟踪指数分组 · 当日估算净申购（亿元）',
        subtitle: '红 = 净申购、绿 = 净赎回 · 看资金偏向哪类宽基',
        height: 300, values: g.map(function (d) { return d.money_yi; }), labels: g.map(function (d) { return d.name; }),
        color: function (v) { return updown(v); }, showValues: true,
        yfmt: function (v) { return num(v, 0); }, vfmt: function (v) { return sign(v, 1); },
        tip: function (i) {
          var d = g[i];
          return '<div class="th">' + esc(d.name) + '</div>' +
            '<div class="tr"><span class="lbl">估算净申购</span><b>' + sign(d.money_yi, 1) + ' 亿</b></div>';
        },
        source: '交易所 ETF 份额公示 · 按跟踪指数分组', asof: E.date || N.date,
        scope: '当日 · 估算口径 · ' + g.length + ' 组',
        note: '分组只描述当日申赎偏向，不是行业推荐，也不代表之后涨跌。'
      };
    }
    function renderGroups() {
      var g = E.groups || [];
      var mx = Math.max.apply(null, g.map(function (d) { return Math.abs(d.money_yi || 0); }).concat([1]));
      $('#fGroupBadge').textContent = g.length + ' 组 · 公示日 ' + (E.date || N.date || '—');
      $('#fGroupSub').textContent = '最大组 ' + ((g[0] || {}).name || '—') + ' · 结构差 = 最大组 − 最小组';
      $('#fGroupSpread').textContent = '结构差 ' + num(E.group_spread_yi, 1) + ' 亿';
      $('#fGroupBars').innerHTML = g.map(function (d) {
        var w = Math.abs(d.money_yi || 0) / mx * 50;
        return '<div class="row"><span>' + esc(d.name) + '</span>' +
          '<span class="track"><i style="left:' + (d.money_yi >= 0 ? 50 : 50 - w) + '%;width:' + w + '%;background:' + updown(d.money_yi) + '"></i></span>' +
          '<span class="v ' + cls(d.money_yi) + '">' + sign(d.money_yi, 1) + '</span></div>';
      }).join('');
    }

    /* ---------- 05 观察池 / 异动 ---------- */
    function renderPool() {
      var isWatch = state.pool === 'watch';
      var rows = isWatch ? (N.watch || []) : (N.movers || []);
      $('#fPoolTitle').textContent = isWatch ? '观察池 ' + rows.length + ' 只 · 今日申赎' : '异动榜 ' + rows.length + ' 只 · 按份额变动幅度';
      $('#fPoolSub').textContent = isWatch ? '观察池不构成推荐；估算金额 = 份额变动 × 当日收盘价'
        : '按 |份额变动%| 排序；异动不等于资金意图，也不构成买卖建议';
      UI.table('#fPoolTable', [
        { key: 'name', label: 'ETF' }, { key: 'code', label: '代码' },
        { key: 'shares_yi', label: '份额(亿份)' },
        { key: 'delta_yi', label: '变动(亿份)', fmt: function (v) { return '<span class="' + cls(v) + '">' + sign(v, 2) + '</span>'; } },
        { key: 'delta_pct', label: '变动%', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
        { key: 'money_yi', label: '估算金额(亿)', fmt: function (v) { return '<span class="' + cls(v) + '">' + sign(v, 1) + '</span>'; } }
      ], rows.map(function (r) {
        return { name: r.name, code: r.code, shares_yi: num(r.shares_yi, 1),
                 delta_yi: r.delta_yi, delta_pct: r.delta_pct, money_yi: r.money_yi };
      }), (isWatch ? '观察池' : '异动榜') + ' · 公示日 ' + (N.date || '—') + ' · 估算口径');
      document.body.dataset.flowPool = state.pool;
    }

    /* ---------- 切换：一律 setData ---------- */
    function refreshPeriod() {
      var S = state.charts;
      S.share.setData(shareSpec());
      S.net.setData(netSpec());
      S.core.setData(coreSpec());
      document.body.dataset.flowPeriod = state.period;
    }

    /* 首次 mount：5 个实例，此后只 setData */
    state.charts.share = CH.mount('#f-share', shareSpec());
    state.charts.net = CH.mount('#f-net', netSpec());
    state.charts.hist = CH.mount('#f-hist', histSpec());
    state.charts.core = CH.mount('#f-core', coreSpec());
    state.charts.groups = CH.mount('#f-groups', groupsSpec());
    renderStreak(); renderCoreTable(); renderGroups(); renderPool();

    UI.seg('#fPeriod', PERIODS, function (k) { state.period = k; refreshPeriod(); }, 'w');
    UI.seg('#fPool', [{ key: 'watch', label: '观察池 13' }, { key: 'movers', label: '异动 15' }],
      function (k) { state.pool = k; renderPool(); }, 'watch');

    document.body.dataset.flowPeriod = 'w';
    document.body.dataset.flowReady = '1';
    UI.initGloss();
  }

  function init() {
    Promise.all([get('/api/share_history'), get('/api/today')]).then(function (r) {
      try { build(r[0], r[1]); }
      catch (e) {
        console.error('资金页初始化失败', e);
        fail('#f-share', '初始化失败：' + e.message);
        document.body.dataset.flowReady = '0';
      }
    });
  }

  global.Atlas.ready(init);
})(window);
