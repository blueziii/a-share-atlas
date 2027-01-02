/* ==========================================================================
   A股图鉴 · v4 正式前端 — 历史走势研究（Step 3 第 5 页，原形态对比核心研究台）
   数据：/compare/api/stocks | overview | analog | trend（旧接口零改动）
   约定：页面只整理 spec；选窗复用组件层 zoom 框选；区间带用组件 bands 能力。
   边界：不预测方向、不给涨跌概率；回放/档案/更新/CSV 仍在旧 /compare/（下一轮迁移）。
   ========================================================================== */
(function (global) {
  'use strict';

  var CH = global.AtlasChart, UI = global.AtlasUI;
  var $ = UI.$, $$ = UI.$$, esc = UI.esc;
  var API = '/compare/api';

  function finite(v) { return v !== null && v !== undefined && isFinite(v); }
  function num(v, d) { return finite(v) ? Number(v).toFixed(d === undefined ? 2 : d) : '—'; }
  function pct(v) { return finite(v) ? (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%' : '—'; }
  function cls(v) { return !finite(v) ? 'flat' : v > 0 ? 'up' : v < 0 ? 'down' : 'flat'; }
  function mk(i) { return 'var(--mark-' + (i % 8 + 1) + ')'; }
  function dstr(s) { return String(s || '').slice(0, 10); }
  function fail(sel, msg) { var e = $(sel); if (e) e.innerHTML = '<div class="ui-empty">' + esc(msg || '数据暂不可用') + '</div>'; }
  function get(p) {
    return fetch(p, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).catch(function (e) { return { ok: false, error: String(e) }; });
  }
  var PERIODS = [{ key: 'd', label: '日线' }, { key: 'w', label: '周线' }, { key: 'm', label: '月线' }];
  var PCN = { d: '日线', w: '周线', m: '月线' };
  var UNIT = { d: '天', w: '周', m: '月' };
  var LENS = [10, 20, 40, 60];

  function build() {
    var Q = global.ATLAS_PATTERNS_Q || {};
    var ovSeq = 0, studySeq = 0, replaySeq = 0;   // 请求序号守卫：快速切换时只认最后一次响应
    var state = {
      period: (Q.period === 'd' || Q.period === 'm') ? Q.period : 'w',
      code: Q.code || 'sh600519', name: '', H: 0, L: 0,
      sel: { i0: 0, i1: 0 }, T: 0, panel: null, stocks: [], charts: {},
      bandView: 'merge', trend: null, lastAnalog: null,
      pro: false, back: 10
    };
    try { state.pro = localStorage.getItem('atlas3-pro') === '1'; } catch (e) {}
    $('#pPro').addEventListener('click', function () { setPro(!state.pro); });
    $('#pCsv').addEventListener('click', exportCsv);
    $('#pSave').addEventListener('click', saveStudy);
    $('#pArchive').addEventListener('click', openDrawer);
    $('#pDrawerClose').addEventListener('click', closeDrawer);
    $('#pScrim').addEventListener('click', closeDrawer);
    $('#pUpdOne').addEventListener('click', function () { startUpdate(false); });
    $('#pUpdAll').addEventListener('click', function () { startUpdate(true); });
    $('#pBack').addEventListener('change', function () { state.back = parseInt(this.value, 10) || 10; loadReplay(); });
    renderArchive();
    setPro(state.pro);
    UI.seg('#pBandView', [{ key: 'merge', label: '合并走势 + 区间' }, { key: 'rel', label: '仅未来相对%' }],
      function (k) { state.bandView = k; drawBand(); }, 'merge');

    /* ---------- 工具条 ---------- */
    UI.seg('#pPeriod', PERIODS, function (k) { state.period = k; loadOverview(); }, state.period);
    $('#pH').addEventListener('change', function () {
      state.H = parseInt(this.value, 10) || state.H;
      syncSelUI(); runStudy();
    });
    $('#pPrev').addEventListener('click', function () { moveSel(-1); });
    $('#pNext').addEventListener('click', function () { moveSel(1); });
    $('#pQ').addEventListener('input', function () { renderSug(this.value.trim()); });
    $('#pQ').addEventListener('keydown', function (ev) {
      if (ev.key !== 'Enter') return;
      var v = this.value.trim(); if (!v) return;
      var hit = state.stocks.filter(function (s) { return s.code.indexOf(v) >= 0 || (s.name || '').indexOf(v) >= 0; })[0];
      if (hit) choose(hit); else UI.toast('未找到「' + v + '」，试试代码如 600519');
    });

    function renderSug(q) {
      var box = $('#pSug');
      if (!q) { box.style.display = 'none'; box.innerHTML = ''; return; }
      var hits = state.stocks.filter(function (s) {
        return s.code.indexOf(q) >= 0 || (s.name || '').indexOf(q) >= 0;
      }).slice(0, 8);
      if (!hits.length) { box.style.display = 'none'; return; }
      box.style.display = 'block';
      box.innerHTML = hits.map(function (s) {
        return '<li role="option" data-code="' + esc(s.code) + '" style="padding:6px 8px;cursor:pointer;border-bottom:1px solid var(--line-2);font-size:12.5px">' +
          '<b>' + esc(s.name || s.code) + '</b> <span style="color:var(--ink-4);font-family:var(--num)">' + esc(s.code) + '</span></li>';
      }).join('');
      $$('#pSug li').forEach(function (li) {
        li.addEventListener('click', function () {
          var s = state.stocks.filter(function (x) { return x.code === li.dataset.code; })[0];
          if (s) choose(s);
        });
      });
    }
    function choose(s) {
      state.code = s.code; state.name = s.name || s.code;
      $('#pQ').value = ''; $('#pSug').style.display = 'none';
      loadOverview();
    }

    /* ---------- 面板与选窗 ---------- */
    function loadOverview() {
      var my = ++ovSeq;
      var reqPeriod = state.period, reqCode = state.code;   // 周期按钮已先行更新 state，捕获请求时口径
      $('#pCur').textContent = state.code;
      get(API + '/overview?period=' + reqPeriod + '&code=' + encodeURIComponent(reqCode)).then(function (O) {
        if (my !== ovSeq) return;   // 已切股/切周期，丢弃旧响应
        if (!O || O.error || !(O.dates || []).length) { fail('#p-kline', (O && O.error) || '面板暂不可用'); return; }
        state.panel = O; state.T = O.T; state.name = O.name || state.code;
        state.H = parseInt(Q.H, 10) || O.defaultH;
        state.L = parseInt(Q.L, 10) || O.defaultL;
        var i1 = parseInt(Q.i1, 10);
        if (!finite(i1) || i1 < 0 || i1 >= O.T) i1 = O.T - 1;
        state.sel = { i1: i1, i0: Math.max(0, i1 - state.L + 1) };
        state.L = state.sel.i1 - state.sel.i0 + 1;
        Q.i1 = ''; Q.L = ''; Q.H = '';   // 深链只用一次
        $('#pPeriodCn').textContent = PCN[reqPeriod] + ' · ' + O.T + ' 根';
        $('#pAsOf').textContent = O.last || '—';
        $('#pCur').textContent = state.name + ' ' + state.code;
        $('#pUniverse').textContent = 'A 股 + 美股 · ' + PCN[reqPeriod];
        var chip = $('#asofChip'); if (chip) chip.textContent = '面板截至 ' + (O.last || '—');
        var rail = $('#railStatus'); if (rail) rail.textContent = state.name + ' · ' + state.code + ' · ' + PCN[reqPeriod];
        // H 选项
        $('#pH').innerHTML = (O.horizons || [state.H]).map(function (h) {
          return '<option value="' + h + '"' + (h === state.H ? ' selected' : '') + '>' + h + ' ' + UNIT[reqPeriod] + '</option>';
        }).join('');
        // 快捷 L
        UI.seg('#pLens', LENS.map(function (l) { return { key: String(l), label: l + UNIT[reqPeriod] }; }),
          function (k) { setLens(parseInt(k, 10)); }, String(state.L));
        mountKline();
        syncSelUI();
        runStudy();
      });
    }
    function klineSpec() {
      var O = state.panel;
      return {
        type: 'kline', title: state.name + ' · ' + PCN[state.period] + '（框选 = 选窗）',
        subtitle: '按住左右拖拽框选一段走势作为比对模板 · 窗口终点之后看未来 H 期',
        height: 420, dates: O.dates, o: O.o, h: O.h, l: O.l, c: O.c, v: O.v,
        sub: 'none', zoom: true, legend: false,
        range: { options: [{ key: 'all', label: '全部', n: Infinity }], default: 'all' },
        source: 'A 股 + 美股历史面板', asof: O.last,
        scope: PCN[state.period] + ' · ' + O.T + ' 根 · 不复权',
        note: '框选窗口即选窗（复用组件缩放交互）；选窗改变会重新请求相似与区间。'
      };
    }
    function mountKline() {
      if (state.charts.kline) state.charts.kline.destroy();
      state.charts.kline = CH.mount('#p-kline', klineSpec());
      // 框选 = 选窗：pointerup 后读组件 zoom 状态
      $('#p-kline .chart-canvas-wrap').addEventListener('pointerup', function () {
        setTimeout(function () {
          var z = state.charts.kline.state.zoom;
          if (!z) return;
          var i0 = z[0], i1 = z[1] - 1;
          if (i1 - i0 + 1 < 8) return;
          state.sel = { i0: i0, i1: i1 }; state.L = i1 - i0 + 1;
          syncSelUI(); runStudy();
        }, 0);
      });
      zoomToSel();
    }
    function zoomToSel() {
      var c = state.charts.kline; if (!c) return;
      c.zoomTo(state.sel.i0, state.sel.i1 + 1);
    }
    function setLens(l) {
      state.L = l;
      state.sel.i0 = Math.max(0, state.sel.i1 - l + 1);
      state.L = state.sel.i1 - state.sel.i0 + 1;
      zoomToSel(); syncSelUI(); runStudy();
    }
    function moveSel(d) {
      var i1 = Math.min(state.T - 1, Math.max(state.L - 1, state.sel.i1 + d));
      state.sel = { i1: i1, i0: Math.max(0, i1 - state.L + 1) };
      zoomToSel(); syncSelUI(); runStudy();
    }
    function syncSelUI() {
      var O = state.panel || {};
      $('#pSelInfo').textContent = '选窗 ' + (state.sel.i0 + 1) + '–' + (state.sel.i1 + 1) + ' / ' + state.T +
        ' · L=' + state.L + UNIT[state.period] + ' · H=' + state.H + UNIT[state.period];
      $('#pPickBadge').textContent = (O.dates || [])[state.sel.i0] + ' → ' + (O.dates || [])[state.sel.i1];
      $$('#pLens button').forEach(function (b) { b.classList.toggle('on', parseInt(b.dataset.v, 10) === state.L); });
      document.body.dataset.patSel = state.sel.i0 + '-' + state.sel.i1;
      document.body.dataset.patL = String(state.L);
      document.body.dataset.patH = String(state.H);
    }

    /* ---------- 研究请求 ---------- */
    function runStudy() {
      var s = state.sel, my = ++studySeq;
      $('#pMatchMeta').textContent = '计算中…';
      Promise.all([
        get(API + '/analog?period=' + state.period + '&code=' + encodeURIComponent(state.code) +
            '&i0=' + s.i0 + '&i1=' + s.i1 + '&H=' + state.H),
        get(API + '/trend?period=' + state.period + '&code=' + encodeURIComponent(state.code) +
            '&i1=' + s.i1 + '&L=' + state.L + '&H=' + state.H)
      ]).then(function (r) {
        if (my !== studySeq) return;   // 选窗/参数已再次变化，丢弃旧结果
        renderStudy(r[0], r[1]);
      });
    }

    function destroySparks() {
      CH.registry().slice().forEach(function (i) {
        if (i.spec.type === 'spark' && i.host.closest('#pMatches')) i.destroy();
      });
    }
    function renderStudy(A, T) {
      state.lastAnalog = A;
      loadReplay();
      if (state.pro) loadTrack();
      if (!A || A.error || !(A.matches || []).length) {
        fail('#pMatches', (A && A.error) || '相似片段暂不可用');
        $('#pMatchMeta').textContent = '暂不可用';
      } else {
        $('#pMatchMeta').textContent = '候选 ' + (A.n_cand || 0).toLocaleString() + ' → 保留 ' + (A.n_kept || 0) + ' → top ' + A.matches.length;
        destroySparks();
        $('#pMatches').innerHTML = A.matches.map(function (m, k) {
          var d = m.dims || {};
          return '<div class="match-row" data-k="' + k + '" style="display:grid;grid-template-columns:minmax(0,1.3fr) 90px minmax(0,1fr) 70px;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line-2);font-size:12px">' +
            '<div><b>' + esc(m.name || m.code) + '</b> <span style="color:var(--ink-4)">' + esc(m.code) + ' · ' + (m.market === 'us' ? '美股' : 'A股') + '</span>' +
            '<div style="color:var(--ink-4);font-size:10.5px">' + esc(m.end || '') + ' → ' + esc(m.as_of || '') + ' · score ' + num(m.score, 3) + '</div>' +
            '<div style="color:var(--ink-4);font-size:10.5px">六维 ' + ['price', 'vol', 'amp', 'macd', 'kdj', 'mkt'].map(function (kk) { return kk + ' ' + num(d[kk], 2); }).join(' / ') + '</div></div>' +
            '<div class="spark" data-spark="' + k + '" style="height:34px"></div>' +
            '<div style="font-family:var(--num)">后续 <b class="' + cls(m.fwd_ret_pct) + '">' + pct(m.fwd_ret_pct) + '</b>' +
            '<div style="color:var(--ink-4);font-size:10.5px">峰 ' + pct(m.fwd_peak_pct) + ' / 撤 ' + pct(m.fwd_mdd_pct) + '</div></div>' +
            '<div style="text-align:right"><a class="btn ghost" style="padding:2px 7px;font-size:11px" href="/stock/?code=' + encodeURIComponent(m.code || '') + '">看股</a></div>' +
            '</div>';
        }).join('');
        $$('#pMatches [data-spark]').forEach(function (box) {
          var m = A.matches[parseInt(box.dataset.spark, 10)];
          CH.mount(box, { type: 'spark', values: m.fwd_path || [], height: 34, dot: true,
                          color: mk(parseInt(box.dataset.spark, 10)), zoom: false, legend: false });
        });
        // 全市场扫描
        var scan = A.scan || [];
        UI.table('#pScan', [
          { key: 'name', label: '标的' }, { key: 'code', label: '代码' },
          { key: 'score', label: '相似度', fmt: function (v) { return num(v, 3); } },
          { key: 'chg_pct', label: '窗口涨跌', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } }
        ], scan.map(function (s) { return { name: s.name || s.code, code: s.code, score: s.score, chg_pct: s.chg_pct }; }),
          '全市场扫描 top ' + scan.length + ' · 只列相似度，不构成推荐');
        renderRisk(A.risk || {});
        renderCtx(A);
      }
      renderBand(T);
      document.body.dataset.patReady = '1';
    }

    /* ---------- 03 区间带：合并图（历史+未来）/ 仅未来相对% ---------- */
    function renderBand(T) {
      state.trend = T;
      drawBand();
    }
    function drawBand() {
      var T = state.trend;
      if (!T || T.error || !T.band || !(T.band.points || []).length) { fail('#p-band', (T && T.error) || '区间暂不可用'); return; }
      var B = T.band, P = T.path || {}, base = B.price;
      var steps = B.points.map(function (p) { return p.step; });
      function rel(v) { return finite(v) && base ? +((v / base - 1) * 100).toFixed(2) : null; }
      var hiAbs = B.points.map(function (p) { return p.hi; });
      var loAbs = B.points.map(function (p) { return p.lo; });
      var medAbs = (P.main || []).map(function (p) { return p.price; });
      var alts = (P.alts || []).slice(0, 3);
      var hi = hiAbs.map(rel), lo = loAbs.map(rel), med = medAbs.map(rel);
      var merge = state.bandView === 'merge' && state.panel;
      var spec;
      if (merge) {
        /* 合并图：左 = 选窗已发生收盘，右 = 未来可能路径 + 80% 区间（同一时间轴、绝对价格） */
        var O = state.panel, s = state.sel;
        var histC = (O.c || []).slice(s.i0, s.i1 + 1), histD = (O.dates || []).slice(s.i0, s.i1 + 1);
        var L = histC.length, Hn = B.horizon, N = L + Hn;
        var xs = [], xl = [];
        for (var i = 0; i < L; i++) { xs.push(i); xl.push(String(histD[i] || '').slice(5)); }
        for (var k = 1; k <= Hn; k++) { xs.push(L - 1 + k); xl.push('+' + k); }
        function fut(arr) {
          var out = new Array(N).fill(null);
          out[L - 1] = base;
          (arr || []).forEach(function (v, q) { if (q < Hn) out[L + q] = v; });
          return out;
        }
        var ss = [{ name: '选窗收盘（已发生）', color: mk(0), width: 1.8, area: true, areaOpacity: .08,
                    values: histC.concat(new Array(Hn).fill(null)) },
                  { name: 'medoid（最典型·紫）', color: 'var(--violet)', width: 2.2, values: fut(medAbs) }];
        alts.forEach(function (a, q) {
          ss.push({ name: '备选 ' + (q + 1), color: mk(q + 4), width: 1, opacity: .55, dash: '4 3',
                    values: fut((a || []).map(function (p) { return p.price; })) });
        });
        spec = {
          type: 'line', title: state.name + ' · 选窗走势 + 未来 ' + Hn + ' ' + UNIT[state.period] + ' 可能路径与 80% 区间',
          subtitle: '左半 = 已发生收盘 · 右半阴影 = 80% 参考区间 · 紫线 = medoid · 灰虚线 = 备选 · 不是预测',
          height: 360, x: xs, xLabels: xl, xTicks: 9,
          series: ss, bands: [{ hi: fut(hiAbs), lo: fut(loAbs), color: 'var(--violet)', opacity: .12 }],
          hlines: [{ value: base, label: '现价 ' + num(base, 2) + ' · 区间轴' }],
          vbands: [{ from: L - 1, to: N - 1, color: 'var(--ink-4)', opacity: .05 }],
          yLeft: { fmt: function (v) { return num(v, 0); }, ticks: 5 },
          legend: true, zoom: true, endLabels: true,
          tip: function (j, vx, a) {
            var k = a + j;
            if (k < L) {
              return '<div class="th">' + esc(histD[k] || '') + '（已发生）</div>' +
                '<div class="tr"><span class="lbl">收盘</span><b>' + num(histC[k], 2) + '</b></div>';
            }
            var q = k - L, st = steps[q];
            return '<div class="th">+' + st + ' ' + UNIT[state.period] + '（参考）</div>' +
              '<div class="tr"><span class="lbl">区间上界</span><b>' + num(hiAbs[q], 2) + ' / ' + pct(hi[q]) + '</b></div>' +
              '<div class="tr"><span class="lbl">区间下界</span><b>' + num(loAbs[q], 2) + ' / ' + pct(lo[q]) + '</b></div>' +
              '<div class="tr"><span class="lbl"><span class="sw" style="background:var(--violet)"></span>medoid</span><b>' + num(medAbs[q], 2) + ' / ' + pct(med[q]) + '</b></div>';
          },
          source: '历史面板 + 相似片段后续路径统计', asof: B.as_of,
          scope: '名义 ' + num(B.nominal_cov, 0) + '% · 实测覆盖 ' + num(B.measured_cov_pct, 1) + '% · ' + (P.n_scen || 0) + ' 条路径',
          missingNote: '历史 / 未来为视图拼接分段（非数据缺口）；真实缺口不补零、不连线',
          note: '右半是「已经发生」的相似后续路径的分位带与典型路径，不是预测；实测覆盖率与名义 80% 可能不同，区间外仍可能发生。'
        };
      } else {
        var ss2 = [{ name: 'medoid（最典型·紫）', color: 'var(--violet)', width: 2.2, values: med }];
        alts.forEach(function (a, q) {
          ss2.push({ name: '备选 ' + (q + 1), color: mk(q + 4), width: 1, opacity: .55, dash: '4 3',
                     values: (a || []).map(function (p) { return rel(p.price); }) });
        });
        spec = {
          type: 'line', title: '未来 ' + B.horizon + ' ' + UNIT[state.period] + ' · 80% 参考区间（相对选窗终点 %）',
          subtitle: '阴影 = 相似片段后续路径分位带 · 紫线 = medoid · 灰虚线 = 备选路径',
          height: 320, x: steps, xLabels: steps.map(function (s) { return '+' + s; }), xTicks: 8,
          series: ss2, bands: [{ hi: hi, lo: lo, color: 'var(--violet)', opacity: .12 }],
          hlines: [{ value: 0, label: '选窗终点 0%' }],
          yLeft: { fmt: function (v) { return num(v, 0) + '%'; }, ticks: 5 },
          legend: true, zoom: true, endLabels: true,
          tip: function (j, vx, a) {
            var k = a + j;
            return '<div class="th">+' + steps[k] + ' ' + UNIT[state.period] + '</div>' +
              '<div class="tr"><span class="lbl">区间上界</span><b>' + pct(hi[k]) + '</b></div>' +
              '<div class="tr"><span class="lbl">区间下界</span><b>' + pct(lo[k]) + '</b></div>' +
              '<div class="tr"><span class="lbl"><span class="sw" style="background:var(--violet)"></span>medoid</span><b>' + pct(med[k]) + '</b></div>';
          },
          source: '相似片段后续路径统计', asof: B.as_of,
          scope: '名义 ' + num(B.nominal_cov, 0) + '% · 实测覆盖 ' + num(B.measured_cov_pct, 1) + '% · ' + (P.n_scen || 0) + ' 条路径',
          note: '区间是「已经发生」的相似后续路径的分位带，不是预测；实测覆盖率与名义 80% 可能不同。'
        };
      }
      if (state.charts.band) state.charts.band.setData(spec);
      else state.charts.band = CH.mount('#p-band', spec);
      document.body.dataset.patBandView = state.bandView;
      $('#pBandBadge').textContent = '名义 ' + num(B.nominal_cov, 0) + '% · 实测 ' + num(B.measured_cov_pct, 1) + '%';
      $('#pBandStats').innerHTML =
        '<div><span>名义覆盖率</span><b>' + num(B.nominal_cov, 0) + '%</b></div>' +
        '<div><span>实测覆盖率</span><b>' + num(B.measured_cov_pct, 1) + '%</b></div>' +
        '<div><span>路径数</span><b>' + (P.n_scen || 0) + '</b></div>' +
        '<div><span>σ（单期）</span><b>' + num(B.sigma_pct, 2) + '%</b></div>' +
        '<div><span>medoid 索引</span><b>' + (P.medoid_index === undefined ? '—' : P.medoid_index) + '</b></div>' +
        '<div><span>终点价</span><b>' + num(base, 2) + '</b></div>';
      $('#pBandNote').innerHTML = '<b>怎么读</b>：阴影上下界是相似片段后续 ' + B.horizon + ' ' + UNIT[state.period] +
        ' 的分位区间（名义 ' + num(B.nominal_cov, 0) + '%，实测 ' + num(B.measured_cov_pct, 1) + '%）；紫线是最典型路径（medoid）。' +
        '<b>它只描述历史上相似之后发生过什么，不预测这次会怎么走</b>；区间外仍可能发生。';
    }

    /* ---------- 04 风险 ---------- */
    function renderRisk(R) {
      var m1 = R.mdd1 || {}, m2 = R.mdd2 || {};
      var vals = [m1.p10, m1.p50, m1.p90, m2.p10, m2.p50, m2.p90];
      var labels = ['回撤1 p10', '回撤1 p50', '回撤1 p90', '回撤2 p10', '回撤2 p50', '回撤2 p90'];
      if (state.charts.risk) state.charts.risk.destroy();
      state.charts.risk = CH.mount('#p-risk', {
        type: 'bars', title: '后续 ' + state.H + ' ' + UNIT[state.period] + ' · 最大回撤分位（%）',
        subtitle: '两段最大回撤的 p10 / p50 / p90 · 只描述已实现风险',
        height: 300, values: vals, labels: labels, showValues: true,
        color: function (v) { return v >= 0 ? 'var(--up)' : 'var(--down)'; },
        yfmt: function (v) { return num(v, 0) + '%'; }, vfmt: function (v) { return num(v, 1); },
        tip: function (i) {
          return '<div class="th">' + esc(labels[i]) + '</div>' +
            '<div class="tr"><span class="lbl">分位值</span><b>' + pct(vals[i]) + '</b></div>';
        },
        source: '相似片段后续路径统计', asof: (state.panel || {}).last,
        scope: '样本 ' + (R.n_windows || 0) + ' 段 · ' + (R.enough ? '样本充足' : '样本不足'),
        note: '回撤分位来自已经发生的相似后续路径，不是风险评级，也不保证这次落在区间内。'
      });
      $('#pRiskBadge').textContent = (R.enough ? '样本充足' : '样本不足') + ' · ' + (R.n_windows || 0) + ' 段';
      $('#pRiskSub').textContent = '单期波动与样本量 · 样本不足时不给分位';
      $('#pRiskStats').innerHTML =
        '<div><span>σ（单期）</span><b>' + num(R.sigma_pct, 2) + '%</b></div>' +
        '<div><span>波动 p50</span><b>' + num(R.vol_p50, 1) + '%</b></div>' +
        '<div><span>波动当前</span><b>' + num(R.vol_pct, 1) + '%</b></div>' +
        '<div><span>样本段数</span><b>' + (R.n_windows || 0) + '</b></div>' +
        '<div><span>回撤1 p50</span><b class="' + cls(m1.p50) + '">' + pct(m1.p50) + '</b></div>' +
        '<div><span>回撤2 p50</span><b class="' + cls(m2.p50) + '">' + pct(m2.p50) + '</b></div>';
    }

    /* ---------- 05 多周期 / 行业 ---------- */
    function renderCtx(A) {
      var mtf = A.mtf || {}, ind = A.industry || {};
      $('#pCtxBadge').textContent = '截至 ' + (mtf.as_of || '—');
      $('#pMtfVerdict').textContent = (mtf.verdict || '只说明当前处在什么位置') + ' · 不预测转折';
      UI.table('#pMtf', [
        { key: 'label', label: '周期' }, { key: 'bars', label: '根数' },
        { key: 'pos_pct', label: '位置%', fmt: function (v) { return num(v, 1) + '%'; } },
        { key: 'ret_pct', label: '收益', fmt: function (v) { return '<span class="' + cls(v) + '">' + pct(v) + '</span>'; } },
        { key: 'trend', label: '趋势' }
      ], (mtf.items || []).map(function (it) {
        return { label: it.label, bars: it.bars, pos_pct: it.pos_pct, ret_pct: it.ret_pct, trend: it.trend };
      }), '多周期位置 · 只说明位置，不预测转折');
      $('#pIndSub').textContent = (ind.sw1 || '—') + ' / ' + (ind.sw2 || '—') + ' · 同窗口 ' + (ind.window || state.L) + UNIT[state.period];
      $('#pIndStats').innerHTML =
        '<div><span>行业收益</span><b class="' + cls(ind.ret_pct) + '">' + pct(ind.ret_pct) + '</b></div>' +
        '<div><span>个股收益</span><b class="' + cls(ind.pct) + '">' + pct(ind.pct) + '</b></div>' +
        '<div><span>行业内排名</span><b>' + (ind.rank || '—') + ' / ' + (ind.n || '—') + '</b></div>' +
        '<div><span>行业均值</span><b>' + pct(ind.ind_avg_pct) + '</b></div>' +
        '<div><span>行业中位</span><b>' + pct(ind.ind_median_pct) + '</b></div>' +
        '<div><span>可用</span><b>' + (ind.available ? '是' : '否') + '</b></div>';
      $('#pIndNote').textContent = ind.available ? '申万行业映射 · 同窗口收益对比' : '行业映射暂缺';
    }

    /* ---------- 06 回放 ---------- */
    function loadReplay() {
      var my = ++replaySeq;
      var backs = [5, 10, 20, 40];
      $('#pBack').innerHTML = backs.map(function (b) {
        return '<option value="' + b + '"' + (b === state.back ? ' selected' : '') + '>回看 ' + b + ' ' + UNIT[state.period] + '</option>';
      }).join('');
      get(API + '/replay?period=' + state.period + '&code=' + encodeURIComponent(state.code) +
          '&i1=' + state.sel.i1 + '&back=' + state.back + '&H=' + state.H + '&L=' + state.L).then(function (R) {
        if (my !== replaySeq) return;   // 已有更新的回放请求，丢弃旧响应
        if (!R || R.error || !R.available) {
          fail('#p-replay', (R && R.reason) || '该时点回放暂不可用');
          $('#pReplayBadge').textContent = '暂不可用'; $('#pReplayStats').innerHTML = '';
          return;
        }
        var n = (R.actual || []).length;
        var xs = [], xl = [];
        for (var k = 1; k <= n; k++) { xs.push(k); xl.push('+' + k); }
        if (state.charts.replay) state.charts.replay.destroy();
        state.charts.replay = CH.mount('#p-replay', {
          type: 'line', title: '回放 · ' + R.as_of + ' 时点给出的区间 vs 随后实际（%）',
          subtitle: '阴影 = 当时 80% 区间 · 实线 = 后来实际走势 · 对照检验覆盖率',
          height: 300, x: xs, xLabels: xl, xTicks: 8,
          series: [{ name: '实际走势', color: mk(0), width: 2, values: R.actual || [] }],
          bands: [{ hi: R.band_hi || [], lo: R.band_lo || [], color: 'var(--violet)', opacity: .12 }],
          hlines: [{ value: 0, label: '时点 0%' }],
          yLeft: { fmt: function (v) { return num(v, 0) + '%'; }, ticks: 5 },
          legend: true, zoom: true, endLabels: true,
          tip: function (j, vx, a) {
            var k = a + j;
            return '<div class="th">+' + xs[k] + ' ' + UNIT[state.period] + '</div>' +
              '<div class="tr"><span class="lbl">实际</span><b>' + pct((R.actual || [])[k]) + '</b></div>' +
              '<div class="tr"><span class="lbl">当时区间上界</span><b>' + pct((R.band_hi || [])[k]) + '</b></div>' +
              '<div class="tr"><span class="lbl">当时区间下界</span><b>' + pct((R.band_lo || [])[k]) + '</b></div>';
          },
          source: '历史面板回放', asof: R.as_of,
          scope: '回看 ' + R.back + ' · 看未来 ' + R.horizon + ' · 覆盖 ' + num(R.cover_pct, 1) + '%',
          note: '回放检验「当时区间盖住后来多少实际」，不是预测准确率。'
        });
        $('#pReplayBadge').textContent = '覆盖 ' + num(R.cover_pct, 1) + '% · 可用 ' + (R.avail || 0);
        $('#pReplayStats').innerHTML =
          '<div><span>区间覆盖率</span><b>' + num(R.cover_pct, 1) + '%</b></div>' +
          '<div><span>实际终点</span><b class="' + cls(R.act_end_pct) + '">' + pct(R.act_end_pct) + '</b></div>' +
          '<div><span>MAE（区间中值）</span><b>' + num(R.mae_pred_pt, 2) + ' pt</b></div>' +
          '<div><span>MAE（持平假设）</span><b>' + num(R.mae_flat_pt, 2) + ' pt</b></div>' +
          '<div><span>优于持平假设</span><b>' + (R.better_than_flat ? '是' : '否') + '</b></div>' +
          '<div><span>可用样本</span><b>' + (R.avail || 0) + '</b></div>';
        $('#pReplayNote').innerHTML = '<b>怎么读</b>：' + R.as_of + ' 时点用相似片段给出的 80% 区间，盖住了随后 ' + n +
          ' ' + UNIT[state.period] + '实际走势的 ' + num(R.cover_pct, 1) + '%。' +
          (R.better_than_flat ? '区间中值比「持平假设」误差更小。' : '区间中值并不比「持平假设」更准。') +
          ' <b>这只是覆盖率检验，不是预测准确率，也不给涨跌概率。</b>';
        document.body.dataset.patReplay = '1';
      });
    }

    /* ---------- 07 跟踪汇总（专业） ---------- */
    function loadTrack() {
      var my = studySeq;   // 与触发它的研究请求同代；过期结果不渲染
      get(API + '/track?period=' + state.period + '&H=' + state.H + '&details=1&market=' +
          (state.code.indexOf('us') === 0 ? 'us' : 'cn')).then(function (K) {
        if (my !== studySeq) return;
        if (!K || !K.available) {
          $('#pTrack').innerHTML = '<div class="ui-empty">' + esc((K && K.reason) || '这个档位还没汇总') + '</div>';
          $('#pTrackBadge').textContent = '还没汇总';
          return;
        }
        var rows = K.rows || K.items || [];
        $('#pTrackBadge').textContent = '样本 ' + (K.n || rows.length);
        UI.table('#pTrack', [
          { key: 'label', label: '档位 / 项' }, { key: 'n', label: '样本' },
          { key: 'cover', label: '覆盖率', fmt: function (v) { return finite(v) ? num(v, 1) + '%' : '—'; } },
          { key: 'mae', label: 'MAE', fmt: function (v) { return finite(v) ? num(v, 2) : '—'; } }
        ], rows.map(function (r) {
          return { label: r.label || r.name || r.horizon || '—', n: r.n, cover: r.cover_pct, mae: r.mae_pred_pt };
        }), '跟踪汇总 · 专业口径 · 只描述已实现覆盖与误差');
      });
    }

    /* ---------- 研究档案（localStorage atlas3_patterns） ---------- */
    var K_PAT = 'atlas3_patterns';
    function readArchive() {
      try { var v = JSON.parse(localStorage.getItem(K_PAT) || '[]'); return Array.isArray(v) ? v : []; }
      catch (e) { return []; }
    }
    function writeArchive(list) {
      var ok = true;
      try { localStorage.setItem(K_PAT, JSON.stringify(list)); } catch (e) { ok = false; }
      renderArchive();
      return ok;
    }
    function renderArchive() {
      var list = readArchive();
      $('#pArchiveBadge').textContent = list.length;
      $('#pDrawerCount').textContent = list.length;
      $('#pArchiveList').innerHTML = list.length ? list.map(function (r, i) {
        return '<div style="border:1px solid var(--line);border-radius:6px;padding:10px;margin-bottom:8px">' +
          '<b style="font-size:13px">' + esc(r.name || r.code) + '</b> <span style="color:var(--ink-4);font-size:11px">' + esc(r.code) + ' · ' + esc(r.periodCN || '') + '</span>' +
          '<div style="color:var(--ink-4);font-size:11px;margin:4px 0">选窗 ' + esc(r.sel || '') + ' · L=' + r.L + ' H=' + r.H + ' · ' + esc(r.at || '') + '</div>' +
          '<div style="display:flex;gap:6px"><button type="button" class="btn ghost" data-open="' + i + '" style="padding:2px 8px;font-size:11px">打开</button>' +
          '<button type="button" class="btn ghost" data-del="' + i + '" style="padding:2px 8px;font-size:11px">删除</button></div></div>';
      }).join('') : '<div class="ui-empty">还没有存档 · 点「存档案」保存当前研究</div>';
      $$('#pArchiveList [data-open]').forEach(function (b) {
        b.addEventListener('click', function () {
          var r = readArchive()[parseInt(b.dataset.open, 10)]; if (!r) return;
          state.code = r.code; state.period = r.period || 'w';
          Q.i1 = String(r.i1); Q.L = String(r.L); Q.H = String(r.H);
          closeDrawer(); loadOverview();
        });
      });
      $$('#pArchiveList [data-del]').forEach(function (b) {
        b.addEventListener('click', function () {
          var list = readArchive(); list.splice(parseInt(b.dataset.del, 10), 1);
          if (!writeArchive(list)) UI.toast('删除未持久化（存储空间不足或被浏览器禁用）');
        });
      });
    }
    function openDrawer() { $('#pDrawer').hidden = false; $('#pScrim').hidden = false; $('#pArchive').setAttribute('aria-expanded', 'true'); renderArchive(); }
    function closeDrawer() { $('#pDrawer').hidden = true; $('#pScrim').hidden = true; $('#pArchive').setAttribute('aria-expanded', 'false'); }
    function saveStudy() {
      var list = readArchive();
      list.unshift({
        code: state.code, name: state.name, period: state.period, periodCN: PCN[state.period],
        i0: state.sel.i0, i1: state.sel.i1, L: state.L, H: state.H,
        sel: (state.sel.i0 + 1) + '–' + (state.sel.i1 + 1), at: new Date().toISOString().slice(0, 16).replace('T', ' ')
      });
      var okWrite = writeArchive(list.slice(0, 60));
      UI.toast(okWrite ? '已存入研究档案（本机）' : '保存失败（存储空间不足或被浏览器禁用），档案未持久化');
    }

    /* ---------- CSV 导出 ---------- */
    function exportCsv() {
      var A = state.lastAnalog, T = state.trend;
      if (!A || !(A.matches || []).length) { UI.toast('暂无可导出的相似片段'); return; }
      var lines = ['code,name,market,end,as_of,score,fwd_ret_pct,fwd_peak_pct,fwd_mdd_pct'];
      A.matches.forEach(function (m) {
        lines.push([m.code, '"' + String(m.name || '').replace(/"/g, '""') + '"', m.market, m.end, m.as_of,
                    m.score, m.fwd_ret_pct, m.fwd_peak_pct, m.fwd_mdd_pct].join(','));
      });
      if (T && T.band) {
        lines.push(''); lines.push('step,band_lo,band_hi,medoid');
        var med = (T.path || {}).main || [];
        T.band.points.forEach(function (p, i) {
          lines.push([p.step, p.lo, p.hi, (med[i] || {}).price].join(','));
        });
      }
      var blob = new Blob(['' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'patterns_' + state.code + '_' + state.period + '.csv';
      document.body.appendChild(a); a.click(); a.remove();
      UI.toast('已导出 CSV');
    }

    /* ---------- 数据更新（单只 / 全市场 + 进度） ---------- */
    var updTimer = null, updErr = 0;
    function stopUpdPoll() { if (updTimer) { clearInterval(updTimer); updTimer = null; } }
    window.addEventListener('pagehide', stopUpdPoll);   // 页面卸载清理，避免轮询泄漏
    function updShow(on, title) {
      $('#pUpdPanel').hidden = !on;
      if (title) $('#pUpdTitle').textContent = title;
    }
    function pollStatus() {
      get(API + '/update/status').then(function (S) {
        if (!S || S.error || S.ok === false) {
          // 连续失败 5 次停止轮询并提示，不再无限空转
          if (++updErr >= 5) {
            stopUpdPoll();
            $('#pUpdMsg').textContent = '状态接口连续失败，已停止轮询；可稍后重新点击更新';
          }
          return;
        }
        updErr = 0;
        var pctv = S.pct || S.percent || 0;
        $('#pUpdPct').textContent = num(pctv, 0) + '%';
        $('#pUpdFill').style.width = Math.max(0, Math.min(100, pctv)) + '%';
        $('#pUpdMsg').textContent = S.msg || S.message || S.stage || '进行中…';
        if (S.done || S.running === false) {
          stopUpdPoll();
          $('#pUpdMsg').textContent = (S.msg || '完成') + ' · 重新加载面板';
          setTimeout(function () { updShow(false); loadOverview(); }, 800);
        }
      });
    }
    function startUpdate(all) {
      updShow(true, all ? '更新全市场' : '核对最新');
      $('#pUpdPct').textContent = '0%'; $('#pUpdFill').style.width = '0%'; $('#pUpdMsg').textContent = '提交中…';
      var url = all ? (API + '/update_all?market=' + (state.code.indexOf('us') === 0 ? 'us' : 'cn'))
                    : (API + '/update?code=' + encodeURIComponent(state.code));
      fetch(url, { method: 'POST', credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (J) {
        if (J && J.error) { $('#pUpdMsg').textContent = J.error; return; }
        $('#pUpdMsg').textContent = (J && (J.msg || J.message)) || '已开始…';
        stopUpdPoll();
        updErr = 0;
        updTimer = setInterval(pollStatus, 1500);
        pollStatus();
      }).catch(function (e) { $('#pUpdMsg').textContent = String(e); });
    }

    /* ---------- 专业模式 ---------- */
    function setPro(on) {
      state.pro = on;
      document.body.dataset.pro = on ? '1' : '0';
      $('#pPro').setAttribute('aria-pressed', on ? 'true' : 'false');
      $('#pPro').classList.toggle('on', on);
      $$('.pro-only').forEach(function (el) { el.hidden = !on; });
      try { localStorage.setItem('atlas3-pro', on ? '1' : '0'); } catch (e) {}
      if (on) loadTrack();
    }

    /* ---------- 启动 ---------- */
    get(API + '/stocks?period=' + state.period).then(function (S) {
      state.stocks = (S && (S.stocks || S.rows || S)) || [];
      if (!Array.isArray(state.stocks)) state.stocks = [];
      $('#pHeadPills').innerHTML =
        '<span class="chip accent">A 股 + 美股 · ' + state.stocks.length + ' 只</span>' +
        '<span class="chip">六维相似 · 80% 参考区间</span>' +
        '<span class="chip amber">不预测方向 · 不给涨跌概率</span>' +
        '<span class="chip">回放/档案/更新/CSV 已在本页</span>';
      loadOverview();
    });
    UI.initGloss();
  }

  global.Atlas.ready(build);
})(window);
