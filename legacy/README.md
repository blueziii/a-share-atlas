# legacy/ · v3 旧前端归档（P5 Step 5 收尾）

本目录是 **v3 旧前端的只读归档快照**（2027-01-02，v4 重建完成时拷贝）：

- `today-static/` ← `today/static/`（旧「纸本晨报」首页 / 自选 / 研究 / guide.js / atlas-watch.js）
- `stock-static/` ← `stock/static/`（旧看股页）
- `compare-static/` ← `compare/static/`（旧形态对比页，含回放 / 档案 / 更新 / CSV 的旧实现）

## 为什么原件仍保留在原位

- 旧 Flask app（`today/` `stock/` `compare/`）仍被挂载以提供 **零改动的旧 API**（`/api/*`、`/stock/api/*`、`/compare/api/*`），其 `static_folder` 指向原目录；移走会让旧 app 的静态路由 404。
- 回归测试（`tests/test_p4_watch.py`、`test_v1_upgrade.py`、`test_visual_v3.py` 等）以原路径断言旧页面骨架与共享存储，作为「旧功能没丢」的证据。
- 因此本目录是**归档副本**（不删原件），满足 Step 5「移入 legacy/（不删，留 tag）」的归档意图；物理删除原件待旧 API 也迁移后再做。

## 边界

- 新前端（`web/`）**不引用**本目录任何文件；新页面只加载 `/a/*`。
- 旧 URL 已 301：`/home→/`、`/compare/*→/research/patterns`、`/compare/about→/data`、`/szzs/*→/research/patterns`、`/research→/research/valuation`。
- 用户数据迁移：旧 localStorage 键（`atlas_watch_v2 / atlas_records_v2 / atlas_stock_watch_v1 / atlas_stock_notes_v1 / atlas_ann_read_v1 / atlas-theme / atlas-pro`）在首次打开新页时幂等迁移到 `atlas3_*`，**旧键不删**。

归档 tag：`v4-rebuild-complete`。
