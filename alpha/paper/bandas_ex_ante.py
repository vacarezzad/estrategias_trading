"""Bandas ex ante para la revisión de 24 meses (calculadas ANTES de la primera ejecución, 2026-12-05/06).

Con las mismas reglas congeladas y la simulación histórica de fase 2 (escenario base de costos, desempleo revisado),
calcula la distribución de la diferencia de retorno acumulado en ventanas de 24 meses (inicio cada mes) entre cada
estrategia y (a) su exposición constante equivalente fijada ex ante, (b) SPY comprar y mantener.
Sirve para leer el resultado prospectivo: dice qué rango de diferencias era "normal" en la historia, no prueba nada.
Salida: alpha/paper/bandas_ex_ante.csv (se versiona y no se recalcula durante la evaluación).
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from alpha import exp_fase2 as X  # noqa: E402
from alpha import fase2_spec as spec  # noqa: E402
from alpha.paper import motor  # noqa: E402


def main():
    m, r3, cash, rf, level = X.build_inputs()
    un = X.unrate(False)
    S = spec.signals(level, un.reindex(level.index))
    E = spec.exposures(S)
    c = X.cost_pair("base")
    nav = {k: (1 + X.simulate(E[spec.NAMES[k]], m, r3, cash, cost=c)[0]).cumprod() for k in ("A", "B", "B2", "C")}
    for k, e in motor.EXPO_CTE.items():
        nav[f"CTE_{k}"] = (1 + X.simulate(pd.Series(e, index=E.index), m, r3, cash, cost=c)[0]).cumprod()
    nav["SPY"] = (1 + m).cumprod()
    M = pd.DataFrame(nav).resample("ME").last().dropna()
    R24 = M.shift(-24) / M - 1
    rows = []
    for per, (a, z) in {"1955-2026": ("1955-01-01", "2026-12-31"), "1993-2026": ("1993-02-01", "2026-12-31"),
                        "2008-2026": ("2008-11-01", "2026-12-31")}.items():
        W = R24.loc[a:z].dropna()
        for k in ("A", "B", "B2", "C"):
            for ref, col in (("constante", f"CTE_{k}"), ("SPY", "SPY")):
                d = (W[k] - W[col]) * 100
                q = np.percentile(d, [5, 10, 25, 50, 75, 90, 95])
                rows.append({"periodo": per, "estrategia": k, "contra": ref, "ventanas": len(d),
                             **{f"p{p}": v for p, v in zip((5, 10, 25, 50, 75, 90, 95), q)},
                             "media": d.mean(), "prob_positiva": (d > 0).mean()})
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(HERE, "bandas_ex_ante.csv"), index=False, float_format="%.3f")
    print(out.to_string())


if __name__ == "__main__":
    main()
