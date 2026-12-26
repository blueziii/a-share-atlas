# 形态比对 · A 股历史相似行情与风险参考

选一段走势 → 在 A 股 2019—2026 的历史里找**形态相似**的片段，看它们后来怎么走；
同时只用这只股票**自己的历史**，估它未来能晃多宽、最坏能跌多深。

> **这个工具不预测股价。**
> 严格样本外体检的结果是：判断"涨还是跌"和抛硬币差不多（紫线的逐期误差还不如"不涨不跌"的平线）。
> 所以它**不给目标价、不给上涨概率、不给买卖信号**。
> 唯一站得住的只有「波动有多大 / 最坏能跌多深 / 区间大概多宽」。请当研究参考。

## 快速开始

需要 Python 3.10+ 与三个库：`numpy pandas flask`（测试与标定只需 numpy/pandas）。

```bash
python scripts/fetch_data.py       # 抓全市场日线（前复权）+ 股票清单，约 4 分钟（~5200 只）
python scripts/fetch_industry.py   # 抓申万一级/二级行业分类（新浪），约 40 秒
python scripts/build_panel.py      # 建 日/周/月 面板 + 通道特征，约 10 秒
python scripts/calibrate_band.py   # 标定 13 个档位的 80% 区间 z 表，约 5 秒
python scripts/build_track.py      # 13 档回放汇总（误差追踪），约 1.5 分钟
python ../a-share-today/app.py     # 推荐：单端口两个站点 → http://127.0.0.1:8600/compare/（本页）
                                   #        /home 是「A股·今日」，/szzs/… 会 301 到 /compare/…
python web/app.py                  # 单独跑本页：http://127.0.0.1:8600/（菜单里的 /home 会打不开）
```

自检：

```bash
python tests/run_tests.py          # 36 项回归测试（不联网，含 HTTP 接口冒烟）
python scripts/validate.py         # 样本外体检（紫线 vs 平线 / 区间实际覆盖）
python scripts/experiment_vol.py   # 波动可预测性实验（EWMA σ vs 之后实际 |涨跌|）
python scripts/experiment_weights.py  # 换六维权重能不能提高准确率（29 组权重 + 复验）
python scripts/report_validation.py  # 汇总成 docs/validation.md（约 30 秒）
python scripts/fetch_one.py 300979 # 只核对这一只的最新日线（有新 K 线才写回 + 重建面板）
```

`data/` 约 1.3 GB，不进 git（见 `.gitignore`）。没有数据时先跑 `fetch_data.py`。

## 页面怎么读

```
选股条（吸顶）：搜索框 · 日线/周线/月线 · 「看未来 N 期」下拉框
01 ／ 选一段走势来比：该股全历史 K 线，按住鼠标左右拖动选区间（默认已选好推荐长度）
02 ／ 结果
   报头：名称 / 代码 / 截至 / 区间末价 / 比对长度 / 看未来 N 期
   主图：左边是你选的 K 线；右边是未来：
        ① 现价基准线（水平虚线）—— **80% 区间的轴是它，不是紫线**
        ② 80% 区间（以现价为轴上下张开的喇叭口；末端标 ±%）
        ③ 紫线 = 可能的样子（相似片段未来路径的 medoid）
        ④ 其他可能（淡紫线，3 条）
        鼠标在右侧未来区移动 → 竖向准星 + 标题条读数（第几期 / 紫线 / 80% 区间）
   三个数字：近期波动 · 最坏能跌多深 · 从今天算起的回撤（只用该股自己的历史）
   多周期三卡：短 / 中 / 长 三个回看窗口的涨跌与区间位置（只说明现在处在什么位置）
   同行业：申万一级行业里近 N 期的涨跌排名（强于多少同行）
   回放（折叠）：把时钟拨回 N 期前，那次的「紫线 + 80% 区间」 vs 后来实际，逐期误差 / 命中率
              + 该档位过去 12 次回放的平均（误差追踪，可展开 12 个时点的明细表）
   历史相似片段：历史相似 ≠ 未来重演，只摆「后来真的发生了什么」（卡片带一条之后 H 期的迷你走势线；
              点卡片 → 跳到那只股票当时的窗口）
   右上「导出 CSV」：把当前结果（区间端点 / 三个数字 / 相似片段 / 扫描）存成 CSV
   全市场扫描：截至同一天，全市场还有谁和这段形态像（横截面；点卡片切过去看它）
   右上角「核对最新数据」：只抓当前这只的最新日线；有新 K 线才写回并重建面板
   右上角「更新全市场」：重抓全市场日线 + 重建面板（约 4 分钟，带进度）
   右上「方法与验证」→ /about：把 docs/method.md + docs/validation.md 渲染成一页
   URL 带 ?code=&period=&i0=&i1=&H= 可直接分享/复现当前画面（操作后地址栏自动更新）
   没带参数时，会记住上次看的股票 / 周期 / 档位（localStorage）
```

## 方法一页纸（详见 `docs/method.md`）

| 块 | 口径 |
|---|---|
| **形态相似检索** | 六维加权：价格形态 0.45 / 量能 0.18 / 振幅 0.09 / KDJ 0.09 / MACD 0.09 / 大盘 0.10；每维先归一到 0~1。价格形态低于 **0.70** 的候选不要。同股票重叠窗口贪心去重。 |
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
| **全市场扫描** | 所有股票**截至同一天 i1** 的 L 窗口，和查询窗口比同一套六维分（横截面，不是历史检索），取 top 15。 |

## 实测（数字表见 `docs/validation.md`，`python scripts/report_validation.py` 自动生成）

一句结论（数据一变，重跑 `report_validation.py` 刷新整页）：

- **紫线不比「不涨不跌」的平线准** —— 逐期误差更大、赢的比例常年不到一半；方向命中率 ≈ 抛硬币。
  它只是"可能的样子"，不能当目标价。
- **80% 区间**：标定后 3 折样本外覆盖率 79%~86%（名义 80%）—— 这是**幅度**上的信息（σ·√k），不是方向。
- **波动（幅度）有预测力**：EWMA σ 与之后实际 |涨跌| 的相关 0.16~0.28，σ 最高与最低 20% 的实际幅度差 ×1.3~2.5。
- **换六维权重不能提高准确率**：9 组固定 + 20 组随机权重，3 个周期 29 组全都没能稳定赢过平线；
  相对默认的 1~2pt「改善」是 20 组里挑最好的（多重比较后不显著），换独立样本复验就消失。

## 目录

```
ssim/            核心库
  config.py        路径与常量（权重、档位、λ、STEP_CAP）
  fetch.py         新浪抓取（清单 / 日线 / 前复权因子）
  panel.py         日/周/月面板（numpy 矩阵）+ 等权全市场指数
  features.py      vol / KDJ / MACD 通道序列
  analog.py        形态相似检索（FFT 滑窗相关，~0.5s/次 周线、~2s/次 日线）
  risk.py          EWMA 波动 + 两种回撤分布
  path.py          紫线（medoid）+ 80% 区间（z 标定）
  mtf.py           多周期三卡（短/中/长 回看窗口）
  replay.py        回放：N 期前的紫线/区间 vs 后来实际
  industry.py      同行业相对强弱（申万一级里近 H 期排名）
  update.py        核对单只股票最新日线（有变化才写回 + 重建面板）
scripts/
  fetch_data.py    抓数据 → data/raw/daily.pkl + data/universe.json
  fetch_industry.py 抓申万行业 → data/industry.json
  build_panel.py   建 data/panels/panel_{d,w,m}.npz + feat_*.npz
  calibrate_band.py 标定 data/band_z_<period>_H<H>.json
  build_track.py   误差追踪 → data/track.json
  fetch_one.py     只核对一只股票的最新日线
  validate.py      样本外体检
  experiment_vol.py 波动可预测性实验（EWMA σ vs 之后实际 |涨跌|）
  experiment_weights.py 换权重实验（9 固定 + 20 随机 + 独立样本复验）
  report_validation.py 验收数据 → docs/validation.md
web/
  app.py           Flask 服务（:8600）
  docview.py       极简 Markdown → HTML（/about 用）
  static/          index.html · app.js · app.css（无外部依赖）
tests/             run_tests.py + 36 项测试（含 test_api.py：flask test_client 打各接口）
docs/method.md     方法说明
docs/validation.md 验证报告（自动生成：区间覆盖 / 回放汇总 / 抽样体检）
```

## 接口

| 路径 | 说明 |
|---|---|
| `GET /api/stocks?period=w` | 股票清单 + 数据截至日 |
| `GET /api/overview?period=w&code=sz300979` | 一只股票的全历史 OHLCV + 默认区间长度 / 档位 |
| `GET /api/analog?period=w&code=...&i0=..&i1=..&H=26` | 形态相似检索 + 风险参考 |
| `GET /api/trend?period=w&code=...&i1=..&L=..&H=26` | 80% 区间 + 紫线（含 3 条其他可能） |
| `GET /api/replay?period=w&code=...&i1=..&back=26&H=26&L=52` | 回放：N 期前的紫线/区间 vs 后来实际 |
| `GET /api/track?period=w&H=26` | 该档位过去 12 次回放的平均（误差追踪） |
| `POST /api/update?code=sz300979` | 核对这只股票的最新日线（后台线程，状态看 `/api/update/status`） |
| `POST /api/update_all` | 更新全市场（重抓 5000+ 只 → 重建面板，约 4 分钟；状态同上） |
| `GET /api/health` | 数据/标定自检（最后日期、面板大小、标定与汇总在不在） |

## 不做什么

- 不给目标价、上涨概率、买卖信号。
- 不做行业/基本面/资金/事件类因子（这一版只做价格形态 + 量能 + 大盘）。
- 不做实时行情：数据是日线收盘后口径（`fetch_data.py` 可重跑更新）。
