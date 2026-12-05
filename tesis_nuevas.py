"""Ronda 4: corre las tesis nuevas de bt/tesis.py con la misma vara que el resto del repo.

Para cada tesis: default (período completo, con y sin costos), grilla completa, OOS 2015+ con los parámetros
elegidos por Sharpe hasta 2014, OOS del default, y comparación contra:
- SPY buy & hold (paga su entrada),
- una referencia "justa" según la tesis: equiponderado de los mismos activos (gem, adm, factor_mom, lowvol)
  o el S&P con apalancamiento FIJO igual a la exposición media de la estrategia (voltarget, rp_lev,
  halloween, dip_lev): si la tesis no le gana a eso, no aporta timing, solo apalancamiento.
La liquidez ociosa rinde T-bills − 1 pp (ticker sintético CASH).

Uso: python tesis_nuevas.py [--only gem] [--out results_tesis]
"""
from __future__ import annotations

import argparse
import itertools
import json
import os

import numpy as np
import pandas as pd

from bt import data, engine, metrics, relative, tesis  # noqa: F401
from bt.strategies import REGISTRY

SPLIT = "2014-12-31"
OOS = "2015-01-01"
START = "2000-01-01"
MAIN = ["gem", "adm", "voltarget", "rp_lev", "halloween", "dip_lev", "factor_mom", "lowvol"]
REFS = ["lev_fijo", "factor_ew"] + [n for n in REGISTRY if n.startswith("factor_bh_")]
LEVERED = {"voltarget", "rp_lev", "halloween", "dip_lev", "lev_fijo"}


def combos(grid):
    keys = list(grid)
    return [dict(zip(keys, v)) for v in itertools.product(*(grid[k] for k in keys))] or [{}]


def first_signal(w):
    v = w.notna().any(axis=1)
    return w.index[v.values.argmax()]


def run(name, params, costs, start=START, end=None, px=None):
    spec = REGISTRY[name]
    px = px or data.load(spec["tickers"])
    w = spec["fn"](px, **params)
    s = max(pd.Timestamp(start), first_signal(w))
    res = engine.run(name, w, px, costs, start=s, end=end, cash_ticker="CASH", params=params)
    bpx = data.load(["SPY"])
    bw = REGISTRY["buy_hold_spy"]["fn"](bpx.slice(s, end))
    bench = engine.run("buy_hold_spy", bw, bpx, costs, start=s, end=end)
    return res, bench


def ew_of(tickers, start, end, costs):
    """Partes iguales de `tickers`, rebalanceo anual."""
    px = data.load(tickers + ["CASH"])
    idx = px.index
    w = pd.DataFrame(np.nan, idx, tickers)
    reb = tesis.month_start(idx, [1])
    reb[idx.searchsorted(pd.Timestamp(start))] = True
    w.loc[reb] = 1.0 / len(tickers)
    return engine.run("ew", w, px, costs, start=start, end=end, cash_ticker="CASH")


def reference(name, params, res, costs, end=None):
    s = res.equity.index[0]
    if name in ("gem", "adm"):
        other = params.get("intl", params.get("other"))
        return ew_of(["SPY", other], s, end, costs), f"50/50 SPY+{other}"
    if name == "factor_mom":
        r, _ = run("factor_ew", {}, costs, start=s, end=end)
        return r, "7 factores EW"
    if name == "lowvol":
        px = data.load(relative.UNIVERSE + ["CASH"])
        w = REGISTRY["ew_universe"]["fn"](px)
        return engine.run("ew30", w, px, costs, start=s, end=end, cash_ticker="CASH"), "EW 30 acciones"
    if name in LEVERED:
        # exposición media al S&P (SPY + 3·SPXL)
        e = (res.weights.get("SPY", 0) + 3 * res.weights.get("SPY3X", 0)).mean()
        r, _ = run("lev_fijo", {"expo": float(max(e, 1.0))}, costs, start=s, end=end) if e > 1.0 else (None, None)
        if r is None:
            return ew_of(["SPY"], s, end, costs), "SPY B&H"
        return r, f"S&P {e:.2f}x fijo"
    return None, ""


def t_vs(res, ref):
    if ref is None:
        return np.nan, np.nan
    a, b = res.equity, ref.equity.reindex(res.equity.index).ffill()
    ex = (a.pct_change() - b.pct_change()).dropna()
    return metrics.cagr(b), float(ex.mean() / ex.std() * np.sqrt(len(ex))) if ex.std() > 0 else np.nan


def row(res, bench, name, variante, params, costs):
    m = metrics.summary(res, bench)
    ref, ref_name = reference(name, params, res, costs, end=res.equity.index[-1])
    cr, tr = t_vs(res, ref)
    expo_sp = (res.weights.get("SPY", 0) + 3 * res.weights.get("SPY3X", 0)).mean() if "SPY3X" in res.weights else np.nan
    return m | {"tesis": name, "variante": variante, "params": json.dumps(params), "ref": ref_name,
                "cagr_ref": cr, "t_vs_ref": tr, "exposicion_sp_media": expo_sp}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--out", default="results_tesis")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    costs = engine.Costs(per_side=engine.IOL_COST_PER_SIDE, slippage=0.002)
    free = engine.Costs(per_side=0.0, slippage=0.0)
    rows, grid_rows, curves, yearly = [], [], {}, {}
    for name in [n for n in MAIN if not a.only or n.startswith(a.only)]:
        spec = REGISTRY[name]
        px = data.load(spec["tickers"])
        d = spec["default"]
        res, bench = run(name, d, costs, px=px)
        rows.append(row(res, bench, name, "default", d, costs))
        rf, bf = run(name, d, free, px=px)
        rows.append(row(rf, bf, name, "default sin costos", d, free))
        curves[name] = res.equity
        curves[f"spy_desde_{name}"] = bench.equity
        yearly[name] = metrics.yearly(res, bench)
        best, best_sh = d, -np.inf
        for p in combos(spec["grid"]):
            r_f, b_f = run(name, p, costs, px=px)
            r_i, b_i = run(name, p, costs, end=SPLIT, px=px)
            r_o, b_o = run(name, p, costs, start=OOS, px=px)
            mf, mi, mo = (metrics.summary(*x) for x in ((r_f, b_f), (r_i, b_i), (r_o, b_o)))
            grid_rows.append({"tesis": name, "params": json.dumps(p), "cagr": mf["cagr"], "cagr_spy": mf["cagr_bench"],
                              "sharpe": mf["sharpe"], "max_dd": mf["max_dd"], "ops_anio": mf["operaciones_anuales"],
                              "sharpe_is": mi["sharpe"], "cagr_is": mi["cagr"], "cagr_spy_is": mi["cagr_bench"],
                              "cagr_oos": mo["cagr"], "cagr_spy_oos": mo["cagr_bench"], "max_dd_oos": mo["max_dd"]})
            if mi["sharpe"] > best_sh:
                best, best_sh = p, mi["sharpe"]
        r_o, b_o = run(name, best, costs, start=OOS, px=px)
        rows.append(row(r_o, b_o, name, "OOS (elegida en IS)", best, costs))
        r_d, b_d = run(name, d, costs, start=OOS, px=px)
        rows.append(row(r_d, b_d, name, "OOS default", d, costs))
        print(name, "listo", flush=True)
    if not a.only:
        for name in REFS:
            for p in (combos(REGISTRY[name]["grid"]) if REGISTRY[name]["grid"] else [{}]):
                res, bench = run(name, p, costs)
                m = metrics.summary(res, bench) | {"tesis": name, "variante": "referencia", "params": json.dumps(p)}
                rows.append(m)
                ro, bo = run(name, p, costs, start=OOS)
                rows.append(metrics.summary(ro, bo) | {"tesis": name, "variante": "referencia OOS", "params": json.dumps(p)})

    summ = pd.DataFrame(rows)
    first = ["tesis", "variante", "desde", "cagr", "cagr_bench", "cagr_ref", "ref", "t_vs_ref", "t_exceso", "sharpe",
             "max_dd", "max_dd_bench", "operaciones_anuales", "costo_anual", "exposicion_sp_media", "anios_gana", "anios", "params"]
    summ = summ[[c for c in first if c in summ] + [c for c in summ if c not in first]]
    tag = f"_{a.only}" if a.only else ""
    summ.to_csv(f"{a.out}/resumen{tag}.csv", index=False, float_format="%.4f")
    g = pd.DataFrame(grid_rows)
    g.to_csv(f"{a.out}/grilla{tag}.csv", index=False, float_format="%.4f")
    pd.DataFrame(curves).to_csv(f"{a.out}/curvas{tag}.csv", float_format="%.5f")
    if yearly:
        pd.concat(yearly, names=["tesis", "anio"]).to_csv(f"{a.out}/anual{tag}.csv", float_format="%.4f")
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.float_format", "{:.3f}".format):
        print(summ[[c for c in first if c in summ]].to_string(index=False))
        if len(g):
            g["gana_spy"] = g.cagr > g.cagr_spy
            g["gana_spy_oos"] = g.cagr_oos > g.cagr_spy_oos
            print(g.groupby("tesis").agg(n=("cagr", "size"), cagr_med=("cagr", "median"), cagr_max=("cagr", "max"),
                                         pct_gana=("gana_spy", "mean"), pct_gana_oos=("gana_spy_oos", "mean"),
                                         corr_is_oos=("sharpe_is", lambda s: np.nan)).to_string())


if __name__ == "__main__":
    main()
