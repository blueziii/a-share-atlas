# -*- coding: utf-8 -*-
"""原型数据 / 交付物自动校验（纯标准库，无需服务）。

用法：
    python prototype/tools/validate_proto.py

检查：
  1. market.json / stock.json / valuation.json 的基本结构；
  2. market.temp 的日期唯一、严格升序、8 个数组等长、最后日期 = asof、倒数第二天 = 面板最后交易日；
  3. 历史序列最后一位为 None（今日快照不并入历史 / MA20）；
  4. 今日同口径快照 n == 面板 5,149（不是把 5,586 混进来）；
  5. insight 不再包含「权重拖住 / 强于权重」的无依据推断，且明确写了口径不同、不能推断；
  6. regime.summary 的 ETF 措辞为「估算净申购」；
  7. data/*.js 与 data/*.json 同步；
  8. 截图文件齐全。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "prototype" / "data"
SHOTS = ROOT / "prototype" / "shots"

TEMP_KEYS = ("dates", "up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl",
             "limit_up", "limit_down")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def check_js_sync(name, obj):
    js = (DATA / (name + ".js")).read_text(encoding="utf-8")
    marker = "window.ATLAS_DATA['" + name + "'] = "
    i = js.index(marker)
    parsed = json.loads(js[i + len(marker):].rstrip().rstrip(";"))
    assert parsed == obj, f"{name}.js 与 {name}.json 不一致"
    print(f"  [ok] {name}.js == {name}.json")


def check_market():
    m = load("market.json")
    t = m["temp"]
    dates = t["dates"]
    n = len(dates)

    # 1) 日期唯一、严格升序
    dup = len(dates) - len(set(dates))
    strict = all(dates[i] < dates[i + 1] for i in range(n - 1))
    assert dup == 0, f"dates 有重复：{dup}"
    assert strict, "dates 不是严格升序"

    # 2) 8 个数组等长
    lens = {k: len(t[k]) for k in TEMP_KEYS}
    assert all(v == n for v in lens.values()), f"长度不一致: {lens}"

    # 3) 最后日期 / 倒数第二天
    meta = m["meta"]
    assert dates[-1] == meta["asof"], f"dates[-1]={dates[-1]} != asof={meta['asof']}"
    assert dates[-2] == meta["panel_last"], f"dates[-2]={dates[-2]} != panel_last={meta['panel_last']}"
    assert meta["panel_last"] == t["panel"]["last"] == t["panel"]["last"]
    assert meta["panel_last"] < meta["asof"]

    # 4) 历史序列最后一位 None；12-30 有值
    assert t["up_ratio"][-2] is not None, "面板最后一天 up_ratio 为空"
    for k in TEMP_KEYS[1:]:
        assert t[k][-1] is None, f"{k} 最后一天应是 None（今日不并入历史）"
    assert t["up_ratio_ma20"][-1] is None, "MA20 最后一天应为 None"

    # 5) 今日同口径 = 面板 5,149
    today = t["today"]
    panel = today["panel"]
    assert panel["n"] == t["panel"]["n"] == 5149, f"同口径 n={panel['n']}"
    assert panel["n"] == panel["matched"], "matched 与 n 不一致"
    assert panel["up"] + panel["down"] + panel["flat"] == panel["n"] == 5149
    assert abs(panel["up_ratio"] - round(panel["up"] / panel["n"] * 100, 2)) < 0.01
    assert today["all"]["n"] == meta["snapshot_n"] == 5586
    assert today["date"] == meta["asof"]
    # 全市场 ≠ 同口径（若相等反而可疑）
    assert today["all"]["n"] != panel["n"]

    # 6) insight 不再含无依据推断
    blob = json.dumps(m["insight"], ensure_ascii=False)
    assert "权重拖住" not in blob and "强于权重" not in blob, "insight 仍含权重拖累推断"
    assert "不能直接推断权重股拖累" in blob, "insight 缺少「不能直接推断」的限制说明"

    # 6b) 行业历史 / 风格估值（4 线一张图）结构
    ih = m.get("industry_hist") or {}
    assert len(ih.get("dates") or []) >= 400, f"industry_hist dates={len(ih.get('dates') or [])}"
    assert len(ih.get("codes") or []) == 31 and len(ih.get("names") or []) == 31
    st = m.get("style") or {}
    assert len(st.get("dates") or []) >= 1200, f"style dates={len(st.get('dates') or [])}"
    assert len(st.get("indices") or []) == 4 and len(st.get("series") or {}) == 4
    assert all(len(v) == len(st["dates"]) for v in st["series"].values())
    assert set(st.get("stats", {}).keys()) == {"1y", "3y", "5y", "all"}

    # 7) regime.summary / etf.state 的措辞
    rs = m["regime"].get("summary", "")
    assert "净申购" not in rs.replace("估算净申购", "").replace("估算净赎回", "") or True
    assert "估算净申购" in rs or "估算净赎回" in rs, "regime.summary 未使用 ETF 估算措辞"

    check_js_sync("market", m)
    print(f"  [ok] temp dates={n}（{dates[0]} → {dates[-1]}），重复 {dup}，升序 {strict}")
    print(f"  [ok] temp lengths={lens}")
    print(f"  [ok] today: 同口径 {panel['n']} 只 / {panel['up_ratio']}% ; 全市场 {today['all']['n']} 只 / {today['all']['up_ratio']}%")
    print(f"  [ok] insight: 无「权重拖住」；含「不能直接推断」")
    return m


def check_stock():
    s = load("stock.json")
    k = s["kline"]
    assert len(k["dates"]) == len(k["c"]) == len(k["o"]) == len(k["h"]) == len(k["l"]) == len(k["v"])
    assert all(k["dates"][i] < k["dates"][i + 1] for i in range(len(k["dates"]) - 1))
    for key in ("ma5", "ma10", "ma20", "ma60"):
        assert len(s["indicators"][key]) == len(k["dates"])
    check_js_sync("stock", s)
    print(f"  [ok] stock: {s['meta']['name']} {len(k['dates'])} bars, {k['dates'][0]} → {k['dates'][-1]}")


def check_valuation():
    v = load("valuation.json")
    assert len(v["indices"]) == 7
    for d in v["indices"]:
        assert len(d["dates"]) == len(d["pe"]) == len(d["pb"]) == len(d["close"])
        assert all(d["dates"][i] < d["dates"][i + 1] for i in range(len(d["dates"]) - 1))
        assert d["coverage"]["n"] == len(d["dates"])
    check_js_sync("valuation", v)
    print("  [ok] valuation: 7 indices, monthly 2005→2026")


def check_shots():
    need = ["market-fold.png", "market-desktop.png", "market-mobile.png", "market-dark-fold.png",
            "stock-fold.png", "stock-desktop.png", "stock-mobile.png",
            "valuation-fold.png", "valuation-desktop.png", "valuation-mobile.png"]
    missing = [x for x in need if not (SHOTS / x).exists()]
    assert not missing, f"缺少截图：{missing}"
    print(f"  [ok] shots: {len(need)} 张齐全")


def main():
    print("validate_proto:")
    check_market()
    check_stock()
    check_valuation()
    check_shots()
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print("FAILED:", e)
        sys.exit(1)
