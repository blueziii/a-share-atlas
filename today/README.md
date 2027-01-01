# A股图鉴 功能一 · A股·今日

一个本地网页，把「今天的 A 股」一页看完：**指数、涨跌家数、行业（申万一级）、国家队 ETF 资金**。

> 所属项目：[A股图鉴 · A-SHARE ATLAS](../README.md)。本功能位于 `today/`，由项目根 `app.py` 统一挂载。

```
python app.py        # 在项目根运行，启动整个 A股图鉴（:8600）
```

**一个项目、两个功能**（同一个 Flask 进程，:8600）：

| 路径 | 页面 |
|---|---|
| `/` | → 302 到 `/home` |
| `/home` | **A股·今日**（本功能，首页） |
| `/stock/` | **看股**（项目根 `stock/`，挂进来） |
| `/compare/` | **形态对比**（项目根 `compare/`，用 `DispatcherMiddleware` 挂进来） |
| `/watch` | **我的关注**（P4：自选分组 + 个股研究记录；`today/static/watch.*`） |
| `/research` | **我的研究**（研究记录总览 + 历史分析 + 备份恢复） |
| `/szzs/…` | 旧路径 → 301 到 `/compare/…`（兼容） |

依赖见项目根 `requirements.txt`：`numpy`、`pandas`、`flask`、`requests`、`openpyxl`（后两个只用于解析深交所的 xlsx）。

首次启动后台抓一轮（约 30~40 秒，页面会自动轮询出来）；之后 5 分钟缓存有效期，右上角「刷新数据」手动重抓。

页面最上面是一条全站共用的 **顶栏**：品牌字标「鉴」+「A股图鉴」+ 五个入口「A股·今日 / 看股 / 形态对比 / 我的关注 / 我的研究」+ 当日时间 +「专业模式」+「☾ 深色 / ☀ 白色」主题切换 +「复制摘要」+「刷新数据」+ 数据生成时间——同一端口，点一下就切。
懒人版：双击项目根的 `启动.bat`，起服务并打开首页。

---

## 页面有什么

| 区块 | 内容 | 来源 |
|---|---|---|
| **指数** | 上证指数、深证成指、创业板指、科创50、沪深300、中证500、中证1000、上证50、北证50：点位 / 涨跌% / 成交额 | 新浪行情 `hq.sinajs.cn` |
| **市场温度** | 涨跌家数条、涨停 / 跌停家数、涨跌中位数、全部 A 股成交额、涨跌幅分布直方图 | 新浪行情中心全市场 5584 只逐只统计 |
| **涨跌幅榜** | 涨幅 / 跌幅前 10（剔除新股），**点股票名 → 新标签打开「看股」**（`/stock/?code=...&period=d`） | 同上 |
| **行业（申万一级）** | 31 个行业等权平均涨跌 + 「上涨家数/总数」 | 同上 + `data/sw1_map.json` |
| **国家队资金 · ETF 份额** | 核心池 8 只宽基的份额 / 日变动 / 估算净申购；近 10 日累计；全市场异动榜 | 上交所「ETF规模」+ 深交所「基金规模」+ 新浪收盘价 |
| **ETF 份额 × 上证指数（近 5 年）** | 双轴图：核心池 ETF 份额（左轴，亿份，可切单只 ETF）+ 上证指数（右轴）+ 估算净申购柱；**日 / 周 / 月** 切换；hover 十字线读数 | `python build_share_history.py` 回补的 5 年日频（上交所按日 + 深交所按季度 xlsx）；之后每个新份额快照自动增量并入 |

## 交互与视觉（与「形态对比」统一）

- 全站共用「纸本晨报」视觉 v3：**默认浅色**（象牙纸底 `#f1ece0`、墨字、靛蓝 `#1f4b8c` 交互、朱砂 `#b23a24` 印）；
  Noto Serif SC 900 标题 + Bahnschrift 标签字 + Georgia 数字；同一套顶栏、双墨线刊头、墨线分栏、纸纹与响应式断点。
  **顶栏「☾ 深色」切夜版**：`<html data-theme="dark">` 只覆盖同一套 token，SVG 图表读 CSS 变量重画；
  选择存 `localStorage['atlas-theme']`，五个页面共用。详见 `docs/visual-redesign.md`。
- 首屏「市场温度」卡：涨跌中位数、上涨 / 平 / 下跌占比条、涨停 / 跌停、全部 A 股成交额（涨跌家数只在这里出现一次）。
- **总览两列**：**01 主要指数**（9 张指数卡自动标出「最强 / 最弱」；悬停看开 / 高 / 低 / 昨收）
  与 **02 涨跌分布**（13 桶直方图 + 折叠的涨跌幅前 10；点股票名直达「看股」`?code=sym&period=d`）。
- **继续看**：页面顶部显示上次在「看股」查看的股票，一键去「看股 K 线」；顶栏「看股」链接自动带 `code` 与 `period`。
- **盘面深看**（标签页，上方 5 条速览可点）：**03 市场状态**（四维卡）｜ **04 波动 · 轮动**（P2 波动环境 + 行业轮动观察）
  ｜ **05 行业排行**（申万一级 31 个，筛选 `/` + 涨跌幅 / 上涨占比排序）｜ **06 ETF 份额**（核心池 / 全市场异动 / 观察池 + 近 10 日柱）
  ｜ **07 历史比较**（5 年份额图：日 / 周 / 月、单只切换、滚轮缩放 / 拖动 / 复位、悬停读数）。
- 顶栏「复制摘要」：把当日指数、涨跌家数、中位数、涨跌停、领涨/领跌行业、核心池 ETF 净申购拼成一段文字，一键复制。
- 手机端：指数卡与榜单自动重排，涨跌分布 13 桶完整显示；表格 / 五年图横向滑动并显示提示。

## 「国家队资金」那块的原理（一句话）

ETF 的**份额**只有一级市场申购/赎回才会变（二级市场买卖不改变份额）。
国家队（汇金等）增持 ETF 走的就是一级市场申购，所以：

```
当日份额 − 前一日份额 = 当日净申购份额
净申购份额 × 当日收盘价 ≈ 当日净买入金额
```

交易所每日收盘清算后公布全市场 ETF 份额（免费、免 Key）：

- 上交所「ETF规模」 `query.sse.com.cn/commonQuery.do`，字段 `TOT_VOL`（万份）
- 深交所「基金规模」 `www.szse.cn/api/report/ShowReport`，字段 `基金规模(份)`，`SHOWTYPE=xlsx` 一次拿整表

> 例：2026-12-25 核心池 8 只合计 3653 亿份，当日 +34.5 亿份（+0.95%），估算净申购 +114.3 亿元；
> 其中华夏沪深300ETF(510330) 份额 +7.81% ≈ +75.9 亿元；易方达创业板ETF(159915) +2.31% ≈ +32.4 亿元。
> 全市场异动榜第一：上证科创(588060) +89.4%（+102 亿份 ≈ 80 亿元）—— 这种要先看是不是大额申购/新发。

## 必须知道的坑

- **T+1 口径**：份额是收盘清算后公布（约 17:00 后）→ **盘中看不到**，盘中那条线是上一交易日的。
- **份额增加 ≠ 国家队**：套利资金、险资、机构配置、新发、分红拆分都会造出假信号；
  要「金额大 + 落在宽基 + 持续 + 大盘下跌时」才像。
- 二级市场扫货不改变份额 → 这套方法只能看一级市场申购那部分。
- 异动榜已剔除货币 / 债券 / 跨境 / 商品等与国家队无关的品种（`config.json` 的 `exclude_name_keywords`）。
- **核心池名单**在 `config.json` 里（默认 = 汇金常增持的 8 只大宽基），可改；
  每季度最好跟基金定期报告的「单一投资者持有份额超 20%」披露校对一下。
- 涨停家数按板块阈值估算：主板 10%、创业板/科创板 20%、北交所 30%、ST 5%，新股(N/C 开头)不计。
- **东财 push2 的 clist 接口在本机会被断连**，所以本页全部用新浪 + 交易所，不用东财。
- 深交所接口：逐页 JSON（20 条 × 40 页）要 ~90 秒/天，还容易被限流；
  改走 `SHOWTYPE=xlsx` 整表下载 0.2 秒搞定；https 翻页会被断连，**必须 http**。
- 上交所一次 query 约 4 秒，深交所 xlsx 约 0.2 秒，全市场个股快照（56 页 × 100 只，8 线程）约 13 秒。

## 数据完整性（P0）

页面顶部 `DATA QUALITY` 数据状态条显示三个模块，每项都有「正常 / 数据延迟 / 部分缺失 / 数据异常 / 接口失败」状态、数据日和抓取时间：

- **指数**：应到 9 个指数；缺任何一个标为部分缺失。
- **股票快照**：先取新浪总数 `getHQNodeStockCount`，按 `ceil(total/100)` 抓全部分页；检查实际去重行数 == 总数、缺页列表、重复/丢弃行。**不完整时不写 `stocks_cache.json`**，只写 `stocks_status.json`，页面标部分缺失/异常；指数接口失败或总数取不到时拒绝把未知数量当完整快照。
- **ETF 份额**：上交所、深交所分别记录抓取状态；只有两个交易所都非空（且 `etf_shares_YYYYMMDD.csv` 中 SH、SZ 都有数据）才写当日合格缓存；部分失败不写正常缓存，`has_day()` 不会把 partial 当交易日。核心池 8 只 ETF 在最新/前一日任一缺失 → `totals=None`（禁止完整汇总），状态标部分缺失；若最新公布日落后于行情日 → 数据延迟。
- **历史**：`etf_fetch_status.json` 保存每日 SSE/SZSE 抓取状态、缺失日期；`share_hist_meta.json` 保存 `missing_days`、`sources`、`backfill` 回补记录。

`/api/today` 返回 `data_quality: {overall, overall_label, checked_at, modules{indexes,stocks,etf}}`；`national.data_status` 进一步含 `exchanges`、`core_coverage`、`missing_dates`、`history_missing_dates`。

## 市场状态（P1）

首页首个行情面板为 `MARKET REGIME ANALYSIS / 市场状态`，四维独立计算（全部是描述，不是预测）：

- **市场广度**：上涨股票占比、涨跌中位数、5日/20日上涨股票占比、60日新高/新低家数、涨停/跌停及较前日变化。
- **市场波动**：等权全市场指数 20日/60日年化实际波动、20日波动近5年分位、5年最大回撤、当前回撤、20日波动5日变化与扩大/收敛。
- **行业结构**：31 个申万一级行业 5/20/60 日等权涨幅、行业内上涨占比、20日相对大盘强弱、领涨行业持续天数、正收益行业数、强势行业集中度（正收益行业不足 3 个时不给集中度，直标普跌）。
- **ETF 资金结构**：核心宽基份额变化/估算净申购、连续净申购/赎回天数、近5日累计、最大流入/流出 ETF、宽基分组间差异。

接口：`/api/today` 的 `regime: {ok, asof, panel_date, summary, breadth, volatility, industry, etf}`。

**历史有效性验证**：见 [`docs/regime-validation.md`](../docs/regime-validation.md)（`python scripts/validate_regime.py`）。
四维 24 个口径 × 5/20/60 日 × 4 类目标共 288 个检验：只有「波动率 → 未来已实现波动」（3 条）与
「领涨持续 → 60 日行业轮动」（1 条）过了全样本 FDR、训练/测试、固定切分 OOS、扩展窗口、年度阶段五关；
广度（含改善）、行业集中度、ETF 资金结构都没有稳定证据。**以上仍是描述性状态，不是预测。**

## V1.0 信息层级（2026-12-30）

- 首屏下第一块 **今日市场解读**（`insight.py`，规则化，不调 AI）：原始事实 / 分析推断（规则）/ 不确定·不能推出；
  数据不足直接说「不生成解读」。`/api/today` 新增 `insight` 字段。
- 正文顺序（V1.0 当时）：00 解读 → 01 主要指数 → 02 上涨与下跌 → 03 市场状态 → 04 行业排行 → 05 ETF 份额变化 → 06 历史比较。
  （IA v2 之后改为「总览两列 + 盘面深看 5 标签」，见下方。）
- 重要指标下方统一 `details.gi`：指标名称 / 当前值 / 状态 / 通俗解释 / 能说明什么 / 不能说明什么 / 来源口径
  （`glossary.py` 33 条 + `today/static/guide.js`；`/home`、`/research`、`/compare*`、`/stock/` 由各自 app 注入）。
- 顶栏「专业模式」（`localStorage['atlas-pro']` → `html[data-pro="1"]`）：`.pro-only` 才显示 288 检验 / 口径；
- 新增 `/research` 我的研究（自选股 / 个股观察记录 / 历史分析记录，本机 localStorage）。
- **P2 产品化（03+ 波动环境 · 行业轮动观察）**：`today/vol_regime.py` 读 `docs/vol-regime-stats.json`；
  `/api/today` 新增 `vol_env`（v_vol20/v_vol_pct 五档 + 五条字段）与 `rotation_obs`（i_leader_dur 阶段）；
  卡片显示当前数据 / 计算日期 / 历史统计依据 / 适用范围 / 不能说明什么；`docs/regime-p2.md`。
- **可靠性审计**：`docs/p2-audit.md`（`python scripts/audit_p2.py`）——vol20_percentile 窗口对齐、leader_duration→research 口径、`_breadth` 无快照用面板重建 / 缺失留 None、insight 遇 partial 不出解读。

## IA v2 页面重组（2026-12-30）

- 首屏收紧（`hero-compact`）→ 00 今日市场解读 → DATA QUALITY → **总览两列**（01 主要指数 ｜ 02 涨跌分布）→
  **盘面深看**（5 个标签：市场状态 / 波动·轮动 / 行业排行 / ETF 份额 / 历史比较；上方 5 条速览，点一下切标签）→ METHOD。
- 去掉与首屏温度卡重复的 `bstats` / `bbar`；涨跌幅榜收进 `details.fold-ranks`；02 只留 13 桶分布。
- 章节号连续 01–07（03 市场状态、04 波动·轮动、05 行业、06 ETF、07 历史比较）。
- 详见 [`../docs/ia-redesign.md`](../docs/ia-redesign.md)；回归 `tests/test_ia_v2.py`。

## 文件结构

```
today/            A股图鉴 功能一
  app.py            功能路由（/home）+ 缓存/后台刷新 + 挂载 compare/
  market.py       指数 / 全市场个股快照 / 涨跌家数 / 涨跌停 / 行业
  etf_flow.py     国家队 ETF 份额数据层（SSE / SZSE / 新浪 / 核心池汇总 / 异动榜 / 历史）
  quality.py      数据状态词表（normal/delayed/partial/anomalous/failed）
  regime.py       P1 市场状态：广度 / 波动 / 行业结构 / ETF 资金结构
build_share_history.py  回补近 5 年份额历史（SSE 按日 + SZSE 按季度 + 上证指数/ETF 日线）；
                        日常抓取后自动调用 update_latest() 增量补新；也可手工 `python today/build_share_history.py --update`
  tracker.py      命令行版：python today/tracker.py --date 2026-12-25 → reports/2026-12-25.md
  config.json     core_pool / watch_pool / scan 参数
  static/         index.html · app.css · app.js（无外部依赖）
  data/           etf_shares_YYYYMMDD.csv（每日全市场 ETF 份额快照）
                  sw1_map.json（6 位代码 → 申万一级）
                  stocks_cache.json / today_cache.json（缓存，可删）
                  share_hist.csv（近5年 核心池+观察池 每日份额，万份）
                  index_hist.csv（上证指数日线）、core_close_hist.csv（核心池 ETF 收盘）
  README.md       本文件
  preview.png     新版整页预览
```

## 接口

| 接口 | 说明 |
|---|---|
| `GET /api/today` | 今天的全部数据（indexes / breadth / sectors / national，含 `stale` `building` 标记） |
| `POST /api/refresh` | 强制重抓（后台线程），前端轮询 `/api/today` 等 `building=false` |
| `GET /api/health` | `{ok, building, has_data, error, age_sec}` |

## 每日用法

- 收盘后（17:30 之后）打开页面 → 「刷新数据」 → 看国家队那块是否是 **份额公示日 = 今天**。
- 周末/节假日打开 → 显示的是最近一个交易日（页头会写日期和「收盘」）。
- 也可以只跑命令行（在项目根）：`python today/tracker.py --days 5`（会写 `today/reports/YYYY-MM-DD.md`）。
- 历史快照都存在 `data/etf_shares_YYYYMMDD.csv`，想回看某天的份额变化可以直接翻。


---

## P4 · 我的关注（`/watch`）与个股研究记录（2026-12-31）

- **入口**：顶栏「我的关注」。页面：hero → 分组标签（全部 / 重点关注 / 长期观察 / 短期观察 / 自建，`管理分组` 内联改名 · ↑↓ · 删除 · 新建）→ 搜索加股票（代码 / 名称联想，加入所选分组）→ 自选表（名称·代码 / 现价 / 当日 / 5日 / 20日 / 行业 / 成交额估 / ↑↓ ★）→ 右侧详情（摘要 + 分组下拉 + 看股 / 形态对比 + 研究记录时间线）。
- **加自选的地方**：今日页涨跌榜每行 ☆、行业排行点一行展开「今日快照涨幅前 6」☆（`/api/sector_stocks`）、看股「☆ 加关注」、形态对比结果区「☆ 关注」与扫描 / 相似片段 ☆。所有 ☆ 走 `atlas-watch.js` 的 `[data-wadd]` 委托。
- **公告动态**（P5）：`/watch` 底部汇总自选股近 180 天的「重要公告」（`/stock/api/announce/digest`），可按股票 / 类型筛选，点标题 → `/stock/?code=…&ann=<id>`（深链到该条公告）；已读记在 `atlas_ann_read_v1`。
- **localStorage 键**（`today/static/atlas-watch.js`）：
  - `atlas_watch_v2` —— `{v:2, groups:[{id,name,codes}], meta:{code:{name,market,added}}, view:{group,sort,sel}, updated}`
  - `atlas_watch_quotes_v1` —— 行情缓存（与用户记录分开）：`price / chg_pct / ret5 / ret20 / industry / sw2 / amt_yi / date`
  - `atlas_records_v2` —— `[{id,code,name,text,tags,at,upd}]`，tags ⊂ `why 为什么关注 / now 当前观察 / data 数据事实 / risk 风险 / revisit 复检条件 / follow 后续跟踪`
  - `ssim_saved_v1` —— 形态对比历史分析（原样，备份时带上）
  - `atlas_stock_watch_v1` / `atlas_stock_notes_v1` —— 旧键，**只读迁移**：首次调用 `AtlasWatch.ensure()` 时转成 v2，之后不再写
- **约束**：一只股票只属一个分组；最多 80 只 / 12 组 / 组名 ≤16 字；重复添加 → 「已在」；加到别组 → 移过去；删分组 → 股票并入第一个分组。
- **备份恢复**：`/research` → 04 备份与恢复：导出 `atlas-backup-YYYYMMDD-HHMM.json`（`{app,kind:'atlas-backup',version:2,exportedAt,watch,records,saved}`，**不含行情缓存**）；导入先校验（`kind` / `watch.groups` / `records`）→ 确认 → 覆盖。
- **接口**：`/stock/api/quotes` 增 `ret5 / industry / sw2 / amt_yi`；新增 `GET /api/sector_stocks?name=&n=`。
- 测试：`tests/test_p4_watch.py`（10 项，含用 node 跑 `atlas-watch.js` 的存储逻辑测试）；全量 **113 / 113**。
- 详见 [`docs/p4-watchlist.md`](../docs/p4-watchlist.md)。
