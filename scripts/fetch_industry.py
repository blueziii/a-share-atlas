# -*- coding: utf-8 -*-
"""抓新浪的申万行业分类（sw1 一级 31 个 / sw2 二级 131 个）→ data/industry.json。

数据源：新浪 `Market_Center.getHQNodes`（节点树里找 sw1_ / sw2_）+ `getHQNodeData`（成分）。
用法：python scripts/fetch_industry.py
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config, panel  # noqa: E402
from ssim.fetch import http_get  # noqa: E402


def _members_paged(node: str, count: int) -> list[str]:
    """翻页抓行业成分：每页之间 sleep 0.1s 限速（避免触发新浪限流）。"""
    out: list[str] = []
    pages = count // 100 + 2
    base = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "Market_Center.getHQNodeData?page=%d&num=100&sort=symbol&asc=1"
            "&node=%s&symbol=&_s_r_a=page")
    for pn in range(1, pages + 1):
        if pn > 1:
            time.sleep(0.1)
        txt = http_get(base % (pn, node))
        if not txt or not txt.strip().startswith("["):
            break
        try:
            arr = json.loads(txt)
        except Exception:
            break
        if not arr:
            break
        for r in arr:
            sym = str(r.get("symbol") or "")
            if sym:
                out.append(sym)
        if len(arr) < 100:
            break
    return out

NODES_URL = ("http://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
             "Market_Center.getHQNodes")


def sw_nodes() -> list[tuple]:
    """从新浪行情中心节点树里找 sw1_ / sw2_ 叶子：[(name, node), ...]。"""
    txt = http_get(NODES_URL)
    if not txt:
        return []
    try:
        tree = json.loads(txt)
    except Exception:
        return []
    leaves: list[tuple] = []

    def walk(n):
        if isinstance(n, list):
            if len(n) == 3 and all(isinstance(x, str) for x in n) and len(n[2]) > 3:
                leaves.append((n[0], n[2]))
                return
            for x in n:
                walk(x)

    walk(tree)
    return leaves


def main() -> int:
    t0 = time.time()
    leaves = sw_nodes()
    sw1 = [(nm, nd) for nm, nd in leaves if nd.startswith("sw1_")]
    sw2 = [(nm, nd) for nm, nd in leaves if nd.startswith("sw2_")]
    if not sw1:
        print("申万行业节点抓取失败")
        return 1
    mp: dict[str, dict] = {}
    counts: dict[str, int] = {}
    for level, nodes in (("sw1", sw1), ("sw2", sw2)):
        for nm, nd in nodes:
            codes = _members_paged(nd, 2000)
            counts[f"{level}:{nm}"] = len(codes)
            for c in codes:
                mp.setdefault(c, {})[level] = nm
            time.sleep(0.05)
    out = {"source": "新浪节点树 sw1/sw2（申万一级/二级）",
           "generated_at": time.strftime("%Y-%m-%d %H:%M"),
           "counts": counts, "map": mp}
    fp = config.DATA / "industry.json"
    tmp = str(fp) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(out, ensure_ascii=False))
    os.replace(tmp, fp)
    p = panel.load("d")
    cov = sum(1 for c in p.codes if c in mp)
    print(f"sw1 {len(sw1)} 个 / sw2 {len(sw2)} 个，覆盖 {len(mp)} 只；"
          f"面板覆盖 {cov}/{len(p.codes)}（{cov / len(p.codes) * 100:.0f}%），"
          f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
