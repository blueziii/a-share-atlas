/* 指数估值研究原型 — 7 个指数月度 PE/PB（atlas.valuation） */
(function () {
  'use strict';
  var $ = Atlas.$, $$ = Atlas.$$, esc = Atlas.esc, F = Atlas.F, cls = Atlas.cls;
  var V = (window.ATLAS_DATA || {}).valuation;
  if (!V) return;
  var CK = AtlasChart.colors();
  var BY = {}; V.indices.forEach(function (d) { BY[d.key] = d; });
  var state = { key: 'hs300', metric: 'pe', win: '5y' };
  var METRICS = {
    pe: { label: 'PE(TTM) · 整体法', short: 'PE(TTM)', unit: '倍' },
    pe_lyr: { label: 'PE(静态) · 整体法', short: 'PE(静态)', unit: '倍' },
    pe_eq: { label: '等权 PE(TTM)', short: '等权PE', unit: '倍' },
    pb: { label: 'PB · 整体法', short: 'PB', unit: '倍' }
  };
  var WIN = { '5y': '5 年', '10y': '10 年', 'all': '全部历史' };

  function curVal(d, m) { var a = d[m]; for (var i = a.length - 1; i >= 0; i--) if (a[i] != null) return a[i]; return null; }
  function fv(v) { return v == null ? '—' : (v >= 100 ? v.toFixed(1) : v.toFixed(2)); }
  function rollPctl(vals, win, min) {
    var out = [];
    for (var i = 0; i < vals.length; i++) {
      if (vals[i] == null) { out.push(null); continue; }
      var seg = [];
      for (var j = Math.max(0, i - win + 1); j <= i; j++) if (vals[j] != null) seg.push(vals[j]);
      if (seg.length < min) { out.push(null); continue; }
      var n = 0; seg.forEach(function (v) { if (v < vals[i]) n++; });
      out.push(+(n / seg.length * 100).toFixed(1));
    }
    return out;
  }
  function grade(p) {
    if (p == null) return { t: '—', c: 'chip' };
    if (p <= 20) return { t: '历史低位', c: 'chip down' };
    if (p <= 40) return { t: '偏低位', c: 'chip down' };
    if (p <= 60) return { t: '中间位置', c: 'chip accent' };
    if (p <= 80) return { t: '偏高位', c: 'chip amber' };
    return { t: '历史高位', c: 'chip up' };
  }

  /* ---------- 左侧指数列表 ---------- */
  function renderList() {
    $('#valList').innerHTML = '<header>INDEX · 7 个指数</header>' + V.indices.map(function (d) {
      var pe = curVal(d, 'pe'), st = d.stats.pe['5y'], pc = st.available ? st.pctl : 0;
      return '<button type="button" class="val-item' + (d.key === state.key ? ' on' : '') + '" data-key="' + d.key + '">' +
        '<b>' + d.name + '</b><span>' + fv(pe) + ' 倍</span>' +
        '<em>PE(TTM) · 5 年分位 ' + (st.available ? pc + '%' : '—') + '</em>' +
        '<div class="pc"><i style="width:' + pc + '%"></i></div></button>';
    }).join('');
    $$('#valList .val-item').forEach(function (b) {
      b.addEventListener('click', function () { state.key = b.getAttribute('data-key'); renderAll(); });
    });
  }

  function winAvail(d, win) {
    if (win === 'all') return true;
    var ny = win === '5y' ? 5 : 10;
    var last = d.dates[d.dates.length - 1].split('-').map(Number);
    var cut = new Date(Date.UTC(last[0] - ny, last[1] - 1, last[2])).toISOString().slice(0, 10);
    return d.dates[0] <= cut;
  }

  /* ---------- 主面板 ---------- */
  function renderMain() {
    var d = BY[state.key], m = METRICS[state.metric];
    var stw = winAvail(d, state.win) ? d.stats[state.metric][state.win] : { available: false };
    var st5 = winAvail(d, '5y') ? d.stats[state.metric]['5y'] : null;
    var st10 = winAvail(d, '10y') ? d.stats[state.metric]['10y'] : null;
    var cur = curVal(d, state.metric);
    var pctl = stw.available ? stw.pctl : null;

    $('#valTitle').textContent = d.name + ' · ' + m.label;
    $('#valSub').textContent = '覆盖 ' + d.coverage.start + ' → ' + d.coverage.end + ' · ' + d.coverage.n + ' 个月度样本 · ' + d.coverage.years + ' 年';
    $('#valLab').textContent = d.name + ' · ' + m.short;
    var g = grade(pctl);
    $('#valChip').textContent = g.t; $('#valChip').className = g.c;
    $('#valBig').textContent = fv(cur);

    if (pctl != null) {
      $('#valSay').innerHTML = '当前 <b>' + m.short + ' ' + fv(cur) + ' 倍</b>，处于近 <b>' + WIN[state.win] + ' ' + pctl + '%</b> 分位 — 比过去 ' + WIN[state.win] + ' 里 <b>' + pctl + '%</b> 的月份贵、' + (100 - pctl).toFixed(1) + '% 的月份便宜。' +
        '<br><span class="muted">同期区间 ' + fv(stw.min) + ' – ' + fv(stw.max) + '（最低 ' + stw.min_date + ' / 最高 ' + stw.max_date + '）。</span>';
      $('#rulerMark').style.left = pctl + '%';
    } else {
      $('#valSay').innerHTML = '<span class="muted">该指数只有 ' + d.coverage.years + ' 年数据，不足 ' + WIN[state.win] + ' —— 不计算、不硬编分位。</span>';
      $('#rulerMark').style.left = '50%';
    }

    // 5年 vs 10年
    $('#winCompare').innerHTML = [['5y', st5], ['10y', st10]].map(function (pair) {
      var k = pair[0], s = pair[1], lab = k === '5y' ? '近 5 年' : '近 10 年';
      if (!s || !s.available) {
        return '<div class="win"><h4>' + lab + ' <span>' + m.short + '</span></h4><div class="row"><b>—</b><span>历史不足</span></div><div class="hint">' + d.name + ' 仅 ' + d.coverage.years + ' 年数据，无法计算 ' + lab + ' 分位</div></div>';
      }
      return '<div class="win"><h4>' + lab + ' <span>' + m.short + '</span></h4>' +
        '<div class="row"><b>' + fv(s.cur) + '</b><span>分位 ' + s.pctl + '%</span></div>' +
        '<div class="bar"><i style="width:' + s.pctl + '%"></i></div>' +
        '<div class="hint">20/50/80 分位 ' + fv(s.p20) + ' / ' + fv(s.p50) + ' / ' + fv(s.p80) + ' · ' + s.n + ' 个月</div></div>';
    }).join('');

    // 主图
    var winYears = { '5y': 5, '10y': 10, 'all': 0 }[state.win];
    var start = 0;
    if (winYears) {
      var last = d.dates[d.dates.length - 1].split('-').map(Number);
      var cut = new Date(Date.UTC(last[0] - winYears, last[1] - 1, last[2])).toISOString().slice(0, 10);
      for (var i = 0; i < d.dates.length; i++) if (d.dates[i] >= cut) { start = i; break; }
    }
    var dates = d.dates.slice(start);
    var vals = d[state.metric].slice(start);
    var closes = d.close.slice(start);
    var pctSeries = rollPctl(d[state.metric], 60, 24).slice(start);

    var hb = [], hl = [];
    if (stw && stw.available) {
      hb.push({ lo: stw.p20, hi: stw.p80, color: CK.accent, opacity: .07, label: '20–80 分位区间' });
      hl.push({ value: stw.p50, label: '中位 ' + fv(stw.p50), color: CK.ink3, dash: '3 4' });
    }
    AtlasChart.line($('#valChart'), {
      height: 310, pad: { t: 18, r: 18, b: 26, l: 46 },
      x: dates, xLabels: dates.map(function (x) { return x.slice(0, 7); }), xTicks: 6,
      series: [{ name: m.short, values: vals, color: CK.accent, width: 1.8 }],
      yLeft: { fmt: function (v) { return v.toFixed(1); }, ticks: 4 },
      hbands: hb, hlines: hl,
      tip: function (i) {
        var idx = start + i;
        return '<div class="th">' + dates[i] + '</div>' +
          '<div class="tr"><span class="lbl"><i class="sw" style="background:' + CK.accent + '"></i>' + m.short + '</span><b>' + fv(vals[i]) + ' 倍</b></div>' +
          '<div class="tr"><span class="lbl">滚动 5 年分位</span><b>' + (pctSeries[i] == null ? '—' : pctSeries[i] + '%') + '</b></div>' +
          '<div class="tr"><span class="lbl">指数收盘</span><b>' + (closes[i] == null ? '—' : closes[i].toFixed(1)) + '</b></div>';
      }
    });
    AtlasChart.line($('#valPriceChart'), {
      height: 150, pad: { t: 8, r: 18, b: 20, l: 46 },
      x: dates, xLabels: dates.map(function (x) { return x.slice(0, 7); }), xTicks: 6,
      series: [{ name: '指数收盘', values: closes, color: CK.ink3, width: 1.4, area: true, areaOpacity: .07 }],
      yLeft: { fmt: function (v) { return v.toFixed(0); }, ticks: 3 },
      tip: function (i) { return '<div class="th">' + dates[i] + '</div><div class="tr"><span class="lbl">指数收盘</span><b>' + (closes[i] == null ? '—' : closes[i].toFixed(1)) + '</b></div>'; }
    });
  }

  /* ---------- 横向比较 ---------- */
  function renderCross() {
    var rows = V.indices.map(function (d) {
      var pe = curVal(d, 'pe');
      var s5 = winAvail(d, '5y') ? d.stats.pe['5y'] : null, s10 = winAvail(d, '10y') ? d.stats.pe['10y'] : null;
      var p5 = (s5 && s5.available) ? s5.pctl : null, p10 = (s10 && s10.available) ? s10.pctl : null;
      var dots = '';
      if (p10 != null) dots += '<span class="d10" style="left:' + p10 + '%" title="10年分位"></span>';
      if (p5 != null) dots += '<span class="d5" style="left:' + p5 + '%" title="5年分位"></span>';
      return '<div class="cross-row' + (d.key === state.key ? ' on' : '') + '" data-key="' + d.key + '" role="button" tabindex="0">' +
        '<span class="nm">' + d.name + '</span>' +
        '<div class="track"><em style="left:50%"></em>' + dots + '</div>' +
        '<span class="v"><b>' + fv(pe) + ' 倍</b><br>5y ' + (p5 == null ? '—' : p5 + '%') + ' · 10y ' + (p10 == null ? '—' : p10 + '%') + '</span></div>';
    }).join('');
    $('#crossRows').innerHTML = rows;
    $$('#crossRows .cross-row').forEach(function (r) {
      function go() { state.key = r.getAttribute('data-key'); renderAll(); window.scrollTo({ top: $('.val-layout').offsetTop - 10, behavior: 'smooth' }); }
      r.addEventListener('click', go);
      r.addEventListener('keydown', function (e) { if (e.key === 'Enter') go(); });
    });
  }

  /* ---------- 覆盖表 ---------- */
  function renderCoverage() {
    var head = '<thead><tr><th>指数</th><th>起始</th><th>月数</th><th>年数</th><th>PE 5年分位</th><th>PE 10年分位</th><th>启动日</th></tr></thead>';
    $('#covTable').innerHTML = head + '<tbody>' + V.indices.map(function (d) {
      var s5 = winAvail(d, '5y') ? d.stats.pe['5y'] : null, s10 = winAvail(d, '10y') ? d.stats.pe['10y'] : null;
      return '<tr data-key="' + d.key + '" style="cursor:pointer"><td>' + d.name + ' <span class="muted">' + d.code + '</span></td><td>' + d.coverage.start.slice(0, 7) + '</td><td>' + d.coverage.n + '</td><td>' + d.coverage.years + '</td>' +
        '<td>' + (s5 && s5.available ? s5.pctl + '%' : '—') + '</td>' +
        '<td class="' + (s10 && s10.available ? '' : 'no') + '">' + ((s10 && s10.available) ? s10.pctl + '%' : '—（不足）') + '</td>' +
        '<td>' + d.dates[0].slice(0, 7) + '</td></tr>';
    }).join('') + '</tbody>';
    $$('#covTable tr[data-key]').forEach(function (tr) {
      tr.addEventListener('click', function () { state.key = tr.getAttribute('data-key'); renderAll(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
    });
  }

  /* ---------- 交互 ---------- */
  function segBind(id, key) {
    $$('#' + id + ' button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('#' + id + ' button').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); state[key] = b.getAttribute('data-v'); renderAll();
      });
    });
  }
  segBind('valMetric', 'metric');
  segBind('valWin', 'win');

  function renderAll() { renderList(); renderMain(); renderCross(); }
  renderCoverage();
  renderAll();
})();

