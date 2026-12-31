# P4 · 我的关注：自选股体系 + 个股研究记录

> 2026-12-31。范围：新增 `/watch`「我的关注」页；看股 `/stock/`、A股·今日 `/home`、形态对比 `/compare/`、我的研究 `/research` 做联动改造。
> **沿用 localStorage（无账号体系）**；不改算法与 P1/P2 口径；不加买卖建议 / 评分 / 预警。
> 先检查现状 → 出设计 → 再实施。实测数据见 §8。

## 0. 一句话

把「自选」从一个扁平的代码列表，升级成**我的关注**：多个分组（重点关注 / 长期观察 / 短期观察 / 自建）、可排序、可分组、四个入口都能 ☆ 加关注，
点进去就是个股研究；每只股票下面有**时间线形式的研究记录**（自由文本 + 可选标签，可改可删可撤销）。
旧数据（`atlas_stock_watch_v1` / `atlas_stock_notes_v1`）首次打开时自动迁移，不丢。

---

## 1. 现状检查（P4 之前已经有什么）

| 已有 | 位置 | 说明 |
|---|---|---|
| 自选股（扁平） | `atlas_stock_watch_v1`：`[{code,name,market,price,chg_pct,ret20,date,added}]` | 看股页右侧「我的自选」可加 / 删 / 点开；`/research` 再做一份列表 + 刷新行情 |
| 观察记录 | `atlas_stock_notes_v1`：`[{id,code,name,text,at}]` | 看股页「我的观察」：一个 textarea + 「记一笔」，只有新增 + 删除；`/research` 全量列表 + 删除 |
| 批量报价 | `GET /stock/api/quotes?codes=` | `code / name / market / price / prev / chg_pct / ret20 / date`，最多 80 只 |
| 股票清单 | `GET /stock/api/stocks` | `code / name / market`（A 股 + 美股 10715 只） |
| 形态对比 → 个股 | `/compare/` 结果区「看股 ↗」 | 带 code + period |
| 个股 → 形态对比 | 看股页「带着这只股票去形态对比」+ 顶栏 | 带 code + period |
| 个股 → 行业 | `/stock/api/stock` → `industry`（申万一级，`data/industry.json` 的 `map`） | 只在个股接口里算过 |
| 首页个股行 | 涨跌榜前 10（`breadth.gainers / losers`：`code,sym,name,pct,price,amount_yi`） | 只有 `a.rk` 整行链接，没有加自选入口 |
| 行业排行 | `/api/today → sectors`（31 个申万一级：name,pct,n,up,down） | 纯行业聚合，**没有个股行** |
| 全市场快照 | `today/data/stocks_cache.json`：`rows[{code(6位),name,pct,price,amount}]`（今日快照，09:5x 的盘中数） | 目前只有 `gainers/losers` 写进 payload |
| 我的研究 `/research` | 自选股 / 个股观察记录 / 历史分析记录（`ssim_saved_v1`） | 3 块，都是只读列表 + 删除 |

**缺口**（对 P4 要求）：没有独立「我的关注」入口；没有分组 / 分组顺序 / 股票顺序；不能从首页 / 行业 / 形态对比加自选；
自选列表没有行业、5 日、成交额；没有「记录为什么关注 / 风险 / 复检条件」的结构化与标签；记录不能修改 / 撤销；
没有 JSON 备份恢复；报价与记录混写在同一数组（旧自选把行情也写进了 watch 数组里）。

---

## 2. 数据模型（localStorage，全部键分开存）

| 键 | 内容 | 说明 |
|---|---|---|
| `atlas_watch_v2` | `{v:2, groups:[{id,name,codes:[…]}], meta:{code:{name,market,added}}, view:{group,sort,sel}, updated}` | 自选结构。`view.group` = `'all'` 或 group id；`view.sort` = `manual｜chg｜ret5｜ret20｜name`；`view.sel` = 当前选中的股票（详情栏） |
| `atlas_watch_quotes_v1` | `{v:1, at, map:{code:{…quote}}}` | **行情缓存**（与用户记录分开存）：price / chg_pct / ret5 / ret20 / industry / amt_yi / date / name / market |
| `atlas_records_v2` | `[{id,code,name,text,tags:[…],at,upd}]` | 个股研究记录。`at` 创建时间、`upd` 最后修改时间（`null` = 没改过） |
| `ssim_saved_v1` | 原有（形态对比「存入档案」） | 不动；备份时一并带上 |
| `atlas_stock_watch_v1` / `atlas_stock_notes_v1` | 旧版 | **只读迁移源**：首次加载 v2 时转换，之后不再写 |

- **迁移**（`AtlasWatch.ensure()`，任何页面第一次调用时）：
  - 没有 `atlas_watch_v2` → 建 3 个默认分组「重点关注 / 长期观察 / 短期观察」，把旧 `atlas_stock_watch_v1` 的代码按原顺序放进「重点关注」，`name/market/added` 进 `meta`；
  - 没有 `atlas_records_v2` → 把旧 `atlas_stock_notes_v1` 的每条转成 `{id,code,name,text,tags:[],at,upd:null}`。
  - 重复 code 去重（保留第一次出现）；损坏的 JSON 当作没有（不抛错）。
- **一只股票只属于一个分组**（分组互斥）。已在别的分组时再添加 → **移到**新分组并提示（防止重复）。
- **上限 80 只**（受 `/stock/api/quotes?codes=` 80 只上限约束）；分组上限 12 个，组名 ≤ 16 字。
- localStorage 不可用（隐私模式）→ 退回本页内存对象，不报错。
- 所有用户数据都只在浏览器 localStorage，**不会进 Git**（`data/` 和 `today/reports/` 已 ignore；这里什么都没有写盘）

### 2.1 标签（可选）

`TAGS = [why 为什么关注, now 当前观察, data 数据事实, risk 风险, revisit 复检条件, follow 后续跟踪]`
编辑器 = 一个 textarea（**只有这一个必填**）+ 6 个可点的标签 chip（可不选）。不强制分栏填写。

---

## 3. 页面与交互设计

### 3.1 新增 `/watch`「我的关注」

```
顶栏（5 个入口：A股·今日 / 看股 / 形态对比 / 我的关注 / 我的研究）

hero：WATCHLIST / MY FOCUS ·「我的<em>关注</em>」· 一句说明 · 计数（N 只 · M 组 · K 条研究记录）

[分组标签]  全部 5 ｜ 重点关注 3 ｜ 长期观察 2 ｜ 短期观察 0 ｜ …      [管理分组]
[管理分组 展开] 分组顺序 = 这里顺序；每行：名称（可改）/ N 只 / ↑ ↓ / 删除；下面：新分组名称 + 新建
[添加栏]    搜索股票（代码 / 名称，联想 8 条）→ 点联想行直接加进「加入分组」下拉所选分组（默认上次查看的分组）
            [加入分组 ▾]

[行情行]  行情截至 2026-12-30 收盘 · 已刷新 09:52（失败时：刷新失败，显示 09:52 的缓存）
[表头]    股票 | 现价 | 当日 | 5日 | 20日 | 行业 | 成交额 | （操作）
[行]      华利集团 sz300979  41.80 +2.28% +1.70% +10.67% 纺织服饰 1.35亿  ↑ ↓ ★
          · 点股票名 → 看股；点这一行其它位置 → 右侧详情 · ★ = 已关注（点一下移出）· 数据日与最新不同 → 价格旁标「12-29」
[空态]    没有关注 → 「还没有自选股…」 + 去 涨跌榜 / 看股 / 形态对比 的链接
          分组空 → 「「长期观察」里还没有股票，用上面搜索加进来」

右侧（sticky）── 选中股票的详情
 名称 · 代码 · 分组下拉（改分组）   [移出关注]
 41.80 +2.28%
 5日 / 20日 / 行业 / 成交额 / 数据日 2026-12-30（更新于 09:52）
 [看股详细 →] [形态对比 →]
 ── 研究记录（N 条）             [＋ 记一条]
   编辑器：textarea + 标签 chips + [保存] [取消]
   时间线（新→旧）：2026-12-31 09:20 创建 · 修改于 10:02  [为什么关注][风险]  [编辑][删除]
                    正文……
```

- **排序**：点表头「当日 / 5日 / 20日 / 股票名」= 按它排（再点切换升/降）；回到「手动」= 组内 `codes` 原顺序（↑↓ 可改）。排序与分组存 `view`，刷新后还在。
- **删除记录可撤销**：toast「已删除这条记录 · 撤销」（5 秒内）。
- **跳转**：详情「看股详细 →」`/stock/?code=…`；「形态对比 →」`/compare/?code=…&period=d`。
- **移动端 ≤980px**：变成单列（列表在上、详情在下）；≤760px 行折叠成两行（名 + 价/涨跌，第二行 代码·行业·5日·20日），表头隐藏，分组标签横滑。

### 3.2 四个入口的「☆ 加关注」

| 入口 | 位置 | 交互 |
|---|---|---|
| A股·今日 | 涨跌榜（涨幅 / 跌幅前 10）每行末尾 `☆` | 点 `☆` → 加入「上次查看的分组 / 默认 重点关注」；再点 = 移出；`★` = 已关注 |
| A股·今日 · 行业排行 | 点行业行 → 展开「今日涨幅前 6 只（今日快照 09:5x）」，每只带 `☆` | 数据来自新接口 `GET /api/sector_stocks?name=计算机`（`stocks_cache.json` + `data/industry.json`，只读、无新数据源） |
| 看股 `/stock/` | 名称旁「☆ 加自选」（原有）→ 改走 v2；侧栏按分组列出 | 加进当前分组（上次在 /watch 看的组） |
| 形态对比 `/compare/` | 结果区 `head-actions` 新增「☆ 关注」；全市场扫描每行 `☆`；相似片段卡 `☆` | 同一套 `[data-wadd]` 委托 |

- 所有 `☆` 统一用 `[data-wadd][data-wname]` + `AtlasWatch.bindAdd()` / `syncAdd()`；页面重渲染后调一次 `syncAdd()` 同步 `★/☆`。
- 统一 toast：`已加入「重点关注」` / `已移到「长期观察」` / `已在「重点关注」` / `已从我的关注移出`。

### 3.3 看股 `/stock/`

- 侧栏「我的自选」→ 按分组显示（组名小标 + 组内股票，仍是原「名字/价格/涨跌/20日」紧凑两行），底部「我的关注 →」。
- 「我的观察」→ 改用 `atlas_records_v2`：textarea + 标签 chips + 记一笔；记录条目带 **编辑 / 删除**，修改过的显示「修改于 …」。
- 其它（K 线、一眼看懂、4 标签、去形态对比）不动。

### 3.4 我的研究 `/research`

- 01 **自选股** → 改成「我的关注」摘要：分组 + 只数 + 「打开我的关注 →」（列表本身搬去 `/watch`）。
- 02 **个股观察记录** → 读 `atlas_records_v2` 全量时间线（带标签、股票链接到 `/watch?code=…`、删除）。
- 03 **历史分析记录** → 原样（`ssim_saved_v1`）。
- 04 **备份与恢复**（新）：
  - 「导出备份（JSON）」→ 下载 `atlas-backup-YYYYMMDD-HHMM.json`：`{app:'a-share-atlas', kind:'atlas-backup', version:2, exportedAt, watch, records, saved}`（**不含行情缓存**）
  - 「从备份恢复」→ 选文件 → 校验（kind/结构）→ 确认「覆盖当前自选与研究记录」→ 写入三个键 → 重新加载
  - 非法文件给出原因（「这不是 A股图鉴 的备份文件」「备份里没有自选分组数据」…）

### 3.5 视觉

沿用视觉 v3「纸本晨报」的 token、墨线分栏、靛蓝章节号、朱砂印；新页面是**墨线表格 + 右侧详情栏**，不套一堆卡片：
- hero 用 `.watch-hero`（与 `.research-hero` 同款：顶部 3px 墨线 + 底部 1px）；
- 分组标签 = 下划线 tab（选中墨色下划线）；分组管理是内联展开的一段（不是弹窗后台表单）；
- 表头 `--muted` 小字 + 底部 1px 墨线；行与行 1px 细线；选中行左侧 2px 靛蓝条；
- 研究记录 = 时间线：左侧日期（Georgia 数字）+ 标签 chip（`--line` 边）+ 正文；新建编辑器是一个 textarea + chips。

---

## 4. 接口改动（只加字段 / 新只读接口，不改旧字段）

### 4.1 `GET /stock/api/quotes`（加字段）

| 新字段 | 来源 | 说明 |
|---|---|---|
| `ret5` | 面板日线收盘 `C[t]/C[t-5]-1` | 5 日涨跌 %；不足 6 根 → `null` |
| `industry` | `data/industry.json` 的 `map[code].sw1` | 申万一级；美股 / 找不到 → `null`（显示 —） |
| `amt_yi` | `C[t] × V[t] / 1e8`（收盘 × 成交量） | **估算成交额**（亿元），只给 A 股；没有 V → `null`。列表里写「成交额（估）」 |
| `sw2` | 同 map 的二级行业 | 详情栏用 |

旧的 `code/name/market/price/prev/chg_pct/ret20/date` 不变。**缺数据一律 `null`，不写 0**。

### 4.2 `GET /api/sector_stocks?name=计算机&n=6`（新，今日 app）

- 读 `today/data/stocks_cache.json`（今日全市场快照，`rows[{code(6位),name,pct,price,amount}]`）+ `data/industry.json` 的 `map`，
  按申万一级筛 → 按 `pct` 降序取前 n（默认 6，≤ 12）→ `[{code:'sz301231', code6, name, pct, price, amount_yi}]`。
- 返回 `{ok, name, n, asof, ts, rows:[…]}`；快照缺失 → `{ok:false, reason}`。
- 只读快照，**不抓新数据、不引新数据源**；数据是**今日盘中快照**（页面写明「今日快照 09:5x」），不是收盘价。

---

## 5. 文件清单

| 文件 | 改动 |
|---|---|
| `today/static/atlas-watch.js` | **新增**：共享存储层 + `[data-wadd]` 委托（迁移 / 分组 / 增删移 / 记录 CRUD / 行情缓存 / 备份校验与导入） |
| `today/static/watch.html`、`watch.js` | **新增**：我的关注页 |
| `today/static/app.css` | 追加 `P4 · 我的关注` 段（`.watch-*` `.wg-*` `.wrow` `.wrec-*` `.wtag` `.wadd` `.secx`） |
| `today/static/index.html`、`today/static/app.js` | 顶栏加「我的关注」；引 `atlas-watch.js`；涨跌榜行 `☆`；行业行展开快照 + `☆` |
| `today/static/research.html`、`research.js` | 01 改摘要 → /watch；02 读 v2 记录；04 备份恢复 |
| `today/app.py` | `GET /watch` 路由（带 `?v=` 版本号）；`GET /api/sector_stocks`；`atlas-watch.js` 也带 `?v=` |
| `stock/static/index.html`、`app.js`、`app.css` | 顶栏、引 atlas-watch.js；自选分组侧栏；我的观察 → 记录（标签 / 编辑 / 删除） |
| `stock/app.py` | `api_quotes` 加 `ret5 / industry / sw2 / amt_yi` |
| `compare/static/index.html`、`app.js`、`app.css` | 顶栏、引 atlas-watch.js；结果区「☆ 关注」；扫描 / 片段 `☆`；`.wadd` 样式 |
| `compare/app.py` | `/about` 页内导航加「我的关注」 |
| `tests/test_p4_watch.py` | **新增**（见 §7） |
| `tests/test_v1_upgrade.py` | research 页的 localStorage 键名断言改到 v2 |
| `tests/test_theme.py` | PAGES 加 `watch.html`（也要有主题 boot） |
| `README.md`、`today/README.md` | 我的关注 / 研究记录 / 备份说明、键表、接口表 |
| `docs/p4-watchlist.md` | 本文件 |

**不改**：`today/regime.py`、`vol_regime.py`、`insight.py`、`ssim/*`、`scripts/*`、`glossary.py`、`guide.js`、P1/P2 统计 JSON。

---

## 6. 约束核对（设计时）

| 要求 | 设计 |
|---|---|
| 不做自动买卖建议 / 上涨概率 / 目标价 | 记录里只有用户自己的文字与标签；页面文案「只是你自己的观察，不是系统建议」 |
| 不做未验证的评分排名 | 只有「按当日/5日/20日涨跌」「按名称」排序，不合成分数 |
| 不接实时预警 / 模拟交易 / 持仓盈亏 | 无 |
| 不引新数据源 | 只用现有 panel 日线、`industry.json`、`stock_cache.json` |
| 不改算法与 P1/P2 | 未动 |
| 缺少行情不填 0 | 一律 `null` → 显示「—」；行情过期有日期标记 |
| 行情与记录分开存 | 三个键分开（§2） |
| 用户记录不进 Git | 只在浏览器 localStorage |
| 重启 / 刷新不丢 | localStorage；用 Playwright 验证「刷新后仍在」 |
| 记住上次分组与排序 | `atlas_watch_v2.view` |
| 防止重复添加 | 一只股票只属一个分组；重复添加 → 移到 / 提示「已在」 |

---

## 7. 测试

- 新增 `tests/test_p4_watch.py`（Python，不联网）：
  - `/watch` 路由 200，HTML 有 hero / 分组标签 / 搜索 / 表 / 详情 / 空态 的 id，有 `window.ATLAS_GUIDE`、主题 boot、5 个顶栏入口；
  - 5 个页面的顶栏都有 `/watch` 链接 + 引入 `atlas-watch.js`；
  - `atlas-watch.js` 的结构断言：三个键、迁移源键、`bindAdd` / `syncAdd` / `add` / `remove` / `move` / `addGroup` / `records` / `exportObject` / `importObject`；
  - 今日页：涨跌榜 `data-wadd`、`rankRow` 不再是整行 `<a>`、行业排行有 `[data-secx]` 展开与 `/api/sector_stocks`；
  - 看股页：`watchBtn` 还在（旧断言）、`wtag` 标签 chip、记录编辑 id；
  - 形态对比：`head-actions` 里有 `data-wadd`；
  - `/stock/api/quotes` 返回 `ret5 / industry / amt_yi`（A 股）且美股 `industry=None`；
  - `/api/sector_stocks?name=计算机` 返回若干只、都属该行业、按 pct 降序、n 上限；
  - 备份：`research.html` 有导出 / 导入按钮；`atlas-watch.js` 的 `validateBackup` 逻辑（Python 侧只能断言字符串）。
- 浏览器侧用 Playwright 脚本实测（不入 `tests/`）：分组增删改序、添加/删除/移动股票、搜索、排序、刷新持久、记录增改删撤销、备份导出→清空→导入恢复、四入口 ☆、主题深/浅、390 宽。

---

## 8. 实测与验收（2026-12-31 完成）

### 8.1 自动化测试

- `python tests/run_tests.py` → **113 / 113 PASS**（约 32s）。原 103 项全过（`test_theme.py` 的页面清单加了 `watch.html`；`test_v1_upgrade.py` 的 research 键名断言改到 v2），新增 `tests/test_p4_watch.py` 10 项：
  `/watch` 页面结构与版本化资源 · 5 页顶栏 5 入口 + 引入 `atlas-watch.js` · `atlas-watch.js` 结构（键 / 函数 / 标签 / 备份不含行情）·
  今日页 ☆ 与行业快照 · 看股页改共享存储 · 形态对比 ☆ 关注 · 研究页备份 UI · 报价接口新字段 · `/api/sector_stocks` ·
  **node 跑 `atlas-watch.js` 的存储逻辑**（迁移 / 去重 / 跨组移动 / 排序 / 分组增删改序 / 视图记忆 / 记录 CRUD+恢复 / 备份校验与导入 / 坏数据回退 / 80 只上限）。
- 用 node 22 的 `vm` 沙箱 + mock localStorage 执行 `atlas-watch.js`（无 node 的环境这条自动跳过）。

### 8.2 Playwright 实测（Chrome，脚本不入仓）

| 流程 | 断言 |
|---|---|
| 添加 / 去重 / 分组 | 搜索加入 3 只（代码、中文名、美股）· 重复添加不增且提示「已在重点关注」· 新建分组 · 改名 · 分组 ↑↓ · 删除分组后组内股票并入第一个分组 · 详情下拉改分组 · 移出 + 撤销 |
| 排序 / 记忆 | 组内 ↑↓ · 表头按当日排序（数值降序）· 再点回手动 · 刷新后分组 / 数量 / 改名都还在 |
| 研究记录 | ＋记一条 → 文本 + 2 个标签 · 编辑（预填）→ 改文本 + 加标签 → 显示「修改于」· 删除 → toast「撤销」→ 恢复 · 两条记录新→旧 |
| 备份 / 恢复 | /research 导出（`atlas-backup-*.json`，kind=atlas-backup、3 组、2 条记录、**无 quotes**）→ 删 localStorage → 导入文件 → 确认 → 恢复 2 只 / 2 条 / 3 组 |
| 今日页 | 涨跌榜展开有 ☆（≥10）→ 点一下就「★」+「已加入」toast → 再点移出 · 行业排行点一行 → 今日快照前 6 → ☆ 加成功 · 15s 轮询重绘不再把涨跌榜折叠收起来 |
| 看股页 | 侧栏按分组显示 · 「☆ 加关注」→「★ 已关注」· 写记录 + 选标签 · 编辑记录 |
| 形态对比 | 结果区「★ 关注 / ☆ 关注」切换 · 全市场扫描（专业模式）里点 ☆ 不切股票 · 相似片段卡有 ☆ |

| 检查 | 结果 |
|---|---|
| 1440×950 / 390×844 × 浅 / 深：6 个页面（home / stock / compare / research / watch / about） | 0 console error、`scrollWidth === innerWidth`（无横向溢出） |
| 高度（1440） | home 2382 · stock 2211（+47，记录区）· compare 2477 · research 1322（+278：新增 04 备份）· watch 950（空态）/ 1213（3 只 + 3 条记录）· about 5956 |
| 390 宽 | watch 1153 / 带记录 1409；首版顶栏 5 个入口溢出 3px → `≤760` 收紧 `.topnav` 间距 / 字号后 390 = 390 |
| 主题 | 浅色 / 夜版同一份 DOM；/watch 夜版截图核对 |
| 迁移 | node 测试：`atlas_stock_watch_v1`（2 只）+ `atlas_stock_notes_v1`（1 条）→ 首次 `ensure()` 后 2 只进「重点关注」、1 条记录 `tags:[] / upd:null`，v2 键写回 |

### 8.3 实现时的几个决定（与 §3 文字略有出入的地方）

- 列表里**股票名是指向 `/stock/?code=…` 的链接**（新标签打开「看股」）；点这一行其它位置 → 右侧详情。这样「点击自选股票 → 个股研究页面」是一条真正的一步路径，
  同时保留 master-detail 的摘要 + 研究记录。
- 行业快照里**跳过北交所**（看股面板不含北交所，`sym` 为空；加了也打不开）。
- 今日页 15s 轮询会把 `#breadth` 重建，原来会把展开的「涨跌幅榜」收起来 → 改为记住 `details.fold-ranks[open]` 的状态（不然点 ☆ 时会突然被收起）。
- 行情来自面板日线（收盘口径）；`amt_yi` 是**估算** = 收盘 × 成交量（没有真实成交额字段），列表列头写「成交额（估）」。
  今日页的 `stocks_cache.amount` 是盘中不定时的快照数，不适合当收盘成交额，故不用。
- `/stock/api/quotes` 的 `ret5` 需要 6 根收盘；不足时 `null`；美股 `industry / sw2 / amt_yi` 都是 `null`（显示「—」）。

### 8.4 已知限制

1. localStorage 的容量约 5MB：80 只 × 记录文本（每条 ≤1200 字）足够用；写满时 `lsSet` 会静默失败并在内存里保留本次会话（不会崩，但刷新就没了）。
2. 一个股票只属于一个分组（不是多标签分组）。要「同一只在多个分组」需要改成多对多，这轮没做。
3. 分组删除 = 板块并入第一个分组，没有「把组内股票一起移出关注」的选项。
4. 研究记录没有富文本 / 附件；标签是 6 个固定项（没有自定义标签）。
5. 同一浏览器的多标签页用 `storage` 事件同步（/watch 页、/research 页已监听）；其它页（今日 / 看股 / 形态对比）的 ☆ 状态在切回时刷新，不会实时变。
6. 备份不包含行情缓存（恢复后自动重新拉报价），也不含 `atlas-theme / atlas-pro / atlas_last_stock_v1` 这些界面偏好。
7. 今日页「行业排行」的快照是**今日快照**（`stocks_cache`，09:5x 或收盘后不定的时间）不是复权收盘价；数字与「看股」里的复权口径可能有小数差。
