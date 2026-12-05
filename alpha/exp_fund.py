"""Etapa B2: estrategias fundamentales point-in-time (SEC EDGAR) sobre el S&P 500 histórico, 2011-2026.

Buffett/Munger/Smith (calidad, ROIC), Greenblatt (Magic Formula), Novy-Marx (GP/A), Piotroski (F-score),
Lynch (GARP), O'Neil (crecimiento + fuerza relativa), Asness (QMJ, valor+momentum), Pabrai (valor profundo),
PEAD (sorpresa de resultados), shareholder yield (recompras + dividendos), baja inversión.
XBRL existe desde 2009-2011 según tamaño de empresa -> backtest 2011-07 en adelante (TTM y crecimientos interanuales
necesitan 2 años). IS 2011-2018 / OOS 2019-2026.
"""
from __future__ import annotations

import itertools
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import features, fundamentals, lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "fundamental")
os.makedirs(OUT, exist_ok=True)
START, MID = "2011-07-01", "2018-12-31"


def market_cap(S, F):
    """Capitalización = acciones (portada del último 10-Q/10-K) × precio de cierre sin ajustar por dividendos,
    corrigiendo splits posteriores con la serie de splits."""
    me = S["me"]
    close = lib.px("close").reindex(me)[S["cols"]]
    sp_path = os.path.join(lib.DATA, "px_splits.parquet")
    if os.path.exists(sp_path):
        sp = pd.read_parquet(sp_path).reindex(columns=S["cols"]).fillna(1.0).replace(0, 1.0)
        sp.index = pd.to_datetime(sp.index)
        # factor acumulado de splits POSTERIORES a cada fecha: el close de yfinance viene dividido por esos splits
        fut = sp[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
        fut = fut.reindex(close.index.union(fut.index)).bfill().reindex(close.index).fillna(1.0)
        close = close * fut
    return F["shares"].reindex(columns=S["cols"]) * close


def build():
    S = se.setup()
    me = S["me"][S["me"] >= pd.Timestamp("2009-06-30")]
    F = fundamentals.build_panels(me, S["cols"])
    F = {k: v.reindex(index=me, columns=S["cols"]) for k, v in F.items()}
    mcap = market_cap(S, F)
    G = features.fundamental_signals(F, mcap)
    return S, me, F, G, mcap


def composite(parts: dict[str, float], G: dict, sig: dict, elig: pd.DataFrame) -> pd.DataFrame:
    out = None
    for k, w in parts.items():
        x = G[k] if k in G else sig[k]
        z = features.rank_cs(x.reindex(index=elig.index, columns=elig.columns), elig) * w
        out = z if out is None else out.add(z, fill_value=0)
    return out


def main():
    t0 = time.time()
    S, me, F, G, mcap = build()
    el = S["elig"].reindex(me)
    cov = pd.DataFrame({k: v.where(el).notna().sum(axis=1) / el.sum(axis=1) for k, v in G.items()})
    cov.to_csv(os.path.join(OUT, "cobertura_metricas.csv"))
    print("cobertura media 2012+:", cov.loc["2012":].mean().round(2).to_dict())
    sig = {k: v.reindex(me) for k, v in S["sig"].items()}
    sig["lowvol"] = -sig["vol252"]
    H = {
        "F01_gpa_novymarx": {"gpa": 1},
        "F02_roic_buffett": {"roic": 1},
        "F03_roe": {"roe": 1},
        "F04_magic_formula": {"ey": 1, "roic": 1},
        "F05_fscore_piotroski": {"fscore": 1},
        "F06_fscore_value": {"fscore": 1, "bp": 1},
        "F07_ep_value": {"ep": 1},
        "F08_fcf_yield": {"fcfy": 1},
        "F09_shareholder_yield": {"shyield": 1},
        "F10_low_asset_growth": {"asset_g_inv": 1},
        "F11_accruals": {"accruals": 1},
        "F12_sue_pead": {"sue": 1},
        "F13_garp_lynch": {"rev_g": 1, "ep": 1},
        "F14_canslim_oneil": {"rev_g": 1, "ni_g": 1, "mom12_1": 1, "high52": 1},
        "F15_quality_terry_smith": {"roic": 1, "gpa": 1, "accruals": 0.5, "lev_inv": 0.5},
        "F16_qmj_like": {"gpa": 1, "roe": 1, "accruals": 1, "lev_inv": 1, "lowvol": 1, "rev_g": 1},
        "F17_quality_momentum": {"gpa": 1, "roic": 1, "mom12_1": 2},
        "F18_value_momentum": {"ey": 1, "fcfy": 1, "mom12_1": 2},
        "F19_qvm": {"gpa": 1, "roic": 1, "ey": 1, "fcfy": 1, "mom12_1": 2},
        "F20_qvm_lowvol": {"gpa": 1, "roic": 1, "ey": 1, "fcfy": 1, "mom12_1": 2, "lowvol": 1},
        "F21_sue_momentum": {"sue": 1, "mom12_1": 1},
        "F22_growth_rs": {"rev_g": 1, "mom6_1": 1},
        "F23_compounders": {"roic": 2, "rev_g": 1, "gpa": 1, "mom12_1": 1},
        "F24_deep_value_pabrai": {"ep": 1, "bp": 1, "fcfy": 1},
    }
    rows = []
    grid = list(itertools.product(H, (10, 20, 30), (3, 6, 12)))
    for n, (h, k, every) in enumerate(grid):
        sc = composite(H[h], G, sig, el)
        bt = se.run_topk(sc, k=k, every=every, buffer=k // 2, start=START)
        row = {"hipotesis": h, "k": k, "every": every, "turnover": bt.turnover, "costo_anual": bt.cost_drag}
        for lab, a_, z_ in (("full", START, None), ("is", START, MID), ("oos", "2019-01-01", None)):
            m = se.summarize(bt, h, a_, z_)
            for key in ("cagr", "bench_cagr", "exceso_cagr", "sharpe", "mdd", "t_activo", "beta", "alpha"):
                row[f"{lab}_{key}"] = m.get(key)
        rows.append(row)
        if n % 20 == 0:
            print(f"  {n}/{len(grid)} {time.time() - t0:.0f}s", flush=True)
    for every in (3, 12):
        bt = se.ew_universe(every, start=START)
        m = se.summarize(bt, "EW", START)
        rows.append({"hipotesis": f"EW_universo_{every}m", "full_cagr": m["cagr"], "full_bench_cagr": m["bench_cagr"],
                     "full_exceso_cagr": m["exceso_cagr"], "full_sharpe": m["sharpe"], "full_mdd": m["mdd"],
                     "turnover": bt.turnover})
    g = pd.DataFrame(rows)
    g.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("B2_fundamental", len(grid))
    summ = (g.dropna(subset=["k"]).groupby("hipotesis")
            .agg(med_full=("full_exceso_cagr", "median"), med_oos=("oos_exceso_cagr", "median"),
                 med_is=("is_exceso_cagr", "median"), pct_bate_full=("full_exceso_cagr", lambda x: (x > 0).mean()),
                 med_sharpe=("full_sharpe", "median"), med_turn=("turnover", "median"))
            .sort_values("med_full", ascending=False))
    summ.to_csv(os.path.join(OUT, "resumen.csv"))
    pd.set_option("display.width", 250)
    print(summ.round(3).to_string())
    print(g[g.hipotesis.str.startswith("EW")][["hipotesis", "full_cagr", "full_bench_cagr", "full_sharpe"]].round(3))
    print(f"listo {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
