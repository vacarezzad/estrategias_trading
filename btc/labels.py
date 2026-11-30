"""Targets a comparar. La decisión se toma al cierre de la barra t y se entra a la apertura de t+1.

- dir_1:   ¿cierra la próxima barra arriba? (lo que hace Cripto-Boats; casi ruido)
- up_{h}d: ¿el retorno de cierre t a cierre t+h días es > 0?
- big_{h}d: ¿el retorno a h días supera +k·vol (movimiento "grande")? y su espejo para cortos.
- tb_{sl}_{tp}_{H}: triple barrera desde la apertura t+1, stop y take en múltiplos de ATR(14d) medido en t,
  horizonte H días. long=1 si toca TP antes que SL (si ambos en la misma barra, cuenta SL). short espejo.
Todas devuelven (y_long, y_short, horizonte_en_barras). y_short=None si el target es simétrico (1-p).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit


@njit(cache=True)
def _triple_barrier(o, h, l, a, sl_k, tp_k, H):
    n = len(o)
    yl = np.full(n, np.nan)
    ys = np.full(n, np.nan)
    for t in range(n - 1):
        if np.isnan(a[t]) or t + H >= n:
            continue
        e = o[t + 1]
        sl_l, tp_l = e - sl_k * a[t], e + tp_k * a[t]
        sl_s, tp_s = e + sl_k * a[t], e - tp_k * a[t]
        rl, rs = 0.0, 0.0
        dl, ds = False, False
        for j in range(t + 1, t + 1 + H):
            if not dl:
                if l[j] <= sl_l:
                    rl, dl = 0.0, True
                elif h[j] >= tp_l:
                    rl, dl = 1.0, True
            if not ds:
                if h[j] >= sl_s:
                    rs, ds = 0.0, True
                elif l[j] <= tp_s:
                    rs, ds = 1.0, True
            if dl and ds:
                break
        yl[t] = rl
        ys[t] = rs
    return yl, ys


def make(df: pd.DataFrame, atr_s: pd.Series, bpd: int) -> dict:
    c = df["Close"]
    out = {}
    out["dir_1"] = ((c.shift(-1) > c).astype(float).where(c.shift(-1).notna()), None, 1)
    lr = np.log(c / c.shift(1))
    vol_d = lr.rolling(30 * bpd).std() * np.sqrt(bpd)  # vol diaria
    for hd in [3, 7, 14, 30]:
        H = hd * bpd
        fwd = np.log(c.shift(-H) / c)
        valid = fwd.notna()
        out[f"up_{hd}d"] = ((fwd > 0).astype(float).where(valid), None, H)
        if hd in (7, 14):
            thr = 0.5 * vol_d * np.sqrt(hd)
            out[f"big_{hd}d"] = ((fwd > thr).astype(float).where(valid & thr.notna()),
                                 (fwd < -thr).astype(float).where(valid & thr.notna()), H)
    o, h, l = (df[k].values.astype(float) for k in ["Open", "High", "Low"])
    for sl_k, tp_k, hd in [(1.5, 3.0, 10), (2.0, 4.0, 20), (1.0, 3.0, 10)]:
        H = hd * bpd
        yl, ys = _triple_barrier(o, h, l, atr_s.values.astype(float), sl_k, tp_k, H)
        out[f"tb_{sl_k:g}_{tp_k:g}_{hd}d"] = (pd.Series(yl, df.index), pd.Series(ys, df.index), H + 1)
    return out
