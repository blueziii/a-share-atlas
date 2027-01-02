# P5 Step 2A/2B 验收报告 — 前端地基与图表组件

> 日期：2027-01-02 · 分支 `rebuild/v4` · 验收口径：用户给的**三条结果标准**（不看文件清单与测试数量）
> 结论：**三条标准全部通过**，可进入 Step 2C（市场首页重建）；本轮**没有**开始 Step 2C。

---

## 0. 接管时的状态与这轮做了什么

接管时 `HEAD = 0adafcc`（P5 Step 1 补充修正），`git status` 干净，`p5-02` 记录明确写「未进入 Step 2」；`web/` 不存在，也没有 stash / 其它分支 / 未落盘成果。即"这轮"原本没有交付物可验，所以本轮工作是**补齐 Step 2A/2B 并按结果验收**，而不是审查别人的文件清单。

- 前端地基：`web/`（独立 Flask app，零构建、零外链），旁路挂到 `/v4`；旧 `/home`、`/api/*`、`/stock/`、`/compare/` 一行未改。
- 图表组件：`atlas-charts.js` 正式版，保留原型 6 个 renderer 的数据驱动 API，新增统一组件层 `AtlasChart.mount(host, spec)`。
- 两个验收页：`/v4/kit`（组件陈列室，6 图型 + 缺失/空态/历史不足）、`/v4/lab`（Step 1 五个真实 API 接同一套组件）。
- 验收脚本：`web/tools/acceptance.py`（Playwright + 本机 Chrome），**62 条浏览器断言**；静态回归 `tests/test_p5_step2.py`（8 个）。

| 指标 | 结果 |
|---|---|
| 浏览器验收断言 | **62 / 62 通过**（18.7s） |
| 全量 Python 回归 | **171 / 171**（原 163 + 新增 8） |
| console / page error | **0**（kit / lab × 1440 / 390，含全部交互过程） |
| 横向滚动 | **0**（1440×950、390×844） |
| Step 1 API | **5 / 5 ok**（market_history / index_history / index_valuation / industry_history / style_pe，asof 2026-12-31） |
| 范围切换重绘耗时 | 0.7–1.2ms（< 100ms 门槛） |

---

## 1. 架构是否真正独立 → **通过**

不是给旧页换 CSS，而是**新目录、新 shell、新设计系统、新组件体系**，旧代码零改动（除新增一个挂载点）。

| 证据 | 实测 |
|---|---|
| 独立目录 | `web/{app.py,assets/,templates/,tools/,shots/}`；Jinja 基模板 `layout.html` 自带 rail / topline / tabbar / toast / 搜索 / 术语气泡 |
| 唯一样式表 | 页面资源 = `/v4/a/atlas.css` + 4 个 js；`performance.getEntriesByType('resource')` 中**没有任何 `/static/` 请求** |
| 设计系统 | `atlas.css` 自带 `:root` 与 `[data-theme="dark"]`，token（`--accent/--up/--down/--mark-1..8/--radius/--font/--num`）+ 组件层（`.ui-grid/.ui-card/.ui-table/.atlas-chart/.chart-bar/.chart-legend/.chart-brush/.chart-foot/.seg/.lg`），不依赖旧 css |
| 组件体系 | `ui.js` = seg/tabs/table/kpis/toast/initGloss；`atlas-charts.js` = 6 renderer + mount/refreshAll/registry；`app.js` 管主题/导航/搜索 |
| 不是旧页套皮 | 旧页面 DOM id（`tempChart`/`idxRange`/`heatMode`/`klineChart`/`styleChart`）**一个都没出现**；`data-shell="atlas-v4"` |
| 主题 | 点「☾ 夜」→ `data-theme=dark`，**不 reload**（`window.__noReload` 存活），`AtlasChart.refreshAll()` 后 8 个实例保留、SVG 真的重建（节点身份变化）；原型是 `location.reload()` |
| 页面只写配置 | `page-kit.js` / `page-lab.js` 无 `createElementNS` / `viewBox` / `getBBox`，不写坐标轴 |
| 旧版未破坏 | `/home` 仍返回 200；`today/app.py` 旧路由 / API 逐项断言存在 |

**挂载方式**：`today/app.py::make_wsgi()` 的 mounts 新增 `("/v4", _mount_web, "新前端 v4")`；`web/app.py` 用 `request.script_root` 生成资源 URL，因此独立跑 8611 与挂载 `/v4` 都能用。这是刻意选的**旁路验证**，Step 2C 才把新前端切到主入口 `/`。

---

## 2. 图表是否真正可用 → **通过**

`web/tools/acceptance.py` 在真实 Chrome 里逐项操作并断言，不是看代码"应该有"。

| 交互 | 实测结果 |
|---|---|
| **时间切换** | 点「近3月」→ `data-range=3m`、可视窗口 `950-1200 → 1140-1200`、点数 60；切「全部」→ 1200 点且 `<path d>` 实际改变；5 档（3月/6月/1年/3年/全部） |
| **悬停** | `pointermove` → tooltip `.on` 且给出日期 + 3 条序列读数（如 `2025-02-28 / 序列 A / 169.09 点`）；十字线可见；缺失处 `—` |
| **缩放** | 拖拽框选 → `zoom=1004-1117`、`visible` 同步收缩；滚轮继续 → `1015-1105`；双击复位 → `none`；「复位」按钮同样还原。**缩放只改可视窗口，不改数据源** |
| **图例** | 关「序列 B」→ `data-hidden=序列 B`、可见系列 3→2、SVG path 3→2、y 轴按剩余序列重算；连点三条仍至少保留 1 条 |
| **缺失值** | `pathFrom` 遇 null 断段（全部历史下 `M` 出现 4 次）；图脚写「缺失 20 点（未补零 / 未连线）」；全空序列显示「暂无数据：该序列 120 点全部缺失」而不是空坐标系；短历史档位禁用并标「历史不足：可用 60 点…」 |
| 主题后仍可用 | 切深色再切回，时间切换照常生效 |
| 性能 | 单次范围切换重绘 0.7–1.2ms |

组件把这几件事做成了**统一能力**（`range / legend / zoom / hover / missing / foot / note / empty` 全在 `mount` 的 spec 与外壳里），所以不是某一张图特调出来的。

---

## 3. 是否具备扩展性 → **通过**

| 证据 | 实测 |
|---|---|
| API 冻结 | `line/bars/spark/treemap/bump/kline` + `mount/create/registry/refreshAll/colors/palette/fmt`；新页面一律 `mount(spec)` |
| 6 图型全覆盖 | kit 页 `registry()` 的 type 集合 = `bars,bump,kline,line,spark,treemap` |
| 同一份组件 | kit 与 lab 加载的是**同一个** `/v4/a/atlas-charts.js`；分别注册 8 / 7 个实例 |
| 真实数据接得上 | lab 页 7 张图全部来自 Step 1 的 5 个 API，覆盖 `line / bars / treemap`；归一化（`spec.normalize`）、分位带、双轴、图例都由 spec 提供 |
| 后续页面可复用 | 复用矩阵列出市场首页（指数归一/温度/波动/行业热力/轮动/风格 PE）、估值页（7 指数 PE/PB + 分位带）、个股页（K 线 + 相对走势），每行对应一个组件 `type` 与调用方式 |
| 换数据不重建 | 估值页切「科创50」用 `inst.setData(spec)`：标题变、range 控件重建、实例数不变；仅 78 个月度点 → 10 年档正确禁用并写「历史不足：可用 78 点，该窗口需要 120 点」，不给假分位 |

---

## 4. 交付物

```
web/
  app.py                         独立 Flask app（/kit /lab /health /a/*，301 占位）
  assets/atlas.css                设计系统（token + 组件层，从 prototype 升级）
  assets/atlas-charts.js          正式图表组件库（6 renderer + mount 组件层）
  assets/ui.js  app.js            UI 组件 helper / shell 脚本
  assets/page-kit.js  page-lab.js 两页只写 spec
  templates/layout.html kit.html lab.html
  tools/acceptance.py             62 条浏览器断言
  shots/*.png + acceptance-results.json   截图与逐项结果
tests/test_p5_step2.py            8 个静态回归
docs/rebuild/p5-03-Step2A-2B验收报告.md   本报告
today/app.py                     仅新增 /v4 挂载（+9 行）
```

截图证据：`kit-desktop.png` / `kit-mobile.png` / `kit-dark.png` / `lab-desktop.png` / `lab-mobile.png`。

---

## 5. 已知边界（不阻塞 Step 2C，但开工前要知道）

1. **新前端目前是 `/v4` 旁路**，主入口 `/` 仍是旧 `/home`。Step 2C 需要把 `web` 切到主 app（并处理 301 映射表），这是"真正的市场首页重建"的第一步。
2. `/v4` 下的 301 映射只注册了占位（`/home`、`/compare/about`、`/research`），完整映射在 `05-后续实施计划.md §2`，随逐页落地补齐。
3. `<!-- ATLAS_GUIDE -->` 术语注入机制（`glossary.py`）尚未接进新 shell；新 shell 已有 `[data-gloss]` 气泡组件，接数据即可。
4. `atlas3_*` localStorage 迁移是 Step 4；本轮只用到 `atlas3-theme`。
5. `atlas-charts.js` 的 `treemap` 在本轮修了两处原型遗留问题（窄容器下 squarify 越界、格子 tooltip 显示像素面积而非原始规模）；`prototype/` 保持不动，作为设计档案。
6. kit 页是**合成数据验收台**，lab 页是**真实数据复用验证**，都不是市场首页；市场首页的 6 节内容、首屏一句话与 4 读数属 Step 2C / Step 3。

---

## 6. 复现

```bash
# 项目 Python 3.14（flask / requests / playwright 齐全）
python app.py                            # 8600，/v4 已挂上
python web/tools/acceptance.py           # 62/62，重拍截图与 results.json
python tests/run_tests.py                # 171/171
```

打开 `http://127.0.0.1:8600/v4/kit` 与 `/v4/lab` 可直接手动点验五类交互。

---

## 7. 结论

三条结果标准（架构独立 / 图表可用 / 具备扩展性）**均通过**，且结论来自浏览器实测而非文件清单或测试计数。**建议进入 Step 2C，开始真正的市场首页重建**；本轮未开始 Step 2C 的任何页面工作。
