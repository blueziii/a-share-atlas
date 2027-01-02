/* ==========================================================================
   Step 3 · 个股交易台（正式版）
   数据来自 /stock/api/* 与 /compare/api/* 真实接口；页面只把接口数据整理成
   AtlasChart.mount(spec)，不写坐标轴、不自己造图表控件。
   时间切换 / 悬停 / 缩放 / 图例 / 缺失 / 主题重绘统一由 atlas-charts.js 提供。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI, F = global.Atlas.F;
  function $(s, r) { return (r || document).querySelector(s); }
  function esc(s) { return UI.esc(s); }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function num(v, d) { return F.num(v, d === undefined ? 2 : d); }
  function pct(v, d) { return F.pct(v, d === undefined ? 2 : d); }
  function cls(v) { return v > 0 ? 'up' : v < 0 ? 'down' : ''; }
  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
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
  var API = global.ATLAS_STOCK_API || '/stock/api';
  var CMP = '/compare/api';
  var CODE = (global.Atlas.qs('code') || 'sh600519').toLowerCase();
  var S = null, klineInst = null, relInst = null;

  // 「完整形态对比」带当前标的深链（形态页从 ?code= 读取）
  var simLink = $('#simFullLink');
  if (simLink) simLink.href = '/research/patterns?code=' + encodeURIComponent(CODE);

  /* ---------------- 页头 ---------------- */
  function header(S0, Q) {
    var st = S0.stats || {}, ind = S0.industry || {};
    var q = (Q && Q.quotes && Q.quotes[0]) || {};
    var name = S0.name || q.name || CODE;
    $('#stkName').innerHTML = esc(name) + ' <em>' + esc(CODE) + '</em>';
    document.title = name + ' · 个股交易台 · A股图鉴 Atlas';
    var sw1 = ind.sw1 || q.industry || '—', sw2 = ind.sw2 || q.sw2 || '';
    $('#stkLede').textContent = '前复权日线的价格、量能与相对强弱，配上风险、技术面、同行位置和财务公告 — 全部来自真实数据接口，不做预测。';
    $('#stkAsOf').textContent = S0.last_date || st.date || '—';
    $('#stkFirst').textContent = S0.dates && S0.dates[0] || st.first_date || '—';
    $('#stkDays').textContent = S0.T || (S0.dates || []).length || '—';
    $('#stkIndustry').textContent = sw1 + (sw2 ? ' / ' + sw2 : '');
    $('#stkCode').textContent = CODE;
    var chip = $('#asofChip'); if (chip) chip.textContent = (S0.last_date || '—') + ' 收盘';
    var rail = $('#railStatus'); if (rail) rail.textContent = name + ' · ' + CODE;

    // 涨跌额与显示价同源：stats 齐全用 stats，否则整套用 quotes，避免混口径
    var useStats = finite(st.price) && finite(st.prev);
    var price = useStats ? st.price : q.price, chg = useStats ? st.chg_pct : q.chg_pct;
    var prev = useStats ? st.prev : q.prev;
    var delta = finite(price) && finite(prev) ? price - prev : null;
    $('#quoteRow').innerHTML = '<span class="price">' + num(price) + '</span>' +
      '<span class="chip ' + cls(chg) + '">' + (chg > 0 ? '+' : '') + num(chg) + '%（' +
      num(delta) + '）</span>' +
      '<span class="chip">前收 <b>' + num(prev) + '</b></span>' +
      '<span class="chip accent" data-gloss="口径">申万一级 · ' + esc(sw1) + '</span>';

    var pills = [['年初至今', st.ytd, '%'], ['近 1 年', st.ret252, '%'],
                 ['20 日波动', st.vol20_pct, '%'], ['1 年最大回撤', st.mdd1y_pct, '%'],
                 ['量比', st.vol_ratio, '×']];
    $('#headPills').innerHTML = pills.map(function (p) {
      return '<span class="chip ' + cls(p[1]) + '">' + esc(p[0]) + ' <b>' +
        (finite(p[1]) ? (p[1] > 0 && p[2] === '%' ? '+' : '') + num(p[1]) + p[2] : '—') + '</b></span>';
    }).join('');

    var lo = st.low52, hi = st.high52, pos = st.range_pos;
    if (finite(lo) && finite(hi) && hi > lo) {
      var f = Math.max(0, Math.min(100, finite(pos) ? pos : (price - lo) / (hi - lo) * 100));
      $('#r52Meta').textContent = '现价位于区间 ' + num(f, 1) + '% 处 · 距高点 ' + num(st.dist_high, 1) + '% · 距低点 ' +
        (finite(st.dist_low) ? '+' + num(st.dist_low, 1) + '%' : '—');
      $('#r52Fill').style.width = '100%';
      $('#r52Pin').style.left = f + '%';
      $('#r52Pin').querySelector('b').textContent = num(price);
      $('#r52Lo').innerHTML = '<b>' + num(lo) + '</b><span>52 周低</span>';
      $('#r52Hi').innerHTML = '<b>' + num(hi) + '</b><span>52 周高</span>';
    } else $('#r52Meta').textContent = '暂无 52 周区间数据';
  }

  /* ---------------- 01 K 线 ---------------- */
  function kline(S0) {
    var se = S0.series || {}, st = S0.stats || {};
    var maOn = { ma5: true, ma10: true, ma20: true, ma60: true };
    var spec = {
      type: 'kline', title: '走势 · 量能',
      subtitle: '前复权日线 · 红涨空心 / 绿跌实心 · MA5/10/20/60 · 成交量 · 副指标',
      dates: S0.dates, o: S0.o, h: S0.h, l: S0.l, c: S0.c, v: S0.v,
      ma: { ma5: se.ma5, ma10: se.ma10, ma20: se.ma20, ma60: se.ma60 },
      maOn: maOn,
      ind: { macd: se.macd, rsi14: se.rsi14, kdj: se.kdj },
      sub: 'macd', height: 520,
      range: RANGE(D5, '1y'), zoom: true,
      source: '新浪财经 · 个股前复权日线', asof: S0.last_date, scope: '个股日线 / 前复权',
      note: '副指标只描述价格与量能的当前位置，不构成买卖信号；缺失不补零、不连线。',
      onHover: function (j, vx, a0) {
        var row = $('#ohlcRow');
        if (j === null || j === undefined) { row.innerHTML = '<span>移动鼠标查看 K 线读数</span>'; return; }
        var i = a0 + j, o = S0.o[i], c = S0.c[i], h = S0.h[i], l = S0.l[i];
        var prev = i > 0 ? S0.c[i - 1] : null;
        var ch = finite(prev) && prev ? (c / prev - 1) * 100 : null;
        row.innerHTML = '<span>' + esc(S0.dates[i]) + '</span>' +
          '<span>开<b>' + num(o) + '</b></span><span>高<b>' + num(h) + '</b></span>' +
          '<span>低<b>' + num(l) + '</b></span><span>收<b>' + num(c) + '</b></span>' +
          '<span>涨跌<b class="' + cls(ch) + '">' + pct(ch) + '</b></span>' +
          '<span>振幅<b>' + (finite(prev) && prev !== 0 && finite(h) && finite(l) ? num((h - l) / prev * 100) + '%' : '—') + '</b></span>' +
          '<span>量<b>' + F.short(S0.v[i]) + '</b></span>';
      }
    };
    klineInst = CH.mount('#c-kline', spec);

    UI.seg('#kSub', [{ key: 'macd', label: 'MACD' }, { key: 'rsi', label: 'RSI' },
                     { key: 'kdj', label: 'KDJ' }, { key: 'none', label: '无副图' }],
      function (k) {
        klineInst.setData({ sub: k });
        $('#kBadge').textContent = k === 'none' ? '仅主图 + 成交量' : '副指标 ' + k.toUpperCase();
      }, 'macd');

    var lg = $('#maLegend'); lg.innerHTML = '';
    [['ma5', 5], ['ma10', 10], ['ma20', 20], ['ma60', 60]].forEach(function (x, i) {
      var b = UI.el('button', { type: 'button', class: 'lg', 'data-ma': x[0],
        html: '<i style="background:' + mk(i + 2) + '"></i><span>MA' + x[1] + '</span>' }, lg);
      b.addEventListener('click', function () {
        maOn[x[0]] = !maOn[x[0]];
        b.classList.toggle('off', !maOn[x[0]]);
        b.setAttribute('aria-pressed', maOn[x[0]] ? 'true' : 'false');
        klineInst.setData({ maOn: Object.assign({}, maOn) });
      });
    });

    var six = [['52 周高', st.high52, ''], ['52 周低', st.low52, ''],
               ['20 日年化波动', st.vol20_pct, '%'], ['60 日年化波动', st.vol60_pct, '%'],
               ['1 年最大回撤', st.mdd1y_pct, '%'], ['量比', st.vol_ratio, '×']];
    $('#statsStrip').innerHTML = six.map(function (p) {
      return '<div><span>' + esc(p[0]) + '</span><b class="' + cls(p[1]) + '">' +
        (finite(p[1]) ? num(p[1]) + p[2] : '—') + '</b>' +
        (p[0] === '1 年最大回撤' && st.mdd1y_peak ? '<small>峰值 ' + esc(st.mdd1y_peak) + '</small>' : '') + '</div>';
    }).join('');
  }

  /* ---------------- 02 相对表现 ---------------- */
  function relSpec(R) {
    return {
      type: 'line', title: '个股 vs 大盘 vs 行业 vs 全市场',
      subtitle: '同一起跑线（首个共同交易日 = 100）· 悬停看同期读数 · 点图例开关',
      x: R.dates, xLabels: R.dates,
      series: [
        { name: R.names.stock, values: R.stock, color: mk(0) },
        { name: '沪深300', values: R.hs300, color: mk(1) },
        { name: R.names.industry, values: R.industry, color: mk(2) },
        { name: '等权全市场', values: R.market, color: mk(3) }
      ],
      normalize: { base: 100 },
      range: RANGE([{ key: 'all', label: '全部区间', n: Infinity },
                   { key: '3m', label: '近3月', n: 60 }, { key: '6m', label: '近6月', n: 120 }], 'all'),
      zoom: true, height: 340,
      source: '新浪财经 / 申万一级行业指数 / 面板 panel.mkt', asof: R.asof,
      scope: '起点=100（首个共同交易日）',
      note: R.note || '只做走势对比，不构成买卖信号；沪深300 为新浪指数日线，行业为申万一级行业指数。'
    };
  }
  function relative(R0, st) {
    if (!R0 || R0.ok === false || !R0.comparable) { fail('#c-rel', (R0 && R0.error) || '无共同起点，不可比较'); return; }
    relInst = CH.mount('#c-rel', relSpec(R0));
    var relSeq = 0;   // 区间快速切换：只认最后一次请求的响应
    UI.seg('#relRange', [{ key: '12', label: '近1年' }, { key: '24', label: '近2年' }, { key: '36', label: '近3年' }],
      function (m) {
        var my = ++relSeq;
        get(API + '/relative?code=' + CODE + '&months=' + m).then(function (R) {
          if (my !== relSeq) return;
          if (relInst && R && R.comparable) relInst.setData(relSpec(R));
          else UI.toast('该区间历史不足，无法比较');
        });
      }, '12');

    var pairs = [['5 日', st.ret5, st.rel5], ['20 日', st.ret20, st.rel20],
                 ['60 日', st.ret60, st.rel60], ['120 日', st.ret120, st.rel120],
                 ['252 日', st.ret252, st.rel252], ['年初至今', st.ytd, st.rel_ytd]];
    var max = Math.max.apply(null, pairs.map(function (p) { return Math.max(Math.abs(p[1] || 0), Math.abs(p[2] || 0)); }).concat([1]));
    $('#perfList').innerHTML = '<div class="divbar">' + pairs.map(function (p) {
      var a = finite(p[1]) ? p[1] : 0, b = finite(p[2]) ? p[2] : 0;
      function bar(v, col) {
        var w = Math.max(1, Math.abs(v) / max * 50);
        return '<i style="background:' + col + ';' + (v >= 0 ? 'left:50%;width:' + w + '%' : 'left:' + (50 - w) + '%;width:' + w + '%') + '"></i>';
      }
      return '<div class="row"><span>' + esc(p[0]) + '</span><div class="track">' +
        bar(a, 'var(--mark-1)') + bar(b, 'var(--mark-4)') +
        '<i style="left:50%;width:1px;background:var(--ink-4);opacity:.5"></i></div>' +
        '<span class="v ' + cls(a - b) + '">' + (finite(p[1]) ? pct(p[1], 1) : '—') + '</span></div>';
    }).join('') + '</div><div class="panel-foot"><span class="src">蓝=个股 · 橙=等权全市场</span><span>超额 ' +
      pairs.map(function (p) { return finite(p[1]) && finite(p[2]) ? pct(p[1] - p[2], 1) : '—'; }).join(' / ') + ' pp</span></div>';
  }

  /* ---------------- 03 风险 ---------------- */
  function risk(S0) {
    var se = S0.series || {}, opts = [{ key: '1y', label: '近1年', n: 250 },
      { key: '3y', label: '近3年', n: 750 }, { key: 'all', label: '全部', n: Infinity }];
    CH.mount('#c-dd', {
      type: 'line', title: '回撤曲线', subtitle: '区间内最高点以来的跌幅（%）· 越深越难熬',
      x: S0.dates, xLabels: S0.dates,
      series: [{ name: '回撤', values: se.drawdown, color: 'var(--down)' }],
      range: RANGE(opts, '1y'), zoom: true, height: 260, unit: '%',
      yLeft: { percent: true, max: 0, fmt: function (v) { return v.toFixed(0) + '%'; } },
      hlines: [{ value: 0, label: '前高', color: 'var(--ink-4)' }],
      source: '个股前复权日线', asof: S0.last_date, scope: '区间内高点以来',
      note: '缺失不补零、不跨缺口连线；图脚写明窗口内缺失点数。'
    });
    CH.mount('#c-vol', {
      type: 'line', title: '20 日年化波动率', subtitle: '滚动 20 日收益率标准差 × √252（%）',
      x: S0.dates, xLabels: S0.dates,
      series: [{ name: '20 日年化波动', values: se.vol20, color: mk(4) }],
      range: RANGE(opts, '1y'), zoom: true, height: 260, unit: '%',
      yLeft: { percent: true, min: 0, fmt: function (v) { return v.toFixed(0) + '%'; } },
      source: '个股前复权日线', asof: S0.last_date, scope: '滚动 20 日 / 年化',
      note: '窗口前 20 日无值，显示为空段而不是补零。'
    });
  }

  /* ---------------- 04 技术面 ---------------- */
  function tech(S0) {
    var st = S0.stats || {}, se = S0.series || {};
    var cards = [
      { k: 'macd', name: 'MACD(12,26,9)', v: (st.macd || {}).hist, unit: '', desc: 'DIF ' + num((st.macd || {}).dif) + ' / DEA ' + num((st.macd || {}).dea),
        pos: (st.macd || {}).hist > 0 ? '柱状在零轴上方，动能偏强' : '柱状在零轴下方，动能偏弱', arr: (se.macd || {}).hist },
      { k: 'rsi', name: 'RSI(14)', v: st.rsi14, unit: '', desc: '30 / 50 / 70 为常用刻度',
        pos: st.rsi14 > 70 ? '位于偏热区间（>70）' : st.rsi14 < 30 ? '位于偏冷区间（<30）' : '位于中间区间', arr: se.rsi14 },
      { k: 'kdj', name: 'KDJ(9,3,3)', v: (st.kdj || {}).j, unit: '', desc: 'K ' + num((st.kdj || {}).k) + ' / D ' + num((st.kdj || {}).d) + ' / J ' + num((st.kdj || {}).j),
        pos: (st.kdj || {}).j > 80 ? 'J 值偏高（>80）' : (st.kdj || {}).j < 20 ? 'J 值偏低（<20）' : 'J 值在中间区间', arr: (se.kdj || {}).j }
    ];
    var host = $('#techGrid'); host.innerHTML = '';
    cards.forEach(function (c, i) {
      var d = UI.el('div', { class: 'panel', 'data-tech': c.k, style: 'padding:14px 16px 10px;cursor:pointer' }, host);
      d.innerHTML = '<div class="panel-title"><h3>' + esc(c.name) + '</h3><p>' + esc(c.desc) + '</p></div>' +
        '<div style="font-family:var(--num);font-size:26px;font-weight:700;margin:8px 0 2px">' +
        (finite(c.v) ? num(c.v) : '—') + '</div>' +
        '<div style="font-size:12px;color:var(--ink-3);margin-bottom:8px">' + esc(c.pos) + '</div>' +
        '<div class="spark" id="tech-' + c.k + '" style="height:48px"></div>';
      d.addEventListener('click', function () {
        if (klineInst) klineInst.setData({ sub: c.k });
        var b = $('#kSub button[data-v="' + c.k + '"]'); if (b) b.click();
        UI.toast('主图副指标已切到 ' + c.name);
      });
      CH.mount('#tech-' + c.k, {
        type: 'spark', values: (c.arr || []).slice(-120), height: 48,
        color: mk(i), title: '', source: '个股前复权日线', asof: S0.last_date,
        scope: c.name + ' · 最近 120 日', legend: false, zoom: false, range: null
      });
    });
  }

  /* ---------------- 05 行业位置 ---------------- */
  function industry(S0) {
    var items = (S0.industry || {}).items || [], ind = S0.industry || {};
    // 行业不可用 / 样本不足时照实降级为空态，不渲染 undefined
    if (!ind.available || !items.length || !items[0] || !finite(items[0].n)) {
      fail('#indGrid', '暂无同行业样本'); $('#indSub').textContent = '申万一级「' + (ind.sw1 || '—') + '」· 样本不足，照实不排名';
      return;
    }
    $('#indSub').textContent = '申万一级「' + (ind.sw1 || '—') + '」' + (items[0].n || '—') + ' 只样本 · 近 20 / 60 日涨跌排名';
    $('#indGrid').innerHTML = '<div class="divbar">' + items.map(function (x) {
      var max = Math.max(20, Math.abs(x.ret_pct || 0), Math.abs(x.ind_avg_pct || 0));
      function bar(v, col) {
        var w = Math.max(1, Math.abs(v) / max * 48);
        return '<i style="background:' + col + ';' + (v >= 0 ? 'left:50%;width:' + w + '%' : 'left:' + (50 - w) + '%;width:' + w + '%') + '"></i>';
      }
      return '<div class="row"><span>近 ' + x.window + ' 日</span><div class="track">' +
        bar(x.ret_pct, 'var(--mark-1)') + bar(x.ind_avg_pct, 'var(--mark-4)') +
        '<i style="left:50%;width:1px;background:var(--ink-4);opacity:.5"></i></div>' +
        '<span class="v">' + pct(x.ret_pct, 1) + '</span></div>' +
        '<div style="font-size:11.5px;color:var(--ink-3);padding:2px 0 6px">' +
        '在 ' + x.n + ' 只里排第 <b style="font-family:var(--num)">' + x.rank + '</b>，' +
        '跑赢 <b style="font-family:var(--num)">' + num(x.pct, 1) + '%</b> 同行；' +
        '行业均值 ' + pct(x.ind_avg_pct, 1) + ' / 中位 ' + pct(x.ind_median_pct, 1) + '</div>';
    }).join('') + '</div>';
  }

  /* ---------------- 06 相似走势（异步，不阻塞首屏） ---------------- */
  function sim(S0, A, T) {
    // 锚到该股「最后一个有效收盘」而不是面板末日：面板末日可能只有个别股票有数据
    // （单只更新造成的孤儿日），其余股票在该日是 NaN，直接用 T-1 会 400。
    var closes = S0.c || S0.closes || [];
    var i1 = closes.length - 1;
    while (i1 >= 0 && !finite(closes[i1])) i1--;
    if (i1 < 0) i1 = (S0.T || (S0.dates || []).length) - 1;
    var L = 20, i0 = i1 - L + 1;
    var asof = (S0.dates || [])[i1] || '';
    Promise.all([
      get(CMP + '/analog?period=d&code=' + CODE + '&i0=' + i0 + '&i1=' + i1 + '&H=20'),
      get(CMP + '/trend?period=d&code=' + CODE + '&i1=' + i1 + '&L=' + L + '&H=20')
    ]).then(function (r) {
      var A2 = r[0], T2 = r[1];
      if ((A2 && A2.error) || (T2 && T2.error)) {
        fail('#simGrid', (A2 && A2.error) || (T2 && T2.error));
        $('#simMeta').textContent = '相似走势暂不可用';
        return;
      }
      var ms = ((A2 && A2.matches) || []).slice(0, 3);
      $('#simMeta').textContent = '截至 ' + asof + ' · 最近 ' + L + ' 个交易日 · 看未来 20 个交易日 · 候选 ' +
        num((A2 && A2.n_cand) || 0, 0) + ' 段 → 保留 ' + num((A2 && A2.n_kept) || 0, 0) + ' 段';
      var bp = ((T2 && T2.band && T2.band.points) || []).slice(-1)[0];
      if (bp) {
        var price = (S0.stats || {}).price || bp.mid;
        $('#simBand').textContent = '80% 区间 ' + pct((bp.lo / price - 1) * 100, 1) + ' ~ ' + pct((bp.hi / price - 1) * 100, 1);
      }
      if (!ms.length) { fail('#simGrid', '没有可用的相似片段'); return; }
      var host = $('#simGrid'); host.innerHTML = '';
      ms.forEach(function (m, i) {
        var d = UI.el('div', { class: 'sim-card' }, host);
        d.innerHTML = '<h4>' + esc(m.name || m.code) + '<small>' + esc(m.start || '') + '→' + esc(m.end || '') + '</small></h4>' +
          '<div class="spark" id="sim-' + i + '"></div>' +
          '<div class="f"><span>之后 20 日 <b class="' + cls(m.fwd_ret_pct) + '">' + pct(m.fwd_ret_pct, 1) + '</b></span>' +
          '<span>相似度 ' + num(m.score, 3) + '</span></div>' +
          '<div class="f"><span>最大涨 ' + pct(m.fwd_peak_pct, 1) + '</span><span>最大跌 ' + pct(m.fwd_mdd_pct, 1) + '</span></div>';
        CH.mount('#sim-' + i, {
          type: 'spark', values: m.fwd_path || [], height: 54,
          title: '', subtitle: '', source: '形态对比引擎', asof: m.as_of,
          scope: '之后 20 日实际路径（%）', color: m.fwd_ret_pct >= 0 ? 'var(--up)' : 'var(--down)',
          legend: false, zoom: false, range: null, note: ''
        });
      });
    }).catch(function (e) { fail('#simGrid', String(e)); });
  }

  /* ---------------- 07 财务 / 公告 ---------------- */
  function fund(FIN, ANN) {
    UI.tabs('#fundTabs', [{ key: 'fin', label: '财务概览' }, { key: 'ann', label: '公告 · 事件' }],
      function (k) {
        $('#paneFin').classList.toggle('on', k === 'fin');
        $('#paneAnn').classList.toggle('on', k === 'ann');
        CH.refreshAll();
      });
    var annual = ((FIN && FIN.annual) || []).slice().reverse();
    if (!annual.length) { fail('#c-rev', '暂无年报数据'); fail('#c-np', '暂无年报数据'); }
    else {
      var labels = annual.map(function (x) { return String(x.d || '').slice(0, 4); });
      [['#c-rev', '营业收入（亿元）· 年报', 'rev'], ['#c-np', '归母净利润（亿元）· 年报', 'np']].forEach(function (c, i) {
        CH.mount(c[0], {
          type: 'bars', title: c[1], subtitle: '近 ' + annual.length + ' 个年报期 · 单位亿元',
          labels: labels, values: annual.map(function (x) { return finite(x[c[2]]) ? +(x[c[2]] / 1e8).toFixed(1) : null; }),
          height: 220, unit: '亿元', legend: false, zoom: false,
          source: '东方财富 · 财务', asof: annual[annual.length - 1].d,
          scope: '年报 / 亿元', note: '柱状缺失显示为空，不补零。'
        });
      });
    }
    var L = (FIN && FIN.latest) || {};
    var six = [['ROE', L.roe, '%'], ['毛利率', L.gross, '%'], ['净利率', L.net_margin, '%'],
               ['负债率', L.debt_ratio, '%'], ['营收同比', L.rev_yoy, '%'], ['净利同比', L.np_yoy, '%']];
    $('#finMetrics').innerHTML = six.map(function (p) {
      return '<div><span>' + esc(p[0]) + '</span><b class="' + cls(p[1]) + '">' +
        (finite(p[1]) ? num(p[1], 1) + p[2] : '—') + '</b></div>';
    }).join('') + '<span style="font-size:11px;color:var(--ink-4);align-self:center">报告期 ' + esc(L.d || '—') + '</span>';

    var items = ((ANN && ANN.items) || []).slice(0, 10);
    $('#annList').innerHTML = items.length ? items.map(function (a) {
      var imp = a.tier === 'major' || a.tier === 'important';
      return '<li><time>' + esc(a.published_date || '') + '</time>' +
        '<span class="cat">' + esc(a.category_cn || a.category || '') + '</span>' +
        (imp ? '<span class="chip amber">重要</span>' : '') +
        '<a href="' + esc(UI.safeUrl(a.page_url || a.url)) + '" target="_blank" rel="noopener">' + esc(a.title || '') + '</a></li>';
    }).join('') : '<li>暂无公告</li>';
  }

  /* ---------------- 启动 ---------------- */
  global.Atlas.ready(function () {
    Promise.all([
      get(API + '/stock?code=' + CODE),
      get(API + '/quotes?codes=' + CODE),
      get(API + '/relative?code=' + CODE + '&months=12'),
      get(API + '/finance?code=' + CODE),
      get(API + '/announce?code=' + CODE)
    ]).then(function (r) {
      var S0 = r[0], Q = r[1], R = r[2], FIN = r[3], ANN = r[4];
      if (!S0 || !S0.dates || !S0.dates.length) {
        ['#c-kline', '#c-rel', '#c-dd', '#c-vol', '#simGrid'].forEach(function (s) { fail(s, (S0 && S0.error) || '个股接口不可用'); });
        $('#stkName').textContent = '没有这只股票';
        return;
      }
      S = S0;
      header(S0, Q);
      kline(S0);
      relative(R, S0.stats || {});
      risk(S0);
      tech(S0);
      industry(S0);
      fund(FIN, ANN);
      sim(S0);
      document.body.dataset.stockReady = '1';
      document.body.dataset.stockCode = CODE;
      document.body.dataset.stockApiOk = String(!!(Q && Q.ok));
      UI.initGloss();   // header() 动态写入的 data-gloss 芯片在此绑定气泡
    }).catch(function (e) {
      $('#stkLede').textContent = '数据读取失败：' + String(e);
      document.body.dataset.stockReady = 'error';
    });
  });
})(window);
