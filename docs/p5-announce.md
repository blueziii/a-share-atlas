# P5 · 个股公告与重大事件时间线

> 2027-01-01。范围：看股 `/stock/` 新增「公告 · 事件」标签（第 5 个）、K 线公告标记、公告 → 研究记录；
> 我的关注 `/watch/` 新增「公告动态」；我的研究 `/research` 列出带公告关联的研究记录。
> 数据在 `data/announce/`（gitignore，不进仓库）。所有抓取/解析失败都显式标出，不补造。

## 0. 数据源可行性审查（先做，再写代码）

| 来源 | 接口 / 方式 | 实测（2027-01-01，本机直连，无需代理） | 结论 |
|---|---|---|---|
| **巨潮资讯网**（主源） | `POST http://www.cninfo.com.cn/new/information/topSearch/query`（keyWord=6 位代码 → `orgId`：深市 `gssz…` / 沪市 `gssh…` / 科创板 `gshk…` / 北交所 `gfbj…`）<br>`POST http://www.cninfo.com.cn/new/hisAnnouncement/query`（pageNum/pageSize=30/column=szse\|sse/bj、`stock=代码,orgId`、`seDate` 可空） | 200，`application/json`，**约 0.1 s/页**；返回 `announcements[]`：`announcementId / secCode / secName / announcementTitle / announcementTime(epoch ms) / adjunctUrl(finalpage/YYYY-MM-DD/ID.PDF) / adjunctSize / announcementType / orgId / columnId / pageColumn` + `totalAnnouncement / totalpages`；PDF：`http://static.cninfo.com.cn/{adjunctUrl}` → **200 application/pdf**，`pypdf` 可抽出中文正文（例：贵州茅台 2025-056 增持结果公告 3 页 ~90KB，正文可读） | **采用：主源**。深/沪/北交所全覆盖（300979 全历史 672 条、600519 1294 条、920000 186 条）；按股票查、有 ID 有 PDF；无 key、无验证码 |
| **上交所** | `GET https://query.sse.com.cn/security/stock/queryCompanyBulletin.do?jsonCallBack=…&productId=600519&securityType=0101,120100,020100,020200,120200&reportType2=&reportType=ALL&beginDate=&endDate=&pageHelp.*`（Referer 必须是 sse.com.cn） | 200 jsonp，~1.2 s；字段 `TITLE / SSEDATE(披露日) / ADDDATE(发布时间) / URL(/disclosure/…pdf) / BULLETIN_HEADING(临时公告/定期报告)`、`pageHelp.total`。**坑**：新接口 `queryCompanyBulletinNew.do` 同一套参数返回 `total=0`（不可用），旧 `queryCompanyBulletin.do` 才有数据；**PDF 链接有 JS 反爬**（返回 7363 字节 `acw_sc__v2` 挑战页），服务端下不到 | **采用：辅源（仅沪市，只做核对/补漏）**。元数据 2025-01-01~2026-12-31 对 600519 返回 93 条，与巨潮同日期数一致；**它的 PDF 不进摘要**（会走「解析失败」降级，给原文链接） |
| **深交所** | `POST https://www.szse.cn/api/disc/announcement/annList?random=…`，JSON `{seDate:[起,止], stock:[6位], channelCode:["listedNotice_disc"], pageSize:50, pageNum:1}`（Referer szse.cn） | 200，~2.3 s；`announceCount` + `data[]`：`annId / title(带「平安银行：」前缀) / publishTime / attachPath / attachSize / secCode / secName`。PDF：`https://disc.static.szse.cn/download{attachPath}` → 200 PDF（www.szse.cn 直连 403）。`channelCode=""` 会 500，必须 `listedNotice_disc`（临时公告）——`fixed_disc` 只有定期报告 | **采用：辅源（仅深市）**。`annId == 巨潮 announcementId`（同一套 ID 空间）→ 去重可精确对上 |
| **北交所** | 页面 `https://www.bse.cn/disclosure/announcement.html` → JS 里找到 `POST /disclosureInfoController/companyAnnouncement.do`，要 `companyCd / disclosureType / disclosureSubtype / xxfcbj:["2"] / hyType / isNewThree` 等一堆内部参数 | 端点可发现；参数结构复杂、无公开文档、易变 | **本轮不接**。北交所公告由巨潮覆盖（orgId `gfbj…`，920000 实测 186 条） |
| 其它（东方财富等） | — | — | 不用：不是官方披露渠道 |

**关键结论**：巨潮一家就把 深/沪/北 三市 + 历史 + PDF 全覆盖了，且最快最稳；上交所/深交所用来做**跨来源去重与补漏**（同一条公告会在 `ids` 里留下各自来源的 id）。
**做不到 / 不假装能做到**：上交所 PDF 需浏览器过 JS 挑战（服务端拿不到 → 摘要会明确写「无法自动解析，请点原文」）；北交所官网接口未接；PDF 是扫描件 / 加密时 `pypdf` 抽不到字 → 返回 `pdf_failed`，**不生成摘要**。

## 1. 数据结构（`data/announce/<code>.json`，一股票一文件；`data/` 已 gitignore）

```json
{ "v": 1, "code": "sz300979", "code6": "300979", "name": "华利集团", "orgId": "nssc1000601",
  "updated": "2027-01-01T08:25:03+08:00",
  "sources": { "cninfo": {"ok":true,"at":"…","error":"","total":672,"fetched":60,"pages":2,"added":…,"dup":…},
               "szse":  {"ok":true,"at":"…","n":96,"fetched":96,"added":…,"dup":…} },
  "items": [ {
      "id": "cn:1225695830",              // 主键（首次收录的来源 + id）
      "src": "cninfo",
      "ids": {"cninfo": "1225695830", "szse": "1225695830"},   // 同一公告在各来源的 id（去重凭据）
      "code": "sz300979", "code6": "300979", "name": "华利集团",
      "title": "关于对外投资的进展公告",
      "published_at": "2026-11-30T16:54:47+08:00",   // 披露时间（巨潮 announcementTime；上交所 SSEDATE+ADDDATE 时）
      "published_date": "2026-11-30",
      "category": "equity", "category_cn": "股权与资本运作", "subtype": "对外投资", "tier": "major",
      "type_codes": "01010503||010112||010115||011705",   // 巨潮原始分类码（留档追溯）
      "event_date": null,                  // 事件发生日（只有原文「截至 YYYY 年 M 月 D 日」抽到时才填）
      "url": "http://static.cninfo.com.cn/finalpage/2026-11-30/1225695830.PDF",
      "page_url": "http://www.cninfo.com.cn/new/disclosure/detail?stockCode=300979&announcementId=1225695830&orgId=nssc1000601",
      "size_kb": 163 } ],
  "summaries": { "cn:1225695830": { "status": "ok", "method": "extract-v1", … } }   // 按需生成
}
```

- `published_at` = **公告披露时间**；`event_date` = 原文里「截至…日」的**事件日期**（可空）。两者分开存、分开展示（时间线写「披露 11-30 16:54」，摘要里写「事件日期 2026-11-29（原文：截至…）」）。
- 摘要状态：`ok` ｜ `pdf_failed`（下载/解析失败，带 `error`）｜ 没有记录 = 还没人展开过。
- 抓取状态按来源写 `sources[src] = {ok, at, error, total, fetched, …}`：失败时保留旧 `items`，`updated` 仍是上次成功时间。

## 2. 分类体系（纯标题关键词规则，`announce.classify`）

| 类别 | key | 例（subtype） |
|---|---|---|
| 财务与业绩 | `fin` | 年度/半年度/季度报告、业绩预告、业绩快报、业绩修正、业绩说明会、减值计提、会计政策、审计/专项说明 |
| 重大经营 | `biz` | 重大合同 / 中标 / 订单、项目·产能、客户·供应商、战略合作、经营数据、产品注册 / 获批、关联交易 |
| 股权与资本运作 | `equity` | 增持、减持、回购、向特定对象发行、可转债、债券融资、股权转让 / 收购、资产重组、股权激励、对外投资、出售资产 |
| 分红与股本 | `dividend` | 利润分配 / 分红、权益分派、资本公积转增、股权登记 / 除权除息、限售解禁、股本变动 |
| 公司治理 | `gov` | 股东大会、董事会 / 监事会、人事变动、章程 / 制度、控制权 / 实控人、中介机构 |
| 风险事项 | `risk` | 立案 / 处罚 / 监管（函）、诉讼仲裁、违约逾期、冻结 / 拍卖、退市风险警示、股份质押、风险提示、资金占用 / 违规、失信 |
| 其他重要事项 | `other` | 募集资金、政府补助、理财 / 现金管理、其他 |

- **匹配顺序 = 优先级**：审计专项说明 → risk → dividend → equity → fin → biz → gov → other（先命中先得）。例：「关于控股股东部分股份解除质押」→ risk/股份质押；「关于变更注册资本并修订公司章程」→ gov；「关于 2025 年半年度利润分配方案」→ dividend。
- `tier`（重要程度）= **按类别分组**：`fin / biz / equity / dividend / risk` → `major`；`gov / other` → `routine`；例外：`gov/控制权·实控人` → `major`。
  **只是类型分组，不是利好/利空判断**（分类结果里没有任何「好坏」字段，页面文案也写明）。
- K 线标记只画 `major`；「公告动态」也只列 `major`。
- 局限：只看标题关键词，不看正文；标题措辞不规范的会落到 `other`；一类里混「已实施」与「拟计划」的，看 subtype + 摘要的 stage。

## 3. 摘要规则（`announce.summarize_text`，`method: extract-v1`，**规则抽取不是 AI**）

先 `pypdf` 抽 PDF 前 12 页文本（>40 字才算 ok）→ 按句号 / 分号 / 问号切句（PDF 折行先并回一句）→ 产出：

| 字段 | 规则 |
|---|---|
| `highlights`（要点） | 抽 3~4 句「原文逐字」句子：含金额/比例 +3、含日期/期限 +1、含阶段词 +2；跳过「保证…真实准确完整」「不存在虚假记载」「重要内容提示」等套话；>170 字扣分 |
| `figures`（关键数字） | 正则抽 金额（亿/万元、元、美元…）、比例（%）、期限（N 个月/年/日）、日期（YYYY 年 M 月 D 日）、数量（股/份）；**value 来自原文**，每条带 `quote`（原句） |
| `parties`（涉及主体） | 词表命中：控股股东 / 实际控制人 / 一致行动人 / 全资子公司 / 子公司 / 董事 / 监事 / 高级管理人员 / 持股 5% 以上股东 / 客户 / 供应商 / 交易对方… |
| `stage`（进展阶段） | 固定词表按序匹配：已完成 → 已签署 → 已生效 → 已审议通过 / 获批准 → 董事会审议通过 → 尚需审议 / 批准 → 筹划 / 拟开展；带 `stage_quote` 原句 |
| `uncertain`（尚未确定） | 含「不确定 / 尚需 / 能否 / 存在…风险 / 不构成承诺 / 以实际…为准」的原文句（≤3 句） |
| `event_date` | 原文「截至 YYYY 年 M 月 D 日」→ 回填 `item.event_date` |

**硬规则**：不推测没披露的数字；不把「框架协议 / 意向」写成已完成（stage 取原文词）；不写利好 / 利空 / 目标价 / 概率；每句都能在原文找到；解析失败 → 不给摘要，只给「解析失败 + 原文链接」。
**局限**：PDF 折行/表格错位会切坏句子（所以 `quote` 只作「原文线索」）；扫描件/图片 PDF → `pdf_failed`；扫描版不予 OCR。

## 4. 接口（`stock/app.py`，全部只读本地缓存，必要时才抓）

| 路径 | 说明 |
|---|---|
| `GET /stock/api/announce?code=&page=&page_size=&category=&q=&from=&to=&date=&anchor=` | 公告列表（分页 20/页；分类/关键词/时间范围/单日/锚点 id 自动翻页）。返回 `total/page/pages/counts{all,fin,…}/items[]/all_total/recent30/latest/latest_major/sources/updated`。缓存 `updated` 超过 12h（或 `refresh=1`）会先做一次增量抓取（巨潮 2 页 + 辅源） |
| `GET /stock/api/announce?code=&markers=1` | K 线标记：按日期聚合的 `major` 公告 `[{date,n,major,ids,titles}]` |
| `GET /stock/api/announce/detail?code=&id=[&force=1]` | 某条公告的抽取式摘要（按需下载 PDF → pypdf → 摘要 → 写回 `summaries`）；失败返回 `{ok:false,status:'pdf_failed',reason}` |
| `GET /stock/api/announce/digest?codes=a,b,c&limit=&days=[&fill=1]` | 自选股公告动态：读各股缓存，汇总 `major` 公告；没缓存的代码放 `missing`（`fill=1` 时顺手抓 ≤4 只） |

增量：`refresh(code, pages=2)` 只抓巨潮最新 2 页（60 条）+ 辅源时间窗（近 400 天，深交所 ≤100 / 上交所 ≤200 条）；已有条目按 id / 标题+日期去重，不重复写。`merge_items` 命中的会补齐 `ids` 与缺字段。

## 5. 页面

### 5.1 看股 `/stock/` → 「公告 · 事件」标签（第 5 个 tab）

- **顶部概况**（4 格）：最近公告日期（+ 标题）｜ 最近一次重要事件（标题 · 日期 · 类别）｜ 近期公告数量（近 30 天 + 已抓取总数）｜ 数据更新（时间 + 各来源状态 `巨潮 ✓ 深交所 ✓`，失败 `✗` 带 hover 原因）。
- **筛选**：类别小章（全部 + 各类计数）｜关键词搜索（320ms 防抖，搜标题/subtype/类别名）｜时间范围（近 3 / 6 / 12 / 36 个月 / 全部，默认 12）｜「刷新公告」（`refresh=1`）。命中过滤时显示可点掉的「日期 / 关键词」chip。
- **时间线**（新 → 旧，每页 20，上一页 / 下一页）：日期块（`MM-DD` + 年份/时刻）｜类别章 + subtype + `重大` 标 + 来源｜标题（→ 巨潮披露页）｜`原文 PDF ↗` / `披露页 ↗` / `看摘要` / `写研究记录`｜有 `event_date` 时标「事件日期」。
- **看摘要**（展开）：机器抽取声明（方法 · 原文页数）→ 要点（原文句）→ 进展阶段（+原句）→ 关键数字（chips）→ 涉及主体 → 尚未确定 → 原文链接；失败显示「无法自动解析这份公告的 PDF：<原因>。没有生成摘要 —— 请直接看原文」。
- **写研究记录**：预填 `【公告】标题（日期）` + 标签 `数据事实` + 挂 `ann` 引用 → 保存后该条记录显示「关联公告：…」（P4 的 `atlas_records_v2` 增加可选字段 `ann:{id,title,date,url}`，老记录不受影响）。
- **K 线标记**：`major` 公告按日期聚合，画在价格区底部的靛蓝小三角（`path.ann-mark[data-anndate]`，`<title>` 写日期+条数）。透明命中层 `#stockHit` 盖在图上 → 点击按 x 找最近的标记（±1 根 K 线）→ 切到「公告 · 事件」并自动加「日期 YYYY-MM-DD」筛选（可 ✕ 清除）。
- **深链**：`/stock/?code=sz300979&ann=<id>` → 自动打开公告 tab → 服务端按 `anchor` 翻到该条所在页 → 该条 `.hit` 高亮并滚到中间。

### 5.2 我的关注 `/watch/` → 「公告动态」

- 自选股最近 180 天的 `major` 公告流水（`/stock/api/announce/digest`，上限 80 条）：日期块｜类别章｜股票名｜subtype｜`新` / `已读` ｜标题。
- 筛选：按股票下拉、按公告类型下拉；「刷新」= `fill=1` 顺手抓没缓存的。
- 点标题 → `/stock/?code=…&ann=…&period=d`（深链到那条公告）；点击即写本地已读 `atlas_ann_read_v1 = {annId: iso}`（`/watch` 上显示「已读」并变淡；**没有推送通知**）。
- 没有自选 → 整块隐藏；没有公告 → 空态文字（并提示哪些股还没抓过）。

### 5.3 我的研究 `/research`

- 「个股观察记录」里带 `ann` 的记录显示「关联公告：标题 · 日期」（链到原文披露页）→ 可以在一处看到「公告 → 我的观察」。
- （P4 的 01/03/04 不动）

## 6. 文件清单

| 文件 | 改动 |
|---|---|
| `stock/announce.py` | **新增**：数据层（cninfo/sse/szse 抓取、分类、去重合并、更新、查询分页、K线标记聚合、PDF→pypdf→抽取式摘要、公告动态 digest） |
| `stock/app.py` | 新增 `/api/announce`、`/api/announce/detail`、`/api/announce/digest`；`import announce` |
| `stock/static/index.html` | 第 5 个 tab「公告 · 事件」+ `#annCard` 面板（概况 / 类别 / 搜索 / 时间范围 / 刷新 / 列表 / 分页） |
| `stock/static/app.js` | 公告模块：`loadAnnounce / renderAnn / annToggleSummary / annToNote / annOpenDate / annOnStock / loadAnnMarkers`；drawChart 画 `.ann-mark` + 点击坐标命中；loadStock 后 `annOnStock()`；`saveNote` 带 `PENDING_ANN`；`renderNotes` 显示关联公告；保留 `?ann=` 深链（init 的 replaceState 不丢 ann） |
| `stock/static/app.css` | `.ann-*`（概况格 / 类别章 / 时间线 / 摘要框 / 分页 / `.ann-mark` / `.hit`）・`.note-ann` |
| `today/static/watch.html` / `watch.js` / `app.css` | 「公告动态」区块 + `loadWatchAnn / renderWatchAnn` + 已读 `atlas_ann_read_v1` + 样式 |
| `today/static/atlas-watch.js` | 记录可选 `ann` 引用：`cleanAnn / addRecord(…, ann) / updateRecord(patch.ann)` |
| `today/static/research.js` | 记录里显示「关联公告」 |
| `tests/test_p5_announce.py` | **新增 13 项**（见 §8） |
| `tests/test_ia_v2.py` | 看股 tab 数 4 → 5（加 `ann`） |
| `docs/p5-announce.md` | 本文件 |
| `README.md` / `today/README.md` | 公告功能、接口、数据源、测试数 |

**未改**：`today/regime.py`、`vol_regime.py`、`insight.py`、`ssim/*`（算法与 P1/P2 口径）、`scripts/*`、`glossary.py`、`guide.js`、P4 的 watch 结构 / 记录结构（只**加**可选 `ann` 字段）。

## 7. 约束核对

| 要求 | 做法 |
|---|---|
| 官方源优先 | 巨潮（主）+ 上交所 / 深交所（辅，核对）；不用第三方 |
| 保留原始标题 / 代码 / 公司名 / 披露时间 / 类型 / 原文链接 / PDF 链接 | `items[]` 全有；`type_codes` 留原始分类码 |
| 区分披露时间与事件时间 | `published_at` / `event_date`（后者只在原文有「截至…日」时填） |
| 跨来源去重 | `ids{}` 同名 id 或 同日期+标题（含深交所「公司名：」前缀）→ 一条 |
| 可追溯 | `src`、`ids`、`url`、`page_url`、`type_codes` |
| 增量 | `refresh(pages=2)` + 400 天辅源窗；12h 内不重抓；去重不重复写 |
| 失败显式 | `sources[src].ok=false + error`；`summaries[id].status='pdf_failed' + error`；无缓存 → `{ok:false,error}` |
| 不用脆弱接口进生产 | `queryCompanyBulletinNew.do`（返回 0）、北交所内部接口、上交所反爬 PDF → 都不当主链路（见 §0） |
| 分类规则化 / 不判好坏 | §2；无「利好/利空」字段 |
| 摘要可核对 | 每条是原文逐字句 / 原句 quote；声明 `method=extract-v1`、`规则机器抽取` |
| K 线联动 | `.ann-mark` + 点击 → 当日公告；公告 → 写研究记录（`ann` 引用） |
| 已读 | `atlas_ann_read_v1`（localStorage）；不做推送 |
| 不影响 P4 / 主题 / 移动端 | 记录结构仅加可选 `ann`；样式全用 v3 token；≤900/≤560 断点 |

## 8. 测试与实测

### 8.1 自动化（不联网）

`python tests/run_tests.py` → **126 / 126 PASS**（P4 时 113 + 新增 `test_p5_announce.py` 13 项；`test_ia_v2` 看股 tab 数 4→5 只是改断言）。
新增测试：
1. `test_classify_rules` — 19 个标题的 类别/tier；分类结果无「利好/利空」字段
2. `test_merge_dedupe_across_sources` — 深交所同 id、上交所同标题同日期、深交所「公司名：」前缀；不同日期同标题 → 新增；排序新→旧
3. `test_list_items_filter_and_paging` — 分页 / 越界 / 分类 / 关键词 / from / to / date / tier / anchor / counts
4. `test_markers_aggregate` — 只聚合 major；routine 不标
5. `test_summarize_text_extractive_and_verbatim` — highlights 逐字来自原文；数字 value 可在原文找到；阶段/不确定；套话不进要点；无利好/利空/目标价/概率字样
6. `test_summary_failure_degrades_not_fabricates` — 连不上 URL / 无 URL → `pdf_failed`；不存在的 id → `not-found`；不写空摘要
7. `test_store_roundtrip_and_status` — save/load、digest（missing/have、只 major）、status
8. `test_code_normalisation` — 6 位 → sh/sz 全码
9. `test_api_announce_list_markers_detail_digest` — 临时 store（不联网）打 4 个接口：列表字段、过滤、markers、detail（缓存 ok / pdf_failed）、digest missing、400 / 美股报错
10. `test_stock_page_ann_tab_markup_and_js` — tab/pane id、js 函数与文案、css 类
11. `test_watch_ann_feed_and_read_state` — watch 页公告动态 id / 函数 / 已读键
12. `test_records_support_ann_reference` — `cleanAnn`、`addRecord(..., PENDING_ANN)`、`wrec-ann`、`r-note-ann`
13. `test_docs_exist` — 本文档

### 8.2 真数据实测（本机，2027-01-01）

| 项 | 结果 |
|---|---|
| `/api/announce?code=sz300979` 首次 | ~4.8s（巨潮 2 页 60 条 + 深交所核对 96 条 → 去重后 96 条：新增 60 + 30 补漏，60 条命中同一 annId） |
| `/api/announce?code=sh600519` 首次 | ~1.5s（巨潮 30 条 + 上交所 85 条；30 条按 日期+标题 去重命中、55 条上交所独有补进 → 85 条） |
| 分类分布（300979，96 条） | 公司治理 41 · 其他 30 · 财务与业绩 11 · 重大经营 5 · 分红与股本 3 · 股权与资本运作 3 · 风险事项 3 |
| 摘要（cn:1225695830 对外投资进展，9 页 PDF） | 0.17s（已缓存后）；stage「已签署」+ 原句；金额 5 亿美元 / 比例 25% / 日期 2026-11-10、2026-11-29 等；highlights 4 句 |
| 摘要失败 | 上交所条目（acw_sc 挑战页）→ `pdf_failed`，「返回的不是 PDF（text/html）」，页面显示「无法自动解析…请直接看原文」 |
| Playwright 流程 1（看股公告） | 14/14 通过：K线标记存在、列表 20 条、概况、8 个类别章、分类筛选、关键词、时间范围、翻页、展开摘要（机器抽取文案）、写研究记录（预填 + ann 引用 + 记录显示关联公告）；K 线标记点击另测：滚到图内按坐标点 → 切到公告 tab + 「日期 2026-03-10」筛选 2 条 |
| Playwright 流程 2（公告动态） | 12/12：无自选隐藏、有自选显示、股票筛选、类别筛选、点标题 → `/stock/?…&ann=…` 深链打开公告 tab 并高亮该条、已读写入 localStorage、回 /watch 显示已读 |
| 主题 / 终端 | 浅 / 夜深色同一 DOM；1440 与 390 宽无横向溢出；0 console error |

### 8.3 已知限制

1. **只覆盖 A 股（沪深）**：`/api/announce` 对 `usAAPL` 返回「公告目前只覆盖 A 股（沪深）」。北交所股票不在看股市集里（P4 起就不含 bj），所以也没暴露。
2. **上交所 PDF 无法服务端下载**（JS 挑战）→ 上交所独有条目「看摘要」会是 `pdf_failed`；它们多数是旧公告（巨潮只抓了最新 2 页）。可点「刷新公告」多抓巨潮页，但当前 `refresh` 固定 `pages=2` 没做「加载更早」。
3. **巨潮只抓最新 60 条/股**（`pages=2`）；更早的靠深交所辅源补近 400 天（SZ）；更早历史需要再抓（未做按钮）。
4. 分类看标题关键词：会有一类错放（如「关于变更注册资本并修订章程」→ 公司治理（章程）——合理但主观）；`other` 占比较高（300979 的 30/96）。
5. 摘要为**抽取式**：句子可能被 PDF 折行/表格切坏（已做折行合并，仍不完美）；表格里的数字不成句时可能不进 `highlights` 但会进 `figures`；扫描件/图片 PDF 不 OCR。
6. `event_date` 只在原文出现「截至 YYYY 年 M 月 D 日」时才有，不是每条都有；不是每份公告都有明确事件日。
7. 抓取是**同步**的：第一次打开某只股票公告 tab 可能等 1~5 秒（之后 12h 内走缓存）；`/watch` 的 digest 只读缓存（`fill=1` 时最多顺手抓 4 只）。
8. 「我的研究」只做了记录里的「关联公告」显示，没有做「该股票全部公告」的横向视图（看股页里有）。
9. K 线标记只画 `major`；日线 1 年视图里标记可能叠在一起（按日期聚合为一个三角，`<title>` 写条数）；周/月线按「≤ 该周期的最近一根」映射。
