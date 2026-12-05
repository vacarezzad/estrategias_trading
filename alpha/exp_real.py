"""Validación del candidato GT-L con instrumentos reales: SPY (dividendos reinvertidos) y SPXL.

- 1994-2026: SPY real; 3x sintético a partir de SPY: 3·r_SPY − 2·tasa corta (^IRX) − 2,2%/año.
- 2008-11 en adelante: SPXL real (precios ajustados) en lugar del sintético (comparación de ambos).
- Señal: tendencia = SPY > media de 10 cierres de fin de mes; desempleo (BLS/FRED) del mes anterior > su media de
  12 meses. Ejecución al cierre del día hábil siguiente al fin de mes. Costo 1,14% por lado.
Salida: tablas por horizonte (5/10/20 años y total) y curvas.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402
from alpha.exp_apalancado import simulate  # noqa: E402

OUT = os.path.join(lib.RES, "real")
os.makedirs(OUT, exist_ok=True)


def inputs(real_spxl: bool):
    P = lib.px("adjclose")
    spy = P["SPY"].dropna()
    irx = lib.px("close")["^IRX"].reindex(spy.index).ffill() / 100 / 252
    r = spy.pct_change().fillna(0)
    r3 = 3 * r - 2 * irx - 0.022 / 252
    if real_spxl:
        s3 = P["SPXL"].reindex(spy.index)
        rr = s3.pct_change(fill_method=None)
        first = s3.first_valid_index()
        r3 = r3.where(r3.index <= first, rr).fillna(0)
    cash = (irx - 0.01 / 252).clip(lower=0)
    return r, r3, cash, irx


def gt(spy_m: pd.Series, un_ma=12, tr_ma=10):
    un = lib.fred()["UNRATE"].reindex(spy_m.index).shift(1)
    trend_up = spy_m > spy_m.rolling(tr_ma).mean()
    return (~trend_up) & (un > un.rolling(un_ma).mean())


def main():
    rows = []
    curves = {}
    for real in (False, True):
        r, r3, cash, rf = inputs(real)
        spy_m = (1 + r).cumprod().resample("ME").last()
        off = gt(spy_m)
        for L, o in ((1.0, 0.0), (1.25, 0.5), (1.5, 0.5), (1.5, 0.25), (2.0, 0.5)):
            E = pd.Series(L, index=spy_m.index)
            E[off.fillna(False)] = o
            out, to = simulate(E, r, r3, cash)
            out = out.loc["1995-01-01":]
            name = f"GT_L{L}_off{o}" + ("_SPXLreal" if real else "_sint")
            curves[name] = out
            b = r.loc[out.index]
            end = out.index[-1]
            for lab, a in (("total_1995", out.index[0]), ("20a", end - pd.DateOffset(years=20)),
                           ("10a", end - pd.DateOffset(years=10)), ("5a", end - pd.DateOffset(years=5)),
                           ("desde_SPXL_2009", pd.Timestamp("2009-01-01"))):
                x = lib.metrics(out.loc[a:], b.loc[a:], rf)
                y = lib.metrics(b.loc[a:], None, rf)
                rows.append({"estrategia": name, "horizonte": lab, "cagr": x["cagr"], "spy_cagr": y["cagr"],
                             "exceso": x["exceso_cagr"], "sharpe": x["sharpe"], "spy_sharpe": y["sharpe"],
                             "sortino": x["sortino"], "spy_sortino": y["sortino"], "calmar": x["calmar"],
                             "spy_calmar": y["calmar"], "mdd": x["mdd"], "spy_mdd": y["mdd"], "vol": x["vol"],
                             "spy_vol": y["vol"], "beta": x["beta"], "alpha": x["alpha"], "te": x["te"], "ir": x["ir"],
                             "win_mes": x["win_mes"], "profit_factor": x["profit_factor"], "turnover": to,
                             "pct_tiempo_en_riesgo_reducido": float(off.loc[a:].mean())})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "horizontes.csv"), index=False)
    pd.DataFrame(curves).to_parquet(os.path.join(OUT, "curvas.parquet"))
    pd.set_option("display.width", 250)
    print(res[["estrategia", "horizonte", "cagr", "spy_cagr", "exceso", "sharpe", "spy_sharpe", "mdd", "spy_mdd",
               "beta", "turnover"]].round(3).to_string())
    # estado actual de la señal
    r, r3, cash, rf = inputs(True)
    spy_m = (1 + r).cumprod().resample("ME").last()
    un = lib.fred()["UNRATE"]
    print("Señal al último cierre de mes:", spy_m.index[-1].date(), "tendencia arriba:",
          bool(spy_m.iloc[-1] > spy_m.rolling(10).mean().iloc[-1]), "desempleo", un.dropna().iloc[-1],
          "media12", round(un.dropna().iloc[-12:].mean(), 2))


if __name__ == "__main__":
    main()
