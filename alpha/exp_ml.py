"""Etapa C: Machine Learning de ranking cross-section, walk-forward estricto, contra modelos simples.

Features: rangos cross-section (0-1) de señales de precio y, si se pide, fundamentales point-in-time.
Target: rango del retorno de los próximos `h` meses (fin de mes t -> t+h).
Entrenamiento: ventana expansiva, re-entrena cada 12 meses, purga de h meses entre el último target conocido y la
fecha de decisión (sin solapamiento con el futuro). Modelos: LightGBM, Ridge, composite 1/N (sin entrenamiento).
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "ml")
os.makedirs(OUT, exist_ok=True)


def make_panel(feats: dict[str, pd.DataFrame], elig: pd.DataFrame, me: pd.DatetimeIndex, P: pd.DataFrame, h: int):
    R = {k: v.where(elig).rank(axis=1, pct=True) for k, v in feats.items()}
    mp = P.reindex(me)
    fwd = mp.shift(-h) / mp - 1
    y = fwd.where(elig).rank(axis=1, pct=True)
    long = pd.concat({k: v.stack(future_stack=True) for k, v in R.items()}, axis=1)
    long["y"] = y.stack(future_stack=True)
    long["fwd"] = fwd.stack(future_stack=True)
    long = long[elig.stack(future_stack=True).reindex(long.index).fillna(False).values]
    long.index.names = ["date", "ticker"]
    return long


def walk_forward(long: pd.DataFrame, feats: list[str], h: int, first_test: str, model: str = "lgbm",
                 retrain_every: int = 12, min_years: int = 5):
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    dates = sorted(long.index.get_level_values(0).unique())
    test_dates = [d for d in dates if d >= pd.Timestamp(first_test)]
    preds = []
    mdl = None
    for i, d in enumerate(test_dates):
        if i % retrain_every == 0 or mdl is None:
            cutoff = d - pd.DateOffset(months=h) - pd.Timedelta(days=3)
            tr = long.loc[(slice(None, cutoff), slice(None)), :].dropna(subset=["y"])
            tr = tr.dropna(subset=feats, how="all")
            if tr.index.get_level_values(0).nunique() < 12 * min_years:
                continue
            X = tr[feats].fillna(0.5).values
            yv = tr["y"].values
            if model == "lgbm":
                mdl = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300,
                                        subsample=0.7, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
                                        verbose=-1, random_state=0)
                mdl.fit(X, yv)
            elif model == "ridge":
                mdl = Ridge(alpha=10.0).fit(X, yv)
        if mdl is None:
            continue
        te = long.loc[(d, slice(None)), :]
        p = mdl.predict(te[feats].fillna(0.5).values)
        preds.append(pd.Series(p, index=te.index.get_level_values(1), name=d))
    return pd.DataFrame(preds)


def ic_report(score: pd.DataFrame, long: pd.DataFrame) -> dict:
    fwd = long["fwd"].unstack()
    ics = []
    for d in score.index:
        if d not in fwd.index:
            continue
        a, b = score.loc[d].dropna(), fwd.loc[d].dropna()
        j = a.index.intersection(b.index)
        if len(j) > 30:
            ics.append(a[j].rank().corr(b[j].rank()))
    ics = pd.Series(ics)
    return {"ic_medio": ics.mean(), "ic_t": ics.mean() / ics.std() * np.sqrt(len(ics)) if len(ics) > 2 else np.nan,
            "ic_n": len(ics)}


def run(feats: dict[str, pd.DataFrame], tag: str, first_test: str, h: int = 3, k: int = 20, every: int = 3,
        start_bt: str | None = None, comp: dict | None = None):
    t0 = time.time()
    S = se.setup()
    long = make_panel(feats, S["elig"], S["me"], S["P"][S["cols"]], h)
    fl = list(feats)
    rows = []
    scores = {}
    for model in ("lgbm", "ridge", "composite"):
        if model == "composite":
            comp = comp or {f: 1 for f in fl}
            sc = sum((long[f] if w > 0 else 1 - long[f]) * abs(w) for f, w in comp.items()).unstack()
            sc = sc.loc[first_test:]
        else:
            sc = walk_forward(long, fl, h, first_test, model)
        scores[model] = sc
        bt = se.run_topk(sc, k=k, every=every, buffer=k, start=start_bt or first_test)
        m = se.summarize(bt, f"{tag}_{model}", start_bt or first_test)
        m.update(ic_report(sc, long))
        m.update({"modelo": model, "tag": tag, "h": h, "k": k, "every": every})
        rows.append(m)
        print(f"  {tag} {model}: CAGR {m['cagr']:.2%} vs SPY {m['bench_cagr']:.2%}, Sharpe {m['sharpe']:.2f}, "
              f"IC {m['ic_medio']:.3f} (t {m['ic_t']:.1f}) [{time.time() - t0:.0f}s]", flush=True)
    lib.count_trials(f"C_ml_{tag}", 3)
    return pd.DataFrame(rows), scores


def main():
    S = se.setup()
    sig = S["sig"]
    price_feats = {k: sig[k] for k in ("mom12_1", "mom6_1", "mom3", "mom1", "vol252", "vol63", "high52", "beta252",
                                       "resid_mom", "id_discrete")}
    res, sc = run(price_feats, "precio", "2005-01-31",
                  comp={"mom12_1": 1, "mom6_1": 1, "resid_mom": 1, "vol252": -1})
    res.to_csv(os.path.join(OUT, "ml_precio.csv"), index=False)
    for m, s in sc.items():
        s.to_parquet(os.path.join(OUT, f"score_precio_{m}.parquet"))


if __name__ == "__main__" and "--fund" not in sys.argv:
    main()


def main_fund():
    """ML con fundamentales point-in-time + precio (test 2016+, entrenamiento desde 2010)."""
    from alpha import exp_fund
    S, me, F, G, mcap = exp_fund.build()
    sig = {k: v.reindex(me) for k, v in S["sig"].items()}
    feats = {k: sig[k] for k in ("mom12_1", "mom6_1", "mom3", "mom1", "vol252", "high52", "beta252", "resid_mom")}
    for k in ("gpa", "roe", "roic", "accruals", "ey", "fcfy", "sp", "bp", "shyield", "rev_g", "ni_g", "asset_g_inv",
              "sue", "net_issuance_inv", "lev_inv", "fscore"):
        feats[k] = G[k]
    feats = {k: v.reindex(S["me"]) for k, v in feats.items()}
    res, sc = run(feats, "precio_fund", "2016-01-31",
                  comp={"accruals": 1, "roe": 1, "mom12_1": 1, "vol252": -1})
    res.to_csv(os.path.join(OUT, "ml_precio_fund.csv"), index=False)


if __name__ == "__main__" and "--fund" in sys.argv:
    main_fund()
