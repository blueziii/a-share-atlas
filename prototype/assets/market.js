/* 市场首页原型 — 真实数据快照 atlas.market */
(function () {
  'use strict';
  var $ = Atlas.$, $$ = Atlas.$$, esc = Atlas.esc, F = Atlas.F, cls = Atlas.cls;
  var M = (window.ATLAS_DATA || {}).market;
  if (!M) return;

  var CK = AtlasChart.colors();
  var PAL = AtlasChart.palette();

  /* ---------- helpers ---------- */
  function minusMonths(ds, months) {
    var p = ds.split('-').map(Number);
    var d = new Date(Date.UTC(p[0], p[1] - 1 - months, p[2]));
    return d.toISOString().slice(0, 10);
  }
  function cutIndex(dates, months) {
    if (!months) return 0;
    var s = minusMonths(dates[dates.length - 1], months);
    for (var i = 0; i < dates.length; i++) if (dates[i] >= s) return i;
    return 0;
  }
  function segHTML(id, items, active) {
    var box = $('#' + id); if (!box) return;
    box.innerHTML = items.map(function (it) {
      return '<button type="button" data-v="' + it[0] + '" class="' + (it[0] === active ? 'on' : '') + '">' + it[1] + '</button>';
    }).join('');
  }
  function segClick(id, fn) {
    $$('#' + id + ' button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('#' + id + ' button').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); fn(b.getAttribute('data-v'));
      });
    });
  }

  /* ---------- header ---------- */
  $('#asofChip').textContent = M.meta.asof;
  $('#asofMeta').textContent = M.meta.asof;
  $('#asofTime').textContent = (M.meta.asof_time || '').slice(0, 5);
  $('#dq').textContent = M.meta.quality.label || '—';
  var lab = (M.insight && M.insight.label) || '今日';
  $('#h1line').innerHTML = esc(lab) + '日，<em>看温度</em>';
  $('#lede').innerHTML = esc((M.insight && M.insight.summary) || '');
  var parts = String((M.regime && M.regime.summary) || '').split(' · ').filter(Boolean);
  $('#heroFacts').innerHTML = parts.map(function (p) {
    var tone = /普涨|偏强|扩散|净申购|集中/.test(p) ? 'up' : (/普跌|偏弱|收缩|净赎回/.test(p) ? 'down' : '');
    return '<span class="pill"><span class="dot ' + (tone === 'up' ? 'warn' : '') + '"></span>' + esc(p) + '</span>';
  }).join('');

  /* ---------- readouts ---------- */
  (function readouts() {
    var meta = {};
    M.indexes.forEach(function (x) { meta[x.code] = x; });
    var sh = meta['sh000001'] || {};
    var sSeries = (M.index_series['sh000001'] || {}).close || [];
    var recent = sSeries.slice(-60);
    var t = M.temp;
    var ru = t.up_ratio.slice(-60), rm = t.median_pct.slice(-60);
    if (t.today && t.today.panel) { ru[ru.length - 1] = t.today.panel.up_ratio; rm[rm.length - 1] = t.today.panel.median_pct; }
    var vals = [
      { k: '上证指数', v: F.num(sh.price, 2), chg: sh.pct, sub: '成交 ' + (sh.amount_yi != null ? sh.amount_yi.toFixed(0) + ' 亿' : '—'), spark: recent, color: CK.accent },
      { k: '个股涨跌中位数', v: F.pct(M.breadth.median_pct, 2), chg: null, sub: '全市场快照 ' + M.breadth.n.toLocaleString() + ' 只', spark: rm, color: CK.ink3 },
      { k: '上涨家数占比', v: (M.breadth.up / M.breadth.n * 100).toFixed(1) + '%', chg: null, sub: '全市场 ' + M.breadth.n.toLocaleString() + ' 只（含北交所）', spark: ru, color: CK.accent },
      { k: '全市场成交额', v: (M.breadth.amount_yi / 10000).toFixed(2), unit: '万亿', sub: '涨停 ' + M.breadth.limit_up + ' · 跌停 ' + M.breadth.limit_down, spark: null, color: CK.amber }
    ];
    var html = vals.map(function (d, i) {
      var ch = d.chg != null ? '<span class="' + cls(d.chg) + '">' + F.pct(d.chg, 2) + '</span>' : '';
      return '<div class="readout"><div class="k">' + d.k + '</div><div class="v"><b class="' + (d.chg != null ? cls(d.chg) : '') + '">' + d.v + '</b>' + (d.unit ? '<span class="muted">' + d.unit + '</span>' : '') + ch + '</div>' +
        (d.spark ? '<div class="spark" id="rsp' + i + '"></div>' : '') + '<div class="sub">' + d.sub + '</div></div>';
    }).join('');
    $('#readouts').innerHTML = html;
    vals.forEach(function (d, i) { if (d.spark) AtlasChart.spark($('#rsp' + i), d.spark, { color: d.color, height: 26, area: true }); });
  })();

  /* =====================================================================
     01 指数
     ===================================================================== */
  var IDX = M.indexes.slice();
  var IDX_DATES = M.index_series['sh000001'].dates;
  var idxMaps = {};
  IDX.forEach(function (x) {
    var s = M.index_series[x.code];
    var mp = {};
    if (s) for (var i = 0; i < s.dates.length; i++) mp[s.dates[i]] = s.close[i];
    idxMaps[x.code] = mp;
  });
  var idxColor = ['--mark-1', '--mark-2', '--mark-3', '--mark-4', '--mark-5', '--mark-6', '--mark-7', '--mark-8', '--ink-3'];
  function colorOf(i) { return getComputedStyle(document.documentElement).getPropertyValue(idxColor[i % idxColor.length]).trim(); }
  var idxSel = { 'sh000001': 1, 'sh000300': 1, 'sh000905': 1, 'sz399006': 1, 'sh000688': 1 };
  var idxRange = '12';

  segHTML('idxRange', [['3', '3 月'], ['6', '6 月'], ['12', '1 年'], ['36', '3 年']], '12');

  function renderIndex() {
    var months = +idxRange;
    var start = cutIndex(IDX_DATES, months);
    var dates = IDX_DATES.slice(start);
    var series = [];
    IDX.forEach(function (x, i) {
      if (!idxSel[x.code]) return;
      var mp = idxMaps[x.code];
      var base = null;
      for (var k = start; k < IDX_DATES.length; k++) { var v = mp[IDX_DATES[k]]; if (v != null) { base = v; break; } }
      var vals = dates.map(function (d) { var v = mp[d]; return (v == null || !base) ? null : +(v / base * 100).toFixed(2); });
      series.push({ name: x.name, values: vals, color: colorOf(i), width: 1.7, area: false });
    });
    AtlasChart.line($('#idxChart'), {
      height: 316, pad: { t: 16, r: 14, b: 26, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
      series: series,
      yLeft: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
      hlines: [{ value: 100, label: '起点 100', color: CK.ink4, dash: '3 4' }],
      endLabels: true,
      tip: function (i) {
        var rows = series.map(function (s) { return { n: s.name, c: s.color, v: s.values[i] }; })
          .filter(function (r) { return r.v != null; }).sort(function (a, b) { return b.v - a.v; });
        return '<div class="th">' + dates[i] + '</div>' + rows.map(function (r) {
          return '<div class="tr"><span class="lbl"><i class="sw" style="background:' + r.c + '"></i>' + r.n + '</span><span><b>' + r.v.toFixed(1) + '</b> <span style="opacity:.7">' + F.pct(r.v - 100, 1) + '</span></span></div>';
        }).join('');
      }
    });
  }

  function renderIdxLegend() {
    $('#idxLegend').innerHTML = IDX.map(function (x, i) {
      return '<button type="button" class="lg' + (idxSel[x.code] ? '' : ' off') + '" data-code="' + x.code + '"><i style="background:' + colorOf(i) + '"></i>' + x.name + '</button>';
    }).join('');
    $$('#idxLegend .lg').forEach(function (b) {
      b.addEventListener('click', function () {
        var c = b.getAttribute('data-code');
        if (idxSel[c]) { if (Object.keys(idxSel).filter(function (k) { return idxSel[k]; }).length <= 1) return Atlas.toast('至少保留一条对比线'); delete idxSel[c]; }
        else idxSel[c] = 1;
        renderIdxLegend(); renderIndex(); renderIdxList();
      });
    });
  }

  function renderIdxList() {
    $('#idxList').innerHTML = '<div class="panel-head"><div class="panel-title"><h3>主要指数快照</h3><p>2026-12-31 收盘 · 点击行加入 / 移出对比</p></div></div>' +
      IDX.map(function (x, i) {
        return '<div class="idx-row' + (idxSel[x.code] ? ' on' : '') + '" data-code="' + x.code + '" role="button" tabindex="0">' +
          '<div class="idx-name"><b>' + esc(x.name) + '</b><span>' + x.code + '</span></div>' +
          '<div class="idx-spk" id="isp' + i + '"></div>' +
          '<div class="idx-val">' + F.num(x.price, 2) + '</div>' +
          '<div class="idx-chg ' + cls(x.pct) + '">' + F.pct(x.pct, 2) + '</div></div>';
      }).join('');
    IDX.forEach(function (x, i) {
      var s = (M.index_series[x.code] || {}).close || [];
      AtlasChart.spark($('#isp' + i), s.slice(-40), { color: x.pct >= 0 ? CK.up : CK.down, height: 22, area: false, pad: 1 });
    });
    $$('#idxList .idx-row').forEach(function (row) {
      row.addEventListener('click', function () {
        var c = row.getAttribute('data-code');
        if (idxSel[c]) { if (Object.keys(idxSel).filter(function (k) { return idxSel[k]; }).length <= 1) return Atlas.toast('至少保留一条对比线'); delete idxSel[c]; }
        else idxSel[c] = 1;
        renderIdxLegend(); renderIndex(); renderIdxList();
      });
    });
  }
  segClick('idxRange', function (v) { idxRange = v; renderIndex(); });
  renderIdxLegend(); renderIndex(); renderIdxList();

  /* =====================================================================
     02 市场温度 + 分布
     ===================================================================== */
  var T = M.temp;
  var tempRange = '12';
  segHTML('tempRange', [['6', '6 月'], ['12', '1 年'], ['36', '3 年'], ['0', '全部']], '12');

  function renderTemp() {
    var start = cutIndex(T.dates, +tempRange);
    var dates = T.dates.slice(start);
    var lastI = dates.length - 1;
    var todayPanel = (T.today && T.today.panel) ? T.today.panel : null;
    var todayVals = dates.map(function (_, i) { return (i === lastI && todayPanel) ? todayPanel.up_ratio : null; });
    AtlasChart.line($('#tempChart'), {
      height: 300, pad: { t: 14, r: 16, b: 26, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
      series: [
        { name: '当日上涨占比', values: T.up_ratio.slice(start), color: CK.ink3, opacity: .5, width: .8, axis: 'l', noEnd: true },
        { name: '20日均线', values: T.up_ratio_ma20.slice(start), color: CK.accent, area: true, areaOpacity: .13, width: 2.0, axis: 'l', noEnd: true },
        { name: '今日快照（同口径）', values: todayVals, color: CK.up, width: 0, axis: 'l', endR: 4.5 }
      ],
      yLeft: { min: 0, max: 100, fmt: function (v) { return v + '%'; }, ticks: 5 },
      hlines: [
        { value: 65, label: '65% 经验阈值', color: CK.up, dash: '4 4' },
        { value: 35, label: '35% 经验阈值', color: CK.down, dash: '4 4' }
      ],
      endLabels: true,
      tip: function (i) {
        var d = dates[i];
        if (T.today && d === T.today.date) {
          var a = T.today.all || {};
          return '<div class="th">' + d + ' · 今日快照</div>' +
            '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.up + '"></i>同口径 5,149 只</span><b>' + (todayPanel ? todayPanel.up_ratio + '%' : '—') + '</b></div>' +
            '<div class="tr"><span class="lbl">全市场 5,586 只（含北交所）</span><b>' + (a.up_ratio != null ? a.up_ratio + '%' : '—') + '</b></div>' +
            '<div class="tr"><span class="lbl" style="opacity:.65">今日快照未并入历史序列 / MA20</span></div>';
        }
        return '<div class="th">' + d + '</div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.ink3 + '"></i>上涨家数占比（5,149 只）</span><b>' + (T.up_ratio[start + i] == null ? '—' : T.up_ratio[start + i] + '%') + '</b></div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.accent + '"></i>20 日均线</span><b>' + (T.up_ratio_ma20[start + i] == null ? '—' : T.up_ratio_ma20[start + i] + '%') + '</b></div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.ink3 + '"></i>涨跌中位数</span><b>' + F.pct(T.median_pct[start + i], 2) + '</b></div>';
      }
    });
    var tp = T.today && T.today.panel, ta = T.today && T.today.all;
    var foot = document.getElementById('tempFoot');
    if (foot && tp && ta) {
      foot.textContent = '历史：' + T.panel.n.toLocaleString() + ' 只 · 今日同口径：' + tp.n.toLocaleString() + ' 只 · 全市场快照：' + ta.n.toLocaleString() + ' 只（含北交所）';
    }
  }
  segClick('tempRange', function (v) { tempRange = v; renderTemp(); });
  renderTemp();

  /* ---- thermo ---- */
  (function thermo() {
    var b = M.breadth;
    var tp = (T.today && T.today.panel) || null;
    var ta = (T.today && T.today.all) || null;
    var upPct = tp ? +(tp.up_ratio.toFixed(1)) : +(b.up / b.n * 100).toFixed(1);
    var state = upPct >= 65 ? '普涨' : upPct <= 35 ? '普跌' : upPct >= 55 ? '偏强' : upPct <= 45 ? '偏弱' : '分化';
    var tone = upPct >= 65 ? 'up' : upPct <= 35 ? 'down' : '';
    var lu = tp ? tp.limit_up : b.limit_up, ld = tp ? tp.limit_down : b.limit_down;
    var med = tp ? tp.median_pct : b.median_pct;
    var u = tp ? tp.up : b.up, dd = tp ? tp.down : b.down, ff = tp ? tp.flat : b.flat;
    var html = '<div class="panel-head"><div class="panel-title"><h3>今日温度</h3><p>今日快照 ∩ 日线面板 · 5,149 只同口径</p></div><span class="chip ' + tone + '">' + esc(state) + '</span></div>' +
      '<div style="padding:4px 18px 0">' +
      '<div class="big"><b class="' + tone + '">' + upPct + '</b><span>% 上涨占比</span></div>' +
      '<div class="meter">' +
      '<div class="track">' +
      '<i style="width:35%;background:var(--down);opacity:.55"></i>' +
      '<i style="width:10%;background:var(--down);opacity:.3"></i>' +
      '<i style="width:10%;background:var(--surface-3)"></i>' +
      '<i style="width:10%;background:var(--up);opacity:.3"></i>' +
      '<i style="width:35%;background:var(--up);opacity:.55"></i>' +
      '</div>' +
      '<div class="mark" style="left:' + upPct + '%"><b>' + upPct + '%</b></div>' +
      '<div class="tickrow"><span>0 普跌</span><span>35%</span><span>65%</span><span>100 普涨</span></div>' +
      '</div>' +
      '<div class="thermo-stats">' +
      '<div><span>涨停</span><b class="up">' + lu + '</b></div>' +
      '<div><span>跌停</span><b class="down">' + ld + '</b></div>' +
      '<div><span>涨跌中位</span><b class="' + cls(med) + '">' + F.pct(med, 2) + '</b></div>' +
      '</div>' +
      '<p class="muted" style="margin-top:10px;font-size:11.5px">同口径 5,149 只：上涨 ' + u.toLocaleString() + ' · 平 ' + ff + ' · 下跌 ' + dd.toLocaleString() + ' · 全市场成交 ' + (b.amount_yi / 10000).toFixed(2) + ' 万亿</p>' +
      (ta ? '<p class="muted" style="margin-top:6px;font-size:11px;line-height:1.65;border-top:1px dashed var(--line);padding-top:6px">全市场快照 ' + ta.n.toLocaleString() + ' 只（含北交所 361 只）：上涨占比 <b>' + ta.up_ratio + '%</b>，涨停 ' + ta.limit_up + ' / 跌停 ' + ta.limit_down + '。两个口径的差异来自股票池，<b>不并入同一条曲线、也不进 20 日均线</b>。</p>' : '') +
      '</div>';
    $('#thermo').innerHTML = html;
  })();

  /* ---- distribution histogram ---- */
  (function hist() {
    var d = M.breadth.dist;
    var labels = d.map(function (x) { return x.label; });
    var vals = d.map(function (x) { return x.n; });
    var total = M.breadth.n;
    $('#histSub').textContent = '全市场 ' + total.toLocaleString() + ' 只 · 上涨 ' + M.breadth.up.toLocaleString() + ' / 平 ' + M.breadth.flat + ' / 下跌 ' + M.breadth.down.toLocaleString();
    AtlasChart.bars($('#histChart'), {
      height: 158, pad: { t: 10, r: 8, b: 28, l: 34 },
      values: vals, labels: labels, labelEvery: 2,
      color: function (v, i) { return i < 6 ? CK.down : (i === 6 ? CK.ink4 : CK.up); },
      yfmt: function (v) { return v >= 1000 ? (v / 1000).toFixed(1) + 'k' : v; },
      tip: function (i) {
        return '<div class="th">' + labels[i] + ' 档</div><div class="tr"><span class="lbl">家数</span><b>' + vals[i].toLocaleString() + ' 只</b></div><div class="tr"><span class="lbl">占比</span><b>' + (vals[i] / total * 100).toFixed(1) + '%</b></div>';
      }
    });
  })();

  /* =====================================================================
     03 波动
     ===================================================================== */
  var volRange = '36';
  segHTML('volRange', [['12', '1 年'], ['36', '3 年'], ['0', '全部']], '36');

  function quantile(arr, q) {
    var vs = arr.filter(function (v) { return v != null && isFinite(v); }).sort(function (a, b) { return a - b; });
    if (!vs.length) return null;
    var k = (vs.length - 1) * q, lo = Math.floor(k), hi = Math.min(lo + 1, vs.length - 1);
    return +(vs[lo] + (vs[hi] - vs[lo]) * (k - lo)).toFixed(1);
  }
  var volLast5y = T.vol20.slice(-1250).filter(function (v) { return v != null; });
  var volQ = [quantile(volLast5y, .2), quantile(volLast5y, .5), quantile(volLast5y, .8)];

  function renderVol() {
    var start = cutIndex(T.dates, +volRange);
    var dates = T.dates.slice(start);
    AtlasChart.line($('#volChart'), {
      height: 280, pad: { t: 14, r: 16, b: 26, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
      series: [{ name: '20日年化波动率', values: T.vol20.slice(start), color: CK.accent, area: true, areaOpacity: .1, width: 1.7, axis: 'l' }],
      yLeft: { min: 0, fmt: function (v) { return v.toFixed(0) + '%'; }, ticks: 4 },
      hlines: [
        { value: volQ[2], label: '', color: CK.up, dash: '4 4' },
        { value: volQ[1], label: '', color: CK.ink3, dash: '3 4' },
        { value: volQ[0], label: '', color: CK.down, dash: '4 4' }
      ],
      tip: function (i) {
        var k = start + i;
        return '<div class="th">' + dates[i] + '</div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.accent + '"></i>20 日年化波动率</span><b>' + (T.vol20[k] == null ? '—' : T.vol20[k] + '%') + '</b></div>' +
          '<div class="tr"><span class="lbl">5 年滚动分位</span><b>' + (T.vol20_pctl[k] == null ? '—' : T.vol20_pctl[k] + '%') + '</b></div>';
      }
    });
  }
  segClick('volRange', function (v) { volRange = v; renderVol(); });
  renderVol();
  $('#volQNote').textContent = '虚线：近 5 年 20 / 50 / 80 分位 = ' + volQ[0] + '% / ' + volQ[1] + '% / ' + volQ[2] + '%';

  (function volGrades() {
    var ve = M.vol_env; if (!ve || !ve.table) return;
    $('#volGrades').innerHTML = ve.table.map(function (g) {
      return '<div class="' + (g.grade === ve.grade ? 'on' : '') + '"><b>' + g.grade + '</b>' + g.range + '<br><em style="font-style:normal;font-family:var(--num);opacity:.75">未来20日均值 ' + g.mean20 + '%</em></div>';
    }).join('');
    var cur = ve.cur || {};
    $('#volNote').innerHTML = '当前读数：20 日年化波动 <b>' + ve.vol20_pct + '%</b>，处在近 5 年 <b>' + ve.vol20_percentile + '%</b> 分位，属于「<b>' + ve.grade + '</b>」档（' + ve.grade_range + '）。' +
      '这一档历史上未来 20 日的平均已实现波动约 <b>' + (cur.mean20 != null ? cur.mean20 + '%' : '—') + '</b>。' +
      '<br>它只描述「波动幅度」的环境，<b>不判断涨跌方向</b>，也不是买卖信号。' + (ve.cannot ? '（' + esc(ve.cannot) + '）' : '');
  })();

  /* =====================================================================
     04 行业
     ===================================================================== */
  var H = M.industry_hist;
  var secInfo = {};
  M.sectors.forEach(function (s) { secInfo[s.name] = s; });
  var indNames = H.names.slice();
  var indDates = H.dates;
  var indClose = indNames.map(function (nm, i) { return H.close[H.codes[i]] || []; });
  var nIndDates = indDates.length;
  var heatMode = 'today';

  function pctOf(i, mode) {
    var arr = indClose[i], n = arr.length;
    if (n < 22) return null;
    var a = arr[n - 1], b = arr[n - 1 - (mode === 'today' ? 1 : 20)];
    if (a == null || b == null || !b) return null;
    return +( (a / b - 1) * 100 ).toFixed(2);
  }
  var indPctToday = indNames.map(function (_, i) { return pctOf(i, 'today'); });
  var indPct20 = indNames.map(function (_, i) { return pctOf(i, '20d'); });

  function heatItems(mode) {
    var p = mode === 'today' ? indPctToday : indPct20;
    return indNames.map(function (nm, i) {
      var s = secInfo[nm] || {};
      return { name: nm, value: s.mv_yi || 100, pct: p[i] == null ? 0 : p[i], pe: s.pe, pb: s.pb, up: s.up, n: s.n, code: H.codes[i] };
    });
  }

  function renderHeat() {
    var items = heatItems(heatMode);
    var maxAbs = Math.max.apply(null, items.map(function (d) { return Math.abs(d.pct); }).concat([1]));
    $('#heatRange').textContent = '±' + maxAbs.toFixed(2) + '%';
    $('#heatTitle').textContent = '行业热力图 · ' + (heatMode === 'today' ? '今日' : '近 20 日');
    AtlasChart.treemap($('#treemap'), items, {
      height: 360, maxAbs: maxAbs,
      tip: function (r) {
        return '<div class="th">' + r.name + '</div>' +
          '<div class="tr"><span class="lbl">' + (heatMode === 'today' ? '今日' : '近20日') + '涨跌</span><b class="' + cls(r.pct) + '">' + F.pct(r.pct, 2) + '</b></div>' +
          '<div class="tr"><span class="lbl">流通市值</span><b>' + (r.value ? r.value.toFixed(0) + ' 亿' : '—') + '</b></div>' +
          '<div class="tr"><span class="lbl">PE / PB</span><b>' + (r.pe || '—') + ' / ' + (r.pb || '—') + '</b></div>' +
          '<div class="tr"><span class="lbl">上涨 / 家数</span><b>' + (r.up != null ? r.up : '—') + ' / ' + (r.n != null ? r.n : '—') + '</b></div>';
      },
      onClick: function () { Atlas.toast('正式版：进入「研究 · 行业」查看该行业详情'); }
    });

    // 领涨 / 领跌
    var sorted = items.slice().sort(function (a, b) { return b.pct - a.pct; });
    var rows = sorted.slice(0, 5).concat([{ sep: 1 }]).concat(sorted.slice(-3).reverse());
    var html = '', rk = 0;
    rows.forEach(function (r, i) {
      if (r.sep) { html += '<div style="height:1px;background:var(--line);margin:4px 0"></div>'; return; }
      var w = Math.abs(r.pct) / maxAbs * 50;
      html += '<div class="rank-row"><span class="n">' + (++rk) + '</span><span>' + esc(r.name) + '</span>' +
        '<span class="b"><i style="' + (r.pct >= 0 ? 'left:50%;' : 'left:' + (50 - w) + '%;') + 'width:' + w.toFixed(1) + '%;background:' + (r.pct >= 0 ? 'var(--up)' : 'var(--down)') + '"></i></span>' +
        '<span class="v ' + cls(r.pct) + '">' + F.pct(r.pct, 2) + '</span></div>';
    });
    $('#rankList').innerHTML = html;
    $('#rankSub').textContent = (heatMode === 'today' ? '按今日涨跌幅' : '按近 20 日涨跌幅') + ' · 前 5 / 后 3';
  }
  $$('#heatMode button').forEach(function (b) {
    b.addEventListener('click', function () {
      $$('#heatMode button').forEach(function (x) { x.classList.remove('on'); });
      b.classList.add('on'); heatMode = b.getAttribute('data-v'); renderHeat();
    });
  });
  renderHeat();

  (function rotation() {
    var R = M.rotation; if (!R || !R.ok) { $('#rotCard').innerHTML = '<div class="panel-head"><div class="panel-title"><h3>行业轮动观察</h3><p>数据不可用</p></div></div>'; return; }
    var html = '<div class="panel-head"><div class="panel-title"><h3>行业轮动观察</h3><p>领涨行业连续在位天数</p></div><span class="chip accent">' + esc(R.stage_label) + '</span></div>' +
      '<div style="padding:2px 18px 0"><div style="display:flex;align-items:baseline;gap:8px"><b style="font-size:22px">' + esc(R.leader) + '</b><span class="muted" style="font-size:12px">20日 ' + F.pct(R.leader_ret20, 1) + ' · 连续领涨 ' + R.duration + ' 天</span></div>' +
      '<div class="rot-stage">' + R.stages.map(function (s) {
        return '<div class="' + (s.label === R.stage_label ? 'on' : '') + '"><b>' + s.label + '</b>轮动 ' + s.rot_mean.toFixed(2) + '</div>';
      }).join('') + '</div>' +
      '<p class="muted" style="margin-top:10px;font-size:11.5px;line-height:1.65">当前阶段「' + esc(R.stage_name) + '」，历史样本 ' + R.stage_n + ' 次。<br>领涨越久 → 之后行业排名越易洗牌（IC ' + R.ic + '，弱信号）；<b>不预测下一个领涨行业</b>。</p></div>';
    $('#rotCard').innerHTML = html;
  })();

  (function bump() {
    // 近 60 个交易日、20 日涨幅排名
    var N = indDates.length;
    var startI = Math.max(21, N - 60);
    var xs = indDates.slice(startI), m = xs.length;
    var ranks = indNames.map(function () { return new Array(m).fill(null); });
    var rets = [];
    for (var k = 0; k < m; k++) {
      var i = startI + k, arr = [];
      for (var j = 0; j < indNames.length; j++) {
        var a = indClose[j][i], b = indClose[j][i - 20];
        var r = (a != null && b) ? (a / b - 1) : -1e9;
        arr.push({ j: j, r: r });
        rets.push(r);
      }
      arr.sort(function (p, q) { return q.r - p.r; });
      for (var q = 0; q < arr.length; q++) ranks[arr[q].j][k] = q + 1;
    }
    var last = ranks.map(function (r) { return r[m - 1]; });
    var order = indNames.map(function (_, i) { return i; }).sort(function (a, b) { return last[a] - last[b]; });
    var pick = order.slice(0, 7);
    var series = pick.map(function (j, k) {
      return { name: indNames[j], ranks: ranks[j], color: PAL[k % PAL.length] };
    });
    AtlasChart.bump($('#bumpChart'), {
      height: 330, x: xs.map(function (d) { return d.slice(5); }), series: series,
      maxRank: 31, gridRanks: [1, 5, 10, 15, 20, 25, 31],
      tip: function (i) {
        var arr = indNames.map(function (nm, j) { return { nm: nm, r: ranks[j][i], ret: (indClose[j][startI + i] / indClose[j][startI + i - 20] - 1) * 100 }; })
          .filter(function (x) { return x.r != null; }).sort(function (a, b) { return a.r - b.r; }).slice(0, 6);
        return '<div class="th">' + indDates[startI + i] + '</div>' + arr.map(function (x) {
          return '<div class="tr"><span class="lbl">#' + x.r + ' ' + esc(x.nm) + '</span><b>' + F.pct(x.ret, 1) + '</b></div>';
        }).join('');
      }
    });
  })();

  /* =====================================================================
     05 ETF
     ===================================================================== */
  var E = M.etf;
  var etfRange = '36';
  segHTML('etfRange', [['12', '1 年'], ['36', '3 年'], ['60', '5 年']], '36');

  function renderETF() {
    $('#etfLegend').innerHTML = '<span class="lg"><i style="background:' + CK.accent + '"></i>核心池总份额（亿份）</span><span class="lg"><i style="background:' + CK.ink3 + '"></i>上证指数（右轴）</span>';
    var start = cutIndex(E.x, +etfRange);
    var dates = E.x.slice(start);
    AtlasChart.line($('#etfChart'), {
      height: 250, pad: { t: 12, r: 46, b: 22, l: 46 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
      series: [
        { name: '核心池总份额', values: E.core.slice(start), color: CK.accent, area: true, areaOpacity: .12, width: 1.7, axis: 'l' },
        { name: '上证指数', values: E.idx.slice(start), color: CK.ink3, width: 1.4, axis: 'r' }
      ],
      yLeft: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
      yRight: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
      tip: function (i) {
        var k = start + i;
        return '<div class="th">' + dates[i] + '</div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.accent + '"></i>核心池总份额</span><b>' + E.core[k] + ' 亿份</b></div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.ink3 + '"></i>上证指数</span><b>' + E.idx[k] + '</b></div>' +
          '<div class="tr"><span class="lbl">' + (E.net[k] >= 0 ? '当周 ETF 估算净申购' : '当周 ETF 估算净赎回') + '</span><b class="' + cls(E.net[k]) + '">' + (E.net[k] > 0 ? '+' : '') + E.net[k] + ' 亿</b></div>';
      }
    });
    AtlasChart.bars($('#etfNetChart'), {
      height: 92, pad: { t: 6, r: 46, b: 6, l: 46 },
      values: E.net.slice(start), labels: dates.map(function (d) { return d.slice(5); }), labelEvery: Math.ceil(dates.length / 6),
      color: function (v) { return v >= 0 ? CK.up : CK.down; },
      yfmt: function (v) { return v; },
      tip: function (i) { var k = start + i; return '<div class="th">' + dates[i] + ' 当周</div><div class="tr"><span class="lbl">' + (E.net[k] >= 0 ? 'ETF 估算净申购' : 'ETF 估算净赎回') + '</span><b>' + (E.net[k] > 0 ? '+' : '') + E.net[k] + ' 亿</b></div>'; }
    });
  }
  segClick('etfRange', function (v) { etfRange = v; renderETF(); });
  renderETF();

  (function etfSide() {
    var re = (M.regime && M.regime.etf) || {};
    var gs = re.groups || [];
    var mx = Math.max.apply(null, gs.map(function (g) { return Math.abs(g.money_yi); }).concat([1]));
    $('#etfGroups').innerHTML = gs.map(function (g) {
      var w = Math.abs(g.money_yi) / mx * 50;
      var pos = g.money_yi >= 0;
      return '<div class="row"><span>' + esc(g.name) + '</span><div class="track"><i style="' + (pos ? 'left:50%;' : 'left:' + (50 - w) + '%;') + 'width:' + w.toFixed(1) + '%;background:' + (pos ? 'var(--up)' : 'var(--down)') + ';opacity:.82"></i></div><span class="v ' + cls(g.money_yi) + '">' + (g.money_yi > 0 ? '+' : '') + g.money_yi.toFixed(1) + '</span></div>';
    }).join('');
    var dirTxt = String(re.streak_dir || '').indexOf('赎回') >= 0 ? 'ETF 估算净赎回' : 'ETF 估算净申购';
    $('#etfStreak').textContent = dirTxt + ' · 连续 ' + (re.streak_days || '—') + ' 天 · 近 5 日 ' + (re.last5_money_yi > 0 ? '+' : '') + (re.last5_money_yi != null ? re.last5_money_yi : '—') + ' 亿';
    $('#etfToday').textContent = '当日 ' + (re.today_money_yi >= 0 ? 'ETF 估算净申购' : 'ETF 估算净赎回') + ' ' + (re.today_money_yi > 0 ? '+' : '') + re.today_money_yi + ' 亿';
    var core = ((M.etf.national || {}).core || []).slice().sort(function (a, b) { return b.money_yi - a.money_yi; });
    $('#etfTop').innerHTML = '<thead><tr><th>核心池 ETF</th><th>份额（亿份）</th><th>ETF 估算净申购 / 净赎回（亿元）</th></tr></thead><tbody>' +
      core.map(function (c) {
        return '<tr><td>' + esc(c.name) + '</td><td>' + c.shares_yi + '</td><td class="' + cls(c.money_yi) + '">' + (c.money_yi > 0 ? '+' : '') + c.money_yi + '</td></tr>';
      }).join('') + '</tbody>';
  })();

  /* =====================================================================
     06 风格估值
     ===================================================================== */
  /* =====================================================================
     06 风格估值 —— 4 条风格线一张图（对数纵轴；旧版 A股·今日 的 4 指数图，套新样式）
     ===================================================================== */
  (function styleChart() {
    var S = M.style;
    var host = $('#styleChart');
    if (!S || !host) return;
    var pal = AtlasChart.palette();
    var colorOf = {};
    S.indices.forEach(function (x, i) { colorOf[x.code] = pal[[0, 1, 3, 4][i] || i]; });
    var RANGES = [['1y', '近 1 年'], ['3y', '近 3 年'], ['5y', '近 5 年'], ['all', '全部历史']];
    var RM = { '1y': 12, '3y': 36, '5y': 60, 'all': 0 };
    var RL = { '1y': '近 1 年', '3y': '近 3 年', '5y': '近 5 年', 'all': '全部' };
    var TICKS = [3, 5, 8, 10, 15, 20, 30, 50, 75, 100, 150, 200, 300, 500, 800, 1200];
    var hidden = {}, range = '5y';

    segHTML('styleRange', RANGES, range);

    function renderLegend() {
      var st = (S.stats[range] || {});
      $('#styleLegend').innerHTML = S.indices.map(function (x) {
        var s = st[x.code] || {};
        var on = !hidden[x.code];
        return '<button type="button" class="lg' + (on ? '' : ' off') + '" data-code="' + x.code + '" aria-pressed="' + (on ? 'true' : 'false') + '">' +
          '<i style="background:' + colorOf[x.code] + '"></i>' + esc(x.short) +
          ' <b>' + (x.last_pe != null ? x.last_pe.toFixed(1) : '—') + '</b> 倍' +
          ' <span style="color:var(--ink-4);font-weight:400">· ' + RL[range] + ' ' + (s.pctl != null ? s.pctl + '%' : '—') + '</span></button>';
      }).join('');
      $$('#styleLegend .lg').forEach(function (b) {
        b.addEventListener('click', function () {
          var c = b.getAttribute('data-code');
          if (hidden[c]) delete hidden[c];
          else {
            if (Object.keys(hidden).length + 1 >= S.indices.length) return Atlas.toast('至少保留一条风格线');
            hidden[c] = 1;
          }
          renderLegend(); renderStyle();
        });
      });
    }

    function renderStyle() {
      var start = cutIndex(S.dates, RM[range]);
      var ds = S.dates.slice(start);
      var vmin = Infinity, vmax = -Infinity;
      var vis = S.indices.filter(function (x) { return !hidden[x.code]; });
      var series = vis.map(function (x) {
        var arr = S.series[x.code].slice(start);
        var vals = arr.map(function (v) {
          if (v == null || !(v > 0)) return null;
          if (v < vmin) vmin = v; if (v > vmax) vmax = v;
          return Math.log10(v);
        });
        return { name: x.short, values: vals, color: colorOf[x.code], width: 1.8, axis: 'l' };
      });
      if (!isFinite(vmin)) { host.innerHTML = '<div class="warn">这个时间范围内没有可画的数据。</div>'; return; }
      var lo = Math.log10(vmin * 0.94), hi = Math.log10(vmax * 1.06);
      var tv = TICKS.filter(function (t) { return t >= vmin * 0.94 && t <= vmax * 1.06; }).map(Math.log10);
      if (tv.length < 2) tv = [lo, hi];
      AtlasChart.line(host, {
        height: 340, pad: { t: 16, r: 14, b: 26, l: 50 },
        x: ds, xLabels: ds.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
        series: series,
        yLeft: {
          min: lo, max: hi, tickValues: tv, ticks: tv.length,
          fmt: function (v) { var x = Math.pow(10, v); return x >= 10 ? x.toFixed(0) : x.toFixed(1); }
        },
        endLabels: true,
        tip: function (i) {
          var d = ds[i];
          var rows = S.indices.map(function (x) {
            var v = S.series[x.code][start + i];
            return '<div class="tr"><span class="lbl" style="' + (hidden[x.code] ? 'opacity:.45' : '') + '"><i class="sw" style="background:' + colorOf[x.code] + '"></i>' + esc(x.short) + '</span><b>' + (v == null ? '—' : v.toFixed(2) + ' 倍') + '</b></div>';
          }).join('');
          return '<div class="th">' + d + '</div>' + rows;
        }
      });
      var st = S.stats[range] || {};
      var n0 = (st[S.indices[0].code] || {}).n;
      var foot = $('#styleFoot');
      if (foot) foot.textContent = RL[range] + ' · 分位 = 窗口内低于当前值的交易日占比' + (n0 ? '（' + n0 + ' 个交易日）' : '');
    }

    segClick('styleRange', function (v) { range = v; renderLegend(); renderStyle(); });
    renderLegend();
    renderStyle();
  })();

  document.addEventListener('atlas:theme', function () { /* charts are re-rendered by app.js refreshAll */ });
})();

