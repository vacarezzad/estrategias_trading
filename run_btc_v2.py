"""v2 del modelo BTC diario: más muestras (pooled con ETH, SOL, LTC, XRP) y datos de otra naturaleza
(on-chain Coin Metrics, hash rate, stablecoins, Fear & Greed).

Experimentos (señal = consenso de 3 targets triple barrera x ET/RF/LGBM, igual que el candidato de refine):
  E1 solo BTC, features base         E2 solo BTC + on-chain/sentimiento
  E3 pooled 5 cripto, features base  E4 pooled + on-chain/sentimiento
Se evalúa en BTC (AUC y trading con la grilla de reglas de refine) y en cada alt contra su buy & hold.
Salida: results_btc/v2_*.csv y results_btc/v2_edges.csv (edges OOS por experimento y activo).
"""
from __future__ import annotations

import os
import time

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import run_btc as R
import run_btc_refine as RF
from btc import extra, features, labels, models

OUT = R.OUT
ASSETS = os.environ.get("V2_ASSETS", "btc,eth,sol,ltc,xrp").split(",")
TB = RF.TB
MODELS = ["et", "rf", "lgbm"]


def asset_frames(use_extra: bool):
    macro, fund = R.load_macro()
    mkt = extra.market_wide()
    btc = R.load_ohlc("btc_1d")
    ctx = extra.btc_context(btc)
    out = {}
    for a in ASSETS:
        df = btc if a == "btc" else extra.load_asset(a)
        yf = extra._read(f"yf_{a.upper()}_USD")
        if a != "btc" and yf is not None and (df is None or yf.index[0] < df.index[0] - pd.Timedelta(days=180)):
            df = yf[(yf[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]
        if df is None or len(df) < 800:
            print("sin datos suficientes:", a)
            continue
        parts = [macro.drop(columns=[c for c in macro if c.startswith("funding")], errors="ignore")]
        if a == "btc":
            parts.append(macro[[c for c in macro if c.startswith("funding")]])
        if use_extra:
            parts += [extra.onchain(a), mkt, ctx]
            if a != "btc":
                rel = np.log(df["Close"] / btc["Close"].reindex(df.index))
                parts.append(pd.DataFrame({"rel_btc_30": rel - rel.shift(30), "rel_btc_90": rel - rel.shift(90)}))
        m = pd.concat([p for p in parts if p is not None and len(p)], axis=1)
        X = features.build(df, 1, m)
        for c in ["funding_7d", "funding_30d"]:
            if c in X:
                X[c] = X[c].fillna(R.DEFAULT_FUNDING_8H * 3 * 365)
        st = X[["ret_180d", "dist_ma_pri"]].dropna().index[0]
        df, X = df[df.index >= st], X[X.index >= st]
        atr = features.atr(df, 14)
        out[a] = dict(df=df, X=X, atr=atr, T=labels.make(df, atr, 1),
                      fb=R.funding_per_bar(df.index, fund if a == "btc" else None, 1))
    return out


def walk_forward_panel(frames, assets, target, side, model, step_days=182, min_train_days=900, seed=0):
    """Entrena con filas de todos los `assets` con fecha < inicio del bloque - purga; predice cada activo."""
    cols = sorted(set().union(*[frames[a]["X"].columns for a in assets]))
    Xs, ys, ds, ids = [], [], [], []
    for a in assets:
        f = frames[a]
        yl, ysh, H = f["T"][target]
        y = yl if side == "L" else ysh
        Xs.append(f["X"].reindex(columns=cols).values.astype(np.float64))
        ys.append(y.values.astype(np.float64))
        ds.append(f["X"].index.values)
        ids.append(np.full(len(f["X"]), a))
    X, y, d, ida = np.vstack(Xs), np.concatenate(ys), np.concatenate(ds), np.concatenate(ids)
    H = frames[assets[0]]["T"][target][2]
    pred = np.full(len(y), np.nan)
    d0 = pd.Timestamp(frames["btc"]["X"].index[0]) if "btc" in frames else pd.Timestamp(d.min())
    starts = pd.date_range(R.OOS_START, pd.Timestamp(d.max()), freq=f"{step_days}D")
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else pd.Timestamp(d.max()) + pd.Timedelta(days=1)
        te = (d >= np.datetime64(s)) & (d < np.datetime64(e))
        tr = (d < np.datetime64(s - pd.Timedelta(days=H))) & ~np.isnan(y)
        if not te.any() or (s - d0).days < min_train_days or tr.sum() < 300:
            continue
        mdl = models.make_model(model, seed)
        Xt = X[tr]
        if model in ("rf", "et"):
            med = np.nanmedian(Xt, axis=0)
            med = np.where(np.isnan(med), 0.0, med)
            Xt = np.where(np.isnan(Xt), med, Xt)
            Xte = np.where(np.isnan(X[te]), med, X[te])
        else:
            Xte = X[te]
        mdl.fit(Xt, y[tr])
        pred[te] = mdl.predict_proba(Xte)[:, 1]
    out = {}
    for a in assets:
        mk = ida == a
        out[a] = pd.Series(pred[mk], index=pd.DatetimeIndex(d[mk]))
    return out


def consensus(frames, train_assets, eval_assets, tag, t0):
    """Devuelve {asset: (edge_long, edge_short)} y filas de AUC."""
    els = {a: [] for a in eval_assets}
    ess = {a: [] for a in eval_assets}
    auc = []
    for t in TB:
        for m in MODELS:
            pl = walk_forward_panel(frames, train_assets, t, "L", m)
            ps = walk_forward_panel(frames, train_assets, t, "S", m)
            for a in eval_assets:
                yl, ysh, H = frames[a]["T"][t]
                e1, e2 = RF.edges(pl[a], ps[a], yl, ysh, H)
                els[a].append(e1)
                ess[a].append(e2)
                for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
                    mk = (yl.index >= s0) & (yl.index <= s1) & pl[a].notna() & yl.notna()
                    if mk.sum() > 100 and yl[mk].nunique() > 1:
                        auc.append(dict(exp=tag, activo=a, target=t, modelo=m, periodo=per,
                                        auc_long=roc_auc_score(yl[mk], pl[a][mk]),
                                        auc_short=roc_auc_score(ysh[mk], ps[a][mk])))
            print(f"  {tag} {t} {m} ({time.time()-t0:.0f}s)", flush=True)
    res = {a: (pd.concat(els[a], axis=1).mean(axis=1, skipna=False), pd.concat(ess[a], axis=1).mean(axis=1, skipna=False))
           for a in eval_assets}
    return res, auc


def main():
    t0 = time.time()
    exps = {}
    auc_rows = []
    frames_base = asset_frames(False)
    frames_x = asset_frames(True)
    assets = [a for a in ASSETS if a in frames_base]
    print("activos:", {a: str(frames_base[a]["df"].index[0].date()) for a in assets}, flush=True)
    print("features base", frames_base["btc"]["X"].shape[1], "con extra", frames_x["btc"]["X"].shape[1], flush=True)
    for tag, frames, tr in [("E1_btc_base", frames_base, ["btc"]), ("E2_btc_extra", frames_x, ["btc"]),
                            ("E3_pool_base", frames_base, assets), ("E4_pool_extra", frames_x, assets)]:
        res, auc = consensus(frames, tr, assets if len(tr) > 1 else ["btc"], tag, t0)
        exps[tag] = res
        auc_rows += auc
    pd.DataFrame(auc_rows).to_csv(f"{OUT}/v2_auc.csv", index=False)
    pd.DataFrame({f"{e}|{a}|{s}": v for e, res in exps.items() for a, (el, es) in res.items()
                  for s, v in [("L", el), ("S", es)]}).to_csv(f"{OUT}/v2_edges.csv")

    rows = []
    for tag, res in exps.items():
        for a, (el, es) in res.items():
            f = frames_base[a]
            sizes = RF.SIZES if a == "btc" else ["fijo1", "vol60_cap2"]
            sub = []
            RF.evaluate(f["df"], f["atr"], f["fb"], tag, el, es, None, sub, sizes=sizes)
            for r in sub:
                r["activo"] = a
            rows += [r for r in sub if not r["regimen"]]
        print("backtests", tag, f"({time.time()-t0:.0f}s)", flush=True)
    for a in assets:
        for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
            m, _ = R.bench_bh(frames_base[a]["df"], s0, s1, 1)
            rows.append(dict(senal="buy&hold", activo=a, periodo=per, **m))
    pd.DataFrame(rows).to_csv(f"{OUT}/v2_grid.csv", index=False)
    print(f"listo {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
