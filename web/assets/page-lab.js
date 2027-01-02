/* ==========================================================================
   Step 2A/2B 真实数据复用：Step 1 新 API → 同一套 AtlasChart.mount(spec)
   页面脚本只负责把接口数据整理成 spec；交互 / 取色 / 缺失 / 主题重绘全部由组件层负责。
   ========================================================================== */
(function (global) {
  'use strict';

  var UI = global.AtlasUI;
  var CH = global.AtlasChart;
  var P = CH.palette();
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function get(u) {
    return fetch(u).then(function (r) { return r.json(); })
      .catch(function (e) { return { ok: false, error: String(e) }; });
  }
  function badge(name, j) {
    var ok = j && j.ok !== false;
    return '<span class="ui-badge ' + (ok ? 'ok' : 'warn') + '">' + name + ' · ' +
      (ok ? 'ok' : '失败') + (ok && j.asof ? ' · ' + j.asof : '') + '</span>';
  }
  function fail(where, why) {
    var d = document.querySelector(where);
    if (d) d.innerHTML = '<div class="chart-empty">暂无数据：' + UI.esc(why || '接口不可用') + '</div>';
  }
  function RANGE(opts, def) { return { options: opts, default: def }; }
  var D5 = [{ key: '3m', label: '近3月', n: 60 }, { key: '6m', label: '近6月', n: 120 },
            { key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 },
            { key: 'all', label: '全部', n: Infinity }];

  function build(mh, ih, iv, sw, sp) {
    /* ---------- 市场首页 02 节：温度 ---------- */
    if (mh.ok !== false && mh.dates) {
      CH.mount('#lab-temp', {
        type: 'line', title: '市场温度 · 上涨家数占比',
        subtitle: '日频 · 面板 5,149 只 · 20 日均线 · 65% / 35% 描述性经验阈值',
        unit: '%', height: 320, endLabels: true,
        x: mh.dates, xLabels: mh.dates.map(function (d) { return d.slice(0, 7); }),
        series: [
          { name: '当日上涨占比', values: mh.up_ratio, color: mk(1), width: 1.4, opacity: .85 },
          { name: '20 日均线', values: mh.up_ratio_ma20, color: mk(0), width: 2 }
        ],
        hlines: [
          { value: 65, label: '65% 经验阈值', color: 'var(--up)' },
          { value: 35, label: '35% 经验阈值', color: 'var(--down)' }
        ],
        yLeft: { fmt: function (v) { return v.toFixed(0) + '%'; }, min: 0, max: 100 },
        range: RANGE(D5, '1y'), legend: true, zoom: true,
        source: 'A股日线面板', asof: mh.asof, scope: '历史仅面板 5,149 只；今日快照另列不并入',
        note: '历史曲线只用面板 5,149 只；今日同口径快照与全市场 5,586 只另列，不并线、不进均线。阈值只是描述性刻度，不是预测模型。'
      });
    } else fail('#lab-temp', mh.error);

    /* ---------- 市场首页 01 节：9 指数归一化 ---------- */
    if (ih.ok !== false && ih.indices && ih.indices.length) {
      var base = ih.indices[0].dates;
      var ss = ih.indices.map(function (d, k) {
        var m = {};
        d.dates.forEach(function (dt, i) { m[dt] = d.close[i]; });
        return { name: d.name, color: mk(k), width: k === 0 ? 2 : 1.4,
                 values: base.map(function (dt) { return m[dt] === undefined ? null : m[dt]; }) };
      });
      CH.mount('#lab-index', {
        type: 'line', title: '主要指数 · 归一化走势',
        subtitle: '区间起点 = 100 · 区间/缩放切换后基线重算 · 点图例开关',
        height: 340, normalize: true, endLabels: true,
        x: base, xLabels: base.map(function (d) { return d.slice(0, 7); }),
        series: ss,
        range: RANGE(D5, '1y'), legend: true, zoom: true,
        source: '新浪财经 · 指数日线（不复权）', asof: ih.asof, scope: '同区间归一化',
        note: '归一化由组件提供（spec.normalize），页面没有自己写坐标轴或基线计算；缺的日期留 null，不补零。'
      });
    } else fail('#lab-index', ih.error);

    /* ---------- 市场首页 03 节：波动水位（双轴） ---------- */
    if (mh.ok !== false && mh.vol20) {
      CH.mount('#lab-vol', {
        type: 'line', title: '波动水位 · 20 日波动率与分位',
        subtitle: '左轴 = 波动率(%) · 右轴 = 历史分位(%)',
        height: 260, x: mh.dates, xLabels: mh.dates.map(function (d) { return d.slice(0, 7); }),
        series: [
          { name: '20 日波动率', values: mh.vol20, color: mk(0), width: 1.8, area: true },
          { name: '波动分位（右轴）', values: mh.vol20_pctl, color: mk(3), width: 1.3, axis: 'r' }
        ],
        yLeft: { fmt: function (v) { return v.toFixed(0) + '%'; } },
        yRight: { fmt: function (v) { return v.toFixed(0) + '%'; } },
        range: RANGE(D5, '3y'), legend: true, zoom: true,
        source: 'A股日线面板', asof: mh.asof, scope: '等权全市场（panel.mkt）',
        note: '双轴只在量纲与语义都不同时使用；右轴系列已在图例标出。'
      });
    } else fail('#lab-vol', mh.error);

    /* ---------- 市场首页 04 节：行业热力 ---------- */
    if (sw.ok !== false && sw.snapshot) {
      CH.mount('#lab-heat', {
        type: 'treemap', title: '申万一级行业 · 热力',
        subtitle: '面积 = 流通市值（亿元）· 色 = 当日涨跌', height: 320,
        items: sw.snapshot.map(function (s) {
          return { name: s.name, value: Math.max(1, s.mv_yi || 0), pct: s.pct || 0 };
        }),
        zoom: false, legend: false,
        source: '申万宏源 · 指数分析日报', asof: sw.asof, scope: '申万一级行业指数（流通市值加权）',
        note: '热力为 HTML 格子（非 SVG）；hover 给全字段，点击回调留给后续页面接行业详情。'
      });
    } else fail('#lab-heat', sw.error);

    /* ---------- 市场首页 02 节补充：涨跌停家数（bars） ---------- */
    if (mh.ok !== false && mh.limit_up) {
      var n = Math.min(60, mh.dates.length), from = mh.dates.length - n;
      CH.mount('#lab-limit', {
        type: 'bars', title: '涨跌停净家数 · 近 60 日', subtitle: '涨停家数 − 跌停家数',
        unit: '家', height: 220,
        values: mh.dates.slice(from).map(function (_, i) {
          var u = mh.limit_up[from + i], d = mh.limit_down[from + i];
          return (u == null || d == null) ? null : u - d;
        }),
        labels: mh.dates.slice(from).map(function (d) { return d.slice(5); }),
        labelEvery: 10, zoom: false, legend: false,
        source: 'A股日线面板', asof: mh.asof, scope: '面板 5,149 只',
        note: '正负柱沿用红涨绿跌；缺失档位留空，不补零。'
      });
    } else fail('#lab-limit', mh.error);

    /* ---------- 市场首页 06 节：4 风格 PE ---------- */
    if (sp.ok !== false && sp.dates && sp.series) {
      CH.mount('#lab-style', {
        type: 'line', title: '风格估值 · 申万大盘/中盘/小盘/新股 PE',
        subtitle: '日频 · 整体法滚动 PE（对数差异大，可关图例看单条）', height: 280,
        x: sp.dates, xLabels: sp.dates.map(function (d) { return d.slice(0, 7); }),
        series: (sp.indices || []).map(function (d, k) {
          return { name: d.short || d.name, values: sp.series[d.code], color: mk(k), width: 1.6 };
        }),
        yLeft: { fmt: function (v) { return v.toFixed(0); } },
        range: RANGE([{ key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 },
                      { key: '5y', label: '近5年', n: 1250 }, { key: 'all', label: '全部', n: Infinity }], '3y'),
        legend: true, zoom: true,
        source: '申万宏源 · 指数分析日报', asof: sp.latest_date, scope: '整体法滚动 PE',
        note: '同一套 line 组件，只换了 spec 的 series 与 range。'
      });
    } else fail('#lab-style', sp.error);

    /* ---------- 估值页：7 指数月度 PE + 分位带，setData 切换 ---------- */
    if (iv.ok !== false && iv.indices && iv.indices.length) {
      function valSpec(d) {
        var st = (d.stats && d.stats.pe && d.stats.pe['5y']) || {};
        return {
          type: 'line', title: d.name + ' · PE 历史（月度）',
          subtitle: '月度 · 整体法 PE(TTM) · 20–80 分位带 / 中位线（近 5 年窗口）',
          height: 320, unit: '倍',
          x: d.dates, xLabels: d.dates.map(function (s) { return s.slice(0, 7); }),
          series: [{ name: 'PE(TTM)', values: d.pe, color: mk(0), width: 2 }],
          hbands: (st.p20 != null && st.p80 != null) ?
            [{ hi: st.p80, lo: st.p20, label: '20–80 分位带', color: 'var(--accent)', opacity: .07 }] : [],
          hlines: st.p50 != null ? [{ value: st.p50, label: '近5年中位', color: 'var(--ink-4)' }] : [],
          yLeft: { fmt: function (v) { return v.toFixed(1); } },
          range: RANGE([{ key: '5y', label: '近5年', n: 60 }, { key: '10y', label: '近10年', n: 120 },
                        { key: 'all', label: '全部', n: Infinity }], '5y'),
          legend: false, zoom: true, endLabels: true,
          source: '乐咕乐股 · 月度', asof: iv.asof,
          scope: (d.coverage ? d.coverage.years + ' 年覆盖' : '月度'),
          note: '若 10 年窗口超出可用月度点数，组件会禁用该档并写「历史不足」，不给假分位。'
        };
      }
      var valChart = CH.mount('#lab-val', valSpec(iv.indices[0]));
      UI.seg('#valPick', iv.indices.map(function (d) { return { key: d.key, label: d.name }; }),
        function (key) {
          var d = iv.indices.filter(function (x) { return x.key === key; })[0];
          if (d && valChart) valChart.setData(valSpec(d));
        }, iv.indices[0].key);
    } else fail('#lab-val', iv.error);

    /* 状态条 */
    var status = document.getElementById('labStatus');
    if (status) status.innerHTML = [
      badge('/api/market_history', mh), badge('/api/index_history', ih),
      badge('/api/index_valuation', iv), badge('/api/industry_history', sw),
      badge('/api/style_pe', sp)
    ].join('');
  }

  function init() {
    Promise.all([
      get('/api/market_history'), get('/api/index_history'), get('/api/index_valuation'),
      get('/api/industry_history'), get('/api/style_pe')
    ]).then(function (r) { build.apply(null, r); });
  }

  global.Atlas.ready(init);
})(window);
