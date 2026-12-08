"""Carga de precios diarios ajustados (un CSV por ticker en data/prices, columnas Date,Open,High,Low,Close,Volume).

Todo queda alineado al calendario de SPY. No se rellenan aperturas faltantes: si un activo no cotiza
un día, ese día no se puede operar. Los cierres se rellenan hacia adelante solo para valuar posiciones.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRICES_DIR = os.path.join(ROOT, "data", "prices")
FIELDS = ("open", "high", "low", "close", "volume")


@dataclass
class Prices:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame

    @property
    def index(self) -> pd.DatetimeIndex:
        return self.close.index

    @property
    def tickers(self) -> list[str]:
        return list(self.close.columns)

    def slice(self, start=None, end=None) -> "Prices":
        return Prices(*(getattr(self, f).loc[start:end] for f in FIELDS))

    def upto(self, i: int) -> "Prices":
        """Datos hasta la fila i inclusive (para el test de leakage)."""
        return Prices(*(getattr(self, f).iloc[: i + 1] for f in FIELDS))


def _file(ticker: str) -> str:
    return os.path.join(PRICES_DIR, f"{ticker.replace('^', '_')}.csv")


def available() -> list[str]:
    return sorted(f[:-4].replace("_", "^", 1) if f.startswith("_") else f[:-4]
                  for f in os.listdir(PRICES_DIR) if f.endswith(".csv"))


# Tickers sintéticos (se arman a partir de SPY y ^IRX, solo con datos pasados):
# - SPY3X: S&P 500 x3 diario (como SPXL/UPRO): 3·r_SPY − 2·tasa corta − 2,2% anual (gastos + spread del swap).
#   La apertura replica 3x el gap de apertura del SPY. Permite backtestear desde 1998 (SPXL existe desde 2008).
# - CASH: liquidez en USD que rinde la tasa de letras del Tesoro (^IRX) menos CASH_HAIRCUT, con piso 0
#   (proxy de caución colocadora en USD / FCI money market, que en Argentina rinden menos que las T-bills).
SYNTH = {"SPY3X", "CASH"}
LEV_FEE = 0.022  # 0,91% de gastos + ~1,3% de spread del swap, calibrado contra SPXL y UPRO reales (2008-2026)
CASH_HAIRCUT = 0.01


def _read(t: str) -> pd.DataFrame:
    df = pd.read_csv(_file(t), parse_dates=["Date"], index_col="Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    return df.rename(columns=str.lower)


def _rf_daily(idx: pd.DatetimeIndex) -> pd.Series:
    irx = _read("^IRX")["close"].reindex(idx).ffill().bfill()
    return irx / 100 / 252


def _synth(t: str, spy: pd.DataFrame) -> pd.DataFrame:
    idx = spy.index
    rf = _rf_daily(idx)
    if t == "CASH":
        c = (1 + (rf - CASH_HAIRCUT / 252).clip(lower=0)).cumprod()
        return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 0.0}, idx)
    if t == "SPY3X":
        r = spy["close"].pct_change().fillna(0.0)
        r3 = (3 * r - 2 * rf - LEV_FEE / 252).where(r.index > idx[0], 0.0)
        c = 100 * (1 + r3).cumprod()
        gap = spy["open"] / spy["close"].shift(1) - 1
        o = c.shift(1) * (1 + 3 * gap)
        o.iloc[0] = c.iloc[0]
        hi = pd.concat([o, c], axis=1).max(axis=1)
        lo = pd.concat([o, c], axis=1).min(axis=1)
        return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "volume": 0.0}, idx)
    raise KeyError(t)


def load(tickers, calendar: str = "SPY") -> Prices:
    tickers = list(dict.fromkeys([calendar, *tickers]))
    frames = {}
    for t in tickers:
        if t in SYNTH:
            continue
        frames[t] = _read(t)
    for t in tickers:
        if t in SYNTH:
            frames[t] = _synth(t, frames["SPY"] if "SPY" in frames else _read("SPY"))
    idx = frames[calendar].index
    out = {f: pd.DataFrame({t: frames[t][f].reindex(idx) for t in tickers}) for f in FIELDS}
    return Prices(**out)


def load_ccl() -> pd.Series:
    """CCL diario (ARS por USD) desde 2020, para expresar curvas en pesos."""
    s = pd.read_csv(os.path.join(ROOT, "data", "ccl_history.csv"), parse_dates=["fecha"], index_col="fecha")["ccl"]
    return s.sort_index()
