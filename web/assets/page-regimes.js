/* ==========================================================================
   A股图鉴 · v4 正式前端 — 历史阶段对比（Step 3 收尾，描述性）
   数据：/api/market_history + /api/today（当前波动档/阈值）
   边界：只回放已实现波动与广度，不给涨跌概率、不预测方向。
   ========================================================================== */
(function (global) {
  'use strict';
  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, esc = UI.esc;
  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function dstr(s) { return String(s || '').slice(0, 10); }
  function fail(sel, msg) { var e = $(sel); if (e) e.innerHTML = '<div class="ui-empty">' + esc(msg || '数据暂不可用') + '</div>'; }
  function get(p) {
    return fetch(p, { credentials: 'same-origin' }).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .catch(function (e) { return { ok: false, error: String(e) }; });
  }
  function bState(up) { if (!finite(up)) return null; return up >= 65 ? '普涨' : up <= 35 ? '普跌' : '中性'; }
  function vGrade(p) { if (!finite(p)) return null; return p < 20 ? '低' : p < 40 ? '偏低' : p < 60 ? '中' : p < 80 ? '偏高' : '高'; }

  function build(MH, T) {
    var dates = (MH && MH.dates) || [], up = (MH && MH.up_ratio) || [], ma = (MH && MH.up_ratio_ma20) || [];
    var vol = (MH && MH.vol20) || [], vp = (MH && MH.vol20_pctl) || [];
    if (!dates.length) { fail('#g-breadth', '面板暂不可用'); return; }
    var N = dates.length;
    var bs = up.map(bState), vg = vp.map(vGrade);
    // 「现在」取最后一个广度与波动分位都有效的交易日（面板末日可能缺快照）
    var nowIdx = N - 1;
    while (nowIdx > 0 && !(finite(up[nowIdx]) && finite(vp[nowIdx]))) nowIdx--;
    var nowB = bs[nowIdx], nowV = vg[nowIdx];
    var pn = MH.panel;
    $('#gPanel').textContent = (pn && typeof pn === 'object') ? (pn.universe || '等权全市场') : (pn || '等权全市场');
    $('#gHist').textContent = dates[0] + ' → ' + dates[N - 1] + ' · ' + N + ' 日';
    var chip = $('#asofChip'); if (chip) chip.textContent = '面板截至 ' + (MH.asof || dates[N - 1] || '—');
    var rail = $('#railStatus'); if (rail) rail.textContent = '阶段对比 · ' + (MH.asof || '—');
    $('#gBreadthNow').textContent = (nowB || '—') + '（' + num(up[nowIdx], 1) + '% · ' + dates[nowIdx] + '）';
    $('#gVolNow').textContent = (nowV || '—') + '（分位 ' + num(vp[nowIdx], 1) + '%）';
    $('#gHeadPills').innerHTML =
      '<span class="chip accent">同阶段 = 广度态 + 波动档都相同</span>' +
      '<span class="chip">只回放已实现波动 / 广度</span>' +
      '<span class="chip amber">不给涨跌概率 · 不预测方向</span>';
    $('#gBreadthBadge').textContent = '65 / 35 经验阈值';
    $('#gVolBadge').textContent = '五档按近 5 年分位';

    CH.mount('#g-breadth', {
      type: 'line', title: '上涨家数占比历史（%）',
      subtitle: '实线 = 当日占比 · 虚线 = 20 日均线 · 水平线 = 65/35 经验阈值',
      height: 300, x: dates, xLabels: dates.map(dstr), xTicks: 7,
      series: [
        { name: '上涨占比', color: mk(0), width: 1.6, values: up },
        { name: '20 日均线', color: mk(3), width: 1.4, dash: '5 4', values: ma }
      ],
      hlines: [{ value: 65, label: '65% 普涨阈值' }, { value: 35, label: '35% 普跌阈值' }],
      yLeft: { min: 0, max: 100, fmt: function (v) { return num(v, 0) + '%'; }, ticks: 5 },
      range: { options: [{ key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 }, { key: 'all', label: '全部', n: Infinity }], default: '3y' },
      legend: true, zoom: true,
      source: 'A 股日线面板', asof: MH.asof, scope: '等权全市场 · 日频',
      note: '65/35 只是描述刻度，不是概率；占比高不代表之后会涨。'
    });
    CH.mount('#g-vol', {
      type: 'line', title: '20 日年化波动率历史（%）+ 近 5 年分位（右轴）',
      subtitle: '描述已实现波动幅度 · 分位高 = 相对自己历史更动荡',
      height: 300, x: dates, xLabels: dates.map(dstr), xTicks: 7,
      series: [
        { name: '20 日波动率', color: mk(2), width: 1.7, values: vol },
        { name: '近 5 年分位（右轴）', color: mk(5), width: 1.3, axis: 'r', values: vp }
      ],
      yLeft: { fmt: function (v) { return num(v, 0) + '%'; }, ticks: 5 },
      yRight: { min: 0, max: 100, fmt: function (v) { return num(v, 0) + '%'; }, ticks: 4 },
      range: { options: [{ key: '1y', label: '近1年', n: 250 }, { key: '3y', label: '近3年', n: 750 }, { key: 'all', label: '全部', n: Infinity }], default: '3y' },
      legend: true, zoom: true,
      source: 'A 股日线面板', asof: MH.asof, scope: '等权全市场 · 20 日年化 · 日频',
      note: '波动档按近 5 年分位五档（<20 低 / <40 偏低 / <60 中 / <80 偏高 / ≥80 高）。'
    });

    /* 同阶段样本 → 之后已实现波动 / 广度 */
    var Hs = [5, 20, 60];
    var like = [];
    for (var i = 20; i < N - 60; i++) if (bs[i] === nowB && vg[i] === nowV) like.push(i);
    function fwdMean(arr, H) {
      var s = 0, n = 0;
      like.forEach(function (i) { var v = arr[i + H]; if (finite(v)) { s += v; n++; } });
      return n ? s / n : null;
    }
    var fwdVol = Hs.map(function (H) { return fwdMean(vol, H); });
    var fwdUp = Hs.map(function (H) { return fwdMean(up, H); });
    $('#gLikeBadge').textContent = '同阶段 ' + like.length + ' 日';
    $('#gLikeSub').textContent = '当前 = ' + (nowB || '—') + ' + 波动' + (nowV || '—') + ' · 历史同阶段 ' + like.length + ' 日';
    CH.mount('#g-fwd', {
      type: 'bars', title: '同阶段之后 · 已实现 20 日波动率均值（%）',
      subtitle: '回看历史上同阶段日子，之后 5/20/60 日的已实现波动 · 不是预测',
      height: 300, values: fwdVol, labels: Hs.map(function (H) { return '+' + H + '日'; }),
      color: function (v, i) { return mk(i + 2); }, showValues: true,
      yfmt: function (v) { return num(v, 0) + '%'; }, vfmt: function (v) { return num(v, 1); },
      tip: function (i) {
        return '<div class="th">+' + Hs[i] + ' 日</div>' +
          '<div class="tr"><span class="lbl">已实现波动均值</span><b>' + num(fwdVol[i], 2) + '%</b></div>' +
          '<div class="tr"><span class="lbl">已实现上涨占比均值</span><b>' + num(fwdUp[i], 1) + '%</b></div>' +
          '<div class="tr"><span class="lbl">样本</span><b>' + like.length + ' 日</b></div>';
      },
      source: 'A 股日线面板 · 同阶段回放', asof: MH.asof,
      scope: '同阶段 ' + like.length + ' 日 · 已实现统计',
      note: '只回放已实现波动与广度；阶段与未来收益关联不稳健，故不回放收益概率。'
    });
    UI.table('#gLikeTable', [
      { key: 'h', label: '之后' }, { key: 'n', label: '样本' },
      { key: 'vol', label: '已实现波动均值', fmt: function (v) { return num(v, 2) + '%'; } },
      { key: 'up', label: '已实现占比均值', fmt: function (v) { return num(v, 1) + '%'; } }
    ], Hs.map(function (H, k) { return { h: '+' + H + ' 日', n: like.length, vol: fwdVol[k], up: fwdUp[k] }; }),
      '同阶段（' + (nowB || '—') + ' + 波动' + (nowV || '—') + '）· 已实现统计 · 非收益概率');
    $('#gLikeNote').innerHTML = '<b>怎么读</b>：历史上与现在同为「' + (nowB || '—') + ' + 波动' + (nowV || '—') + '」的日子共 ' + like.length +
      ' 个；它们之后 5/20/60 日的<b>已实现</b>波动均值见左图。' +
      (like.length < 30 ? '<b>样本偏少（&lt;30），结论不稳，仅作描述。</b>' : '') +
      ' 这只描述「像现在的阶段后来有多动荡」，<b>不预测涨跌、不给概率</b>。';
    document.body.dataset.regimesReady = '1';
    UI.initGloss();
  }

  global.Atlas.ready(function () {
    Promise.all([get('/api/market_history'), get('/api/today')]).then(function (r) {
      try { build(r[0], r[1]); } catch (e) { console.error(e); fail('#g-breadth', '初始化失败：' + e.message); }
    });
  });
})(window);
