"""Refinamiento del modelo BTC diario (lo que ganó en run_btc.py: triple barrera + árboles, SL/TP por ATR).

Preguntas:
 A. ¿Es suerte de la semilla? ExtraTrees con 5 semillas, promediadas (y cada una por separado).
 B. ¿Depende de la fase del halving (solo 3 ciclos)? Mismo modelo sin features de halving / sin todo el bloque ciclo.
 C. Consenso: promedio de edges de 3 targets triple barrera x {ET, RF, LGBM}.
 D. Tamaño de posición: fijo 1x/2x, por riesgo (pérdida en el SL = 2-4% del capital, tope 2x o 3x) y vol-target.
 E. Filtro de régimen: largos solo sobre la MA200, cortos solo debajo.
Elección SOLO con validación 2018-2021; se reporta test 2022-2026 (ya visto una vez en run_btc.py: tenerlo en cuenta).
Salida: results_btc/refine_*.csv
"""
from __future__ import annotations

import itertools
import os
import time

import numpy as np
import pandas as pd

import run_btc as R
from btc import features, labels, models

OUT = R.OUT
TB = ["tb_1.5_3_10d", "tb_1_3_10d", "tb_2_4_20d"]


def prep():
    df = R.load_ohlc("btc_1d")
    macro, fund = R.load_macro()
    X = features.build(df, 1, macro)
    X["funding_7d"] = X["funding_7d"].fillna(R.DEFAULT_FUNDING_8H * 3 * 365)
    X["funding_30d"] = X["funding_30d"].fillna(R.DEFAULT_FUNDING_8H * 3 * 365)
    groups = {k: list(v) for k, v in features.GROUPS.items()}
    st = X[["ret_365d", "pi_cycle", "dist_ma_pri"]].dropna().index[0]
    df, X = df[df.index >= st], X[X.index >= st]
    a = features.atr(df, 14)
    return df, X, groups, a, R.funding_per_bar(df.index, fund, 1), labels.make(df, a, 1)


def edges(pl, ps, yl, ys, H):
    el = pl - yl.expanding().mean().shift(H)
    es = ps - ys.expanding().mean().shift(H)
    return el, es


def sig_from_edges(el, es, th, shorts, regime=None):
    s = pd.Series(0.0, index=el.index)
    s[(el > th) & (el >= es)] = 1.0
    if shorts:
        s[(es > th) & (es > el)] = -1.0
    if regime is not None:
        s[(s > 0) & (regime < 0)] = 0.0
        s[(s < 0) & (regime > 0)] = 0.0
    s[el.isna() | es.isna()] = 0.0
    return s


def sizing(df, a, mode, sl):
    c = df["Close"]
    if mode.startswith("fijo"):
        return float(mode[4:])
    if mode.startswith("riesgo"):  # riesgo3_cap2: pérdida en SL = 3% del capital, tope 2x
        r, cap = mode[6:].split("_cap")
        lev = (float(r) / 100) / (sl * a / c)
        return lev.clip(upper=float(cap))
    if mode.startswith("vol"):  # vol60_cap2: volatilidad objetivo 60% anual
        v, cap = mode[3:].split("_cap")
        rv = np.log(c / c.shift(1)).rolling(30).std() * np.sqrt(365)
        return (float(v) / 100 / rv).clip(upper=float(cap))
    raise ValueError(mode)


SIZES = ["fijo1", "fijo2", "riesgo2_cap2", "riesgo3_cap2", "riesgo3_cap3", "riesgo4_cap3", "vol60_cap2", "vol80_cap3"]
RULES = list(itertools.product([1.5, 2.5], ["tp2R", "tp3R", "trail3"], [False, True], [0.0, 0.05, 0.10], [False, True]))


def evaluate(df, a, fb, name, el, es, regime, rows, sizes=SIZES):
    for (sl, ex, shorts, th, flat), filt in itertools.product(RULES, [False, True]):
        sig = sig_from_edges(el, es, th, shorts, regime if filt else None)
        for sz in sizes:
            lev = sizing(df, a, sz, sl)
            g = dict(sl=sl, exit=ex, lev=lev, shorts=shorts, th=th, exit_flat=flat)
            for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
                m, eq, tr = R.backtest_period(df, sig, a, fb, g, 1, s0, s1)
                rows.append(dict(senal=name, sl=sl, exit=ex, shorts=shorts, th=th, exit_flat=flat, regimen=filt,
                                 tamaño=sz, periodo=per, **m))


def main():
    t0 = time.time()
    df, X, groups, a, fb, T = prep()
    P = pd.read_csv(f"{OUT}/1d_preds.csv", index_col=0, parse_dates=True).reindex(df.index)
    c = df["Close"]
    regime = np.sign(c - c.rolling(200).mean())
    sources = {}

    # A. semillas de ExtraTrees en el target ganador
    tn = "tb_1.5_3_10d"
    yl, ys, H = T[tn]
    seeds_l, seeds_s = [], []
    for sd in range(5):
        pl = models.walk_forward(X, yl, "et", purge=H, oos_start=R.OOS_START, step_days=182, bpd=1, seed=sd)
        ps = models.walk_forward(X, ys, "et", purge=H, oos_start=R.OOS_START, step_days=182, bpd=1, seed=sd)
        seeds_l.append(pl)
        seeds_s.append(ps)
        sources[f"ET_semilla{sd}"] = edges(pl, ps, yl, ys, H)
        print(f"semilla {sd} ({time.time()-t0:.0f}s)", flush=True)
    sources["ET_5semillas"] = edges(pd.concat(seeds_l, axis=1).mean(axis=1), pd.concat(seeds_s, axis=1).mean(axis=1),
                                    yl, ys, H)

    # B. sin halving / sin ciclo
    for lab, drop in [("ET_sin_halving", [c_ for c_ in X if c_.startswith("halv_")]), ("ET_sin_ciclo", groups["ciclo"])]:
        Xd = X.drop(columns=drop)
        pl = models.walk_forward(Xd, yl, "et", purge=H, oos_start=R.OOS_START, step_days=182, bpd=1)
        ps = models.walk_forward(Xd, ys, "et", purge=H, oos_start=R.OOS_START, step_days=182, bpd=1)
        sources[lab] = edges(pl, ps, yl, ys, H)
        print(lab, f"({time.time()-t0:.0f}s)", flush=True)

    # C. consenso de targets x modelos (predicciones ya calculadas)
    els, ess = [], []
    for t_ in TB:
        yl_, ys_, H_ = T[t_]
        for m_ in ["et", "rf", "lgbm"]:
            e1, e2 = edges(P[f"{t_}|{m_}|L"], P[f"{t_}|{m_}|S"], yl_, ys_, H_)
            els.append(e1)
            ess.append(e2)
    sources["consenso_3tb_x_3modelos"] = (pd.concat(els, axis=1).mean(axis=1, skipna=False),
                                         pd.concat(ess, axis=1).mean(axis=1, skipna=False))

    rows = []
    for name, (el, es) in sources.items():
        sz = SIZES if name in ("ET_semilla0", "ET_5semillas", "consenso_3tb_x_3modelos", "ET_sin_halving") else ["fijo1"]
        evaluate(df, a, fb, name, el, es, regime, rows, sizes=sz)
        print(name, f"backtests ({time.time()-t0:.0f}s)", flush=True)
    res = pd.DataFrame(rows)
    res["lev"] = res["tamaño"]
    res.to_csv(f"{OUT}/refine_grid.csv", index=False)
    pd.DataFrame({f"{k}|{s}": v for k, (el, es) in sources.items() for s, v in [("L", el), ("S", es)]}).to_csv(
        f"{OUT}/refine_edges.csv")
    print(f"listo {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
