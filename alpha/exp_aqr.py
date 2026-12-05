"""Evidencia externa (AQR data sets): primas long-short de calidad (QMJ), baja beta (BAB), momentum de series de
tiempo (TSMOM) y valor/momentum. No son implementables con CEDEARs (requieren posiciones cortas), pero dicen
si la prima existió y si se achicó después de publicarse. Sharpe anual por subperíodo."""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402


def read(f, sheet, col):
    raw = pd.read_excel(os.path.join(lib.DATA, "aqr", f + ".xlsx"), sheet_name=sheet, header=None)
    h = raw.index[raw.iloc[:, 0].astype(str).str.upper().str.strip() == "DATE"][0]
    d = raw.iloc[h + 1:].copy()
    d.columns = [str(c).strip() for c in raw.iloc[h]]
    d = d[pd.to_datetime(d["DATE"], errors="coerce").notna()]
    d.index = pd.to_datetime(d["DATE"]) + pd.offsets.MonthEnd(0)
    return pd.to_numeric(d[col], errors="coerce").dropna()


def sr(x):
    return x.mean() / x.std() * np.sqrt(12)


def main():
    series = {"QMJ_USA": read("qmj", "QMJ Factors", "USA"), "BAB_USA": read("bab", "BAB Factors", "USA")}
    try:
        t = pd.read_excel(os.path.join(lib.DATA, "aqr", "tsmom.xlsx"), sheet_name="TSMOM Factors", header=None)
        h = t.index[t.iloc[:, 0].astype(str).str.upper().str.strip() == "DATE"][0]
        d = t.iloc[h + 1:]
        d.columns = [str(c).strip() for c in t.iloc[h]]
        d = d[pd.to_datetime(d["DATE"], errors="coerce").notna()]
        d.index = pd.to_datetime(d["DATE"]) + pd.offsets.MonthEnd(0)
        series["TSMOM_all"] = pd.to_numeric(d[d.columns[1]], errors="coerce").dropna()
    except Exception as e:  # noqa: BLE001
        print("tsmom", e)
    rows = []
    for k, x in series.items():
        row = {"factor": k, "desde": x.index[0].date(), "sr_total": sr(x), "ret_anual": x.mean() * 12}
        for a, z in (("1957", "1989"), ("1990", "2007"), ("2008", "2026"), ("2016", "2026")):
            xx = x.loc[a:z]
            row[f"sr_{a}_{z[-2:]}"] = sr(xx) if len(xx) > 24 else np.nan
        rows.append(row)
    res = pd.DataFrame(rows)
    os.makedirs(os.path.join(lib.RES, "factores"), exist_ok=True)
    res.to_csv(os.path.join(lib.RES, "factores", "aqr_long_short.csv"), index=False)
    print(res.round(2).to_string())


if __name__ == "__main__":
    main()
