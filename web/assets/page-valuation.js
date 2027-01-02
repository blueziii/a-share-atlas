/* ==========================================================================
   A股图鉴 · v4 正式前端 — 指数估值研究（Step 3 第 2 页）
   数据：/api/index_valuation（乐咕月度）+ /api/style_pe（申万日频）
   约定：页面只整理 spec，坐标轴 / 时间范围 / 悬停 / 缩放 / 图例 / 缺失 / 历史不足
         全部由 AtlasChart.mount 组件层负责；两套口径明确隔离，不混算分位。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc;

  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function fv(v) { return finite(v) ? (Math.abs(v) >= 100 ? v.toFixed(1) : v.toFixed(2)) : '—'; }
  function pct(v) { return finite(v) ? v.toFixed(1) + '%' : '—'; }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function dstr(s) { return String(s || '').slice(0, 7); }
  function curVal(a) { for (var i = a.length - 1; i >= 0; i--) if (finite(a[i])) return a[i]; return null; }
  function fail(sel, msg) { var e = $(sel); if (e) e.innerHTML = '<div class="ui-empty">' + esc(msg || '数据暂不可用') + '</div>'; }

  var METRICS = [
    { key: 'pe', label: 'PE(TTM) · 整体法', short: 'PE(TTM)' },
    { key: 'pe_lyr', label: 'PE(静态) · 整体法', short: 'PE(静态)' },
    { key: 'pe_eq', label: '等权 PE(TTM)', short: '等权PE' },
    { key: 'pb', label: 'PB · 整体法', short: 'PB' }
  ];
  var WINS = [{ key: '5y', label: '5 年' }, { key: '10y', label: '10 年' }, { key: 'all', label: '全部' }];
  var WINLAB = { '5y': '近 5 年', '10y': '近 10 年', all: '全部历史' };
  var RANGE = [
    { key: '1y', label: '近1年', n: 12 }, { key: '3y', label: '近3年', n: 36 },
    { key: '5y', label: '近5年', n: 60 }, { key: '10y', label: '近10年', n: 120 },
    { key: 'all', label: '全部', n: Infinity }
  ];
  function rangeSpec(def) {
    return { options: RANGE.map(function (o) { return { key: o.key, label: o.label, n: o.n }; }), default: def || '5y' };
  }
  /* 选一个不超过可用样本量的最大档，避免把「历史不足」的窗口硬设成当前范围 */
  function usableRange(N, preferred) {
    var ok = RANGE.filter(function (o) { return !isFinite(o.n) || o.n <= N; });
    for (var i = 0; i < ok.length; i++) if (ok[i].key === preferred) return preferred;
    return (ok.length ? ok[ok.length - 1] : RANGE[RANGE.length - 1]).key;
  }
  function grade(p) {
    if (!finite(p)) return { t: '历史不足', c: 'chip' };
    if (p <= 20) return { t: '历史低位', c: 'chip down' };
    if (p <= 40) return { t: '偏低位', c: 'chip down' };
    if (p <= 60) return { t: '中间位置', c: 'chip accent' };
    if (p <= 80) return { t: '偏高位', c: 'chip amber' };
    return { t: '历史高位', c: 'chip up' };
  }

  function get(p) {
    return fetch(p, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  function build(V, SP) {
    var indices = (V && V.ok !== false && V.indices) || [];
    if (!indices.length) { fail('#vList', '估值数据暂不可用'); fail('#c-val', '估值数据暂不可用'); return; }
    var BY = {};
    indices.forEach(function (d) { BY[d.key] = d; });
    var state = { key: BY.hs300 ? 'hs300' : indices[0].key, metric: 'pe', win: '5y', charts: {} };

    /* ---------- 页头 ---------- */
    var src = V.source || {};
    $('#vSource').textContent = src.name || '乐咕乐股';
    $('#vFreq').textContent = src.freq || '月度（月末）';
    $('#vHist').textContent = '2005-01 起（各指数起点不同）';
    $('#vAsOf').textContent = V.asof || '—';
    $('#vBadge').textContent = (src.freq || '月度') + ' · ' + V.asof;
    var chip = $('#asofChip'); if (chip) chip.textContent = '估值截至 ' + (V.asof || '—');
    var rail = $('#railStatus'); if (rail) rail.textContent = 'v4 正式前端 · Step 3';
    var short = indices.filter(function (d) { return !(d.stats.pe['10y'] || {}).available; }).map(function (d) { return d.name; });
    $('#vHeadPills').innerHTML =
      '<span class="chip accent">7 个指数 · 8 个估值字段</span>' +
      '<span class="chip">月度（月末）· 不是日频</span>' +
      '<span class="chip amber">无 10 年分位：' + esc(short.join(' / ') || '无') + '</span>' +
      '<span class="chip" data-gloss="口径">位置描述 · 不做预测</span>';

    /* ---------- 控件 ---------- */
    UI.seg('#vMetric', METRICS.map(function (m) { return { key: m.key, label: m.short }; }),
      function (k) { state.metric = k; refresh(true); }, state.metric);
    UI.seg('#vWin', WINS.map(function (w) { return { key: w.key, label: w.label }; }),
      function (k) { state.win = k; refresh(false); }, state.win);

    /* ---------- 左侧指数栏 ---------- */
    function renderList() {
      $('#vList').innerHTML = '<header>INDEX · ' + indices.length + ' 个指数</header>' + indices.map(function (d) {
        var st = (d.stats.pe || {})['5y'] || {}, p = st.available ? st.pctl : 0;
        return '<button type="button" class="val-item' + (d.key === state.key ? ' on' : '') + '" data-key="' + esc(d.key) + '">' +
          '<b>' + esc(d.name) + '</b><span>' + fv(curVal(d.pe)) + ' 倍</span>' +
          '<em>PE(TTM) · 5 年分位 ' + (st.available ? pct(p) : '历史不足') + '</em>' +
          '<div class="pc"><i style="width:' + (st.available ? p : 0) + '%"></i></div></button>';
      }).join('');
      $$('#vList .val-item').forEach(function (b) {
        b.addEventListener('click', function () { switchIndex(b.dataset.key); });
      });
    }

    /* ---------- 大数 / 分位尺 / 5v10 ---------- */
    function hero(d, m, stw) {
      var cur = curVal(d[state.metric]);
      $('#vTitle').textContent = d.name + ' · ' + m.label;
      $('#vSub').textContent = '覆盖 ' + d.coverage.start + ' → ' + d.coverage.end + ' · ' +
        d.coverage.n + ' 个月度样本 · ' + d.coverage.years + ' 年';
      $('#vLab').textContent = d.name + ' · ' + m.short;
      $('#vBig').textContent = fv(cur);
      var g = grade(stw && stw.available ? stw.pctl : null);
      $('#vChip').textContent = g.t; $('#vChip').className = g.c;
      if (stw && stw.available) {
        var p = stw.pctl;
        $('#vSay').innerHTML = '当前 <b>' + m.short + ' ' + fv(cur) + ' 倍</b>，<b>' + WINLAB[state.win] +
          '分位 ' + pct(p) + '</b> — 比该窗口内 <b>' + pct(p) + '</b> 的月份贵、' +
          (100 - p).toFixed(1) + '% 的月份便宜。' +
          '<br><span class="muted">同期区间 ' + fv(stw.min) + ' – ' + fv(stw.max) +
          '（最低 ' + esc(stw.min_date) + ' / 最高 ' + esc(stw.max_date) + '）· ' + stw.n + ' 个月。</span>';
        $('#rulerMark').style.left = p + '%';
      } else {
        $('#vSay').innerHTML = '<span class="muted">该指数只有 ' + d.coverage.years +
          ' 年数据，不足以计算所选窗口的分位 —— <b>不计算、不硬编分位</b>。</span>';
        $('#rulerMark').style.left = '50%';
      }
      $('#vCompare').innerHTML = ['5y', '10y'].map(function (k) {
        var s = (d.stats[state.metric] || {})[k], lab = k === '5y' ? '近 5 年' : '近 10 年';
        if (!s || !s.available) {
          return '<div class="win"><h4>' + lab + ' <span>' + m.short + '</span></h4>' +
            '<div class="row"><b>—</b><span>历史不足</span></div>' +
            '<div class="hint">' + esc(d.name) + ' 仅 ' + d.coverage.years + ' 年数据，无法计算 ' + lab + ' 分位</div></div>';
        }
        return '<div class="win"><h4>' + lab + ' <span>' + m.short + '</span></h4>' +
          '<div class="row"><b>' + fv(s.cur) + '</b><span>分位 ' + pct(s.pctl) + '</span></div>' +
          '<div class="bar"><i style="width:' + s.pctl + '%"></i></div>' +
          '<div class="hint">20/50/80 分位 ' + fv(s.p20) + ' / ' + fv(s.p50) + ' / ' + fv(s.p80) + ' · ' + s.n + ' 个月</div></div>';
      }).join('');
      $('#vFoot').textContent = (src.name || '乐咕乐股') + ' · ' + (src.freq || '月度（月末）') +
        ' · 经 akshare 同源调用 · 非官方口径，见下方「口径」';
    }

    /* ---------- 图表 spec ---------- */
    function valSpec(d, m, stw) {
      var dates = d.dates, N = dates.length, vals = d[state.metric] || [];
      function line(p) { return dates.map(function () { return finite(p) ? p : null; }); }
      var ss = [
        { name: m.short, color: mk(0), width: 2.1, values: vals }
      ];
      if (stw && stw.available) {
        ss.push({ name: '中位线 p50', color: mk(1), width: 1.2, dash: '5 4', values: line(stw.p50) });
        ss.push({ name: '上沿 p80', color: mk(2), width: 1, dash: '3 4', values: line(stw.p80) });
        ss.push({ name: '下沿 p20', color: mk(3), width: 1, dash: '3 4', values: line(stw.p20) });
      }
      var hb = stw && stw.available ? [{ hi: stw.p80, lo: stw.p20, opacity: .075 }] : [];
      var hl = finite(curVal(vals)) ? [{ value: curVal(vals), label: '当前 ' + fv(curVal(vals)) }] : [];
      return {
        type: 'line', title: d.name + ' · ' + m.label + ' 历史',
        subtitle: '月度（月末）· ' + N + ' 个样本 · 阴影 = ' + WINLAB[state.win] + ' 20–80% 分位区间',
        height: 300, endLabels: true, x: dates, xLabels: dates.map(dstr), xTicks: 7,
        series: ss, hbands: hb, hlines: hl,
        yLeft: { fmt: function (v) { return num(v, 1); }, ticks: 5 },
        range: rangeSpec('5y'), legend: true, zoom: true, unit: '倍',
        tip: function (j, vx, a) {
          var k = a + j, v = vals[k], rp = (d.pe_pctl_roll5y || [])[k], c = (d.close || [])[k];
          return '<div class="th">' + esc(dates[k] || vx[j] || '') + ' 月末</div>' +
            '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(0) + '"></span>' + esc(m.short) +
            '</span><b>' + (finite(v) ? fv(v) + ' 倍' : '—') + '</b></div>' +
            '<div class="tr"><span class="lbl">PE 滚动 5 年分位</span><b>' + (finite(rp) ? pct(rp) : '历史不足') + '</b></div>' +
            '<div class="tr"><span class="lbl">指数月末收盘</span><b>' + (finite(c) ? num(c, 0) : '—') + '</b></div>';
        },
        source: src.name || '乐咕乐股', asof: V.asof,
        scope: '月度 · 月末 · ' + m.label,
        note: '分位带与中位线取自「' + WINLAB[state.win] + '」窗口的 20/50/80 分位；窗口不足时不画带、不给分位。悬停可读当月的 PE 滚动 5 年分位与指数点位。'
      };
    }
    function priceSpec(d) {
      return {
        type: 'line', title: d.name + ' · 指数点位对照',
        subtitle: '与上方估值曲线同一时间轴 · 月末收盘价（不复权）',
        height: 190, x: d.dates, xLabels: d.dates.map(dstr), xTicks: 7,
        series: [{ name: d.name + ' 收盘', color: mk(4), width: 1.7, area: true, areaOpacity: .10, values: d.close }],
        yLeft: { fmt: function (v) { return CH.fmt.short(v); }, ticks: 4 },
        range: rangeSpec('5y'), legend: false, zoom: true,
        tip: function (j, vx, a) {
          var k = a + j, c = (d.close || [])[k];
          return '<div class="th">' + esc(d.dates[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl">月末收盘</span><b>' + (finite(c) ? num(c, 2) : '—') + '</b></div>';
        },
        source: src.name || '乐咕乐股', asof: V.asof, scope: '月末收盘 · 不复权'
      };
    }
    function pctlSpec(d) {
      return {
        type: 'line', title: 'PE(TTM) · 滚动 5 年分位',
        subtitle: '每月用截至当月的 60 个月样本重算；最早 60 个月样本不足 → 显示缺失，不补零、不连线',
        height: 190, x: d.dates, xLabels: d.dates.map(dstr), xTicks: 7,
        series: [{ name: '滚动 5 年分位', color: mk(5), width: 1.8, values: d.pe_pctl_roll5y || [] }],
        yLeft: { min: 0, max: 100, fmt: function (v) { return num(v, 0) + '%'; }, ticks: 5 },
        hlines: [{ value: 20, label: '20%' }, { value: 80, label: '80%' }],
        range: rangeSpec('5y'), legend: false, zoom: true, unit: '%',
        tip: function (j, vx, a) {
          var k = a + j, p = (d.pe_pctl_roll5y || [])[k];
          return '<div class="th">' + esc(d.dates[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl">PE 滚动 5 年分位</span><b>' + (finite(p) ? pct(p) : '— 历史不足') + '</b></div>';
        },
        source: src.name || '乐咕乐股', asof: V.asof,
        scope: '滚动 60 个月 · 严格低于当前值占比',
        note: '数据层只提供 PE(TTM) 的滚动 5 年分位；切换上方指标时此图仍是 PE(TTM) 口径，不随控件变化，也不与其它指标的分位混算。'
      };
    }

    /* ---------- 横向比较（DOM 哑铃，点行切换主图） ---------- */
    function renderCross() {
      var m = METRICS.filter(function (x) { return x.key === state.metric; })[0];
      $('#vCross').innerHTML = indices.map(function (d) {
        var s5 = (d.stats[state.metric] || {})['5y'] || {}, s10 = (d.stats[state.metric] || {})['10y'] || {};
        var p5 = s5.available ? s5.pctl : null, p10 = s10.available ? s10.pctl : null;
        return '<div class="cross-row' + (d.key === state.key ? ' on' : '') + '" data-key="' + esc(d.key) + '" role="button" tabindex="0">' +
          '<span class="nm">' + esc(d.name) + '</span>' +
          '<span class="track"><em style="left:50%"></em>' +
          (finite(p5) ? '<i class="d5" style="left:' + p5 + '%"></i>' : '') +
          (finite(p10) ? '<i class="d10" style="left:' + p10 + '%"></i>' : '') + '</span>' +
          '<span class="v"><b>' + fv(curVal(d[state.metric])) + '</b> 倍 · ' +
          (finite(p5) ? pct(p5) : '—') + ' / ' + (finite(p10) ? pct(p10) : '—') + '</span></div>';
      }).join('');
      $$('#vCross .cross-row').forEach(function (r) {
        function go() { switchIndex(r.dataset.key); }
        r.addEventListener('click', go);
        r.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
      });
      $('#vCrossLegend').innerHTML = '<span class="lg"><i class="pill" style="background:var(--accent)"></i>' +
        m.short + ' · 5 年分位</span><span class="lg"><i class="pill" style="background:var(--amber)"></i>' +
        m.short + ' · 10 年分位</span>';
    }

    /* ---------- 数据覆盖表 ---------- */
    UI.table('#vCov', [
      { key: 'name', label: '指数' }, { key: 'start', label: '起始' }, { key: 'n', label: '月数' },
      { key: 'years', label: '年数' },
      { key: 'p5', label: '5 年分位', fmt: function (v) { return v; } },
      { key: 'p10', label: '10 年分位', fmt: function (v) { return v; } },
      { key: 'code', label: '指数代码' }
    ], indices.map(function (d) {
      var s5 = (d.stats.pe || {})['5y'] || {}, s10 = (d.stats.pe || {})['10y'] || {};
      return {
        name: esc(d.name), start: esc(d.coverage.start), n: d.coverage.n,
        years: d.coverage.years.toFixed(1), code: esc(d.code),
        p5: s5.available ? '<span class="ok">' + pct(s5.pctl) + '</span>' : '<span class="no">历史不足</span>',
        p10: s10.available ? '<span class="ok">' + pct(s10.pctl) + '</span>' : '<span class="no">历史不足</span>'
      };
    }), '口径：PE(TTM) 整体法 · 月度（月末）· 分位为窗口内严格低于当前值的月份占比');
    $('#vWarn').innerHTML = '⚠️ 覆盖限制：<b>' + esc(short.join(' / ') || '无') +
      '</b> 的月度样本不足 10 年 → <b>无 10 年分位</b>，页面显示「历史不足」而不是估算或硬编。所有 7 个指数都是月度样本，不能当日频用。';

    /* ---------- 切换：一律 setData，不重建实例 ---------- */
    function syncCharts(d, m, stw, rebuildRange) {
      var S = state.charts;
      S.val.setData(valSpec(d, m, stw));
      S.price.setData(priceSpec(d));
      S.pctl.setData(pctlSpec(d));
      if (rebuildRange) {
        var k = usableRange(d.dates.length, '5y');
        S.val.setRange(k); S.price.setRange(k); S.pctl.setRange(k);
      }
    }
    function refresh(rebuildRange) {
      var d = BY[state.key], m = METRICS.filter(function (x) { return x.key === state.metric; })[0];
      var stw = (d.stats[state.metric] || {})[state.win] || {};
      hero(d, m, stw);
      renderList(); renderCross();
      syncCharts(d, m, stw, rebuildRange);
      document.body.dataset.valKey = state.key;
      document.body.dataset.valMetric = state.metric;
      document.body.dataset.valWin = state.win;
      document.body.dataset.valReady = '1';
    }
    function switchIndex(k) {
      if (!BY[k] || k === state.key) return;
      state.key = k;
      refresh(true);
    }

    /* 首次 mount（5 个组件实例，此后只 setData） */
    var d0 = BY[state.key], m0 = METRICS[0], st0 = (d0.stats.pe || {})['5y'] || {};
    state.charts.val = CH.mount('#c-val', valSpec(d0, m0, st0));
    state.charts.price = CH.mount('#c-price', priceSpec(d0));
    state.charts.pctl = CH.mount('#c-pctl', pctlSpec(d0));
    /* 三张月度图时间范围联动：委托到容器，setData 重建按钮后依然有效；
       组件层仍负责各自的绘制与状态，页面不重复造时间控件 */
    $('#c-val .chart-range').addEventListener('click', function (ev) {
      var b = ev.target.closest('button[data-range-key]');
      if (!b || b.disabled) return;
      setTimeout(function () {
        var k = state.charts.val.state.range;
        state.charts.price.setRange(k); state.charts.pctl.setRange(k);
      }, 0);
    });
    refresh(true);

    /* ---------- 02 申万风格 PE（日频口径，独立不混算） ---------- */
    function styleSection() {
      var dates = (SP && SP.dates) || [], inds = (SP && SP.indices) || [], series = (SP && SP.series) || {};
      if (!dates.length || !inds.length) { fail('#v-style', '风格 PE 暂不可用'); fail('#v-style-pctl', '风格 PE 暂不可用'); return; }
      function logVals(code) {
        return (series[code] || []).map(function (v) { return finite(v) && v > 0 ? Math.log10(v) : null; });
      }
      var ss = inds.map(function (d, k) { return { name: d.short || d.name, color: mk(k), width: 1.6, values: logVals(d.code) }; });
      CH.mount('#v-style', {
        type: 'line', title: '申万风格指数 · PE 历史（对数纵轴）',
        subtitle: '日频 · 申万指数分析日报口径 · 与 01 节乐咕月度口径隔离',
        height: 300, endLabels: true,
        x: dates, xLabels: dates.map(dstr), xTicks: 7, series: ss,
        yLeft: { fmt: function (v) { var x = Math.pow(10, v); return x >= 10 ? x.toFixed(0) : x.toFixed(1); }, ticks: 5 },
        range: { options: RANGE.filter(function (o) { return o.key !== '10y'; })
          .map(function (o) { return { key: o.key === 'all' ? 'all' : o.key, label: o.key === 'all' ? '全部' : o.label, n: o.n === 12 ? 250 : (o.n === 36 ? 750 : (o.n === 60 ? 1250 : Infinity)) }; }), default: '3y' },
        legend: true, zoom: true,
        tip: function (j, vx, a) {
          var k = a + j;
          return '<div class="th">' + esc(dates[k] || '') + '</div>' + inds.map(function (d, q) {
            var v = (series[d.code] || [])[k];
            return '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(q) + '"></span>' +
              esc(d.short || d.name) + '</span><b>' + (finite(v) ? num(v, 2) + ' 倍' : '—') + '</b></div>';
          }).join('');
        },
        source: '申万宏源研究 · 指数分析日报', asof: SP.latest_date,
        scope: '整体法滚动 PE · 日频 · ' + dates.length + ' 点',
        note: '纵轴为对数刻度：新股指数 PE 可以到几百倍，线性刻度会把另外三条线压平。四种风格盈利结构不同，绝对 PE 不能直接比谁更便宜。'
      });
      var st5 = (SP.stats || {})['5y'] || {};
      CH.mount('#v-style-pctl', {
        type: 'bars', title: '4 种风格 · 近 5 年 PE 分位',
        subtitle: '日频样本内低于当前值的交易日占比 · 各自窗口独立计算',
        height: 300, values: inds.map(function (d) { return (st5[d.code] || {}).pctl; }),
        labels: inds.map(function (d) { return d.short || d.name; }),
        color: function (v, i) { return mk(i); }, showValues: true,
        yfmt: function (v) { return num(v, 0) + '%'; }, vfmt: function (v) { return pct(v); },
        tip: function (i) {
          var s = st5[inds[i].code] || {};
          return '<div class="th">' + esc(inds[i].name) + '</div>' +
            '<div class="tr"><span class="lbl">当前 PE</span><b>' + fv(s.latest) + ' 倍</b></div>' +
            '<div class="tr"><span class="lbl">近 5 年分位</span><b>' + pct(s.pctl) + '</b></div>' +
            '<div class="tr"><span class="lbl">区间低 / 高</span><b>' + fv(s.low) + ' / ' + fv(s.high) + '</b></div>' +
            '<div class="tr"><span class="lbl">样本</span><b>' + (s.n || '—') + ' 个交易日</b></div>';
        },
        source: '申万宏源研究 · 指数分析日报', asof: SP.latest_date,
        scope: '日频 · 近 5 年窗口 · 不与月度分位混算',
        note: '这是另一套来源与频率（申万日频），分位只在自己的日频样本里算；上方 01 节的乐咕月度分位不会与这里的数值相加、并线或互相补全。'
      });
      $('#vStyleBadge').textContent = '日频 · ' + inds.length + ' 条风格线 · 截至 ' + (SP.latest_date || '—');
    }
    styleSection();
    UI.initGloss();
  }

  function init() {
    Promise.all([
      get('/api/index_valuation').catch(function (e) { return { error: String(e) }; }),
      get('/api/style_pe').catch(function (e) { return { error: String(e) }; })
    ]).then(function (r) {
      try { build(r[0], r[1]); }
      catch (e) {
        console.error('估值页初始化失败', e);
        fail('#vList', '初始化失败：' + e.message);
        document.body.dataset.valReady = '0';
      }
    });
  }

  global.Atlas.ready(init);
})(window);
