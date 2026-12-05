"""Costos de transacción por tipo de instrumento y escenario (fase 1.5, auditoría B4).

Fuentes: tarifario IOL (dic-2026): comisión Gold 0,5%, Platinum 0,3%, hasta 1% para clientes referidos; derechos de
mercado 0,05%; todo + IVA 21%. Spread/prima: dispersión diaria de la prima del CEDEAR vs CCL mediano en Supabase
(cedear_ccl_diario, nov-dic 2026): ~0,2-0,5% en ETFs y megacaps líquidas, 1-3% en CEDEARs chicos. SPXL/TQQQ no
figuran en esa tabla (liquidez no verificada) -> se tratan como ilíquidos.
Todos los valores son POR LADO, como fracción del monto operado.
"""
from __future__ import annotations

import pandas as pd

IVA = 1.21
COMISION = {"optimista": 0.003, "base": 0.005, "conservador": 0.010}
DERECHOS = 0.0005
SPREAD = {  # medio spread + prima/slippage por lado
    "etf_liquido": {"optimista": 0.0005, "base": 0.0015, "conservador": 0.0030},
    "accion_liquida": {"optimista": 0.0015, "base": 0.0030, "conservador": 0.0060},
    "iliquido": {"optimista": 0.0030, "base": 0.0060, "conservador": 0.0120},
}
FIN_EXTRA_3X = {"optimista": 0.0, "base": 0.0, "conservador": 0.005}  # financiación anual extra sobre el 2,2%

ETF_LIQUIDOS = {"SPY", "QQQ", "DIA", "IVV", "GLD", "IWM", "EFA", "EEM", "XLE", "XLF", "XLV", "XLP", "XLK", "XLU",
                "XLI", "XLC", "XLY", "XLB", "XLRE", "SMH", "IVE", "IVW", "ACWI", "VEA", "RSP", "VIG", "SPHQ", "IJH"}
ILIQUIDOS_FORZADOS = {"SPXL", "TQQQ", "SPY3X", "QQQ3X"}
# CEDEARs de acciones con volumen diario medio > ARS 300 millones (Supabase, nov-dic 2026)
ACCIONES_LIQUIDAS = {"NVDA", "GOOGL", "AMD", "MELI", "VIST", "META", "MSFT", "ORCL", "AMZN", "MRNA", "MCD", "AAPL",
                     "TSM", "AVGO", "TSLA", "GLOB", "KO", "INTC", "IBM", "PBR", "BABA", "PEP", "WMT", "V", "MRVL",
                     "JPM", "CAT", "ASML", "PG", "NFLX", "LLY", "PLTR", "CRM", "VALE", "UNH", "NKE", "JNJ", "AMAT",
                     "QCOM", "XOM", "CVX", "NU", "COIN", "ADBE"}


def per_side(kind: str, scenario: str = "base") -> float:
    return COMISION[scenario] * IVA + DERECHOS * IVA + SPREAD[kind][scenario]


def kind_of(ticker: str) -> str:
    if ticker in ILIQUIDOS_FORZADOS:
        return "iliquido"
    if ticker in ETF_LIQUIDOS:
        return "etf_liquido"
    if ticker in ACCIONES_LIQUIDAS:
        return "accion_liquida"
    return "iliquido"


def vector(tickers, scenario: str = "base", us_universe: bool = False) -> pd.Series:
    """Costo por lado para cada ticker. us_universe=True: acciones del S&P que no se sabe si tienen CEDEAR
    líquido -> se tratan como 'accion_liquida' (supuesto optimista, se reporta)."""
    out = {}
    for t in tickers:
        k = kind_of(t)
        if us_universe and k == "iliquido" and t not in ILIQUIDOS_FORZADOS:
            k = "accion_liquida"
        out[t] = per_side(k, scenario)
    return pd.Series(out)


def table() -> pd.DataFrame:
    return pd.DataFrame({k: {s: per_side(k, s) for s in COMISION} for k in SPREAD}).T


if __name__ == "__main__":
    print((table() * 100).round(3))
