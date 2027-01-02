# P5 Step 3 第 2 页验收报告 — 指数估值研究

> 日期：2027-01-02 · 提交：本轮 · 验收方式：Playwright + 本机 Chrome 实测（非文件清单 / 测试数量）
> 页面：`/research/valuation` · 数据：`/api/index_valuation`（乐咕月度）+ `/api/style_pe`（申万日频）
> 结论：**91 / 91 条浏览器断言通过**；全量 Python 回归 **191/191**；原 2A/2B 62/62、2C 76/76、个股 70/70 复跑通过。

## 0. 这轮做了什么

按 `05-后续实施计划.md` 与 `02-页面功能清单.md §3.1`，把 P2 原型 `prototype/valuation.html`（读静态快照 `data/valuation.js`）重建为接真实新数据层的正式页，并**正式注册静态路由**以避免被 `web/app.py` 的 `<path:rest>` 兜底吞掉（上一轮已预告的坑）。

- `web/app.py`：`/research/valuation` 渲染 `valuation.html`；`/research`、`/research/` 301 → 估值页；health 标 `step3-valuation`、pages 增 `valuation`；`_REDIRECTS["/research"]` 由占位 `/` 升级为 `/research/valuation`。
- `layout.html`：侧栏「研究」与移动端 tabbar 由占位改为真实链接。
- `web/templates/valuation.html`：页头 + 01 估值主面板 + 02 风格 PE 对照 + 页脚三栏。
- `web/assets/page-valuation.js`：5 个图表实例全部走同一份 `AtlasChart.mount(spec)`，页面只整理 spec、不写坐标轴。

## 1. 架构是否真正独立 → 通过

| 检查 | 实测 |
|---|---|
| 静态路由优先于兜底 | `/research/valuation` 200 且含 `page-valuation.js` / `data-page="valuation"`；`/research`、`/research/` 301 → `/research/valuation` |
| 资源边界 | 只加载 5 个 `/a/*`（atlas.css / atlas-charts.js / ui.js / app.js / page-valuation.js），`performance` 里**无任何 `/static/`** |
| DOM 独立 | 旧生产页 id（`klineChart` / `tempChart` / `idxChart` / `heatMode` / `styleChart` / `quotePrice`）一个未出现 |
| 旧接口零改动 | `/api/index_valuation`、`/api/style_pe`、`/api/today`、`/api/market_history`、`/api/index_history`、`/stock/api/stock`、`/v4/kit`、`/` 全 ok；`/home` 仍 301 → `/` |
| 导航 | 侧栏与 tabbar 的「研究」都是真实链接，不再是 `data-soon` 占位 |

## 2. 首屏与真实数据 → 通过

- **页头**：数据源「乐咕乐股 legulegu.com」、样本「月度（月末）」、历史「2005-01 起（各指数起点不同）」、主口径「PE(TTM)·整体法」、截至 2026-12-31，4 个状态 pill（含「无 10 年分位：中证2000 / 科创50」）。
- **左侧 7 指数栏**：每条给当前 PE 与 5 年分位（沪深300 12.93 倍 / 75.4%）。
- **控件**：指标 4 档（PE(TTM) / 静态 / 等权 / PB）、分位窗口 3 档（5y / 10y / all）。
- **大数 + 分位尺**：`12.93`、chip「偏高位」、一句话「近 5 年分位 75.4% — 比该窗口内 75.4% 的月份贵、24.6% 便宜」、同期区间 9.61–13.85（最低 2022-10-31 / 最高 2026-04-30），尺标记落在 75.4%。
- **5 年 vs 10 年两箱**：75.4% / 67.5%，各带 20/50/80 分位与样本月数（61 / 120）。
- **横向比较**：7 行哑铃（5 年分位蓝点 / 10 年分位橙点），当前行高亮；**覆盖表 7 行**，中证2000 的 5 年与 10 年、科创50 的 10 年写「历史不足」；警示点名这两个指数；口径定义 7 项。
- **02 节**：4 条申万风格 PE（对数纵轴，日频 6520 点）+ 4 根近 5 年分位柱；明确「来源不同、频率不同、不并线、不与月度分位混算」。

## 3. 图表是否真正可用（浏览器逐项点验）→ 通过

| 能力 | 实测 |
|---|---|
| 时间切换 | 主图 `1y` 档 `points=12`、可视窗口 `201-261 → 249-261`、SVG 长度 3854 → 15823 真重绘；**三张月度图 range 联动** |
| 悬停 | tooltip 给「2016-11-30 月末 / PE(TTM) 12.75 倍 / PE 滚动 5 年分位 86.7% / 指数月末收盘 3538」+ 十字线 |
| 缩放 | 拖拽框选 `zoom=56-174`，滚轮续缩 `68-162`，复位还原 |
| 图例 | 关「中位线 p50」→ `visibleSeries 4→3`、少画一条 path、`data-hidden` 记录 |
| 缺失值 | 全历史档 `#c-pctl` `missing=23`；图脚「缺失 23 点（未补零 / 未连线）」；path 只画 238 个有效点、起点右移到 x=111.8（绘图区左界 46），跳过最早 23 个样本不足月 |
| 历史不足 | 切中证2000（41 月）：`5y/10y` 时间档禁用并标 `insufficient_history`「可用 41 点，该窗口需要 60/120 点」；图脚「历史不足：2 档窗口超出可用 41 点」；10 年窗口下 chip「历史不足」、一句话「不计算、不硬编分位」、两箱「历史不足」、**主图不画分位带且只留指标线一条** |
| 指标 / 窗口切换 | PB → 大数 1.36、标题与横向比较跟随；10 年窗口 → 一句话 67.5%、尺标记 75.4%→67.5%、分位带 SVG 重绘 |
| setData | 指数 / 指标 / 窗口 / 横向比较行切换后 `registry()=5`、`#c-val.dataset.chartId=c1` 不变（不重建实例） |
| 主题 | 切深色不 reload，`refreshAll()` 5 实例与 SVG 仍在，之后时间切换仍可用，重绘 5.5ms |

## 4. 扩展性 → 通过

- 5 个实例（4 × `line` + 1 × `bars`）全部通过同一份 `atlas-charts.js` 的 `mount(spec)`；**组件库本轮一行未改**。
- 新页面复用了组件层的时间档、hbands/hlines 分位带、双轴与显式刻度、tip/onHover、缩放、图例、缺失统计、`setData`、`refreshAll`；页面脚本不含 `createElementNS` / `viewBox` / `getBBox`。
- 估值页与市场页、个股页共用 `layout.html` + `atlas.css` + `ui.js`；本轮仅给 `.page-head h1` 加了 `text-wrap: balance`（窄屏标题换行均衡），无页面专属 CSS 分支。
- 口径隔离证明：同一页同时渲染乐咕月度与申万日频两套来源，各自算分位，不并线、不互相补全。

## 5. 回归与响应式

| 项 | 结果 |
|---|---|
| 估值页浏览器断言 | **91 / 91**（A 路由 21 / B 首屏 30 / C 交互 36 / D 响应式 4） |
| 全量 Python 回归 | **191 / 191**（新增 `tests/test_p5_step3_valuation.py` 6 例；随阶段推进同步了 2C/个股的 health 与 301 旧断言） |
| 既有浏览器验收复跑 | 2A/2B 62/62、2C 76/76、个股 70/70 |
| console / page error | 0（1440 / 1024 / 390 与全流程交互） |
| 横向滚动 | 1440 / 1024 / 390 均 `scrollWidth == innerWidth` |
| 截图 | `valuation-{desktop,mobile,dark,1024}.png`、`acceptance-valuation-results.json` |

## 6. 交付物

`web/templates/valuation.html`、`web/assets/page-valuation.js`、`web/tools/acceptance_valuation.py`、`tests/test_p5_step3_valuation.py`、`docs/rebuild/p5-06-Step3估值页验收报告.md`、4 张截图与断言 JSON；另更新 `web/app.py`、`web/templates/layout.html`、`web/assets/atlas.css`、`tests/test_p5_step2c.py`、`tests/test_p5_step3_stock.py`、`web/tools/acceptance_market.py`、`web/tools/acceptance_stock.py`、`docs/rebuild/README.md`、根 `README.md`、根 `app.py`。

## 7. 已知边界（不阻塞，但下一页开工前要知道）

- 研究中心其余子页 `/research/industry`、`/research/flow`、`/research/patterns`、`/research/regimes` 与 `/watch/`、`/data/` 仍是占位或被兜底路由处理；`/compare/` 仍是旧页。
- 全局搜索框仍未接联想跳转；glossary 全量注入、`atlas3_*` 数据迁移、旧 static 清理属后续步骤。
- 数据层只提供 `pe_pctl_roll5y`（PE(TTM) 滚动 5 年分位）；切其它指标时该图仍是 PE(TTM) 口径，页面已明确标注不随控件变化、不混算。
- 「指数成分股口径 / 亏损公司处理方式」未随接口披露，页面保留「待核实」，未写成已核实。

## 8. 复现

```bash
# 需用项目依赖环境 C:\Users\BLUE\AppData\Local\Programs\Python\Python314\python.exe
python app.py                          # 8600 主入口
python web/tools/acceptance_valuation.py
python tests/run_tests.py
```

浏览器手点：`http://127.0.0.1:8600/research/valuation`。

## 9. 结论

三条结果标准延续通过：**架构独立**（新页只挂 `/a/*`、旧接口零改动、静路路由优先）、**图表真正可用**（时间/悬停/缩放/图例/缺失/历史不足全部浏览器点验）、**具备扩展性**（同一组件库零改动、两套口径同页复用）。Step 3 第 2 页完成，**未开始第 3 页**；下一步按计划做 `/research/industry` 行业研究页。
