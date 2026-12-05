"""Fase 1.5, paso 7: comparación final de candidatas de exposición.

Por cada candidata (costos base, 1955-2026 CRSP + 3x sintético):
  - subperíodos 1955-1990 / 1991-2026 y décadas: exceso vs SPY y vs exposición media constante;
  - Sharpe deflactado (DSR) de los retornos ACTIVOS (estrategia − benchmark) con tres N de pruebas:
    familia de exposición (N_eff 28,6), todo alpha (N_eff central 425) y todo + 900 previas (1.325).
    El DSR se usa solo como control de sobreajuste del Sharpe activo, no para afirmar más patrimonio.
"""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402
from alpha.exp_apalancado import daily_data, simulate  # noqa: E402
from alpha.exp_revalidacion import signals, strategies  # noqa: E402

OUT = os.path.join(lib.RES, "seleccion")
os.makedirs(OUT, exist_ok=True)
CANDS = ["GT-L 1.5x/0.5x", "GT-L 1.25x/0.5x", "Pánico sin recesión +0,5x 12m", "Pánico +0,5x 12m con salida por peligro",
         "Combinado GT-L 1,25x + pánico 1,75x", "GT sin apalancar"]


def main():
    m, r3, cash, rf = daily_data()
    c = (costs.per_side("etf_liquido"), costs.per_side("iliquido"))
    lvl = (1 + m).cumprod().resample("ME").last()
    S = strategies(signals(lvl))
    tr = json.load(open(os.path.join(lib.RES, "trials.json")))
    var_sr = tr["var_sr_annual"]
    fam_n = 28.6
    n_glob = tr["n_eff"]["rho_0.8"]
    spy = m.loc["1955":]
    rows = []
    for name in CANDS:
        E = S[name]
        out, _ = simulate(E, m, r3, cash, cost=c)
        out = out.loc["1955":]
        oc, _ = simulate(pd.Series(E.loc["1955":].mean(), index=E.index), m, r3, cash, cost=c)
        oc = oc.loc["1955":]
        row = {"estrategia": name}
        for a, z in (("1955", "1990"), ("1991", "2026"), ("1955", "1974"), ("1975", "1994"), ("1995", "2009"),
                     ("2010", "2026")):
            row[f"vs_spy_{a}_{z}"] = lib.metrics(out.loc[a:z])["cagr"] - lib.metrics(spy.loc[a:z])["cagr"]
            row[f"vs_cte_{a}_{z}"] = lib.metrics(out.loc[a:z])["cagr"] - lib.metrics(oc.loc[a:z])["cagr"]
        rm = (1 + out).resample("ME").prod() - 1
        for bn, b in (("spy", spy), ("cte", oc)):
            bm = (1 + b).resample("ME").prod() - 1
            act = (rm - bm).dropna()
            for lab, n in (("familia", fam_n), ("global", n_glob), ("global_previas", n_glob + lib.PRIOR_TRIALS)):
                d = lib.deflated_sharpe(act, int(round(n)), var_sr, ppy=12)
                row[f"dsr_{bn}_{lab}"] = d.get("dsr") if isinstance(d, dict) else d
            row[f"ir_{bn}"] = act.mean() / act.std() * 12 ** 0.5
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "candidatas.csv"), index=False)
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    print(main().round(3).T.to_string())
