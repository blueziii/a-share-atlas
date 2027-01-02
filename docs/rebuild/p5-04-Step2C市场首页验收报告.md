# P5 Step 2C 验收报告 — 主入口切换与真正的市场首页

> 日期：2027-01-02 · 分支 `rebuild/v4` · 承接 `p5-03-Step2A-2B验收报告.md` 的三条结果标准
> 结论：**三条标准在新页面继续成立**，市场首页 6 节全部接真实数据、走同一套图表组件；浏览器验收 **76/76** 通过。
> 本轮停在 Step 2C 结束处，**没有**开始 Step 3（个股页 / 估值页 / 其余页面）。

---

## 0. 这轮做了什么

上一轮结束时的边界是「新前端在 `/v4` 旁路，主入口 `/` 仍是旧 `/home`」。本轮把这两件事一起做掉：

1. **主入口切换**：`today/app.py::make_wsgi()` 的默认 app 改为 `web/app.py`（`/` 就是市场首页）；旧数据层通过 `/api` 挂载交回旧 app；`/stock`、`/compare` 仍是旧 app；`/v4` 保留为 kit/lab 旁路。旧 app 的路由、API、数据口径**一行未改**。
2. **真正的市场首页**：`web/templates/market.html` + `web/assets/page-market.js`，首屏 L1 一句话 + 4 读数 + 4 状态 pill，下面 6 节（01 指数 → 02 温度 → 03 波动 → 04 行业 → 05 资金 → 06 风格）全部接 Step 1 的真实 API，用 `AtlasChart.mount(spec)` 渲染 9 张图。

| 指标 | 结果 |
|---|---|
| Step 2C 浏览器断言 | **76 / 76**（18.9s，Playwright + 本机 Chrome） |
| 原 Step 2A/2B 验收（回归） | **62 / 62** |
| Python 全量回归 | **178 / 178**（171 + 新增 7） |
| console / page error | **0**（市场页 1440 / 1024 / 390 + 全部交互过程） |
| 横向滚动 | **0**（1440×950、1024×900、390×844） |
| 真实 API | **8 / 8 ok**，页面资源只有 `/a/*`，无 `/static/` |
| 组件实例 | **9 个**，全部来自同一份 `atlas-charts.js`；`line ×5 / bars ×2 / treemap / bump` |
| 范围切换重绘 | 0.9ms（< 100ms 门槛） |

---

## 1. 主入口与架构独立 → 通过

**做法**：`DispatcherMiddleware(web, mounts)`，其中

| 前缀 | 承接方 | 说明 |
|---|---|---|
| `/`（默认） | `web/app.py` | 市场首页；`asset()` / `url()` 按 `request.script_root` 生成 URL，所以同一 app 挂 `/v4` 也正常 |
| `/api` | `_ApiMount(app)` | DispatcherMiddleware 会剥掉前缀（`/api/today` → `/today`），而旧 app 路由自带 `/api` 前缀，因此这层把 `PATH_INFO` 还原、把 `SCRIPT_NAME` 去掉 `/api`，**旧路由零改动** |
| `/stock`、`/compare` | 旧 app | 原样 |
| `/v4` | 同一个 web app 实例 | kit / lab 验收页继续可复验 |

**实测**：`/` 200 且返回市场首页；`/home`、`/research`、`/watch`、`/szzs`、`/szzs/*` 全部 301 → `/`；9 个旧 `/api/*` 全部 ok；`/stock/`、`/compare/`、`/v4/kit`、`/v4/lab`、`/v4/health` 全部 200。页面资源只有 `/a/atlas.css` + 4 个 js + `page-market.js`，`performance` 里没有 `/static/`，旧生产页 DOM id（`heroUp`/`glanceStrip`/`stylePeChart`/`todayOverview`…）一个都没出现。

**301 映射的边界**：按 05 §2 完整映射要随逐页落地。本轮已落 `/home → /`；`/research`、`/watch`、`/compare/about`、`/szzs*` 目标页属 Step 3，暂时 301 到新首页占位；`/compare/about` 仍由旧形态对比 app 承接（200），Step 3 移植后再换成 `/data`。

---

## 2. 首屏与 6 节真实数据 → 通过

| 区块 | 内容 | 数据接口 | 组件 |
|---|---|---|---|
| **L1 首屏** | 一句话「普涨日，看温度」+ headline/summary、快照日 2026-12-31 与面板日 2026-12-30 分列、4 状态 pill + 数据质量 | `/api/today` | spark（3 条真实历史 spark；成交额无日频历史，不伪造走势，改用涨停/跌停补充读数） |
| **4 读数** | 上证指数 / 个股涨跌中位数 / 上涨家数占比 / 成交额 | `/api/today` + `/api/market_history` + `/api/index_history` | spark |
| **01 指数脉搏** | 9 指数归一走势（区间起点=100）+ 右侧 9 行快照（行点击=增删对比线，每行 mini spark） | `/api/index_history`、`/api/today` | `line`（normalize） |
| **02 市场温度** | 上涨占比 + MA20 + 65/35 经验阈值；今日同口径 84.79% 与全市场 85.18% 分列的表盘；13 档涨跌分布 | `/api/market_history`、`/api/today` | `line` + `bars` |
| **03 波动水位** | 20 日波动率 + 5 年滚动分位（双轴）+ 20/50/80 分位水位；五档表盘 | `/api/market_history`、`/api/today`(`vol_env`) | `line` |
| **04 行业地图** | 31 行业热力（今日 / 近 20 日切换，hover 给涨跌/市值/PE/PB/涨跌家数）+ 领涨领跌榜 + 轮动四阶段 + 20 日排名带 | `/api/industry_heat`、`/api/industry_history`、`/api/today` | `treemap` + `bump` |
| **05 资金水位** | 核心池 8 ETF 总份额 × 上证指数（双轴）+ 周度估算净申购柱 + 5 组资金结构 + 8 只 ETF 表 | `/api/share_history`、`/api/today` | `line` + `bars` |
| **06 风格估值** | 申万大盘/中盘/小盘/新股 4 条 PE 历史（对数纵轴） | `/api/style_pe` | `line` |

- 首屏 1440×950 内能看到 01 节指数图起点（`top=675px`），符合 P6 #1「无需要点击才见的核心信息」。
- 9 张图的脚注都含「来源 / 数据日期 / 口径 / 单位（有则）」；每图都有「人话解释」note；页脚三栏写「数据来源 / 口径提醒 / 缺失与不做」。
- 口径不混：温度历史只用面板 5,149 只，今日同口径与全市场 5,586 只分列、不并线不进 MA20；行业是申万指数（流通市值加权）；ETF 金额写清「估算、不等于实际资金净流入」；风格 PE 说明对数纵轴与「绝对 PE 不能直接比谁便宜」。
- `page-market.js` 只把接口数据整理成 spec：没有 `createElementNS` / `viewBox` / `getBBox`，没有自己写坐标轴或控件。

---

## 3. 图表真正可用（在真实数据上复测）→ 通过

上一轮是在 kit 合成数据上验的组件能力，本轮是在**市场首页真实数据**上逐项重验：

| 交互 | 实测 |
|---|---|
| 时间切换 | `#m-index` 点「近3月」→ `data-range=3m`、窗口 `1250-1500 → 1440-1500`、60 点；切「全部」基线重算、`<path d>` 实际改变 |
| 悬停 | `#m-temp` → tooltip 给日期 + 当日上涨占比 + 20 日均线，十字线可见 |
| 缩放 | `#m-style` 拖拽框选 → `zoom=5932-6272`，滚轮续缩放 → `5966-6238`，复位还原 |
| 图例 | 关「深证成指」→ 可见系列 9→8、少画一条线；点指数行「创业板指」同步写 `data-hidden` |
| 缺失值 | 温度切「全部」→ 图脚写「缺失 13 点（未补零 / 未连线）」 |
| 换数据不重建 | 热力切「近 20 日」走 `setData()`：标题变、31 格仍在、组件实例数不变、领涨榜口径同步 |
| 主题 | 切深色不 reload，9 个实例保留且 SVG 真的重建；切完时间切换照常生效 |

---

## 4. 交付物

```
web/
  app.py                          / → market.html；301 映射；health 标 step2c；Jinja auto_reload
  templates/layout.html            导航改为五入口（市场 / 个股 / 研究 / 自选 / 数据与说明），状态条接真实 asof
  templates/market.html           L1 + 6 节 + 页脚三栏
  assets/page-market.js            8 个真实 API → 9 个 mount(spec)，页面只写配置
  tools/acceptance_market.py      76 条浏览器断言（A 主入口 / B 首屏 6 节 / C 图表可用 / D 响应式）
  shots/market-{desktop,mobile,dark,1024}.png + acceptance-market-results.json
tests/test_p5_step2c.py            7 个静态回归
tests/test_p5_step2.py             更新挂载方式断言（默认 app 已是 web）
web/tools/acceptance.py            更新 /home 断言为「301 到新市场首页」
today/app.py                       仅 make_wsgi() 与 _mount_web/_ApiMount（+约 50 行），旧路由/API/口径零改动
docs/rebuild/p5-04-Step2C市场首页验收报告.md   本报告
```

---

## 5. 已知边界（不阻塞，但 Step 3 开工前要知道）

1. **其余页面未建**：`/stock/` `/compare/` 仍是旧 app，导航里的「个股 / 研究 / 自选 / 数据与说明」是 `data-soon` 占位；`/research`、`/watch` 等 301 暂时指向新首页。
2. **`<!-- ATLAS_GUIDE -->` 术语注入**（`glossary.py`）还没接进新 shell；`ui.js` 的 `[data-gloss]` 气泡组件已就绪。
3. **`atlas3_*` localStorage 迁移**是 Step 4；本轮只用到 `atlas3-theme`。
4. 旧 `today/static|stock/static|compare/static` 尚未移入 `legacy/`（Step 5 清理）；新页不加载它们，但旧 app 还在用。
5. 根 `README.md` 仍以旧版五入口为主描述，本轮加了「v4 重建进行中」提示；完整 README 更新按 05 §7 在 P5 收尾时做。
6. 4 读数中「成交额」没有日频历史序列，因此**没有伪造 spark**，用涨停/跌停作补充读数；这是刻意的口径边界，不是漏做。

---

## 6. 复现

```bash
python app.py                              # 8600，/ 就是市场首页
python web/tools/acceptance_market.py      # 76/76，重拍截图与 results.json
python web/tools/acceptance.py             # 62/62（原 2A/2B，回归）
python tests/run_tests.py                  # 178/178
```

打开 `http://127.0.0.1:8600/` 可直接手动点验；`http://127.0.0.1:8600/v4/kit` 与 `/v4/lab` 仍是组件验收台。

---

## 7. 结论

Step 2C 完成：**新前端已成为主入口，真正的市场首页已重建**，且是在上一轮三条结果标准的框架下用浏览器实测验收的，不是列文件清单或报测试数量。建议下一步进入 05 §3 的 Step 3：按「个股 → 研究·估值 → 研究·行业 → …」顺序逐页重建，并把 301 映射、guide 注入、localStorage 迁移按各自步骤补齐。
