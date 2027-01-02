# 前端细节走查与修复记录（2027-01-02）

方法：起真实服务（`python app.py`，8600）+ Playwright 驱动本机 Chrome，逐页截图（桌面/深色/移动端 390px）、抓 console/pageerror/失败请求、探测空态与 NaN/undefined/null 泄漏、实测关键交互（搜索/悬停/图例/气泡/副图切换/CSV/记录/公告/主题）。截图证据见 `web/shots/walk-*.png`。

## 修复清单

### 真 bug（浏览器实测发现）
1. **个股页相似走势 400**（`page-stock.js`）：原来用面板末日 `T-1` 当查询日，但面板末日可能只有个别股票有数据（单只更新造成的孤儿日），其余股票该日是 NaN → `/compare/api/analog|trend` 返回 400「查询区间里有停牌/缺数据」。改为锚定该股**最后一个有效收盘**，并在接口报错时显示友好空态而非静默。实测 sz300979（末日缺数据）修复后 0 错误。
2. **阶段页 `[object Object]`**（`page-regimes.js`）：`MH.panel` 是对象 `{universe,n,start,last}`，原代码直接拼字符串显示成 `[object Object]`。改取 `panel.universe`。
3. **市场温度表盘 `—%` / `0.00%`**（`page-market.js` + `today/market_history.py` + `today/regime.py`）：
   - 快照日==面板末日时 `MH.today.panel/all` 为 None，表盘无值显示 `—%` → 前端回退历史序列最后有效值。
   - 根因：孤儿日（只有 1 只股票有数据的日期行）会算出 0%/100% 的假广度。后端 `_panel_series` 与 `regime._breadth` 加**孤儿日防护**（当日有效股票数 < 正常日 10% 则置 None），market_history schema bump 3→4 使旧缓存失效。修复后表盘显示真实值 25.20%。
4. **术语气泡不弹**（`page-stock.js` + `ui.js`）：个股页 `header()` 动态写入的 `data-gloss` 芯片在 `initGloss()` 之后才出现，从未绑定 → 悬停无气泡。补 `UI.initGloss()`；`initGloss` 加 `_glossBound` 幂等守卫防重复绑定。实测 2 个芯片均绑定、气泡正常弹出。
5. **硬编码假数字**（`page-market.js`）：温度图 note 写死「84.79%」「85.18%」「5,149 只」「5,586 只」「437 只」，与真实数据脱节。全部改为从 `MH.panel.n` / `T.breadth` / 当日快照动态计算。

### 细节打磨
6. **开发阶段标签泄漏到界面**：状态芯片显示「v4 · Step 2C」、侧栏「v4 正式前端 · Step 3」等脚手架文案。改为真实状态——各页 `asofChip`/`railStatus` 显示数据截止日/标的名/行情日（估值截至/行业截至/份额公示/面板截至/快照/本机存储），默认「数据加载中…」由页面脚本接管。
7. **regime 空切片告警**：`np.nanmean` 对全 NaN 行（孤儿日）报 RuntimeWarning，抑制之（下游 nansum 已安全）。

## 验证
- 全量回归 **218/218 通过**。
- 九页走查：**0 console/page error、0 失败请求、0 空态、0 NaN/undefined 泄漏**，移动端无页面级横滚。
- 交互实测全过：搜索 300979/茅台→个股页、副图切换、图例开关（27 个图例项）、悬停 tooltip（归一化读数正确）、术语气泡、CSV 导出（含公式注入防护）、自选写记录/保存、公告 digest、主题切换无刷新重绘。
- 说明：市场页 note 里的「null」是口径说明文字（"缺失日期留 null、不补零"），非数据泄漏；表格在移动端为容器内横向滚动（设计内行为，非页面溢出）。

## 遗留（非 bug，记录备查）
- `page-lab.js` / `ui.js` 的 GLOSS 示例文案含「5,149/5,586」举例数字，属口径解释示例，非实时数据，未改。
- data 页 glossary 33 条全量平铺较长（约 7000px），可考虑后续加锚点目录/折叠，非缺陷。