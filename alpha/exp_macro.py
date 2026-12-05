"""Etapa A2: timing macro del mercado (Druckenmiller / Marks / Tudor Jones como hipótesis cuantificables).

Mercado = CRSP total (French), refugio = T-bill (RF) − 1 pp (la caución/MM en USD rinde menos). Mensual.
Rezagos de publicación (point-in-time aproximado): desempleo, producción industrial, payrolls, CPI: 1 mes;
spreads y tasas: promedio del mes, disponibles al cierre; CAPE: precio al cierre, earnings de Shiller (ya
rezagados en la serie). Costo por cambio de exposición: |Δw| × 1,14%.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

OUT = os.path.join(lib.RES, "macro")
os.makedirs(OUT, exist_ok=True)


def monthly_fred():
    f = lib.fred()
    m = f.resample("ME").mean()
    last = f.resample("ME").last()
    return m, last


def load_cape():
    return lib.fred()["CAPE"].dropna()


def _old_cape():
    p = os.path.join(lib.DATA, "shiller.xls")
    x = pd.read_excel(p, sheet_name="Data", skiprows=7)
    x = x[pd.to_numeric(x.iloc[:, 0], errors="coerce").notna()]
    d = x.iloc[:, 0].astype(float)
    yr = d.astype(int)
    mo = ((d - yr) * 100).round().astype(int).clip(1, 12)
    idx = pd.to_datetime(dict(year=yr, month=mo, day=1)) + pd.offsets.MonthEnd(0)
    cape_col = [c for c in x.columns if "CAPE" in str(c).upper()]
    cape = pd.to_numeric(x[cape_col[0]], errors="coerce") if cape_col else pd.to_numeric(x.iloc[:, 12], errors="coerce")
    return pd.Series(cape.values, index=idx).dropna()


def run_timing(w: pd.Series, mkt: pd.Series, cash: pd.Series, cost=lib.COST):
    """w: exposición decidida al cierre del mes t (aplica al retorno de t+1)."""
    w = w.reindex(mkt.index).ffill().fillna(1.0).clip(0, 1)
    wl = w.shift(1).fillna(1.0)
    turn = (w - w.shift(1)).abs().fillna(0)
    r = wl * mkt + (1 - wl) * cash - cost * turn.shift(1).fillna(0)
    return r, turn.sum() / (len(w) / 12)


def main():
    ff = lib.french_main("F-F_Research_Data_Factors")
    mkt = (ff["Mkt-RF"] + ff["RF"]).loc["1950":]
    rf = ff["RF"].loc["1950":]
    cash = (rf - 0.01 / 12).clip(lower=0)
    fm, fl = monthly_fred()
    idx = mkt.index
    lvl = (1 + mkt).cumprod()
    sma10 = lvl.rolling(10).mean()
    trend_dn = lvl < sma10
    un = fm["UNRATE"].reindex(idx).shift(1)
    un_up = un > un.rolling(12).mean()
    ip = fm["INDPRO"].reindex(idx).shift(1)
    ip_dn = ip.pct_change(12) < 0
    curve = (fm["GS10"] - fm["TB3MS"]).reindex(idx)
    baa = (fm["BAA"] - fm["GS10"]).reindex(idx)
    cpi = fm["CPIAUCSL"].reindex(idx).shift(1).pct_change(12)
    ff_rate = fm["FEDFUNDS"].reindex(idx)
    cape = load_cape()
    rules = {}
    rules["M01_trend10m"] = (~trend_dn).astype(float)
    rules["M02_growth_trend_unrate"] = (~(trend_dn & un_up)).astype(float)
    rules["M03_growth_trend_indpro"] = (~(trend_dn & ip_dn)).astype(float)
    rules["M04_unrate_only"] = (~un_up).astype(float)
    inv = curve < 0
    rules["M05_curve_inverted_out"] = (~inv).astype(float)
    # la inversión anticipa recesión con ~12 meses: salir entre 6 y 18 meses después de la primera inversión
    lead = inv.rolling(18).max().astype(bool) & ~inv.rolling(6).max().astype(bool)
    rules["M06_curve_lead_6_18"] = (~lead).astype(float)
    rules["M07_curve_and_trend"] = (~(inv.rolling(18).max().astype(bool) & trend_dn)).astype(float)
    sp_up = baa > baa.rolling(12).mean() + 0.25
    rules["M08_credit_widening"] = (~sp_up).astype(float)
    rules["M09_credit_and_trend"] = (~(sp_up & trend_dn)).astype(float)
    infl_hot = (cpi > 0.04) & (ff_rate > ff_rate.shift(12))
    rules["M10_inflation_tightening_half"] = 1 - 0.5 * infl_hot.astype(float)
    votes = un_up.astype(int) + sp_up.astype(int) + inv.rolling(18).max().fillna(0).astype(int) + trend_dn.astype(int)
    rules["M11_composite_votes"] = (1 - 0.25 * votes).clip(0, 1)
    rules["M12_composite_2plus_half"] = 1 - 0.5 * (votes >= 2).astype(float)
    if cape is not None:
        c = cape.reindex(idx).ffill()
        pct = c.expanding(120).rank(pct=True)
        rules["M13_cape_top_quartile_half"] = 1 - 0.5 * (pct > 0.75).astype(float)
        rules["M14_cape_linear"] = (1.25 - pct).clip(0.25, 1)
        rules["M15_cape_and_trend"] = (~((pct > 0.8) & trend_dn)).astype(float)
    # vol gestionada (Moreira & Muir 2017) sin apalancamiento: varianza realizada diaria del mes previo
    try:
        dd = lib.french_main("F-F_Research_Data_Factors_daily")
        md = dd["Mkt-RF"] + dd["RF"]
        rv = (md ** 2).resample("ME").sum().reindex(idx)
        tgt = rv.expanding(60).median()
        rules["M16_vol_managed_cap1"] = (tgt / rv).clip(0, 1)
        rules["M17_vol_managed_cap1_floor05"] = (tgt / rv).clip(0.5, 1)
    except Exception as e:  # noqa: BLE001
        print("sin diario", e)
    rows, series = [], {}
    for k, w in rules.items():
        r, to = run_timing(w, mkt, cash)
        r = r.loc["1955":]
        b = mkt.loc[r.index]
        m = lib.metrics(r, b, rf, ppy=12)
        row = {"regla": k, "cagr": m["cagr"], "mkt_cagr": m["bench_cagr"], "exceso": m["exceso_cagr"],
               "sharpe": m["sharpe"], "mkt_sharpe": lib.metrics(b, None, rf, ppy=12)["sharpe"], "mdd": m["mdd"],
               "mkt_mdd": lib.metrics(b, None, rf, ppy=12)["mdd"], "expo_media": w.reindex(r.index).mean(),
               "cambios_anio": to, "nw_t": lib.nw_tstat(r - b)}
        mm97 = lib.metrics(r.loc["1997":], b.loc["1997":], rf, ppy=12)
        row["exc_1997_26"] = mm97["exceso_cagr"]
        row["sharpe_1997_26"] = mm97["sharpe"]
        row["mdd_1997_26"] = mm97["mdd"]
        for a, z in (("1955", "1979"), ("1980", "1999"), ("2000", "2026")):
            row[f"exc_{a}_{z[-2:]}"] = lib.metrics(r.loc[a:z], b.loc[a:z], rf, ppy=12)["exceso_cagr"]
        end = r.index[-1]
        for y in (5, 10, 20):
            mm = lib.metrics(r.loc[end - pd.DateOffset(years=y):], b.loc[end - pd.DateOffset(years=y):], rf, ppy=12)
            row[f"exc_{y}a"] = mm["exceso_cagr"]
        row.update(lib.rolling_win(r, b, 10, ppy=12))
        rows.append(row)
        series[k] = r
    lib.count_trials("A2_macro", len(rules))
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "resumen.csv"), index=False)
    pd.DataFrame(series).to_csv(os.path.join(OUT, "series.csv"))
    pd.set_option("display.width", 250)
    print(res.round(3).to_string())


if __name__ == "__main__":
    main()
