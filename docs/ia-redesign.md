# 信息架构 v2：全站页面结构重设计

> 注（2026-12-31）：本文记录的是 v2 当时的**深色默认**（夜读研究档案）。视觉已在 v3「纸本晨报」翻成**浅色默认**、`data-theme="dark"` 为夜版；结构与 id 未变，见 `docs/visual-redesign.md`。

> 2026-12-30。范围：`/home`（A股·今日）、`/stock/`（看股）、`/compare/`（形态对比）、`/research`（我的研究），
> 以及跨页导航。**只重排 DOM 分组与展示层**：不删功能、不改数据源与核心算法、不改 P1/P2 研究口径、
> 不改任何 API 字段、保留深/浅主题、原有交互全部保留。改动文件见 §6。

## 0. 一句话结果

| 页面 | 改前 | 改后 | 1440 桌面高度 |
|---|---|---|---|
| A股·今日 `/home` | 12 块从上到下平铺（解读、广度、状态、波动、行业、ETF、5 年图逐一铺开） | **结论（00/数据状态）→ 总览两列（01 指数＋02 涨跌分布）→ 盘面深看（5 标签＋速览条）→ 方法** | 5733 → **2563**（−55%） |
| 看股 `/stock/` | 一眼看懂 + K 线 + 关键数据 + 5 张 deep-card 全部展开 | **一眼看懂 + K 线 → 4 标签（数据·表现 / 风险·行业 / 技术指标 / 相似走势）→ 我的观察** | 2689 → **2150**（−20%） |
| 形态对比 `/compare/` | 结果区 metrics / 多周期·行业 / 回放 / 相似片段 / 扫描 全部顺排 | **结果区 4 标签（统计区间 / 多周期·行业 / 历史相似片段 / 回放验证）**，方法留底部 | 3279 → **2478**（−24%） |
| 我的研究 `/research` | 自选 / 观察 / 历史分析三块 | 不变（补了从看股自选栏直达的入口） | 1300 |

- 新增的公共组件只有 3 个：`.tab-btn` 下划线标签、`.glance-strip` 速览条、`details.fold` 折叠；页面骨架与配色全部沿用原 token。
- 新增回归测试 `tests/test_ia_v2.py` 7 项；全量 **96 / 96** 通过（原 89）。
- Playwright 实测 1440×950（深/浅）与 390×844（浅）：4 个页面 0 console error、无横向溢出；
  首页 5 个标签 / 看股 4 个标签 / 形态对比 4 个标签逐一点击切换正确（逐页布局见 §3）。

---

## 1. 检查：现有的页面、路由与入口（重组前）

### 1.1 全部页面与路由

| 路由 | 模板 / 文件 | 顶栏入口 | 其它入口 | 作用 |
|---|---|---|---|---|
| `/` | `today/app.py` | — | 直接访问 | 302 → `/home` |
| `/home` | `today/static/index.html` + `app.js` | 「A股·今日」 | 品牌字标 | 市场总览（今日） |
| `/stock/` | `stock/static/index.html` + `app.js` | 「看股」 | 首页涨跌榜点名字 → `/stock/?code=…`；「继续看」条；形态对比结果「看股」 | 个股研究 |
| `/compare/` | `compare/static/index.html` + `app.js` | 「形态对比」 | 看股页「带着这只股票去形态对比 →」 | 历史形态检索 / 80% 区间 |
| `/compare/about` | `compare/app.py` 的 `/about`：把 `docs/method.md` + `docs/validation.md` 用 `docview` 渲染成一页 | 形态对比顶栏「方法与验证 ↗」 | — | 方法与验证一页纸 |
| `/research` | `today/static/research.html` + `research.js` | 「我的研究」 | 看股自选栏底部（本轮新增） | 自选股 / 观察记录 / 历史分析（localStorage） |

顶栏（today / stock / compare 三页同构）：`品牌鉴` + 4 个导航 + 右侧「专业模式 / ☀白色·☾深色 / 复制摘要 / 刷新数据 / 数据日 / 构建时间」（各页右侧项略有差别）。

### 1.2 各页模块 · 数据源 · API · 交互（重组前）

**A股·今日 `/home`**（一次 `GET /api/today` 拿全，页面每 15s 轮询；`POST /api/refresh` 强制重抓；`GET /api/share_history` 单独拿 5 年份额）

| # | 模块 | 数据来源 / API | 交互 |
|---|---|---|---|
| — | Hero 标题 + 4 个胶囊 + **市场温度卡**（中位数、涨/平/跌条、涨停/跌停、成交额） | `/api/today` → `breadth` | — |
| 00 | 今日市场解读（事实 / 推断 / 不确定 三栏） | `/api/today` → `insight`（规则化生成） | `details.gi` 指标解释 |
| — | 数据状态条 DATA QUALITY | `/api/today` → `data_quality` | — |
| — | 继续看（上次看过的股票） | localStorage | 链到 `/stock/?code=` |
| 01 | 主要指数（9 卡） | `/api/today` → `indexes` | 悬停看开高低 |
| 02 | 上涨与下跌：bbar + bstats（5 个数字）+ 13 桶直方图 + 涨跌榜前 10 | `/api/today` → `breadth` | 点榜上股票 → 看股 |
| — | 市场状态（广度 / 波动 / 行业 / ETF 四维卡） | `/api/today` → `regime` | guide-row 指标解释 |
| 03+ | 波动环境五档 + 行业轮动观察（P2） | `/api/today` → `vol_env`、`rotation_obs` | guide-row |
| 04 | 行业排行（31 个申万一级） | `/api/today` → `sectors` | 筛选 `/`、按涨跌幅 / 上涨占比排序 |
| 05 | ETF 份额变化（核心池 / 全市场异动 / 观察池 三标签 + 近 10 日柱） | `/api/today` → `national` | 标签页、排序 |
| 06 | 历史比较 · ETF 份额 × 上证指数（5 年） | `GET /api/share_history` | 日/周/月、单只切换、滚轮缩放 / 拖动 / 复位、悬停读数 |
| — | METHOD 折叠（口径 / 坑） | 静态 | `<details>` |

**看股 `/stock/`**（`GET /stock/api/stock?code=&period=`；清单 `GET /stock/api/stocks`；自选报价 `GET /stock/api/quotes`）

hero 搜索 / 最近查看 → 主板 `#stockContent`：
`quote-card`（价格、涨跌、52 周、截至）→ `#stockVerdict` 一眼看懂 4 卡（趋势 / 相对大盘 / 风险 / 52 周位置）→ K 线卡（日/周/月、1/3/5 年、均线 / 成交量 / MACD / KDJ 切换）→ **关键数据**（8 格）→ 5 张 deep-card 顺排：**多周期表现 → 风险分析 → 行业位置 → 历史相似走势 → 技术指标** → 我的观察（localStorage）→ 去形态对比。
右侧 aside：`我的自选`（watchlist）。

**形态对比 `/compare/`**（`/compare/api/overview|analog|trend|replay|track`、`/api/stocks`、`/api/update*`）

首屏（大标题 + 80% 区间不是胜率卡）→ 吸顶工具条（搜索 / 周期 / 未来 N 期 / 核对最新 / 更新全市场 / 研究档案抽屉）→ 三步提示 `quick-flow` → 01 选走势（拖动选窗）→ 02 对照结果：
报头 + 80% 区间摘要 + 主图 → **三个数字 metrics** → **多周期位置 + 行业 context-grid** → **回放 replayFold（折叠）** → **历史相似片段 cases** → **全市场扫描（pro）** → **口径 method（pro 折叠）**。

**我的研究 `/research`**：自选股 / 个股观察记录 / 历史分析记录；数据全部来自 localStorage（`atlas_stock_watch_v1`、`atlas_stock_notes_v1`、`ssim_saved_v1`）。

### 1.3 查出并已修掉的 IA 问题

| # | 问题 | 证据 | 处理 |
|---|---|---|---|
| 1 | **同组数字重复两处**：首屏温度卡 ↔ 02 的 bstats（涨停 / 跌停 / 中位 / 成交额 / 股票数） | 同一 payload 的同一批字段，两个位置 | 删 02 的 bstats；首屏卡保留 |
| 2 | **同一比例条重复**：首屏温度卡的涨/平/跌条 ↔ 02 的 bbar | 同上 | 删 02 的 bbar；02 改名为「涨跌分布」（只留 13 桶直方图 + 榜） |
| 3 | **同维度结论重复**：市场状态四维卡 ↔ P2 波动 / 轮动卡 ↔ 速览 | 波动分位、领涨持续在两处出现 | 新增「速览条」放四个「一句话读数」，详细留给对应标签；不删卡 |
| 4 | **入口不明显**：`我的研究` 只有顶栏一个入口；「形态对比」在研究档案抽屉、`与看股` 之间缺少直连 | 看股页仅 `toCompare` 一个按钮 | 看股自选栏底部加「我的研究 →」；保留 `toCompare` 与顶栏 4 入口 |
| 5 | **信息过载**：首页 12 块 5733px 全部平铺；`03+` 章节号乱跳（01 / 02 / 03+ / 04 / 05 / 06，缺 03） | 实测 `body.scrollHeight` | 总览 2 列 + 5 标签；章节号改为连续 01–07（03 市场状态、04 波动·轮动、05 行业、06 ETF、07 历史比较） |
| 6 | **利用率不足**：`上涨与下跌` 的数字区和首屏卡完全一样，除了直方图没有独有信息；`行业 / ETF / 5 年图` 首屏根本到不了 | — | 直方图 + 折叠榜成为 02 的独立价值；行业 / ETF / 历史比较按需展开 |
| 7 | **看股 5 张 deep-card 一律展开**：风险 / 行业 / 相似 / 技术指标 4 块在「多周期表现」之后一路排开，普通用户看不到重点 | — | 收进 4 标签，默认停在「数据 · 表现」 |
| 8 | **形态对比结果区 4 块都在同一列**：多数人只看「三个数字」，回放 / 相似片段要翻很久 | — | 4 标签；`统计区间` 默认；`回放` 打开时才 `loadReplay()`（原逻辑不变） |
| 9 | **移动端顶栏**：390 宽下 compare 顶栏右侧溢出 16px（`docSW 406`），today 顶栏导航竖排（上轮已修） | Playwright 390 | compare CSS 补 ≤760 两行布局；三页统一两行 |

### 1.4 主题 / 移动端检查

- 深色为默认（`:root`），浅色 `[data-theme="light"]` 只在末尾覆盖 token；**新样式不写死颜色**，全用 `var(--…)` / `rgba(var(--…-rgb), α)`；深/浅两种主题跑同一套 DOM。
- 新增 CSS 只有一条 `@media (max-width:760px)`（标签横滑、速览两列）+ 一条 `max-width:420px`（顶栏按钮间距）。
- 实测 1440 与 390：`document.documentElement.scrollWidth === innerWidth`，无横向滚动。
- 既有视觉问题：today/stock/compare 顶栏在 390 宽原本或竖排或溢出 → 本轮统一为「第一行品牌＋导航，第二行操作」的两行结构。

---

## 2. 新信息架构（设计）

### 2.1 一条主线、四个入口

```
A股·今日（概览） → 看股（个股） → 形态对比（历史规律） → 我的研究（我的东西）
```

- 四个入口在三个页面的顶栏里都是同样 4 个链接、同样顺序；`我的研究` 在看股自选栏底部再给一个直达。
- 页面之间的路：
  - 今日 → 看股：涨跌幅榜点名字（`/stock/?code=…`）、「继续看」条。
  - 看股 → 形态对比：「带着这只股票去形态对比 →」（带 code 与周期）。
  - 形态对比 → 看股：结果报头「看股 ↗」、全市场扫描点一行。
  - 任意页 → 我的研究：顶栏；看股自选栏底部。
- 跨页共享：主题 `atlas-theme`、专业模式 `atlas-pro`、指标解释 `guide.js`（`window.ATLAS_GUIDE`）、
  「上次看的股票」（`atlas_ctx`）——全部沿用，不新增存储键。

### 2.2 每页同一套三级信息

| 层 | 内容 | 默认 |
|---|---|---|
| **L1 核心结论** | 今日：今日市场解读 + 速览条 5 个读数 + 首屏温度卡；看股：一眼看懂 4 卡；对比：80% 区间摘要 + 三个数字 | 总是可见 |
| **L2 支撑数据 / 图表** | 指数卡、13 桶分布、四维状态卡、行业 / ETF 表、K 线、多周期、相似片段 | 可见，但按标签分组 |
| **L3 专业指标 / 口径 / 样本 / 限制** | `.gi` 指标解释、METHOD 折叠、P2 `basis_text / caveat`、六维相似度、全市场扫描、回放 | 折叠；部分仅「专业模式」 |

原则：**一屏一个主语；一个标签只回答一个问题**。不靠删除功能变简洁，靠排序与分组。

### 2.3 新首页布局（`/home`）

```
[hero-compact]  左：A股今日 / 把今天的 A 股，一页看完 / 一句说明 / 4 个内容标签
                右：市场温度卡（涨跌中位数 + 涨/平/跌条 + 涨停 / 跌停 / 成交额）
[00 今日市场解读]  原始事实 ｜ 规则推断 ｜ 不确定 / 不能推出
[DATA QUALITY]  数据状态（正常 / 延迟 / 部分缺失）
[继续看]  仅当有上次看的股票
[总览 2 列]   01 主要指数（9 卡，主栏）      02 涨跌分布（13 桶直方图 + 折叠的涨跌幅榜）
[盘面深看]    标签：市场状态 ｜ 波动 · 轮动 ｜ 行业排行 ｜ ETF 份额 ｜ 历史比较
              速览条：广度 · 波动 · 结构 · ETF · 领涨阶段（点一下切标签）
              当前面板（默认 03 市场状态：四维卡 + guide-row）
[方法 / 口径]  折叠（原样保留）
```

- 总览两列：`grid-template-columns: 1.28fr 1fr`；≤1100 单列。
- 5 个标签包住的是**原有 DOM**（`#regimePanel`、`#p2Panel`、`#sectors`、`#national`、`#shchart`），
  section 内部结构、id、渲染函数、guide、缩放/悬停交互都没动。
- 速览条的 5 个读数**只读** `j.regime / j.vol_env / j.rotation_obs` 已有字段，不新增计算：
  广度 state + up_ratio；波动 grade + vol20_percentile；行业结构 state + 领涨行业；
  ETF state + 近 5 日净申购；轮动阶段名 + 连续天数。
- 02 只留「独有信息」：13 桶分布 + 折叠榜单；涨跌家数与温度卡同一批数字只在首屏出现一次。
- 章节号重排为连续：`01 指数 / 02 涨跌分布 / 03 市场状态 / 04 波动·轮动 / 05 行业排行 / 06 ETF 份额 / 07 历史比较`
  （旧版缺 03、P2 写 `03+`）。

### 2.4 新看股布局（`/stock/`）

```
hero：看股 + 搜索 + 最近查看
quote-card（名称 / 价格 / 涨跌 / 截至 / 52 周）     右侧 sticky：我的自选 +「我的研究 →」
一眼看懂（4 卡：趋势状态 / 相对大盘 / 风险 / 52 周位置）
K 线卡（日 / 周 / 月 × 1 / 3 / 5 年 × 均线 / 成交量 / MACD / KDJ）
[数据·表现] [风险·行业] [技术指标] [相似走势]   ← 4 个标签
  数据·表现  = 关键数据（8 格）+ 多周期表现
  风险·行业  = 风险分析 + 行业位置
  技术指标   = 技术指标卡
  相似走势   = 历史相似走势
我的观察（localStorage） → 「带着这只股票去形态对比 →」
```

- 首屏 = 名称 / 价格 + 一眼看懂 + K 线：普通用户不用点标签就能读完「现在怎么样」。
- 默认 `data`；`setStockTab()` 同步 `hidden` 与 `aria-selected`；旧 id 全保留
  （`stockVerdict / stockRisk / stockIndustry / stockSimilar / stockNotes`）。

### 2.5 新形态对比布局（`/compare/`）

```
hero（形态对比 + 研究原则卡）+ 吸顶工具条 + quick-flow 三步
01 选一段走势来比（主图 + 快捷窗）
02 对照结果
   报头 + 80% 区间摘要 + 主图
   [统计区间] [多周期 · 行业] [历史相似片段 · N] [回放验证]   ← 4 个标签
     统计区间       = 三个数字（近期波动 / 最坏能跌多深 / 从今天算起的回撤）
     多周期 · 行业  = 多周期位置 + 行业（原 context-grid）
     历史相似片段   = 相似片段卡 + 全市场扫描（PRO，在标签里）
     回放验证       = replayFold（展开才 loadReplay，原逻辑不变）
   方法（PRO 折叠，留在标签之外）
```

- 默认 `stats`；`setResTab()` 切换；`#replayFold` 的 `toggle → loadReplay()` 绑定保留。
- URL 同步、复制链接、存入档案、导出 CSV、拖选区间等全部未改。

### 2.6 我的研究（`/research`）

- 排版不动：自选股 / 个股观察记录 / 历史分析记录三块，数据仍只在 localStorage。
- 只补入口：看股自选栏底部「自选、观察记录与历史分析都在 **我的研究 →**」。

---

## 3. 实施后的实际页面结构（实际 DOM 顺序）

### 3.1 `today/static/index.html`

```
header#topbar
section.hero.hero-compact
main#main
  #loading
  #content[hidden]
    section#insightPanel                    00 今日市场解读（JS 渲染）
    section#dataQuality                     数据状态
    div#continueBar[hidden]
    div#todayOverview                       两列总览
      section → h2#idxTitle  01 主要指数 → #indexes
      section → h2#breadthTitle 02 涨跌分布 → #breadth（直方图 + details.fold-ranks）
    div#todayDepth
      div.depth-head > .depth-title(h2#depthTitle) + div#depthTabs（5 个 button.tab-btn[data-depth]）
      div#glanceStrip
      div.depth-pane[data-pane=state]        → section#regimePanel   03 市场状态
      div.depth-pane[data-pane=p2][hidden]   → section#p2Panel       04 波动 · 轮动
      div.depth-pane[data-pane=sector][hidden] → section 05 行业排行（#sectorTitle / #sectors）
      div.depth-pane[data-pane=etf][hidden]   → section 06 ETF 份额（#etfTitle / #national）
      div.depth-pane[data-pane=history][hidden] → section 07 历史比较（#shareTitle / #shchart）
    section.method-panel（details.method）
footer
```

JS 侧：`renderGlance(j)` 在 `render(j)` 里紧跟 `renderP2(j)`，随后 `setDepthTab(depthTab)`（重渲染保持当前标签）；
`document` 级 click 委托 `[data-depth]`；首次 `setDepthTab('state')`。

### 3.2 `stock/static/index.html`

```
header
section.stock-hero（标题 / 搜索 / 最近查看）
main … div.stock-layout
  div.stock-primary
    #stockContent[hidden]
      section.quote-card（JS 填）
      section#stockVerdict        一眼看懂
      section.chart-card          K 线
      div#stockTabs               4 个 button.tab-btn[data-stab]
      div.stock-pane[data-stab-pane=data]      → section.stats-section(#stockStats) + 多周期表现
      div.stock-pane[data-stab-pane=risk][hidden]   → section#stockRiskCard + section#stockIndustryCard
      div.stock-pane[data-stab-pane=tech][hidden]   → 技术指标卡
      div.stock-pane[data-stab-pane=research][hidden] → section#stockSimilarCard
      section#stockNotesCard      我的观察
      div.stock-actions           → 「带着这只股票去形态对比 →」
      #stockEmpty
  aside.stock-side → section#watchPanel（我的自选）+ p.watch-foot（「我的研究 →」）
footer
```

JS 侧：`setStockTab(name)` + `document` click 委托 `[data-stab]`，初始化 `setStockTab('data')`。

### 3.3 `compare/static/app.js` 的结果区（模板）

```
（报头 / 80% 区间摘要 / 主图 / 图例 —— 未动）
div.res-tabs#resTabs              4 个 button.tab-btn[data-res]
div.res-pane[data-res=stats]         → div.metrics（三个数字）
div.res-pane[data-res=context][hidden] → div.context-grid（多周期 + 行业）
div.res-pane[data-res=cases][hidden]   → div.sect（历史相似片段）+ div.sect.pro-only（全市场扫描）
div.res-pane[data-res=replay][hidden]  → details#replayFold
details.method.pro-only            （标签之外）
```

JS 侧：`setResTab(name)`；`renderResult` 末尾 `drawChart(); bindResult(); setResTab('stats');`；
`bindResult` 里为 `#result .res-tabs .tab-btn` 绑 click。

### 3.4 新组件 class 一览

| class | 用途 | 样式 |
|---|---|---|
| `.hero-compact` | 今日页收紧 hero（padding 22/18、字号降一档） | today css |
| `.today-overview` | 01 指数 + 02 分布 两列 | today css `1.28fr 1fr`，≤1100 单列 |
| `.depth-head / .depth-tabs / .depth-title` | 「盘面深看」标题 + 标签栏 | today css |
| `.tab-btn` / `.tab-btn.on` | 通用下划线标签（today / stock / compare 三页共用同一套观感） | today 与 compare css 各一份 |
| `.glance-strip / .glance-item` | 5 个一句话读数（button），点一下切标签 | today css |
| `.depth-pane[hidden]` `.res-pane[hidden]` `.stock-pane[hidden]` | 面板隐藏（`display:none !important`） | 各页 css |
| `details.fold.fold-ranks` | 涨跌幅榜折叠 | today css |
| `.watch-foot` | 看股自选栏底部 → 我的研究 | stock css |

### 3.5 实测（Playwright + Chrome，改后）

| 页面 | 1440 高度（改前 → 改后） | 390 高度 | 标签数 / 切换 | console error | 横向溢出 |
|---|---|---|---|---|---|
| `/home` | 5733 → **2563** | 5317 | 5 / 逐一正确（state→p2→sector→etf→history→state） | 0（深/浅） | 无（390 = 390） |
| `/stock/?code=sz300979` | 2689 → **2150** | 3008 | 4 / 逐一正确 | 0 | 无 |
| `/compare/?code=sz300979&period=d` | 3279 → **2478** | 3601 | 4 / 逐一正确 | 0 | 无（修前 406） |
| `/research` | 1300（未变） | 1129 | — | 0 | 无 |

> 390 的 compare 原先 `document.documentElement.scrollWidth` 是 406（顶栏右侧按钮溢出 16px），本轮随顶栏两行一起修掉。

---

## 4. 视觉规范（本轮定的统一约定）

- **容器**：`.wrap` 最大 1380px、左右 30px（≤760 为 16px）；内容全部落在这个容器里，不新开宽度。
- **层级**：`eyebrow`（10.5px 字距大写英文，如 `MARKET IN DEPTH`）→ `h2`（衬线 26px）→ 数字/读数（`font-num` 衬线）
  → 辅助说明（`--muted` / `--faint`，11–12.5px）。章节大号数字（`section-num`）只给正式章节，标签栏不再重复编号。
- **颜色**：只用现有 token。`--up` 红涨 / `--down` 绿跌（中国市场规则）不变；新样式零硬编码颜色；
  强调只用 `--accent` 的下划线 / 小面积，不做彩色卡片、渐变块。
- **卡片**：沿用 `.panel`（细线 + 微渐变 + 顶部 2px accent 线）；标签内容不再各自套「大卡片里的套卡片」以外的装饰。
- **标签**：`border-bottom: 1px solid var(--line)` 的整条基线 + 选中项 2px accent 下划线；
  未选中 `--muted`，hover `--text`；`role="tablist"` / `role="tab"` / `aria-selected` 齐全。
- **速览条**：5 列 `auto-fit minmax(148px,1fr)`，无边框背景块，`--line` 分隔；hover 有 `--accent` 提示可点。
- **折叠**：`details.fold`，summary 用 eyebrow + 粗体 + 灰色提示；默认收起，展开后内容与原来一致。
- **首屏密度**：1440×950 内能看到：hero → 00 解读首屏 → 数据状态 → 01/02 总览开头；390 首屏看到 hero + 温度卡。
- **响应式**：≤1100（总览单列、hero 单列）、≤900（图表横滑，原有）、≤760（顶栏两行、标签横滑、速览 2 列）。
- **深/浅**：`[data-theme="light"]` 只覆盖 token，新组件不例外；两套主题都用同一份 CSS。

---

## 5. 验收对照：每个功能在新结构里的位置

| 功能 | 位置（改后） | 入口 |
|---|---|---|
| 今日市场解读（三层） | 首页 00，首屏之下第一块 | 首屏直接可见 |
| 数据状态 | 解读下的细条 | 直接可见 |
| 主要指数 | 总览左列 01 | 直接可见 |
| 涨跌分布 + 涨跌榜 | 总览右列 02；榜折叠 | 点开折叠 |
| 市场状态四维 | 盘面深看 · 市场状态（默认标签） | 标签 / 速览「广度」「波动」「结构」「ETF」 |
| 波动环境五档（P2） | 盘面深看 · 波动 · 轮动 | 标签 / 速览「波动环境」 |
| 行业轮动观察（P2） | 同上 | 标签 / 速览「领涨阶段」 |
| 行业排行（筛选/排序） | 盘面深看 · 行业排行 | 标签 |
| ETF 份额（3 标签 + 柱） | 盘面深看 · ETF 份额 | 标签 / 速览「ETF 份额」 |
| 5 年份额 × 上证指数 | 盘面深看 · 历史比较 | 标签 |
| 看股：搜索 / 自选 / 最近查看 | hero 右侧搜索 + 右侧 aside | 首屏 |
| 看股：一眼看懂 | K 线上方 4 卡 | 首屏 |
| 看股：关键数据 + 多周期 | 标签「数据 · 表现」 | 默认 |
| 看股：风险 + 行业位置 | 标签「风险 · 行业」 | 1 次点击 |
| 看股：技术指标 | 标签「技术指标」 | 1 次点击 |
| 看股：历史相似走势 | 标签「相似走势」 | 1 次点击 |
| 看股：我的观察 | 标签下方（不藏） | 滚动可见 |
| 形态对比：选窗 | 01 | 首屏 |
| 形态对比：80% 区间 / 主图 | 02 结果报头 + 主图 | 首屏 |
| 形态对比：三个数字 | 标签「统计区间」（默认） | 默认 |
| 形态对比：多周期 + 行业 | 标签「多周期 · 行业」 | 1 次点击 |
| 形态对比：相似片段 / 扫描 | 标签「历史相似片段 · N」 | 1 次点击 |
| 形态对比：回放 | 标签「回放验证」→ 展开 | 2 次点击 |
| 形态对比：方法 | 折叠（PRO） | 专业模式 |
| 我的研究：自选 / 观察 / 历史 | `/research` 三块 | 顶栏 / 看股自选栏 |

---

## 6. 修改文件清单

| 文件 | 改了什么 |
|---|---|
| `today/static/index.html` | hero 收紧（`hero-compact`）+ 说明文案；`#content` 重排：`#todayOverview` 两列、`#todayDepth`（5 标签 + 5 个 `.depth-pane`）；章节号 04→05、05→06、06→07；02 标题改「涨跌分布」；**所有原 id、内部结构保留** |
| `today/static/app.js` | `renderBreadth` 去 `bstats` / `bbar`（重复）、榜单进 `details.fold-ranks`、hint 文案；新增 `setDepthTab` / `renderGlance` 与 `[data-depth]` 委托；`render()` 调 `renderGlance(j)` + `setDepthTab(depthTab)`；`renderRegime` 用 `rotation_obs` 的 leader/duration（上轮已加）；03/04 编号 |
| `today/static/app.css` | 追加 IA v2 段：`.hero-compact`、`.today-overview`、`.today-depth`、`.depth-*`、`.tab-btn`、`.glance-strip/.glance-item`、`.fold-ranks`、`.depth-pane[hidden]`、≤760/两列规则 |
| `stock/static/index.html` | `stats-section` + 5 张 deep-card → `#stockTabs`（4 个 `data-stab`）+ 4 个 `.stock-pane`；其余（quote、verdict、K 线、我的观察、按钮、aside）不动；自选栏底部加 `.watch-foot` |
| `stock/static/app.js` | `setStockTab` + `[data-stab]` 委托 + 初始 `setStockTab('data')`；其余未动 |
| `stock/static/app.css` | `.watch-foot` 样式 |
| `compare/static/app.js` | `renderResult` 模板：`metrics` / `context-grid` / `replayFold` / `cases+scan` 分别进 4 个 `.res-pane` + `#resTabs`；新增 `setResTab`；末尾 `setResTab('stats')`；`bindResult` 绑标签 click；其余未动 |
| `compare/static/app.css` | 追加 IA v2 段（`.tab-btn`、`.res-tabs/.stock-tabs`、`.res-pane[hidden]/.stock-pane[hidden]`、≤760 横滑）+ ≤760/420 顶栏两行修复 |
| `tests/test_ia_v2.py` | **新增** 7 项：今日总览/标签结构、广去重+榜折叠、`setDepthTab`/`renderGlance`、今日 CSS 组件、看股标签/旧 id、compare 4 标签/顺序、`/home` 服务端冒烟 |
| `docs/ia-redesign.md` | 本文件 |
| `README.md` / `today/README.md` | IA v2 入口、页面读取顺序更新、测试数 89 → 96 |

**未改**：任何 `.py` 业务代码（`today/app.py`、`regime.py`、`vol_regime.py`、`insight.py`、`ssim/*`、`stock/app.py`、`compare/app.py`、`scripts/*`）、
API 字段、数据文件、P1/P2 统计 JSON、`glossary.py`、`guide.js`。`git diff --stat` 只包含上面 8 个前端文件 + 测试 + 文档。

---

## 7. 测试结果

- `python tests/run_tests.py`：**96 / 96 PASS**（约 33s；上一轮 89 + `test_ia_v2.py` 7 项）。
- 旧约束未破坏：`test_v1_upgrade.test_today_page_new_hierarchy`（insightPanel < dataQuality < idxTitle < breadthTitle < regimePanel < sectorTitle < etfTitle < shareTitle 的 id 顺序仍在）、
  `test_stock_page_new_sections`、`test_compare_page_simplified_flow_and_pro_only`、`test_p2_vol_rotation.test_today_page_has_p2_panel_and_renderer`、`test_theme.py` 全过。
- 新增测试覆盖：`#todayOverview` / `#todayDepth` / `#glanceStrip`、5 个 `data-depth` 与 5 个 `data-pane`（默认只开 state）、
  `setDepthTab` / `renderGlance` 在 `render()` 里的先后、`bstats`/`bbar` 不再出现、`fold-ranks`、`stockTabs`（4 卡 + 旧 id 位置）、
  `res-tabs`（4 标签 + 扫描在 cases、回放折叠在 replay、method 在标签外）、CSS 组件、`/home` 200 含 `window.ATLAS_GUIDE`。
- Playwright（Python + Chrome，1440×950 深/浅 + 390×844 浅）：4 页 0 console error / 0 pageerror，无横向溢出；
  标签逐一点击后 `hidden` 状态与预期一致；`#glanceStrip` 文本正确；测试后截图与临时脚本已删除（不入仓）。

---

## 8. 约束核对与遗留

**约束核对**

| 约束 | 情况 |
|---|---|
| 不删功能 | 所有原模块、原 id、原渲染函数保留；只是分组 / 折叠 |
| 不改数据源 / 核心算法 | 除新增测试外 0 个 `.py` 改动；`/api/today`、`/api/share_history` 等请求与字段不变 |
| 不改 P1/P2 口径 | 未触 `regime.py` / `vol_regime.py` / 统计 JSON；速览条与 P2 卡仍用同一份 `vol_env` / `rotation_obs` |
| 不新增预测 | 未新增任何预测文案；沿用原 `cannot` / `caveat` / 「不预判明天」 |
| 不为设计改 API | 没有改 API；没有新增字段 |
| 保留深/浅主题 | 新 CSS 全部取 token，无硬编码颜色；深/浅都实测 |
| 原有交互正常 | 标签切换、图表缩放/悬停、筛选/排序、research 自选、对比选窗/回放/存档、专业模式、主题切换都回归过 |
| 不只改首页 | 今日 / 看股 / 形态对比 三页都重排；我的研究补入口 |
| 不是打补丁 | DOM 真的重组（两列 + 包 pane + 标签），旧布局的「一路平铺」已不存在 |

**已知取舍 / 遗留（不阻塞）**

1. 标签是「隐藏而非删除」：首屏变短，但页面总高度仍含全部内容（tab 切到哪个算哪个）。390 首页仍 5317px（移动端标题大、图表高）。
2. 390 宽的 5 个深度标签是横向滚动（第 5 个「历史比较」需滑动）；没有加左右渐变提示，可后续补。
3. `.bstats` / `.bbar` 的旧 CSS 规则还留在 `today/static/app.css`（已无 DOM 使用）；为减风险这轮没删。
4. 今日 hero 原 4 个「胶囊」是纯 `<span>` 内容标签（不是链接），文案仍写「申万一级」；没改成锚点（锚点会落到隐藏 pane 上，需事件代理，故未做）。
5. 形态对比 `统计区间` 标签只有三个数字（80% 区间摘要与主图在上方报头区，属于同屏 L1）；若后续觉得稀疏，可把摘要一起搬进标签，但会削弱首屏结论。
6. 未做自动化视觉回归（截图仅人工核对后删除）；布局变化靠 DOM 断言 + Playwright 尺寸/溢出断言兜底。

