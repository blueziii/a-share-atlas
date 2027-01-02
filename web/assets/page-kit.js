/* ==========================================================================
   Step 2A/2B 组件陈列室：6 种图型 + 4 类交互 + 缺失/空态/历史不足
   全部走 AtlasChart.mount(host, spec)；页面不写坐标轴、不写 tooltip DOM。
   ========================================================================== */
(function (global) {
  'use strict';

  var UI = global.AtlasUI;
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }

  /* ---- 确定性合成数据 ---- */
  function LCG(seed) {
    var s = seed >>> 0;
    return function () { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
  }
  function pad(x) { return String(x).padStart(2, '0'); }
  function iso(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function dates(n) {
    var out = [], d = new Date(2021, 0, 4);
    while (out.length < n) {
      var w = d.getDay();
      if (w !== 0 && w !== 6) out.push(iso(d));
      d.setDate(d.getDate() + 1);
    }
    return out;
  }
  function walk(n, base, vol, seed) {
    var r = LCG(seed), v = base, out = [];
    for (var i = 0; i < n; i++) { v = v * (1 + (r() - 0.48) * vol); out.push(Math.round(v * 100) / 100); }
    return out;
  }
  function gaps(a, spans) {
    spans.forEach(function (s) { for (var i = s[0]; i < s[1]; i++) a[i] = null; });
    return a;
  }

  var N = 1200;
  var X = dates(N);
  var ASOF = X[N - 1];
  var A = gaps(walk(N, 100, .018, 11), [[200, 206], [560, 565], [900, 908]]);
  A[N - 1] = null;                      // 今日快照不并入历史序列
  var B = walk(N, 100, .013, 29), Cc = walk(N, 100, .022, 47);

  var RANGE5 = {
    options: [
      { key: '3m', label: '近3月', n: 60 },
      { key: '6m', label: '近6月', n: 120 },
      { key: '1y', label: '近1年', n: 250 },
      { key: '3y', label: '近3年', n: 750 },
      { key: 'all', label: '全部', n: Infinity }
    ], default: '1y'
  };
  var FOOT = { source: '合成数据（组件陈列室，可复现）', asof: ASOF, scope: '同一序列同一口径' };

  function spec(extra) {
    return Object.assign({}, FOOT, extra);
  }

  function init() {
    /* 01 主折线：range / legend / zoom / hover / 缺失 全在同一张图上 */
    global.chartLine = global.AtlasChart.mount('#c-line', spec({
      type: 'line',
      title: '归一化走势 · 三条序列',
      subtitle: '起点 = 100 · 悬停看读数 · 拖拽框选或滚轮缩放 · 点图例开关',
      unit: '点', height: 320, endLabels: true,
      x: X, xLabels: X.map(function (d) { return d.slice(0, 7); }),
      series: [
        { name: '序列 A（含缺口）', values: A, color: mk(0), width: 2 },
        { name: '序列 B', values: B, color: mk(1), width: 1.6 },
        { name: '序列 C', values: Cc, color: mk(2), width: 1.6 }
      ],
      hlines: [{ value: 100, label: '起点 100', color: 'var(--ink-4)' }],
      yLeft: { fmt: function (v) { return v.toFixed(0); } },
      range: RANGE5, legend: true, zoom: true,
      note: '缺口处断开、不补零；图例关闭后 y 轴按剩余序列重算；缩放只改可视窗口，不改数据。'
    }));

    /* 02 直方图 */
    var histVals = [], histLabels = [];
    for (var i = -6; i <= 6; i++) {
      var r = LCG(700 + i);
      histVals.push(Math.round(60 + 520 * Math.exp(-Math.abs(i) * .42) + r() * 70));
      histLabels.push(i === 0 ? '0' : (i < 0 ? '' : '+') + i);
    }
    global.chartBars = global.AtlasChart.mount('#c-bars', spec({
      type: 'bars', title: '涨跌分布 · 13 档', subtitle: '家数', unit: '家', height: 220,
      values: histVals, labels: histLabels, labelEvery: 2,
      color: function (v, i) { var c = global.AtlasChart.colors(); return i < 6 ? c.down : (i === 6 ? c.flat : c.up); },
      zoom: false, legend: false,
      note: '红涨绿跌；0 档灰。'
    }));

    /* 03 迷你走势 */
    global.chartSpark = global.AtlasChart.mount('#c-spark', spec({
      type: 'spark', title: '迷你走势 · spark', subtitle: '读数补充，不作为主图', height: 46,
      values: walk(120, 100, .03, 91).slice(-120), zoom: false, legend: false,
      note: '与主折线共用同一套 mount / refreshAll / 取色。'
    }));

    /* 04 行业热力（树状图） */
    var names = ['农林牧渔', '基础化工', '钢铁', '有色金属', '电子', '家用电器', '食品饮料', '纺织服饰',
      '轻工制造', '医药生物', '公用事业', '交通运输', '房地产', '商贸零售', '社会服务', '综合',
      '建筑材料', '建筑装饰', '电力设备', '国防军工', '计算机', '传媒', '通信', '银行',
      '非银金融', '汽车', '机械设备', '煤炭', '石油石化', '环保', '美容护理'];
    var rr = LCG(330), items = names.map(function (n, k) {
      return { name: n, value: Math.round(1200 + rr() * 26000), pct: Math.round((rr() * 7 - 3) * 100) / 100 };
    });
    global.chartTreemap = global.AtlasChart.mount('#c-treemap', spec({
      type: 'treemap', title: '行业热力 · 树状图', subtitle: '面积 = 规模（亿元）· 色 = 涨跌',
      height: 300, items: items, zoom: false, legend: false,
      note: '面积取规模，颜色取涨跌；小块 hover 补全读数。treemap 无时间轴，不提供范围/缩放。'
    }));

    /* 05 排名带 */
    var bx = ['01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12'];
    var br = LCG(815);
    var bseries = names.slice(0, 5).map(function (n, k) {
      var rk = [], v = k + 1;
      for (var j = 0; j < bx.length; j++) { v = Math.max(1, Math.min(12, v + Math.round(br() * 4 - 2))); rk.push(v); }
      return { name: n, ranks: rk, color: mk(k) };
    });
    global.chartBump = global.AtlasChart.mount('#c-bump', spec({
      type: 'bump', title: '行业轮动 · 排名带', subtitle: '名次越小越靠上（1 = 最强）',
      height: 300, maxRank: 12, gridRanks: [1, 6, 12],
      x: bx, series: bseries, zoom: false,
      note: '右端标签避让；hover 给当期名次。'
    }));

    /* 06 K 线（含 MA / MACD / 缺口） */
    var kn = 160, kd = dates(kn), r2 = LCG(555);
    var ko = [], kh = [], kl = [], kc = [], kv = [], base = 1680;
    for (var q = 0; q < kn; q++) {
      var o = base, c = o * (1 + (r2() - .49) * .028);
      ko.push(+o.toFixed(2)); kc.push(+c.toFixed(2));
      kh.push(+(Math.max(o, c) * (1 + r2() * .012)).toFixed(2));
      kl.push(+(Math.min(o, c) * (1 - r2() * .012)).toFixed(2));
      kv.push(Math.round(2e6 + r2() * 9e6));
      base = c;
    }
    [[40, 43], [110, 112]].forEach(function (s) { for (var i = s[0]; i < s[1]; i++) kc[i] = null; });
    function MA(a, w) {
      return a.map(function (_, i) { if (i < w - 1) return null; var s = 0, n = 0; for (var k = 0; k < w; k++) { var v = a[i - k]; if (v != null) { s += v; n++; } } return n === w ? +(s / n).toFixed(2) : null; });
    }
    var dif = kc.map(function (v) { return v == null ? null : +(v - 1680).toFixed(2); });
    var dea = MA(dif, 9);
    global.chartKline = global.AtlasChart.mount('#c-kline', spec({
      type: 'kline', title: 'K 线 · 量能 · 副指标', subtitle: '合成 OHLCV · MA / MACD · 含缺口',
      height: 420, dates: kd, o: ko, h: kh, l: kl, c: kc, v: kv,
      ma: { ma5: MA(kc, 5), ma10: MA(kc, 10), ma20: MA(kc, 20), ma60: MA(kc, 60) },
      maOn: { ma5: true, ma10: true, ma20: true, ma60: false },
      ind: { macd: { dif: dif, dea: dea, hist: dif.map(function (v, i) { return v == null || dea[i] == null ? null : +(v - dea[i]).toFixed(2); }) }, rsi14: [], kdj: { k: [], d: [], j: [] } },
      sub: 'macd', zoom: true, legend: false,
      range: { options: [{ key: '3m', label: '近3月', n: 60 }, { key: '6m', label: '近6月', n: 120 }, { key: 'all', label: '全部', n: Infinity }], default: '6m' },
      note: '涨=红空心、跌=绿实心；缺口不画蜡烛，不补价格。'
    }));

    /* 07 全空序列 → 空态（不画空坐标系） */
    global.chartMissing = global.AtlasChart.mount('#c-missing', spec({
      type: 'line', title: '全空序列 · 缺失处理', subtitle: '120 点全部为 null', height: 180,
      x: X.slice(0, 120), xLabels: X.slice(0, 120).map(function (d) { return d.slice(0, 7); }),
      series: [{ name: '无数据', values: new Array(120).fill(null), color: mk(0) }],
      empty: '暂无数据：该序列 120 点全部缺失（不补零、不连线）',
      zoom: false, legend: false,
      note: '空数据写原因，不画空坐标系。'
    }));

    /* 08 短历史 → 历史不足档位禁用 */
    global.chartShort = global.AtlasChart.mount('#c-short', spec({
      type: 'line', title: '短历史 · 窗口覆盖', subtitle: '只有 60 点，长窗口必须说「历史不足」',
      height: 200, x: X.slice(0, 60), xLabels: X.slice(0, 60).map(function (d) { return d.slice(5); }),
      series: [{ name: '短序列', values: walk(60, 100, .02, 61), color: mk(3), area: true }],
      range: { options: [{ key: '3m', label: '近3月', n: 60 }, { key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 }, { key: 'all', label: '全部', n: Infinity }], default: '1y' },
      zoom: false, legend: false,
      note: '超出可用点数的档位禁用并标注历史不足；自动选最长可用窗口，不硬编分位。'
    }));

    /* 读数条 */
    var reg = global.AtlasChart.registry();
    var types = {};
    reg.forEach(function (i) { types[i.spec.type] = 1; });
    UI.kpis('#kitKpis', [
      { k: '注册图表实例', v: String(reg.length) },
      { k: '覆盖图型', v: String(Object.keys(types).length) + ' / 6' },
      { k: '统一交互能力', v: '5', s: '范围 / 悬停 / 缩放 / 图例 / 缺失' },
      { k: '页面自写坐标轴', v: '0', s: '全部由 mount(spec) 提供' }
    ]);

    /* 复用矩阵 */
    UI.table('#reuseMatrix', [
      { key: 'page', label: '后续页面' },
      { key: 'need', label: '需要的图' },
      { key: 'type', label: '组件 type' },
      { key: 'api', label: '页面调用' }
    ], [
      { page: '市场首页（Step 2C）', need: '9 指数归一化对比', type: 'line', api: 'mount({type:"line", series, range, legend:true, zoom:true})' },
      { page: '市场首页（Step 2C）', need: '市场温度 / 波动历史', type: 'line', api: 'mount({type:"line", hlines, hbands, range})' },
      { page: '市场首页（Step 2C）', need: '涨跌分布直方图', type: 'bars', api: 'mount({type:"bars", values, labels})' },
      { page: '市场首页（Step 2C）', need: '行业热力 / 轮动', type: 'treemap / bump', api: 'mount({type:"treemap", items}) / mount({type:"bump", series})' },
      { page: '市场首页（Step 2C）', need: '读数条迷你走势', type: 'spark', api: 'mount({type:"spark", values})' },
      { page: '估值研究页', need: '7 指数 PE/PB + 分位带', type: 'line', api: 'mount({type:"line", hbands, hlines, range})' },
      { page: '个股页', need: 'K 线 + 量能 + 副指标', type: 'kline', api: 'mount({type:"kline", dates, o/h/l/c/v, ma, ind, sub})' },
      { page: '个股页', need: '相对大盘/行业归一图', type: 'line', api: 'mount({type:"line", series, range, legend:true})' }
    ]);

    var badge = document.getElementById('kitStatus');
    if (badge) badge.textContent = reg.length + ' 个实例 · ' + Object.keys(types).length + ' 种图型 · 已就绪';
  }

  global.Atlas.ready(init);
})(window);
