"""Fase 2: validación cross-market de las reglas CONGELADAS (alpha/fase2_spec.py), sin reoptimizar nada.

Por mercado: índice accionario local (yfinance, diario, moneda local; precio salvo el DAX, que es de retorno
total), desempleo local armonizado (OECD; Reino Unido también ONS) y tasa de corto plazo local (OECD) para la
liquidez y la financiación del 3x sintético. Si falta la tasa local, se usa 0 (se indica).
Rezago de publicación del desempleo (dato vigente a fin de mes t): 1 mes en Canadá y Australia, 2 en el resto.
Es un ajuste de disponibilidad del dato, no un parámetro de la estrategia.
Benchmarks: buy & hold del índice y exposición media constante (mismo motor, costos y liquidez).
Test conjunto: promedio entre mercados de las diferencias logarítmicas mensuales, bootstrap por bloques
emparejado en el calendario (preserva la correlación entre mercados).
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, inference as inf, lib  # noqa: E402
from alpha import fase2_spec as spec  # noqa: E402
from alpha.exp_apalancado import simulate  # noqa: E402

D = os.path.join(lib.DATA, "intl")
OUT = os.path.join(lib.RES, "fase2")
FEE3 = 0.022
MARKETS = {  # índice, código OECD, rezago de publicación (meses)
    "Japón (Nikkei 225)": ("^N225", "JPN", 2),
    "Reino Unido (FTSE 100)": ("^FTSE", "GBR", 2),
    "Alemania (DAX, retorno total)": ("^GDAXI", "DEU", 2),
    "Francia (CAC 40)": ("^FCHI", "FRA", 2),
    "Canadá (S&P/TSX)": ("^GSPTSE", "CAN", 1),
    "Australia (S&P/ASX 200)": ("^AXJO", "AUS", 1),
    "Zona euro (Euro Stoxx 50)": ("^STOXX50E", "EA", 2),
    "Corea (KOSPI)": ("^KS11", "KOR", 2),
    "Países Bajos (AEX)": ("^AEX", "NLD", 2),
    "España (IBEX 35)": ("^IBEX", "ESP", 2),
}


FRENCH_MK = {  # mercado regional de Ken French: retorno total en USD (inversor en dólares, liquidez = T-bill EE.UU.)
    "Europa desarrollada (Ken French, USD, retorno total)": ("Europe_3_Factors_Daily", "EA", 2),
    "Japón (Ken French, USD, retorno total)": ("Japan_3_Factors_Daily", "JPN", 2),
}


def french_daily(name):
    rows = []
    for line in open(os.path.join(D, "french", name + ".csv")):
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 5 and len(p[0]) == 8 and p[0].isdigit():
            rows.append((pd.Timestamp(p[0]), float(p[1]), float(p[-1])))
        elif rows and not (len(p[0]) == 8 and p[0].isdigit()) and len(rows) > 100:
            break
    df = pd.DataFrame(rows, columns=["t", "mktrf", "rf"]).set_index("t") / 100
    return df.mktrf + df.rf, df.rf


def oecd_unemployment() -> pd.DataFrame:
    f = os.path.join(D, "oecd_une_m.csv")
    df = pd.read_csv(f)
    area = "REF_AREA"
    if "ADJUSTMENT" in df.columns and (df.ADJUSTMENT == "Y").any():
        df = df[df.ADJUSTMENT == "Y"]
    if "TRANSFORMATION" in df.columns and (df.TRANSFORMATION == "_Z").any():
        df = df[df.TRANSFORMATION == "_Z"]
    df = df[df.TIME_PERIOD.astype(str).str.match(r"^\d{4}-\d{2}$")]
    df["t"] = pd.PeriodIndex(df.TIME_PERIOD, freq="M").to_timestamp("M")
    W = df.pivot_table(index="t", columns=area, values="OBS_VALUE", aggfunc="first")
    return W


def ons_uk() -> pd.Series | None:
    f = os.path.join(D, "ons_mgsx.csv")
    if not os.path.exists(f):
        return None
    x = pd.read_csv(f, header=None, names=["t", "v"])
    x = x[x.t.astype(str).str.match(r"^\d{4} [A-Z]{3}$")]
    x.index = pd.to_datetime(x.t, format="%Y %b") + pd.offsets.MonthEnd(0)
    return pd.to_numeric(x.v, errors="coerce")


def short_rates() -> pd.DataFrame | None:
    f = os.path.join(D, "oecd_tasas_corto.csv")
    if not os.path.exists(f):
        return None
    df = pd.read_csv(f)
    df = df[df.TIME_PERIOD.astype(str).str.match(r"^\d{4}-\d{2}$")]
    df["t"] = pd.PeriodIndex(df.TIME_PERIOD, freq="M").to_timestamp("M")
    pref = df[df.MEASURE.astype(str).str.contains("IR3TIB")]
    W = pref.pivot_table(index="t", columns="REF_AREA", values="OBS_VALUE", aggfunc="first")
    alt = df[~df.MEASURE.astype(str).str.contains("IR3TIB")].pivot_table(index="t", columns="REF_AREA",
                                                                          values="OBS_VALUE", aggfunc="first")
    return W.combine_first(alt)


def market_inputs(ticker, area, lag, P, U, Rt, uk=None):
    px_ = P[ticker].dropna()
    px_ = px_[px_ > 0]
    r = px_.pct_change().dropna()
    r = r[(r.abs() < 0.5)]  # protección contra errores de datos
    un = uk if (area == "GBR" and uk is not None and uk.notna().sum() > 0) else (U[area] if area in U else None)
    if un is None or un.dropna().empty:
        return None
    un = un.dropna()
    un_known = un.copy()
    un_known.index = un_known.index + pd.offsets.MonthEnd(lag)
    if Rt is not None and area in Rt.columns:
        rate = (Rt[area] / 100).reindex(pd.date_range(r.index[0], r.index[-1], freq="ME")).ffill()
        rf = rate.reindex(r.index, method="ffill").fillna(0) / 252
        rf_src = "OECD"
    else:
        rf = pd.Series(0.0, index=r.index)
        rf_src = "0 (sin dato)"
    r3 = 3 * r - 2 * rf - FEE3 / 252
    cash = (rf - 0.01 / 252).clip(lower=0)
    level = (1 + r).cumprod().resample("ME").last()
    return r, r3, cash, rf, level, un_known, rf_src


def main(n_boot=4000):
    P = pd.read_parquet(os.path.join(D, "px_adjclose.parquet"))
    P.index = pd.to_datetime(P.index).tz_localize(None)
    U = oecd_unemployment()
    Rt = short_rates()
    uk = ons_uk()
    c = (costs.per_side("etf_liquido"), costs.per_side("iliquido"))
    rows, tests, diffs = [], [], {}
    sources = [(mk, "yf", v) for mk, v in MARKETS.items()] + [(mk, "french", v) for mk, v in FRENCH_MK.items()]
    for mk, kind, (tk, area, lag) in sources:
        if kind == "yf":
            if tk not in P.columns:
                continue
            x = market_inputs(tk, area, lag, P, U, Rt, uk)
        else:
            if not os.path.exists(os.path.join(D, "french", tk + ".csv")) or area not in U:
                continue
            r, rf = french_daily(tk)
            un = U[area].dropna()
            un.index = un.index + pd.offsets.MonthEnd(lag)
            x = (r, 3 * r - 2 * rf - FEE3 / 252, (rf - 0.01 / 252).clip(lower=0), rf,
                 (1 + r).cumprod().resample("ME").last(), un, "T-bill EE.UU. (USD)")
        if x is None:
            print("sin desempleo", mk)
            continue
        r, r3, cash, rf, level, un_known, rf_src = x
        S = spec.signals(level, un_known.reindex(level.index))
        E = spec.exposures(S)
        if len(E) < 60:
            continue
        start = E.index[0] + pd.offsets.MonthBegin(1)
        a, z = start, pd.Timestamp("2026-11-30")
        bh = r.loc[a:z]
        for k in E.columns:
            out = simulate(E[k], r, r3, cash, cost=c)[0].loc[a:z]
            em = E[k].loc[a:z].mean()
            cte = simulate(pd.Series(em, index=E.index), r, r3, cash, cost=c)[0].loc[a:z]
            mt, mb, mc = lib.metrics(out, bh), lib.metrics(bh), lib.metrics(cte)
            row = {"mercado": mk, "estrategia": k, "desde": str(a.date()), "anios": len(bh) / 252, "tasa_local": rf_src,
                   "rezago_desempleo": lag, "expo_media": em, "cagr": mt["cagr"], "bh_cagr": mb["cagr"],
                   "cte_cagr": mc["cagr"], "dif_vs_bh": mt["cagr"] - mb["cagr"], "dif_vs_cte": mt["cagr"] - mc["cagr"],
                   "mdd": mt["mdd"], "bh_mdd": mb["mdd"], "cte_mdd": mc["mdd"],
                   "meses_peligro": int(S["peligro"].loc[a:z].sum()), "meses_panico": int(S["panico"].loc[a:z].sum())}
            om, bm, cm = inf.monthly(out), inf.monthly(bh), inf.monthly(cte)
            for bn, b in (("B&H", bm), ("Exposición constante", cm)):
                for blk in (12, 24):
                    t = inf.cagr_diff_test(om, b, block=blk, n_boot=n_boot)
                    tests.append({"mercado": mk, "estrategia": k, "benchmark": bn, **t})
                    if blk == 12:
                        row[f"p_{'bh' if bn == 'B&H' else 'cte'}"] = t["p_h0_sin_student"]
            diffs.setdefault(k, {})[mk] = np.log1p(om) - np.log1p(cm)
            rows.append(row)
        print(mk, "listo", flush=True)
    R, T = pd.DataFrame(rows), pd.DataFrame(tests)
    # test conjunto: promedio entre mercados disponibles en cada mes (excluye EE.UU.)
    pooled = []
    for k, dd in diffs.items():
        M = pd.DataFrame(dd)
        avg = M.mean(axis=1, skipna=True).dropna()
        avg = avg[M.notna().sum(axis=1).reindex(avg.index) >= 3]
        for blk in (12, 24):
            idx = inf.paired_blocks(len(avg), blk, n_boot)
            d = avg.values
            mb = (d - d.mean())[idx].mean(axis=1)
            pooled.append({"estrategia": k, "bloque": blk, "meses": len(d), "desde": str(avg.index[0].date()),
                           "dif_log_anual_media": d.mean() * 12, "p_h0": float((mb >= d.mean()).mean()),
                           "ic90_inf": float(np.quantile(d[idx].mean(axis=1), 0.05) * 12),
                           "ic90_sup": float(np.quantile(d[idx].mean(axis=1), 0.95) * 12),
                           "mercados_con_dif_pos": int((M.mean() > 0).sum()), "mercados": int(M.shape[1])})
    Pq = pd.DataFrame(pooled)
    R.to_csv(os.path.join(OUT, "intl_resultados.csv"), index=False)
    T.to_csv(os.path.join(OUT, "intl_tests.csv"), index=False)
    Pq.to_csv(os.path.join(OUT, "intl_conjunto.csv"), index=False)
    return R, T, Pq


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    R, T, Pq = main()
    print(R[["mercado", "estrategia", "desde", "tasa_local", "cagr", "bh_cagr", "cte_cagr", "dif_vs_cte", "p_cte",
             "mdd", "bh_mdd", "cte_mdd", "meses_peligro", "meses_panico"]].round(3).to_string())
    print(Pq.round(4).to_string())
