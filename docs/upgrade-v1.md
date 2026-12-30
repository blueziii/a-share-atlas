# A股图鉴 · 产品升级 V1.0 — 实施记录

> 2026-12-30。本文件记录 V1.0 实际改了什么（新旧页面结构对比 / 完成的功能 / 测试 / 未解决 / 建议）。
> 约束遵守：没重写数据采集；没改原有指标计算结果；已有 API 只加字段不删改；没删专业功能；
> 没加任何「上涨概率 / 买卖信号」；深色视觉保留（白色主题上轮已有）；桌面 + 移动可用。

---

## 1. 一句话

把「专业计算留在后台、通俗解释放前台」落到三个既有页面 + 一个新增入口：

- **A股·今日**：新增 **今日市场解读**（原始事实 / 规则推断 / 不确定，三层），首屏下第一块；
  重排为 01 主要指数 → 02 上涨与下跌 → 03 市场状态 → 04 行业排行 → 05 ETF 份额变化 → 06 历史比较。
- **看股**：新增 **一眼看懂**（趋势 / 相对大盘 / 风险 / 位置）、风险分析、行业位置、历史相似走势、我的观察；
  MA / MACD / RSI / KDJ 保留并补通俗解释。
- **形态对比**：加「三步开始」提示，六维相似度、全市场扫描、METHOD 收进**专业模式**；
  样本数量 / 历史样本范围 / 80% 区间 / 回撤分布 / 统计不确定性照常显示。
- **新增「我的研究」`/research`**：自选股 / 个股观察记录 / 历史分析记录（本机 localStorage）。
- **统一指标解释体系**：`glossary.py`（33 个指标 × 七件套）+ `today/static/guide.js`（`AtlasGuide.pop()`）；
  各页可展开「指标名 / 当前值 / 状态 / 通俗解释 / 能说明什么 / 不能说明什么 / 来源口径」。
- **专业模式**（全局偏好，`localStorage['atlas-pro']`）：`html[data-pro="1"]` 才显示 `.pro-only`；
  不复制第二套页面。

---

## 2. 新旧页面结构对比

### 2.1 A股·今日 `/home`

| | 旧（commit 588b31b） | 新（V1.0） |
|---|---|---|
| 首屏 | Hero + 市场温度卡（中位、涨跌、涨停跌停、成交额） | 不变（仍保留主要指数以外的「温度卡」） |
| 正文顺序 | dataQuality → **市场状态(regime)** → continueBar → 01 指数 → 02 市场温度 → 03 行业 → 04 ETF → 05 五年图 → method | **00 今日市场解读（新）** → dataQuality → continueBar → **01 主要指数** → **02 上涨与下跌** → **03 市场状态** → **04 行业排行** → **05 ETF 份额变化** → **06 历史比较 · ETF 份额 × 上证指数** → method |
| 新内容 | — | `#insightPanel`：一句话（label + headline）+ 3 栏 = ① 原始事实 ② 分析推断（规则） ③ 不确定 / 不能推出；数据不足→直接说「数据不足，不生成解读」，不硬编 |
| 指标解释 | 无 | 市场温度 / 市场状态四个卡片下加 `details.gi`：市场广度、涨跌中位数、涨跌停、成交额、vol20、行业结构、ETF 资金（七件套） |
| 专业层 | 只有一段 method details | 新增 `.pro-only`「PRO / 口径与历史验证」：288 个检验、4 条通过、口径与样本；**专业模式**才显示 |
| 接口 | `/api/today` 原有字段 | 原字段全保留，**新增 `insight`** 字段（规则化 JSON；可缺省，前端能处理 null） |

### 2.2 看股 `/stock/`

| | 旧 | 新 |
|---|---|---|
| 头部 | 搜索 + quote-card（名称/价格/涨跌/52周） | 保留 + 右上「专业模式」 |
| 首屏新增 | — | **`#stockVerdict` 一眼看懂**（4 卡）：趋势状态（规则：价>MA20>MA60 且 20日>0 → 偏强…）、相对大盘 20 日、风险（最大回撤 / 20日波动 / 52周位置）、52周位置 |
| K 线 / 关键数据 | 已有 | 保留不动 |
| 新增区块 | — | **风险分析**（20/60 日波动、1年最大回撤、52周位置、距高/距低 + 指标解释）；**行业位置**（申万一级 20/60 日排名、行业中位/平均，新 API 字段 `industry`）；**历史相似走势**（调 `/compare/api/analog`，近窗口 top3 + 样本数 + 提示「历史相似≠未来重演」）；**我的观察**（textarea 记一笔→localStorage；「我的研究」也看得到） |
| 技术指标 | MA/RSI/MACD/KDJ/量比 卡片 | 不变；下方加 `.pro-only` 指标口径块（公式、口径、非买卖信号），每个指标加 `details.gi` 通俗解释 |
| 接口 | `/api/stock` 原字段 | 原字段全部保留，**新增 `industry`** 顶层字段（`{available, sw1, sw2, items:[{window:20/60, rank, n, pct, ret_pct, ind_median_pct, ind_avg_pct}]}`） |

### 2.3 形态对比 `/compare/`

| | 旧 | 新 |
|---|---|---|
| 操作入口 | 搜索 + 周期 + 看未来 + 拖区间 | 同样；**上面加「三步开始」提示条**（① 选股票 ② 选周期 ③ 拖区间 → 自动出结果；进阶参数 → 专业模式） |
| 结果第一层 | 80% 区间 / 覆盖率 / 紫线说明 | 不变；下面加 `guide-row` 7 个指标解释（80% 区间、紫线、样本数、样本外覆盖率、波动估计、回撤分布、相似度） |
| 复杂参数 | 六维分、全市场扫描、METHOD 一直可见 | 收进 `.pro-only`（专业模式才显示）；研究档案、CSV、复制链接、看股等专业功能仍在原位 |
| 保留的统计 | 样本数、覆盖率、区间、回撤、多周期、同行业 | 全部保留；新增 no-probability 承诺不变 |

### 2.4 新增「我的研究」`/research`

| 块 | 来源（localStorage） | 内容 |
|---|---|---|
| 01 自选股 | `atlas_stock_watch_v1`（看股页 ☆ 加自选） | 名称/代码/价格/涨跌/20日；可刷新行情（`/stock/api/quotes`）、移除、去「看股」 |
| 02 个股观察记录 | `atlas_stock_notes_v1`（看股页「记一笔」→ 新增） | 记录文字 + 时间 + 股票链接；可删除 |
| 03 历史分析记录 | `ssim_saved_v1`（形态对比「存入档案」） | 股票 / 周期 / 窗口 / 80% 区间 / 覆盖 / 波动；「打开对照」恢复原窗口；可删除 |
| 统计条 | 三处计数 | `N 只自选 · M 条观察记录 · K 条分析档案` |

导航：三个旧页顶栏都加了「我的研究」；新页的 `nav` 四项：A股·今日 / 看股 / 形态对比 / 我的研究。

### 2.5 全局（四页共用）

- 顶栏：**专业模式** 开关（`#proToggle`，`localStorage['atlas-pro']` → `html[data-pro]`）；白色/深色主题（既有）。
- `<!-- ATLAS_GUIDE -->` 占位 → 后端注入 `window.ATLAS_GUIDE`（`glossary.all_dict()`）+ `guide.js`（由 `/home`、`/research`、`/compare/`、`/compare/about`、`/stock/` 五处注入）。
- 专业模式是**纯 CSS**：`html:not([data-pro="1"]) .pro-only { display:none }`，不重新渲染、不复制页面。

---

## 3. 统一指标解释体系

**数据源**：`glossary.py` 的 `GUIDE`（33 条），每条固定 6 段文案（name / what / can / cannot / source / caliber）；
`glossary.describe(key, value, state)` → 七件套 dict（含当前值、状态由调用方传入）。

**前端**：`today/static/guide.js` 的 `AtlasGuide.pop(key, {value, state, label})` 生成 `<details class="gi">`：

```
指标名称 · 当前数值 · 状态描述
通俗解释
能说明什么 | 不能说明什么
数据来源 / 口径
```

覆盖重点指标示例：`market_breadth`（上涨占比）、`median_return`（涨跌中位数）、`limit_updown`（涨停/跌停）、
`turnover`（成交额）、`vol20` / `vol_percentile` / `mdd_5y`（波动与回撤）、`industry_strength` / `leader_duration` /
`top3_share`（行业结构）、`etf_net` / `etf_streak`（ETF 资金）、`trend_state` / `rel_market` / `range_pos` /
`vol20_stock` / `vol60_stock` / `mdd1y` / `volume_ratio` / `ma_bias` / `rsi14` / `macd` / `kdj` / `industry_rank`、
`band80` / `purple_line` / `similarity` / `sample_n` / `coverage_measured` / `mdd_dist` / `vol_est`、`ret20`、`index_pct`。

规则化：文案是固定字符串（Python），非 AI 现编；`tests/test_v1_upgrade.py` 校验每条都有「不能说明什么」边界词。

---

## 4. 今日市场解读（`today/insight.py`）

- **输入**：`/api/today` payload 的 `breadth / indexes / sectors / regime / data_quality`（不联网、不调模型）。
- **输出 JSON**：`{ok, asof, tone, label, headline, summary, facts[], inferences[{title,text,basis}], uncertainty[], missing[]}`。
- **事实层**：上证指数 + 涨跌家数 / 上涨占比 / 涨跌中位数 / 成交额 / 涨停跌停（直接来自 payload）。
- **规则推断**（阈值写进文案，可复核）：
  - 基调：上涨占比 ≥65% 普涨、≥55% 偏强、≤35% 普跌、≤45% 偏弱、其余分化；
  - 指数 vs 个股：中位数 − 上证 pct 差 ≥+0.5 / ≤−0.5 个百分点 → 个股强于权重 / 权重相对抗跌 / 同步；
  - 涨停跌停：跌停≥20 且 > 涨停 → 情绪偏冷；涨停≥40 且 > 2×跌停 → 偏暖；否则中性；
  - 波动：`regime.volatility.vol20_pct` + 近 5 年分位 + 状态（**注明只有「波动→未来波动」通过验证，不判涨跌**）；
  - 行业：31 个行业中上涨数、领涨/领跌（等权平均）；
  - ETF：当日/近 5 日估算净申购、连续天数、公示日；标明为份额法近似。
- **不确定层**：固定 3 条 + 数据质量非 normal 时追加 + ETF 不可用时追加；明确「不是预测 / 不是买卖建议」。
- **数据不足**：`n<500` 或 涨跌家数/中位数/指数 缺 → `ok=false` + `reason=数据不足…`，前端只显示提示；
  `/api/today` 对旧缓存 payload 会现场补算 `insight`（`setdefault` 逻辑）。

---

## 5. 修改文件

| 文件 | 改动 |
|---|---|
| `glossary.py`（新） | 33 个指标七件套 + `describe/all_dict` |
| `today/insight.py`（新） | 规则化今日解读 |
| `today/static/guide.js`（新） | `AtlasGuide.pop/mark` + 专业模式开关 |
| `today/static/research.html` / `research.js`（新） | 我的研究页 |
| `today/app.py` | import insight/glossary；`build()` 加 `insight`；`api_today` 补 insight；`/home` 注入 guide；新增 `/research` |
| `today/static/index.html` | 加 `<!-- ATLAS_GUIDE -->`、导航、proToggle；`#insightPanel`；重排 01–06；标题改名 |
| `today/static/app.js` | `renderInsight`；breadth/regime 加 guide-row；regime-pro pro-only；`render(j)` 调 `renderInsight` |
| `today/static/app.css` | V1.0 样式（insight、gi、pro-only、research） |
| `stock/app.py` | `_guide_inject`；`/` 注入 guide；`/api/stock` 加 `industry`（`ssim.industry.strength` 20/60 日） |
| `stock/static/index.html` | guide 注入位、导航、proToggle；`stockVerdict`、`stockRiskCard`、`stockIndustryCard`、`stockSimilarCard`、`stockNotesCard`；pro-only 口径块 |
| `stock/static/app.js` | `trendState`/`renderVerdict`/`renderRisk`/`renderIndustry`/`loadSimilar`/`renderNotes`/`saveNote`；renderMeta 调用；notes 绑定 |
| `stock/static/app.css` | V1.0 看股样式 |
| `compare/app.py` | `_guide_inject`；`/` 与 `/about` 注入；about 顶栏加导航/proToggle |
| `compare/static/index.html` | guide 注入位、导航、proToggle、`quick-flow` 三步提示 |
| `compare/static/app.js` | `_gp`；verdict 后 guide-row；dimsRow/全市场扫描/METHOD 加 `pro-only` |
| `compare/static/app.css` | V1.0 样式 + quick-flow + pro-tag |
| `tests/test_v1_upgrade.py`（新） | 13 项 |
| `README.md` / `today/README.md` | 文档入口与功能说明（见下） |
| `docs/upgrade-v1.md` | 本文件 |

未改：`ssim/` 算法、`today/market.py`、`today/etf_flow.py`、`today/regime.py`、`ssim/panel.py`、`api` 已有字段名。

---

## 6. 测试结果

```
python tests/run_tests.py   →  71 / 71 PASS  (约 25s)
  其中新增 test_v1_upgrade.py 13 项：
    glossary 七件套完整性 / describe；insight 三层+阈值+数据不足拒绝（含真实缓存）；
    今日页结构顺序；看股新 section；compare quick-flow+pro-only；guide.js/css；
    我的研究页与 localStorage key；/home、/research 注入 guide 与 insight；/api/stock industry
浏览器验证（Playwright + Chrome，1440 宽 + 浅/深两套）：
  /home /stock/ /compare/ /research 均为 200，无 console/pageerror；
  home 的 #insightPanel 正常渲染「普跌日…」；stock 的 verdict/risk/industry/similar/notes 均出现；
  compare 结果出现 7 个 details.gi；pro-only 默认 display:none，点 proToggle 后 display:block；
  research 的 404 为 0。
```

---

## 7. 尚未解决 / 已知取舍

1. **「历史比较」仍主要是 ETF 份额 × 上证指数这一段**：想给「今日广度 / 成交额 / 波动」的历史分位，需要在
   `today` 里持久化历史广度序列（当前验证脚本有算但没落盘）。本轮用 `vol20_percentile`（5 年分位）作为
   历史比较的那一条，未新建存储。→ 见建议 1。
2. **`vol20_percentile` 等状态由 `regime.py` 原值直出，没有新增分位计算**（尊重不改算法）；通俗解释里有阈值口径。
3. **「今日市场解读」的阈值是经验值**（65/35/45/55、涨停 40/跌停 20）；已写进句子并在「不确定」里声明不是预测。
   这些不是统计最优阈值，只用于把数字翻成人话。
4. **相似走势在美股可能显示 A 股候选**：`/api/analog` 本来就是 A+US 合并检索；页面上只摆「后来实际涨跌」，没做市场过滤。
5. **我的研究只在本机 localStorage**（跨设备/清缓存会丢）—— 与既有自选/档案一致，未引入后端账号。
6. **`guide.js` 由每个 Flask app 各自注入（内联）**，不是单独静态文件 URL —— 这样 compare/stock 在 mount / standalone 都能用；
   代价是页面 HTML 增加 ~30KB（glossary JSON + guide.js）。
7. **形态对比的「专业模式」**只隐藏 dimsRow / 全市场扫描 / METHOD 三块；选窗、80% 区间、风险指标、多周期、同行业仍在普通视图
   （按要求必须保留的样本 / 区间 / 回撤 / 不确定性）。
8. 视觉：新增卡片沿用既有 token（浅色主题同步生效）；没有新增外部依赖/字体/图标库。

---

## 8. 后续开发建议

1. **历史比较落盘**：把 `validate_regime.py` 里算过的每日广度/成交额分位序列存成一个 `today/data/regime_hist.csv`，
   首页「历史比较」加一行「今日上涨占比在近5年 X% 分位 · 成交额 X% 分位」，纯描述、带说明。
2. **洞察层扩展**：把「今日解读」做成 3~5 条可点开的证据链接（点「行业强弱」跳到对应 section）。
3. **观察记录升级**：给观察记录加「当时价格 / 当时 20 日涨跌」快照（现在只存文字+时间），便于之后回看对错。
4. **我的研究导出**：一键导出全部（自选/记录/档案）为 JSON/CSV，给重度用户备份。
5. **专业模式内容**：形态对比的六维权重、候选门槛等可做成可调参数面板（目前只是展示）。
6. **指标解释统一**：把 `glossary.py` 的 key 与前端 `data-guide` 做 lint 校验（防以后新增指标忘了写解释）。
7. 移动端 320~360 宽再走一遍回归（本轮 Playwright 是 1440 宽 + 既有响应式断点；新加的 grid 有 1 列断点）。
