# P5 Step 3 第 5 页验收报告 — 历史走势研究（核心研究台）

> 日期：2027-01-02 · 验收方式：Playwright + 本机 Chrome 实测（非文件清单 / 测试数量）
> 页面：`/research/patterns`（支持 `?code/&period/&i1/&L/&H` 深链）· 数据：`/compare/api/stocks|overview|analog|trend`（旧接口零改动）
> 结论：**75 / 75 条浏览器断言通过**；全量 Python 回归 **212/212**；原 2A/2B 62/62、2C 76/76、资金 86/86、行业 108/108、估值 91/91、个股 70/70 复跑通过。

## 0. 这轮做了什么 / 范围声明（重要）

旧 compare 前端是 76KB JS + 80KB CSS 的重交互页（选窗拖动、六维、多 tab、回放、档案抽屉、更新进度、CSV、专业模式）。**完整迁移一轮做不完且风险高**，因此本轮按「核心研究台先落地、旧页兜底不丢能力」推进：

- **已迁移到新设计系统 + 统一图表组件**：选股搜索 / 周期 d-w-m / 看未来 H / 快捷窗口 L / 前移后移 / **框选=选窗** / 六维相似 top10 / 全市场扫描 / **80% 参考区间带 + medoid 紫线 + 备选** / 风险分布 mdd1-mdd2-σ / 多周期位置 / 行业 context。
- **仍在旧版 `/compare/`（保留全部能力，下一轮迁移）**：回放（replay）、研究档案抽屉（localStorage）、数据更新（单只/全市场+进度）、CSV 导出、专业模式开关。
- **不做 `/compare/` → `/research/patterns` 的 301**：避免在能力未齐时丢旧功能；旧 `/compare/` 实测仍 200 且 8 个旧 API 全可用。页面与页脚都明确写出这一边界。

组件库本轮**一处正当能力扩展**：`line` renderer 增加 `bands`（上下界数组之间的填充，缺失断段、参与左轴范围、随时间窗口切片），用于 03 规范要求的「80% 区间带」；新增静态测试锁住。

## 1. 架构是否真正独立 → 通过

| 检查 | 实测 |
|---|---|
| 静态路由与深链 | `/research/patterns` 200 且含 `page-patterns.js`；`?code/&period/&i1/&L/&H` 200 |
| 旧页兜底 | `/compare/` 仍 200（含旧 app.js），**不 301**；`stocks/overview/analog/trend/replay/track/update/status/health` 8 个旧 API 全可用 |
| 资源边界 | 只加载 5 个 `/a/*`；**无 `/static/`、无 `/compare/app.js|app.css`**（仅 `/compare/api/*` 数据请求） |
| DOM 独立 | 旧 compare id（`topbar/picker/archiveDrawer/updpanel/segP/quickLens`）一个未出现 |
| 研究子页互通 | 估值/行业/资金/历史走势四页 `.research-nav` 都是真实链接 |
| 其它旧路由 | `/api/today`、`/stock/api/stock`、`/v4/kit`、`/` 全 ok；`/home` 仍 301 → `/` |

## 2. 首屏与五节真实数据 → 通过

- **页头**：样本池 A 股+美股、周线 410 根、数据截至 2026-12-30、当前标的贵州茅台 sh600519；4 pill；能力边界 note 写明回放/档案/更新在旧版且不做 301。
- **01 选窗**：K 线蜡烛+成交量；选窗信息「选窗 359–410 / 410 · L=52周 · H=26周」；框选=选窗。
- **02 相似**：候选 10,213 → 保留 60 → top10；每行六维（price/vol/amp/macd/kdj/mkt）+ 后续已实现路径 spark + 峰/撤 + 看股链接；全市场扫描 15 行。
- **03 区间**：80% 分位带阴影 + medoid 紫线 + 3 条备选；名义 80% / 实测 82.4% 分列；6 格统计（覆盖率/路径数/σ/medoid 索引/终点价）；说明强调「不预测这次会怎么走」。
- **04 风险**：mdd1/mdd2 各 p10/p50/p90 共 6 柱 + 6 格统计（σ/波动 p50/当前/样本 384 段/两段 p50）。
- **05 context**：多周期 3 行 + verdict「不预测转折」；行业 6 格（食品饮料/白酒Ⅱ、行业收益 +33.5%、个股 +93.4%、排名 9/122、均值/中位）。
- 13 个组件实例（kline + 10 spark + bars + line），覆盖四种图型，全走 `AtlasChart.mount(spec)`。

## 3. 图表是否真正可用（浏览器逐项点验）→ 通过

| 能力 | 实测 |
|---|---|
| 快捷 L | 切 20 → `L=20`、sel 变 `390-409`、触发重新研究；K 线 `chartId` 不变（zoomTo 复用不重建） |
| 前移 / 后移 | `390-409 → 389-408 → 390-409` |
| **框选=选窗** | 拖拽 K 线 → sel 变 `395-403`、组件 `zoom=395-404` 记录（复用组件缩放交互） |
| 悬停 | K 线 tooltip 给开/收/高/低/成交量；区间 tooltip 给上界 +14.63% / 下界 −10.79% / medoid −9.35% |
| 周期切换 | 日/周/月重载面板，总根数 410 → 1940，L/H 单位随周期变 |
| H 切换 | 26 → 4，区间标题「未来 4 周」跟随 |
| 缩放 | 区间带拖拽 `zoom=5-18`、复位还原 |
| 图例 | 关 medoid → `visibleSeries 4→3`、少画一条 path |
| 缺失一致性 | 数据完整 → `missing=0` 且图脚不伪造「缺失」 |
| 搜索选股 | 输入 600519 出联想，点选后当前标的更新 |
| 主题 | 切深色不 reload，refreshAll 13 实例仍在，之后快捷 L 仍可用，重绘 5.9ms |

## 4. 扩展性 → 通过

- 13 实例全走同一份 `atlas-charts.js` 的 `mount(spec)`；新增 `bands` 能力是通用区间带（后续风险/估值页可复用），缺失断段与左轴范围/窗口切片都按组件统一约定处理。
- 选窗复用组件层 zoom（框选/滚轮/复位），页面只读 `state.zoom` 转成研究窗口，不另造拖动逻辑。
- 与其余五页共用 `layout.html` + `atlas.css` + `ui.js`；本轮 CSS 只加「列表内嵌 spark 隐藏外壳」一条通用规则。
- 口径隔离：名义覆盖率与实测覆盖率分列；区间/风险都标注「已发生路径统计、不是预测」。

## 5. 回归与响应式

| 项 | 结果 |
|---|---|
| 形态页浏览器断言 | **75 / 75**（A 路由 25 / B 首屏 22 / C 交互 24 / D 响应式 4） |
| 全量 Python 回归 | **212 / 212**（新增 `tests/test_p5_step3_patterns.py` 7 例含 bands 能力锁；随阶段推进同步了四页测试与三套验收的 pages/stage/导航旧断言） |
| 既有浏览器验收复跑 | 2A/2B 62/62、2C 76/76、资金 86/86、行业 108/108、估值 91/91、个股 70/70 |
| console / page error | 0（1440 / 1024 / 390 与全流程交互） |
| 横向滚动 | 1440 / 1024 / 390 均 `scrollWidth == innerWidth` |
| 截图 | `patterns-{desktop,mobile,dark,1024}.png`、`acceptance-patterns-results.json` |

## 6. 交付物

`web/templates/patterns.html`、`web/assets/page-patterns.js`、`web/tools/acceptance_patterns.py`、`tests/test_p5_step3_patterns.py`、`docs/rebuild/p5-09-Step3形态页验收报告.md`、4 张截图与断言 JSON；另更新 `web/assets/atlas-charts.js`（bands）、`web/assets/atlas.css`、`web/app.py`、四页模板导航、四页测试与三套验收旧断言、`docs/rebuild/README.md`、根 `README.md`、根 `app.py`。

## 7. 已知边界（下一轮开工前要知道）

- **回放 / 研究档案 / 数据更新 / CSV / 专业模式仍在旧 `/compare/`**，本轮未迁移；旧页保留全部能力、不做 301。下一轮把这些迁到新页后才做 `/compare/` → `/research/patterns` 的 301 与 `/szzs/*` 同步。
- 形态页换研究/换周期用 `destroy()+mount()` 管理实例（数据结构变化大），选窗用 `zoomTo` 不重建；与其余页「一律 setData」略有差异，属合理取舍，已在静态测试注明。
- `/research/regimes` 与 `/watch/`、`/data/` 仍占位；全局搜索未接联想（形态页内搜索已接）；glossary 全量注入、`atlas3_*` 迁移、旧 static 清理属后续步骤。
- 区间/风险来自相似片段已实现路径，样本不足时后端会给 `enough=false`，页面照实显示「样本不足」。

## 8. 复现

```bash
# 需用项目依赖环境 C:\Users\BLUE\AppData\Local\Programs\Python\Python314\python.exe
python app.py                          # 8600 主入口
python web/tools/acceptance_patterns.py
python tests/run_tests.py
```

浏览器手点：`http://127.0.0.1:8600/research/patterns`（或 `?code=sh600519&period=w&i1=219&L=20&H=20`）；旧版全能力在 `http://127.0.0.1:8600/compare/`。

## 9. 结论

三条结果标准延续通过：**架构独立**（新页只挂 `/a/*`、旧 compare 页与 8 个 API 零改动兜底）、**图表真正可用**（选窗/快捷L/前移后移/框选/周期/H/悬停/缩放/图例/缺失一致性全部浏览器点验）、**具备扩展性**（同一组件库 + 新增通用 bands 区间带能力）。Step 3 第 5 页**核心研究台**完成；**回放/档案/更新/CSV 迁移与 `/compare/` 301 属下一轮**，未声称完成。再下一步是 `/watch/` 自选与 `/data/` 数据与说明。
