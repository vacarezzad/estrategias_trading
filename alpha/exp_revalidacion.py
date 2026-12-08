"""Fase 1.5, pasos 3-4: revalidación de la familia de exposición dinámica con costos por escenario y benchmarks
equivalentes (auditoría E3).

Para cada estrategia se separan los tres objetivos:
  1) patrimonio final (CAGR / retorno acumulado; bootstrap H0: CAGR ≤ benchmark),
  2) retorno ajustado por riesgo (Sharpe, Sortino; Memmel H0: SR igual),
  3) drawdown con retorno competitivo (MDD, Calmar).
Benchmarks: SPY B&H; exposición constante = exposición media de la estrategia; beta equivalente; volatilidad
equivalente. Todos con los mismos instrumentos (SPY + 3x) y los mismos costos.
Períodos: 1955-2026 (CRSP + 3x sintético) y 1995-2026 (SPY real, SPXL real desde 2008-11).
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402
from alpha.exp_apalancado import daily_data, simulate  # noqa: E402
from alpha.exp_overlay import inputs as real_inputs  # noqa: E402
from alpha.exp_robustez import memmel  # noqa: E402

OUT = os.path.join(lib.RES, "revalidacion")
os.makedirs(OUT, exist_ok=True)


def signals(level_m: pd.Series):
    """level_m: nivel mensual (fin de mes) del mercado. Devuelve señales booleanas mensuales."""
    un = lib.fred()["UNRATE"].reindex(level_m.index).shift(1)
    emp_ok = un <= un.rolling(12).mean()
    trend = level_m > level_m.rolling(10).mean()
    danger = (~trend) & (~emp_ok)
    dd = level_m / level_m.cummax() - 1
    dip = ((dd <= -0.15) & emp_ok).astype(float).rolling(12, min_periods=1).max().astype(bool)
    return {"danger": danger, "dip": dip, "trend": trend, "emp_ok": emp_ok}


def strategies(sig):
    idx = sig["danger"].index
    one = pd.Series(1.0, index=idx)
    S = {}
    for L, off in ((1.25, 0.5), (1.5, 0.5)):
        e = one * L
        e[sig["danger"].fillna(False)] = off
        S[f"GT-L {L}x/{off}x"] = e
    e = one.copy()
    e[sig["danger"].fillna(False)] = 0.0
    S["GT sin apalancar"] = e
    e = one.copy()
    e[sig["dip"].fillna(False)] = 1.5
    S["Pánico sin recesión +0,5x 12m"] = e
    e = one.copy()
    e[sig["dip"].fillna(False)] = 1.5
    e[sig["danger"].fillna(False)] = 1.0
    S["Pánico +0,5x 12m con salida por peligro"] = e
    # candidata combinada (fase 1.5, ablación): 1,25x normal; 1,75x tras caída de 15% con empleo sano; 0,5x en peligro
    e = one * 1.25
    e[sig["dip"].fillna(False)] = 1.75
    e[sig["danger"].fillna(False)] = 0.5
    S["Combinado GT-L 1,25x + pánico 1,75x"] = e
    return S


def run_period(m, r3, cash, rf, start, label):
    rows = []
    lvl = (1 + m).cumprod().resample("ME").last()
    sig = signals(lvl)
    S = strategies(sig)
    series = {}
    for scen in ("optimista", "base", "conservador"):
        c = (costs.per_side("etf_liquido", scen), costs.per_side("iliquido", scen))
        r3s = r3 - costs.FIN_EXTRA_3X[scen] / 252
        bench = m.loc[start:].copy()
        bench.iloc[0] -= c[0]  # SPY B&H paga una entrada
        for name, E in S.items():
            out, to = simulate(E, m, r3s, cash, cost=c)
            out = out.loc[start:]
            mt = lib.metrics(out, bench, rf)
            Em = E.loc[start:].mean()
            beta, volr = mt["beta"], mt["vol"] / lib.metrics(bench, None, rf)["vol"]
            bm = {"SPY B&H": bench}
            for bn, lev in (("Exposición media constante", Em), ("Beta equivalente", beta),
                            ("Vol. equivalente", volr)):
                ob, _ = simulate(pd.Series(lev, index=E.index), m, r3s, cash, cost=c)
                bm[bn] = ob.loc[start:]
            row = {"periodo": label, "escenario": scen, "estrategia": name, "expo_media": Em, "turnover": to,
                   **{k: mt[k] for k in ("cagr", "ret_acum", "sharpe", "sortino", "calmar", "mdd", "vol", "beta",
                                         "alpha", "ir")}}
            rm = (1 + out).resample("ME").prod() - 1
            rfm = (1 + rf.loc[start:]).resample("ME").prod() - 1
            for bn, b in bm.items():
                mb = lib.metrics(b, None, rf)
                bmm = (1 + b).resample("ME").prod() - 1
                bs = lib.block_bootstrap_excess(rm, bmm, n_boot=1000)
                z, p = memmel(rm, bmm, rfm)
                rw = lib.rolling_win(out, b, 10)
                key = {"SPY B&H": "spy", "Exposición media constante": "expo", "Beta equivalente": "beta",
                       "Vol. equivalente": "vol"}[bn]
                row.update({f"{key}_cagr": mb["cagr"], f"{key}_sharpe": mb["sharpe"], f"{key}_mdd": mb["mdd"],
                            f"{key}_exceso": mt["cagr"] - mb["cagr"], f"{key}_p_patrimonio": bs["boot_p_no_supera"],
                            f"{key}_p_sharpe": p, f"{key}_roll10_gana": rw.get("roll10_win", np.nan)})
            for y in (5, 10, 20):
                s0 = out.index[-1] - pd.DateOffset(years=y)
                if out.index[0] <= s0:
                    a = lib.metrics(out.loc[s0:], bench.loc[s0:], rf)
                    row[f"exc_{y}a"] = a["exceso_cagr"]
                    row[f"mdd_{y}a"] = a["mdd"]
            rows.append(row)
            if scen == "base":
                series[name] = out
        if scen == "base":
            series["SPY B&H"] = bench
    return rows, series


def main():
    m, r3, cash, rf = daily_data()
    rows, s1 = run_period(m, r3, cash, rf, "1955-01-01", "1955-2026 (CRSP + 3x sintético)")
    r, r3r, cashr = real_inputs("SPY")
    irx = lib.px("close")["^IRX"].reindex(r.index).ffill() / 100 / 252
    rows2, s2 = run_period(r, r3r, cashr, irx, "1995-01-01", "1995-2026 (SPY real, SPXL real desde 2008)")
    df = pd.DataFrame(rows + rows2)
    df.to_csv(os.path.join(OUT, "exposicion_vs_benchmarks.csv"), index=False)
    pd.DataFrame(s2).to_parquet(os.path.join(OUT, "series_real_base.parquet"))
    lib.count_trials("revalidacion_expo", 6)
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    df = main()
    b = df[df.escenario == "base"]
    cols = ["periodo", "estrategia", "cagr", "spy_cagr", "expo_cagr", "beta_cagr", "vol_cagr", "sharpe", "spy_sharpe",
            "mdd", "spy_mdd", "expo_media", "spy_p_patrimonio", "expo_p_patrimonio", "beta_p_patrimonio",
            "vol_p_patrimonio", "spy_p_sharpe", "spy_roll10_gana", "expo_roll10_gana", "exc_5a", "exc_10a", "exc_20a"]
    print(b[cols].round(3).T.to_string())
    print(df.pivot_table(index=["periodo", "estrategia"], columns="escenario", values="spy_exceso").round(3))
