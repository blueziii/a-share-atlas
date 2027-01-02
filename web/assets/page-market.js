/* ==========================================================================
   Step 2C · 市场首页（正式版）
   全部数据来自真实 API；页面只把接口数据整理成 AtlasChart.mount(spec)，
   不写坐标轴、不自己造控件：时间切换 / 悬停 / 缩放 / 图例 / 缺失 / 主题重绘
   统一由 atlas-charts.js 组件层提供。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI, F = global.Atlas.F;
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) { return UI.esc(s); }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function num(v, d) { return F.num(v, d === undefined ? 2 : d); }
  function pct(v, d) { return F.pct(v, d === undefined ? 2 : d); }
  function cls(v) { return v > 0 ? 'up' : v < 0 ? 'down' : ''; }
  function get(u) {
    return fetch(u).then(function (r) { return r.json(); })
      .catch(function (e) { return { ok: false, error: String(e) }; });
  }
  function fail(sel, why) {
    var d = $(sel);
    if (d) d.innerHTML = '<div class="chart-empty">暂无数据：' + esc(why || '接口不可用') + '</div>';
  }
  function RANGE(opts, def) { return { options: opts, default: def }; }
  var D5 = [{ key: '3m', label: '近3月', n: 60 }, { key: '6m', label: '近6月', n: 120 },
            { key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 },
            { key: 'all', label: '全部', n: Infinity }];
  var W5 = [{ key: '1y', label: '近1年', n: 52 }, { key: '3y', label: '近3年', n: 156 },
            { key: '5y', label: '近5年', n: 260 }, { key: 'all', label: '全部', n: Infinity }];
  function dstr(d) { return String(d || '').slice(0, 7); }
  function tail(a, n) { return (a || []).slice(Math.max(0, (a || []).length - n)); }
  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function quantile(arr, q) {
    var vs = (arr || []).filter(finite).sort(function (a, b) { return a - b; });
    if (!vs.length) return null;
    return vs[Math.min(vs.length - 1, Math.floor(q * vs.length))];
  }

  /* ---------------- L1 首屏 ---------------- */
  function l1(T, MH, IH) {
    var ins = T.insight || {}, b = T.breadth || {}, dq = T.data_quality || {};
    var label = ins.label || '今日';
    $('#h1line').innerHTML = esc(label) + '日，<em>看温度</em>';
    var lede = [ins.headline, (ins.summary || '').slice(0, 170)].filter(Boolean).join('。 ');
    $('#lede').textContent = lede;
    $('#asofMeta').textContent = T.asof || '—';
    $('#asofTime').textContent = (T.asof_time || '').slice(0, 5) || '—';
    $('#panelMeta').textContent = (MH.panel && MH.panel.last) || (T.regime && T.regime.panel_date) || '—';
    $('#dq').textContent = dq.overall_label || (T.ok ? '正常' : '降级');
    var rail = $('#railStatus'); if (rail) rail.textContent = (T.asof || '') + ' 收盘 · ' + num(b.n, 0) + ' 只 A 股';
    var chip = $('#asofChip'); if (chip) chip.textContent = (T.asof || '—') + ' 收盘';

    var rg = T.regime || {};
    var pills = [['广度', rg.breadth], ['波动', rg.volatility], ['行业', rg.industry], ['ETF', rg.etf]];
    $('#heroFacts').innerHTML = pills.map(function (p) {
      return '<span class="pill">' + esc(p[0]) + ' <b>' + esc((p[1] || {}).state || '—') + '</b></span>';
    }).join('') + '<span class="chip ' + (dq.overall === 'normal' ? 'accent' : 'amber') + '">数据质量 <b>' +
      esc(dq.overall_label || '—') + '</b></span>';

    /* 4 个读数：前三个有真实日频历史 → 配 sparkline；成交额无日频历史序列，
       不伪造走势，改用涨停/跌停补充读数（不补零、不造口径）。 */
    var idx = (T.indexes || [])[0] || {};
    var sh = (IH.indices || [])[0] || {};
    var items = [
      { k: '上证指数', v: num(idx.price, 2), s: pct(idx.pct), c: cls(idx.pct), sub: '点数 · 收盘',
        spark: tail(sh.close, 60) },
      { k: '个股涨跌中位数', v: pct(b.median_pct), s: '等权', c: cls(b.median_pct), sub: '全市场快照 · 等权',
        spark: tail(MH.median_pct, 60) },
      { k: '上涨家数占比', v: pct(b.n ? b.up / b.n * 100 : null), s: num(b.up, 0) + ' / ' + num(b.n, 0),
        c: cls(b.up), sub: '全市场快照（含北交所）', spark: tail(MH.up_ratio, 60) },
      { k: '成交额', v: num(b.amount_yi, 0), s: '亿元', c: '', sub: '涨停 ' + num(b.limit_up, 0) + ' · 跌停 ' + num(b.limit_down, 0), spark: null }
    ];
    $('#readouts').innerHTML = items.map(function (d, i) {
      return '<div class="readout" data-readout="' + i + '">' +
        '<div class="k">' + esc(d.k) + '</div>' +
        '<div class="v"><b class="' + d.c + '">' + esc(d.v) + '</b><span class="' + d.c + '">' + esc(d.s) + '</span></div>' +
        (d.spark ? '<div class="spark" id="rsp' + i + '"></div>' : '') +
        '<div class="sub">' + esc(d.sub) + '</div></div>';
    }).join('');
    items.forEach(function (d, i) {
      if (d.spark && $('#rsp' + i)) CH.spark($('#rsp' + i), d.spark, { height: 26, area: true, dot: false });
    });
  }

  /* ---------------- 01 指数脉搏 ---------------- */
  function sec01(T, IH, state) {
    var list = IH.indices || [];
    if (!list.length) { fail('#m-index', IH.error); return; }
    var base = list[0].dates || [];
    var series = list.map(function (d, k) {
      var m = {};
      (d.dates || []).forEach(function (dt, i) { m[dt] = d.close[i]; });
      return { name: d.name, color: mk(k), width: k === 0 ? 2 : 1.4,
               values: base.map(function (dt) { return m[dt] === undefined ? null : m[dt]; }) };
    });
    var inst = CH.mount('#m-index', {
      type: 'line', title: '主要指数 · 归一化走势',
      subtitle: '区间起点 = 100 · 悬停看每个指数的同期读数 · 点图例增删对比线',
      height: 340, normalize: true, endLabels: true,
      x: base, xLabels: base.map(dstr), xTicks: 6, series: series,
      range: RANGE(D5, '1y'), legend: true, zoom: true,
      source: '新浪财经 · 指数日线（不复权）', asof: IH.asof,
      scope: '9 指数 · 区间起点 = 100',
      note: '把指数都换成「起点 = 100」，比较的是同一段时间里的相对强弱，而不是点位高低。区间或缩放变化后基线会重算；缺失日期留 null、不补零、不连线。'
    });
    state.index = inst;

    var snaps = T.indexes || [];
    $('#idxCount').textContent = list.length + ' 指数 · ' + (IH.coverage ? IH.coverage.start : '') + ' 起';
    $('#idxList').innerHTML = snaps.map(function (d, i) {
      return '<div class="idx-row on" data-idx="' + esc(d.name) + '">' +
        '<div class="idx-name"><b>' + esc(d.name) + '</b><span>' + esc(d.code) + '</span></div>' +
        '<div class="idx-spk" id="idxSpk' + i + '"></div>' +
        '<div class="idx-val">' + num(d.price, 2) + '</div>' +
        '<div class="idx-chg ' + cls(d.pct) + '">' + pct(d.pct) + '</div></div>';
    }).join('');
    snaps.forEach(function (d, i) {
      var h = list.filter(function (x) { return x.name === d.name; })[0];
      if (h && $('#idxSpk' + i)) CH.spark($('#idxSpk' + i), tail(h.close, 30),
        { height: 22, color: d.pct >= 0 ? 'var(--up)' : 'var(--down)', dot: false });
    });
    function sync() {
      var hidden = inst.state.hidden;
      $$('.idx-row').forEach(function (r) { r.classList.toggle('on', !hidden.has(r.dataset.idx)); });
    }
    $$('.idx-row').forEach(function (r) {
      r.addEventListener('click', function () {
        inst.toggleLegend(r.dataset.idx); sync();
      });
    });
    /* 图例 chip 也由组件自己维护，页面这一侧在点击后同步一次 */
    var lg = $('.chart-legend', $('#m-index'));
    if (lg) lg.addEventListener('click', function () { setTimeout(sync, 0); });
  }

  /* ---------------- 02 市场温度 ---------------- */
  function sec02(T, MH, state) {
    if (MH.ok === false || !MH.dates) { fail('#m-temp', MH.error); }
    else {
      var hi = (MH.thresholds || {}).up_ratio_high || 65, lo = (MH.thresholds || {}).up_ratio_low || 35;
      var pn = (MH.panel && MH.panel.n) || 0;
      var pnTxt = pn ? pn.toLocaleString('en-US') : '—';
      var b0 = T.breadth || {};
      var todayPanelTxt = (MH.today && MH.today.panel && finite(MH.today.panel.up_ratio))
        ? MH.today.panel.up_ratio.toFixed(2) + '%' : '历史末日值';
      var todayAllTxt = (MH.today && MH.today.all && finite(MH.today.all.up_ratio))
        ? MH.today.all.up_ratio.toFixed(2) + '%' : (finite(b0.up_ratio) ? b0.up_ratio.toFixed(2) + '%' : '—');
      state.temp = CH.mount('#m-temp', {
        type: 'line', title: '上涨家数占比 · 历史',
        subtitle: '日频 · 面板 ' + pnTxt + ' 只 · 20 日均线 · 虚线 = ' + hi + '% / ' + lo + '% 描述性经验阈值',
        height: 320, unit: '%', endLabels: true,
        x: MH.dates, xLabels: MH.dates.map(dstr), xTicks: 6,
        series: [
          { name: '当日上涨占比', values: MH.up_ratio, color: mk(1), width: 1.4, opacity: .85 },
          { name: '20 日均线', values: MH.up_ratio_ma20, color: mk(0), width: 2 }
        ],
        hlines: [{ value: hi, label: hi + '% 经验阈值', color: 'var(--up)' },
                 { value: lo, label: lo + '% 经验阈值', color: 'var(--down)' }],
        yLeft: { min: 0, max: 100, fmt: function (v) { return v.toFixed(0) + '%'; }, ticks: 5 },
        range: RANGE(D5, '1y'), legend: true, zoom: true,
        source: 'A 股日线面板', asof: MH.asof,
        scope: '历史仅面板 ' + pnTxt + ' 只（沪深）；今日快照另列、不并入',
        note: '历史曲线只用日线面板 ' + pnTxt + ' 只；今日同口径快照（' + todayPanelTxt + '）与全市场 ' + num(b0.n, 0) + ' 只（' + todayAllTxt + '）在右侧分列，不并线、不进 20 日均线。65% / 35% 只是描述性刻度，不是概率、模型或预测。'
      });
    }

    /* 今日温度表盘：两个口径分列。
       快照日 == 面板末日时 MH.today.panel/all 为 None（历史已含当日），
       回退到历史序列最后一个有效值（后端已对孤儿日置 None）。 */
    var td = MH.today || {}, p = td.panel || {}, a = td.all || {}, b = T.breadth || {};
    function lastFinite(arr) {
      for (var i = (arr || []).length - 1; i >= 0; i--) if (finite(arr[i])) return arr[i];
      return null;
    }
    var ratio = finite(p.up_ratio) ? p.up_ratio : lastFinite(MH.up_ratio);
    var allRatio = finite(a.up_ratio) ? a.up_ratio : finite(b.up_ratio) ? b.up_ratio : null;
    var meter = '';
    if (ratio !== null) {
      meter = '<div class="meter"><div class="track">' +
        '<i style="width:35%;background:color-mix(in srgb,var(--down) 30%,var(--surface-2))"></i>' +
        '<i style="width:30%;background:var(--surface-3)"></i>' +
        '<i style="width:35%;background:color-mix(in srgb,var(--up) 30%,var(--surface-2))"></i>' +
        '</div><div class="mark" style="left:' + Math.max(0, Math.min(100, ratio)) + '%"></div>' +
        '<div class="tickrow"><span>0% 普跌</span><span>35%</span><span>50%</span><span>65%</span><span>100% 普涨</span></div></div>';
    }
    $('#thermo').innerHTML =
      '<div class="big"><b class="' + (ratio >= 65 ? 'up' : ratio <= 35 ? 'down' : '') + '">' +
        (ratio === null ? '—' : ratio.toFixed(2)) + '%</b><span>今日同口径 · 面板 ' + num((MH.panel || {}).n, 0) + ' 只</span></div>' +
      '<p style="font-size:11.5px;color:var(--ink-3);margin-top:6px">全市场快照 ' + num(b.n, 0) + ' 只：<b class="up">' +
        (allRatio !== null ? allRatio.toFixed(2) + '%' : '—') + '</b>（含北交所，<b>不与左侧混用</b>）</p>' +
      meter +
      '<div class="thermo-stats">' +
        '<div><span>涨停 / 跌停</span><b>' + num(b.limit_up, 0) + ' / ' + num(b.limit_down, 0) + '</b></div>' +
        '<div><span>涨 / 平 / 跌</span><b>' + num(b.up, 0) + ' / ' + num(b.flat, 0) + ' / ' + num(b.down, 0) + '</b></div>' +
        '<div><span>涨跌中位数</span><b class="' + cls(b.median_pct) + '">' + pct(b.median_pct) + '</b></div>' +
      '</div>';

    /* 13 档涨跌分布 */
    var dist = b.dist || [];
    if (dist.length) {
      state.hist = CH.mount('#m-hist', {
        type: 'bars', title: '今日涨跌分布', subtitle: '全市场 ' + num(b.n, 0) + ' 只 · 按涨跌幅分成 ' + dist.length + ' 档 · 悬停看家数',
        height: 200, unit: '家',
        values: dist.map(function (d) { return d.n; }), labels: dist.map(function (d) { return d.label; }),
        labelEvery: 2, zoom: false, legend: false,
        color: function (v, i) { return i < 6 ? 'var(--down)' : (i === 6 ? 'var(--ink-4)' : 'var(--up)'); },
        yfmt: function (v) { return v >= 1000 ? (v / 1000).toFixed(1) + 'k' : String(v); },
        tip: function (j) {
          var d = dist[j] || {};
          return '<div class="th">' + esc(d.label || '') + '%</div>' +
            '<div class="tr"><span class="lbl">家数</span><b>' + num(d.n, 0) + '</b></div>' +
            '<div class="tr"><span class="lbl">占比</span><b>' + (b.n ? (d.n / b.n * 100).toFixed(1) : '—') + '%</b></div>';
        },
        source: '新浪 · 全市场快照', asof: T.asof, scope: '全市场 ' + num(b.n, 0) + ' 只（含北交所）',
        note: '红涨绿跌；「平」单独一档。这是快照口径，不与左侧同口径面板混用。'
      });
    } else fail('#m-hist', '涨跌分布缺失');
  }

  /* ---------------- 03 波动 · 风险水位 ---------------- */
  function sec03(T, MH, state) {
    if (MH.ok === false || !MH.vol20) { fail('#m-vol', MH.error); }
    else {
      var v5 = (MH.vol20 || []).slice(-1250);
      var qs = [quantile(v5, .2), quantile(v5, .5), quantile(v5, .8)];
      var hlines = qs.map(function (q, i) {
        return q === null ? null : { value: q, label: [20, 50, 80][i] + ' 分位水位', color: 'var(--ink-4)' };
      }).filter(Boolean);
      state.vol = CH.mount('#m-vol', {
        type: 'line', title: '等权全市场 · 20 日年化波动率',
        subtitle: '左轴 = 波动率(%) · 右轴 = 近 5 年滚动分位(%) · 虚线 = 20 / 50 / 80 分位水位',
        height: 320, unit: '%', endLabels: true,
        x: MH.dates, xLabels: MH.dates.map(dstr), xTicks: 6,
        series: [
          { name: '20 日波动率', values: MH.vol20, color: mk(0), width: 1.8, area: true },
          { name: '5 年滚动分位（右轴）', values: MH.vol20_pctl, color: mk(3), width: 1.3, axis: 'r' }
        ],
        hlines: hlines,
        yLeft: { fmt: function (v) { return v.toFixed(0) + '%'; }, ticks: 4 },
        yRight: { fmt: function (v) { return v.toFixed(0) + '%'; }, min: 0, max: 100, ticks: 4 },
        range: RANGE([{ key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 },
                     { key: 'all', label: '全部', n: Infinity }], '3y'),
        legend: true, zoom: true,
        source: 'A 股日线面板', asof: MH.asof, scope: '等权全市场指数 · 2019 起；分位自 2024 年起有 5 年窗口',
        note: '20 日年化波动率描述「已经发生的波动幅度」，不是风险等级，也不能说明之后涨跌方向。右轴分位 = 当前波动在过去 5 年窗口中的位置。'
      });
    }
    var ve = T.vol_env || {}, cur = ve.cur || {};
    var table = ve.table || [];
    $('#volGrades').innerHTML = table.map(function (g, i) {
      return '<div class="' + (i === ve.grade_idx ? 'on' : '') + '">' + esc(g.range) +
        '<b>' + esc(g.grade) + '</b>未来20日均值 ' + num(g.mean20, 1) + '%</div>';
    }).join('');
    $('#volNote').innerHTML = '<b>当前档位：' + esc(ve.grade || '—') + '（' + esc(ve.grade_range || cur.range || '—') +
      '）</b>，20 日波动率 ' + num(ve.vol20_pct, 2) + '%，近 5 年分位 ' + num(ve.vol20_percentile, 1) + '%。' +
      esc(ve.scope || '') + '<br><b>不能做什么</b>：' + esc(ve.cannot || '') + ' ' + esc((ve.caveat || '').slice(0, 150));
  }

  /* ---------------- 04 行业地图 ---------------- */
  function heatSpec(mode, rows, SW) {
    var items = (rows || []).map(function (r) {
      return { name: r.name, value: Math.max(1, r.mv_yi || 0), pct: r.pct || 0,
               pe: r.pe, pb: r.pb, up: r.up, down: r.down, code: r.code };
    });
    return {
      type: 'treemap', title: '行业热力图 · ' + (mode === 'today' ? '今日' : '近 20 日'),
      subtitle: '面积 = 流通市值（亿元）· 颜色 = ' + (mode === 'today' ? '当日涨跌' : '近 20 日涨跌') + ' · 红涨绿跌 · 悬停看全字段',
      height: 350, items: items, zoom: false, legend: false,
      tip: function (r) {
        return '<div class="th">' + esc(r.name) + ' · ' + esc(r.code || '') + '</div>' +
          '<div class="tr"><span class="lbl">涨跌</span><b>' + pct(r.pct) + '</b></div>' +
          '<div class="tr"><span class="lbl">流通市值</span><b>' + num(r.value, 0) + ' 亿</b></div>' +
          '<div class="tr"><span class="lbl">PE / PB</span><b>' + (finite(r.pe) ? num(r.pe, 1) : '—') +
            ' / ' + (finite(r.pb) ? num(r.pb, 2) : '—') + '</b></div>' +
          '<div class="tr"><span class="lbl">涨 / 跌家数</span><b>' + num(r.up, 0) + ' / ' + num(r.down, 0) + '</b></div>';
      },
      /* 01 §4 跨页跳转：行业热力块 → 行业研究页并带上行业名 */
      onClick: function (r) {
        global.location.href = '/research/industry?sw=' + encodeURIComponent(r.name || '');
      },
      source: '申万宏源研究 · 申万一级行业指数', asof: SW.asof,
      scope: '申万一级 31 行业（流通市值加权）· 面积取流通市值',
      note: '行业指数口径（流通市值加权），不是「个股等权平均」；今日 / 近 20 日切换只换数据，组件实例与交互状态保留（setData）。'
    };
  }
  function renderRank(rows, mode) {
    var sorted = (rows || []).slice().sort(function (a, b) { return b.pct - a.pct; });
    var top = sorted.slice(0, 5), bottom = sorted.slice(-3).reverse();
    var mx = Math.max.apply(null, sorted.map(function (d) { return Math.abs(d.pct || 0); }).concat([1]));
    var list = top.map(function (d) { return { d: d, n: top.indexOf(d) + 1 }; })
      .concat(bottom.map(function (d) { return { d: d, n: sorted.length - bottom.indexOf(d) }; }));
    $('#rankSub').textContent = '按' + (mode === 'today' ? '今日' : '近 20 日') + '涨跌幅排序';
    $('#rankList').innerHTML = list.map(function (x) {
      var d = x.d, w = Math.abs(d.pct || 0) / mx * 50;
      var col = d.pct >= 0 ? 'var(--up)' : 'var(--down)';
      return '<div class="rank-row"><span class="n">#' + x.n + '</span><span>' + esc(d.name) + '</span>' +
        '<span class="b"><i style="left:' + (d.pct >= 0 ? 50 : 50 - w) + '%;width:' + w + '%;background:' + col + '"></i></span>' +
        '<span class="v ' + cls(d.pct) + '">' + pct(d.pct) + '</span></div>';
    }).join('');
    var mxp = Math.max.apply(null, sorted.map(function (d) { return Math.abs(d.pct || 0); }).concat([1]));
    $('#heatRange').textContent = '最大波幅 ±' + mxp.toFixed(2) + '%';
  }
  function sec04(T, SW, HT, H20, state) {
    var rowsToday = (HT.rows && HT.rows.length) ? HT.rows : (SW.snapshot || []);
    var rows20 = H20.rows || [];
    if (!rowsToday.length) fail('#m-heat', HT.error || '行业快照缺失');
    else {
      state.heat = CH.mount('#m-heat', heatSpec('today', rowsToday, SW));
      renderRank(rowsToday, 'today');
      UI.seg('#heatPick', [{ key: 'today', label: '今日' }, { key: '20d', label: '近 20 日' }],
        function (key) {
          var rows = key === 'today' ? rowsToday : rows20;
          if (state.heat) state.heat.setData(heatSpec(key, rows, SW));
          renderRank(rows, key);
        }, 'today');
    }

    /* 轮动观察 */
    var R = T.rotation_obs || {};
    $('#rotCard').innerHTML = '<div class="panel-title"><h3>行业轮动观察</h3><p>' + esc(R.headline || '') + '</p></div>' +
      '<div class="rot-stage">' + (R.stages || []).map(function (s) {
        return '<div class="' + (R.stage_label === s.label ? 'on' : '') + '">' +
          esc(s.label) + '<b>' + num(s.rot_mean, 2) + '</b></div>';
      }).join('') + '</div>' +
      '<p class="note" style="margin:10px 0 0">IC≈' + num(R.ic, 3) + '（弱信号）· ' + esc(R.scope || '') +
      '<br><b>不能做什么</b>：' + esc(R.cannot || '') + '</p>';

    /* 行业轮动 · 20 日涨幅排名带（bump） */
    var dates = SW.dates || [], close = SW.close || {}, inds = SW.indices || [];
    if (dates.length > 80 && inds.length) {
      var m = Math.min(60, dates.length - 20), start = dates.length - m;
      var xs = dates.slice(start).map(function (d) { return d.slice(5); });
      var ranks = [];
      inds.forEach(function (ind) {
        var c = close[ind.code] || [], arr = [];
        for (var i = start; i < dates.length; i++) {
          var prev = c[i - 20];
          arr.push(finite(c[i]) && finite(prev) && prev !== 0 ? (c[i] / prev - 1) * 100 : null);
        }
        ranks.push({ name: ind.name, code: ind.code, ret: arr });
      });
      var rankSeries = ranks.map(function (o) { return Object.assign({}, o, { ranks: new Array(m).fill(null) }); });
      for (var j = 0; j < m; j++) {
        var sorted = rankSeries.slice().sort(function (a, b) {
          var x = a.ret[j], y = b.ret[j];
          if (x === null) return 1; if (y === null) return -1; return y - x;
        });
        sorted.forEach(function (o, r) { o.ranks[j] = r + 1; });
      }
      var last = rankSeries.slice().sort(function (a, b) { return (a.ranks[m - 1] || 99) - (b.ranks[m - 1] || 99); }).slice(0, 8);
      state.bump = CH.mount('#m-bump', {
        type: 'bump', title: '行业轮动 · 20 日涨幅排名',
        subtitle: '最近 ' + m + ' 个交易日 · 线越靠上 = 排名越靠前（第 1 名在最上）',
        height: 300, maxRank: 12,
        x: xs, series: last.map(function (o, k) {
          return { name: o.name, color: mk(k),
                   // 超出 maxRank 的名次置 null 断段（与行业页口径一致），不画到图外被裁剪
                   ranks: o.ranks.map(function (r) { return r != null && r <= 12 ? r : null; }) };
        }),
        tip: function (j, vx, off) {
          var k = start + (off || 0) + j;
          var arr = rankSeries.map(function (o) { return { nm: o.name, r: o.ranks[k], ret: o.ret[k] }; })
            .filter(function (x) { return x.r !== null; }).sort(function (a, b) { return a.r - b.r; }).slice(0, 6);
          return '<div class="th">' + esc(dates[k] || '') + '</div>' +
            arr.map(function (x) { return '<div class="tr"><span class="lbl">#' + x.r + ' ' + esc(x.nm) +
              '</span><b>' + pct(x.ret) + '</b></div>'; }).join('');
        },
        range: RANGE([{ key: '20d', label: '近20日', n: 20 }, { key: '60d', label: '近60日', n: 60 }], '60d'),
        legend: true, zoom: true,
        source: '申万宏源研究 · 申万一级行业指数', asof: SW.asof,
        scope: '流通市值加权 · 20 日涨幅排名',
        note: '排名带只做描述：某条线长期停在第一说明领涨主线稳定，顶部扎堆说明轮动快。IC≈0.165 是弱信号，不能用来预测下一个领涨行业。'
      });
    } else fail('#m-bump', SW.error || '行业历史不足');
  }

  /* ---------------- 05 资金水位 ---------------- */
  function sec05(T, SH, state) {
    var w = (SH.periods || {}).w || {};
    var xs = w.x || [], core = w.core || [], idx = w.idx || [], net = w.net || [];
    if (xs.length) {
      state.etf = CH.mount('#m-etf', {
        type: 'line', title: '核心池 ETF 总份额 × 上证指数',
        subtitle: '8 只宽基 ETF · 左轴 = 总份额（亿份）· 右轴 = 上证指数（点）· 周频末值',
        height: 300, endLabels: true,
        x: xs, xLabels: xs.map(dstr), xTicks: 6,
        series: [
          { name: '核心池总份额', values: core, color: mk(0), width: 1.8, area: true },
          { name: '上证指数（右轴）', values: idx, color: mk(3), width: 1.4, axis: 'r' }
        ],
        yLeft: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
        yRight: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
        range: RANGE(W5, '3y'), legend: true, zoom: true,
        source: '上交所 / 深交所 每日 ETF 份额 · 新浪指数', asof: SH.end,
        scope: '核心池 8 只 · 周频末值 · ' + xs.length + ' 周',
        note: '份额变化只反映一级市场申赎；把它和上证指数放一起是为了看「份额与点位是否同步」，不代表资金推动指数。'
      });
      state.net = CH.mount('#m-net', {
        type: 'bars', title: '周度 ETF 估算净申购 / 估算净赎回',
        subtitle: 'Σ（份额变化 × 当日收盘价）· 正值 = 估算净申购，负值 = 估算净赎回',
        height: 180, unit: '亿元',
        values: net, labels: xs.map(function (d) { return d.slice(5); }), labelEvery: 12,
        zoom: false, legend: false,
        color: function (v) { return v >= 0 ? 'var(--up)' : 'var(--down)'; },
        yfmt: function (v) { return String(v); },
        tip: function (j, vx, off) {
          var k = (off || 0) + j;
          return '<div class="th">' + esc(xs[k] || '') + ' 当周</div>' +
            '<div class="tr"><span class="lbl">' + (net[k] >= 0 ? 'ETF 估算净申购' : 'ETF 估算净赎回') +
            '</span><b>' + (net[k] > 0 ? '+' : '') + num(net[k], 1) + ' 亿</b></div>';
        },
        range: RANGE(W5, '3y'),
        source: '上交所 / 深交所 每日 ETF 份额', asof: SH.end, scope: '核心池 8 只 · 周频',
        note: '份额变化 × 价格只是估算，不等于实际资金净流入，也不是官方披露的「国家队买入」；只覆盖核心池 8 只 ETF。'
      });
    } else { fail('#m-etf', SH.error || '份额历史缺失'); fail('#m-net', SH.error); }

    var eg = ((T.regime || {}).etf || {}).groups || [];
    var mx = Math.max.apply(null, eg.map(function (g) { return Math.abs(g.money_yi || 0); }).concat([1]));
    $('#etfGroups').innerHTML = eg.map(function (g) {
      var v = g.money_yi || 0, ww = Math.abs(v) / mx * 50;
      return '<div class="row"><span>' + esc(g.name) + '</span><span class="track">' +
        '<i style="left:' + (v >= 0 ? 50 : 50 - ww) + '%;width:' + ww + '%;background:' +
        (v >= 0 ? 'var(--up)' : 'var(--down)') + '"></i></span>' +
        '<span class="v ' + cls(v) + '">' + (v > 0 ? '+' : '') + num(v, 1) + '</span></div>';
    }).join('');
    $('#etfToday').textContent = '份额公示日 ' + (((T.regime || {}).etf || {}).date || T.asof || '—');
    var coreRows = ((T.national || {}).core || []).slice().sort(function (a, b) { return b.money_yi - a.money_yi; });
    $('#etfTop').innerHTML = '<thead><tr><th>ETF</th><th>份额(亿份)</th><th>估算(亿元)</th><th>涨跌</th></tr></thead><tbody>' +
      coreRows.map(function (c) {
        return '<tr><td>' + esc(c.name) + '</td><td>' + num(c.shares_yi, 1) + '</td>' +
          '<td class="' + cls(c.money_yi) + '">' + (c.money_yi > 0 ? '+' : '') + num(c.money_yi, 1) + '</td>' +
          '<td class="' + cls(c.pct_chg) + '">' + pct(c.pct_chg) + '</td></tr>';
      }).join('') + '</tbody>';
  }

  /* ---------------- 06 风格估值 ---------------- */
  function sec06(SP, state) {
    var dates = SP.dates || [], inds = SP.indices || [], series = SP.series || {};
    if (!dates.length || !inds.length) { fail('#m-style', SP.error); return; }
    /* 对数纵轴：页面只做数值变换并给出反算的 fmt / tip，坐标轴仍由组件画 */
    function logVals(code) {
      return (series[code] || []).map(function (v) { return finite(v) && v > 0 ? Math.log10(v) : null; });
    }
    var ss = inds.map(function (d, k) { return { name: d.short || d.name, color: mk(k), width: 1.6, values: logVals(d.code) }; });
    state.style = CH.mount('#m-style', {
      type: 'line', title: '申万风格指数 · PE 历史（对数纵轴）',
      subtitle: '同一口径：申万指数分析日报「市盈率(倍)」· 日频 · 悬停看当天四条线的 PE',
      height: 340, endLabels: true,
      x: dates, xLabels: dates.map(dstr), xTicks: 6, series: ss,
      yLeft: { fmt: function (v) { var x = Math.pow(10, v); return x >= 10 ? x.toFixed(0) : x.toFixed(1); }, ticks: 5 },
      range: RANGE([{ key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 },
                    { key: '5y', label: '近5年', n: 1250 }, { key: 'all', label: '全部', n: Infinity }], '3y'),
      legend: true, zoom: true,
      tip: function (j, vx, a) {
        var k = a + j;
        return '<div class="th">' + esc(dates[k] || '') + '</div>' + inds.map(function (d, q) {
          var v = (series[d.code] || [])[k];
          return '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(q) +
            '"></span>' + esc(d.short || d.name) + '</span><b>' + (finite(v) ? num(v, 2) + ' 倍' : '—') + '</b></div>';
        }).join('');
      },
      source: '申万宏源研究 · 指数分析日报', asof: SP.latest_date,
      scope: '整体法滚动 PE · 日频 · ' + dates.length + ' 点',
      note: '纵轴为对数刻度：新股指数 PE 可以到几百倍，线性刻度会把另外三条线压平。四种风格盈利结构不同，绝对 PE 不能直接比谁更便宜；历史分位只是位置描述。'
    });
    $('#styleBadge').textContent = '4 条风格线 · 截至 ' + (SP.latest_date || '—');
  }

  function build(T, MH, IH, SW, HT, H20, SP, SH) {
    var state = {};
    l1(T, MH, IH);
    sec01(T, IH, state);
    sec02(T, MH, state);
    sec03(T, MH, state);
    sec04(T, SW, HT, H20, state);
    sec05(T, SH, state);
    sec06(SP, state);
    /* 供浏览器验收断言：每节由哪个组件实例渲染 */
    global.__ATLAS_MARKET = { ok: T.ok !== false, asof: T.asof, instances: CH.registry().length, state: state };
    document.body.dataset.marketReady = '1';
  }

  function init() {
    Promise.all([
      get('/api/today'), get('/api/market_history'), get('/api/index_history'),
      get('/api/industry_history'), get('/api/industry_heat?mode=today'), get('/api/industry_heat?mode=20d'),
      get('/api/style_pe'), get('/api/share_history')
    ]).then(function (r) { build.apply(null, r); });
  }

  global.Atlas.ready(init);
})(window);
