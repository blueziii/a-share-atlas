# 视觉 v3「纸本晨报」：全站视觉重设计

> 2026-12-31。范围：`/home`（A股·今日）、`/stock/`（看股）、`/compare/`（形态对比）、`/research`（我的研究）、
> `/compare/about`（方法与验证）五个页面，以及跨页共用的主题切换。
> **只改「外观」**：配色 / 字体 / 版式质感 / 组件样式 / 图表配色 / 品牌印。
> 功能、数据源、算法、API 字段、IA v2 的页面结构、DOM id 与交互一律不动。

## 0. 一句话结果

| 页面 | 改前（夜读研究档案） | 改后（纸本晨报） | 1440 高度 |
|---|---|---|---|
| A股·今日 `/home` | 墨绿黑底 + 荧光黄绿强调，深色默认 | 象牙纸 + 墨字 + 靛蓝交互 + 朱砂印；**默认浅色**，`data-theme="dark"` = 夜版 | 2563 → **2382** |
| 看股 `/stock/` | 同上（深色） | 同一套纸本；K 线区改纸面透明底 | 2150 → **2164** |
| 形态对比 `/compare/` | 同上（深色） | 同一套纸本；刊头示意图改走 token | 2478 → **2477** |
| 我的研究 `/research` | 同上（深色） | 同一套纸本 | 1057 → **1044** |
| 方法与验证 `/compare/about` | 同上（深色） | 同一套纸本（文档去卡片、变分栏文档） | 5956（不变） |

- 新增/改写的只有 **CSS 与主题相关的一小段 JS/HTML**：0 个业务 `.py` 改动（只有 `compare/app.py` 的 `/about` 模板里内联的 boot 脚本 / 切换脚本换了默认值）。
- 测试 **96 → 103**（`test_theme.py` 按新主题改写 + 新增 `tests/test_visual_v3.py` 7 项）。
- Playwright 实测 1440×950 / 390×844 × 浅/深：5 个页面 0 console error、`scrollWidth === innerWidth`（无横向溢出）；
  主题切换按钮点击 → `localStorage['atlas-theme']` 在 4 个页面间一致生效。

---

## 1. 设计方向：从「夜读研究档案」到「纸本晨报」

旧的视觉是「夜读研究档案」：墨绿黑底、象牙白字、荧光黄绿强调、深色为默认。
v3 换成一个**印刷品**的方向——**纸本晨报（MORNING EDITION）**：

- **纸**：暖象牙色纸底 + 极细的纸纤维颗粒（SVG `feTurbulence` 噪点，`opacity .05`，固定定位不随滚动）。
- **墨**：文字 = 近黑墨色（`#191713`），标题用 Noto Serif SC 900；数字用 Georgia（报纸用的衬线数字）。
- **靛**：交互强调 = 靛蓝（`--accent: #1f4b8c`）——章节号、眉标、标签下划线、链接 hover、聚焦框。
- **朱**：品牌印 + 标题里的「题眼」 = 朱砂红（`--seal: #b23a24`）——「A股**今日**」「形态**对比**」「看**股**」「我的**研究**」的第二个词。
- **版式**：版面不再是一叠「卡片」，而是**墨线分栏**——`.panel` 无边框、透明底、只在顶部一条墨线；
  章节号 `01/02/03…` 是靛蓝衬线数字；总览两栏之间一条**竖栏线**（报纸分栏）。
- **默认浅色**：新视觉以纸本为主；`<html data-theme="dark">` 是同一套 token 的**夜版**（墨蓝黑 `#101214` + 暖象牙字 + 亮靛蓝 `#8fb2f2` + 同款朱砂）。

### 1.1 色彩 token（`today/static/app.css` 与 `compare/static/app.css` 各一份，值相同）

| token | 浅色（默认，纸本） | 夜版 `[data-theme="dark"]` | 用途 |
|---|---|---|---|
| `--bg` | `#f1ece0` | `#101214` | 纸底 |
| `--bg-deep` | `#e6dfce` | `#08090a` | 深一档纸 |
| `--panel` / `--panel-soft` | `#faf6ea` / `#f4efe1` | `#16191c` / `#131518` | 面板纸（卡片） |
| `--chart-bg` | `#faf6ea` | `#131518` | 图表底 |
| `--line` / `--line-strong` | `rgba(28,25,19,.14)` / `.34` | `rgba(236,229,213,.13)` / `.28` | 细墨线 / 强墨线 |
| `--text` / `--text-soft` | `#191713` / `#37332b` | `#ece6d6` / `#c8c2b0` | 墨字 / 次级字 |
| `--muted` / `--faint` | `#645f53` / `#8f8878` | `#949080` / `#68655a` | 辅助 / 最弱 |
| `--accent` / `--accent-2` | `#1f4b8c` / `#2c5fa8` | `#8fb2f2` / `#a9c8fa` | 靛蓝交互 |
| `--seal` | `#b23a24` | `#dd5a3e` | 朱砂印（品牌印 / 题眼 / 强调） |
| `--up` / `--down` | `#be3627` / `#0b7a63` | `#ff6b52` / `#3dd6a3` | 红涨 / 绿跌（中国习惯） |
| `--violet` / `--gold` | `#5b4a9e` / `#8a671c` | `#b7a2ff` / `#e0c07a` | 图表：紫线 / 上证 |
| `--ink-on-accent` | `#f7f2e4` | `#0e1422` | 强调底上的字 |
| `--surface-bar` / `--surface-toolbar` / `--surface-drawer-*` / `--surface-pop` … | 纸色系 | 墨色系 | 顶栏 / 工具条 / 抽屉 / 浮层 |

`--ink-rgb` / `--hl-rgb` / `--accent-rgb` / `--seal-rgb` / `--up-rgb` / `--down-rgb` / `--violet*-rgb` /
`--gold-rgb` 等「带 alpha 用」的 rgb 三元组同步更新——新样式零硬编码颜色，深浅都走 `var(--…)`。
`stock/static/app.css` 顶部只放图表线色：`--c-ma5 / --c-ma10 / --c-cross-bg` 浅色=默认、夜版进 `[data-theme="dark"]`。

### 1.2 字体

| 变量 | 改前 | 改后 |
|---|---|---|
| `--font-serif` | Noto Serif SC（600 标题） | 不变，但标题用到 **900**、字距收紧（`-.045em`） |
| `--font-sans` | Noto Sans SC | 不变（正文 14px/1.68） |
| `--font-label` | Bahnschrift | 不变（眉标 / 小标签，字距 .2em 左右） |
| `--font-num` | Noto Serif SC | **Georgia**, "Noto Serif SC", "Times New Roman", serif —— 报纸数字 |

### 1.3 版式规矩（新定的统一约定）

- **刊头**：`.hero::before` 从「荧光圆环装饰」改成**粗-细双墨线**（3px + 1px，通栏，贴顶栏下方）；`.hero` 不再 `overflow:hidden`。
  标题 `h1.hero-title` = serif 900；`.outline` 不再描边，直接 **朱砂实色**；`em` 高亮条改朱砂底色（`rgba(seal,.24)`）。
  首屏的 4 个「原则 / 栏目」小方签：白底透明 + 1px 墨线 + 朱砂小方点。
- **版心 `.panel`**：`border: 0; background: transparent; box-shadow: none; border-radius: 0; border-top: 1px solid var(--line-strong); padding: 24px 0 20px`，
  `::before` 的荧光顶条 `display:none`。特例重新声明：`.dq-panel`（数据状态条，仍是细框）、`.method-panel`、`.regime-panel`、`.depth-pane > .panel`（深看面板不再压一条顶线）。
- **章节头**：`.section-num` 42px 靛蓝 Georgia；`.head-copy .eyebrow` 靛蓝、字距 .2em；`h2` 27px/700。
- **卡片（icard / regime-card / p2-card / insight-block / nbig>div / shm / fold / glance-item / case / context-block / stat / ind / vcard …）**：一律「平纸」——
  `background: transparent`；有框的保持 1px 墨线；`.regime-card` / `.vcard` / `.context-block` / `.watch-panel` / `.quote-card` 顶部 2px 墨线或朱砂/墨线框；
  `.hero-card`（市场温度 / 研究原则）= 1px 墨线 + **右下 7px 硬阴影**（铅印压痕感）。
- **分段控件 `.seg`**：浅色下选中 = 黑底反白（`background: var(--text); color: var(--bg)`），夜版自动反过来；`.pill-btn.on`、`.etf-tab.on span`、`.quick-flow b` 同款。
- **标签 `.tab-btn` / `.res-tabs` / `.depth-tabs`**：基线 `--line-strong`，选中 2px 墨线 + 字重 600（不再是荧光下划线）。
- **速览条 `.glance-strip`**：去掉一格格小方框 → 无框分栏（`border-left: 1px solid var(--line)`，首项无），选中 = 靛蓝浅底 + 底部 2px 靛蓝。
- **表格**：`table.tbl th` 底部实线 `var(--text)`，`td` / `.secrow` / `.rk` / `.scan-item` 虚线 → **1px 实线**；`.rptable`、`.perf-row` 同步。
- **柱状图 / 占比条**：荧光渐变 → 平涂 `var(--up)` / `var(--down)`；`.pulse-bar` 去掉 gap 背景。
- **表单**：输入框 / 下拉 / 按钮 / 图标按钮全 `border-radius: 0`，浅色下透明底 + `--line-strong` 边；聚焦 = 靛蓝边。
- **纸**：`body::before` 从「72px 网格」改成 **220px 纸纤维噪点**（`feTurbulence` + `saturate 0`，`opacity .05`），`mask-image: none`。
- **页脚**：`border-top: 3px double var(--line-strong)`（双墨线），底色透明。

### 1.4 品牌印 / favicon

- `.brandmark`（顶栏 + 页脚）从「荧光黄绿方块」→ **朱砂方块 + 米白「鉴」**（`background: var(--seal); color: #fbf6e9`）。
- 5 个页面的 favicon data-URI：底 `#b23a24`、字 `#fbf6e9`（原来是 `#d7f26b` / `#0b0f0e`）。

---

## 2. 逐页改了什么（外观）

### 2.1 A股·今日 `/home`

- 刊头：双墨线 + 朱砂「今日」+ 朱砂高亮词「看完」；`hero-principles` 小方签（墨线 + 朱砂点）。
- 市场温度卡：墨线方框 + 7px 硬阴影 + 顶部 4px 墨条（去掉四角的荧光角标）；`-1.79%` 用 Georgia；涨/平/跌条平涂；`LIMIT UP / AMOUNT` 数字 Georgia。
- 00 今日市场解读 / DATA QUALITY / 盘面深看 / METHOD：面板去卡片，墨线分栏（见 §1.3）。
- **01 主要指数 ｜ 02 涨跌分布**：≥1101px 两栏之间加 **竖栏线**（`.today-overview > .panel + .panel { border-left: 1px solid var(--line); padding-left: 30px }`，左栏 `padding-right: 30px`，`gap: 0`）。
- 指数卡 `.icard`：透明底 + 1px 墨线 + 顶部 24px 涨跌色小条（保留）；hover 不再浮起（`transform: none`），改墨线边。
- 涨跌分布 13 桶：红绿平涂（去渐变）；涨跌榜 / 行业 / ETF 表：虚线 → 实线。
- 盘面深看 5 标签：墨色下划线 + 靛蓝速览条（无框）；`04 波动·轮动` 两张卡（`.p2-card`、`.ve-row`、`.rt-stage`）透明底、`[open]` 折叠框照旧。
- 深色夜版：同一份 DOM，`[data-theme="dark"]` 覆盖 token。

### 2.2 看股 `/stock/`

- `.stock-hero`：顶部 3px 墨线 + 底部 1px 墨线；`看<em>股</em>` 的「股」朱砂实色（不再描边）。
- 报价卡 `.quote-card`：1px 墨线 + 6px 硬阴影；价格 Georgia 400。
- 一眼看懂 `.vcard`：透明底 + 顶部 2px 墨线。
- K 线卡 `.chart-card`：不再套卡片 → 顶部一条墨线；`.stock-chart` 纸面透明底、无内阴影（删掉旧「浅色主题下压暗 K 线区」的两条 `:root[data-theme="light"]` 规则）。
- 「数据·表现 / 风险·行业 / 技术指标 / 相似走势」4 标签：墨色下划线；各 `.deep-card`（关键数据 / 多周期 / 风险 / 行业 / 技术指标 / 相似 / 我的观察）= 顶部墨线分栏（去卡片）。
- 自选栏 `.watch-panel`：透明底 + 顶部 2px 墨线；`.watch-item` 透明底墨线。
- 「带着这只股票去形态对比 →」：墨线按钮，hover 反白（黑底纸字）。

### 2.3 形态对比 `/compare/`

- 刊头同 `/home`：双墨线 + 朱砂「对比」；`.hero-card`（研究原则）墨线框 + 硬阴影，`80%` 朱砂 Georgia；**刊头小示意图 SVG 改走 token**：
  原写死 `#b79bff / #eee9dc / #d7f26b / #c4abff / #8d79c8 / #0b0f0e` 的 `fill / stroke` 全删，改成 `.hb-*` class（`.hb-grid/.hb-band/.hb-edge/.hb-path/.hb-path2/.hb-path3/.hb-now/.hb-dot/.hb-dot2/.hb-tnow/.hb-trange/.hb-tshape`），
  由 `compare/static/app.css` 的 `.hero-band .hb-*` 规则喂 `var(--violet) / var(--text) / var(--accent) / var(--ink-rgb)`——深浅主题自动跟着变。
- 吸顶工具条：毛玻璃 → 纸底实底；底部 1px 墨线；`is-stuck` 阴影变一条细墨线投影（`0 8px 0 -7px`）。
- 01 选一段走势（`.picker-panel`）/ 02 对照结果（`.result-panel`）：面板去卡片；`chart-frame` 无内阴影。
- 三步导读 `.quick-flow`：无底色、上下墨线，序号方块黑底反白。
- 结果区：`quote-row` 下墨线、三个数字 Georgia 400、`metrics` 下墨线；`.context-block`（多周期 / 行业）透明底 + 顶部 2px 墨线；`.mtfcard` 透明底（左 2px 涨跌色条保留）；
  `reading-note` 左墨线；`count-pill` 圆角 → 0；`.case` 透明底墨线；`.scan-item` / `.dims-row` 实线；`.track-cell` 透明底。
- 回放 / 方法折叠、研究档案抽屉（纸底、左侧墨条）、更新进度浮层（墨线框 + 硬阴影）、toast：`border-radius: 0`。

### 2.4 我的研究 `/research`

- `.research-hero`：顶部 3px 墨线 + 底部 1px 墨线；「我的<em>研究</em>」朱砂实色；`.research-counts b` 用 Georgia。
- 3 个 `.panel`（自选股 / 个股观察记录 / 历史分析记录）：沿用今日页的墨线分栏与靛蓝章节号。

### 2.5 方法与验证 `/compare/about`

- 文档页：`.doc` 去卡片（`border: 0; background: transparent; box-shadow: none`）、`padding: 26px 0 34px`；
  `h1/h2/h3` 700；`h2` 下墨线；表格 `th` 透明底 + 下墨线；`code/pre` 圆角 0；`blockquote` 左墨线透明底。
- 顶栏 / 页脚的朱砂印、主题切换默认浅色同其它页（`compare/app.py` 里 `/about` 模板的内联 boot 脚本改了）。

---

## 3. 实现方式

| 文件 | 改动 |
|---|---|
| `today/static/app.css` | ① 头部 `:root {…}` 整块换成浅色纸本 token（含 `--seal` / `--seal-rgb` / `--font-num: Georgia…`）；② 原 `:root[data-theme="light"] {…}` 块 → `:root[data-theme="dark"] {…}`（夜版值）；③ 所有 `:root[data-theme="light"] …` 选择器 → `:root[data-theme="dark"] …`；④ 文件末尾追加 **「视觉 v3 · 纸本晨报」** 覆盖层（今日 + 我的研究） |
| `compare/static/app.css` | 同上 4 步（形态对比 + 文档页 + 看股共用的基础样式） |
| `stock/static/app.css` | 顶部图表线色：浅色值 = 默认、夜版进 `:root[data-theme="dark"]`；删掉 2 条旧的 `:root[data-theme="light"]` 压暗规则；末尾追加视觉 v3 覆盖层（看股） |
| `today/static/app.js`、`compare/static/app.js`、`stock/static/app.js` | 图表调色板 fallback 十六进制换成新色；`themeToggle` 逻辑反过来：`dark = data-theme==='dark'`，点击 `next = dark ? 'light' : 'dark'`，夜版才 `setAttribute('data-theme','dark')`，浅色 `removeAttribute` |
| `today/static/research.js` | 同上的 `themeToggle` 反向逻辑 |
| `today/static/index.html`、`research.html`、`compare/static/index.html`、`stock/static/index.html` | boot 脚本：`localStorage.getItem('atlas-theme')==='dark'` 才设 `data-theme="dark"`（并改 `color-scheme`/`theme-color`）；`<meta name="color-scheme" content="light">`、`theme-color #f1ece0`；favicon 朱砂印 |
| `compare/app.py` | `/about` 模板里的 boot 脚本、meta、favicon、内联主题切换脚本同步反向 |
| `compare/static/index.html` | 刊头小示意图 SVG：删 6 个写死颜色，加 `.hb-*` class（几何不变） |
| `tests/test_theme.py` | 按新主题重写：默认浅色 token / 夜版覆盖块 / boot 脚本 `==='dark'` / JS 切换逻辑 / 图表线色 / about |
| `tests/test_visual_v3.py` | **新增 7 项**：今日视觉层、Georgia 数字、compare 视觉层、刊头 SVG 走 class、看股视觉层、朱砂品牌印+favicon、服务端 `/home`/`/research` 默认浅色冒烟 |
| `docs/visual-redesign.md` | 本文件 |
| `README.md`、`today/README.md` | 设计语言描述、主题默认（浅色默认 / 夜版）、测试数 96 → 103、文档索引 |

**未改**：`today/app.py`、`today/regime.py`、`vol_regime.py`、`insight.py`、`ssim/*`、`stock/app.py`、`scripts/*`、
`glossary.py`、`guide.js`、任何 API 字段、数据文件、P1/P2 统计 JSON、IA v2 的 DOM 结构与全部 id。

### 3.1 CSS 的写法约定（后续维护）

- **token 在文件头**（`:root` = 浅色纸本；`:root[data-theme="dark"]` 在文件中部、原「白色主题」块位置），**视觉层在文件尾**。
  视觉层是一段带 `/* 视觉 v3 · 纸本晨报 MORNING EDITION */` 抬头的覆盖规则，后面跟自己的 `@media (max-width:760px)` 小段——
  因为它在原响应式 `@media` 之后，所以**移动端的覆盖要在视觉层里再写一遍**（已写）。
- 覆盖层里改 `.panel` 的 `padding` 会盖掉原 `.dq-panel / .method-panel / .regime-panel` 的 padding（同优先级、后者胜），
  所以视觉层内**重新声明**了这几个特例；同理 `.today-overview` 的 `gap` 在 `≥1101px` 单独一条 `@media`。
- 新样式**不写死颜色**；只有品牌印上的米白字 `#fbf6e9` 和纸纹噪点 SVG 是字面量。

---

## 4. 验收

### 4.1 尺寸 / 溢出 / console（Playwright + Chrome，1440×950 与 390×844，浅 + 深）

| 页面 | 1440 高度（修改前 → 后） | 390 高度 | 横向溢出 | console error |
|---|---|---|---|---|
| `/home` | 2563 → **2382** | 5144 | 无（sw = iw = 1440 / 390） | 0 |
| `/stock/?code=sz300979` | 2150 → **2164** | 3015 | 无 | 0 |
| `/compare/?code=sz300979&period=d` | 2478 → **2477** | 3555 | 无 | 0 |
| `/research` | 1057 → **1044** | 1140 | 无 | 0 |
| `/compare/about` | 5956（不变） | 8295 | 无 | 0 |

- 浅 / 深两套各跑一遍，数字一致（同一份 DOM，只换 token）。
- 主题切换实测：默认无 `data-theme`（浅色，按钮「☾ 深色」）→ 点击 → `data-theme="dark"`、`localStorage['atlas-theme']='dark'`、按钮「☀ 白色」→ 到 `/compare/` 仍 dark → 再点 → 回浅色 → `/research` 浅色。4 页一致。
- 逐标签点击回归：今日 5 个深度标签 / 看股 4 个 / 形态对比 4 个（含回放 `loadReplay`）全部切换正常；研究档案抽屉能开。
- 截图 1440 浅/深、390 浅逐页人工核对（截图与临时脚本不入仓）。

### 4.2 测试

- `python tests/run_tests.py`：**103 / 103 PASS**（约 28s；96 → 103）。
- 旧约束仍过：`test_v1_upgrade` 的 id 顺序、`test_ia_v2` 的标签结构、`test_p2_vol_rotation` 的 P2 面板、`test_theme` 的 token / 切换 / 图表读取。
- `test_theme.py` 的新断言：浅色默认 token（`--bg: #f1ece0`、`--text: #191713`、`--accent: #1f4b8c`、`--ink-rgb: 28, 25, 19`、`--seal: #b23a24`）；`[data-theme="dark"]` 覆盖块（`--bg: #101214` …）；
  旧夜读色（`#0a0f0d` / `#d7f26b` / `#eee9dc`）在 today / compare 的 CSS 里不再出现；4 页 boot 脚本 `==='dark'`；3 个 app.js + research.js 的切换方向。
- `test_visual_v3.py` 的 7 项：见 §3 表。

---

## 5. 约束核对

| 约束 | 情况 |
|---|---|
| 不删功能 | 所有模块、id、渲染函数、交互保留；只改样式（+ 主题默认值） |
| 不改数据源 / 算法 / API | 0 个业务 `.py` 改动（`compare/app.py` 只动了 `/about` 的 HTML 模板字符串）；没有新增/删改 API 字段 |
| 不改 IA v2 结构 | 没有动 `#todayOverview` / `#todayDepth` / `#stockTabs` / `#resTabs` 等任何 DOM 结构或 class 名（新增的只有 compare 刊头 SVG 的 `.hb-*` class） |
| 不动 P1/P2 口径 | 未触 `regime.py` / `vol_regime.py` / 统计 JSON |
| 深浅主题都保留 | 默认浅色 + `data-theme="dark"` 夜版；同一份 CSS、同一份 DOM；新样式零硬编码颜色（除品牌印字与纸纹） |
| 原有交互正常 | 主题切换、标签切换、图表缩放/悬停、筛选/排序、自选、回放、档案抽屉、专业模式 均回归 |
| 4 个入口 + 方法页都改 | §2 逐页；不是只改首页 |

## 6. 遗留 / 取舍

1. **默认主题从深色翻成浅色**：`localStorage` 里没有 `atlas-theme` 的老用户会第一次看到纸本浅色；按钮一下即可回夜版（会记住）。旧的 `'light'` 存储值仍有效（= 浅色）。
2. 视觉层是**追加式覆盖**而不是把旧规则删干净：`today/static/app.css` / `compare/static/app.css` 里仍有旧版（夜读）的 `border-radius: 2px`、渐变、阴影规则被后面的视觉层盖住；为减风险这轮没全删（与 IA v2 时的取舍一致）。
3. 纸纹噪点是 `position: fixed` 的伪元素 + `feTurbulence`：静态、无动画，实测无 console error；在很老的显卡上开滤镜可能有 1 帧成本。
4. `.seg` 选中态用「黑底反白」（`var(--text)` 底 / `var(--bg)` 字）；夜版自动是「象牙底黑字」。如果以后加第三套主题，需要检查这对反转。
5. 刊头 `.hero::before` 双墨线在 `≤760px` 依然 3px+1px（没有缩），390 实测正常。
6. 未做自动化视觉回归（截图仅人工核对后删除）；靠 `test_visual_v3.py` 的 CSS/HTML 断言 + Playwright 尺寸/溢出/console 断言兜底。
