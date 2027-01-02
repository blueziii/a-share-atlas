# P5 Step 3 第 3 页验收报告 — 行业研究

> 日期：2027-01-02 · 验收方式：Playwright + 本机 Chrome 实测（非文件清单 / 测试数量）
> 页面：`/research/industry`（支持 `?sw=行业名` 深链）· 数据：`/api/industry_history`、`/api/industry_heat?mode=today|20d|60d`、`/api/today`、`/api/index_history`、`/api/sector_stocks`
> 结论：**108 / 108 条浏览器断言通过**；全量 Python 回归 **199/199**；原 2A/2B 62/62、2C 76/76、估值 91/91、个股 70/70 复跑通过。

## 0. 这轮做了什么

按 `02-页面功能清单.md §3.2` 把行业研究从「市场页里的一张热力图」升格为独立研究页：热力三档、相对强弱排名带、行业 PE/PB 分位、领涨持续与轮动、行业成分股，并把 `01 §4` 的跨页跳转规则落地（市场热力块 → 行业页）。

- `web/app.py`：静态注册 `/research/industry`（优先于 `<path:rest>` 兜底），注入 `?sw=`；health 标 `step3-industry`、pages 增 `industry`。
- `web/templates/industry.html`：页头 + 研究子页导航 + 01~05 五节 + 页脚三栏。
- `web/assets/page-industry.js`：7 个图表实例全部走同一份 `AtlasChart.mount(spec)`。
- `web/assets/page-market.js`：行业热力 `onClick` 由占位 toast 升级为跳转 `/research/industry?sw=…`。
- `web/assets/atlas-charts.js`：**修复 bump 渲染器跨缺口连线的 bug**（详见 §3）。
- `web/assets/atlas.css`：新增 `.research-nav` / `.ui-empty` / `.ui-grid.g-heat|g-rot` / 表格选中行；窄屏 `.method` 单列 + 长代码换行 + `.rank-row` 收窄。

## 1. 架构是否真正独立 → 通过

| 检查 | 实测 |
|---|---|
| 静态路由与深链 | `/research/industry` 200 且含 `page-industry.js`；`?sw=银行` 200 且落地后选中银行 |
| 跨页跳转 | 市场页点「银行」热力格 → URL 变 `/research/industry?sw=%E9%93%B6%E8%A1%8C`，落地选中银行，0 error |
| 资源边界 | 只加载 5 个 `/a/*`，`performance` 里**无任何 `/static/`** |
| DOM 独立 | 旧生产页 id（`klineChart`/`tempChart`/`idxChart`/`heatMode`/`styleChart`/`quotePrice`）一个未出现 |
| 旧接口零改动 | `industry_history`、`industry_heat`×3、`today`、`index_history`、`index_valuation`、`sector_stocks`、`/stock/api/stock`、`/v4/kit`、`/` 全 ok；`/home` 仍 301 → `/`；`/research` 仍 301 → 估值页 |
| 研究子页互通 | 估值页与行业页都有 `.research-nav`，两个真实链接 + 三个明确占位 |

## 2. 首屏与五节真实数据 → 通过

- **页头**：数据源「申万宏源研究 · 指数分析（日报表）」、申万一级 31 个、历史 2023-01-03 → 2026-12-31 · 967 个交易日、快照日 2026-12-31 与面板日 2026-12-30 分列，4 个状态 pill。
- **01 行业地图**：31 格热力（面积=流通市值、颜色=涨跌），今日 / 近 20 日 / 近 60 日三档；领涨领跌 8 行；口径写明「流通市值加权，不是个股等权」。
- **02 相对强弱**：20 日收益排名带（当前前 8 行业、**周频采样**每 5 个交易日一点、共 191 周）；选中行业 vs 沪深300 归一化走势；**另一套口径**个股等权平均榜（top5 + bottom3）分列，写明「不并线、不合成同一个排名」。
- **03 行业估值**：计算机 PE 59.15 倍 / 近 3 年分位 30.1%（偏低位）、分位尺、四箱（1y 21.6% / 3y 30.1% / **5y、10y 历史不足**）、PE 与 PB 两条带分位阴影的曲线、31 行业分位柱、31 行覆盖表、覆盖警示写明 967 日。
- **04 领涨持续与轮动**：headline「银行（20日 +3.1%）连续领涨 3 天 → 领涨中段（3–5 天）」、4 阶段格、IC 0.165（训练 0.123 / 测试 0.256）、逐年局限、**不能推荐下一个领涨行业**、4 根阶段柱。
- **05 行业成分股**：10 行涨幅前 10，股票名链接到 `/stock/?code=…`，写明「今日盘中快照（不是收盘价）」。

## 3. 图表是否真正可用（浏览器逐项点验）→ 通过

| 能力 | 实测 |
|---|---|
| 热力三档 | 今日→20日→60日 标题与榜单口径同步，31 格仍在，`registry()=7` 不变（setData） |
| 热力悬停 | tooltip 给涨跌 / 流通市值 / PE-PB / 涨跌家数 / 成分股数 |
| 热力点击联动 | 点银行 → 03 标题与大数变 6.92、05 成分股换银行并重新加载 10 行；`chartId` 不变 |
| 覆盖表行点击 | 点第 1 行 → 选中农林牧渔 |
| 排名带时间切换 | `12w` 档 `points=12`、窗口 `167-191 → 179-191`、SVG 3679 → 8330 真重绘 |
| **缺失断段** | 跌出前 8 的点置 null：`missing=1062`、图脚「未补零 / 未连线」、8 条 path 的 M 次数 `[23,19,15,22,20,21,25,20]`、命令数 466 = 191×8 − 1062；**所有线都在绘图区内不越界** |
| 归一化 | 相对走势单位「点（起点=100）」，`60d` 档 `points=60` |
| 排名带悬停 | tooltip 给 `#1 · +5.61%`，跌出前 8 的标注「（跌出前8）」 |
| 缩放 | PE 图拖拽 `379-719`、滚轮 `413-685`、复位还原 |
| 图例 | 关「中位线 p50」→ `visibleSeries 4→3`、少画一条 path |
| 指标 / 窗口切换 | PE→PB 大数与分位柱标题跟随；3y→1y 一句话 79.2%、尺 93.1%→79.2%、分位带 SVG 重绘、覆盖表列头跟随 |
| **历史不足** | 分位窗口 `5y/10y` 禁用并写「可用 967 个交易日，该窗口需要 1250/2500 个」；PE 图 `5y` 时间档禁用标 `insufficient_history`、图脚「历史不足：1 档窗口超出可用 967 点」；四箱 5y/10y 写「无法计算」 |
| 主题 | 切深色不 reload，`refreshAll()` 7 实例仍在，之后时间切换仍可用，重绘 9.1ms |

### 本轮修复的组件库 bug（唯一一处组件库改动）

`bumpChart` 原来画线时 `if (rk === null) return; d += (d ? 'L' : 'M') …`：**跳过缺失点却继续用 `L` 连接**，等于跨缺口连线，违反全站「不补零、不连线」约定；同时排名 > `maxRank` 时 Y 越界画到图外。

修复：缺失处 `open = false` 断段（与 `line` 的 `pathFrom` 同约定）；页面侧把跌出前 8 的排名置 null，既断段又不越界。新增静态回归 `test_bump_renderer_breaks_on_missing` 锁住该行为；kit/lab 的 bump 图复跑 62/62 无回归。

## 4. 扩展性 → 通过

- 7 个实例覆盖 `treemap / bump / line / bars` 四种图型，全部通过同一份 `atlas-charts.js` 的 `mount(spec)`；页面脚本不含 `createElementNS` / `viewBox` / `getBBox`。
- 复用组件层的时间档、hbands 分位带、normalize 归一、tip/onClick、缩放、图例、缺失统计、`setData`、`refreshAll`；行业切换 / 指标切换 / 窗口切换 / 热力口径切换一律 `setData`，不重建实例。
- 与市场页、个股页、估值页共用 `layout.html` + `atlas.css` + `ui.js`；本轮 CSS 只增通用组件类与响应式补丁，无页面专属分支。
- 口径隔离证明：同一页同时渲染申万指数（流通市值加权）与个股等权两套来源，各自算涨跌与排名，不并线、不互相补全。

## 5. 回归与响应式

| 项 | 结果 |
|---|---|
| 行业页浏览器断言 | **108 / 108**（A 路由 30 / B 首屏 33 / C 交互 41 / D 响应式 4） |
| 全量 Python 回归 | **199 / 199**（新增 `tests/test_p5_step3_industry.py` 8 例；随阶段推进同步了个股/估值测试与估值验收里的 pages/stage 旧断言） |
| 既有浏览器验收复跑 | 2A/2B 62/62、2C 76/76、估值 91/91、个股 70/70 |
| console / page error | 0（1440 / 1024 / 390、跨页跳转后、全流程交互） |
| 横向滚动 | 1440 / 1024 / 390 均 `scrollWidth == innerWidth`（修掉窄屏 `.method` 长代码与 01 节两列榜单撑破） |
| 截图 | `industry-{desktop,mobile,dark,1024}.png`、`acceptance-industry-results.json` |

## 6. 交付物

`web/templates/industry.html`、`web/assets/page-industry.js`、`web/tools/acceptance_industry.py`、`tests/test_p5_step3_industry.py`、`docs/rebuild/p5-07-Step3行业页验收报告.md`、4 张截图与断言 JSON；另更新 `web/app.py`、`web/assets/page-market.js`、`web/assets/atlas-charts.js`（bump 修复）、`web/assets/atlas.css`、`web/templates/valuation.html`（研究子页导航）、`tests/test_p5_step3_stock.py`、`tests/test_p5_step3_valuation.py`、`web/tools/acceptance_valuation.py`、`docs/rebuild/README.md`、根 `README.md`、根 `app.py`。

## 7. 已知边界（不阻塞，但下一页开工前要知道）

- 行业历史当前只覆盖 2023-01-03 起 967 个交易日（规格写「2000 起」，数据层实际只取了近 4 年）→ **5/10 年分位历史不足**，页面禁用并写明；若要长窗口需先扩数据层抓取范围。
- 行业 PE/PB 分位由页面按窗口计算（数据层未提供 stats），算法与估值页数据层一致（严格低于当前值的占比、样本 < 12 不给分位），已在页面注明。
- `/research/flow`、`/research/patterns`、`/research/regimes` 与 `/watch/`、`/data/` 仍是占位；`/compare/` 仍是旧页；全局搜索未接联想；glossary 全量注入、`atlas3_*` 迁移、旧 static 清理属后续步骤。
- 成分股是今日盘中快照（非收盘价），北交所个股不列入（看股面板打不开）。

## 8. 复现

```bash
# 需用项目依赖环境 C:\Users\BLUE\AppData\Local\Programs\Python\Python314\python.exe
python app.py                          # 8600 主入口
python web/tools/acceptance_industry.py
python tests/run_tests.py
```

浏览器手点：`http://127.0.0.1:8600/research/industry`（或 `?sw=银行`）；也可在市场首页点任一行业热力格跳转。

## 9. 结论

三条结果标准延续通过：**架构独立**（新页只挂 `/a/*`、旧接口零改动、跨页跳转落地）、**图表真正可用**（热力三档/排名带/悬停/缩放/图例/缺失断段/历史不足全部浏览器点验，并修掉 bump 跨缺口连线的真实 bug）、**具备扩展性**（同一组件库、四种图型、两套口径同页复用）。Step 3 第 3 页完成，**未开始第 4 页**；下一步按计划做 `/research/flow` 资金研究页。
