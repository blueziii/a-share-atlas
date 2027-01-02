# P5 Step 0 · 分支 / 回滚点 / 基线 / 备份

> 2027-01-02 · 执行 `docs/rebuild/05-后续实施计划.md` 的 Step 0。
> 本轮只做 P5 Step 0 + Step 1，**不做前端地基（Step 2）**；等检查后再继续。

## 1. 分支与回滚点

| 项 | 值 |
|---|---|
| P5 分支 | `rebuild/v4`（从 `frontend-rebuild-review` 的 `8253e08` 切出；含 main `f901730` + P0–P4 交付） |
| 旧版回滚 tag | `v3-paper` → `f901730fb4b3404322843698908b6743f95afb6e`（= `main`，P7 之后、P5 之前） |
| main | **未动**：`f901730fb4b3404322843698908b6743f95afb6e` |
| 回滚方式 | `git checkout v3-paper` 或 `git reset --hard v3-paper`（本地）；远端 main 不变 |

```bash
git tag -a v3-paper f901730 -m "v3 纸本晨报 · P5 重建前的旧版回滚点（main f901730）"
git checkout -b rebuild/v4
```

## 2. 环境与测试基线（Step 0 开始时，改代码之前）

| 项 | 值 |
|---|---|
| Python | 3.14.3 |
| numpy / pandas / flask / requests | 2.3.5 / 3.1.2 / 3.1.3 / 2.32.5 |
| 测试命令 | `python tests/run_tests.py` |
| 基线结果 | **145 / 145 通过，45 s**（完整输出见 `p5-step0-test-baseline.log`） |
| 数据日期 | 今日快照 `asof = 2026-12-31`；日线面板 `panel = 2026-12-30` |
| 快照 / 面板 | 快照 5,586 只（含北交所 361）；面板 5,149 只（沪深） |
| 服务 | 8600 可在需要时 `python app.py` 启动（Step 0 时未启动） |

## 3. 数据备份（gitignored，不入库）

- 完整：`today/data/_p5_step0_backup/full/`（26 个文件，3.69 MB；复制整个 `today/data` 的文件）
- 关键文件另存一份并记录 SHA-256：

| 文件 | 字节 | SHA-256 |
|---|---|---|
| `today_cache.json` | 27,401 | `EAA2B8EFC1DEC0AAFDD907AC1FAE56F96F3E14652AC7A14CC33347305C4CDC50` |
| `stocks_cache.json` | 532,907 | `C3784E201DFF90D9273620158991B7B3161994592BC3A2746FE703B5BB87AAEA` |
| `style_pe.json` | 595,682 | `48B468B7DBCBE49243E9544B190FBF657DC551FE8CBC2CF28E2732FF6F7F1B7C` |
| `share_hist.csv` | 658,680 | `3A610F443B9403D56381ABB180818F1069F12DBCA3D663E7F292EA2140303065` |
| `index_hist.csv` | 25,421 | `A634F294B0786DF1112EC7709B212E9D2F37051E63FBCF26F6F9E09B050D8F0E` |
| `core_close_hist.csv` | 242,081 | `32A6369A1F544FE99F0F6839C9AF00FC7EC02CE1816557C19C401B9609B6BE23` |
| `sw1_map.json` | 328,553 | `40FE6576C3B278056A64CD35E74CA4E7A4D422ED366B590952AB859C4B3ABB9D` |

- 大文件（`data/panels/*.npz`、`data/raw/*.pkl`，共约 1.3 GB）不复制，只记录尺寸：`panel_d.npz` 210,125,766 字节等；这些文件只读、不参与写入，且 `git tag v3-paper` 可回滚代码。
- 回滚：备份还原 `today/data` 即可；不用动 git。

## 4. Step 0 产物

- tag `v3-paper`
- 分支 `rebuild/v4`
- 本文 `docs/rebuild/p5-00-step0-基线记录.md`
- `docs/rebuild/p5-step0-test-baseline.log`（145/145）
- `today/data/_p5_step0_backup/`（ignored）
