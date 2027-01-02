# P5 Step 3 第 1 页验收报告 — 个股交易台

> 日期：2027-01-02 · 分支 `rebuild/v4` · 提交：见 git log
> 验收方式：Playwright + 本机 Chrome 逐项浏览器实测（不是数文件、不是数测试）
> 延续用户给的三条结果标准：**架构是否真正独立 / 图表是否真正可用 / 是否具备扩展性**，并落到 `05-后续实施计划.md` §3 个股页验收要点。

## 0. 这轮做了什么

按上一轮结论进入 Step 3 逐页重建，完成**第 1 页：个股 `/stock/`**，并顺带把 `/stock/` 真正接管到 v4 新前端（此前是旧「看股」app 的页面）。没有跳去做估值页。

| 动作 | 结果 |
|---|---|
| `today/app.py::make_wsgi` 加 `_StockMount` | `/stock/api/*` 仍由旧看股 app 提供（PATH_INFO 剥前缀后正好匹配旧 `/api/*` 路由）；其余 `/stock/*` 还原 `PATH_INFO` 与 `SCRIPT_NAME` 后交 web app 的 `/stock/` |
| `web/app.py` 加 `/stock/` | 渲染 `stock.html`；health 标 `step3-stock`，pages 增加 `stock` |
| `layout.html` | 侧栏「个股」与移动端 tabbar 从占位改成真实链接 |
| 新页面 | `web/templates/stock.html`（页头 + 01~07 七节）、`web/assets/page-stock.js`（只写 spec） |
| 验收 | `web/tools/acceptance_stock.py`、`tests/test_p5_step3_stock.py`、4 张截图 + 断言 JSON |

## 1. 架构是否真正独立 → 通过

- `/stock/` 200 返回 `data-page="stock"` + `page-stock.js`；资源请求只有 `/a/atlas.css`、`atlas-charts.js`、`ui.js`、`app.js`、`page-stock.js`，**没有任何 `/static/` 请求**、没有 `app.css`。
- 旧生产页 DOM id（`klineChart` / `tempChart` / `idxChart` / `heatMode` / `styleChart` / `quotePrice`）一个未出现；新页复用了 v4 的 shell、设计 token、深浅主题与组件层。
- **旧接口零改动**：`/stock/api/stock`、`/relative`、`/finance`、`/announce`、`/quotes`、`/stocks`、`/compare/api/analog`、`/api/today`、`/api/market_history` 全部 ok；`/v4/kit` 旁路、`/` 市场首页、`/home` 301 也未破坏。`stock/app.py` 的路由体一行未改。
- `page-stock.js` 无 `createElementNS` / `viewBox` / `getBBox`，页面**只写配置**；坐标轴、控件、脚注、缺失统计都在 `atlas-charts.js`。

## 2. 首屏与七节真实数据 → 通过

| 区块 | 实测结果 |
|---|---|
| 页头 | 贵州茅台 sh600519、快照日 2026-12-30、日线自 2019-01-02 共 1940 根、申万「食品饮料 / 白酒Ⅱ」；价格 1,568.00 / +2.35%（+36.00）/ 前收 1,532.00；5 个状态 pill；52 周尺 1,131.52→1,575.00，现价位于 98.4% |
| 01 走势·量能 | K 线主图 + MA + 成交量 + MACD 副图，6 格关键数字；组件时间档 3月/6月/1年/3年/全部 |
| 02 相对表现 | 4 线归一（个股 / 沪深300 / 食品饮料 / 等权全市场，起点=100）+ 6 行多周期收益差 |
| 03 风险 | 回撤曲线 + 20 日年化波动率，各带 3 个组件时间档 |
| 04 技术面 | MACD / RSI(14) / KDJ 三卡，各带最近 120 日 spark；点击联动主图副指标 |
| 05 行业位置 | 近 20 / 60 日两个窗口，122 只同行的排名与跑赢比例 |
| 06 相似走势 | 最近 20 日窗口 → 未来 20 日；候选 514,904 段 → 保留 60 段；top3 卡带未来路径 spark；80% 区间 −6.6% ~ +7.8% |
| 07 财务·公告 | 5 年营收 / 归母净利双柱（亿元）+ 6 指标 + 10 条公告（链接原文） |

**12 个图表实例**全部走同一套 `AtlasChart.mount(spec)`，覆盖 `kline / line / spark / bars` 四种图型；7 节齐全；每图脚注都写来源、数据日期与口径。相似走势的两个慢接口异步加载，不阻塞首屏。

## 3. 图表是否真正可用（浏览器逐项点验）→ 通过

| 交互 | 实测证据 |
|---|---|
| 时间切换 | K 线 `1y → 3m`：`data-range=3m`、`points=60`、可视窗口 `1690-1940 → 1880-1940`；切 `all` 后 SVG 内容长度 36,682 → 1,143,865（真实重绘） |
| 悬停 | tooltip 给日期 + 开/收 + 高/低 + 成交量；OHLC 读数行实时跟随（2026-07-28 开 1,277.01 / 涨跌 +2.37% / 振幅 2.36% / 量 531.3 万）；十字线可见 |
| 缩放 | 拖拽框选 `zoom=52-162`，滚轮续缩放 `62-150`，复位还原 `none` |
| 图例 | 关闭「沪深300」→ `data-hidden` 记录、可见系列 4→3、少画一条线 |
| 缺失 | 相对图窗口内 `missing=1`，图脚写「缺失 1 点（未补零 / 未连线）」；归一化基线按可视窗口重算 |
| 副指标 / MA | 切 RSI 后 SVG 出现 `RSI(14)`；`none` 后三个副图标签都消失；关 MA5 少画一条线；**`setData` 不重建实例**（registry 恒为 12） |
| 联动 | 点击技术面 KDJ 卡 → 主图副指标切到 KDJ 且分段按钮同步 |
| 相对区间 | `近1年 → 近3年` 同一实例 `setData`：`243 → 726` 点，图例仍可开关 |
| 主题 | 切深色不 reload，`data-theme=dark`，12 实例与 SVG 仍在，之后时间切换仍可用；`refreshAll()` 全量重绘 11.6ms |

## 4. 扩展性 → 通过

个股页与市场首页、kit、lab 加载**同一份** `atlas-charts.js`（未为个股页改组件库一行代码）；新增 12 个实例只靠 7 处 `mount` 调用（技术卡 / 相似卡 / 双柱在循环里复用同一 spec 构造）。组件能力（range / hover / zoom / legend / missing / normalize / setData / refreshAll）在个股页全部复用，无需页面自造坐标轴或控件。这意味着后续估值页、行业页、个股详情页可以沿用同一套组件继续堆页面。

## 5. 回归与响应式

- 浏览器断言 **70/70**；原 Step 2A/2B 验收 **62/62**；原 Step 2C 验收 **76/76**；Python 全量回归 **185/185**（原 178 + 新增 7 个静态用例）。
- 1440 / 1024 / 390 三档均无横向滚动，**0 console / page error**；深色主题截图文字与红绿 K 线对比正常。
- 截图证据：`web/shots/stock-{desktop,mobile,dark,1024}.png`；逐项结果 `web/shots/acceptance-stock-results.json`。

## 6. 交付物

`web/templates/stock.html`、`web/assets/page-stock.js`、`web/tools/acceptance_stock.py`、`tests/test_p5_step3_stock.py`、`docs/rebuild/p5-05-Step3个股页验收报告.md`；改动 `today/app.py`、`web/app.py`、`web/templates/layout.html`、`docs/rebuild/README.md`、`tests/test_p5_step2c.py`；4 张截图与断言 JSON。

## 7. 已知边界（不阻塞，但下一页开工前要知道）

- 其余四个入口（研究 / 自选 / 数据与说明）仍为占位；`/compare/` 仍是旧页，`/compare/about` 仍由旧 compare app 承接；301 完整映射属后续步骤。
- 个股页搜索框目前只在 shell 里给提示，尚未接 `/stock/api/stocks` 做联想；`?code=` 已可用（默认 sh600519）。
- 06 相似走势只展示已发生路径与 80% 区间，不做预测；完整「形态对比」的选窗/回放/档案将在 `/research/patterns` 重建时迁移。
- 自选 / 记录 / `atlas3_*` 键迁移、glossary 注入、旧 static 清理仍属 Step 4/5。

## 8. 复现

```
# 需用项目依赖环境 C:\Users\BLUE\AppData\Local\Programs\Python\Python314\python.exe
python app.py                              # 8600
python web/tools/acceptance_stock.py       # 70 条浏览器断言 + 截图
python tests/run_tests.py                  # 185 个静态回归
```

打开 `http://127.0.0.1:8600/stock/`（或 `?code=sz000001`）手点复验；`/v4/kit`、`/v4/lab` 仍是组件验收台。

## 9. 结论

**Step 3 第 1 页（个股）通过**：新前端独立架构继续成立，图表在真实个股数据上时间切换 / 悬停 / 缩放 / 图例 / 缺失 / 副指标 / 主题全部实际可用，且完全复用同一套组件体系。下一步按 `05` 顺序推进**研究·估值页**，未擅自开始。
