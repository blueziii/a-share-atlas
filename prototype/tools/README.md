# prototype/tools — 数据快照生成脚本

这三个脚本只用于 **原型数据**（`prototype/data/*.json`），不是生产代码。要求：

- 本机 `http://127.0.0.1:8600` 有 `python app.py` 在跑（today / stock / compare 三个 app 都已挂载）；
- 本机能联网（新浪、申万宏源、乐咕乐股）；
- 在仓库根目录执行。

```bash
python prototype/tools/build_market.py      # → prototype/data/market.json   （约 60~70 s）
python prototype/tools/build_stock.py       # → prototype/data/stock.json    （约 15 s）
python prototype/tools/build_valuation.py   # → prototype/data/valuation.json（约 15 s）
```

之后再重新生成 window 包装（file:// 用）：

```python
import json, pathlib
for n in ["market", "stock", "valuation"]:
    obj = json.load(open(f"prototype/data/{n}.json", encoding="utf-8"))
    pathlib.Path(f"prototype/data/{n}.js").write_text(
        "window.ATLAS_DATA = window.ATLAS_DATA || {};\n"
        f"window.ATLAS_DATA['{n}'] = " + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
```

## 各脚本做了什么

| 脚本 | 读 | 写 |
|---|---|---|
| `build_market.py` | `/api/today` `/api/share_history` `/api/style_pe`；新浪指数 kline（9 指数×800）；申万一级行业快照+日线（2025–2026）；`panel_d`（温度/波动/涨跌停序列） | `market.json` |
| `build_stock.py` | `/stock/api/stock?code=sh600519&period=d`、`/api/finance`、`/api/announce`、`/compare/api/analog`、`/compare/api/trend`；`panel_d.mkt`；新浪沪深300 kline；申万 801120 日线；自算 MACD/RSI/KDJ/vol20/回撤 | `stock.json` |
| `build_valuation.py` | 乐咕乐股 `index-basic-pe` / `index-basic-pb`（7 指数，月度） | `valuation.json` |

> 数据日期：快照 2026-12-31；面板 2026-12-30。重新运行后记得重拍截图（`prototype/shots/`）。
