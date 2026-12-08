"""Fase 2: viabilidad del CEDEAR SPXL (BYMA). Volumen, spread, profundidad, prima vs valor teórico, estrés y costos.

Fuentes (descargadas en GitHub Actions, alpha/data/cedear/):
  - yfinance SPXL.BA / SPY.BA (diario desde jun-2025 / 2022, y barras de 5 minutos de los últimos ~60 días hábiles);
    subyacentes SPXL y SPY en NYSE.
  - data912 (foto del libro al cierre: mejor compra/venta y cantidades) y BYMA open data (fotos; en fin de semana
    vienen en cero). Las fotos intradiarias de días hábiles se acumulan con el registro prospectivo (alpha/paper/).
Valor teórico del CEDEAR = precio del subyacente en USD × CCL / ratio. CCL implícito del CEDEAR SPY (ratio 60:1,
verificado empíricamente contra el CCL de GGAL; ojo: alpha/data/cedear_ratios.csv dice 20:1 y está mal). La prima
medida es entonces RELATIVA al CEDEAR SPY, que es lo que importa al pasar de SPY a SPXL. Ratio SPXL: 25:1.
"""
from __future__ import annotations

import glob
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402

D = os.path.join(lib.DATA, "cedear")
OUT = os.path.join(lib.RES, "fase2")
os.makedirs(OUT, exist_ok=True)
RATIO_SPY = 60.0


def daily():
    y = pd.read_parquet(os.path.join(D, "yf_daily.parquet"))
    c = y["Close"]
    v = y["Volume"]
    df = pd.DataFrame({"spxl_ba": c["SPXL.BA"], "spy_ba": c["SPY.BA"], "spxl": c["SPXL"], "spy": c["SPY"],
                       "vol_spxl_ba": v["SPXL.BA"], "vol_spy_ba": v["SPY.BA"],
                       "hi": y["High"]["SPXL.BA"], "lo": y["Low"]["SPXL.BA"]})
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df[df.spxl_ba.notna() & (df.vol_spxl_ba > 0)]
    df["ccl"] = df.spy_ba * RATIO_SPY / df.spy
    df["ratio_impl"] = df.spxl * df.ccl / df.spxl_ba
    g = y["Close"][["GGAL.BA", "GGAL"]]
    g.index = df.index.union(pd.to_datetime(g.index).tz_localize(None))[: len(g)] if False else pd.to_datetime(g.index).tz_localize(None)
    df["ccl_ggal"] = (g["GGAL.BA"] * 10 / g["GGAL"]).reindex(df.index)
    return df


def intraday():
    h = pd.read_parquet(os.path.join(D, "yf_5m.parquet"))["Close"]
    h = h.dropna(subset=["SPXL.BA", "SPY.BA", "SPXL", "SPY"])
    ccl = h["SPY.BA"] * RATIO_SPY / h["SPY"]
    return h, ccl


def main():
    df = daily()
    ratio = float(np.round(df.ratio_impl.median()))
    df["teorico"] = df.spxl * df.ccl / ratio
    df["prima_cierre"] = df.spxl_ba / df.teorico - 1
    df["prima_vs_ccl_ggal"] = df.spxl_ba / (df.spxl * df.ccl_ggal / ratio) - 1
    df["usd_operado"] = df.vol_spxl_ba * df.spxl_ba / df.ccl
    df["rango_intradia"] = df.hi / df.lo - 1
    h, ccl = intraday()
    prima5 = h["SPXL.BA"] / (h["SPXL"] * ccl / ratio) - 1
    # estrés: días de mayor caída del SPXL en NYSE dentro de la vida del CEDEAR
    df["ret_spxl"] = df.spxl.pct_change()
    worst = df.nsmallest(8, "ret_spxl")[["ret_spxl", "prima_cierre", "usd_operado", "rango_intradia"]]
    # libro al cierre (data912)
    book = []
    for f in sorted(glob.glob(os.path.join(D, "data912_cedears_*.json"))):
        b = pd.DataFrame(json.load(open(f)))
        b = b[b.symbol.isin(["SPXL", "SPXLD", "SPY", "SPYD"])].copy()
        b["foto"] = os.path.basename(f)[16:32]
        b["spread"] = (b.px_ask - b.px_bid) / ((b.px_ask + b.px_bid) / 2)
        book.append(b)
    book = pd.concat(book) if book else pd.DataFrame()
    last = df.iloc[-1]
    res = {
        "ratio_implicito": ratio, "desde": str(df.index[0].date()), "dias": len(df),
        "usd_operado_mediana_dia": float(df.usd_operado.median()),
        "usd_operado_p10_dia": float(df.usd_operado.quantile(0.10)),
        "usd_operado_ult60_mediana": float(df.usd_operado.iloc[-60:].median()),
        "dias_sin_operaciones_pct": float((df.vol_spxl_ba <= 0).mean()),
        "prima_cierre_mediana": float(df.prima_cierre.median()),
        "prima_cierre_p05": float(df.prima_cierre.quantile(0.05)), "prima_cierre_p95": float(df.prima_cierre.quantile(0.95)),
        "prima_5m_mediana": float(prima5.median()), "prima_5m_p05": float(prima5.quantile(0.05)),
        "prima_5m_p95": float(prima5.quantile(0.95)), "prima_5m_desvio": float(prima5.std()),
        "prima_vs_ccl_ggal_mediana": float(df.prima_vs_ccl_ggal.median()),
        "prima_vs_ccl_ggal_p05": float(df.prima_vs_ccl_ggal.quantile(0.05)),
        "prima_vs_ccl_ggal_p95": float(df.prima_vs_ccl_ggal.quantile(0.95)),
        "rango_intradia_mediano": float(df.rango_intradia.median()),
        "ultimo_cierre_ars": float(last.spxl_ba), "ultimo_ccl": float(last.ccl),
        "costo_base_modelo_por_lado": costs.per_side("iliquido", "base"),
    }
    pd.Series(res).to_csv(os.path.join(OUT, "spxl_cedear_resumen.csv"))
    df.to_csv(os.path.join(OUT, "spxl_cedear_diario.csv"))
    worst.to_csv(os.path.join(OUT, "spxl_cedear_estres.csv"))
    if len(book):
        book.to_csv(os.path.join(OUT, "spxl_cedear_libro.csv"), index=False)
    prima5.rename("prima").to_csv(os.path.join(OUT, "spxl_cedear_prima_5m.csv"))
    return res, worst, book, df


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    res, worst, book, df = main()
    for k, v in res.items():
        print(f"{k:32s} {v}")
    print(worst.round(4))
    print(book.round(4).to_string() if len(book) else "sin libro")
    print(df.prima_cierre.resample("ME").agg(["median", "min", "max"]).round(4))
    print(df.usd_operado.resample("ME").median().round(0))
