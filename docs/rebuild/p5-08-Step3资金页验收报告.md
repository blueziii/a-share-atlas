# P5 Step 3 第 4 页验收报告 — 资金研究

> 日期：2027-01-02 · 验收方式：Playwright + 本机 Chrome 实测（非文件清单 / 测试数量）
> 页面：`/research/flow` · 数据：`/api/share_history`（日/周/月）+ `/api/today`（national / regime.etf）
> 结论：**86 / 86 条浏览器断言通过**；全量 Python 回归 **205/205**；原 2A/2B 62/62、2C 76/76、行业 108/108、估值 91/91、个股 70/70 复跑通过。

## 0. 这轮做了什么

按 `02-页面功能清单.md §3.3` 把资金研究从「市场页 05 资金水位」升格为独立研究页：五年份额×上证（日/周/月）、估算净申购/净赎回、连续净申购天数、核心池 8 只各自份额、分组结构 5 组、观察池 13 / 异动 15，并把 `01 §5` 的「更多进 /research/flow」落地为市场页资金节的真实链接。

- `web/app.py`：静态注册 `/research/flow`（优先于 `<path:rest>` 兜底）；health 标 `step3-flow`、pages 增 `flow`。
- `web/templates/flow.html`：页头口径警示 + 研究子页导航 + 01~05 五节 + 页脚三栏。
- `web/assets/page-flow.js`：5 个图表实例全部走同一份 `AtlasChart.mount(spec)`；组件库本轮**零改动**。
- `valuation.html` / `industry.html` / `market.html`：研究子页导航资金入口改真实链接；市场资金节加「去资金研究 →」。

## 1. 架构是否真正独立 → 通过

| 检查 | 实测 |
|---|---|
| 静态路由 | `/research/flow` 200 且含 `page-flow.js` / `data-page="flow"` |
| 研究子页互通 | 估值 / 行业 / 资金三页 `.research-nav` 都是三个真实链接 |
| 跨页跳转 | 市场页 `#sec-etf` 的「去资金研究」链接 href=`/research/flow`，点击落地资金页，0 error |
| 资源边界 | 只加载 5 个 `/a/*`，`performance` 里**无任何 `/static/`** |
| DOM 独立 | 旧生产页 id 一个未出现 |
| 旧接口零改动 | `share_history`、`today`、`index_history`、`industry_history`、`index_valuation`、`/stock/api/stock`、`/v4/kit`、`/` 全 ok；`/home`、`/research` 的 301 未破坏 |

## 2. 首屏与五节真实数据 → 通过

- **页头**：核心池 8 只宽基、历史 2021-12-27 → 2026-12-31 · 1216 个交易日、公示日 2026-12-31 与前一交易日 2026-12-30 分列；4 个 pill；口径警示写明「估算 ≠ 实际净流入」「未必是国家队」「收盘清算后约 17:00 公布、盘中看不到」+ 数据状态 SSE/SZSE 完整、核心池 8/8。
- **01 五年份额×上证**：双轴（左=总份额亿份、右=上证指数），周频 3y 档 156 点；日/周/月可切换。
- **02 估算净申购/净赎回**：156 根红绿柱；**连续净申购 9 天**、近 5 日合计 +419.0 亿、当日 +172.6 亿、结构差 168.0 亿；近 9 个公示日柱 + 合计 801.3 亿；进出首位（华泰柏瑞沪深300ETF +146.8 / 华夏科创50ETF −9.6）并强调「只是估算、不能当买卖信号」。
- **03 核心池 8 只**：8 条份额曲线（图例可开关）+ 8 行今日公示表（份额/变动/变动%/估算金额/当日涨跌）+ 覆盖 8/8 完整。
- **04 分组结构**：5 组柱（沪深300 +158.4 / 创业板 +13.6 / 中证500 +7.1 / 上证50 +3.1 / 科创50 −9.6）+ 5 行结构条 + 结构差 168.0 亿。
- **05 观察池/异动**：观察池 13 行，可切异动榜 15 行；口径写明「估算金额 = 份额变动 × 当日收盘价」「不构成买卖建议」。

## 3. 图表是否真正可用（浏览器逐项点验）→ 通过

| 能力 | 实测 |
|---|---|
| 日/周/月切换 | 3y 档点数 750 / 156 / 36，标题与净申购柱同步，`registry()=5`、`chartId` 不变（setData） |
| 时间档切换 | `1y` 档 52 点、窗口 `100-256 → 204-256`、SVG 4837 → 11799 真重绘 |
| **历史不足** | 周频 256 周 < 260 → 「近5年」档禁用并写「可用 256 点，该窗口需要 260 点」、图脚「历史不足：1 档窗口超出可用 256 点」；月频 61 ≥ 60 → 该档可用 |
| **缺失一致性** | 数据完整 → `missing=0` 且图脚**不伪造「缺失」**；文案写明「缺日不补零」（不制造假缺口） |
| 悬停 | 份额图 tooltip 给总份额 / 上证 / 估算净申购 + 十字线；净申购柱 tooltip 给「2026-12-31 估算净申购 +304.7 亿 / 总份额 3751.0 亿份」 |
| 红绿口径 | 净申购柱同时存在 `--up` 与 `--down` 两色（红=净申购、绿=净赎回） |
| 缩放 | 拖拽 `55-171`、滚轮 `67-159`、复位还原 |
| 图例 | 核心池关「华夏科创50ETF」→ `visibleSeries 8→7`、少画一条 path |
| 池切换 | 观察池 13 ↔ 异动 15，标题与口径跟随 |
| 主题 | 切深色不 reload，`refreshAll()` 5 实例仍在，之后时间切换仍可用，重绘 7.3ms |

## 4. 扩展性 → 通过

- 5 个实例（2 × `line` + 3 × `bars`）全部通过同一份 `atlas-charts.js` 的 `mount(spec)`；**组件库本轮一行未改**（上一轮修的 bump 断段继续生效）。
- 复用组件层的双轴（`axis:'r'` + `yRight`）、时间档、正负柱色、tip、缩放、图例、缺失统计、`setData`、`refreshAll`；频率切换只换数据不重建实例。
- 与市场/个股/估值/行业页共用 `layout.html` + `atlas.css` + `ui.js`；本轮无新增 CSS（复用 `.thermo`/`.divbar`/`.ui-grid.g-rot`/`.research-nav`）。
- 口径隔离证明：日/周/月是不同采样末值，页面明确「不混加」；估算金额与份额（亿份）分列，不混单位。

## 5. 回归与响应式

| 项 | 结果 |
|---|---|
| 资金页浏览器断言 | **86 / 86**（A 路由 26 / B 首屏 26 / C 交互 30 / D 响应式 4） |
| 全量 Python 回归 | **205 / 205**（新增 `tests/test_p5_step3_flow.py` 6 例；随阶段推进同步了个股/估值/行业测试与行业验收里的 pages/stage/导航旧断言） |
| 既有浏览器验收复跑 | 2A/2B 62/62、2C 76/76、行业 108/108、估值 91/91、个股 70/70 |
| console / page error | 0（1440 / 1024 / 390、跨页跳转后、全流程交互） |
| 横向滚动 | 1440 / 1024 / 390 均 `scrollWidth == innerWidth` |
| 截图 | `flow-{desktop,mobile,dark,1024}.png`、`acceptance-flow-results.json` |

## 6. 交付物

`web/templates/flow.html`、`web/assets/page-flow.js`、`web/tools/acceptance_flow.py`、`tests/test_p5_step3_flow.py`、`docs/rebuild/p5-08-Step3资金页验收报告.md`、4 张截图与断言 JSON；另更新 `web/app.py`、`web/templates/{valuation,industry,market}.html`、`tests/test_p5_step3_{stock,valuation,industry}.py`、`web/tools/acceptance_industry.py`、`docs/rebuild/README.md`、根 `README.md`、根 `app.py`。

## 7. 已知边界（不阻塞，但下一页开工前要知道）

- 份额历史只有 5 年整（2021-12-27 起，日频 1216 天），「近5年」档在日/周频下历史不足（1250/260 点），页面禁用并写明；月频 61 月可用。
- 「连续净申购天数」按估算金额 > 0 的连续公示日计（regime.etf.streak_days），中间若有净赎回日会重新计数；页面已注明口径。
- `/research/patterns`、`/research/regimes` 与 `/watch/`、`/data/` 仍是占位；`/compare/` 仍是旧页；全局搜索未接联想；glossary 全量注入、`atlas3_*` 迁移、旧 static 清理属后续步骤。
- 份额公示为收盘清算后数据（约 17:00），当天盘中看不到；页面不做盘中资金推断。

## 8. 复现

```bash
# 需用项目依赖环境 C:\Users\BLUE\AppData\Local\Programs\Python\Python314\python.exe
python app.py                          # 8600 主入口
python web/tools/acceptance_flow.py
python tests/run_tests.py
```

浏览器手点：`http://127.0.0.1:8600/research/flow`；也可在市场首页 05 资金水位点「去资金研究 →」。

## 9. 结论

三条结果标准延续通过：**架构独立**（新页只挂 `/a/*`、旧接口零改动、研究子页与市场跨页互通）、**图表真正可用**（日周月/时间档/悬停/缩放/图例/历史不足/缺失一致性全部浏览器点验）、**具备扩展性**（同一组件库零改动、双轴与正负柱复用、口径严格隔离）。Step 3 第 4 页完成，**未开始第 5 页**；下一步按计划做 `/research/patterns` 历史走势研究（原 `/compare/` 形态对比）。
