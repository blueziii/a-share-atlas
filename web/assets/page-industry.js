/* ==========================================================================
   A股图鉴 · v4 正式前端 — 行业研究（Step 3 第 3 页）
   数据：/api/industry_history + /api/industry_heat(today|20d|60d)
         /api/today（rotation_obs / regime.industry / sectors）+ /api/index_history
         /api/sector_stocks?name=…（今日盘中快照）
   约定：页面只整理 spec，坐标轴 / 时间范围 / 悬停 / 缩放 / 图例 / 缺失 / 历史不足
         全部由 AtlasChart.mount 组件层负责。
   口径：申万指数（流通市值加权）与个股等权平均**分列**，不并线、不混算。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc;

  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function pct(v) { return finite(v) ? (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%' : '—'; }
  function pctl(v) { return finite(v) ? Number(v).toFixed(1) + '%' : '—'; }
  function cls(v) { return !finite(v) ? 'flat' : v > 0 ? 'up' : v < 0 ? 'down' : 'flat'; }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function dstr(s) { return String(s || '').slice(0, 10); }
  function last(a) { for (var i = (a || []).length - 1; i >= 0; i--) if (finite(a[i])) return a[i]; return null; }
  function fail(sel, msg) { var e = $(sel); if (e) e.innerHTML = '<div class="ui-empty">' + esc(msg || '数据暂不可用') + '</div>'; }
  function get(p) {
    return fetch(p, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).catch(function (e) { return { ok: false, error: String(e) }; });
  }

  var MODES = [{ key: 'today', label: '今日' }, { key: '20d', label: '近 20 日' }, { key: '60d', label: '近 60 日' }];
  var MODELABEL = { today: '今日', '20d': '近 20 日', '60d': '近 60 日' };
  var METRICS = [{ key: 'pe', label: 'PE(滚动)', unit: '倍' }, { key: 'pb', label: 'PB', unit: '倍' }];
  /* 行业历史只有 967 个交易日（2023 起）：1y/3y/all 可算，5y/10y 历史不足 */
  var WINS = [
    { key: '1y', label: '近 1 年', n: 250 }, { key: '3y', label: '近 3 年', n: 750 },
    { key: '5y', label: '近 5 年', n: 1250 }, { key: '10y', label: '近 10 年', n: 2500 },
    { key: 'all', label: '全部', n: Infinity }
  ];
  var REL_RANGE = [
    { key: '60d', label: '近60日', n: 60 }, { key: '120d', label: '近120日', n: 120 },
    { key: '250d', label: '近250日', n: 250 }, { key: 'all', label: '全部', n: Infinity }
  ];
  /* 排名带按周频采样（每 5 个交易日一个点），避免日频排名交叉成一团 */
  var RANK_RANGE = [
    { key: '12w', label: '近12周', n: 12 }, { key: '24w', label: '近24周', n: 24 },
    { key: '50w', label: '近50周', n: 50 }, { key: 'all', label: '全部', n: Infinity }
  ];
  function grade(p) {
    if (!finite(p)) return { t: '历史不足', c: 'chip' };
    if (p <= 20) return { t: '历史低位', c: 'chip down' };
    if (p <= 40) return { t: '偏低位', c: 'chip down' };
    if (p <= 60) return { t: '中间位置', c: 'chip accent' };
    if (p <= 80) return { t: '偏高位', c: 'chip amber' };
    return { t: '历史高位', c: 'chip up' };
  }
  /* 窗口分位：严格低于当前值的占比；样本 < 12 不给分位（与估值页数据层同口径） */
  function windowStats(vals, n) {
    var N = vals.length, cur = last(vals);
    if (!finite(cur)) return { available: false, n: 0 };
    var a = isFinite(n) ? Math.max(0, N - n) : 0;
    var seg = vals.slice(a).filter(finite);
    if (seg.length < 12) return { available: false, n: seg.length };
    var below = seg.filter(function (v) { return v < cur; }).length;
    var sorted = seg.slice().sort(function (x, y) { return x - y; });
    function q(p) { var i = Math.min(sorted.length - 1, Math.max(0, Math.round((sorted.length - 1) * p))); return sorted[i]; }
    return { available: true, n: seg.length, cur: cur, pctl: +(below / seg.length * 100).toFixed(1),
             p20: q(.2), p50: q(.5), p80: q(.8), min: sorted[0], max: sorted[sorted.length - 1] };
  }

  function build(SW, HT, H20, H60, T, IH) {
    var indices = (SW && SW.ok !== false && SW.indices) || [];
    var dates = (SW && SW.dates) || [];
    if (!indices.length || !dates.length) { fail('#i-heat', '行业历史数据暂不可用'); return; }
    var N = dates.length;
    var BYNAME = {}, BYCODE = {};
    indices.forEach(function (d) { BYNAME[d.name] = d; BYCODE[d.code] = d; });
    var close = SW.close || {}, pe = SW.pe || {}, pb = SW.pb || {};
    var snap = {}; (SW.snapshot || []).forEach(function (s) { snap[s.code] = s; });
    var rowsBy = { today: (HT.rows && HT.rows.length) ? HT.rows : (SW.snapshot || []), '20d': H20.rows || [], '60d': H60.rows || [] };

    /* 20 日滚动收益 + 每日排名（申万指数口径） */
    var ret20 = {}, ranks = {};
    indices.forEach(function (d) {
      var c = close[d.code] || [], out = [];
      for (var i = 0; i < N; i++) out.push(i >= 20 && finite(c[i]) && finite(c[i - 20]) && c[i - 20] !== 0
        ? +((c[i] / c[i - 20] - 1) * 100).toFixed(2) : null);
      ret20[d.code] = out; ranks[d.code] = new Array(N).fill(null);
    });
    for (var i = 20; i < N; i++) {
      var arr = indices.map(function (d) { return { code: d.code, v: ret20[d.code][i] }; })
        .filter(function (x) { return finite(x.v); }).sort(function (a, b) { return b.v - a.v; });
      arr.forEach(function (x, k) { ranks[x.code][i] = k + 1; });
    }
    var lastRank = indices.map(function (d) { return { d: d, r: ranks[d.code][N - 1] }; })
      .filter(function (x) { return finite(x.r); }).sort(function (a, b) { return a.r - b.r; });
    var top8 = lastRank.slice(0, 8);
    /* 周频采样：从第 20 个交易日起每 5 天取一个排名点 */
    var rankIdx = [];
    for (var ri = 20; ri < N; ri += 5) rankIdx.push(ri);
    if (rankIdx[rankIdx.length - 1] !== N - 1) rankIdx.push(N - 1);
    var rankDates = rankIdx.map(function (i) { return dates[i]; });

    /* 基准：沪深300（按日期对齐到行业历史区间） */
    var bench = ((IH && IH.indices) || []).filter(function (d) { return d.code === 'sh000300'; })[0] || {};
    var benchMap = {}; (bench.dates || []).forEach(function (dt, k) { benchMap[dt] = (bench.close || [])[k]; });
    var benchAligned = dates.map(function (dt) { return finite(benchMap[dt]) ? benchMap[dt] : null; });

    var state = {
      key: (global.ATLAS_INDUSTRY_SW && BYNAME[global.ATLAS_INDUSTRY_SW]) ? BYNAME[global.ATLAS_INDUSTRY_SW].code
        : (BYNAME['计算机'] ? '801750' : indices[0].code),
      mode: 'today', metric: 'pe', win: '3y', charts: {}
    };
    var stocksSeq = 0;   // loadStocks 竞态守卫
    function cur() { return BYCODE[state.key] || indices[0]; }

    /* ---------- 页头 ---------- */
    $('#iSource').textContent = (SW.source || {}).name || '申万宏源研究';
    $('#iCount').textContent = '申万一级 ' + indices.length + ' 个';
    $('#iHist').textContent = (SW.coverage || {}).start + ' → ' + (SW.coverage || {}).end + ' · ' + N + ' 个交易日';
    $('#iAsOf').textContent = SW.asof || '—';
    $('#iPanelAsOf').textContent = ((T || {}).regime || {}).industry ? (((T.regime.industry || {}).asof) || '—') : '—';
    var chip = $('#asofChip'); if (chip) chip.textContent = '行业截至 ' + (SW.asof || '—');
    var rail = $('#railStatus'); if (rail) rail.textContent = '行业研究 · ' + (SW.asof || '—');
    $('#iHeadPills').innerHTML =
      '<span class="chip accent">' + indices.length + ' 个申万一级行业</span>' +
      '<span class="chip">流通市值加权 · 不是个股等权</span>' +
      '<span class="chip amber">历史 ' + N + ' 日 · 无 5/10 年分位</span>' +
      '<span class="chip" data-gloss="口径">描述已发生 · 不做预测</span>';

    /* ---------- 01 行业地图 ---------- */
    function heatSpec(mode) {
      var rows = rowsBy[mode] || [];
      var items = rows.map(function (r) {
        return { name: r.name, value: Math.max(1, r.mv_yi || 0), pct: finite(r.pct) ? r.pct : 0,
                 pe: r.pe, pb: r.pb, up: r.up, down: r.down, code: r.code, n: r.n };
      });
      var mx = Math.max.apply(null, items.map(function (d) { return Math.abs(d.pct); }).concat([1]));
      return {
        type: 'treemap', title: '行业热力图 · ' + MODELABEL[mode],
        subtitle: '面积 = 流通市值（亿元）· 颜色 = ' + (mode === 'today' ? '当日官方 markup' : MODELABEL[mode] + '收盘比') + ' · 红涨绿跌 · 点击选中行业',
        height: 380, items: items, zoom: false, legend: false, maxAbs: mx,
        tip: function (r) {
          return '<div class="th">' + esc(r.name) + ' · ' + esc(r.code || '') + '</div>' +
            '<div class="tr"><span class="lbl">涨跌</span><b>' + pct(r.pct) + '</b></div>' +
            '<div class="tr"><span class="lbl">流通市值</span><b>' + num(r.value, 0) + ' 亿</b></div>' +
            '<div class="tr"><span class="lbl">PE / PB</span><b>' + (finite(r.pe) ? num(r.pe, 1) : '—') + ' / ' + (finite(r.pb) ? num(r.pb, 2) : '—') + '</b></div>' +
            '<div class="tr"><span class="lbl">涨 / 跌家数</span><b>' + num(r.up, 0) + ' / ' + num(r.down, 0) + '</b></div>' +
            '<div class="tr"><span class="lbl">成分股</span><b>' + num(r.n, 0) + ' 只</b></div>';
        },
        onClick: function (r) { if (BYCODE[r.code]) selectIndustry(r.code); },
        source: '申万宏源研究 · 申万一级行业指数', asof: SW.asof,
        scope: '申万一级 ' + indices.length + ' 行业（流通市值加权）· 面积取流通市值',
        note: '今日 = 官方 markup；近 20/60 日 = 收盘比。切换口径只换数据（setData），组件实例与交互状态保留。点击行业块联动 02/03/05 节。'
      };
    }
    function renderRank(mode) {
      var rows = (rowsBy[mode] || []).slice().filter(function (r) { return finite(r.pct); })
        .sort(function (a, b) { return b.pct - a.pct; });
      var top = rows.slice(0, 5), bottom = rows.slice(-3).reverse();
      var mx = Math.max.apply(null, rows.map(function (d) { return Math.abs(d.pct); }).concat([1]));
      $('#iRankSub').textContent = '按' + MODELABEL[mode] + '涨跌幅排序 · 申万指数口径';
      $('#iRank').innerHTML = top.map(function (d, k) { return { d: d, n: k + 1 }; })
        .concat(bottom.map(function (d, k) { return { d: d, n: rows.length - k }; }))
        .map(function (x) {
          var d = x.d, w = Math.abs(d.pct) / mx * 50, col = d.pct >= 0 ? 'var(--up)' : 'var(--down)';
          return '<div class="rank-row" data-code="' + esc(d.code) + '" role="button" tabindex="0">' +
            '<span class="n">#' + x.n + '</span><span>' + esc(d.name) + '</span>' +
            '<span class="b"><i style="left:' + (d.pct >= 0 ? 50 : 50 - w) + '%;width:' + w + '%;background:' + col + '"></i></span>' +
            '<span class="v ' + cls(d.pct) + '">' + pct(d.pct) + '</span></div>';
        }).join('');
      $$('#iRank .rank-row').forEach(function (r) {
        function go() { selectIndustry(r.dataset.code); }
        r.addEventListener('click', go);
        r.addEventListener('keydown', function (e) { if (e.key === 'Enter') go(); });
      });
      $('#iRankNote').textContent = '最大波幅 ±' + mx.toFixed(2) + '%';
      $('#iHeatScale').textContent = '±' + mx.toFixed(2) + '%';
    }
    $('#iHeatNote').innerHTML = '<b>口径</b>：' + esc((SW.note || '').slice(0, 200)) +
      '<br><b>缺失</b>：某行业当日无数据时不补零、不连线，读数显示「—」。';

    /* ---------- 02 排名带 + 相对走势 ---------- */
    function rankSpec() {
      return {
        type: 'bump', title: '20 日收益排名带 · 当前前 8 行业（周频采样）',
        subtitle: '申万指数口径 · 每 5 个交易日取一个排名点 · 共 ' + rankDates.length + ' 周 · 跌出前 8 则断线（不补零、不连线）',
        height: 320, x: rankDates, xLabels: rankDates.map(dstr), maxRank: 8, gridRanks: [1, 4, 8],
        series: top8.map(function (x, k) {
          return { name: x.d.name, color: mk(k), code: x.d.code,
                   ranks: rankIdx.map(function (i) {
                     var r = ranks[x.d.code][i];
                     return finite(r) && r <= 8 ? r : null;   // 跌出前 8 → 缺失断段，不画到图外
                   }) };
        }),
        range: { options: RANK_RANGE.map(function (o) { return { key: o.key, label: o.label, n: o.n }; }), default: '24w' },
        legend: true, zoom: true,
        tip: function (j, vx, a) {
          var k = a + j, di = rankIdx[k];
          return '<div class="th">' + esc(dates[di] || '') + ' · 20 日收益排名</div>' + top8.map(function (x, q) {
            var r = ranks[x.d.code][di], v = ret20[x.d.code][di];
            return '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(q) + '"></span>' +
              esc(x.d.name) + '</span><b>' + (finite(r) ? '#' + r + ' · ' + pct(v) + (r > 8 ? '（跌出前8）' : '') : '— 样本不足') + '</b></div>';
          }).join('');
        },
        source: '申万宏源研究 · 申万一级行业指数', asof: SW.asof,
        scope: '20 日收益排名 · 流通市值加权 · 周频采样 · ' + N + ' 个交易日',
        note: '排名带只描述「过去 20 日谁更强、排名怎么变」，不预测下一个领涨行业。只画前 8 名：某行业跌出前 8 时该段断开（不补零、不连线），悬停仍可读它当时的真实排名。'
      };
    }
    function relSpec() {
      var d = cur(), c = close[d.code] || [];
      return {
        type: 'line', title: d.name + ' vs 沪深300 · 归一化走势',
        subtitle: '以所选区间第一个共同交易日 = 100 · 申万行业指数（流通市值加权）对宽基指数',
        height: 300, x: dates, xLabels: dates.map(dstr), xTicks: 7, normalize: true,
        series: [
          { name: d.name, color: mk(0), width: 2, values: c },
          { name: '沪深300', color: mk(1), width: 1.6, dash: '5 4', values: benchAligned }
        ],
        yLeft: { fmt: function (v) { return num(v, 0); }, ticks: 5 },
        range: { options: REL_RANGE.map(function (o) { return { key: o.key, label: o.label, n: o.n }; }), default: '250d' },
        legend: true, zoom: true, endLabels: true,
        tip: function (j, vx, a) {
          var k = a + j, v = c[k], b = benchAligned[k];
          return '<div class="th">' + esc(dates[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(0) + '"></span>' + esc(d.name) + ' 收盘</span><b>' + num(v, 2) + '</b></div>' +
            '<div class="tr"><span class="lbl"><span class="sw" style="background:' + mk(1) + '"></span>沪深300 收盘</span><b>' + num(b, 2) + '</b></div>' +
            '<div class="tr"><span class="lbl">20 日收益</span><b>' + pct(ret20[d.code][k]) + '</b></div>';
        },
        source: '申万宏源研究 + 新浪财经指数日线', asof: SW.asof,
        scope: '归一化 · 只对所选区间有效 · 不复权收盘',
        note: '归一化以所选区间第一个共同交易日收盘 = 100；切换时间范围会重算起点，不代表累计收益预测。'
      };
    }
    function renderEq() {
      var ind = ((T || {}).regime || {}).industry || {};
      var top = ind.top || [], bottom = ind.bottom || [];
      $('#iEqSub').textContent = '面板个股等权 · 截至 ' + (ind.asof || '—') + ' · 与申万指数口径不可混用';
      function row(d, k, n) {
        var v = d.rel20;
        return '<div class="rank-row"><span class="n">#' + n + '</span><span>' + esc(d.name) + '</span>' +
          '<span class="b"><i style="left:' + (v >= 0 ? 50 : 50 - Math.min(50, Math.abs(v) * 3)) + '%;width:' +
          Math.min(50, Math.abs(v) * 3) + '%;background:' + (v >= 0 ? 'var(--up)' : 'var(--down)') + '"></i></span>' +
          '<span class="v ' + cls(v) + '">' + pct(v) + '</span></div>';
      }
      $('#iEqTop').innerHTML = '<div class="rank-row" style="color:var(--ink-4);font-size:11px"><span></span><span>相对大盘 20 日</span><span></span><span></span></div>' +
        top.map(function (d, k) { return row(d, k, k + 1); }).join('');
      $('#iEqBottom').innerHTML = bottom.map(function (d, k) { return row(d, k, 31 - k); }).join('');
      $('#iEqNote').textContent = '市场 20 日 ' + pct(ind.market_ret20) + ' · 状态 ' + (ind.state || '—');
      $('#iEqSrc').textContent = 'A 股日线面板 · 个股等权（每只股票同权）';
    }

    /* ---------- 03 行业估值 ---------- */
    function valSpec(metric) {
      var d = cur(), vals = (metric === 'pe' ? pe : pb)[d.code] || [];
      var w = WINS.filter(function (x) { return x.key === state.win; })[0];
      var st = windowStats(vals, w.n);
      var m = METRICS.filter(function (x) { return x.key === metric; })[0];
      function line(p) { return dates.map(function () { return finite(p) ? p : null; }); }
      var ss = [{ name: d.name + ' ' + m.label, color: mk(metric === 'pe' ? 2 : 4), width: 2, values: vals }];
      if (st.available) {
        ss.push({ name: '中位线 p50', color: mk(1), width: 1.2, dash: '5 4', values: line(st.p50) });
        ss.push({ name: '上沿 p80', color: mk(3), width: 1, dash: '3 4', values: line(st.p80) });
        ss.push({ name: '下沿 p20', color: mk(5), width: 1, dash: '3 4', values: line(st.p20) });
      }
      return {
        type: 'line', title: d.name + ' · ' + m.label + ' 历史（日频）',
        subtitle: '整体法滚动 · ' + N + ' 个交易日 · 阴影 = ' + w.label + ' 20–80% 分位区间',
        height: 260, x: dates, xLabels: dates.map(dstr), xTicks: 7, endLabels: true,
        series: ss,
        hbands: st.available ? [{ hi: st.p80, lo: st.p20, opacity: .075 }] : [],
        hlines: finite(st.cur) ? [{ value: st.cur, label: '当前 ' + num(st.cur, 2) }] : [],
        yLeft: { fmt: function (v) { return num(v, metric === 'pe' ? 0 : 1); }, ticks: 5 },
        range: { options: WINS.filter(function (x) { return x.key !== '10y'; })
          .map(function (x) { return { key: x.key, label: x.label, n: x.n }; }), default: '3y' },
        legend: true, zoom: true, unit: '倍',
        tip: function (j, vx, a) {
          var k = a + j, v = vals[k], c = (close[d.code] || [])[k];
          return '<div class="th">' + esc(dates[k] || '') + '</div>' +
            '<div class="tr"><span class="lbl">' + esc(m.label) + '</span><b>' + (finite(v) ? num(v, 2) + ' 倍' : '—') + '</b></div>' +
            '<div class="tr"><span class="lbl">行业指数收盘</span><b>' + num(c, 2) + '</b></div>' +
            '<div class="tr"><span class="lbl">' + w.label + '分位</span><b>' + (st.available ? pctl(st.pctl) : '历史不足') + '</b></div>';
        },
        source: '申万宏源研究 · 指数分析日报', asof: SW.asof,
        scope: '整体法滚动 ' + m.label + ' · 日频 · 流通市值加权',
        note: '分位带取自「' + w.label + '」窗口的 20/50/80 分位；行业历史只有 ' + N + ' 个交易日，5 年 / 10 年窗口历史不足，不计算、不硬编。'
      };
    }
    function renderVal() {
      var d = cur(), m = METRICS.filter(function (x) { return x.key === state.metric; })[0];
      var vals = (state.metric === 'pe' ? pe : pb)[d.code] || [];
      var w = WINS.filter(function (x) { return x.key === state.win; })[0];
      var st = windowStats(vals, w.n);
      var s1 = windowStats(vals, 250), s3 = windowStats(vals, 750);
      $('#iValTitle').textContent = d.name + ' · ' + m.label + '（' + d.code + '）';
      $('#iValSub').textContent = '覆盖 ' + SW.coverage.start + ' → ' + SW.coverage.end + ' · ' + N + ' 个交易日 · 成分 ' +
        ((snap[d.code] || {}).n || '—') + ' 只 · 流通市值 ' + num((snap[d.code] || {}).mv_yi, 0) + ' 亿';
      $('#iValLab').textContent = d.name + ' · ' + m.label;
      $('#iValBig').textContent = num(last(vals), 2);
      var g = grade(st.available ? st.pctl : null);
      $('#iValChip').textContent = g.t; $('#iValChip').className = g.c;
      if (st.available) {
        $('#iValSay').innerHTML = '当前 <b>' + m.label + ' ' + num(st.cur, 2) + ' 倍</b>，<b>' + w.label + '分位 ' + pctl(st.pctl) +
          '</b> — 比该窗口内 <b>' + pctl(st.pctl) + '</b> 的交易日贵、' + (100 - st.pctl).toFixed(1) + '% 便宜。' +
          '<br><span class="muted">同期区间 ' + num(st.min, 2) + ' – ' + num(st.max, 2) + ' · ' + st.n + ' 个交易日。</span>';
        $('#iRulerMark').style.left = st.pctl + '%';
      } else {
        $('#iValSay').innerHTML = '<span class="muted">行业历史只有 ' + N + ' 个交易日（约 ' + (N / 250).toFixed(1) +
          ' 年），不足以计算 ' + w.label + ' 分位 —— <b>不计算、不硬编分位</b>。</span>';
        $('#iRulerMark').style.left = '50%';
      }
      $('#iValCompare').innerHTML = [['1y', '近 1 年', s1], ['3y', '近 3 年', s3], ['5y', '近 5 年', null], ['10y', '近 10 年', null]]
        .map(function (p) {
          var s = p[2];
          if (!s || !s.available) {
            return '<div class="win"><h4>' + p[1] + ' <span>' + m.label + '</span></h4><div class="row"><b>—</b><span>历史不足</span></div>' +
              '<div class="hint">仅 ' + (N / 250).toFixed(1) + ' 年日线，无法计算 ' + p[1] + ' 分位</div></div>';
          }
          return '<div class="win"><h4>' + p[1] + ' <span>' + m.label + '</span></h4>' +
            '<div class="row"><b>' + num(s.cur, 2) + '</b><span>分位 ' + pctl(s.pctl) + '</span></div>' +
            '<div class="bar"><i style="width:' + s.pctl + '%"></i></div>' +
            '<div class="hint">20/50/80 ' + num(s.p20, 2) + ' / ' + num(s.p50, 2) + ' / ' + num(s.p80, 2) + ' · ' + s.n + ' 日</div></div>';
        }).join('');
      $('#iValWarn').innerHTML = '⚠️ 覆盖限制：申万行业日线当前只覆盖 <b>' + SW.coverage.start + ' → ' + SW.coverage.end +
        '（' + N + ' 个交易日，约 ' + (N / 250).toFixed(1) + ' 年）</b> → <b>近 5 年 / 近 10 年分位历史不足</b>，页面禁用对应档位并写明原因，不用短样本冒充长窗口。';
    }
    function pctlSpec() {
      var w = WINS.filter(function (x) { return x.key === state.win; })[0];
      var m = METRICS.filter(function (x) { return x.key === state.metric; })[0];
      var src = state.metric === 'pe' ? pe : pb;
      var arr = indices.map(function (d) {
        var st = windowStats(src[d.code] || [], w.n);
        return { name: d.name, code: d.code, pctl: st.available ? st.pctl : null, cur: last(src[d.code] || []) };
      }).sort(function (a, b) { return (b.pctl === null ? -1 : b.pctl) - (a.pctl === null ? -1 : a.pctl); });
      return {
        type: 'bars', title: indices.length + ' 个行业 · ' + m.label + ' ' + w.label + '分位排行',
        subtitle: '各自历史窗口内低于当前值的交易日占比 · 悬停看当前值与分位',
        height: 300, values: arr.map(function (d) { return d.pctl; }), labels: arr.map(function (d) { return d.name; }),
        labelEvery: 3, color: function (v, i) { return mk(i); },
        yfmt: function (v) { return num(v, 0) + '%'; },
        tip: function (i) {
          var d = arr[i];
          return '<div class="th">' + esc(d.name) + ' · ' + esc(d.code) + '</div>' +
            '<div class="tr"><span class="lbl">当前 ' + esc(m.label) + '</span><b>' + num(d.cur, 2) + ' 倍</b></div>' +
            '<div class="tr"><span class="lbl">' + w.label + '分位</span><b>' + (finite(d.pctl) ? pctl(d.pctl) : '历史不足') + '</b></div>';
        },
        source: '申万宏源研究 · 指数分析日报', asof: SW.asof,
        scope: '日频 · ' + w.label + '窗口 · 整体法滚动',
        note: '分位只在各自历史窗口内计算；行业间绝对 PE 不可直接比谁更便宜（盈利结构不同）。'
      };
    }
    function renderCov() {
      var w = WINS.filter(function (x) { return x.key === state.win; })[0];
      var src = state.metric === 'pe' ? pe : pb;
      var m = METRICS.filter(function (x) { return x.key === state.metric; })[0];
      var t = UI.table('#iCov', [
        { key: 'name', label: '行业' }, { key: 'code', label: '代码' },
        { key: 'cur', label: '当前 ' + m.label },
        { key: 'pctl', label: w.label + '分位', fmt: function (v) { return v; } },
        { key: 'mv', label: '流通市值(亿)' }, { key: 'n', label: '成分股' },
        { key: 'updown', label: '涨/跌家数' }
      ], indices.map(function (d) {
        var s = snap[d.code] || {}, st = windowStats(src[d.code] || [], w.n);
        return {
          name: d.name, code: d.code, cur: num(last(src[d.code] || []), 2),
          pctl: st.available ? '<span class="' + (st.pctl >= 80 ? 'up' : st.pctl <= 20 ? 'down' : '') + '">' + pctl(st.pctl) + '</span>'
            : '<span style="color:var(--ink-4)">历史不足</span>',
          mv: num(s.mv_yi, 0), n: s.n || '—', updown: (s.up || 0) + ' / ' + (s.down || 0), _code: d.code
        };
      }), '口径：申万一级行业指数（流通市值加权）· 整体法滚动 · 日频');
      $$('#iCov tbody tr').forEach(function (tr, k) {
        tr.style.cursor = 'pointer';
        tr.addEventListener('click', function () { selectIndustry(indices[k].code); });
        tr.classList.toggle('on', indices[k].code === state.key);
      });
    }

    /* ---------- 04 轮动 ---------- */
    function renderRot() {
      var R = (T || {}).rotation_obs || {};
      if (!R.ok) { fail('#i-rot', R.reason || '轮动观察暂不可用'); $('#iRotHead').textContent = '轮动观察暂不可用'; return; }
      $('#iRotBadge').textContent = '研究口径 · 截至 ' + (R.calc_date || '—');
      $('#iRotHead').textContent = R.headline || '—';
      $('#iRotStages').innerHTML = (R.stages || []).map(function (s) {
        var on = s.label === R.stage_label;
        return '<div class="' + (on ? 'on' : '') + '">' + esc(s.label) + '<b>' + num(s.rot_mean, 3) + '</b>n=' + s.n + '</div>';
      }).join('');
      $('#iRotStat').innerHTML = '<b>当前</b>：领涨 ' + esc(R.leader || '—') + '（20 日 ' + pct(R.leader_ret20) + '），已连续 ' +
        (R.duration || '—') + ' 天 → ' + esc(R.stage_name || '—') + '。<br><b>统计</b>：Spearman IC = ' + num(R.ic, 3) +
        '（训练 ' + num(R.ic_train, 3) + ' / 测试 ' + num(R.ic_test, 3) + '）· 样本 n=' + (R.n_ind || '—') +
        ' 个领涨行业，其中 ' + (R.n_ind_pos || '—') + ' 个为正。' + esc(R.scope || '');
      $('#iRotCaveat').innerHTML = '<b>局限</b>：' + esc(R.caveat || '');
      $('#iRotCannot').innerHTML = '<b>不能做什么</b>：' + esc(R.cannot || '') + ' 与未来 60 日收益的 IC = ' + num(R.ret60_ic, 3) + '。';
      var stages = R.stages || [];
      CH.mount('#i-rot', {
        type: 'bars', title: '领涨持续天数 → 之后 60 日行业排名洗牌程度',
        subtitle: 'rot_mean 越大 = 之后行业排名越容易洗牌（不是收益）',
        height: 300, values: stages.map(function (s) { return s.rot_mean; }),
        labels: stages.map(function (s) { return s.label; }), showValues: true,
        color: function (v, i) { return stages[i].label === R.stage_label ? 'var(--accent)' : mk(i + 2); },
        yfmt: function (v) { return num(v, 2); }, vfmt: function (v) { return num(v, 3); },
        tip: function (i) {
          var s = stages[i];
          return '<div class="th">' + esc(s.label) + '</div>' +
            '<div class="tr"><span class="lbl">样本</span><b>' + s.n + ' 段</b></div>' +
            '<div class="tr"><span class="lbl">排名洗牌均值</span><b>' + num(s.rot_mean, 3) + '</b></div>' +
            '<div class="tr"><span class="lbl">未来60日收益均值</span><b>' + pct(s.ret60_mean) + '</b></div>';
        },
        source: R.source || 'A 股日线面板 + 申万一级行业映射', asof: R.calc_date,
        scope: 'i_leader_dur / rot60 · 2019-01-02 ~ ' + (R.calc_date || '—'),
        note: '这是「排名是否容易洗牌」的描述，不是收益预测；IC 只有 ' + num(R.ic, 3) + '，属弱信号。'
      });
    }

    /* ---------- 05 成分股 ---------- */
    function loadStocks() {
      var d = cur();
      var my = ++stocksSeq;   // 快速切行业时只认最后一次响应
      $('#iStocksTitle').textContent = d.name + ' · 涨幅前 10';
      $('#iStocksMeta').textContent = '读取中…';
      get('/api/sector_stocks?name=' + encodeURIComponent(d.name) + '&n=10').then(function (J) {
        if (my !== stocksSeq) return;
        if (!J || !J.ok) { fail('#iStocks', (J && J.reason) || '成分股快照暂不可用'); $('#iStocksMeta').textContent = '暂不可用'; return; }
        var rows = J.rows || [];
        $('#iStocksMeta').textContent = '今日快照 · ' + J.n + ' 只成分股';
        $('#iStocksSub').textContent = '今日盘中快照（不是收盘价）· 点股票名进入个股交易台 · 共 ' + J.n + ' 只';
        UI.table('#iStocks', [
          { key: 'name', label: '股票', fmt: function (v, r) { return '<a href="/stock/?code=' + encodeURIComponent(r.code || '') + '">' + esc(v) + '</a>'; } },
          { key: 'code', label: '代码' }, { key: 'pct', label: '涨跌', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
          { key: 'price', label: '价格' }, { key: 'amount_yi', label: '成交额(亿)' }
        ], rows.map(function (r) { return { name: r.name, code: r.code, pct: r.pct, price: num(r.price, 2), amount_yi: num(r.amount_yi, 2) }; }),
          d.name + ' · 涨幅前 ' + rows.length + '（今日快照，非收盘价）');
      });
    }

    /* ---------- 切换：一律 setData ---------- */
    function selectIndustry(code) {
      if (!BYCODE[code] || code === state.key) return;
      state.key = code;
      refreshIndustry();
    }
    function refreshIndustry() {
      var S = state.charts;
      S.rel.setData(relSpec());
      S.pe.setData(valSpec('pe'));
      S.pb.setData(valSpec('pb'));
      S.pctl.setData(pctlSpec());
      renderVal(); renderCov(); loadStocks();
      document.body.dataset.indKey = state.key;
      document.body.dataset.indName = cur().name;
    }
    function refreshVal() {
      var S = state.charts;
      S.pe.setData(valSpec('pe'));
      S.pb.setData(valSpec('pb'));
      S.pctl.setData(pctlSpec());
      renderVal(); renderCov();
      document.body.dataset.indMetric = state.metric;
      document.body.dataset.indWin = state.win;
    }

    /* 首次 mount：7 个实例，此后只 setData */
    state.charts.heat = CH.mount('#i-heat', heatSpec('today'));
    state.charts.rank = CH.mount('#i-rank', rankSpec());
    state.charts.rel = CH.mount('#i-rel', relSpec());
    state.charts.pe = CH.mount('#i-pe', valSpec('pe'));
    state.charts.pb = CH.mount('#i-pb', valSpec('pb'));
    state.charts.pctl = CH.mount('#i-pctl', pctlSpec());
    renderRank('today'); renderEq(); renderRot();
    renderVal(); renderCov(); loadStocks();

    UI.seg('#iMode', MODES, function (k) {
      state.mode = k;
      state.charts.heat.setData(heatSpec(k));
      renderRank(k);
      document.body.dataset.indMode = k;
    }, 'today');
    UI.seg('#iRankWin', RANK_RANGE.map(function (o) { return { key: o.key, label: o.label }; }),
      function (k) { state.charts.rank.setRange(k); }, '24w');
    UI.seg('#iMetric', METRICS.map(function (m) { return { key: m.key, label: m.label }; }),
      function (k) { state.metric = k; refreshVal(); }, 'pe');
    UI.seg('#iWin', WINS.map(function (w) {
      var short = isFinite(w.n) && w.n > N;
      return { key: w.key, label: w.label, disabled: short,
               title: short ? '历史不足：可用 ' + N + ' 个交易日，该窗口需要 ' + w.n + ' 个' : '' };
    }), function (k) { state.win = k; refreshVal(); }, '3y');

    document.body.dataset.indMode = 'today';
    document.body.dataset.indMetric = 'pe';
    document.body.dataset.indWin = '3y';
    document.body.dataset.indKey = state.key;
    document.body.dataset.indName = cur().name;
    document.body.dataset.indReady = '1';
    UI.initGloss();
  }

  function init() {
    Promise.all([
      get('/api/industry_history'), get('/api/industry_heat?mode=today'),
      get('/api/industry_heat?mode=20d'), get('/api/industry_heat?mode=60d'),
      get('/api/today'), get('/api/index_history')
    ]).then(function (r) {
      try { build.apply(null, r); }
      catch (e) {
        console.error('行业页初始化失败', e);
        fail('#i-heat', '初始化失败：' + e.message);
        document.body.dataset.indReady = '0';
      }
    });
  }

  global.Atlas.ready(init);
})(window);
