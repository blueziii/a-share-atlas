# P5 Step 1 复审修正记录

> 2027-01-02 · 分支 `rebuild/v4`（基于 Step 1 的 `f364102`）· **只做 Step 1 修正**，未开始 Step 2，未改前端 / `ssim/` / `main`。
> 对应复审意见 5 条：①KDJ 口径一致 ②代码集合校验加强 ③relative 接口测试 ④测试静默 return → 明确 skip ⑤新增 API 日期/长度/缺失检查。

---

## 1. KDJ 序列与摘要计算不一致 → 统一 `_kdj_full`

**问题**：`_stats()` 的 KDJ 从「最后 60 根 + k=d=50」开始递推，`_indicator_series()` 从第 0 根开始递推 —— 两套算法（结果在绝大多数股票上因 (2/3)^60 收敛而四舍五入相同，但口径不是同一个函数）。

**修复**（`stock/app.py`）：
- 新增 `_kdj_full(closes, HH, LL)`：标准 KDJ(9,3,3)，从序列起点（k=d=50）递推，返回 k/d/j 全序列。
- `_stats()` 改为 `ks, ds, js = _kdj_full(closes, HH, LL)` → 取 `ks[-1] / ds[-1] / js[-1]` 并按 1 位小数输出。
- `_indicator_series()` 改为 `kk, dd, jj = _kdj_full(closes, HH, LL)` → `expand(..., 1)`。
- 同一函数 → 末值必然一致。
- 复核：`sh600519` `stats.kdj = {k:81.7, d:77.5, j:90.1}`；series 末值 81.7 / 77.5 / 90.1（与改前一致）。
- 测试：`test_kdj_series_last_equals_stats` —— 对 `sh600519` / `sz300979` / `sz000001` + 面板前 2 只（沪深）逐只断言「最后一个非 None 的 K/D/J == stats.kdj」（1 位小数精度）。当前 5 只均通过（`checked >= 1` 有断言，不是空跑）。

---

## 2. `today/market_history.py` 股票代码集合校验加强

新增/修改：

| 函数 | 内容 |
|---|---|
| `_code6(v)` | 归一 6 位代码：`600000` / `sh600000` / `SH600000` / `600000.SH` / `1` → `000001`；无法解析 → `""` |
| `dedupe_snapshot_rows(rows)` | 按规范化代码去重（留第一条）→ `(unique_rows, duplicate_count, duplicate_codes, invalid_count)` |
| `stock_code_consistency(rows, panel_codes)` | 新增 `snapshot_rows`、`duplicate_count`、`duplicate_codes`（样例，最多 20）、`invalid_count`；**`complete = only_panel==0 且 duplicate_count==0 且 invalid_count==0`** |
| `_today_snapshot(p)` | 先用 `dedupe_snapshot_rows` 去重 → 上涨家数/中位数/涨跌停只用**去重后**的行（`b_all` 与 `b_panel` 都如此）；`match` 里带 `duplicate_count` 等字段 |

实际（2026-12-31 数据）：`snapshot_rows=5586, snapshot_n=5586, panel_n=5149, matched=5149, only_snapshot=437, only_panel=0, duplicate_count=0, duplicate_codes=[], invalid_count=0, complete=true`。

测试：
- `test_stock_code_consistency_duplicates_formats_and_invalid`：同码三种写法 + 空白 + 大写前缀 + 只快照 + 非法 → `snapshot_n=4, matched=3, only_snapshot=1, duplicate_count=2, duplicate_codes=["600000"], invalid_count=1, complete=False`。
- `test_dedupe_snapshot_rows`：去重后 2 行（含重复的 600000 只留 1）→ `compute_breadth` 的 n=2、up=1、down=1（不是 n=3）。
- `test_today_snapshot_ignores_duplicate_codes`：用临时 `today_cache.json` / `stocks_cache.json` 调 `_today_snapshot()`：3 行含 1 个重复 → `panel.n=2, up_ratio=50.0, all.n=2, match.duplicate_count=1, complete=false`（若不去重会是 66.67 / n=3）。
- `test_stock_code_consistency_pure`（始终执行，不依赖缓存）：only_snapshot / only_panel / complete。
- 缓存签名里加入 `("schema", 2)` → 旧 `market_history.json` 自动失效重建。

---

## 3. `/stock/api/relative` 接口测试（新增 5 个）

先给 `stock/app.py` 加了两个模块级常量方便测试注入：`INDEX_HISTORY_FILE` / `SW_INDUSTRY_FILE`；响应新增 `aligned` / `common_start`。

| 测试 | 场景 | 断言 |
|---|---|---|
| `test_relative_normal_a_share` | 600519 + 12 月正常 | `ok, aligned=true, common_start==dates[0], range.months=12`；4 条序列等长、`dates` 升序唯一；首值全 100.0；`names.hs300=沪深300`、`names.industry=食品饮料` |
| `test_relative_missing_hs300` | 临时把 `INDEX_HISTORY_FILE` 指到不存在的路径 | `ok=true`, `hs300=null`, 仍 `aligned=true`（stock/market/industry 对齐），其余序列等长 |
| `test_relative_missing_industry` | 临时把 `SW_INDUSTRY_FILE` 指到不存在的路径 | `ok=true`, `industry=null`, `names.industry=null`，其余序列等长 |
| `test_relative_no_common_start` | 沪深300 日期完全不重叠（`1900-01-01`） | `ok=true`, `aligned=false`, `common_start=null`, `hs300` 全 null；接口仍 200、不抛错 |
| `test_relative_months_bounds` | `0 / -5 / 999 / abc / 空 / 24` | 分别 → `0 / 0 / 120 / 12 / 12 / 24`；`ok=true` 且序列长度 >=2 |

（无共同起点时的行为：`s0` 扫描到结尾后回退 0，保留缺口为 null；`note` 追加「未对齐」说明。）

---

## 4. 测试静默 return → 明确 skip（不改核心断言）

- `tests/run_tests.py`：新增捕获 `unittest.SkipTest` → 打印 `SKIP ...`，记 `skipped`；有 skip 时汇总为 `通过 N / 跳过 M / 失败 0`（无 skip 时输出与原来一致）。
- `tests/test_p5_data_layer.py`：
  - 新增 `_require_files(...)`、`_require_panel()` → 缓存/面板不存在就 `raise unittest.SkipTest(...)`。
  - 原来的 `if not p.get("ok"): return` 之类的**静默 return 全部删除**：缓存存在时必须 `ok is True` 并跑全部结构断言，否则失败。
  - 纯函数测试（`test_stock_code_consistency_pure`、`…duplicates_formats…`、`test_dedupe_snapshot_rows`、`test_insight_no_weight_inference`）**不依赖任何缓存，始终执行**。
  - 文件从 9 个测试 → **18 个**（新增 9 个：KDJ、relative×5、dedupe、today_snapshot 去重、duplicates、style dates）。完整清单见测试日志。

---

## 5. 新增 API 的日期 / 唯一性 / 长度 / 缺失值检查

- `today/index_history.py`：`refresh()` 写入前断言每只指数：`len(dates)==len(close)`、`len(set(dates))==len(dates)`、严格升序；`quality={dates_unique,dates_ascending,lengths_ok,missing_close}`（实测 `missing_close=0`）。
- `today/sw_industry.py`：`refresh()` 断言 `dates==sorted(set(dates))`、31 个行业 `len(close)==len(pe)==len(pb)==len(dates)`、PE/PB 不允许 ≤0（缺失写 None）；`quality={dates_unique,dates_ascending,lengths_ok,missing_values:{close:0,pe:0,pb:0}}`。
- `today/index_valuation.py`：每个指数断言 `dates==sorted(set(dates))` 且唯一样本。
- `tests`：`test_index_history_structure`（升序唯一、长度、`None` 不补 0、quality）；`test_sw_industry_structure`（升序唯一、长度、PE/PB 不为 0、quality）；`test_index_valuation_structure`（升序唯一/长度/覆盖）；`test_style_pe_has_pb_and_dates_ok`（升序唯一）。
- 缓存重建：`index_history.refresh(force=True)` 12.2s → quality 入缓存；`sw_industry.refresh(force=True)` 30.9s → quality 入缓存；`market_history` schema bump 自动重建（match 新字段）。

---

## 6. 测试结果

| 时点 | 结果 |
|---|---|
| Step 0 基线 | 145 / 145，45s |
| Step 1 首次提交 | 154 / 154，35s（9 个新测试） |
| 本次复审修正后 | **163 / 163 通过，36s**（`test_p5_data_layer.py` 18 个） |

```
python tests/run_tests.py
========================================================
通过 163 / 失败 0，用时 36s
```

完整输出：`docs/rebuild/p5-step1-test.log`（已更新）。
本轮无前端改动 → 无新截图。

## 7. git diff（相对 `f364102`）

```
 docs/rebuild/p5-01-数据层报告.md?（未改；新增本文件）
 docs/rebuild/p5-02-Step1审查修正记录.md  新增
 docs/rebuild/p5-step1-test.log            更新（154 → 163）
 stock/app.py                              KDJ 统一 + relative 常量/aligned
 tests/run_tests.py                        SkipTest 支持
 tests/test_p5_data_layer.py               9 → 18 个（重写）
 today/index_history.py                   quality + 断言
 today/index_valuation.py                 dates 断言
 today/market_history.py                  _code6 / dedupe / consistency 加强 / schema bump
 today/sw_industry.py                     quality + 断言
```

（`git diff --stat`：8 files changed, 433 insertions(+), 90 deletions(-) + 本记录文件。）

**未改**：`ssim/`、前端静态、`compare/`、`app.py`、`main`；未进入 Step 2。

---

## 8. 补充修正（2027-01-02）：`/stock/api/relative` 无共同起点 → 不可比较错误态

**复审发现**：`api_relative()` 找不到共同起点时 `aligned=False`，但随后 `s0=0` 回退，`norm()` 仍分别用每条曲线自己的首个有效值归一化为 100 → 把不同日期当成同一基准，产生误导性的相对走势。

**修复**（`stock/app.py`）：
- `aligned = s0 < len(dates)`；**`aligned` 为 false 时直接返回不可比较错误态**，不再进入 `norm()`。
- 错误态：HTTP 200，`ok:false`、`comparable:false`、`aligned:false`、`common_start:null`、`reason:"no_common_start"`、`error:"找不到共同交易日起点：…无法做相对走势比较。"`，并带 `coverage:{stock,market,hs300,industry}`（哪些序列本来有值）与 `names`；**`dates / stock / market / hs300 / industry` 全为 `null`**（不输出任何归一化曲线）。
- 正常有共同起点时不变：`aligned:true`、`comparable:true`、`common_start`=首个共同交易日，`norm()` 仍以该日收盘价为 100（算法/口径未改）。
- 测试 `test_relative_no_common_start` 改为断言错误态 + 无任何归一化序列（防止「多条各自归一化、首值均为 100」的误导结果）；
  正常共同起点 / 沪深300缺失 / 行业缺失 / months 边界 4 个测试保持原来的断言并继续通过。

**无共同起点时的实际响应示例**（`sh600519` + 12 月，沪深300 日期改为不重叠）：

```json
{
  "ok": false, "comparable": false, "aligned": false, "common_start": null,
  "reason": "no_common_start",
  "error": "找不到共同交易日起点：个股 / 等权全市场 / 沪深300 / 申万行业 没有同一交易日同时有收盘价，无法做相对走势比较。",
  "code": "sh600519", "name": "贵州茅台", "market_kind": "cn",
  "range": {"months": 12, "start": "2025-12-30", "end": "2026-12-30"},
  "coverage": {"stock": true, "market": true, "hs300": false, "industry": true},
  "dates": null, "stock": null, "market": null, "hs300": null, "industry": null,
  "names": {"stock": "贵州茅台", "market": "等权全市场（panel.mkt）", "hs300": null, "industry": "食品饮料"},
  "unit": "起点=100（首个共同交易日收盘价 = 100）",
  "note": "无共同起点：不输出相对走势，也不对各序列分别归一化。"
}
```

**正常响应（对照）**：`ok:true, comparable:true, aligned:true, common_start:"2025-12-30", range:{months:12,start:"2025-12-30",end:"2026-12-30"}, names:{stock:"贵州茅台", market:"等权全市场（panel.mkt）", hs300:"沪深300", industry:"食品饮料"}`，4 条序列等长且首值 100.0。

**测试结果**：`python tests/run_tests.py` → **163 / 163 通过**；`test_p5_data_layer.py` 仍 18 个，其中 `test_relative_no_common_start` 改为新断言。
