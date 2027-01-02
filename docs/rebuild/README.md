# A股图鉴 · 前端从零重建 — P0–P3 交付索引

> 日期：2027-01-01（P4 修正、P5 更新与收尾：2027-01-02）· 范围：**P0 审计 / P1 信息架构 / P2 三页高保真原型 / P3 设计系统与图表规范 / P4 审查修正 / P5 Step 0–5 全量实施与验收（含收尾）**
> 约束：P0–P3 **未改任何生产代码**（只新增 `docs/rebuild/` 与 `prototype/`）；P5 起按 `05-后续实施计划.md` 施工。
> **当前状态：P5 全部完成并通过验收（见 `p5-03`~`p5-10`）：五入口（市场 `/`、个股 `/stock/`、研究 `/research/*` 五子页、自选 `/watch/`、数据 `/data/`）全为新前端；旧 URL 全 301；旧 API 零改动；用户数据 atlas3_* 幂等迁移 + 备份往返；glossary 全量同源；旧前端归档 `legacy/` + tag `v4-rebuild-complete`。八套浏览器验收 652/652、回归 218/218。**

## 交付物

| 文件 | 阶段 | 内容 |
|---|---|---|
| [`00-现状审计报告.md`](00-现状审计报告.md) | P0 | 路由 / 21 个 API / 字段 / 数据源 / 缓存与更新 / 前端现状 / 145 测试 / 数据能力四分类（A/B/C/D）/ 风险 |
| [`01-信息架构与用户路径.md`](01-信息架构与用户路径.md) | P1 | 五入口（市场/个股/研究/自选/数据与说明）、路由与旧 URL 映射、三层信息层级、5 条用户路径、旧功能→新位置对照 |
| [`02-页面功能清单.md`](02-页面功能清单.md) | P1 | 每页模块 × 数据 × 交互 × 数据状态 × 阶段；全局能力；不做清单 |
| [`03-图表设计规范.md`](03-图表设计规范.md) | P3 | 设计 token（浅/深）、组件规范、**图表选择矩阵**、每种图规范、交互规范、数字/文案规范、实现约定、Do/Don't |
| [`04-数据缺口清单.md`](04-数据缺口清单.md) | P0 附 | 43 条：A 18 / B 8 / C 4（已实测可用）/ D 13（不做）；口径问题；P5 新数据层最小集合 + 数据契约 |
| [`05-后续实施计划.md`](05-后续实施计划.md) | P5 计划 | P4 待确认清单、P5 WBS（数据层→前端地基→逐页→迁移）、时间线、P6 验收计划（对应 10 条标准）、风险与回滚 |
| [`06-原型说明与截图.md`](06-原型说明与截图.md) | P2 | 三页原型结构、交互清单、截图、数据快照来源、验证证据、边界 |
| [`07-P4审查修正记录.md`](07-P4审查修正记录.md) | P4 修正 | 温度数据对齐（dates 1942→1941）、样本口径、摘要推断、阈值说明、ETF 措辞、前后值与测试结果 |
| [`../prototype/`](../../prototype/index.html) | P2/P3 | 3 个高保真原型（`market.html` / `stock.html` / `valuation.html`）+ 设计系统 + 数据 + 截图 |
| [`p5-00-step0-基线记录.md`](p5-00-step0-基线记录.md) | P5 Step 0 | 分支 / `v3-paper` tag / 145 基线 / 数据备份 |
| [`p5-01-数据层报告.md`](p5-01-数据层报告.md) | P5 Step 1 | 新数据层 4 模块 + 3 处只加字段 + 新 API 契约 |
| [`p5-02-Step1审查修正记录.md`](p5-02-Step1审查修正记录.md) | P5 Step 1 | 复审修正 + `/stock/api/relative` 无共同起点错误态 |
| [`p5-03-Step2A-2B验收报告.md`](p5-03-Step2A-2B验收报告.md) | P5 Step 2A/2B | **三条结果标准验收**：架构独立 / 图表可用 / 扩展性；62 条浏览器断言 + 171/171 回归 + 截图证据 |
| [`p5-04-Step2C市场首页验收报告.md`](p5-04-Step2C市场首页验收报告.md) | P5 Step 2C | 主入口切换 + 市场首页 6 节真实数据；76 条浏览器断言 + 178/178 回归 + 截图证据 |
| [`../web/tools/acceptance.py`](../../web/tools/acceptance.py) | P5 Step 2A/2B | Playwright + Chrome 验收脚本（可复现） |
| [`../web/tools/acceptance_market.py`](../../web/tools/acceptance_market.py) | P5 Step 2C | 市场首页验收脚本（可复现） |
| [`../web/templates/market.html`](../../web/templates/market.html) + [`page-market.js`](../../web/assets/page-market.js) | P5 Step 2C | 正式市场首页（L1 + 6 节），只走 `AtlasChart.mount(spec)` |
| [`p5-05-Step3个股页验收报告.md`](p5-05-Step3个股页验收报告.md) | P5 Step 3 | 个股交易台 7 节 + `/stock/` 接管；70 条浏览器断言 + 185/185 回归 + 截图证据 |
| [`../web/tools/acceptance_stock.py`](../../web/tools/acceptance_stock.py) | P5 Step 3 | 个股页验收脚本（可复现） |
| [`../web/templates/stock.html`](../../web/templates/stock.html) + [`page-stock.js`](../../web/assets/page-stock.js) | P5 Step 3 | 正式个股页（页头 + 7 节），12 个实例全部走 `AtlasChart.mount(spec)` |
| [`p5-06-Step3估值页验收报告.md`](p5-06-Step3估值页验收报告.md) | P5 Step 3 | 指数估值研究（静路路由 / 7 指数 / 分位带 / 历史不足 / 口径隔离）；91 条浏览器断言 + 191/191 回归 + 截图证据 |
| [`../web/tools/acceptance_valuation.py`](../../web/tools/acceptance_valuation.py) | P5 Step 3 | 估值页验收脚本（可复现） |
| [`../web/templates/valuation.html`](../../web/templates/valuation.html) + [`page-valuation.js`](../../web/assets/page-valuation.js) | P5 Step 3 | 正式估值页（01 主面板 + 02 风格 PE 对照），5 个实例全部走 `AtlasChart.mount(spec)` |
| [`p5-07-Step3行业页验收报告.md`](p5-07-Step3行业页验收报告.md) | P5 Step 3 | 行业研究五节 + 跨页跳转 + bump 缺失断段修复；108 条浏览器断言 + 199/199 回归 + 截图证据 |
| [`../web/tools/acceptance_industry.py`](../../web/tools/acceptance_industry.py) | P5 Step 3 | 行业页验收脚本（可复现） |
| [`../web/templates/industry.html`](../../web/templates/industry.html) + [`page-industry.js`](../../web/assets/page-industry.js) | P5 Step 3 | 正式行业页（01~05 五节），7 个实例覆盖 treemap/bump/line/bars，两套口径分列 |
| [`p5-08-Step3资金页验收报告.md`](p5-08-Step3资金页验收报告.md) | P5 Step 3 | 资金研究五节（日/周/月份额、估算净申购、连续天数、分组、观察池）；86 条浏览器断言 + 205/205 回归 + 截图证据 |
| [`../web/tools/acceptance_flow.py`](../../web/tools/acceptance_flow.py) | P5 Step 3 | 资金页验收脚本（可复现） |
| [`../web/templates/flow.html`](../../web/templates/flow.html) + [`page-flow.js`](../../web/assets/page-flow.js) | P5 Step 3 | 正式资金页（01~05 五节），5 个实例全走 `AtlasChart.mount(spec)`，估算口径严格隔离 |
| [`p5-09-Step3形态页验收报告.md`](p5-09-Step3形态页验收报告.md) | P5 Step 3 | 形态研究台（选窗/六维/扫描/**合并走势图=历史+未来可能路径+80%区间**/风险/多周期/行业/回放/档案/更新/CSV/专业模式）+ 组件 bands/missingNote 能力；81 条浏览器断言 |
| [`../web/tools/acceptance_patterns.py`](../../web/tools/acceptance_patterns.py) | P5 Step 3 | 形态页验收脚本（可复现） |
| [`../web/templates/patterns.html`](../../web/templates/patterns.html) + [`page-patterns.js`](../../web/assets/page-patterns.js) | P5 Step 3 | 正式形态页（01~07 七节含回放/跟踪），14 实例覆盖 kline/spark/bars/line；旧 `/compare/` 已 301 |
| [`p5-10-P5收尾验收报告.md`](p5-10-P5收尾验收报告.md) | P5 收尾 | 自选/数据与说明/阶段对比/形态剩余能力/301 全映射/glossary 全量/atlas3 迁移/legacy 归档；收尾 78/78、八套合计 652/652、回归 218/218 |
| [`../web/templates/watch.html`](../../web/templates/watch.html) + [`page-watch.js`](../../web/assets/page-watch.js) | P5 Step 4 | 自选页：分组/列表/记录/公告/档案/备份 + atlas3_* 幂等迁移（旧键不删） |
| [`../web/templates/data.html`](../../web/templates/data.html) + [`page-data.js`](../../web/assets/page-data.js) | P5 Step 5 | 数据与说明：9 来源/质量/6 口径/glossary 33/验证/缺口/变更 |
| [`../web/templates/regimes.html`](../../web/templates/regimes.html) + [`page-regimes.js`](../../web/assets/page-regimes.js) | P5 Step 5 | 阶段对比：广度/波动历史 + 同阶段已实现回放（不给概率） |
| [`../legacy/README.md`](../../legacy/README.md) | P5 Step 5 | v3 旧前端归档副本 + 原件保留原因 + tag `v4-rebuild-complete` |

## 一页看懂：结论

1. **现状**：`/home` `/stock/` `/compare/` `/watch` `/research` 五页；3 个 Flask app 同进程挂载；21 个 API；数据源 新浪 / 交易所 ETF / 申万宏源 / 巨潮 / 东财；无数据库、无账号、无构建、图表手写 SVG；145/145 测试通过。
2. **主要问题**：页面以数字卡片与长文为主；**历史能力大多没被接口暴露**（市场温度历史、指数历史、行业历史/估值、7 指数估值）；指数只有快照；行业只有当日；估值只有 4 条申万风格 PE（无 PB）；快照 12-31 与面板 12-30 差一天未在图上说清。
3. **重建后**：五个入口，图表为页面主体；**市场**=仪表盘画布（6 节），**个股**=交易台（7 节），**估值研究**=研究台（7 指数 PE/PB + 分位带 + 5/10 年 + 横向）。
4. **新增数据源 4 个（本轮已实测可用）**：新浪 9 指数日线；申万一级行业日线（1999 起，31 行业，含 PE/PB/流通市值）；乐咕乐股 7 指数月频 PE/PB（覆盖 2005–2026，2 个指数无 10 年）；申万风格 PB。
5. **明确不做**：预测 / 目标价 / 北向 / 两融 / 成分股权重 / 指数自算 PE / 日频指数估值 / 中证2000 与科创50 的 10 年分位。
6. **当前进度（P5 完成）**：Step 0–5 全部完成并通过验收（2027-01-02）。**五入口全为新前端**：市场 `/`（6 节）、个股 `/stock/`（7 节）、研究 `/research/{valuation,industry,flow,patterns,regimes}`、自选 `/watch/`、数据 `/data/`；全部接真实数据、走同一套图表组件与 glossary。旧 URL 全 301（`/home→/`、`/compare/*→/research/patterns`、`/compare/about→/data`、`/szzs/*→/research/patterns`、`/research→/research/valuation`）；旧 API（`/api/*`、`/stock/api/*`、`/compare/api/*`）零改动保留；用户数据 atlas3_* 幂等迁移 + 备份往返、旧键不删；旧前端归档 `legacy/` + tag `v4-rebuild-complete`（原件保留供旧 app 与回归引用）。八套浏览器验收 652/652、回归 218/218。**故意未做**：旧 static 物理删除、全局搜索联想、旧 API 本身迁移。

## 怎么打开原型

双击 `prototype/index.html`（数据已内嵌为 `data/*.js`）。或 `python -m http.server 8610 -d prototype`。
截图在 `prototype/shots/`（桌面全页 + 首屏 + 移动端 + 深色首屏）。


