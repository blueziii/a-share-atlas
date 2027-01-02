# A股图鉴 · A-SHARE ATLAS

> **v4 重建已完成（P5 Step 0–5 收尾，2027-01-02）**：`python app.py` 后 **五入口全为新前端**（`web/`，独立设计系统 + 统一图表组件 + glossary 全量）：市场 `http://127.0.0.1:8600/`、个股 `/stock/`、研究 `/research/{valuation,industry,flow,patterns,regimes}`、自选 `/watch/`、数据与说明 `/data/`。旧 URL 全 301（`/home→/`、`/compare/*→/research/patterns`、`/compare/about→/data`、`/szzs/*→/research/patterns`、`/research→/research/valuation`）；旧数据层 `/api/*`、`/stock/api/*`、`/compare/api/*` **零改动保留**；用户数据 atlas3_* 幂等迁移 + 备份往返、旧键不删；旧前端归档 `legacy/` + tag `v4-rebuild-complete`。验收：八套浏览器 652/652、回归 218/218，见 [`docs/rebuild/README.md`](docs/rebuild/README.md) 与 [`p5-10-P5收尾验收报告.md`](docs/rebuild/p5-10-P5收尾验收报告.md)。下文「纸本晨报」五入口描述为 **v3 旧版档案**（`legacy/`）。

一个本地 **A 股 + 美股** 研究项目：**一个 Flask 进程、五个入口（今日 / 看股 / 形态对比 / 我的关注 / 我的研究）、一套视觉**。

| 功能 | 页面 | 目录 | 做什么 |
|---|---|---|---|
| **A股·今日** | `/home` | `today/` | 指数全景 · 市场温度 · 申万一级行业 · 国家队 ETF 份额 · 5 年份额图 |
| **看股** | `/stock/` | `stock/` | 搜一只 A 股 / 美股：日/周/月 K 线 + 多周期相对大盘、52周区间、波动与回撤、MA/RSI/MACD/KDJ；一键去形态对比 |
| **形态对比** | `/compare/` | `compare/` + `ssim/` | 在 A 股 + 美股历史里找相似片段；用 80% 区间参考未来波动与回撤 |
| **我的关注** | `/watch` | `today/static/watch.*` + `atlas-watch.js` | 自选分组（重点关注 / 长期观察 / 短期观察 / 自建）· 排序 · 个股研究记录时间线 · JSON 备份恢复（本机 localStorage） |
| **我的研究** | `/research` | `today/static/research.*` | 我的关注摘要 / 全部个股研究记录 / 历史分析记录 / 备份与恢复（本机 localStorage） |
| **方法与验证** | `/compare/about` | `compare/` + `docs/` | 把方法说明和验证报告渲染成一页 |

全站共用一套「纸本晨报」视觉（v3，2026-12-31）：象牙纸底、墨字、靛蓝交互强调、朱砂印「鉴」，
同一个顶栏 + 四个入口，点击顶栏即可切换功能。
**默认浅色纸本**；顶栏右侧「☾ 深色」一键切夜版（`<html data-theme="dark">`，只覆盖 token；SVG 图表读 CSS 变量），
选择存 `localStorage['atlas-theme']`，五个页面共用。设计 token 与逐页改动见 [`docs/visual-redesign.md`](docs/visual-redesign.md)。

## 快速开始

需要 Python 3.10+。依赖见 `requirements.txt`：`numpy pandas flask requests openpyxl`。

```bash
pip install -r requirements.txt
python app.py                  # 项目唯一入口 → http://127.0.0.1:8600/
                               #   /home      A股·今日
                               #   /stock/   看股
                               #   /compare/  形态对比
                               #   /          → 302 /home
```

也可以双击根目录的 `启动.bat`。

如果 `data/` 还没有形态对比的数据，先准备一次（约 6 分钟，共 ~1 GB）：

```bash
python scripts/fetch_data.py       # 抓全市场日线（前复权）+ 股票清单，约 4 分钟（~5200 只）
python scripts/fetch_industry.py   # 抓申万一级/二级行业分类（新浪），约 40 秒
python scripts/build_panel.py      # 建 日/周/月 面板 + 通道特征，约 10 秒
python scripts/calibrate_band.py   # 标定 13 个档位的 80% 区间 z 表，约 5 秒
python scripts/build_track.py      # 13 档回放汇总（误差追踪），约 1.5 分钟
```

要接全美普通股（约 5,500 只进面板，Yahoo 日线 + SEC 清单）：

```bash
python scripts/fetch_us.py              # 抓全美普通股日线，约 20 分钟（Yahoo 会限速，可断点续抓）
python scripts/build_panel.py --market us   # 美股独立 日/周/月 面板 + 等权美股大盘
python scripts/calibrate_band.py --market us  # 美股自己的 13 档 80% 区间 z 表
python scripts/build_track.py --market us     # 可选：美股误差追踪
```

`data/`（形态对比）与 `today/data/`（首页缓存 / ETF 快照）都不进 Git，见 `.gitignore`。
首页的详细说明在 [`today/README.md`](today/README.md)。

自检：

```bash
python tests/run_tests.py          # 145 项回归测试（不联网，含 HTTP 接口冒烟）
python scripts/experiment_match_weights.py  # 匹配质量权重对照（周线 24 窗口；只比像不像）
python scripts/validate.py         # 样本外体检（紫线 vs 平线 / 区间实际覆盖）
python scripts/experiment_vol.py   # 波动可预测性实验（EWMA σ vs 之后实际 |涨跌|）
python scripts/experiment_weights.py  # 换六维权重能不能提高准确率（29 组权重 + 复验）
python scripts/experiment_path_center.py  # 紫线中心：medoid vs 均值/中位数/向零收缩（144 时点）
python scripts/report_validation.py   # 汇总成 docs/validation.md（约 30 秒）
python scripts/fetch_one.py 300979    # 只核对这一只的最新日线（有新 K 线才写回 + 重建面板）
```

## V1.0 信息分层（2026-12-30）

三个核心页面统一三级信息：**① 直接结论 → ② 数据依据 → ③ 专业分析**（顶栏「专业模式」开关才显示 `.pro-only`）。

- **今日市场解读**（`today/insight.py`）：首屏之后第一块，拆成 原始事实 / 分析推断（规则，阈值写句子里）/ 不确定·不能推出；
  数据不足直接说「不生成解读」，不硬编。`/api/today` 新增 `insight` 字段。
- **统一指标解释**（`glossary.py` + `today/static/guide.js`）：33 个重要指标，每个都有 指标名称 / 当前数值 / 状态描述 / 通俗解释 /
  能说明什么 / 不能说明什么 / 数据来源和口径；页面里用可展开的 `details.gi`。
- **看股**：新增 一眼看懂（趋势状态 / 相对大盘 / 风险 / 52周位置）、风险分析、行业位置（`/api/stock` 新增 `industry`）、
  历史相似走势、我的观察（localStorage）。技术指标保留，补通俗解释与 pro-only 口径块。
- **形态对比**：加「三步开始」提示；六维相似度 / 全市场扫描 / METHOD 收进专业模式；样本数、区间、回撤、覆盖率保留。
- **我的研究 `/research`**：自选股 / 个股观察记录 / 历史分析记录。
- 详见 [`docs/upgrade-v1.md`](docs/upgrade-v1.md)。

## IA v2 信息架构（2026-12-30）

四个入口一条主线：**A股·今日（概览） → 看股（个股） → 形态对比（历史规律） → 我的研究（我的东西）**；
三个核心页面同一套三级信息（L1 核心结论 / L2 支撑数据 / L3 专业口径，L3 用折叠或「专业模式」）。
完整页面结构清单、改前问题、新布局、视觉规范与实测见 [`docs/ia-redesign.md`](docs/ia-redesign.md)。

- **今日 `/home`**：hero 收紧 → 00 今日市场解读 → 数据状态 → **总览两列**（01 主要指数 ｜ 02 涨跌分布）
  → **盘面深看**（5 标签：03 市场状态 / 04 波动·轮动 / 05 行业排行 / 06 ETF 份额 / 07 历史比较；
  上方 5 条速览可点）→ METHOD。删掉与首屏温度卡重复的 bstats / bbar，榜单折叠；章节号连续 01–07。
- **看股 `/stock/`**：一眼看懂 + K 线（首屏）→ 4 标签：数据·表现 ｜ 风险·行业 ｜ 技术指标 ｜ 相似走势 → 我的观察。
- **形态对比 `/compare/`**：结果区 4 标签：统计区间 ｜ 多周期·行业 ｜ 历史相似片段 ｜ 回放验证；方法留在底部（专业模式）。
- **我的研究 `/research`**：页面不变；看股自选栏底部加「我的研究 →」。
- 改动只在 `*/static/*` + 测试 + 文档：**没有改 API、没有改算法、没有改 P1/P2 口径**；原 DOM id 全部保留。
  测试 89 → 96（新增 `tests/test_ia_v2.py` 7 项）。

## 视觉 v3「纸本晨报」（2026-12-31）

全站外观重设计：默认**浅色纸本**（象牙纸 `#f1ece0` + 墨字 `#191713` + 靛蓝 `#1f4b8c` 交互 + 朱砂 `#b23a24` 品牌印 / 题眼），
`<html data-theme="dark">` 为同一套 token 的**夜版**；标题 Noto Serif SC 900、数字 Georgia；
`.panel` 从「卡片」改**墨线分栏**、总览两栏之间加竖栏线、分段控件黑底反白、刊头粗-细双墨线 + 朱砂题眼、纸纹噪点底。
**只改外观**：功能 / 数据 / API / IA v2 结构 / DOM id / 交互都没动；`test_theme.py` 按新主题改写，新增 `tests/test_visual_v3.py` 7 项 →
全量 96 → **103** 通过。完整 token 表、逐页改动、实测见 [`docs/visual-redesign.md`](docs/visual-redesign.md)。

## P4「我的关注」：自选股体系 + 个股研究记录（2026-12-31）

把「自选」从扁平代码列表升级成 **我的关注**（`/watch`，顶栏第 4 个入口）：

- **自选分组**：默认 3 组（重点关注 / 长期观察 / 短期观察），可新建 / 改名 / 上移下移 / 删除（删组时组内股票移到第一个分组，不丢）；
  一只股票只属一个分组 —— 重复添加 → 提示「已在」，加到别的组 → 移过去。组内股票可 ↑↓ 调顺序；表头可按当日 / 5日 / 20日 / 名称排序；
  **记住上次看的分组、排序与选中的股票**（存在 `atlas_watch_v2.view`）。
- **列表**：股票名（点名字 → 看股）/ 代码 · 分组 / 现价 / 当日 / 5日 / 20日 / 申万一级行业 / 估算成交额；数据日与刷新时间写在表头上，
  与最新日期不同的个股打「数据 12-29」小标；缺行情显示「—」**不补 0**。右侧详情：摘要 + 分组下拉 + 看股 / 形态对比入口 + 研究记录时间线。
- **四入口 ☆ 加关注**：A股·今日 涨跌榜每行 ☆ ｜ 行业排行点一行 → 展开「今日快照涨幅前 6」（`/api/sector_stocks`）☆ ｜ 看股「☆ 加关注」｜ 形态对比 结果区「☆ 关注」+ 全市场扫描 / 相似片段 ☆。
- **个股研究记录**：自由文本 + 6 个可选标签（为什么关注 / 当前观察 / 数据事实 / 风险 / 复检条件 / 后续跟踪）；记创建时间 + 修改时间；
  时间线（新→旧）；**可编辑 / 删除（6 秒内可撤销）**；看股页「我的观察」与 /watch 写的是同一份记录（`atlas_records_v2`，按 code 绑定）。
- **存储**（都在浏览器 localStorage，不上传）：`atlas_watch_v2`（分组结构 + view）、`atlas_watch_quotes_v1`（**行情缓存，与记录分开存**）、
  `atlas_records_v2`（研究记录）、`ssim_saved_v1`（形态对比历史分析，原样）。旧 `atlas_stock_watch_v1` / `atlas_stock_notes_v1`
  **首次加载自动迁移**（只读，之后不再写）。
- **JSON 备份 / 恢复**：/research「04 备份与恢复」→ 导出 `atlas-backup-YYYYMMDD-HHMM.json`（{watch, records, saved}，**不含行情**）→ 选文件 → 校验 → 确认覆盖 → 恢复。
- **接口**：`/stock/api/quotes` 加 `ret5 / industry / sw2 / amt_yi`（估算成交额 = 收盘 × 成交量，只 A 股）；新增 `GET /api/sector_stocks?name=计算机&n=6`（只读今日快照，今日盘中/收盘后快照，非复权）。
- **不做**：买卖建议 / 上涨概率 / 目标价 / 评分排名 / 预警 / 模拟交易；不改算法与 P1/P2 口径。
- 测试 103 → **113**（新增 `tests/test_p4_watch.py` 10 项；`test_theme.py` 的页面清单加了 `watch.html`；`test_v1_upgrade.py` 的 research 键名断言改到 v2）。
  完整设计、数据模型、实测见 [`docs/p4-watchlist.md`](docs/p4-watchlist.md)。

## P5 个股公告与重大事件时间线（2027-01-01）

看股页新增第 5 个标签 **「公告 · 事件」**（数据层 `stock/announce.py`，缓存 `data/announce/`）：

- **数据源**（官方，实测见 docs/p5-announce.md §0）：巨潮资讯网为主（`hisAnnouncement/query` + `topSearch/query` 拿 orgId，深/沪/北全覆盖、带 PDF 链接、~0.1s/页）；
  上交所 `queryCompanyBulletin.do`（沪市）与深交所 `annList`（深市）为**辅源**做跨来源去重 / 补漏；北交所官网接口参数复杂不接（用巨潮 `gfbj…` 覆盖）。
- **数据模型**：`data/announce/<code>.json` → `items[{id,ids,title,published_at,published_date,category,subtype,tier,type_codes,event_date,url,page_url,src,size_kb}]`
  + `sources{cninfo,szse,sse:{ok,at,error,…}}` + `summaries{}`；**披露时间 `published_at` 与事件日期 `event_date` 分开**；跨来源按 id / 标题+日期去重；增量（巨潮 2 页 + 辅源 400 天窗）。
- **分类**（标题关键词规则，7 类）：财务与业绩 / 重大经营 / 股权与资本运作 / 分红与股本 / 公司治理 / 风险事项 / 其他重要事项；
  `tier = major|routine` 只是**按类型分组**（不是利好利空）。
- **摘要**（`method: extract-v1`，规则抽取不是 AI）：要点（原文逐字句）+ 关键数字（金额/比例/期限/日期，带原句）+ 涉及主体 + 进展阶段（带原句）+ 尚未确定 + 原文链接；
  PDF 用 `pypdf` 抽文本；解析失败 → 明确显示「无法自动解析，请看原文」，**不生成摘要**。
- **页面**：看股「公告 · 事件」= 顶部概况（最近公告日 / 最近重要事件 / 近 30 天数量 / 数据更新+来源状态）+ 类别筛选 + 关键词搜索 + 时间范围 + 时间线（20/页）+ 展开摘要 + 原文/披露页链接 + 「写研究记录」（记录挂 `ann` 引用）；
  **K 线底部公告标记**（major，按日期聚合，点击 → 当日公告）；深链 `/stock/?code=…&ann=<id>` 高亮该条。
  `/watch` **「公告动态」**：自选股近 180 天 major 公告，可按股票 / 类型筛选，点标题深链到个股公告，**本地已读** `atlas_ann_read_v1`；`/research` 显示记录关联公告。
- **接口**：`GET /stock/api/announce`（列表 / `markers=1`）、`/stock/api/announce/detail`（摘要）、`/stock/api/announce/digest`（自选股汇总）。
- 测试 113 → **126**（新增 `tests/test_p5_announce.py` 13 项；不联网，接口测试用临时 store）；详见 [`docs/p5-announce.md`](docs/p5-announce.md)。

## P6 公司基本面（2027-01-01）

看股页第 6 个标签 **「基本面」**（数据层 `stock/finance.py`，缓存 `data/finance/`，只覆盖 A 股）：

- **数据源**：东方财富 F10 财务数据（主要指标 / 利润表 / 现金流量表 / 资产负债表 / 主营构成，每只股票一次 104 个报告期、最早到 1998 年；带 `REPORT_DATE / NOTICE_DATE / UPDATE_DATE`）；
  「定期报告公告」用 P5 的巨潮公告按 披露日 ±6 天 + 标题匹配（→ 原始公告链接）。官方交易所 / 巨潮没有免 key 的结构化三表接口（实测结论见 docs）。
- **口径**：合并报表；利润表 / 现金流量表 = **年初至今累计**；**单季 = 本期累计 − 上期累计**（Q1 即累计，Q4 = 年报 − 三季报）；
  **报告期 ≠ 披露日**（每张表带「披露日」）；缺失 `null` → 「—」不补 0；追溯调整只能看 UPDATE_DATE 是否晚于披露日。
- **5 个子标签**：公司概况（最新一期 4 格 + 规则提示 + 5 年年报趋势 + 主营构成）｜盈利·成长（年报 / 8 季度累计 / 8 个单季 + 同比环比）｜
  现金流·健康（经营现金流 / 净现比 / 自由现金流 / 资产负债率 / 流动比率 / 应收 / 存货 / 商誉 / 短期借款）｜
  **同行比较**（同一申万一级行业，>30 家等距抽样 30 家；7 个指标的 本股 / 中位 / P25–P75 / 范围 / 高于 x% 样本；不排名）｜报告·出处（最近 12 期 + 披露日 + 公告链接 + 口径）。
- **规则提示**（阈值固定，不是结论）：同比异常、归母−扣非差大、毛利率 ±5pct、经营现金流为负、净现比 <0.5/>3、资产负债率 ≥70%、商誉/权益 ≥20%、应收快于营收 20pct。
- **接口**：`GET /stock/api/finance?code=`、`GET /stock/api/finance/peer?code=`。
- 测试 126 → **137**（新增 `tests/test_p6_finance.py` 11 项，不联网）。详见 [`docs/p6-fundamental.md`](docs/p6-fundamental.md)。

## P7 市场风格估值（2027-01-01）

A股·今日 第 08 个板块 **「市场风格估值」**：一张四线图看 **申万大盘 801811 / 中盘 801812 / 小盘 801813 / 新股 801863** 的历史市盈率（PE）。

- **数据源**：申万宏源研究「指数分析 · 日报表」接口（`index_analysis_report`，index_type=风格指数，字段 **`pe`**，免 key）→ 本地 `today/data/style_pe.json`（2000-01-04 → 今；增量 8h / 修订窗口 10 天；PE ≤ 0 当缺失）。
- **四线同口径**（同一个 `pe` 字段、同一天、同一来源）；**对数纵轴**（新股 PE 可到几百倍）；范围 近1年 / 近3年 / 近5年（默认）/ 全部；
  图例可隐藏/显示单线；悬停显示日期 + 四个 PE；上方 4 张卡：当前 PE · 窗口历史分位（= 窗口内低于当前值的交易日占比，各自算）· 区间最高最低 · 数据日期；下方 6 段说明（含「不代表未来涨跌、不是买卖信号」）。
- **接口**：`GET /api/style_pe`（`?refresh=1`）；代码 `today/style_pe.py`；测试 `tests/test_p7_style_pe.py` 8 项 → 全量 **145**。详见 [`docs/p7-style-valuation.md`](docs/p7-style-valuation.md)。

## 功能一：A股·今日（`/home`）

把今天的 A 股一页看完：

- 首屏「市场温度」卡：涨跌中位数、上涨 / 平 / 下跌占比条、涨停 / 跌停、全部 A 股成交额
- **数据状态**：`DATA QUALITY` 条显示指数 / 股票快照 / ETF 份额的「正常 / 数据延迟 / 部分缺失 / 数据异常 / 接口失败」、数据日与抓取时间
- **03 市场状态 · MARKET REGIME ANALYSIS**（盘面深看默认标签）：四维状态——市场广度（上涨占比、5/20日、60日新高新低、涨跌停变化）、市场波动（20/60日年化、5年分位、回撤、扩大/收敛）、行业结构（31行业5/20/60日、相对大盘、领涨持续、集中度）、ETF 资金结构（连续净申购、近5日、宽基差异）
- **总览两列**：01 主要指数 ｜ 02 涨跌分布（≥1100px 并排，窄屏单列）；**盘面深看**在总览下方，
  5 个标签 + 5 条速览（广度 / 波动环境 / 行业结构 / ETF 份额 / 领涨阶段，点一下切标签）。
- **01 主要指数**：9 张指数卡，自动标出「最强 / 最弱」；悬停看开 / 高 / 低 / 昨收
- **02 涨跌分布**：13 桶涨跌分布直方图；涨跌幅前 10 收进折叠（点股票名直达「看股」深链接）
- **05 行业排行**（盘面深看 · 标签）：申万一级 31 个行业；支持筛选（`/` 快捷聚焦）与「涨跌幅 / 上涨占比」排序
- **06 ETF 份额**（盘面深看 · 标签）：核心池 / 全市场异动 / 观察池 三个标签页（观察池来自接口 `watch` 字段），可按估算净申购等排序；近 10 日净申购柱状图
- **07 历史比较**（盘面深看 · 标签）：核心池 ETF 份额 × 上证指数，日 / 周 / 月切换、单只 ETF 切换；
  鼠标滚轮缩放时间轴，缩放后可拖动平移、双击或「复位」回到全量；悬停读在图表上方读数条显示，不遮挡曲线；
  自动给出当前可视区间摘要（核心池净申购 / 所选份额变化 / 上证区间涨跌）；
  新抓到的 ETF 份额快照会自动增量并入 5 年历史（`build_share_history.update_latest`）
- 顶栏「复制摘要」：一键复制今日市场摘要文本；「刷新数据」：强制重抓今日数据（约 15–40 秒，后台构建并轮询）

数据来自新浪财经、上交所、深交所，均为免费公开接口；ETF 份额在收盘清算后约 17:00 公布，盘中看到的是上一交易日。详见 `today/README.md`。

## 功能二：形态对比（`/compare/`）

选一段走势 → 在 A 股 + 美股 2019 年以来的历史里找**形态相似**的片段，看它们后来怎么走；
同时只用这只股票**自己的历史**，估它未来能晃多宽、最坏能跌多深。

> **这个工具不预测股价。**
> 严格样本外体检的结果是：判断"涨还是跌"和抛硬币差不多（紫线的逐期误差还不如"不涨不跌"的平线）。
> 所以它**不给目标价、不给上涨概率、不给买卖信号**。
> 唯一站得住的只有「波动有多大 / 最坏能跌多深 / 区间大概多宽」。请当研究参考。

### 页面怎么读

```
顶部：品牌导航 · 数据截至日 · 「研究档案」抽屉 · 「方法与验证」→ /compare/about · 构建时间
首屏：大标题 + 研究原则（不猜方向 / 不给目标价）+ 「80% 区间不是胜率」卡与数据规模
吸顶工具条：搜索框（A 股 + 美股同一个列表，按代码/名称联想；Ctrl/⌘K 或 / 聚焦）· 日线/周线/月线 · 「看未来 N 期」
            · 当前股票 · 「核对最新」「更新全市场」
            「更新全市场」在右下角显示进度面板（阶段 / 已抓只数 / 成功失败 / 已用时）；
            刷新页面或重复点击会接上正在跑的任务，不会重复启动。
01 ／ 选一段走势来比
   该股全历史 K 线（只画有数据的区间：2019 后上市的股票从首个有效交易日起，不留空白）。
   按住鼠标左右拖动选区间（默认已选推荐长度）；触屏可左右滑动图表。
   快捷窗口（默认长度的 1/4、1/2、1 倍）一键切换；← / → 按一期平移窗口。
   悬停（或触屏按住）显示该根 K 线日期 / 开高低收 / 成交量。
02 ／ 对照结果
   报头：名称 / 代码 / 区间末价 / 截至 / 比对窗口 / 观察未来 / 相似样本
        右上「复制链接」把当前视图 URL 写入剪贴板；「存入档案」；「导出 CSV」
   80% 区间摘要：上下沿（以现价为轴）· 该档样本外实测覆盖 · 紫线 / 区间口径提醒
   主图：左边是你选的 K 线；右边是未来：
        ① 现价基准线（水平虚线）—— **80% 区间的轴是它，不是紫线**
        ② 80% 区间（以现价为轴上下张开的喇叭口；末端标 ±%）
        ③ 紫线 = 可能的样子（相似片段未来路径的 medoid）
        ④ 其他可能（淡紫线，3 条）
        鼠标在右侧未来区移动 → 竖向准星 + 标题条读数（第几期 / 紫线 / 80% 区间）
        窄屏初始聚焦未来区，并提示「← 左右滑动查看全图 →」
   结果区 4 个标签：统计区间 ｜ 多周期·行业 ｜ 历史相似片段 · N ｜ 回放验证
   统计区间：三个数字 —— 近期波动 · 最坏能跌多深 · 从今天算起的回撤（只用该股自己的历史）
   多周期·行业：多周期三卡（短 / 中 / 长 三个回看窗口的涨跌与区间位置）；同行业（A 股申万一级近 N 期排名，美股暂无）
   历史相似片段：历史相似 ≠ 未来重演，只摆「后来真的发生了什么」（迷你走势 + 六维分微条，仅展示）；
              下方全市场扫描（专业模式）：截至同一天还有谁和这段形态像（横截面，点一行切过去）
   回放验证：把时钟拨回 N 期前，那次的「紫线 + 80% 区间」vs 后来实际，逐期误差 / 命中率
            + 该档位过去 12 次回放的平均（误差追踪，可展开明细表）；展开才加载
   口径（折叠，专业模式）：相似度六维 / 全因果 / 紫线 / 80% 区间 / 三个数字的边界
研究档案：右上角抽屉，把想复核的股票 + 周期 + 窗口 + 档位存入本机 localStorage，可恢复 / 删除
URL：带 ?code=&period=&i0=&i1=&H= 可直接分享 / 复现当前画面（操作后地址栏自动更新）
没带参数时，会记住上次看的股票 / 周期 / 档位（localStorage）
```

### 方法一页纸（详见 `docs/method.md`）

| 块 | 口径 |
|---|---|
| **形态相似检索** | 六维加权：价格形态 **0.60** / 量能 0.12 / 振幅 0.06 / KDJ 0.06 / MACD 0.06 / 大盘 0.10；每维先归一到 0~1。价格形态低于 **0.70** 的候选不要，涨跌节奏（逐期收益相关）低于 **0.20** 的也不要。同股票重叠窗口贪心去重。查询股票在 A 股，候选同时查 A 股 + 美股（反之亦然）；两边各自面板、各自交易日历与等权大盘，按同一套分数合并。权重按 24 窗口 × 2 轮“匹配质量”对照实验选定（只优化像不像，不提高预测准确率）。 |
| **全因果** | 候选窗口末 `t ≤ i1 − H`：窗口本身和「之后 H 期」都在查询日之前。不使用查询日之后的任何数据。 |
| **近期波动** | EWMA(λ) 的对数收益标准差 σ → σ·√H；给该股自己历史 σ 的中位数当"平时"对照。 |
| **最坏能跌多深** | 该股自己历史里所有长度 H 窗口的「阶段高点到之后低点」最大回撤分布（P50 / P10~P90）。 |
| **从今天算起的回撤** | 假设现在买入，H 期内最低点相对现价的跌幅分布。 |
| **紫线** | 相似片段「当时之后 H 期」真实路径的 **medoid**（到其它路径距离和最小）；单期对数增量夹到 ±2σ（迭代摊回、保住终点）。 |
| **80% 区间** | `p0 · exp(z_k · σ · √k)`，以现价为轴；z 表 = 标准化 k 期对数收益的 10%/90% 分位，按时间 3 折用更早的样本标定、在后面折上数覆盖率。 |
| **多周期三卡** | 同一周期三个回看窗口（日 20/60/120 · 周 13/26/52 · 月 3/6/12）的区间涨跌%、区间位置%、粗判方向（±3%）。只说明位置，不预测转折。 |
| **回放** | 把 as_of 拨回 `back` 期，跑同一套流水线（检索 → medoid → 区间），和之后实际比：紫线逐期误差 / 平线误差 / 区间命中率。 |
| **同行业** | 申万一级（新浪，31 个行业，面板 100% 覆盖）里，近 H 期涨跌排第几 / 强于多少同行 + 行业平均。只用价格，不含基本面。 |
| **误差追踪** | 每个档位随机抽 12 个历史时点做回放并汇总（`data/track.json`）：紫线误差 vs 平线、区间平均命中率、终点方向命中率。 |
| **全市场扫描** | A 股 + 美股所有股票**截至同一天 i1** 的 L 窗口，和查询窗口比同一套六维分（横截面，不是历史检索），取 top 15。 |

### 实测（数字表见 `docs/validation.md`，`python scripts/report_validation.py` 自动生成）

一句结论（数据一变，重跑 `report_validation.py` 刷新整页）：

- **紫线不比「不涨不跌」的平线准** —— 逐期误差更大、赢的比例常年不到一半；方向命中率 ≈ 抛硬币。
  它只是"可能的样子"，不能当目标价。
- **80% 区间**：标定后 3 折样本外覆盖率 79%~86%（名义 80%）—— 这是**幅度**上的信息（σ·√k），不是方向。
- **波动（幅度）有预测力**：EWMA σ 与之后实际 |涨跌| 的相关约 0.10~0.28，σ 最高与最低 20% 的实际幅度差 ×1.33~2.5。
- **换六维权重不能提高准确率**：9 组固定 + 20 组随机权重，3 个周期 29 组全都没能稳定赢过平线；
  相对默认的 1~2pt「改善」是 20 组里挑最好的（多重比较后不显著），换独立样本复验就消失。
- **紫线中心**：mean / median / 向零收缩比 medoid 的逐期 MAE 低 0.6~0.8pt（144 个时点，配对差 95% CI 为负）；
  但最好的 `shrink_mean_0.5` 相对平线仅 −0.26pt、CI 含 0（70/144 时点低于平线），仍不构成预测力。
  详见 [`docs/path-center-experiment.md`](docs/path-center-experiment.md)。
- **市场状态（P1）四维的历史有效性**：`docs/regime-validation.md`（`python scripts/validate_regime.py`）。
  24 口径 × 3 期限 × 4 目标 = 288 个检验，只有「波动率 → 未来已实现波动」（3 条）与「领涨持续 → 60 日行业轮动」（1 条）
  过了全样本 FDR、训练/测试、固定切分 OOS、扩展窗口、年度阶段五关；**没有任何指标能稳定预测未来收益或最大回撤**；
  广度（含改善）、行业集中度、ETF 资金结构都没有稳定证据。面板仍是描述，不是预测。

- **P2 可靠性审计**：`docs/p2-audit.md`（`python scripts/audit_p2.py`）：修了 vol20 分位窗口未来 20 天泄漏、leader_duration 与 i_leader_dur 口径不一致、无快照广度默认 0、partial 快照仍出解读。
- **P2 产品化**：`docs/regime-p2.md`（`python scripts/validate_vol_regime.py` → `docs/vol-regime-stats.json`）。
  A股·今日「03+ 波动环境 · 行业轮动观察」：v_vol20/v_vol_pct 五档（极低→高）对之后 5/20 日已实现波动的**历史均值**
  （18.0→27.7%，合并样本单调；2023/2024 年度内反向、测试期不单调，卡片里写明 caveat）；
  i_leader_dur → 未来 60 日行业轮动（IC 0.165）落成「领涨持续阶段」观察。**不预测涨跌、不推荐行业**。

## 功能三：看股（`/stock/`）

快速看一只 A 股 / 美股的单股档案：

- **搜索**：A 股 + 美股统一清单；`/` 聚焦、↑↓ 选择、Enter 打开、Esc 关闭；附最近查看（localStorage，最多 6 只）
- **自选**：股票名称旁「☆ 加关注 / ★ 已关注」；右侧「我的自选」侧边栏**按分组**显示（最新价、当日涨跌、20日涨跌），点击切换、× 移除，桌面滚动吸附；存 `atlas_watch_v2`（共享 `atlas-watch.js`，最多 80 只）；底部「我的关注 →」
- **K 线**：日线 / 周线 / 月线，1 年 / 3 年 / 全部；蜡烛 + 成交量 + MA5/10/20/60 + 量均5 + MACD(12,26,9)；十字线读数（含涨跌）、右侧价格标签；滚轮缩放、拖动平移、双击/按钮复位，触屏与窄屏可用缩放按钮
- **区间表现**：5日 / 20日 / 60日 / 120日 / 1年 / 年初至今，本股收益与相对等权全市场
- **统计**：最新价、昨收、52周区间与位置（距高/距低）、20/60日年化波动、近1年最大回撤（峰/谷日期）、20日均量
- **技术指标**：MA5 / MA10 / MA20 / MA60（乖离）、RSI14、MACD(12,26,9)、KDJ(9,3,3)、量比
- **衔接形态对比**：`带着这只股票去形态对比` → `/compare/?code=...&period=...`

页面数据全部来自本项目的日/周/月面板与等权全市场指数；只描述历史，不预测方向。

### 三个功能怎么联动

- **看股 ↔ 形态对比**：两者共享当前股票与周期（`localStorage` 的 `atlas_last_stock_v1`，带来源标记）；两个页面顶栏的对应链接自动带上 `code` 与 `period`，切页不丢上下文。
- **A股·今日 → 看股**：涨幅榜 / 跌幅榜点击股票名 → 看股（`/stock/?code=...&period=d`）；页面顶部「继续看」只提供「看股 K 线」入口。
- **A股·今日 不联动形态对比**：今日页主内容不出现形态对比入口，也不吃由形态对比写入的股票上下文；顶栏「形态对比」只保留普通导航，不带 `code` / `period`。
- **看股 → 形态对比**：`带着这只股票去形态对比` 与顶栏「形态对比」都带同一股票和周期。
- **形态对比 → 看股**：结果区头部「看股」按钮与顶栏「看股」回到同一只股票、同一周期。

## 目录

```
a-share-atlas/
  app.py              项目唯一入口（:8600；/ → /home，/compare/ 挂载形态对比）
  启动.bat            双击启动
  requirements.txt    numpy pandas flask requests openpyxl
  today/              功能一：A股·今日
    app.py            首页 Flask + 市场数据接口 + 挂载 compare/
    market.py         指数 / 全市场个股快照 / 涨跌家数 / 涨跌停 / 行业
    etf_flow.py       国家队 ETF 份额数据层（SSE / SZSE / 新浪 / 核心池 / 异动榜）
build_share_history.py  回补近 5 年份额历史；每次抓取后自动增量更新
    tracker.py        命令行版每日追踪 → reports/
    static/           index.html · app.js · app.css（无外部依赖）
    data/ reports/    首页缓存 / ETF 快照 / 报告（不进 Git）
    README.md preview.png
  stock/              看股页面层
    app.py            Flask 服务（/api/stocks、/api/stock）+ 单只股票摘要指标
    static/           index.html · app.js · app.css
  compare/            功能二：形态对比的页面层
    app.py            Flask 服务（/about、静态与 API）
    docview.py        极简 Markdown → HTML
    static/           index.html · app.js · app.css
  ssim/               形态对比核心库
    config.py         路径与常量（权重、档位、λ、STEP_CAP）
    fetch.py          新浪抓取（清单 / 日线 / 前复权因子）
    fetch_us.py       全美普通股清单（SEC）+ Yahoo 复权日线
    update_us.py      美股单只核对 / 全市场更新
    combined.py       跨市场（A股↔美股）检索、合并 kept 与横截面扫描
    panel.py          日/周/月面板（numpy 矩阵）+ 等权全市场指数
    features.py       vol / KDJ / MACD 通道序列
    analog.py         形态相似检索（FFT 滑窗相关）
    risk.py           EWMA 波动 + 两种回撤分布
    path.py           紫线（medoid）+ 80% 区间（z 标定）
    mtf.py / replay.py / industry.py / update.py
  scripts/            抓数 / 建面板 / 标定 / 误差追踪 / 验证实验
  tests/              run_tests.py + 145 项测试
  docs/method.md      方法说明
  docs/validation.md  验证报告（自动生成）
  docs/regime-validation.md  市场状态四维的历史有效性验证（P1，含明细 CSV）
  docs/regime-p2.md  P2 波动环境分级 + 行业轮动观察（研究 + 产品化）
  docs/p2-audit.md  P2 历史时点可靠性审计（发现的 bug / 修复 / 未解决风险）
  docs/ia-redesign.md  信息架构 v2：页面结构清单 / 新布局 / 视觉规范 / 实测
  docs/visual-redesign.md  视觉 v3「纸本晨报」：token / 逐页改动 / 实测
  docs/p4-watchlist.md  P4 我的关注：数据模型 / 页面 / 接口 / 实测
  docs/p5-announce.md  P5 个股公告：数据源可行性 / 分类 / 摘要规则 / 实测
  docs/p6-fundamental.md  P6 公司基本面：数据源 / 口径 / 五模块 / 同行比较 / 限制
  docs/p7-style-valuation.md  P7 市场风格估值：数据源 / 口径 / 分位 / 限制
  docs/vol-regime-stats.json  产品卡片引用的统计表（validate_vol_regime.py 生成）
  docs/upgrade-v1.md  V1.0 产品升级实施记录（新旧结构对比 / 改动 / 测试）
  glossary.py        统一指标解释（33 个指标 × 七件套；guide.js 渲染）
  data/               形态对比数据（不进 Git）
```

## 接口

**A股·今日（根路径）**

| 路径 | 说明 |
|---|---|
| `GET /api/today` | 今日全部数据（indexes / breadth / sectors / national / data_quality / regime，带 stale / building）；data_quality 给每个模块的状态、数据日、抓取时间、缺页/缺失/核心池覆盖；regime 为 P1 市场状态 |
| `GET /api/share_history` | 近 5 年核心池 ETF 份额 × 上证指数（日 / 周 / 月） |
| `GET /api/style_pe[?refresh=1]` | 市场风格估值（P7）：申万大盘/中盘/小盘/新股 的 PE 历史（dates + series + 各窗口 stats），缓存 `today/data/style_pe.json` |
| `GET /api/sector_stocks?name=计算机&n=6` | 行业排行展开用：某申万一级行业「今日快照」涨幅前 n 只（读 `stocks_cache.json` + `industry.json`；北交所不在看股面板里，跳过） |
| `POST /api/refresh` | 后台重抓今日数据 |
| `GET /api/health` | 首页数据与构建状态 |

**形态对比（`/compare/` 下）**

| 路径 | 说明 |
|---|---|
| `GET /compare/api/stocks?period=w` | A 股 + 美股合并股票清单 + 数据截至日（`market`: cn / us） |
| `GET /compare/api/overview?period=w&code=sz300979` | 一只股票的全历史 OHLCV + 默认区间长度 / 档位 |
| `GET /compare/api/analog?period=w&code=...&i0=..&i1=..&H=26` | 形态相似检索 + 风险参考 |
| `GET /compare/api/trend?period=w&code=...&i1=..&L=..&H=26` | 80% 区间 + 紫线（含 3 条其他可能） |
| `GET /compare/api/replay?period=w&code=...&i1=..&back=26&H=26&L=52` | 回放：N 期前的紫线/区间 vs 后来实际 |
| `GET /compare/api/track?period=w&H=26` | 该档位过去 12 次回放的平均（误差追踪） |
| `POST /compare/api/update?code=sz300979` | 核对这只股票的最新日线（后台线程） |
| `POST /compare/api/update_all?market=cn|us` | 启动当前市场全市场更新（A 股约 4 分钟 / 美股约 20 分钟）；已有任务时返回 `already + status` 而非报错 |
| `GET /compare/api/update/status` | 更新进度：`phase / percent / done / total / ok_count / fail_count / elapsed_sec` |
| `GET /compare/api/health` | 形态对比数据/标定自检 |

**看股（`/stock/` 下）**

| 路径 | 说明 |
|---|---|
| `GET /stock/api/stocks` | A 股 + 美股股票列表（code / name / market） |
| `GET /stock/api/stock?code=usAAPL&period=d` | 单只股票 OHLCV + 区间统计 + 技术指标；`period` 为 `d` / `w` / `m` |
| `GET /stock/api/quotes?codes=usAAPL,sz300979` | 自选批量报价（最多 80 只）：最新价、昨收、当日涨跌、`ret5`、`ret20`、`industry`(申万一级) / `sw2`、`amt_yi`（估算成交额 = 收盘 × 成交量，只 A 股）、数据日期；缺数据一律 `null` |
| `GET /stock/api/announce?code=sz300979&page=1&page_size=20&category=&q=&from=&to=&date=&anchor=` | 个股公告（P5）：分页列表 + 计数 + 概况（latest / latest_major / recent30 / sources / updated）；`markers=1` 返回 K 线日期聚合；12h 内走缓存，`refresh=1` 强制增量抓 |
| `GET /stock/api/finance?code=sh600519[&refresh=1]` | 基本面（P6）：最新一期 + 5 年年报 + 8 个季度累计 + 8 个单季 + 规则提示 + 主营构成 + 12 期报告表（含披露日 / 公告链接）；只 A 股 |
| `GET /stock/api/finance/peer?code=sh600519` | 同行比较：同申万一级行业（抽样 ≤30 家）最新年报 7 个指标的分布 + 本股位置 |
| `GET /stock/api/announce/detail?code=&id=` | 某条公告的规则抽取式摘要（按需下载 PDF → pypdf）；失败 `{ok:false,status:'pdf_failed',reason}` |
| `GET /stock/api/announce/digest?codes=a,b,c&limit=&days=&fill=1` | 自选股公告动态：读缓存汇总 major 公告；没缓存的进 `missing`（`fill=1` 顺手抓 ≤4 只） |

## 不做什么

- 两个功能都不给目标价、上涨概率、买卖信号。
- 形态对比不做行业/基本面/资金/事件类因子（只做价格形态 + 量能 + 大盘）；不预测方向。
- 不做实时行情：数据是日线收盘后口径；A股·今日 的 ETF 份额数据收盘清算后约 17:00 才公布。
