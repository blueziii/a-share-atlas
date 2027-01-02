# -*- coding: utf-8 -*-
"""形态相似检索：在「截至查询日的历史」里找与当前区间形态最像的片段。

全因果口径（不使用查询日之后的数据）：
  · 候选窗口：任意股票、长度 L；窗口末下标 t 满足 L-1 ≤ t ≤ i1 - H。
    —— 窗口本身在查询日之前，且"后来怎么走"（H 期）也已经走完、是历史。
  · 六维打分（每维 0~1，按 config.WEIGHTS 加权）：
      price  收盘价对数路径的 Pearson 相关（形状，不看幅度）
      vol    成交量的对数、相关
      amp    窗口内 |对数收益| 均值的比值  exp(-|ln(amp_c / amp_q)|)
      kdj    KDJ(9,3,3) 的 J 值 相关
      macd   (DIF-DEA)/收盘 相关
      mkt    大盘（等权全市场指数）对数路径 相关
  · 只保留 price ≥ PRICE_GATE 的候选（形态不像的不要）。
  · 去重：同股票、窗口重叠（|t-t'| < L）的只留分最高的一条；
    与查询窗口本身重叠的同股票窗口也排除（那是它自己）。
"""
from __future__ import annotations

import threading

import numpy as np

from . import config
from .panel import Panel, feat_path, load as load_panel, _panel_sig


def _cum(a: np.ndarray) -> np.ndarray:
    """前缀和（前面补一行 0）：P[i] = sum(a[0..i-1])。"""
    P = np.zeros((a.shape[0] + 1, a.shape[1]), dtype=np.float64)
    np.cumsum(a, axis=0, dtype=np.float64, out=P[1:])
    return P


class Searcher:
    """一个周期的检索器（前缀和、频域变换缓存；第一次用的时候建）。"""

    def __init__(self, period: str, market: str = "cn"):
        self.period = period
        self.market = market
        p = load_panel(period, market)
        self.p: Panel = p
        self.T, self.N = p.T, p.N
        f = np.load(feat_path(period, market), allow_pickle=False)
        self.ch = {k: f[k].astype(np.float32) for k in ("vol", "kdj", "macd")}
        with np.errstate(divide="ignore", invalid="ignore"):
            self.logC = np.log(p.C).astype(np.float32)
        self.valid = np.isfinite(p.C)
        self.cum_valid = _cum(self.valid.astype(np.float32)).astype(np.int32)
        self.logmkt = np.log(np.asarray(p.mkt, dtype=np.float64)).astype(np.float64)
        d = np.diff(self.logC, axis=0, prepend=self.logC[:1]).astype(np.float64)
        self.ret = np.where(np.isfinite(d), d, 0.0)

        # 各通道 → 前缀和（corr 要用 Σx、Σx²）
        self.series = {
            "price": np.where(self.valid, self.logC, 0.0).astype(np.float64),
            "ret": self.ret,
            "vol": self.ch["vol"].astype(np.float64),
            "kdj": self.ch["kdj"].astype(np.float64),
            "macd": self.ch["macd"].astype(np.float64),
        }
        self.S1 = {k: _cum(v) for k, v in self.series.items()}
        self.S2 = {k: _cum(v * v) for k, v in self.series.items()}

        # 振幅：|ΔlogC| 的前缀和（第 0 行 = 0）
        # NaN 必须先清掉：cumsum 里一个 NaN 会把这一列后面的前缀和全部污染
        self.absr = np.abs(self.ret)
        self.absr_cum = _cum(self.absr)

        # 大盘 1 列（塞进同样的矩阵公式里）
        self.mkt_series = self.logmkt.reshape(-1, 1)
        self.mkt_S1 = _cum(self.mkt_series)
        self.mkt_S2 = _cum(self.mkt_series * self.mkt_series)

        self._fft_cache: dict[tuple[str, int], np.ndarray] = {}
        self._fft_order: list[tuple[str, int]] = []   # FIFO 限容：不同窗长会产生不同 n
        self._FFT_MAX = 24

    # ---------- 基础件 ----------
    def _sliding_dot(self, name: str, y: np.ndarray, x1d: bool = False) -> np.ndarray:
        """对每个窗口末 t（L-1..T-1）算 Σ_k x[t-L+1+k]·y[k]。y 已 z 标准化。"""
        if x1d:
            x = self.mkt_series
        else:
            x = self.series[name]
        T = self.T
        L = len(y)
        n = 1
        while n < T + L:
            n <<= 1
        key = (name if not x1d else "_mkt", n)
        Xf = self._fft_cache.get(key)
        if Xf is None:
            Xf = np.fft.rfft(x, n=n, axis=0)
            self._fft_cache[key] = Xf
            self._fft_order.append(key)
            while len(self._fft_order) > self._FFT_MAX:
                old = self._fft_order.pop(0)
                self._fft_cache.pop(old, None)
        yf = np.fft.rfft(y[::-1], n=n)
        out = np.fft.irfft(Xf * yf[:, None], n=n, axis=0)[L - 1:T]
        return out

    @staticmethod
    def _z(v: np.ndarray):
        m = float(np.mean(v))
        s = float(np.std(v))
        if not np.isfinite(s) or s < 1e-12:
            return None
        y = ((v - m) / s).astype(np.float64)
        # 返回 y 和 Σy²（= 窗口长度 L）：后面算相关系数分母要用
        return y, float(np.sum(y * y))

    # ---------- 检索 ----------
    def search_dims(self, code: str, i1: int, L: int, H: int,
                    query_src=None, query_i1: int | None = None) -> dict:
        """算六维打分的数组（与权重无关）。

        query_src=None 时就是「本面板内检索」；传 query_src 时是跨市场检索：
        查询形态从 query_src 面板取，候选窗口与之后 H 期仍从 self 面板取。
        """
        p = self.p
        qs = query_src if query_src is not None else self
        qi1 = i1 if query_i1 is None else query_i1
        j0 = qs.p.pos.get(code)
        if j0 is None:
            raise ValueError(f"面板里没有 {code}")
        T, N = self.T, self.N
        # 参数下界：负 H 会让 t_hi=i1-H 越过查询日、cv_fut 负区间求和恰好==H，
        # 击穿全因果掩码（2027-01-02 审计修复）；L 同理必须为正。
        if H is None or H < 1 or H > 1000:
            raise ValueError("H 必须在 1~1000 之间")
        if L is None or L < 2 or L > 2000:
            raise ValueError("L 必须在 2~2000 之间")
        if i1 is None or not (0 <= i1 < T):
            raise ValueError("as_of 越界")
        if qi1 is None or not (0 <= qi1 < qs.T):
            raise ValueError("查询时点越界")
        if qi1 - L + 1 < 0:
            raise ValueError("查询区间太靠前（长度超过可用历史）")
        if i1 - H < L - 1:
            raise ValueError("可用历史不够：查询日之前没有完整的「窗口+H 期」可参考")
        if not np.all(qs.valid[qi1 - L + 1:qi1 + 1, j0]):
            raise ValueError("查询区间里有停牌/缺数据，换一段")

        t_hi = i1 - H               # 候选窗口末的最大下标
        t_lo = L - 1
        nt = t_hi - t_lo + 1

        # ---- 查询向量逐维打分 ----
        dims = {}
        for name in self.series:
            x = qs.series[name][qi1 - L + 1:qi1 + 1, j0]
            z = self._z(x)
            if z is None:
                dims[name] = np.zeros((nt, N), dtype=np.float32)
                continue
            y, ss = z
            sd = self._sliding_dot(name, y)
            S1 = self.S1[name][L:] - self.S1[name][:-L]
            S2 = self.S2[name][L:] - self.S2[name][:-L]
            den = np.sqrt(np.maximum(S2 - S1 * S1 / L, 0.0) * ss)
            with np.errstate(divide="ignore", invalid="ignore"):
                c = np.where(den > 1e-12, sd / np.where(den > 1e-12, den, 1.0), -1.0)
            dims[name] = np.clip(c[:nt], 0.0, 1.0).astype(np.float32)

        # ---- 大盘：本面板（候选市场）在查询日附近的窗口 ----
        mqi1 = qi1 if query_src is None else i1
        xm = self.mkt_series[mqi1 - L + 1:mqi1 + 1, 0]
        zm = self._z(xm)
        if zm is None:
            dims["mkt"] = np.zeros((nt, 1), dtype=np.float32)
        else:
            ym, ssm = zm
            sd = self._sliding_dot("_mkt", ym, x1d=True)
            S1 = self.mkt_S1[L:] - self.mkt_S1[:-L]
            S2 = self.mkt_S2[L:] - self.mkt_S2[:-L]
            den = np.sqrt(np.maximum(S2 - S1 * S1 / L, 0.0) * ssm)
            with np.errstate(divide="ignore", invalid="ignore"):
                c = np.where(den > 1e-12, sd / np.where(den > 1e-12, den, 1.0), -1.0)
            dims["mkt"] = np.clip(c[:nt], 0.0, 1.0).astype(np.float32)

        # ---- 振幅（比值，不是相关）----
        q_abs = qs.absr_cum[qi1 + 1, j0] - qs.absr_cum[qi1 - L + 2, j0]
        amp_q = float(q_abs / max(1, L - 1))
        if amp_q > 0:
            c_abs = self.absr_cum[L:T + 1] - self.absr_cum[1:T - L + 2]   # 窗口末 L-1..T-1
            amp_c = c_abs / max(1, L - 1)
            with np.errstate(divide="ignore", invalid="ignore"):
                s_amp = np.exp(-np.abs(np.log(np.where(amp_c > 0, amp_c / amp_q, 1e-9))))
            dims["amp"] = np.clip(s_amp[:nt], 0.0, 1.0).astype(np.float32)
        else:
            dims["amp"] = np.zeros((nt, N), dtype=np.float32)

        # ---- 掩码：窗口完整、形态过闸、因果上界 ----
        t_idx = np.arange(t_lo, t_hi + 1)
        cv_now = self.cum_valid[t_idx + 1] - self.cum_valid[t_idx + 1 - L]
        ok = cv_now == L
        ok &= (dims["price"] >= config.PRICE_GATE)
        if "ret" in dims:
            ok &= (dims["ret"] >= config.RHYTHM_GATE)
        cv_fut = self.cum_valid[t_idx + 1 + H] - self.cum_valid[t_idx + 1]
        ok &= (cv_fut == H)
        if qs is self:
            overlap = t_idx > (i1 - L)
            ok[overlap, j0] = False
        return {"code": code, "name": qs.p.names[j0], "L": L, "H": H, "i1": i1,
                "i0": qi1 - L + 1, "t_lo": t_lo, "t_hi": t_hi,
                "dims": dims, "ok": ok}

    def _select(self, meta: dict, weights: dict | None = None,
                pool: int = 4000, top: int = 12) -> dict:
        """给定权重：dims 加权 → 掩码 → 排序 → 贪心去重 → 前 top。"""
        dims = meta["dims"]
        ok = meta["ok"]
        L, H, i1, t_lo = meta["L"], meta["H"], meta["i1"], meta["t_lo"]
        code = meta["code"]
        w = config.WEIGHTS if weights is None else weights
        total = np.zeros_like(dims["price"])
        for k in ("price", "vol", "amp", "kdj", "macd", "mkt"):
            wk = float(w.get(k, 0.0))
            if wk:
                total += wk * dims[k]
        n_cand = int(ok.sum())
        if n_cand == 0:
            return {"code": code, "name": meta["name"], "L": L, "H": H, "i1": i1,
                    "i0": i1 - L + 1, "matches": [], "n_cand": 0, "n_kept": 0, "kept": []}
        N = self.N
        flat = np.where(ok, total, -1.0).ravel()
        kk = min(pool, flat.size)
        idx = np.argpartition(-flat, kk - 1)[:kk]
        idx = idx[flat[idx] > -0.5]
        idx = idx[np.argsort(-flat[idx])]

        # ---- 贪心去重（同股票、|t-t'|<L 只留一条）----
        kept = []      # (score, t, j)
        per_stock: dict[int, list[int]] = {}
        for pidx in idx:
            t = t_lo + int(pidx // N)
            j = int(pidx % N)
            s = float(flat[pidx])
            if s < 0:
                break
            prev = per_stock.get(j, [])
            if any(abs(t - q) < L for q in prev):
                continue
            per_stock.setdefault(j, []).append(t)
            kept.append((s, t, j))
            if len(kept) >= max(top, 30):
                break

        rows = []
        for s, t, j in kept[:top]:
            rows.append(self._match_row(t, j, s, dims, t_lo, L, H, i1))
        return {"code": code, "name": meta["name"], "L": L, "H": H, "i1": i1,
                "i0": meta["i0"], "matches": rows, "n_cand": n_cand,
                "n_kept": len(kept), "kept": kept}


    def search(self, code: str, i1: int, L: int, H: int, pool: int = 4000,
               top: int = 12, weights: dict | None = None,
               query_src=None, query_i1: int | None = None):
        return self._select(self.search_dims(code, i1, L, H,
                                             query_src=query_src, query_i1=query_i1),
                            weights=weights, pool=pool, top=top)

    def _match_row(self, t: int, j: int, score: float, dims: dict, t_lo: int,
                   L: int, H: int, i1: int) -> dict:
        p = self.p
        r = t - t_lo
        fwd = self.logC[t + 1:t + 1 + H, j] - self.logC[t, j]     # H 期对数收益路径
        peak = float(np.max(fwd)) if fwd.size else 0.0
        run = np.maximum.accumulate(np.concatenate([[0.0], fwd]))
        mdd = float(np.min(fwd - run[1:])) if fwd.size else 0.0
        return {
            "code": p.codes[j],
            "name": p.names[j],
            "t": int(t),
            "t_start": int(t - L + 1),
            "start": p.dates[t - L + 1],
            "end": p.dates[t],
            "score": round(score, 4),
            "dims": {k: round(float(dims[k][r, j if k != "mkt" else 0]), 3)
                     for k in ("price", "vol", "amp", "kdj", "macd", "mkt")},
            # 注意：fwd 是对数收益，给页面看的是百分比 → 要 expm1（不是直接 ×100）
            "fwd_ret_pct": round(float(np.expm1(fwd[-1])) * 100, 2) if fwd.size else None,
            "fwd_peak_pct": round(float(np.expm1(peak)) * 100, 2),
            "fwd_mdd_pct": round(float(np.expm1(mdd)) * 100, 2),
            # 之后 H 期的相对涨跌路径（%，从 0 起步）——前端画小 sparkline 用
            "fwd_path": [round(float(np.expm1(v)) * 100, 1) for v in fwd],
        }

    # ---------- 全市场横向扫描 ----------
    def scan(self, code: str, i1: int, L: int, top: int = 15,
             query_src=None, query_i1: int | None = None) -> list[dict]:
        """全市场横向扫描：**所有股票截至同一天 i1** 的 L 窗口，和查询窗口比六维分。

        query_src 传入时做跨市场扫描：查询形态来自 query_src，候选是 self 市场
        截至 <= 查询日的最后一个交易日。query_src 为 None 时同市场。
        """
        p = self.p
        qs = query_src if query_src is not None else self
        qi1 = i1 if query_i1 is None else query_i1
        qp = qs.p
        j0 = qp.pos.get(code)
        if j0 is None:
            raise ValueError(f"面板里没有 {code}")
        qa = qi1 - L + 1
        ta = i1 - L + 1
        if L < 2 or L > 2000:
            raise ValueError("L 必须在 2~2000 之间")
        if not (0 <= i1 < self.T) or not (0 <= qi1 < qs.T):
            raise ValueError("as_of 越界")
        if qa < 0 or ta < 0:
            raise ValueError("窗口太靠前")
        qsl = slice(qa, qi1 + 1)
        tsl = slice(ta, i1 + 1)
        ok = self.valid[tsl].all(axis=0).copy()
        if qs is self:
            ok[j0] = False
        N = self.N
        dims = {}
        for name in ("price", "ret", "vol", "kdj", "macd"):
            zq = self._z(qs.series[name][qsl, j0].astype(np.float64))
            if zq is None:
                dims[name] = np.zeros(N, dtype=np.float32)
                continue
            y, _ = zq
            M = self.series[name][tsl].astype(np.float64)
            mu = M.mean(axis=0)
            sd = M.std(axis=0)
            with np.errstate(divide="ignore", invalid="ignore"):
                Z = (M - mu) / np.where(sd > 1e-12, sd, 1.0)
            s = (Z * y[:, None]).mean(axis=0)
            s = np.where(sd > 1e-12, s, 0.0)
            dims[name] = np.clip(s, 0.0, 1.0).astype(np.float32)
        # 振幅：窗口内 |ΔlogC| 均值之比
        q_abs = float(np.abs(np.diff(qs.logC[qsl, j0])).mean())
        M_abs = np.abs(np.diff(self.logC[tsl], axis=0)).mean(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            s_amp = np.exp(-np.abs(np.log(np.where(M_abs > 0, M_abs / max(q_abs, 1e-12), 1e-9))))
        dims["amp"] = np.clip(np.nan_to_num(s_amp, nan=0.0), 0.0, 1.0).astype(np.float32)
        mkt_s = 1.0

        total = (config.WEIGHTS["price"] * dims["price"]
                 + config.WEIGHTS["vol"] * dims["vol"]
                 + config.WEIGHTS["amp"] * dims["amp"]
                 + config.WEIGHTS["kdj"] * dims["kdj"]
                 + config.WEIGHTS["macd"] * dims["macd"]
                 + config.WEIGHTS["mkt"] * mkt_s).astype(np.float32)
        ok &= (dims["price"] >= config.PRICE_GATE)
        if "ret" in dims:
            ok &= (dims["ret"] >= config.RHYTHM_GATE)
        idx = np.where(ok)[0]
        if idx.size == 0:
            return []
        idx = idx[np.argsort(-total[idx])][:top]
        out = []
        for j in idx:
            chg = float(np.expm1(self.logC[i1, j] - self.logC[ta, j])) * 100
            out.append({
                "code": p.codes[j], "name": p.names[j],
                "score": round(float(total[j]), 4),
                "dims": {"price": round(float(dims["price"][j]), 3),
                         "vol": round(float(dims["vol"][j]), 3),
                         "amp": round(float(dims["amp"][j]), 3),
                         "kdj": round(float(dims["kdj"][j]), 3),
                         "macd": round(float(dims["macd"][j]), 3),
                         "mkt": 1.0},
                "chg_pct": round(chg, 1),
                "window": L,
                "end": p.dates[i1],
            })
        return out

_SEARCHER_CACHE: dict[tuple[str, str], tuple[tuple, "Searcher"]] = {}
_SEARCHER_LOCK = threading.Lock()


def searcher(period: str, market: str = "cn") -> Searcher:
    """按面板文件签名缓存：外部进程重建面板后自动重建检索器（不再用旧数据）。"""
    key = (period, market)
    sig = _panel_sig(period, market)
    with _SEARCHER_LOCK:
        hit = _SEARCHER_CACHE.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]
    s = Searcher(period, market)   # 重建在锁外（数百 MB IO），并发重复建由后写覆盖
    with _SEARCHER_LOCK:
        _SEARCHER_CACHE[key] = (sig, s)
    return s


def _searcher_cache_clear() -> None:
    with _SEARCHER_LOCK:
        _SEARCHER_CACHE.clear()


searcher.cache_clear = _searcher_cache_clear  # type: ignore[attr-defined]  # 兼容旧调用方
