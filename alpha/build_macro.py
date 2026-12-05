"""Arma alpha/data/fred.csv (mensual, fin de mes) sin acceso directo a FRED desde la nube:
- UNRATE: BLS (LNS14000000) 1948-2017 + Supabase (FRED UNRATE) 1996+.
- GS10 y CPI: Shiller (1871-2023/09) + Supabase (DGS10, CPIAUCSL) después.
- TB3MS: T-bill de Ken French (RF mensual × 12).
- BAA, AAA, INDPRO, FEDFUNDS, T10Y3M, STLFSI4, ICSA, M2SL, WALCL, PAYEMS: Supabase (desde 1996).
- CAPE: Shiller, extendido después de 2023/09 con el S&P 500 (^GSPC) y E10 creciendo a su tasa de los 10 años previos.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

D = lib.DATA
b = pd.read_csv(os.path.join(D, "bls_unrate.csv"))
b.index = pd.to_datetime(dict(year=b.anio, month=b.mes, day=1)) + pd.offsets.MonthEnd(0)
b = b.sort_index()["valor"]
c = pd.read_csv(os.path.join(D, "cma_series_obs.csv"), parse_dates=["fecha"])
w = c.pivot_table(index="fecha", columns="series_key", values="value")
m = w.resample("ME").mean()
x = pd.read_excel(os.path.join(D, "shiller.xls"), sheet_name="Data", skiprows=7)
x = x[pd.to_numeric(x["Date"], errors="coerce").notna()]
dd = x["Date"].astype(float)
yr = dd.astype(int)
mo = ((dd - yr) * 100).round().astype(int).clip(1, 12)
x.index = pd.to_datetime(dict(year=yr, month=mo, day=1)) + pd.offsets.MonthEnd(0)
sh = x[["CPI", "Rate GS10", "CAPE", "P"]].apply(pd.to_numeric, errors="coerce")
ff = lib.french_main("F-F_Research_Data_Factors")
out = pd.DataFrame(index=pd.date_range("1871-01-31", "2026-12-31", freq="ME"))
out["UNRATE"] = b.reindex(out.index)
out["UNRATE"] = out["UNRATE"].fillna(m["unemployment"].reindex(out.index))
out["GS10"] = sh["Rate GS10"].reindex(out.index).fillna(m["us10y"].reindex(out.index))
cpi_sh = sh["CPI"].dropna()
cpi_sb = m["cpi"].dropna()
k = cpi_sh.loc["2015":].mean() / cpi_sb.reindex(cpi_sh.loc["2015":].index).mean()
out["CPIAUCSL"] = cpi_sh.reindex(out.index).fillna((cpi_sb * k).reindex(out.index))
out["TB3MS"] = (ff["RF"] * 12 * 100).reindex(out.index)
for col, key in [("BAA", "baa"), ("AAA", "aaa"), ("INDPRO", "indprod"), ("FEDFUNDS", "fed_funds"),
                 ("T10Y3M", "spread_10y3m"), ("T10Y2Y", "spread_10y2y"), ("STLFSI4", "fin_stress"), ("ICSA", "claims"),
                 ("M2SL", "m2"), ("WALCL", "fed_balance"), ("PAYEMS", "payrolls"), ("UMCSENT", "consumer_sent"),
                 ("HOUST", "hous_starts"), ("VIXCLS", "vix")]:
    if key in m:
        out[col] = m[key].reindex(out.index)
cape = sh["CAPE"].dropna()
gspc = lib.px("adjclose")["^GSPC"].resample("ME").last() if "^GSPC" in lib.px("adjclose") else None
if gspc is not None:
    last = cape.index[-1]
    e10 = (sh["P"] / sh["CAPE"]).dropna()
    g = (e10.iloc[-1] / e10.loc[:last - pd.DateOffset(years=10)].iloc[-1]) ** (1 / 10) - 1  # crecimiento anual de E10
    yrs = np.arange(len(gspc.loc[last:])) / 12
    ext = cape.iloc[-1] * gspc.loc[last:] / gspc.loc[last] / (1 + g) ** yrs
    print(f"CAPE extendido con crecimiento de E10 de {g:.1%}/año")
    cape = pd.concat([cape, ext.iloc[1:]])
out["CAPE"] = cape.reindex(out.index)
out = out.loc["1926":]
out.index.name = "date"
out.to_csv(os.path.join(D, "fred.csv"))
print(out.dropna(how="all", axis=1).apply(lambda s: s.first_valid_index()).to_string())
print(out.tail(3).round(2).to_string())
