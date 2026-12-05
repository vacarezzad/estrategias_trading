"""Fase 1.5, H3: CALIDAD + SORPRESAS DE GANANCIAS + MOMENTUM en CEDEARs (universo U1 = S&P 500 PIT ∩ CEDEAR).

Datos de ganancias: yfinance get_earnings_dates (consenso de EPS previo al anuncio y EPS reportado, por trimestre).
  - Es point-in-time en lo esencial: el consenso es el que había antes del anuncio y la señal usa solo anuncios
    con fecha <= fin de mes - 1 día. Riesgo residual: EPS reportado podría estar re-expresado.
  - NO hay historial point-in-time de REVISIONES del consenso (eso requiere I/B/E/S o Zacks, pagos). No se
    sustituye con datos actuales. Lo que se prueba es la sorpresa (proxy clásico de PEAD) y su persistencia.
Calidad: EDGAR point-in-time (GP/A, ROIC), disponible desde 2011. Momentum: 12-1 meses.
Períodos: 2003-2026 (sorpresa + momentum) y 2011-2026 (combinación completa). IS hasta 2018, OOS 2019+.
Benchmarks: EW U1 (mismo universo, mismo rebalanceo) y SPY. Costos: acción líquida, escenario base y conservador.
Ablación: cada componente solo, de a pares y los tres.
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, exp_fund, lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "earnings")
os.makedirs(OUT, exist_ok=True)
MID = "2018-12-31"


def earnings_panels(me: pd.DatetimeIndex, cols) -> dict[str, pd.DataFrame]:
    e = pd.concat([pd.read_parquet(os.path.join(lib.DATA, f)) for f in ("earnings_1.parquet", "earnings_2.parquet")
                   if os.path.exists(os.path.join(lib.DATA, f))])
    e["date"] = pd.to_datetime(e["date"]).dt.tz_localize(None).dt.normalize()
    e = e.dropna(subset=["eps_est", "eps_rep"]).drop_duplicates(["ticker", "date"]).sort_values("date")
    # sorpresa estandarizada por el nivel del consenso (acotada) y signo
    e["s"] = ((e.eps_rep - e.eps_est) / e.eps_est.abs().clip(lower=0.05)).clip(-1, 1)
    out = {k: pd.DataFrame(np.nan, index=me, columns=cols) for k in ("surp", "surp2", "beats4", "cobertura")}
    for t, d in e.groupby("ticker"):
        if t not in out["surp"].columns:
            continue
        d = d.set_index("date")
        for i, m in enumerate(me):
            past = d.loc[: m - pd.Timedelta(days=1)]
            if past.empty:
                continue
            age = (m - past.index[-1]).days
            if age <= 100:
                out["surp"].iat[i, out["surp"].columns.get_loc(t)] = past.s.iloc[-1]
            last2 = past[past.index >= m - pd.Timedelta(days=200)].s.tail(2)
            if len(last2):
                out["surp2"].iat[i, out["surp2"].columns.get_loc(t)] = last2.mean()
            last4 = past[past.index >= m - pd.Timedelta(days=380)].s.tail(4)
            if len(last4) >= 3:
                out["beats4"].iat[i, out["beats4"].columns.get_loc(t)] = (last4 > 0).mean() + 0.1 * last4.mean()
    return out


def score(parts: dict, panels: dict, elig: pd.DataFrame) -> pd.DataFrame:
    """Promedio de rankings percentiles; un faltante cuenta como neutro (0,5) para no castigar sin dato."""
    tot = None
    wsum = sum(parts.values())
    for k, w in parts.items():
        x = panels[k].reindex(index=elig.index, columns=elig.columns).where(elig)
        r = x.rank(axis=1, pct=True).where(elig).fillna(0.5).where(elig)
        tot = r * w if tot is None else tot + r * w
    return tot / wsum


def main():
    S, me11, F, G, mcap = exp_fund.build()
    me = S["me"][S["me"] >= pd.Timestamp("2002-06-30")]
    el = S["elig_ced"].reindex(me)
    E = earnings_panels(me, S["cols"])
    cov = (E["surp"].where(el).notna().sum(axis=1) / el.sum(axis=1))
    cov.to_csv(os.path.join(OUT, "cobertura_sorpresa.csv"))
    print("cobertura sorpresa U1 por año:", cov.groupby(cov.index.year).mean().round(2).to_dict())
    panels = {**E, "mom12_1": S["sig"]["mom12_1"].reindex(me), "mom6_1": S["sig"]["mom6_1"].reindex(me),
              "gpa": G["gpa"].reindex(me), "roic": G["roic"].reindex(me)}
    H = {
        "S sorpresa": {"surp": 1},
        "S sorpresa 2 trim": {"surp2": 1},
        "S constancia 4 trim": {"beats4": 1},
        "M momentum 12-1": {"mom12_1": 1},
        "Q calidad": {"gpa": 1, "roic": 1},
        "S+M": {"surp2": 1, "mom12_1": 1},
        "Q+M": {"gpa": 0.5, "roic": 0.5, "mom12_1": 1},
        "Q+S": {"gpa": 0.5, "roic": 0.5, "surp2": 1},
        "Q+S+M (principal)": {"gpa": 0.5, "roic": 0.5, "surp2": 1, "mom12_1": 1},
        "Q+S+M con constancia": {"gpa": 0.5, "roic": 0.5, "beats4": 1, "mom12_1": 1},
    }
    rows = []
    c_base = costs.per_side("accion_liquida")
    for (h, parts), k, every, period in itertools.product(H.items(), (10, 20), (1, 3), ("2003", "2011")):
        if period == "2003" and any(p in parts for p in ("gpa", "roic")):
            continue
        start = "2003-07-01" if period == "2003" else "2011-07-01"
        sc = score(parts, panels, el)
        for scen in ("base", "conservador"):
            if scen == "conservador" and not (k == 10 and every == 3):
                continue
            c = costs.per_side("accion_liquida", scen)
            bt = se.run_topk(sc, k=k, every=every, buffer=k // 2, ced=True, start=start, cost=c)
            ew = se.ew_universe(every, ced=True, start=start, cost=c)
            row = {"hipotesis": h, "k": k, "every": every, "desde": period, "costos": scen,
                   "turnover": bt.turnover, "costo_anual": bt.cost_drag}
            for lab, a_, z_ in (("full", start, None), ("is", start, MID), ("oos", "2019-01-01", None)):
                m = se.summarize(bt, h, a_, z_)
                mw = se.summarize(ew, "EW", a_, z_)
                row[f"{lab}_cagr"] = m["cagr"]
                row[f"{lab}_vs_spy"] = m["exceso_cagr"]
                row[f"{lab}_vs_ew"] = m["cagr"] - mw["cagr"]
                row[f"{lab}_sharpe"] = m["sharpe"]
                row[f"{lab}_mdd"] = m["mdd"]
            r = bt.daily.loc[start:].iloc[1:]
            rw = ew.daily.reindex(r.index).fillna(0)
            rm, wm = (1 + r).resample("ME").prod() - 1, (1 + rw).resample("ME").prod() - 1
            row["p_vs_ew"] = lib.block_bootstrap_excess(rm, wm, n_boot=500)["boot_p_no_supera"]
            row["ew_cagr"] = se.summarize(ew, "EW", start)["cagr"]
            rows.append(row)
        print(h, k, every, period, f"{rows[-1]['full_vs_ew']:+.3f}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("earnings_qsm", len(df))
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    df = main()
    b = df[df.costos == "base"]
    print(b.groupby(["desde", "hipotesis"])[["full_vs_ew", "is_vs_ew", "oos_vs_ew", "full_vs_spy", "p_vs_ew",
                                              "full_mdd", "turnover"]].median().round(3).to_string())
