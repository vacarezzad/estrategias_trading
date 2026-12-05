"""Fase 1.5, H5: clasificación de regímenes, puntajes compuestos y promedios de modelos para la exposición al mercado.

1955-2026, CRSP diario + 3x sintético (SPXL), costos base, ejecución t+1, señales mensuales.
  R1) Regímenes (tendencia 10m × desempleo vs media 12m) con exposición aprendida walk-forward desde 1975:
      exposición = clip(μ_régimen / (γ σ²_régimen), 0, 2), con μ, σ² estimados solo con datos previos.
  R2) Voto compuesto de señales complementarias (tendencia, empleo, curva 10a-3m, inflación y tasas, CAPE):
      exposición fija según cantidad de votos (sin ajuste a los datos).
  R3) Promedio de modelos: promedio simple de las exposiciones de GT-L, pánico y R1.
Ablación de R2: con y sin cada señal.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402
from alpha.exp_apalancado import daily_data, simulate  # noqa: E402

OUT = os.path.join(lib.RES, "regimenes")
os.makedirs(OUT, exist_ok=True)


def monthly_signals(m, rf):
    lvl = (1 + m).cumprod().resample("ME").last()
    f = lib.fred().resample("ME").last().reindex(lvl.index)
    lag = f.shift(1)  # dato macro del mes anterior
    un = lag["UNRATE"]
    S = pd.DataFrame(index=lvl.index)
    S["tendencia"] = lvl > lvl.rolling(10).mean()
    S["empleo"] = un <= un.rolling(12).mean()
    S["curva"] = (lag["GS10"] - lag["TB3MS"]) > 0
    infl = lag["CPIAUCSL"].pct_change(12)
    S["inflacion"] = ~((infl > 0.04) & (lag["TB3MS"] > lag["TB3MS"].shift(12)))
    S["cape"] = lag["CAPE"] < lag["CAPE"].expanding(120).quantile(0.8)
    dd = lvl / lvl.cummax() - 1
    S["panico"] = ((dd <= -0.15) & S["empleo"]).astype(float).rolling(12, min_periods=1).max().astype(bool)
    mret = (1 + m).resample("ME").prod() - 1
    rfm = (1 + rf).resample("ME").prod() - 1
    return S, lvl, (mret - rfm)


def regime_wf(S, ex, gamma=3.0, start="1975-01-31"):
    reg = S["tendencia"].astype(int) * 2 + S["empleo"].astype(int)
    fwd = ex.shift(-1)  # retorno del mes siguiente a la señal
    E = pd.Series(1.0, index=S.index)
    for i, d in enumerate(S.index):
        if d < pd.Timestamp(start):
            continue
        past = pd.DataFrame({"r": reg.iloc[:i], "f": fwd.iloc[:i]}).dropna()
        past = past[past.index >= pd.Timestamp("1955-01-31")]
        x = past[past.r == reg.iloc[i]].f
        if len(x) < 24:
            continue
        E.iloc[i] = float(np.clip(x.mean() / (gamma * x.var()), 0, 2))
    return E


def votes(S, use):
    v = S[use].sum(axis=1)
    n = len(use)
    return 0.5 + v / n  # 0 votos -> 0,5x ; todos -> 1,5x


def evaluate(E, m, r3, cash, rf, c, start="1975-01-01"):
    out, to = simulate(E, m, r3, cash, cost=c)
    out = out.loc[start:]
    b = m.loc[start:]
    mt = lib.metrics(out, b, rf)
    em = E.loc[start:].mean()
    oc, _ = simulate(pd.Series(em, index=E.index), m, r3, cash, cost=c)
    oc = oc.loc[start:]
    rm, cm = (1 + out).resample("ME").prod() - 1, (1 + oc).resample("ME").prod() - 1
    bm = (1 + b).resample("ME").prod() - 1
    row = {"expo_media": em, "turnover": to, **{k: mt[k] for k in ("cagr", "exceso_cagr", "sharpe", "mdd", "calmar",
                                                                    "beta", "alpha")},
           "exceso_vs_expo_cte": mt["cagr"] - lib.metrics(oc)["cagr"], "mdd_expo_cte": lib.metrics(oc)["mdd"],
           "p_vs_spy": lib.block_bootstrap_excess(rm, bm, n_boot=800)["boot_p_no_supera"],
           "p_vs_expo_cte": lib.block_bootstrap_excess(rm, cm, n_boot=800)["boot_p_no_supera"]}
    for y in (5, 10, 20):
        s0 = out.index[-1] - pd.DateOffset(years=y)
        row[f"exc_{y}a"] = lib.metrics(out.loc[s0:], b.loc[s0:])["exceso_cagr"]
    row.update(lib.rolling_win(out, b, 10))
    return row


def main():
    m, r3, cash, rf = daily_data()
    c = (costs.per_side("etf_liquido"), costs.per_side("iliquido"))
    S, lvl, ex = monthly_signals(m, rf)
    one = pd.Series(1.0, index=S.index)
    gtl = one * 1.5
    gtl[(~S["tendencia"]) & (~S["empleo"])] = 0.5
    pan = one.copy()
    pan[S["panico"]] = 1.5
    models = {"GT-L 1,5x/0,5x (referencia)": gtl, "Pánico +0,5x (referencia)": pan}
    for g in (2.0, 3.0, 4.0):
        models[f"R1 regímenes walk-forward γ={g:g}"] = regime_wf(S, ex, g)
    allv = ["tendencia", "empleo", "curva", "inflacion", "cape"]
    models["R2 voto 5 señales"] = votes(S, allv)
    for drop in allv:
        models[f"  R2 sin {drop}"] = votes(S, [x for x in allv if x != drop])
    models["R2 voto tendencia+empleo"] = votes(S, ["tendencia", "empleo"])
    models["R3 promedio GT-L + pánico + R1(γ=3)"] = (gtl + pan + models["R1 regímenes walk-forward γ=3"]) / 3
    rows = []
    for name, E in models.items():
        rows.append({"modelo": name, **evaluate(E, m, r3, cash, rf, c)})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "modelos.csv"), index=False)
    lib.count_trials("regimenes", len(df))
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    print(main().round(3).to_string())
