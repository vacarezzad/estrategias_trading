"""BTC en velas de 1 hora: ¿se puede operar seguido con ML? Targets y stops intradiarios, dos escenarios de costos.

- Features: las mismas (ventanas en días convertidas a barras) + hora del día y día de la semana.
- Stops/barreras en múltiplos de ATR horario (14 barras). Máximo 48 h por operación.
- Targets: próxima vela, retorno a 4/12/24 h, triple barrera intradiaria.
- Modelos: LightGBM y logit (walk-forward anual con purga). Validación 2018-21, test 2022-26.
- Costos por lado: taker 0,10% (comisión 0,055% + slippage) y maker 0,03% (órdenes límite; optimista porque los
  stops en la práctica se ejecutan como taker y no todas las límites se llenan).
Salida: results_btc/1h_auc.csv, 1h_grid.csv
"""
from __future__ import annotations

import itertools
import time

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import run_btc as R
from btc import engine, features, labels, models

BPD = 24
COSTS = {"taker_0.10%": 0.001, "maker_0.03%": 0.0003}
MODELS = ["logit", "lgbm"]


def make_targets(df, atr_h):
    c = df["Close"]
    T = {"dir_1": ((c.shift(-1) > c).astype(float).where(c.shift(-1).notna()), None, 1)}
    for H in [4, 12, 24]:
        fwd = c.shift(-H) / c - 1
        T[f"up_{H}h"] = ((fwd > 0).astype(float).where(fwd.notna()), None, H)
    o, h, l = (df[k].values.astype(float) for k in ["Open", "High", "Low"])
    for sl, tp, H in [(1.0, 2.0, 6), (1.5, 3.0, 12), (2.0, 4.0, 24)]:
        yl, ys = labels._triple_barrier(o, h, l, atr_h.values.astype(float), sl, tp, H)
        T[f"tb_{sl:g}_{tp:g}_{H}h"] = (pd.Series(yl, df.index), pd.Series(ys, df.index), H + 1)
    return T


def main():
    t0 = time.time()
    df = R.load_ohlc("btc_1h")
    macro, fund = R.load_macro()
    X = features.build(df, BPD, macro)
    for c in ["funding_7d", "funding_30d"]:
        if c in X:
            X[c] = X[c].fillna(R.DEFAULT_FUNDING_8H * 3 * 365)
    hr = df.index.hour.values
    X["hora_sin"], X["hora_cos"] = np.sin(2 * np.pi * hr / 24), np.cos(2 * np.pi * hr / 24)
    X["dia_semana"] = df.index.dayofweek.values
    for H in [4, 12]:
        X[f"ret_{H}h"] = np.log(df["Close"] / df["Close"].shift(H))
    st = max(X[["ret_365d", "dist_ma_pri"]].dropna().index[0], pd.Timestamp("2014-01-01"))
    df, X = df[df.index >= st], X[X.index >= st]
    atr_h = features.atr(df, 14)
    fbar = R.funding_per_bar(df.index, fund, BPD)
    T = make_targets(df, atr_h)
    print(f"[1h] {len(df)} barras {df.index[0]} a {df.index[-1]}, {X.shape[1]} features", flush=True)

    preds, auc_rows = {}, []
    for tn, (yl, ys, H) in T.items():
        for m in MODELS:
            pl = models.walk_forward(X, yl, m, purge=H, oos_start=R.OOS_START, step_days=365, bpd=BPD)
            ps = models.walk_forward(X, ys, m, purge=H, oos_start=R.OOS_START, step_days=365, bpd=BPD) if ys is not None else None
            preds[(tn, m)] = (pl, ps)
            for per, a, b in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
                mk = (pl.index >= a) & (pl.index <= b) & pl.notna() & yl.notna()
                auc_rows.append(dict(target=tn, modelo=m, periodo=per,
                                     auc=roc_auc_score(yl[mk], pl[mk]) if mk.sum() > 100 else np.nan))
            print(f"  {tn:14s} {m:5s} AUC val {auc_rows[-2]['auc']:.3f} test {auc_rows[-1]['auc']:.3f} "
                  f"({time.time()-t0:.0f}s)", flush=True)
    pd.DataFrame(auc_rows).to_csv(f"{R.OUT}/1h_auc.csv", index=False)

    rows = []
    grid = list(itertools.product([1.5, 3.0], ["tp2R", "tp3R", "trail3"], [1, 2, 3], [False, True],
                                  [0.0, 0.03, 0.06], [False, True]))
    for (tn, m), (pl, ps) in preds.items():
        yl, ys, H = T[tn]
        bl = yl.expanding().mean().shift(H)
        bs = ys.expanding().mean().shift(H) if ys is not None else None
        for sl, ex, lev, shorts, th, flat in grid:
            sig = R.signals(pl, ps, bl, bs, th, shorts)
            e = R.EXITS[ex]
            for per, a, b in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
                mk = (df.index >= a) & (df.index <= b)
                for cname, cost in COSTS.items():
                    eq, pos, tr = engine.run(df[mk], sig[mk], atr_h[mk], fbar[mk], sl=sl, tp=sl * e["tp_mult"],
                                             trail=e["trail"], be=e["be"], lev=lev, cost=cost, max_days=2, bpd=BPD,
                                             exit_on_flat=flat)
                    rows.append(dict(target=tn, modelo=m, sl=sl, exit=ex, lev=lev, shorts=shorts, th=th,
                                     exit_flat=flat, periodo=per, costo=cname,
                                     **engine.metrics(eq, pos, tr, BPD)))
        print(f"  backtests {tn} {m} ({time.time()-t0:.0f}s)", flush=True)
    for per, a, b in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
        met, _ = R.bench_bh(df, a, b, BPD)
        rows.append(dict(target="(buy&hold BTC)", modelo="bh", periodo=per, **met))
    pd.DataFrame(rows).to_csv(f"{R.OUT}/1h_grid.csv", index=False)
    print(f"listo {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
