"""Meta-labeling + validación dura sobre el mejor experimento de run_btc_v2.py.

1) Meta-labeling (López de Prado): la señal primaria (consenso) decide el LADO; un segundo modelo, entrenado solo
   en los días con señal, estima la probabilidad de que la operación (SL 2,5 ATR / TP 3R / 60 días) termine bien.
   Se usa para filtrar (p > umbral) o para dimensionar (tamaño ∝ p). Entrena pooled con las señales de todos los activos.
2) CPCV (6 grupos, 2 de test, purga 60 días, embargo 20): 15 entrenamientos, 5 caminos completos 2013-2026 de BTC.
3) Sharpe deflactado (DSR) del candidato en test, con distintos supuestos de cantidad de pruebas.
4) PBO (probabilidad de sobreajuste del backtest) por CSCV sobre la grilla de reglas x tamaños.
Uso: EXP=E4_pool_extra python run_btc_meta.py
"""
from __future__ import annotations

import itertools
import json
import os
import time

import numpy as np
import pandas as pd

import run_btc as R
import run_btc_refine as RF
import run_btc_v2 as V2
from btc import engine, labels, models, validation

OUT = R.OUT
EXP = os.environ.get("EXP", "E4_pool_extra")
CAND = dict(sl=2.5, exit="tp3R", shorts=False, th=0.05, exit_flat=False, size="vol60_cap2")


def cand_run(f, el, es, start, end, cand=CAND, meta_mult=None, meta_mask=None):
    sig = RF.sig_from_edges(el, es, cand["th"], cand["shorts"])
    if meta_mask is not None:
        sig = sig.where(meta_mask.reindex(sig.index).fillna(False), 0.0)
    lev = RF.sizing(f["df"], f["atr"], cand["size"], cand["sl"])
    if meta_mult is not None:
        lev = lev * meta_mult.reindex(f["df"].index).fillna(0.0)
    g = dict(sl=cand["sl"], exit=cand["exit"], lev=lev, shorts=cand["shorts"], th=cand["th"], exit_flat=cand["exit_flat"])
    return R.backtest_period(f["df"], sig, f["atr"], f["fb"], g, 1, start, end)


def meta_labeling(frames, edges, t0):
    """Devuelve {asset: prob_meta Series} (OOS, walk-forward pooled sobre eventos)."""
    rows = []
    for a, f in frames.items():
        if a not in edges:
            continue
        el, es = edges[a]
        side = RF.sig_from_edges(el, es, 0.0, True)  # lado primario (con cortos para tener más eventos)
        yl, ys = labels._triple_barrier(f["df"]["Open"].values, f["df"]["High"].values, f["df"]["Low"].values,
                                        f["atr"].values.astype(float), 2.5, 7.5, 60)
        yl, ys = pd.Series(yl, f["df"].index), pd.Series(ys, f["df"].index)
        y = pd.Series(np.where(side > 0, yl, np.where(side < 0, ys, np.nan)), f["df"].index)
        X = f["X"].copy()
        X["edge_l"], X["edge_s"], X["side"] = el, es, side
        ev = side != 0
        X, y = X[ev], y[ev]
        X["asset"] = a
        X["y"] = y
        rows.append(X)
    P = pd.concat(rows).sort_index()
    cols = [c for c in P.columns if c not in ("asset", "y")]
    d = P.index.values
    Xv, yv = P[cols].values.astype(np.float64), P["y"].values.astype(np.float64)
    pred = np.full(len(P), np.nan)
    starts = pd.date_range(R.OOS_START, P.index.max(), freq="182D")
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else P.index.max() + pd.Timedelta(days=1)
        te = (d >= np.datetime64(s)) & (d < np.datetime64(e))
        tr = (d < np.datetime64(s - pd.Timedelta(days=61))) & ~np.isnan(yv)
        if te.sum() == 0 or tr.sum() < 200:
            continue
        ps = []
        for mname in ["rf", "lgbm"]:
            m = models.make_model(mname)
            if mname == "rf":
                m.set_params(min_samples_leaf=20)
                med = np.nanmedian(Xv[tr], 0)
                med = np.where(np.isnan(med), 0, med)
                Xt, Xte = np.where(np.isnan(Xv[tr]), med, Xv[tr]), np.where(np.isnan(Xv[te]), med, Xv[te])
            else:
                m.set_params(min_child_samples=30)
                Xt, Xte = Xv[tr], Xv[te]
            m.fit(Xt, yv[tr])
            ps.append(m.predict_proba(Xte)[:, 1])
        pred[te] = np.mean(ps, axis=0)
    P["p_meta"] = pred
    print(f"meta-labeling: {len(P)} eventos, {np.isfinite(pred).sum()} con predicción OOS ({time.time()-t0:.0f}s)",
          flush=True)
    return {a: P.loc[P.asset == a, "p_meta"] for a in P.asset.unique()}, P


def cpcv(frames, train_assets, t0, n_groups=6, k_test=2):
    f = frames["btc"]
    idx = f["X"].index
    splits, groups = validation.cpcv_splits(idx, n_groups, k_test, purge=0, embargo=0)
    bounds = [(idx[a], idx[b - 1]) for a, b in groups]
    cols = sorted(set().union(*[frames[a]["X"].columns for a in train_assets]))
    preds = {}  # (split_i) -> (el, es) para BTC
    for si, (_, _, tg) in enumerate(splits):
        els, ess = [], []
        for t in RF.TB:
            for side in ["L", "S"]:
                for mname in V2.MODELS:
                    Xs, ys, ds = [], [], []
                    for a in train_assets:
                        fa = frames[a]
                        yl, ysh, H = fa["T"][t]
                        y = yl if side == "L" else ysh
                        dd = fa["X"].index
                        test_mask = np.zeros(len(dd), bool)
                        drop = np.zeros(len(dd), bool)
                        for g in tg:
                            lo, hi = bounds[g]
                            test_mask |= (dd >= lo) & (dd <= hi)
                            drop |= (dd >= lo - pd.Timedelta(days=60)) & (dd <= hi + pd.Timedelta(days=20))
                        keep = ~drop & y.notna().values
                        Xs.append(fa["X"].reindex(columns=cols).values[keep])
                        ys.append(y.values[keep])
                    Xt, yt = np.vstack(Xs).astype(np.float64), np.concatenate(ys)
                    m = models.make_model(mname)
                    Xte = f["X"].reindex(columns=cols).values.astype(np.float64)
                    if mname in ("rf", "et"):
                        med = np.nanmedian(Xt, 0)
                        med = np.where(np.isnan(med), 0, med)
                        Xt, Xte = np.where(np.isnan(Xt), med, Xt), np.where(np.isnan(Xte), med, Xte)
                    m.fit(Xt, yt)
                    p = pd.Series(m.predict_proba(Xte)[:, 1], idx)
                    yl, ysh, H = f["T"][t]
                    y = yl if side == "L" else ysh
                    e = p - y.expanding().mean().shift(H)
                    (els if side == "L" else ess).append(e)
        preds[si] = (pd.concat(els, axis=1).mean(axis=1), pd.concat(ess, axis=1).mean(axis=1))
        print(f"  CPCV split {si+1}/{len(splits)} grupos {tg} ({time.time()-t0:.0f}s)", flush=True)
    rows, curves = [], {}
    for pi, path in enumerate(validation.cpcv_paths(n_groups, k_test)):
        el = pd.Series(np.nan, idx)
        es = pd.Series(np.nan, idx)
        for g, si in path:
            lo, hi = bounds[g]
            mk = (idx >= lo) & (idx <= hi)
            el[mk], es[mk] = preds[si][0][mk], preds[si][1][mk]
        start = idx[400]  # primer año y pico: el expanding de la tasa base necesita historia
        met, eq, tr = cand_run(f, el, es, start, "2100")
        rows.append(dict(camino=pi, desde=str(start.date()), **met))
        curves[f"camino{pi}"] = eq
        for g in range(n_groups):
            lo, hi = bounds[g]
            lo = max(lo, start)
            mg, _, _ = cand_run(f, el, es, lo, hi)
            bh, _ = R.bench_bh(f["df"], lo, hi, 1)
            rows.append(dict(camino=pi, grupo=g, desde=str(lo.date()), hasta=str(hi.date()),
                             **{k: v for k, v in mg.items() if k in ("cagr", "sharpe", "max_dd", "trades_año")},
                             bh_cagr=bh.get("cagr"), bh_sharpe=bh.get("sharpe"), bh_max_dd=bh.get("max_dd")))
    bh, bheq = R.bench_bh(f["df"], idx[400], "2100", 1)
    rows.append(dict(camino="buy&hold", desde=str(idx[400].date()), **bh))
    curves["buy&hold"] = bheq
    return pd.DataFrame(rows), pd.DataFrame(curves)


def main():
    t0 = time.time()
    use_extra = "extra" in EXP
    frames = V2.asset_frames(use_extra)
    assets = list(frames)
    E = pd.read_csv(f"{OUT}/v2_edges.csv", index_col=0, parse_dates=True)
    edges = {a: (E[f"{EXP}|{a}|L"].dropna().reindex(frames[a]["df"].index),
                 E[f"{EXP}|{a}|S"].dropna().reindex(frames[a]["df"].index))
             for a in assets if f"{EXP}|{a}|L" in E}
    f = frames["btc"]
    el, es = edges["btc"]
    out = {}

    # ---------- 1) meta-labeling
    pm, P = meta_labeling(frames, edges, t0)
    P.drop(columns=[c for c in P.columns if c not in ("asset", "y", "p_meta", "side")]).to_csv(f"{OUT}/meta_eventos.csv")
    p = pm["btc"].reindex(f["df"].index)
    rows = []
    variants = {"sin_meta": (None, None)}
    for thr in [0.45, 0.5, 0.55]:
        variants[f"filtro_p>{thr}"] = (None, p > thr)
    for k in [1.0, 2.0]:
        mult = ((p - 0.5) / 0.15 * k).clip(0, 2).where(p.notna(), 0)  # 0 si p<=0,5; 1x en p=0,5+0,15/k
        variants[f"tamaño_p_k{k:g}"] = (mult, p > 0.5)
    for rule in itertools.product([1.5, 2.5], ["tp2R", "tp3R", "trail3"], [False, True], [0.0, 0.05], [False, True],
                                  ["fijo1", "vol60_cap2"]):
        cand = dict(sl=rule[0], exit=rule[1], shorts=rule[2], th=rule[3], exit_flat=rule[4], size=rule[5])
        for vname, (mult, mask) in variants.items():
            for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100")]:
                met, _, _ = cand_run(f, el, es, s0, s1, cand, meta_mult=mult, meta_mask=mask)
                rows.append(dict(meta=vname, **cand, periodo=per, **met))
    pd.DataFrame(rows).to_csv(f"{OUT}/meta_grid.csv", index=False)
    print(f"meta grid listo ({time.time()-t0:.0f}s)", flush=True)

    # ---------- 4) PBO sobre la grilla (sin meta) en 2018-2026
    rets = {}
    for (sl, ex, shorts, th, flat), sz in itertools.product(RF.RULES, RF.SIZES):
        cand = dict(sl=sl, exit=ex, shorts=shorts, th=th, exit_flat=flat, size=sz)
        met, eq, _ = cand_run(f, el, es, R.OOS_START, "2100", cand)
        if eq is not None:
            rets[str(cand)] = eq.pct_change().fillna(0.0)
    Rm = pd.DataFrame(rets)
    out["PBO"] = validation.pbo(Rm.values, n_blocks=16)
    sr_per = Rm.mean() / Rm.std()
    print("PBO", out["PBO"], flush=True)

    # ---------- 3) DSR del candidato en test
    met, eq, _ = cand_run(f, el, es, R.TEST_START, "2100")
    r = eq.pct_change().dropna()
    out["candidato_test"] = {k: float(v) for k, v in met.items()}
    out["DSR"] = {str(n): validation.deflated_sharpe(r, n, float(sr_per.var())) for n in [10, 100, 1000, 40000]}
    print("DSR", out["DSR"], flush=True)

    # ---------- 2) CPCV
    cp, curves = cpcv(frames, assets if "pool" in EXP else ["btc"], t0)
    cp.to_csv(f"{OUT}/cpcv_{EXP}.csv", index=False)
    curves.to_csv(f"{OUT}/cpcv_curvas_{EXP}.csv")
    out["CPCV"] = cp[cp.grupo.isna()][["camino", "desde", "cagr", "sharpe", "max_dd", "win_rate", "payoff",
                                       "trades_año"]].to_dict("records")
    json.dump(out, open(f"{OUT}/validacion_{EXP}.json", "w"), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float)[:3000])
    print(f"listo {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
