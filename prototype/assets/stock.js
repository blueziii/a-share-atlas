/* 个股详情原型 — 贵州茅台 sh600519（atlas.stock 真实快照） */
(function () {
  'use strict';
  var $ = Atlas.$, $$ = Atlas.$$, esc = Atlas.esc, F = Atlas.F, cls = Atlas.cls;
  var S = (window.ATLAS_DATA || {}).stock;
  if (!S) return;
  var CK = AtlasChart.colors(), PAL = AtlasChart.palette();
  var D = S.kline.dates, N = D.length;
  var C = S.kline.c, O = S.kline.o, H = S.kline.h, L = S.kline.l, V = S.kline.v;
  var IND = S.indicators, ST = S.stats;

  function cutIndex(dates, months) {
    if (!months) return 0;
    var last = dates[dates.length - 1].split('-').map(Number);
    var cut = new Date(Date.UTC(last[0], last[1] - 1 - months, last[2])).toISOString().slice(0, 10);
    for (var i = 0; i < dates.length; i++) if (dates[i] >= cut) return i;
    return 0;
  }
  function segHTML(id, items, active) {
    var box = $('#' + id); if (!box) return;
    box.innerHTML = items.map(function (it) { return '<button type="button" data-v="' + it[0] + '" class="' + (it[0] === active ? 'on' : '') + '">' + it[1] + '</button>'; }).join('');
  }
  function segClick(id, fn) {
    $$('#' + id + ' button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('#' + id + ' button').forEach(function (x) { x.classList.remove('on'); });
        b.classList.add('on'); fn(b.getAttribute('data-v'));
      });
    });
  }
  function setSeg(id, v) { $$('#' + id + ' button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-v') === v); }); }
  function volumeTxt(v) { if (v == null) return '—'; var a = v / 1e4; return a >= 100 ? a.toFixed(0) + ' 万股' : a.toFixed(1) + ' 万股'; }

  /* ---------- header ---------- */
  $('#crumbName').textContent = S.meta.name;
  $('#quotePrice').textContent = F.num(ST.price, 2);
  $('#quotePrice').className = 'price ' + cls(ST.chg_pct);
  var chgAmt = ST.price - ST.prev;
  $('#quoteChg').innerHTML = '<span class="' + cls(ST.chg_pct) + '">' + (chgAmt > 0 ? '+' : '') + chgAmt.toFixed(2) + ' · ' + F.pct(ST.chg_pct, 2) + '</span>';
  $('#quoteWhen').textContent = ST.date + ' 收盘 · 前复权';
  var pills = [
    ['年初至今', F.pct(ST.ytd, 2), ST.ytd],
    ['近 1 年', F.pct(ST.ret252, 2), ST.ret252],
    ['20 日波动', ST.vol20_pct + '%', null],
    ['1 年最大回撤', ST.mdd1y_pct + '%', ST.mdd1y_pct],
    ['量比', ST.vol_ratio, null]
  ];
  $('#headPills').innerHTML = pills.map(function (p) {
    return '<span class="pill">' + p[0] + ' <b class="' + (p[2] != null ? cls(p[2]) : '') + '">' + p[1] + '</b></span>';
  }).join('');

  (function range52() {
    var r = S.range52;
    $('#r52').style.marginTop = '24px';
    $('#r52Fill').style.width = r.pos + '%';
    $('#r52Pin').style.left = r.pos + '%';
    $('#r52Lo').innerHTML = '<span>52 周低</span><b>' + F.num(r.low, 2) + '</b><span>' + r.low_date.slice(5) + '</span>';
    $('#r52Hi').innerHTML = '<span>52 周高</span><b>' + F.num(r.high, 2) + '</b><span>' + r.high_date.slice(5) + '</span>';
    $('#r52Meta').textContent = '现价距高点 ' + F.pct(r.from_high, 1) + ' · 位于 ' + r.pos + '% 分位';
  })();

  /* ---------- 01 kline ---------- */
  var kRange = '12', kSub = 'macd', maOn = { ma5: 1, ma10: 1, ma20: 1, ma60: 1 };
  segHTML('klineRange', [['3', '3 月'], ['6', '6 月'], ['12', '1 年'], ['36', '3 年'], ['0', '全部']], '12');

  function renderMaLegend() {
    var items = [['ma5', 'MA5', cssv('--mark-4')], ['ma10', 'MA10', cssv('--mark-1')], ['ma20', 'MA20', cssv('--mark-5')], ['ma60', 'MA60', cssv('--mark-6')]];
    $('#maLegend').innerHTML = items.map(function (it) {
      return '<button type="button" class="lg' + (maOn[it[0]] ? '' : ' off') + '" data-k="' + it[0] + '"><i style="background:' + it[2] + '"></i>' + it[1] + '</button>';
    }).join('');
    $$('#maLegend .lg').forEach(function (b) {
      b.addEventListener('click', function () { var k = b.getAttribute('data-k'); maOn[k] = maOn[k] ? 0 : 1; renderMaLegend(); renderKline(); });
    });
  }
  function cssv(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }

  function ohlcHTML(i) {
    if (i == null) i = N - 1;
    var prev = i > 0 ? C[i - 1] : null;
    var chg = prev ? (C[i] / prev - 1) * 100 : null;
    var amps = (H[i] - L[i]) / (prev || L[i]) * 100;
    return '<span class="mono">' + D[i] + '</span>' +
      '<span>开<b>' + F.num(O[i], 2) + '</b></span>' +
      '<span>高<b>' + F.num(H[i], 2) + '</b></span>' +
      '<span>低<b>' + F.num(L[i], 2) + '</b></span>' +
      '<span>收<b class="' + cls(chg) + '">' + F.num(C[i], 2) + '</b></span>' +
      '<span>涨跌<b class="' + cls(chg) + '">' + F.pct(chg, 2) + '</b></span>' +
      '<span>振幅<b>' + amps.toFixed(1) + '%</b></span>' +
      '<span>量<b>' + volumeTxt(V[i]) + '</b></span>';
  }

  function renderKline() {
    var start = cutIndex(D, +kRange);
    var sl = function (a) { return a.slice(start); };
    AtlasChart.kline($('#klineChart'), {
      height: 600, dates: sl(D), o: sl(O), h: sl(H), l: sl(L), c: sl(C), v: sl(V),
      ma: { ma5: sl(IND.ma5), ma10: sl(IND.ma10), ma20: sl(IND.ma20), ma60: sl(IND.ma60) },
      maOn: maOn, sub: kSub,
      ind: {
        macd: { dif: sl(IND.macd.dif), dea: sl(IND.macd.dea), hist: sl(IND.macd.hist) },
        rsi14: sl(IND.rsi14),
        kdj: { k: sl(IND.kdj.k), d: sl(IND.kdj.d), j: sl(IND.kdj.j) }
      },
      fmtPx: function (v) { return v.toFixed(2); },
      onHover: function (i) { $('#ohlcRow').innerHTML = ohlcHTML(i == null ? null : start + i); },
      tip: function (i) {
        var k = start + i, prev = k > 0 ? C[k - 1] : null, chg = prev ? (C[k] / prev - 1) * 100 : null;
        return '<div class="th">' + D[k] + '</div>' +
          '<div class="tr"><span class="lbl">开 / 高 / 低 / 收</span><b>' + F.num(O[k], 2) + ' / ' + F.num(H[k], 2) + ' / ' + F.num(L[k], 2) + ' / ' + F.num(C[k], 2) + '</b></div>' +
          '<div class="tr"><span class="lbl">涨跌</span><b class="' + cls(chg) + '">' + F.pct(chg, 2) + '</b></div>' +
          '<div class="tr"><span class="lbl">成交量</span><b>' + volumeTxt(V[k]) + '</b></div>' +
          '<div class="tr"><span class="lbl">MA5 / MA20</span><b>' + F.num(IND.ma5[k], 2) + ' / ' + F.num(IND.ma20[k], 2) + '</b></div>';
      }
    });
  }
  segClick('klineRange', function (v) { kRange = v; renderKline(); });
  segClick('klineSub', function (v) { kSub = v; renderKline(); });
  renderMaLegend();
  renderKline();
  $('#ohlcRow').innerHTML = ohlcHTML(null);

  (function statsStrip() {
    var items = [
      ['52 周最高', F.num(ST.high52, 2), S.range52.high_date.slice(5), null],
      ['52 周最低', F.num(ST.low52, 2), S.range52.low_date.slice(5), null],
      ['20 日年化波动', ST.vol20_pct + '%', '', null],
      ['60 日年化波动', ST.vol60_pct + '%', '', null],
      ['1 年最大回撤', ST.mdd1y_pct + '%', ST.mdd1y_peak.slice(5) + '→' + ST.mdd1y_trough.slice(5), ST.mdd1y_pct],
      ['量比（20日）', ST.vol_ratio, '', null]
    ];
    $('#statsStrip').innerHTML = items.map(function (it) {
      return '<div><span>' + it[0] + '</span><b class="' + (it[3] != null ? cls(it[3]) : '') + '">' + it[1] + '</b><small>' + it[2] + '</small></div>';
    }).join('');
  })();

  /* ---------- 02 relative ---------- */
  var relRange = '12', relOn = { stock: 1, hs: 1, ind: 1, mkt: 1 };
  segHTML('relRange', [['12', '近 1 年'], ['24', '近 2 年'], ['36', '近 3 年']], '12');
  var RELNAME = { stock: '贵州茅台', hs: '沪深300', ind: '食品饮料（申万）', mkt: '等权全市场' };
  function relColor(k) { return { stock: CK.accent, hs: cssv('--mark-4'), ind: cssv('--mark-3'), mkt: CK.ink3 }[k]; }

  function renderRel() {
    var start = cutIndex(D, +relRange);
    while (start < N - 30 && (S.bench.hs300[start] == null || S.bench.industry[start] == null || S.bench.market[start] == null || C[start] == null)) start++;
    var dates = D.slice(start);
    var raw = { stock: C, hs: S.bench.hs300, ind: S.bench.industry, mkt: S.bench.market };
    var series = [];
    Object.keys(relOn).forEach(function (k) {
      if (!relOn[k]) return;
      var base = raw[k][start];
      series.push({ name: RELNAME[k], values: dates.map(function (_, i) { var v = raw[k][start + i]; return (v == null || !base) ? null : +(v / base * 100).toFixed(2); }), color: relColor(k), width: k === 'stock' ? 2.2 : 1.5 });
    });
    AtlasChart.line($('#relChart'), {
      height: 300, pad: { t: 14, r: 14, b: 26, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 6,
      series: series,
      yLeft: { fmt: function (v) { return v.toFixed(0); }, ticks: 4 },
      hlines: [{ value: 100, label: '起点 100', color: CK.ink4, dash: '3 4' }],
      endLabels: true,
      tip: function (i) {
        var rows = series.map(function (s) { return { n: s.name, c: s.color, v: s.values[i] }; }).filter(function (r) { return r.v != null; }).sort(function (a, b) { return b.v - a.v; });
        return '<div class="th">' + dates[i] + '</div>' + rows.map(function (r) {
          return '<div class="tr"><span class="lbl"><i class="sw" style="background:' + r.c + '"></i>' + r.n + '</span><span><b>' + r.v.toFixed(1) + '</b> <span style="opacity:.7">' + F.pct(r.v - 100, 1) + '</span></span></div>';
        }).join('');
      }
    });
  }
  function renderRelLegend() {
    $('#relLegend').innerHTML = Object.keys(relOn).map(function (k) {
      return '<button type="button" class="lg' + (relOn[k] ? '' : ' off') + '" data-k="' + k + '"><i style="background:' + relColor(k) + '"></i>' + RELNAME[k] + '</button>';
    }).join('');
    $$('#relLegend .lg').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.getAttribute('data-k');
        if (relOn[k] && Object.keys(relOn).filter(function (x) { return relOn[x]; }).length <= 1) return Atlas.toast('至少保留一条');
        relOn[k] = relOn[k] ? 0 : 1; renderRelLegend(); renderRel();
      });
    });
  }
  segClick('relRange', function (v) { relRange = v; renderRel(); });
  renderRelLegend(); renderRel();

  (function perfList() {
    var ps = S.periods;
    var mx = 1;
    ps.forEach(function (p) { [p.stock, p.market].forEach(function (v) { if (v != null) mx = Math.max(mx, Math.abs(v)); }); });
    $('#perfList').innerHTML = ps.map(function (p) {
      function bar(v, cl) {
        if (v == null) return '';
        var w = Math.abs(v) / mx * 50;
        return '<i class="' + cl + '" style="' + (v >= 0 ? 'left:50%;' : 'left:' + (50 - w) + '%;') + 'width:' + Math.max(.6, w).toFixed(1) + '%"></i>';
      }
      var small = '大盘 ' + (p.market == null ? '—' : F.pct(p.market, 2)) + ' · 超额 ' + (p.rel == null ? '—' : (p.rel > 0 ? '+' : '') + p.rel.toFixed(1) + 'pp');
      return '<div class="perf-row"><span class="pl">' + p.label + '</span>' +
        '<div class="ptrack">' + bar(p.stock, 'ps') + bar(p.market, 'pm') + '</div>' +
        '<span class="pv"><b class="' + cls(p.stock) + '">' + F.pct(p.stock, 2) + '</b><small>' + small + '</small></span></div>';
    }).join('');
  })();

  /* ---------- 03 risk ---------- */
  var riskRange = '12';
  segHTML('riskRange', [['12', '1 年'], ['36', '3 年'], ['0', '全部']], '12');
  function renderRisk() {
    var start = cutIndex(D, +riskRange);
    var dates = D.slice(start);
    var cc = C.slice(start), run = -Infinity, dd = [];
    for (var i = 0; i < cc.length; i++) { if (cc[i] > run) run = cc[i]; dd.push(cc[i] == null ? null : +((cc[i] / run - 1) * 100).toFixed(2)); }
    var mdd = Math.min.apply(null, dd.concat([0]));
    $('#ddMeta').textContent = '区间最大回撤 ' + mdd.toFixed(1) + '%';
    AtlasChart.line($('#ddChart'), {
      height: 252, pad: { t: 14, r: 14, b: 24, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 5,
      series: [{ name: '回撤', values: dd, color: CK.down, area: true, areaOpacity: .16, width: 1.4 }],
      yLeft: { max: 0, fmt: function (v) { return v.toFixed(0) + '%'; }, ticks: 4 },
      tip: function (i) {
        var k = start + i;
        return '<div class="th">' + dates[i] + '</div><div class="tr"><span class="lbl">距区间高点回撤</span><b>' + dd[i] + '%</b></div><div class="tr"><span class="lbl">收盘</span><b>' + F.num(C[k], 2) + '</b></div>';
      }
    });
    AtlasChart.line($('#volChart'), {
      height: 252, pad: { t: 14, r: 14, b: 24, l: 44 },
      x: dates, xLabels: dates.map(function (d) { return d.slice(0, 7); }), xTicks: 5,
      series: [{ name: '20日年化波动率', values: IND.vol20.slice(start), color: CK.accent, area: true, areaOpacity: .1, width: 1.5 }],
      yLeft: { min: 0, fmt: function (v) { return v.toFixed(0) + '%'; }, ticks: 4 },
      tip: function (i) { var k = start + i; return '<div class="th">' + dates[i] + '</div><div class="tr"><span class="lbl">20 日年化波动率</span><b>' + (IND.vol20[k] == null ? '—' : IND.vol20[k] + '%') + '</b></div>'; }
    });
  }
  segClick('riskRange', function (v) { riskRange = v; renderRisk(); });
  renderRisk();
  $('#volMeta').textContent = '最新 20 日 ' + ST.vol20_pct + '% · 60 日 ' + ST.vol60_pct + '%';

  /* ---------- 04 tech tiles ---------- */
  (function tech() {
    $('#techGrid').style.gridTemplateColumns = 'repeat(3,minmax(0,1fr))';
    var macd = ST.macd, kdj = ST.kdj;
    var tiles = [
      { k: 'macd', name: 'MACD (12,26,9)', big: (macd.hist > 0 ? '+' : '') + macd.hist.toFixed(2), unit: '柱', desc: 'DIF ' + macd.dif.toFixed(2) + ' · DEA ' + macd.dea.toFixed(2), spark: IND.macd.hist.slice(-120), color: cssv('--mark-1'), extra: '柱由负转正 → 短期动量转强' },
      { k: 'rsi', name: 'RSI (14)', big: ST.rsi14.toFixed(1), unit: '', desc: '70 以上超买 · 30 以下超卖', spark: IND.rsi14.slice(-120), color: cssv('--mark-5'), extra: '当前 ' + ST.rsi14 + '，接近 70' },
      { k: 'kdj', name: 'KDJ (9,3,3)', big: kdj.k.toFixed(1), unit: 'K', desc: 'D ' + kdj.d.toFixed(1) + ' · J ' + kdj.j.toFixed(1), spark: IND.kdj.k.slice(-120), color: cssv('--mark-6'), extra: 'K > D，处于高位区' }
    ];
    $('#techGrid').innerHTML = tiles.map(function (t) {
      return '<div class="sty" role="button" tabindex="0" data-sub="' + t.k + '" style="cursor:pointer">' +
        '<h4>' + t.name + '<span>点击看副图</span></h4>' +
        '<div class="pe"><b>' + t.big + '</b><small>' + t.unit + '</small></div>' +
        '<div class="spark" id="tsp-' + t.k + '"></div>' +
        '<div class="meta"><span>' + t.desc + '</span></div>' +
        '<div class="meta" style="color:var(--ink-3)">' + t.extra + '</div></div>';
    }).join('');
    tiles.forEach(function (t) { AtlasChart.spark($('#tsp-' + t.k), t.spark, { color: t.color, height: 40, area: true }); });
    $$('#techGrid .sty').forEach(function (el) {
      function go() { kSub = el.getAttribute('data-sub'); setSeg('klineSub', kSub); renderKline(); $('#sec-kline').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      el.addEventListener('click', go);
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  })();

  /* ---------- 05 industry ---------- */
  (function industry() {
    var it = S.industry, items = it.items || [];
    $('#indSub').textContent = '申万一级 · ' + (it.sw1 || '—') + ' / ' + (it.sw2 || '—') + ' · ' + (items[0] ? items[0].n + ' 只' : '—') + ' · 纯价格口径';
    $('#indGrid').innerHTML = items.map(function (x) {
      var win = x.window === 20 ? '近 20 日' : '近 60 日';
      var ahead = x.pct;
      return '<div class="ind-row"><span class="w">' + win + '</span>' +
        '<div class="tr"><i style="width:' + ahead + '%"></i><b style="left:' + ahead + '%"></b></div>' +
        '<div class="tx">在 <b>' + x.n + '</b> 只中排第 <b>' + x.rank + '</b> · 跑赢 <b>' + ahead + '%</b> 的同行<br><em>个股</em> <b class="' + (x.ret_pct >= 0 ? 'up' : 'down') + '">' + F.pct(x.ret_pct, 1) + '</b> · <em>行业均值</em> <b class="' + (x.ind_avg_pct >= 0 ? 'up' : 'down') + '">' + F.pct(x.ind_avg_pct, 1) + '</b></div></div>';
    }).join('');
  })();

  /* ---------- 06 similar ---------- */
  (function sim() {
    var A = S.analog, ms = (A.matches || []).slice(0, 3);
    $('#simMeta').textContent = '最近 ' + (A.L || 20) + ' 个交易日 · 看未来 ' + (A.H || 20) + ' 个交易日 · 候选 ' + (A.n_cand || 0).toLocaleString() + ' 段 → 保留 ' + A.n_kept + ' 段';
    var bp = (S.trend.band.points || []).slice(-1)[0];
    if (bp) {
      var lo = (bp.lo / S.trend.band.price - 1) * 100, hi = (bp.hi / S.trend.band.price - 1) * 100;
      $('#simBand').textContent = '80% 区间 ' + (lo > 0 ? '+' : '') + lo.toFixed(1) + '% ~ +' + hi.toFixed(1) + '%';
    }
    $('#simGrid').innerHTML = ms.map(function (m) {
      return '<div class="sim-card">' +
        '<h4>' + esc(m.name) + '<small>' + esc(String(m.code || '').replace(/^us/i, '')) + '</small></h4>' +
        '<div class="meta" style="font-family:var(--num);font-size:10.5px;color:var(--ink-4)">' + m.start + ' → ' + m.end + '</div>' +
        '<div class="spark" id="sim-' + m.t + '-' + m.t_start + '"></div>' +
        '<div class="f"><span>之后 ' + (A.H || 20) + ' 日</span><b class="' + cls(m.fwd_ret_pct) + '">' + F.pct(m.fwd_ret_pct, 1) + '</b></div>' +
        '<div class="f"><span>期间最大涨 / 最大跌</span><span>' + F.pct(m.fwd_peak_pct, 1) + ' / ' + m.fwd_mdd_pct + '%</span></div>' +
        '<div class="f"><span>相似度</span><span>' + (m.score * 100).toFixed(0) + '%</span></div></div>';
    }).join('');
    ms.forEach(function (m) {
      var el = document.getElementById('sim-' + m.t + '-' + m.t_start);
      if (el) AtlasChart.spark(el, m.fwd_path, { color: m.fwd_ret_pct >= 0 ? CK.up : CK.down, height: 54, area: true });
    });
  })();

  /* ---------- 07 fund tabs ---------- */
  (function fund() {
    $$('#fundTabs button').forEach(function (b) {
      b.addEventListener('click', function () {
        $$('#fundTabs button').forEach(function (x) { x.classList.remove('on'); x.setAttribute('aria-selected', 'false'); });
        b.classList.add('on'); b.setAttribute('aria-selected', 'true');
        $$('.tabpane').forEach(function (p) { p.classList.remove('on'); });
        $('#pane' + (b.getAttribute('data-tab') === 'fin' ? 'Fin' : 'Ann')).classList.add('on');
      });
    });
    var ann = S.finance.annual.slice().reverse(); // 旧→新
    var years = ann.map(function (a) { return a.d.slice(0, 4); });
    var rev = ann.map(function (a) { return +(a.rev / 1e8).toFixed(1); });
    var np = ann.map(function (a) { return +(a.np / 1e8).toFixed(1); });
    AtlasChart.bars($('#revChart'), {
      height: 190, pad: { t: 22, r: 8, b: 24, l: 38 }, values: rev, labels: years, labelEvery: 1, showValues: true,
      color: function () { return CK.accent; }, yfmt: function (v) { return v; }, vfmt: function (v) { return v.toFixed(0); },
      tip: function (i) { return '<div class="th">' + years[i] + ' 年报</div><div class="tr"><span class="lbl">营业收入</span><b>' + rev[i] + ' 亿</b></div><div class="tr"><span class="lbl">同比</span><b>' + F.pct(ann[i].rev_yoy, 1) + '</b></div>'; }
    });
    AtlasChart.bars($('#npChart'), {
      height: 190, pad: { t: 22, r: 8, b: 24, l: 38 }, values: np, labels: years, labelEvery: 1, showValues: true,
      color: function () { return cssv('--mark-5'); }, yfmt: function (v) { return v; }, vfmt: function (v) { return v.toFixed(0); },
      tip: function (i) { return '<div class="th">' + years[i] + ' 年报</div><div class="tr"><span class="lbl">归母净利润</span><b>' + np[i] + ' 亿</b></div><div class="tr"><span class="lbl">同比</span><b>' + F.pct(ann[i].np_yoy, 1) + '</b></div>'; }
    });
    var a0 = S.finance.annual[0];
    var ms = [
      ['ROE（加权）', a0.roe.toFixed(2) + '%'], ['毛利率', a0.gross.toFixed(1) + '%'], ['净利率', a0.net_margin.toFixed(1) + '%'],
      ['资产负债率', a0.debt_ratio.toFixed(1) + '%'], ['营收同比', F.pct(a0.rev_yoy, 1)], ['归母净利同比', F.pct(a0.np_yoy, 1)]
    ];
    $('#finMetrics').innerHTML = ms.map(function (m) { return '<div><span>' + m[0] + '</span><b>' + m[1] + '</b><small>' + a0.d.slice(0, 4) + ' 年报</small></div>'; }).join('');

    var anns = S.announce.items || [];
    $('#annList').innerHTML = anns.map(function (a) {
      return '<li><time>' + (a.published_date || '') + '</time><span class="cat">' + esc(a.category_cn || '公告') + '</span><a href="' + esc(a.page_url || a.url || '#') + '" target="_blank" rel="noopener">' + esc(a.title) + '</a>' + (a.tier === 'major' ? '<span class="chip accent" style="margin-left:auto">重要</span>' : '') + '</li>';
    }).join('');
  })();
})();
