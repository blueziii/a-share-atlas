# prototype/tools — 数据快照生成脚本

三个 build 脚本生成 **原型数据**（`prototype/data/*.json` + `*.js`），另有 validate / smoke 两个校验脚本；都不是生产代码。要求：

- 本机 `http://127.0.0.1:8600` 有 `python app.py` 在跑（today / stock / compare 三个 app 都已挂载）；
- 本机能联网（新浪、申万宏源、乐咕乐股）；
- 在仓库根目录执行。

```bash
python prototype/tools/build_market.py      # → prototype/data/market.json + market.js（约 50~70 s）
python prototype/tools/build_stock.py       # → prototype/data/stock.json  （约 15 s；改完可手动同步 .js）
python prototype/tools/build_valuation.py   # → prototype/data/valuation.json（约 15 s；同上）

# 校验 / 冒烟（不需要 8600 服务；冒烟需要 playwright + 本机 Chrome）
python prototype/tools/validate_proto.py    # 数据断言：日期唯一/升序、8 数组等长、样本、insight、JS 同步、截图
python prototype/tools/smoke_test.py        # Playwright：4 页 × 1440/390 × 0 error / 无横滚 / 关键交互
```

> `build_market.py` 现在会同时写 `market.json` 与 `market.js`（`temp.dates` 1,941 个，8 个数组等长；`temp.today.panel` / `temp.today.all`）。
> stock/valuation 的 `*.js` 仍由 build 生成 json 后手工同步（与 json 同内容）；`validate_proto.py` 会校验 `*.js == *.json`。

## 各脚本做了什么

| 脚本 | 读 | 写 |
|---|---|---|
| `build_market.py` | `/api/today` `/api/share_history` `/api/style_pe`；新浪指数 kline（9 指数×800）；申万一级行业快照+日线（2025–2026）；`panel_d`（温度/波动/涨跌停序列）；`today/data/stocks_cache.json`（算同口径快照） | `market.json` + `market.js`（含断言） |
| `build_stock.py` | `/stock/api/stock?code=sh600519&period=d`、`/api/finance`、`/api/announce`、`/compare/api/analog`、`/compare/api/trend`；`panel_d.mkt`；新浪沪深300 kline；申万 801120 日线；自算 MACD/RSI/KDJ/vol20/回撤 | `stock.json` |
| `build_valuation.py` | 乐咕乐股 `index-basic-pe` / `index-basic-pb`（7 指数，月度） | `valuation.json` |

> 数据日期：快照 2026-12-31；面板 2026-12-30。重新运行后记得重拍截图（`prototype/shots/`）。
> 样本口径：历史温度只用面板 **5,149 只**；今日同口径 = 快照 ∩ 面板 **5,149 只**（84.79%）；全市场快照 **5,586 只**（85.18%）另列，不并入历史/MA20。
