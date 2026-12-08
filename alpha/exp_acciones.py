"""Etapa B: estrategias de selección de acciones sobre el S&P 500 POINT-IN-TIME (1997-2026).

Universo en cada fin de mes = miembros del S&P 500 a esa fecha (fja05680) con precio disponible y 1 año de historia.
Opcional: solo los que tienen CEDEAR hoy (implementabilidad; reintroduce algo de sesgo, se reporta aparte).
Señal al cierre de fin de mes, ejecución al cierre siguiente, costos 1,14% por lado, liquidez a T-bill − 1 pp.
IS = 1997-2011, OOS = 2012-2026. Cada configuración de la grilla cuenta para el Deflated Sharpe.
"""
from __future__ import annotations

import itertools
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "acciones")
os.makedirs(OUT, exist_ok=True)
START, MID, END = "1998-01-01", "2011-12-31", None


def main(quick=False):
    t0 = time.time()
    S = se.setup()
    cov = se.coverage_report()
    cov.to_csv(os.path.join(OUT, "cobertura_universo.csv"), index=False)
    print(cov.to_string())
    # 0) Chequeo de sesgo: EW del universo point-in-time vs RSP (EW S&P 500 real, desde 2003)
    ew = se.ew_universe(1, cost=0.0)
    rsp = S["P"]["RSP"].pct_change()
    a = ew.daily.loc["2003-06":]
    m_ew = lib.metrics(a, rsp.reindex(a.index).fillna(0))
    m_rsp = lib.metrics(rsp.loc[a.index[0]:].dropna())
    print(f"EW universo PIT {m_ew['cagr']:.2%} vs RSP {m_rsp['cagr']:.2%} (2003-06+): sesgo ≈ {m_ew['cagr'] - m_rsp['cagr']:.2%}/año")
    pd.DataFrame([{"ew_pit_cagr": m_ew["cagr"], "rsp_cagr": m_rsp["cagr"], "sesgo_anual": m_ew["cagr"] - m_rsp["cagr"],
                   "te": m_ew["te"]}]).to_csv(os.path.join(OUT, "sesgo_vs_rsp.csv"), index=False)
    rows = []
    for every in (1, 3, 12):
        bt = se.ew_universe(every)
        rows.append(se.summarize(bt, f"EW_universo_{every}m", START, END, {"familia": "bench"}))
    sig = S["sig"]
    scores = {
        "mom12_1": sig["mom12_1"], "mom6_1": sig["mom6_1"], "resid_mom": sig["resid_mom"],
        "mom_volscaled": sig["mom_volscaled"], "high52": sig["high52"], "lowvol": -sig["vol252"],
        "lowbeta": -sig["beta252"],
        "mom_smooth": sig["mom12_1"].rank(axis=1, pct=True) + sig["id_discrete"].rank(axis=1, pct=True),
        "rev1": -sig["mom1"],
    }
    grid = list(itertools.product(scores, (10, 20, 30, 50), (1, 3, 6, 12), (0, 1)))
    if quick:
        grid = [g for g in grid if g[1] == 20 and g[3] == 1]
    for n, (s, k, every, buf) in enumerate(grid):
        bt = se.run_topk(scores[s], k=k, every=every, buffer=k if buf else 0, start=START, end=END)
        row = {"familia": "precio", "senal": s, "k": k, "every": every, "buffer": buf}
        for lab, a_, z_ in (("full", START, END), ("is", START, MID), ("oos", "2012-01-01", END)):
            m = se.summarize(bt, "x", a_, z_)
            for key in ("cagr", "bench_cagr", "exceso_cagr", "sharpe", "mdd", "t_activo", "beta", "alpha"):
                row[f"{lab}_{key}"] = m.get(key)
        row["turnover"] = bt.turnover
        row["costo_anual"] = bt.cost_drag
        rows.append(row)
        if n % 25 == 0:
            print(f"  {n}/{len(grid)} {time.time() - t0:.0f}s", flush=True)
    g = pd.DataFrame(rows)
    g.to_csv(os.path.join(OUT, "grilla_precio.csv"), index=False)
    lib.count_trials("B_precio_grilla", len(grid))
    gg = g[g.familia == "precio"]
    # resumen por señal: mediana de la grilla y mejor-IS evaluado OOS
    summ = []
    for s, d in gg.groupby("senal"):
        bi = d.sort_values("is_sharpe", ascending=False).iloc[0]
        summ.append({"senal": s, "med_full_exceso": d.full_exceso_cagr.median(), "pct_bate_spy_full": (d.full_exceso_cagr > 0).mean(),
                     "pct_bate_spy_oos": (d.oos_exceso_cagr > 0).mean(), "med_oos_exceso": d.oos_exceso_cagr.median(),
                     "best_is_cfg": f"k{int(bi.k)} c/{int(bi.every)}m buf{int(bi.buffer)}",
                     "best_is_oos_exceso": bi.oos_exceso_cagr, "best_is_oos_sharpe": bi.oos_sharpe,
                     "corr_is_oos": d[["is_sharpe", "oos_sharpe"]].corr().iloc[0, 1]})
    summ = pd.DataFrame(summ).sort_values("med_oos_exceso", ascending=False)
    summ.to_csv(os.path.join(OUT, "resumen_senales_precio.csv"), index=False)
    pd.set_option("display.width", 250)
    print(summ.round(3).to_string())
    print(g[g.familia == "bench"][["nombre", "cagr", "bench_cagr", "sharpe", "mdd", "turnover_anual"]].round(3).to_string())
    print(f"listo {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(quick="--quick" in sys.argv)
