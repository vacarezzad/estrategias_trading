"""Pedido de Diego: ya tiene SPY y QQQ; ¿cuándo conviene sumar apalancamiento (SPXL / TQQQ) encima?

Base 1x siempre invertido (no vende sus tenencias). Overlay: sube a L (1,25x / 1,5x) reemplazando parte del ETF por su
versión 3x cuando se cumple una condición evaluada a fin de mes; ejecución al cierre del día hábil siguiente; 1,14%
por lado sobre lo operado. 3x sintético (3r − 2·tasa − 2,2%/año) hasta que existen SPXL (2008-11) y TQQQ (2010-02).
Además: retorno y Sharpe del mes siguiente según régimen (¿en qué momentos rinde más estar expuesto?).
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402
from alpha.exp_apalancado import simulate  # noqa: E402

OUT = os.path.join(lib.RES, "overlay")
os.makedirs(OUT, exist_ok=True)
LEV = {"SPY": "SPXL", "QQQ": "TQQQ"}


def inputs(tk):
    P = lib.px("adjclose")
    s = P[tk].dropna()
    irx = lib.px("close")["^IRX"].reindex(s.index).ffill() / 100 / 252
    r = s.pct_change().fillna(0)
    r3 = 3 * r - 2 * irx - 0.022 / 252
    s3 = P[LEV[tk]].reindex(s.index)
    first = s3.first_valid_index()
    r3 = r3.where(r3.index <= first, s3.pct_change(fill_method=None)).fillna(0)
    cash = (irx - 0.01 / 252).clip(lower=0)
    return r, r3, cash


def conditions(r: pd.Series) -> dict[str, pd.Series]:
    px = (1 + r).cumprod()
    m = px.resample("ME").last()
    un = lib.fred()["UNRATE"].reindex(m.index).shift(1)
    trend = m > m.rolling(10).mean()
    emp_ok = un <= un.rolling(12).mean()
    vol1 = r.rolling(21).std().resample("ME").last() * np.sqrt(252)
    volmed = vol1.rolling(60, min_periods=36).median()
    lowvol = vol1 < volmed
    dd = m / m.cummax() - 1
    dip = (dd < -0.15) & emp_ok  # caída fuerte sin deterioro del empleo
    dip12 = dip.astype(float).rolling(12, min_periods=1).max().astype(bool)  # mantener 12 meses
    return {
        "siempre": pd.Series(True, index=m.index),
        "tendencia_alcista": trend,
        "empleo_sano": emp_ok,
        "GT_sin_riesgo": trend | emp_ok,
        "tendencia_y_empleo": trend & emp_ok,
        "tendencia_y_baja_vol": trend & lowvol,
        "baja_vol": lowvol,
        "caida15_sin_recesion_12m": dip12,
    }


def regime_table(tk, r, conds):
    m = (1 + r).resample("ME").prod() - 1
    fwd = m.shift(-1)
    rows = []
    for k, c in conds.items():
        if k == "siempre":
            continue
        for val in (True, False):
            x = fwd[c.reindex(fwd.index).fillna(False) == val].dropna()
            x = x.loc["2000-01-01":]
            rows.append({"activo": tk, "condicion": k, "estado": "sí" if val else "no", "meses": len(x),
                         "ret_mes_medio": x.mean(), "vol_anual": x.std() * np.sqrt(12),
                         "sharpe_aprox": x.mean() / x.std() * np.sqrt(12) if len(x) > 3 else np.nan,
                         "pct_meses_pos": (x > 0).mean()})
    return rows


def main():
    rows, reg = [], []
    for tk, start in (("SPY", "2000-01-01"), ("QQQ", "2000-01-01")):
        r, r3, cash = inputs(tk)
        conds = conditions(r)
        reg += regime_table(tk, r, conds)
        for L in (1.25, 1.5):
            for k, c in conds.items():
                E = c.astype(float).fillna(0) * (L - 1) + 1
                out, to = simulate(E, r, r3, cash)
                for lab, a in (("2000-2026", start), ("2010-2026", "2010-01-01"), ("10a", "2016-12-01"),
                               ("5a", "2021-12-01")):
                    o = out.loc[a:]
                    b = r.loc[o.index]
                    mt = lib.metrics(o, b, cash.reindex(o.index))
                    rows.append({"activo": tk, "L": L, "condicion": k, "periodo": lab, "cagr": mt["cagr"],
                                 "bh_cagr": mt["bench_cagr"], "exceso": mt["exceso_cagr"], "sharpe": mt["sharpe"],
                                 "mdd": mt["mdd"], "bh_mdd": lib.metrics(b, None, None)["mdd"],
                                 "pct_apalancado": c.reindex(pd.date_range(a, o.index[-1], freq="ME")).mean(),
                                 "turnover": to})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "overlay.csv"), index=False)
    pd.DataFrame(reg).to_csv(os.path.join(OUT, "regimenes.csv"), index=False)
    lib.count_trials("overlay", df[df.periodo == "2000-2026"].shape[0])
    # estado hoy
    hoy = {}
    for tk in ("SPY", "QQQ"):
        r, _, _ = inputs(tk)
        hoy[tk] = {k: bool(v.dropna().iloc[-1]) for k, v in conditions(r).items()}
    return df, pd.DataFrame(reg), hoy


if __name__ == "__main__":
    df, reg, hoy = main()
    pd.set_option("display.width", 250)
    for tk in ("SPY", "QQQ"):
        d = df[(df.activo == tk) & (df.L == 1.5)].pivot_table(index="condicion", columns="periodo",
                                                               values=["exceso"]).round(3)
        x = df[(df.activo == tk) & (df.L == 1.5) & (df.periodo == "2000-2026")].set_index("condicion")[
            ["cagr", "bh_cagr", "sharpe", "mdd", "bh_mdd", "pct_apalancado", "turnover"]].round(3)
        print(tk, "\n", pd.concat([x, d], axis=1).to_string())
    print(reg.round(4).to_string())
    print(hoy)
