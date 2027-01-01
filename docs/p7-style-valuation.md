# P7 · 市场风格估值：申万四条风格指数的 PE 历史

> 2027-01-01。位置：A股·今日 `/home` 第 08 个板块 **「市场风格估值」**（在「盘面深看」之后、METHOD 之前）。
> 代码：`today/style_pe.py`（数据层）+ `today/app.py → GET /api/style_pe` + `today/static/{index.html,app.js,app.css}`。
> 缓存：`today/data/style_pe.json`（gitignore）。

## 0. 四个指数（先核对：接口里 index_type=风格指数 的 swindexname 实测）

| 代码 | 接口里的名称 | 页面短名 | 说明 |
|---|---|---|---|
| 801811 | 大盘指数 | 大盘 | 观察大市值股票的估值变化 |
| 801812 | 中盘指数 | 中盘 | 观察中等市值股票的估值变化 |
| 801813 | 小盘指数 | 小盘 | 观察小市值股票的估值变化 |
| 801863 | 新股指数 | 新股 | 观察新上市股票群体的估值变化 |

核对方式：`index_type=风格指数` 返回 17 条风格指数，四条都在（另有 801821–801853、801862 等）；同名同码，有效。

## 1. PE 数据源（先调查，再实现）

- **申万宏源研究「指数分析 · 日报表」接口**（免 key；akshare 的 `index_analysis_daily_sw` 同源）：
  `https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/`
  参数 `index_type=风格指数 · type=DAY · swindexcode=<代码> · start_date · end_date · page · page_size=500`。
  返回每条：`swindexcode / swindexname / bargaindate / closeindex / pe / pb / dp / turnoverrate / …`。
  实测：按代码过滤可用；`page_size=500` 翻页正常；**历史 2000-01-04 → 2026-12-31**（801811/812/813 各 6520 个交易日，801863 6375 个）；全量回补 4×14 页 ≈ 31 秒，之后增量。
- **PE 类型**：接口只给一个字段 **`pe`**，页面列名「市盈率(倍)」，没有 `pe_ttm / pe_static` 之分。申万指数分析日报的市盈率按**整体法**（成份股总市值合计 ÷ 成份股归母净利润合计）滚动计算；
  官方页面只有「指标说明」入口、未见字段级文档 → 页面与文案表述为「申万指数分析日报口径（整体法）」，**不硬写 PE-TTM 字样**。
  **四条线取的是同一个字段、同一天、同一来源 → 口径完全一致**；不用指数点位倒推 PE，也不自己平均成份股 PE。
- 不用其它第三方（如把当前 PE × 历史点位推算历史 PE 的做法 —— 明确禁止）。
- 抓取用 `requests`，`verify=False`（swsresearch 的证书链系统不信任，akshare 同样处理）。

## 2. 缓存与更新

`today/data/style_pe.json`：`{v, updated, source{name,url,field,field_label,…}, indices:{code:{code,name,short,desc,rows:[[date,pe],…], last_fetch, error}}, last_error}`。

- **按交易日增量**：`refresh()` 若 8 小时内已更新 → 直接用缓存；否则每条线从「自己最后日期 − 10 天」抓到今天并**按日期合并（新值覆盖旧值 → 近几天若被修订会被更新）**；首次全量（1999-01-01 起）。
- 接口 `GET /api/style_pe`（8h 缓存，`?refresh=1` 强制）；前端只在页面加载时请求一次（不是「打开首页就回源」）。
- 失败：单条线抓取异常写 `indices[code].error` 并保留旧数据；`last_error` 汇总；某条线缺数据不影响其它三条。
- **缺失 = null**（JSON 里 `null`，前端断线、不补 0）；`pe ≤ 0`（亏损）→ 当作缺失（`clean_pe`）；不填充、不前值填充。
- 不用未来：只存日期 ≤ 抓取日的数据；页面所有统计只基于窗口内的历史值；PE 字段本身就是数据源当天的已发布值（不是用后来披露的财报回填）。

## 3. 图表（`today/static/app.js` → `renderStylePe`）

- 一张 **四线折线图**（SVG，viewBox 1280×440）：横轴交易日、纵轴 PE 倍数（**对数刻度** —— 新股指数 PE 可到 300–480 倍，线性刻度会把另外三条压平）。四线同图。
- 时间范围：**近 1 年 / 近 3 年 / 近 5 年（默认）/ 全部历史**（按日历日从最后一天往前推 365/1095/1826 天）。
- 图例：4 个按钮（点一下隐藏 / 显示该线）；卡片也能点（隐藏的线变淡、不参与纵轴缩放）；隐藏后重算纵轴。
- 悬停：`#spHit` 透明层 `pointermove` → 十字线 + 读数条「日期 · 大盘 x · 中盘 x · 小盘 x · 新股 x」（隐藏的线变灰），移动端 `pointerdown` 同样可读。
- 上方 4 张卡片（最新 PE 在图表上方）：**当前 PE**、**所选窗口的历史分位**、区间最高 / 最低、数据日期。
- 四线颜色：`--accent`（大盘）、`--seal`（中盘）、`--gold`（小盘）、`--violet`（新股）—— 全走 token，深浅主题自动变。
- 移动端：`.sp-chart svg { min-width: 620px }` 横向滑动；卡片两列；读数条换行。

## 4. 估值摘要与分位

- 分位 = **所选窗口内「PE 低于当前值」的交易日占比（%）**，每条线只用自己的历史（`style_pe.pctl`；样本 <5 → None）；窗口内最后一个非空值 = 当前 PE。
- 服务端 `stats[range][code] = {latest, date, pctl, high, low, high_date, low_date, n}`；前端用同一份。
- 文案明确：不能只看 PE 绝对值比谁便宜（盈利结构不同）→ 先看各自历史位置；亏损 / 盈利骤降如何影响 PE；**历史估值位置不代表未来涨跌，也不是买卖信号**（面板底部 + `payload.note`）。

## 5. 文件

| 文件 | 改动 |
|---|---|
| `today/style_pe.py` | **新增**：抓取 / 缓存 / 增量合并 / `clean_pe` / `pctl` / `payload()`（dates + series + stats） |
| `today/app.py` | `import style_pe` + `GET /api/style_pe`（`?refresh=1`） |
| `today/static/index.html` | 第 08 板块 `#stylePePanel`（卡片 / 时间范围 / 图例 / 图表 / 6 段说明） |
| `today/static/app.js` | `loadStylePe / renderStylePe / spSlice`（对数轴、四线、悬停十字线、图例、卡片） |
| `today/static/app.css` | `.sp-*` 样式（含 ≤1060 / ≤760 断点，图表横滑） |
| `tests/test_p7_style_pe.py` | **新增 8 项** |

未改其它模块 / 算法 / P1·P2 口径 / P4·P5·P6。

## 6. 测试

- `python tests/run_tests.py` → **145 / 145 PASS**（P6 时 137 + 新增 8 项）：
  四条代码名称；`clean_pe`（≤0 / 空 → None，不补 0）；`_merge` 增量 + 修订识别；`pctl` 定义；payload 对齐（四条同日期数组）、缺口 None 不污染其它线、最新 PE=最后非空、分位只用自己的窗口、窗口样本单调、不泄漏未来；`/api/style_pe`（临时 store 不联网）；页面/JS 结构（范围按钮、图例、十字线、四个 token 色、对数）；docs。
- Playwright（真数据）：/home → 4 卡（大盘 14.34 · 5 年 45.0% · 19.47/11.53 · 2026-12-31 …）、4 条线、切 1y/3y/5y/all、图例隐藏某线（3 条线）、悬停读数「2024-12-18 大盘 14.77 中盘 22.69 小盘 30.49 新股 52.59」、深色 4 线、390 宽无横向溢出、0 console error。
- 真数据：全量 4 条 × 6520/6375 天 = 2000-01-04 → 2026-12-31；2026-12-31 PE：14.34 / 22.63 / 27.08 / 31.41。

## 7. 限制

1. PE 口径只能依据接口字段 `pe`（页面「市盈率(倍)」）与申万指数分析日报的整体法口径描述 —— **官方没有在字段上标注「TTM」**；若官方实际为静态 PE，本页仍是四条线同一口径（不会混用），改口径只需换一个字段来源。
2. 新股指数 PE 极端（2026-08 达 383 倍）、含 1 个 0 值（已当缺失）；分位统计用原始值（含极端值），所以「近 5 年分位」对极端值敏感。
3. 历史只到 2000-01-04（接口没有更早的）；「全部历史」= 2000 年至今。
4. 修订只能识别近 10 天内的（增量窗口）；更早的历史修订不会被发现（除非 `refresh(force=True)` 全量重抓）。
5. 只是估值位置展示，不含盈利预测 / 股息率 / ROE 等其它维度；不构成买卖信号。
