"""Reconstrucción del número de pruebas para el Deflated Sharpe (auditoría D).

- N bruto: configuraciones efectivamente evaluadas en alpha/ (results/conteo_pruebas.json). El "900" de rondas
  previas (fuera de alpha/) se reporta solo como sensibilidad, porque no se puede reconstruir su correlación.
- N efectivo por familia: N_eff = 1 + (N − 1)·(1 − ρ̄) (aproximación de Bailey & López de Prado para pruebas
  correlacionadas). ρ̄ se mide en la grilla GT (series recalculadas) y se acota para las demás con escenarios.
- Varianza del Sharpe entre pruebas: medida en las grillas guardadas (no supuesta).
"""
from __future__ import annotations

import itertools
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

FAMILIAS = {  # familia -> claves de conteo_pruebas.json
    "factores_french": ["A_industrias", "A_factores_estaticos"],
    "macro_timing": ["A2_macro"],
    "acciones_precio": ["B_precio_grilla"],
    "acciones_fundamental": ["B2_fundamental"],
    "ml": ["C_ml_precio", "C_ml_precio_fund"],
    "exposicion_apalancada": ["D_apalancado", "E_grilla_gt", "overlay", "overlay_dip", "trades_lev", "entradas",
                              "entradas_combo", "revalidacion_expo", "ablacion", "correcciones", "regimenes"],
    "sector_momentum": ["sector_mom"],
    "cedear_momentum": ["cedear_mom"],
    "etf_rotacion": ["etf_rotacion"],
    "earnings_calidad_momentum": ["earnings_qsm"],
}


def rho_gt_grid() -> float:
    """Correlación media entre las series mensuales de la grilla GT (256 configuraciones)."""
    from alpha.exp_apalancado import daily_data, simulate
    from alpha.exp_robustez import exposure, gt_signal
    m, r3, cash, _ = daily_data()
    ff = lib.french_main("F-F_Research_Data_Factors")
    mkt = ff["Mkt-RF"] + ff["RF"]
    un = lib.fred()["UNRATE"]
    S = []
    rng = np.random.default_rng(0)
    grid = list(itertools.product((6, 9, 12, 18), (6, 8, 10, 12), (1.25, 1.5, 1.75, 2.0), (0.0, 0.25, 0.5, 0.75)))
    for g in [grid[i] for i in rng.choice(len(grid), 40, replace=False)]:
        off = gt_signal(g[0], g[1], mkt, un)
        out, _ = simulate(exposure(off, g[2], g[3]), m, r3, cash)
        S.append((1 + out.loc["1955":]).resample("ME").prod() - 1)
    C = pd.concat(S, axis=1).corr().values
    return float(C[np.triu_indices_from(C, 1)].mean())


def sharpe_var() -> float:
    """Varianza (anual) de los Sharpe entre configuraciones, sobre las grillas guardadas."""
    vals = []
    for f, c in (("acciones/grilla_precio.csv", "full_sharpe"), ("fundamental/grilla.csv", "full_sharpe"),
                 ("sector_mom/grilla.csv", "full_sharpe"), ("robustez/grilla_gt.csv", "sharpe"),
                 ("apalancado/resumen.csv", "sharpe"), ("macro/resumen.csv", "sharpe")):
        p = os.path.join(lib.RES, f)
        if os.path.exists(p):
            d = pd.read_csv(p)
            if c in d:
                vals.append(d[c].dropna().values)
    allv = np.concatenate(vals)
    return float(np.var(allv))


def table(rho_gt: float | None = None) -> pd.DataFrame:
    c = json.load(open(os.path.join(lib.RES, "conteo_pruebas.json")))
    rows = []
    for fam, keys in FAMILIAS.items():
        n = sum(c.get(k, 0) for k in keys)
        for esc, rho in (("rho_0.5", 0.5), ("rho_0.8", 0.8), ("rho_0.95", 0.95)):
            r = rho_gt if (fam == "exposicion_apalancada" and rho_gt is not None and esc == "rho_0.8") else rho
            rows.append({"familia": fam, "n_bruto": n, "escenario": esc, "rho": r, "n_eff": 1 + (n - 1) * (1 - r)})
    return pd.DataFrame(rows)


def n_effective(scenario: str = "rho_0.8", include_prior: bool = False, rho_gt: float | None = None) -> float:
    t = table(rho_gt)
    n = t[t.escenario == scenario].n_eff.sum()
    return n + (lib.PRIOR_TRIALS if include_prior else 0)


if __name__ == "__main__":
    rg = rho_gt_grid()
    print("rho medio grilla GT:", round(rg, 3))
    t = table(rg)
    print(t.pivot_table(index="familia", columns="escenario", values="n_eff").round(1))
    print("N bruto alpha:", int(t.drop_duplicates("familia").n_bruto.sum()))
    for esc in ("rho_0.5", "rho_0.8", "rho_0.95"):
        print(esc, "N_eff:", round(n_effective(esc, rho_gt=rg), 1), "con previas 900:",
              round(n_effective(esc, True, rg), 1))
    v = sharpe_var()
    print("varianza Sharpe entre pruebas (anual):", round(v, 4), "desvío:", round(v ** 0.5, 3))
    json.dump({"rho_gt": rg, "var_sr_annual": v, "n_eff": {e: n_effective(e, rho_gt=rg) for e in
               ("rho_0.5", "rho_0.8", "rho_0.95")}}, open(os.path.join(lib.RES, "trials.json"), "w"), indent=1)
