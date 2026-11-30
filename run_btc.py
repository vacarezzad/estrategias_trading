"""Modelo ML para BTC (diario y 4h): compara targets y modelos con walk-forward y backtestea con SL/TP,
trailing, long/short y apalancamiento 1-3x.

Protocolo anti-sobreajuste
- Predicciones 100% fuera de muestra (walk-forward expansivo con purga) desde 2018-01-01.
- VALIDACIÓN = 2018-01-01 a 2021-12-31: ahí se elige target, modelo, umbral y reglas de salida.
- TEST = 2022-01-01 en adelante: no se toca para elegir; se reporta la config elegida y la mediana de la grilla.

Uso: python run_btc.py [1d|4h ...]   (salida en results_btc/)
"""
from __future__ import annotations

import itertools
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from btc import engine, features, labels, models

D = os.environ.get("BTC_DATA", "data/btc")
OUT = os.environ.get("BTC_OUT", "results_btc")
OOS_START, VAL_END, TEST_START = "2018-01-01", "2021-12-31", "2022-01-01"
COST = 0.001  # 0,055% taker + ~0,045% slippage por lado (perpetuo BTC en exchange grande)
DEFAULT_FUNDING_8H = 0.0001  # 0,01% cada 8h cuando no hay dato
MODELS = os.environ.get("BTC_MODELS", "logit,rf,et,lgbm,lstm").split(",")


def load_ohlc(name):
    df = pd.read_csv(f"{D}/{name}.csv", index_col=0, parse_dates=True).sort_index()
    df = df[~df.index.duplicated()]
    return df[(df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]


def _opt(path, col="Close"):
    p = f"{D}/{path}"
    if not os.path.exists(p):
        return None
    s = pd.read_csv(p, index_col=0, parse_dates=True)
    return s[col] if col in s else s


def load_macro():
    vix = _opt("yf_VIX.csv")
    if vix is None and os.path.exists("data/prices/_VIX.csv"):
        vix = pd.read_csv("data/prices/_VIX.csv", index_col=0, parse_dates=True)["Close"]
    rates = _opt("rates.csv", col=None)
    if rates is None:  # FRED no respondió: tasa 3 meses (^IRX) como proxy de fed funds y 10 años (^TNX)
        irx, tnx = _opt("yf_IRX.csv"), _opt("yf_TNX.csv")
        if irx is not None and tnx is not None:
            rates = pd.concat({"DFF": irx, "DGS10": tnx}, axis=1)
    dxy = _opt("yf_DX_Y_NYB.csv")
    fund = _opt("funding_deribit.csv", col="funding_1h")
    return features.macro_frame(vix, rates, dxy, fund), fund


def funding_per_bar(idx, fund, bpd):
    hourly = pd.Series(DEFAULT_FUNDING_8H / 8, index=idx)
    if fund is not None:
        f = fund.resample("D").mean().reindex(idx.normalize()).values
        hourly = pd.Series(np.where(np.isnan(f), DEFAULT_FUNDING_8H / 8, f), index=idx)
    return hourly * 24 / bpd


def signals(pl, ps, base_l, base_s, th, shorts):
    el = pl - base_l
    if ps is None:
        es = -el
    else:
        es = ps - base_s
    s = pd.Series(0.0, index=pl.index)
    s[(el > th) & (el >= es)] = 1.0
    if shorts:
        s[(es > th) & (es > el)] = -1.0
    s[pl.isna()] = 0.0
    return s


EXITS = {
    "tp2R": dict(tp_mult=2.0, trail=0.0, be=0.0),
    "tp3R": dict(tp_mult=3.0, trail=0.0, be=0.0),
    "trail3": dict(tp_mult=0.0, trail=3.0, be=1.0),
}


def grid():
    for sl, ex, lev, shorts, th, flat in itertools.product([1.5, 2.5], EXITS, [1, 2, 3], [False, True],
                                                            [0.0, 0.05, 0.10], [False, True]):
        yield dict(sl=sl, exit=ex, lev=lev, shorts=shorts, th=th, exit_flat=flat)


def backtest_period(df, sig, atr_d, fbar, g, bpd, start, end):
    sl = (df.index >= start) & (df.index <= end)
    if sl.sum() < 60:
        return {}, None, None
    e = EXITS[g["exit"]]
    eq, pos, tr = engine.run(df[sl], sig[sl], atr_d[sl], fbar[sl], sl=g["sl"], tp=g["sl"] * e["tp_mult"],
                             trail=e["trail"], be=e["be"], lev=g["lev"], cost=COST,
                             max_days=120 if e["trail"] else 60, bpd=bpd, exit_on_flat=g["exit_flat"])
    return engine.metrics(eq, pos, tr, bpd), eq, tr


def bench_bh(df, start, end, bpd, lev=1.0):
    c = df["Close"][(df.index >= start) & (df.index <= end)]
    if len(c) < 60:
        return {}, None
    eq = c / c.iloc[0] * (1 - COST)
    m = engine.metrics(eq, pd.Series(1, eq.index), pd.DataFrame(), bpd)
    return m, eq


def run_tf(tf):
    bpd = 1 if tf == "1d" else 6
    t0 = time.time()
    df = load_ohlc(f"btc_{tf}")
    macro, fund = load_macro()
    X = features.build(df, bpd, macro)
    if "funding_7d" in X:
        X["funding_7d"] = X["funding_7d"].fillna(DEFAULT_FUNDING_8H * 3 * 365)
        X["funding_30d"] = X["funding_30d"].fillna(DEFAULT_FUNDING_8H * 3 * 365)
    groups = {k: list(v) for k, v in features.GROUPS.items()}
    # arranque: cuando las features largas (365d) están disponibles
    start = X[["ret_365d", "pi_cycle", "dist_ma_pri"]].dropna().index[0]
    df, X = df[df.index >= start], X[X.index >= start]
    atr_d = features.atr(df, 14 * bpd) * np.sqrt(bpd)
    fbar = funding_per_bar(df.index, fund, bpd)
    T = labels.make(df, atr_d, bpd)
    print(f"[{tf}] {len(df)} barras {df.index[0].date()} a {df.index[-1].date()}, {X.shape[1]} features, "
          f"{len(T)} targets", flush=True)

    os.makedirs(OUT, exist_ok=True)
    step = 182 if tf == "1d" else 365
    preds = {}
    auc_rows = []
    for tname, (yl, ys, H) in T.items():
        for m in MODELS:
            if m == "lstm" and tf == "4h" and not tname.startswith(("tb_", "up_7d", "big_7d")):
                continue
            st = 365 if m == "lstm" else step
            seq = 30 if tf == "1d" else 60
            pl = models.walk_forward(X, yl, m, purge=H, oos_start=OOS_START, step_days=st, bpd=bpd, seq=seq)
            ps = (models.walk_forward(X, ys, m, purge=H, oos_start=OOS_START, step_days=st, bpd=bpd, seq=seq)
                  if ys is not None else None)
            preds[(tname, m)] = (pl, ps)
            for per, a, b in [("val", OOS_START, VAL_END), ("test", TEST_START, "2100")]:
                mk = (pl.index >= a) & (pl.index <= b) & pl.notna() & yl.notna()
                auc = roc_auc_score(yl[mk], pl[mk]) if mk.sum() > 50 and yl[mk].nunique() > 1 else np.nan
                auc_s = np.nan
                if ys is not None:
                    mks = (ps.index >= a) & (ps.index <= b) & ps.notna() & ys.notna()
                    auc_s = roc_auc_score(ys[mks], ps[mks]) if mks.sum() > 50 and ys[mks].nunique() > 1 else np.nan
                auc_rows.append(dict(tf=tf, target=tname, modelo=m, periodo=per, auc_long=auc, auc_short=auc_s,
                                     base_long=float(yl[mk].mean()) if mk.any() else np.nan))
            print(f"  {tname:16s} {m:5s} AUC val {auc_rows[-2]['auc_long']:.3f} test {auc_rows[-1]['auc_long']:.3f}"
                  f"  ({time.time()-t0:.0f}s)", flush=True)
        # ensamble de árboles + lstm (promedio simple de probas disponibles)
        mem = [m for m in ["rf", "et", "lgbm", "lstm"] if (tname, m) in preds]
        if len(mem) >= 2:
            pl = pd.concat([preds[(tname, m)][0] for m in mem], axis=1).mean(axis=1, skipna=False)
            ps = (pd.concat([preds[(tname, m)][1] for m in mem], axis=1).mean(axis=1, skipna=False)
                  if ys is not None else None)
            preds[(tname, "ens")] = (pl, ps)
            for per, a, b in [("val", OOS_START, VAL_END), ("test", TEST_START, "2100")]:
                mk = (pl.index >= a) & (pl.index <= b) & pl.notna() & yl.notna()
                auc_rows.append(dict(tf=tf, target=tname, modelo="ens", periodo=per,
                                     auc_long=roc_auc_score(yl[mk], pl[mk]) if mk.sum() > 50 else np.nan,
                                     auc_short=np.nan, base_long=float(yl[mk].mean())))
    pd.DataFrame(auc_rows).to_csv(f"{OUT}/{tf}_auc.csv", index=False)
    pd.DataFrame({f"{t}|{m}|{side}": s for (t, m), (pl, ps) in preds.items()
                  for side, s in [("L", pl), ("S", ps)] if s is not None}).to_csv(f"{OUT}/{tf}_preds.csv")

    # ---------------- backtests
    rows = []
    for (tname, m), (pl, ps) in preds.items():
        yl, ys, H = T[tname]
        base_l = yl.expanding().mean().shift(H)
        base_s = ys.expanding().mean().shift(H) if ys is not None else None
        for g in grid():
            sig = signals(pl, ps, base_l, base_s, g["th"], g["shorts"])
            for per, a, b in [("val", OOS_START, VAL_END), ("test", TEST_START, "2100")]:
                met, _, _ = backtest_period(df, sig, atr_d, fbar, g, bpd, a, b)
                rows.append(dict(tf=tf, target=tname, modelo=m, periodo=per, **g, **met))
    # baselines: tendencia pura con el mismo motor
    c = df["Close"]
    ma20, ma50, ma200 = (c.rolling(d * bpd).mean() for d in (20, 50, 200))
    trend = pd.Series(np.where((c > ma200) & (ma20 > ma50), 1.0, np.where((c < ma200) & (ma20 < ma50), -1.0, 0.0)),
                      index=c.index)
    for g in grid():
        if g["th"] != 0.0:
            continue
        sig = trend if g["shorts"] else trend.clip(lower=0)
        for per, a, b in [("val", OOS_START, VAL_END), ("test", TEST_START, "2100")]:
            met, _, _ = backtest_period(df, sig, atr_d, fbar, g, bpd, a, b)
            rows.append(dict(tf=tf, target="(regla tendencia MA)", modelo="regla", periodo=per, **g, **met))
    for per, a, b in [("val", OOS_START, VAL_END), ("test", TEST_START, "2100"), ("total", OOS_START, "2100")]:
        met, _ = bench_bh(df, a, b, bpd)
        rows.append(dict(tf=tf, target="(buy&hold BTC)", modelo="bh", periodo=per, lev=1, **met))
    res = pd.DataFrame(rows)
    res.to_csv(f"{OUT}/{tf}_grid.csv", index=False)
    print(f"[{tf}] listo en {time.time()-t0:.0f}s, {len(res)} filas", flush=True)
    return res


if __name__ == "__main__":
    tfs = sys.argv[1:] or ["1d", "4h"]
    for tf in tfs:
        run_tf(tf)
