# P2 可靠性审计：历史时点 / 时间口径 / 数据缺失

> 2026-12-30。范围：A股·今日的 市场广度 / 波动环境（P2）/ 行业轮动（P2）/ ETF 份额；含 P1/P2 研究脚本与统计 JSON 的一致性。
> 原则：先查后改；只修「真实、可复现」的问题；不为了提交而改；不改 `today/regime.py` 的指标定义（只修 bug 的窗口对齐），
> 不改 `ssim/`、`stock/`、`compare/` 核心逻辑，不删 P1/P2 报告。

## 0. 结论

- 查出并修复 **4 个真实问题**（3 个点值/口径类 + 1 个文案边界类），全部带复现与回归测试：
  1. **`vol20_percentile` 历史分位窗口多切了 20 天**（历史日期会看到未来；最新日窗口也短了 20 天）→ 修；
  2. **`leader_duration` 与 P1/P2 的 `i_leader_dur` 不是一个口径**（抽样 80 日：领头行业 91% 一致、持续天数 84% 一致、7 天为 0）→ P2 卡改用研究口径，并写回 API 字段；
  3. **没有快照时 `_breadth` 把 up_ratio 当 0.0**（会显示「收缩中」）→ 改为用面板重建，缺数据就 None + state「—」；
  4. insight 在 **股票/指数快照 partial** 时仍会出完整解读 → 现在直接拒绝；另修了「资金流入/流出」措辞。
- 另有 2 个**已记录但未改**的口径差异（ddof；快照 5,584 只 vs 面板 5,149 只）与 2 个**未解决风险**（盘中 asof 与 panel_date 可能错位；poll 在 latest stale+error 时可能长时间循环），见 §5。
- 没发现问题的：数据源抓取的完整性校验（partial 不落正常缓存）、ETF 份额公布日口径、P1/P2 统计 JSON 与研究脚本的一致（除下列已修）、T+1 入场口径。

---

## 1. 检查了什么

| 模块 / 文件 | 查什么 |
|---|---|
| `today/market.py` `fetch_stock_list` / `compute_breadth` | 快照完整性（expected vs actual / 缺页 / 重复）、部分失败是否写缓存、广度定义 |
| `today/etf_flow.py` `load_day` / `has_day` / `build_panel` | T 日份额盘后公布、上一份完整日、partial 不落缓存、净申购金额公式 |
| `today/regime.py` `_breadth` / `_volatility` / `_industry` / `_etf` / `build` | 全部历史窗口的索引对齐、缺失默认值、asof 与 panel_date |
| `today/insight.py` | 数据不足 / 数据质量守卫、事实来自 payload、无预测用词 |
| `today/vol_regime.py` + `docs/vol-regime-stats.json` | 五档阈值分位是否只用当时数据、统计 JSON 与 P1/P2 研究口径是否一致 |
| `scripts/validate_regime.py` / `scripts/validate_vol_regime.py` | P1/P2 特征是否只有 ≤T 的数据；`v_vol_pct` 窗口；`i_leader_dur` 定义；T+1 入场滞后 |
| `docs/regime-validation.md` / `docs/regime-p2.md` | 研究限制是否完整保留在解释中；数字是否与 JSON 一致 |
| `today/static/app.js` / `index.html` / `app.css`、`glossary.py` | 前端显示值 vs API；文案边界（涨跌预测/资金流入/买卖信号）；专业模式；移动端 |
| `tests/test_regime.py`、`test_regime_validation.py`、`test_p2_vol_rotation.py`、`test_theme.py`、`test_api.py`、`test_stock.py` | 回归范围与断言是否覆盖 |

**复现脚本**：`python scripts/audit_p2.py`（只读，不改数据）→ 输出四段：
`A. vol20 分位（旧/新/研究）`、`B. leader_duration（regime vs 研究）`、`C. 历史时点重建（regime.build(date) vs P1 特征）`、
`D. 数据缺失/partial` 结果。

---

## 2. 真实问题与修复

### P2-A1 波动分位窗口对齐（look-ahead，已修）

**位置**：`today/regime.py::_volatility`。
`w20[i]` 的口径是「截至第 i+20 日」的 20 日波动；当前值 `v20 = w20[t-20]`，但原代码：

```python
hist = w20[max(0, t - 1250 + 1):t + 1]   # ← 只切到 t，不是 t-20
```

**复现**（`scripts/audit_p2.py` 的 A 段）

| 日期 | 旧 `vol20_percentile` | 正确（= `validate_regime.v_vol_pct`） |
|---|---|---|
| 2022-06-30 | 43.6 | 42.8 |
| 2024-02-05 | 98.4 | 99.9 |
| 2025-01-02 | 78.9 | 80.5 |
| 2026-12-30 | 78.0 | 78.4 |

**影响**：
- `asof` 在历史日期时，`w20[t]` 是「第 t+20 日」的波动 → **分位（及由分位来的 state）看到了未来最多 20 天**；
- 最新日（t = 最后一天）虽然无未来数据，但窗口只有 1,230 个而非 1,250 个 → 78.0 vs 78.4；
- 影响面：`today/regime.volatility.vol20_percentile` / `state`；P2 `vol_env` 的分位与五档（本次 78.0↔78.4 仍在「较高」档，因此今天卡片等级未变，但历史重建和边界日会变）；
- 研究侧 `validate_regime.v_vol_pct` 的写法是**对的**（`v20[t-1249:t+1]`，v20 已对齐到 t）——P1/P2 统计不受影响。

**修复**：

```python
end = t - 20
hist = w20[max(0, end - 1250 + 1):end + 1]
```

**验证**：修复后 51 个抽样日期 `regime._volatility(p,t).vol20_percentile == round(validate_regime.v_vol_pct[t],1)` 全部相等；
截断面板（`mkt[:t+1]`）与全量结果相同（无未来）；窗口恰好 1,250 个（`test_p2_audit.py` 3 项）。
**口径是否改变**：`vol20_percentile` 的「分位」定义不变；只是把越界的窗口对齐回「截至 T 的过去 1,250 个 w20」，属于 bug 修复（数值 78.0→78.4）。

### P2-A2 `leader_duration` 与 P1/P2 研究口径不一致（已修）

**位置**：`today/regime.py::_industry`（未改） vs `scripts/validate_regime.py::i_leader_dur`（P1/P2 统计所用）。

**复现**（`scripts/audit_p2.py` 的 B 段；抽样 80 个交易日）：

- `regime.build(dt)['industry']['leader']` 与研究的 leader：**73/80 相同**；
- `leader_duration` 与 `i_leader_dur`：**67/80 相同**，且 **7/80 天为 0**；
- 例：`2026-12-30`：regime 说「银行，领涨 1 天」；研究 `i_leader_dur` = **3 天** → P2 卡片阶段从「1–2 天 新领涨」错成研究上的「3–5 天 领涨中段」。
- 根因：`_industry` 的 leader 用**个股 20 日平均涨幅**（`ret_k`）， duration 循环又用**日等权收益 20 日滚动和**去比；P1/P2 的 `i_leader_dur` 用**等权复利 IR20** 的 argmax 连续天数。三者不同（`ret20` vs rolling sum vs IR20）。

**影响**：P2「行业轮动观察」卡片引用了**未经验证的定义**（旧 duration），但展示的统计（IC 0.165、阶段均值 0.998→1.177）来自 `i_leader_dur` → 口径错位；
03 行业结构卡的「领涨持续 N 天」同样显示旧值。`industry.state` 也会因 `duration>=5` 判定受影响。

**修复**（按约束不动 `_industry` 算法）：
- `today/vol_regime.py::_leader_lookup()`：用与 `validate_regime` 完全相同的公式（申万一级 31 行业、日等权均值 → 20 日复利 IR20 → argmax → 连续在位天数）一次性算出，按日期缓存；
- `rotation_obs()` 优先用这个「研究口径」的 `leader` / `duration` / `leader_ret20`，并标 `leader_source="research_ir20"`（只有在日期不在 lookup 里时才回退到 regime 原字段）；
- `today/app.py::_sync_rotation`：把 `rotation_obs` 的 leader / duration 写回 `regime.industry.leader` / `leader_duration`（`leader_source` 也写上）→ **API、03 卡、P2 卡三者一致**；`renderRegime` 的显示也优先用 `rotation_obs`。
- **未改**：`_industry` 的 ret20 / top / top3 / state 等字段（除 leader、leader_duration 被同步）—— `today/regime.py` 的算法行没动。
- **验证**：`2026-12-30` → 银行 / 3 天 / 阶段 3–5 天；`2022-07-04` → 11 天；`leader_lookup` 与 `F['i_leader_dur']` 抽样逐日相等（`test_p2_audit`）。

**口径是否改变**：`i_leader_dur` 以研究定义为准；产品里的 `leader_duration` 从旧（算术）口径改为研究口径 —— 是**修正**，不是新口径。这也意味着 03 卡上「领涨持续 N 天」的数值可能从 1 变 3。

### P2-A3 没有快照时 `_breadth` 把缺失当 0（已修）

**位置**：`today/regime.py::_breadth`。

**复现**（`scripts/audit_p2.py` 的 C 段）：

```python
regime.build("2024-02-05")["breadth"]
# 旧: {"up_ratio": 0.0, "n": 0, "state": "收缩中", "median_pct": null}
```

`up = int(b.get("up") or 0); n = 0; up_ratio = (up/n if n else 0.0)` → 0.0；`state` 判 `up_ratio <= 40` → **「收缩中」**。
研究侧的 2024-02-05 `b_up_ratio` 是 **7.5%**（面板），并不是 0。**缺失被默认值伪装成了极端状态**。

**影响**：任何不带实时快照的 `regime.build(date)`（历史时点重建、快照抓取失败）→ 广度显示 0.0 与「收缩中」；并可能带进 insight/卡片。
线上实时路径（有 `breadth` dict、n>0）不受影响。

**修复**：
- `n <= 0` 时用 T 日面板 `C[t-1] → C[t]` 重建 `n/up/down/flat/median`（`source="panel"`）；面板也算不出 → `up_ratio=None, state="—", source="missing"`，state 判定加 `if up_ratio is None` 分支；
- 返回里新增 `source`（`snapshot` / `panel` / `missing`）；实时 snapshot 路径逻辑不变。
- 验证：`regime.build("2024-02-05")['breadth']` → up_ratio 7.5（= 研究 `b_up_ratio` 7.5），source panel；fake 全 NaN 面板 → None/—/missing。

**口径是否改变**：实时数据路径不变；只有「无快照」时从 0.0 变成面板重建或 None。属正确性修复。

### P2-A4 insight 在 partial 快照时仍生成完整解读（已修）

- 旧：`insight.build` 只看 `n >= 500` 与中位数/指数存在 → 如果股票快照是 partial（比如 3000/5584），仍会生成完整的「普跌日…」解读。
- 修复：`data_quality.modules.indexes / stocks` 的 status 不是 `normal`/`delayed`（即 `partial`/`failed`/`anomalous`）→ `ok=false`，
  `reason="…数据状态「部分缺失」，快照不完整，今天不生成解读。"`；`etch` delayed 不拦（今天是「ETF delayed、其余 normal」）。
- 验证：`test_insight_refuses_partial_snapshot`。

### P2-A5 ETF 措辞越界（已改文案）

- `insight.py`：「资金面上估算是净流入/净流出」→「按份额法估算为净申购/净赎回（只描述份额变化，不等于市场资金流入/流出）」；
- `app.js`：ETF 卡的「最大流入/最大流出」→「净申购最大/净赎回最大」；
- `glossary.py`：`etf_net` / `etf_streak` 的「能说明」补上「不等于市场资金流入，也不是看涨信号」。
- 只改文案，不改数值。

### P2-A6 移动端顶栏被挤压（已改样式）

- 发现：390px 宽下，顶栏 `brandmark + 4 个导航 + 专业模式 + 主题 + 复制摘要 + 刷新` 挤成一团（导航文字竖排）。
- 修复：`≤760px` 时 `.topbar-in` 允许换行，`.topnav` 排到第二行（`order:3; flex:1 1 100%; overflow-x:auto`）、链接 `white-space:nowrap`；
  `≤420px` 缩小右侧按钮间距/字号。Playwright 390×844（深/浅）复测：`scrollWidth == innerWidth == 390`、无 console error、P2 卡片可见。
- 只改 `today/static/app.css` 的响应式断点，不影响桌面（1440 实测未变）。

---

## 3. 检查了但没有问题的（留档）

| 检查点 | 结论 |
|---|---|
| `v_vol_pct` / `exp` 分位是否只用当日及以前 | `validate_regime` 的 `v_vol_pct` 及其 `exp`（expanding rank）都只用 ≤t；51 日抽样与修复后 regime 相等 |
| 目标 T+1 入场 | `validate_regime` 的 ret/mdd/fvol 全部从 `t+1` 收盘起算（`ret5[t]==mkt[t+6]/mkt[t+1]` 有测试）；P2 统计引用同一 `fvol` |
| P2 五档的阈值 | 边界 20/40/60/80 是固定分位，不是全样本拟合阈值；五档分位本身严格用「当时可得的历史」；`vol_regime` 只用 `vol20_percentile` 与 JSON |
| 统计 JSON ↔ P1/P2 报告 | `docs/vol-regime-stats.json` 由 `scripts/validate_vol_regime.py` 重跑生成，数字与 `docs/regime-p2.md` 一致
| 研究限制是否保留 | 卡片 `caveat` 保留了「2023/2024 为负、测试期不单调、扩展窗口 2023 起才单调、对收益/回撤不单调」；`cannot` 写「不说明涨跌方向/最大回撤/买卖信号」；`rotation_obs.cannot` 写「不推荐下一个领涨行业」 |
| `market.fetch_stock_list` 完整性 | 先取 total → 页面数 = ceil(total/100)；有缺页/总数不等 → partial/complete=false、不写正常快照缓存（有测试） |
| ETF 份额公布日 | `etf_flow` 只读已完整缓存日；`recent_days` 找不到今天就用上一完整日；`data_status` 延迟会标 `delayed`；不把未公布当今天 |
| `etf_flow.load_day` partial | SSE 或 SZSE 缺一 → `complete=False`、不写 csv（有测试） |
| 缓存过期 | `api_today` 只在 `_ts` 超 TTL 时 kick 后台刷新，返回带 `stale`；前端在 `stale/building` 时等待再拉（不会把旧值当最终）；没有把旧数据改日期 |
| 历史数据修订 | `share_hist.csv` / `index_hist.csv` 是回补文件；`load_share_payload` 以 mtime+size 当缓存键，文件改了就重读；`build_share_history` 只追加不重写旧值（没有单独的修订标记，见 §5） |
| 前端显示值 vs API | `vol_env` 的 20日波动/分位、五档条、`n`、`basis_text` 与 JSON 完全同源；`rotation_obs` 与 `i_leader_dur` 同源；`details.gi` 文案来自 `glossary.py` |
| 深/浅主题、移动端 | 上轮已验证；本轮修后 Playwright 重跑（见 §4） |
| 未经验证的预测 / 概率 | 全页 grep：无「上涨概率/胜率/目标价」；没有买卖信号 |

---

## 4. 测试

新增 `tests/test_p2_audit.py`（10 项）：
- A：`vol20_percentile` 与 `validate_regime.v_vol_pct` 抽样相等；截断面板无未来；窗口长度 1,250；
- B：无快照时 `_breadth` 走面板重建且等于 P1 `b_up_ratio/b_up20`；全 NaN → None/—/missing；快照优先；
- C：`rotation_obs` 等于研究 `i_leader_dur`（3 个历史日期）；lookup 缺失回落；`_leader_lookup` 全序列与 `i_leader_dur` 抽样一致；
- D：partial 快照 → insight 不生成；ETF delayed 不影响。

全量：`python tests/run_tests.py` → **89 / 89 PASS**（共 89；原 79 + 新增 10）。
Playwright（`/home` 深/浅两套 + 1440/390 宽）：控制台 0 error、`#p2Panel` 正常、移动端无横向溢出。
`python scripts/audit_p2.py` 可复现 §2 的每个数字。

---

## 5. 尚未解决的风险 / 未改的口径差异

1. **`asof` 与 `panel_date` 可能错位（未改，已记录）**：`regime.build(asof)` 在 asof 不在 panel 里时取 `t = searchsorted-1`（上一交易日），
   但仍会接收 asof 当日的 `breadth` 快照 → 当日 breadth 与 上一日 panel 的 vol/industry 混用。当前缓存 asof==panel_date（均为 2026-12-30）没有触发；
   代码也没有告警。建议：`asof != panel_date` 时强制只用 panel 重算或标 `mixed=True`。（`panel_date` 字段已在 payload 里可查。）
2. **`vol20` 的 ddof 差异（未改）**：`today/regime.py::_rolling_vol` 用 `np.nanstd` 默认 **ddof=0**（27.42%）；
   P1/P2 `validate_regime._rolling_vol` 用 pandas `.std(ddof=1)`（28.13%）。只差常数倍（√(19/20)=0.975），**分位/五档不受影响**（同窗口内单调变换）。
   未改是因为「不为了口径一致性去改动既有指标」；文案里「20 日年化波动」与「研究里五档均值（ddof1）」有 2.6% 的级别差，阅读时留意。
3. **快照 5,584 只 vs 面板 5,149 只**：`breadth.up_ratio`（实时快照）与 P2 `basis`（面板）不是同一股票池（24.4% vs 25.2% on 2026-12-30）。
   两处各有说明（`regime-note` 写了「约 5,149 只」、`breadthHint` 写「全市场 5,584 只」），但同页同时出现可能让细心用户疑惑。属口径差异，不改。
4. **轮询在 stale+error 上的循环**：`poll()` 只要 `j.ok && (j.building || j.stale)` 就 `continue`；如果后台 build 一直报错且仍有旧缓存，
   会一直循环、不显示错误（只显示旧数据）。未改（防御性改进即可：最多重试 N 次后展示 `j.error`）。
5. **历史数据修订不可区分**：ETF 份额历史是回补 CSV，没有「修订版本 / 数据源变更」标记；如果交易所重发旧日数据，无法与真实变化区分。
   本轮没有改数据格式（怕破坏已有脚本）；建议后续给 `share_hist` 加 `as_of` 快照列。
6. **盘中 / 盘前**：快照 asof_time ≤ 15:00 时会把盘中值当「当日」收盘，P1 已经有「盘中」标记；本轮未改。
7. **`i_leader_dur` 的 `leader` 只在 `has` 之后（t≥20）算**；2019 年初没有值（早期样本）。
8. **`industry.state` 仍是用原 `_industry` 的 duration 计算**（`duration>=5` 判「集中」）；本次只把输出的 leader/duration 对齐研究，state 未重算 —— 可能边界日期（原 duration≥5 而研究<5）state 仍偏「集中」。属未改的残余。

---

## 6. 本次新增 / 修改

新增：`tests/test_p2_audit.py`、`scripts/audit_p2.py`、`docs/p2-audit.md`
修改：`today/regime.py`（仅 `_volatility` 窗口 + `_breadth` fallback）、`today/vol_regime.py`（`_leader_lookup` / rotation_obs 研究口径）、
`today/app.py`（`_sync_rotation` + api_today 旧缓存分支同步）、`today/insight.py`（数据质量守卫 + ETF 措辞）、
`today/static/app.js`（renderRegime 用研究口径 leader/duration + ETF 措辞）、`glossary.py`（ETF 措辞）、
`docs/regime-p2.md`（78%→78.4 等）、`README.md` / `today/README.md`（审计入口 + 测试数）。

**未改**：`ssim/`、`stock/`、`compare/`、`today/market.py`、`today/etf_flow.py`、`scripts/validate_*.py`、P1/P2 统计 JSON 的数字。
