# P6 · 公司基本面（财务三表 + 主要指标 + 同行比较）

> 2027-01-01。范围：看股 `/stock/` 第 6 个标签 **「基本面」**（公司概况 / 盈利·成长 / 现金流·健康 / 同行比较 / 报告·出处）。
> 数据层 `stock/finance.py`，缓存 `data/finance/`（gitignore）。只摆事实，不评级、不预测。

## 0. 数据源（先测，再用）

| 来源 | 接口 | 实测 |
|---|---|---|
| **东方财富 F10 财务数据**（`datacenter.eastmoney.com/securities/api/data/v1/get`，`source=HSF10`，免 key） | `RPT_F10_FINANCE_MAINFINADATA` 主要指标 · `RPT_F10_FINANCE_GINCOME` 利润表 · `RPT_F10_FINANCE_GCASHFLOW` 现金流量表 · `RPT_F10_FINANCE_GBALANCE` 资产负债表 · `RPT_F10_FN_MAINOP` 主营构成，`filter=(SECUCODE="600519.SH")`，`pageSize=200` | 每只股票 1 页/表（pageSize 200 → 104 条一次回来）；**104 个报告期**（600519：1998 年报 → 2026 三季报；最早 1998-12-31）；每条带 `REPORT_DATE / REPORT_TYPE(一季报·中报·三季报·年报) / NOTICE_DATE(披露日) / UPDATE_DATE / CURRENCY`；`pageSize=3` 时 main 返回 35 页 = 同一批数据（分页正常）。**坑**：`columns=` 里写了不存在的字段（如 SZTSYSR）整页返回 `success:false`（"返回字段不存在"）→ 列字段要事先核过；`RPT_F10_FN_MAINOP` 的 filter 要用 `SECUCODE="600519.SH"` 这种带后缀写法 |
| 巨潮公告（P5 已有 `data/announce/<code>.json`） | — | 把「定期报告公告」和报告期对上：披露日 ±6 天 + 标题（年度报告 / 半年度报告 / 季度报告，剔摘要·审计·英文）→ `ann_id/ann_title/ann_url`。600519：2026 三季报/中报/一季报/2025 年报 … 全部匹配上 |
| 申万一级行业 `data/industry.json` | `map: code → {sw1, sw2}` | 同行比较的行业与样本 |
| 官方接口 | 交易所 / 巨潮无免 key 的结构化三表接口（巨潮"财务数据"需注册 token） | **未用**：结构化财务数据用东方财富 F10（其数据源自定期报告），每条带报告期 + 披露日 + 可回巨潮原文公告链接，可追溯 |

## 1. 覆盖范围

- **只覆盖 A 股（沪深）**；`/api/finance?code=usAAPL` →「基本面目前只覆盖 A 股（沪深）」。
- 每只股票：104 期（≈ 26 年季度序列，视上市年限），主要指标 44 个字段 + 利润表 15 + 现金流量表 8 + 资产负债表 15 + 主营构成（按行业/产品/地区）。
- 页面用：最近 **5 个年报** + 最近 **8 个季度（累计）** + 最近 **8 个单季**。
- 刷新：`updated` 超过 24h 或 `?refresh=1` 才重抓（1.6s 左右，一次 5 个请求）。

## 2. 数据模型 `data/finance/<code>.json`

```
{ v, code, name, updated, source:{em:{ok,at,error}},
  periods: { "2026-09-30": { type:"三季报", name, notice:"2026-10-31", update:"2026-10-31", cur:"CNY",
                             main:{TOTALOPERATEREVE, TOTALOPERATEREVETZ, PARENTNETPROFIT, PARENTNETPROFITTZ,
                                   KCFJCXSYJLR, KCFJCXSYJLRTZ, XSMLL, XSMLL_TB, XSJLL, ROEJQ, ZCFZL, LD, SD,
                                   EPSJB, BPS, MGJYXJJE, JYXJLYYSR, ZZCJLL, …},
                             inc:{…}, cf:{NETCASH_OPERATE, NETCASH_INVEST, NETCASH_FINANCE, CONSTRUCT_LONG_ASSET,…},
                             bal:{TOTAL_ASSETS, TOTAL_LIABILITIES, TOTAL_EQUITY, ACCOUNTS_RECE, INVENTORY,
                                  GOODWILL, SHORT_LOAN, MONETARYFUNDS, CURRENT_ASSET_BALANCE, …},
                             ann_id?, ann_title?, ann_url? } … },
  mainop: [{d, t(1行业 2产品 3地区), name, inc, ratio, gm}] }
```

## 3. 口径（硬规则）

| 规则 | 做法 |
|---|---|
| 报告期 ≠ 披露日 | 每期带 `notice`（NOTICE_DATE）；每张趋势表都有「披露日」列；所有按时间回看的用法以 `notice` 为界 |
| 累计 vs 单季 | 利润表/现金流量表是**年初至今累计**；**单季 = 本期累计 − 上期累计（同财年）**，Q1 即累计；Q4 = 年报 − 三季报；单季同比只与去年同季单季比，环比与上一季单季比；累计值不与单季值比较（页面有明示） |
| 报表口径 | 合并报表（数据源只有合并口径）；币种 CNY；金额 元（显示折 亿/万） |
| 缺失 | 一律 `null` → 页面「—」，不补 0；`_yoy` 在基数为负/缺失时返回 None（不硬算） |
| 追溯调整 | 数据源无明确标记 → 用 `UPDATE_DATE` 与 `NOTICE_DATE` 对比提示「数据更新晚于披露日，可能修订过，请回原文核对」 |
| 非经常性损益 | 不把它当持续利润：给出「扣非净利润」列、扣非同比，并在规则提示里算「归母 − 扣非」的差额占比 |
| 不预测 | 页面无目标价/评级/上涨概率/买卖建议；同行只做分布对照（P25–P75 / 中位 / 本股位置），写明「不是排名」 |

## 4. 五个模块 → 页面的 5 个子标签

1. **概览（公司概况）**：公司/申万行业/口径/覆盖；最新一期 4 格（报告期+披露日 · 营业总收入 · 归母净利润 · ROE/毛利率）；**规则提示**；近 5 年年报趋势；**经营结构·主营构成**（按产品/地区，仅展示数据源实际披露的项；没有就明说没有）。
2. **盈利 · 成长**：年报表（营收/营收同比/归母/净利同比/扣非/扣非同比/毛利率/净利率/ROE）；近 8 季度**累计**表；近 8 **单季**表（单季营收、同比、环比、单季归母、同比、环比）；口径提示。
3. **现金流 · 健康**：年报「经营现金流净额 / 归母净利 / 净现比 / 购建长期资产 / 自由现金流」；偿债与资产质量（资产负债率、流动比率、速动比率、应收账款、存货、商誉、短期借款、货币资金、总资产）—— 最新年报 vs 最新一期两列。
4. **同行比较**：同一**申万一级行业**（行业共 N 家；>30 家时等距抽样 30 家，标「样本 30 / 行业 122」）；7 个指标（营收同比、归母净利同比、毛利率、净利率、ROE、每股经营现金流、资产负债率）的 本股 / 中位 / P25–P75 / 全样本范围 / 「高于 x% 的样本」/ 样本数；样本公司表（按名称排，不按指标排，本股加粗）。首次按行业抓 30 家（并发 6 线程，~2s）并缓存 7 天。
5. **报告 · 出处**：最近 12 期的 报告期 / 类型 / 披露日 / 数据更新日 / **定期报告公告链接**；口径与出处清单。

**异常变化提示（规则，阈值固定，不是结论）**：营收同比 ≤−20% 或 ≥+50%；归母同比 ≤−30% 或 ≥+100%；归母−扣非差额占归母 ≥30%；毛利率同比 ±5pct；经营现金流为负；净现比 <0.5 或 >3；资产负债率 ≥70%；商誉/权益 ≥20%；应收增速比营收快 ≥20pct；单季净利同比 |≥80%|。

## 5. 接口（`stock/app.py`）

| 路径 | 说明 |
|---|---|
| `GET /stock/api/finance?code=sh600519[&refresh=1]` | `{ok, code, name, industry{sw1,sw2}, updated, source, periods_n, first_period, latest, annual[5], quarters[8], single_q[8], cagr_rev, flags[], mainop, periods[12]}` |
| `GET /stock/api/finance/peer?code=sh600519` | `{ok, sw1, sw2, n_total, sample_n, report_date, at, metrics{7}, peers[]}` |

## 6. 文件

| 文件 | 改动 |
|---|---|
| `stock/finance.py` | **新增**：抓取 / 存储 / `payload()`（5 年 + 8 季 + 单季 + flags + mainop）/ `peer_payload()` / 公告匹配 `link_announcements()` |
| `stock/app.py` | `/api/finance`、`/api/finance/peer`；`import finance` |
| `stock/static/index.html` | 第 6 个 tab「基本面」+ `#finCard` 骨架（5 个子标签 pane） |
| `stock/static/app.js` | 基本面模块：`finOnStock / loadFinance / renderFinance / finShowPane / loadPeer / renderPeer`；`loadStock` 成功后 `finOnStock()` |
| `stock/static/app.css` | `.fin-*` 样式（ov4 / subtabs / 表格 / flags / 说明） |
| `tests/test_p6_finance.py` | **新增 11 项**（见 §7） |
| `tests/test_ia_v2.py` | 看股 tab 数 5 → 6（加 `fin`） |
| `docs/p6-fundamental.md` | 本文件 |
| `README.md` | P6 段 + 接口表 + 测试数 |

**未改**：`today/regime.py`、`vol_regime.py`、`insight.py`、`ssim/*`、`scripts/*`、P1/P2 口径；P4 自选/研究记录、P5 公告（只读它的缓存来匹配定期报告公告）。

## 7. 测试

- `python tests/run_tests.py` → **137 / 137 PASS**（P5 时 126 + 新增 `test_p6_finance.py` 11 项）。
  新增：`code_key/_secucode`；单季 = 累计差（含 Q1=累计、Q4=年报−三季报、单季同比/环比、**单季必小于同年累计**）；`_yoy` 负基数返回 None；`_row_from/fcf`；flags 只有阈值无「利好/利空/买入/目标价/上涨概率」字样、负现金流+高负债能触发；`pick_sample/_pct`；**payload 结构（临时 store，不联网）**：5 年报 / 8 季 / 8 单季 / latest 字段 / 披露日 ≠ 报告期末 / cagr / mainop；**peer**（临时 peer 快照，不联网）：sample_n、n_total、me、below_pct；`/api/finance`（临时 store）与 `/api/finance/peer` 400/美股报错；看股页 fin tab 的 id/js/css；全文无「目标价/上涨概率/买入评级/推荐评级」；docs 存在。
- Playwright（真数据，600519）：点「基本面」→ 头部 4 格（2026-09-30 三季报 · 披露 2026-10-31 · 营收 1332.84 亿 +1.8% · 归母 644.67 亿 −0.2% · ROE 24.5% / 毛利率 89.6%）；5 个子标签都能切换渲染；同行比较（食品饮料 122 家 · 样本 30 · 报告期 2025-12-31）7 个指标 + 样本表；报告出处里 2026 三季报/中报/一季报/2025 年报 的公告链接都匹配上；0 console error。
- 浅/深色 × 1440/390：6 页无横向溢出、0 console error（与 P5 同一套回归）。

## 8. 尚未解决 / 限制

1. **只 A 股（沪深）**；美股没有财务数据。
2. 财务数据来自**东方财富 F10**（不是交易所原始 XBRL）：字段与公告原文可能有四舍五入差异；「追溯调整」没有标记，只能看 `UPDATE_DATE`。
3. 主营构成只有最近一期展示；毛利率字段在部分期次（如三季报）数据源为空 → 显示「—」。
4. 同行样本：行业 >30 家等距抽样（不是全量排名）；样本是「最新年报」口径；金融类行业的指标（净利率、经营现金流）与实业不可直接比，页面只做同行业内对照并提示。
5. 单季度 = 累计差是**计算值**，若某期累计被追溯调整，单季会随之变化；未处理「同一报告期多个版本」。
6. 「每股经营现金流」不是「经营现金流净额」的绝对额对比（公司规模不同）。
7. 首次打开某股票基本面约 1–3 秒（抓 5 个接口）；同行比较首次按行业 ~2 秒（30 家并发）然后缓存 7 天。
