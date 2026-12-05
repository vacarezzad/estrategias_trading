"""Etapa D: exposición dinámica con apalancamiento moderado (SPY + SPXL) gobernada por señales de riesgo.

Idea (Asness/Frazzini "leverage aversion"; Moreira-Muir; growth-trend timing): las reglas macro/tendencia no suben
el CAGR pero sí el Sharpe y bajan el drawdown. Con un instrumento 3x disponible como CEDEAR (SPXL), ese Sharpe
extra se puede convertir en más riqueza que SPY con un drawdown parecido al de SPY.

Simulación diaria 1955-2026 con datos SIN sesgo (mercado CRSP de Ken French + T-bill):
- 3x sintético diario = 3·r_m − 2·rf − 2,2%/año (gastos + spread de swap, calibrado vs SPXL/UPRO 2008-2026).
- Exposición objetivo E decidida a fin de mes con datos publicados; E = w_spy + 3·w_3x, w_spy + w_3x + w_cash = 1.
- Pesos derivan entre fines de mes; costo 1,14% por lado sobre |Δw| en cada rebalanceo.
- Liquidez: T-bill − 1 pp.
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

OUT = os.path.join(lib.RES, "apalancado")
os.makedirs(OUT, exist_ok=True)
FEE3 = 0.022


def daily_data():
    d = lib.french_main("F-F_Research_Data_Factors_daily")
    m = d["Mkt-RF"] + d["RF"]
    rf = d["RF"]
    r3 = 3 * m - 2 * rf - FEE3 / 252
    cash = (rf - 0.01 / 252).clip(lower=0)
    return m, r3, cash, rf


def simulate(E: pd.Series, m, r3, cash, cost=lib.COST, rebalance_band=0.0):
    """E: exposición objetivo por fin de mes (índice mensual). Devuelve retornos diarios netos y turnover anual."""
    idx = m.index
    me = lib.month_ends(idx)
    Ed = E.reindex(me).ffill()
    tgt_by_day = {}
    for d, e in Ed.items():
        if np.isnan(e):
            continue
        k = idx.searchsorted(d) + 1  # ejecuta al cierre del día hábil siguiente
        if k < len(idx):
            e = float(np.clip(e, 0, 3))
            if e <= 1:
                tgt_by_day[k] = np.array([e, 0.0])
            else:
                w3 = (e - 1) / 2
                tgt_by_day[k] = np.array([1 - w3, w3])
    mv, r3v, cv = m.values, r3.values, cash.values
    w = np.zeros(2)
    c = 1.0
    out = np.zeros(len(idx))
    turn = 0.0
    for t in range(len(idx)):
        if t > 0:
            rr = np.array([mv[t], r3v[t]])
            port = w @ rr + c * cv[t]
            out[t] = port
            tot = 1 + port
            w = w * (1 + rr) / tot
            c = c * (1 + cv[t]) / tot
        if t in tgt_by_day:
            tg = tgt_by_day[t]
            e_now = w[0] + 3 * w[1]
            e_tg = tg[0] + 3 * tg[1]
            if abs(e_now - e_tg) >= rebalance_band or t == min(tgt_by_day):
                dwv = np.abs(tg - w)
                dw = dwv.sum()
                cvec = np.array(cost, dtype=float) if np.ndim(cost) else np.array([cost, cost], dtype=float)
                out[t] = (1 + out[t]) * (1 - float(cvec @ dwv)) - 1
                turn += dw / 2
                w = tg.copy()
                c = 1 - w.sum()
    return pd.Series(out, idx), turn / (len(idx) / 252)


def signals():
    f = lib.fred()
    ff = lib.french_main("F-F_Research_Data_Factors")
    mkt = ff["Mkt-RF"] + ff["RF"]
    lvl = (1 + mkt).cumprod()
    idx = mkt.index
    trend_up = lvl > lvl.rolling(10).mean()
    un = f["UNRATE"].reindex(idx).shift(1)
    un_up = un > un.rolling(12).mean()
    curve = (f["GS10"] - f["TB3MS"]).reindex(idx)
    inv18 = (curve < 0).rolling(18).max().astype(bool)
    d = lib.french_main("F-F_Research_Data_Factors_daily")
    md = d["Mkt-RF"] + d["RF"]
    rv1 = np.sqrt((md ** 2).resample("ME").sum() * 12).reindex(idx)  # vol realizada del mes, anualizada
    rv3 = np.sqrt((md ** 2).rolling(63).sum().resample("ME").last() * 4).reindex(idx)
    gt_off = (~trend_up) & un_up                       # growth-trend: fuera solo si tendencia y desempleo empeoran
    ct_off = (~trend_up) & inv18                       # curva invertida (18m) + tendencia bajista
    return {"trend_up": trend_up, "gt_off": gt_off, "ct_off": ct_off, "rv1": rv1, "rv3": rv3}


def main():
    m, r3, cash, rf = daily_data()
    S = signals()
    start = "1955-01-01"
    bench = m.loc[start:]
    rows, series = [], {}

    def evaluate(name, E, fam, params):
        r, to = simulate(E, m, r3, cash)
        r = r.loc[start:]
        mm = lib.metrics(r, bench, rf)
        row = {"nombre": name, "familia": fam, **params, "cagr": mm["cagr"], "mkt_cagr": mm["bench_cagr"],
               "exceso": mm["exceso_cagr"], "sharpe": mm["sharpe"], "mdd": mm["mdd"], "vol": mm["vol"],
               "beta": mm["beta"], "turnover": to, "expo_media": E.loc[start:].mean()}
        for a, z in (("1955", "1979"), ("1980", "1999"), ("2000", "2026"), ("2010", "2026")):
            x = lib.metrics(r.loc[a:z], bench.loc[a:z], rf)
            row[f"exc_{a}_{z[-2:]}"] = x["exceso_cagr"]
            row[f"mdd_{a}_{z[-2:]}"] = x["mdd"]
        end = r.index[-1]
        for y in (5, 10, 20):
            x = lib.metrics(r.loc[end - pd.DateOffset(years=y):], bench.loc[end - pd.DateOffset(years=y):], rf)
            row[f"exc_{y}a"] = x["exceso_cagr"]
        mr = (1 + r).resample("ME").prod() - 1
        mb = (1 + bench).resample("ME").prod() - 1
        row.update(lib.rolling_win(mr, mb, 10, ppy=12))
        row.update(lib.rolling_win(mr, mb, 20, ppy=12))
        rows.append(row)
        series[name] = r
        return row

    idx = S["trend_up"].index
    one = pd.Series(1.0, idx)
    for L in (1.0, 1.25, 1.5):
        evaluate(f"fijo_{L}x", one * L, "fijo", {"L": L, "off": np.nan})
    # exposición L cuando no hay señal de riesgo, `off` cuando la hay
    for rule, L, off in itertools.product(("gt_off", "ct_off", "trend"), (1.25, 1.5, 2.0), (0.0, 0.5, 1.0)):
        sig_off = (~S["trend_up"]) if rule == "trend" else S[rule]
        E = one * L
        E[sig_off.reindex(idx).fillna(False)] = off
        evaluate(f"{rule}_L{L}_off{off}", E, "regla", {"L": L, "off": off, "regla": rule})
    # targeting de volatilidad (sin regla macro): E = min(cap, objetivo / vol realizada)
    for tv, cap, src in itertools.product((0.12, 0.15, 0.18), (1.5, 2.0), ("rv1", "rv3")):
        E = (tv / S[src]).clip(0, cap)
        evaluate(f"voltgt_{int(tv * 100)}_cap{cap}_{src}", E, "voltarget", {"L": cap, "tv": tv, "src": src})
    # combinada: vol target + growth-trend
    for tv, cap in itertools.product((0.15, 0.18), (1.5, 2.0)):
        E = (tv / S["rv3"]).clip(0, cap)
        E[S["gt_off"].reindex(idx).fillna(False)] = E[S["gt_off"].reindex(idx).fillna(False)].clip(upper=0.5)
        evaluate(f"voltgt{int(tv * 100)}_cap{cap}_gt", E, "combo", {"L": cap, "tv": tv})
    lib.count_trials("D_apalancado", len(rows))
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "resumen.csv"), index=False)
    pd.DataFrame(series).resample("ME").apply(lambda x: (1 + x).prod() - 1).to_csv(os.path.join(OUT, "series_mensuales.csv"))
    pd.set_option("display.width", 300)
    cols = ["nombre", "cagr", "mkt_cagr", "exceso", "sharpe", "mdd", "turnover", "expo_media", "exc_1955_79",
            "exc_1980_99", "exc_2000_26", "exc_2010_26", "mdd_2000_26", "exc_10a", "roll10_win", "roll20_win"]
    print(res.sort_values("sharpe", ascending=False)[cols].round(3).to_string())


if __name__ == "__main__":
    main()
