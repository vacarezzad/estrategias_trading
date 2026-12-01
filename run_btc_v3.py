"""v3: derivados, ensamble de reglas y ejecución maker sobre el modelo diario de BTC (consenso E1).

A) Derivados (Binance): funding, basis del perpetuo (premium index), open interest, long/short y taker ratio.
   Historia corta (funding/basis 2020+, OI y ratios 2021-12+): se comparan base vs base+derivados con el mismo
   walk-forward y se evalúa en 2023-01 a hoy (ambos entrenan con toda la historia; los derivados son NaN antes).
B) Ensamble de reglas: en vez de elegir una regla, se promedian los retornos diarios de todas las reglas por defecto
   (equivale a repartir el fondo en partes iguales entre reglas, rebalanceado a diario). Modo "activo" (largo/corto)
   y "largo" (solo compras). Se valida en walk-forward (val/test) y en los 5 caminos de CPCV 2013-2026.
C) Costos: taker 0,10% por lado en todo vs maker 0,02% en entradas y take profit (órdenes límite) y taker en stops.
Salida: results_btc/v3_*.csv
"""
from __future__ import annotations

import itertools
import os
import time

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import run_btc as R
import run_btc_refine as RF
import run_btc_v2 as V2
from btc import engine, extra, models, validation

OUT = R.OUT
TAKER = 0.001
MAKER = (0.0002, 0.001)
EVAL_DERIV = "2023-01-01"


# ------------------------------------------------------------------ derivados
def deriv_features() -> pd.DataFrame:
    cols = {}
    f = extra._read("bn_funding")
    if f is not None:
        d = f["funding"].resample("D").mean() * 3 * 365
        cols["bn_funding_7d"] = d.rolling(7, min_periods=3).mean()
        cols["bn_funding_30d"] = d.rolling(30, min_periods=10).mean()
        cols["bn_funding_z90"] = (d - d.rolling(90, min_periods=30).mean()) / d.rolling(90, min_periods=30).std()
    p = extra._read("bn_premium_1d")
    if p is not None:
        b = p["close"] * 365
        cols["bn_basis"] = b
        cols["bn_basis_7d"] = b.rolling(7, min_periods=3).mean()
        cols["bn_basis_z90"] = (b - b.rolling(90, min_periods=30).mean()) / b.rolling(90, min_periods=30).std()
    m = extra._read("bn_metrics")
    if m is not None:
        if "sum_open_interest_value" in m:
            oi = np.log(m["sum_open_interest_value"].replace(0, np.nan))
            cols["bn_oi_chg7"] = oi - oi.shift(7)
            cols["bn_oi_chg30"] = oi - oi.shift(30)
        for c, n in [("count_toptrader_long_short_ratio", "bn_top_ls_cnt"), ("sum_toptrader_long_short_ratio", "bn_top_ls"),
                     ("count_long_short_ratio", "bn_ls_cnt"), ("sum_taker_long_short_vol_ratio", "bn_taker_ls")]:
            if c in m:
                cols[n] = m[c]
                cols[n + "_chg7"] = m[c] - m[c].shift(7)
    k = extra._read("bn_perp_1d")
    if k is not None and "taker_buy_quote_volume" in k:
        tb = k["taker_buy_quote_volume"] / k["quote_volume"]
        cols["bn_taker_buy_7d"] = tb.rolling(7, min_periods=3).mean()
        qv = np.log(k["quote_volume"].replace(0, np.nan))
        cols["bn_perpvol_z30"] = (qv - qv.rolling(30).mean()) / qv.rolling(30).std()
    return pd.DataFrame(cols)


def with_derivs(frames):
    from btc import features
    d = deriv_features()
    if d.empty:
        return None
    f = frames["btc"]
    lagged = d.copy()
    lagged.index = lagged.index + pd.Timedelta(days=1)  # mismo rezago de 1 día que el resto de macro
    lagged = lagged.reindex(lagged.index.union(f["X"].index)).ffill(limit=3).reindex(f["X"].index)
    out = dict(f)
    out["X"] = pd.concat([f["X"], lagged], axis=1)
    return {"btc": out}


def consensus_edges(frames, oos_start, step=182):
    els, ess, auc = [], [], []
    f = frames["btc"]
    for t in RF.TB:
        yl, ys, H = f["T"][t]
        for m in V2.MODELS:
            pl = models.walk_forward(f["X"], yl, m, purge=H, oos_start=oos_start, step_days=step, bpd=1)
            ps = models.walk_forward(f["X"], ys, m, purge=H, oos_start=oos_start, step_days=step, bpd=1)
            e1, e2 = RF.edges(pl, ps, yl, ys, H)
            els.append(e1)
            ess.append(e2)
            mk = (pl.index >= EVAL_DERIV) & pl.notna() & yl.notna()
            auc.append(dict(target=t, modelo=m, auc_long=roc_auc_score(yl[mk], pl[mk]),
                            auc_short=roc_auc_score(ys[mk & ys.notna()], ps[mk & ys.notna()])))
    return pd.concat(els, axis=1).mean(axis=1, skipna=False), pd.concat(ess, axis=1).mean(axis=1, skipna=False), auc


# ------------------------------------------------------------------ reglas
def rules(mode):
    shorts = [True] if mode == "activo" else [False]
    return [dict(sl=sl, exit=ex, shorts=sh, th=th, exit_flat=fl)
            for sl, ex, sh, th, fl in itertools.product([1.5, 2.5], ["tp2R", "tp3R", "trail3"], shorts, [0.0, 0.05],
                                                         [False, True])]


def run_rule(f, el, es, rule, size, start, end, maker):
    sig = RF.sig_from_edges(el, es, rule["th"], rule["shorts"])
    lev = RF.sizing(f["df"], f["atr"], size, rule["sl"])
    e = R.EXITS[rule["exit"]]
    mk = (f["df"].index >= start) & (f["df"].index <= end)
    levs = lev[mk] if isinstance(lev, pd.Series) else lev
    eq, pos, tr = engine.run(f["df"][mk], sig[mk], f["atr"][mk], f["fb"][mk], sl=rule["sl"], tp=rule["sl"] * e["tp_mult"],
                             trail=e["trail"], be=e["be"], lev=levs, cost=TAKER, max_days=120 if e["trail"] else 60,
                             bpd=1, exit_on_flat=rule["exit_flat"], maker=maker)
    return eq, pos, tr


def ensemble_eval(f, el, es, mode, size, start, end, maker):
    rets, trades, exps, singles = [], 0, [], []
    for rule in rules(mode):
        eq, pos, tr = run_rule(f, el, es, rule, size, start, end, maker)
        rets.append(eq.pct_change().fillna(0.0))
        trades += len(tr)
        exps.append((pos != 0).astype(float))
        singles.append(engine.metrics(eq, pos, tr, 1))
    r = pd.concat(rets, axis=1).mean(axis=1)
    eq = (1 + r).cumprod()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    m = engine.metrics(eq, pd.Series(1.0, eq.index), pd.DataFrame(), 1)
    m["exposicion"] = float(pd.concat(exps, axis=1).mean(axis=1).mean())
    m["trades_año_por_regla"] = trades / len(rules(mode)) / yrs
    s = pd.DataFrame(singles)
    m["regla_unica_mediana_cagr"] = float(s["cagr"].median())
    m["regla_unica_mediana_sharpe"] = float(s["sharpe"].median())
    m["regla_unica_peor_cagr"] = float(s["cagr"].min())
    m["win_rate_mediano"] = float(s["win_rate"].median())
    m["payoff_mediano"] = float(s["payoff"].median())
    return m, eq


def cpcv_edges(f, n_groups=6, k_test=2):
    idx = f["X"].index
    splits, groups = validation.cpcv_splits(idx, n_groups, k_test, purge=0, embargo=0)
    bounds = [(idx[a], idx[b - 1]) for a, b in groups]
    X = f["X"].values.astype(np.float64)
    preds = {}
    for si, (_, _, tg) in enumerate(splits):
        drop = np.zeros(len(idx), bool)
        for g in tg:
            lo, hi = bounds[g]
            drop |= (idx >= lo - pd.Timedelta(days=60)) & (idx <= hi + pd.Timedelta(days=20))
        els, ess = [], []
        for t in RF.TB:
            yl, ys, H = f["T"][t]
            for side, y in [("L", yl), ("S", ys)]:
                for mname in V2.MODELS:
                    keep = ~drop & y.notna().values
                    Xt, yt, Xte = X[keep], y.values[keep], X
                    if mname in ("rf", "et"):
                        med = np.nanmedian(Xt, 0)
                        med = np.where(np.isnan(med), 0, med)
                        Xt, Xte = np.where(np.isnan(Xt), med, Xt), np.where(np.isnan(X), med, X)
                    mdl = models.make_model(mname)
                    mdl.fit(Xt, yt)
                    e = pd.Series(mdl.predict_proba(Xte)[:, 1], idx) - y.expanding().mean().shift(H)
                    (els if side == "L" else ess).append(e)
        preds[si] = (pd.concat(els, axis=1).mean(axis=1), pd.concat(ess, axis=1).mean(axis=1))
    paths = []
    for path in validation.cpcv_paths(n_groups, k_test):
        el, es = pd.Series(np.nan, idx), pd.Series(np.nan, idx)
        for g, si in path:
            lo, hi = bounds[g]
            mk = (idx >= lo) & (idx <= hi)
            el[mk], es[mk] = preds[si][0][mk], preds[si][1][mk]
        paths.append((el, es))
    return paths


def main():
    t0 = time.time()
    frames = V2.asset_frames(False)
    f = frames["btc"]
    E = pd.read_csv(f"{OUT}/v2_edges.csv", index_col=0, parse_dates=True)
    el, es = (E["E1_btc_base|btc|L"].reindex(f["df"].index), E["E1_btc_base|btc|S"].reindex(f["df"].index))

    # ---------- A) derivados
    parts = os.environ.get("V3_PARTS", "A,B,C").split(",")
    fd = with_derivs(frames) if "A" in parts else None
    rows = []
    if fd is not None:
        print("derivados:", [c for c in fd["btc"]["X"].columns if c.startswith("bn_")], flush=True)
        elb, esb, aucb = consensus_edges(frames, "2022-07-01")
        eld, esd, aucd = consensus_edges(fd, "2022-07-01")
        pd.DataFrame([dict(exp="base", **a) for a in aucb] + [dict(exp="base+derivados", **a) for a in aucd]).to_csv(
            f"{OUT}/v3_deriv_auc.csv", index=False)
        for name, (a, b) in [("base", (elb, esb)), ("base+derivados", (eld, esd))]:
            for mode, size in itertools.product(["activo", "largo"], ["riesgo3_cap2", "vol60_cap2"]):
                m, _ = ensemble_eval(f, a, b, mode, size, EVAL_DERIV, "2100", MAKER)
                rows.append(dict(exp=name, modo=mode, tamaño=size, desde=EVAL_DERIV, **m))
        pd.DataFrame(rows).to_csv(f"{OUT}/v3_derivados.csv", index=False)
        print(pd.DataFrame(rows)[["exp", "modo", "tamaño", "cagr", "sharpe", "max_dd"]].round(2), flush=True)
        print(f"derivados listo ({time.time()-t0:.0f}s)", flush=True)
    else:
        print("sin datos de derivados", flush=True)

    if "B" not in parts:
        return
    # ---------- B + C) ensamble de reglas y costos, walk-forward
    rows = []
    curves = {}
    for mode, size, cost in itertools.product(["activo", "largo"], ["fijo1", "riesgo3_cap2", "riesgo4_cap3", "vol60_cap2"],
                                              ["taker", "maker"]):
        mk = None if cost == "taker" else MAKER
        for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100"), ("total", R.OOS_START, "2100")]:
            m, eq = ensemble_eval(f, el, es, mode, size, s0, s1, mk)
            rows.append(dict(modo=mode, tamaño=size, costo=cost, periodo=per, **m))
            if per == "total" and cost == "maker":
                curves[f"{mode}|{size}"] = eq
    for per, s0, s1 in [("val", R.OOS_START, R.VAL_END), ("test", R.TEST_START, "2100"), ("total", R.OOS_START, "2100")]:
        m, eq = R.bench_bh(f["df"], s0, s1, 1)
        rows.append(dict(modo="buy&hold", periodo=per, **m))
        if per == "total":
            curves["buy&hold"] = eq
    pd.DataFrame(rows).to_csv(f"{OUT}/v3_ensamble.csv", index=False)
    pd.DataFrame(curves).to_csv(f"{OUT}/v3_curvas.csv")
    print(f"ensamble listo ({time.time()-t0:.0f}s)", flush=True)

    # ---------- CPCV del ensamble (maker)
    paths = cpcv_edges(f)
    rows = []
    start = f["X"].index[400]
    for pi, (a, b) in enumerate(paths):
        for mode, size in itertools.product(["activo", "largo"], ["riesgo3_cap2", "riesgo4_cap3", "vol60_cap2"]):
            m, eq = ensemble_eval(f, a, b, mode, size, start, "2100", MAKER)
            rows.append(dict(camino=pi, modo=mode, tamaño=size, **m))
    bh, _ = R.bench_bh(f["df"], start, "2100", 1)
    rows.append(dict(camino="buy&hold", **bh))
    pd.DataFrame(rows).to_csv(f"{OUT}/v3_cpcv.csv", index=False)
    print(f"listo {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
