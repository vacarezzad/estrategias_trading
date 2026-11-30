"""Datos de otra naturaleza (on-chain, stablecoins, sentimiento) y features de mercado para el modelo pooled.
Todas son series diarias; `features.build(..., macro=...)` las usa con 1 día de rezago."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

D = os.environ.get("BTC_DATA", "data/btc")


def _read(name):
    p = f"{D}/{name}.csv"
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, index_col=0, parse_dates=True).sort_index()
    df.index = df.index.normalize()
    return df[~df.index.duplicated(keep="last")]


def load_asset(sym: str) -> pd.DataFrame | None:
    df = _read(f"{sym}_1d")
    if df is None:
        return None
    return df[(df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]


def _z(s, n):
    return (s - s.rolling(n, min_periods=n // 2).mean()) / s.rolling(n, min_periods=n // 2).std()


def onchain(asset: str) -> pd.DataFrame:
    cols = {}
    cm = _read(f"cm_{asset}")
    if cm is not None:
        if "CapMVRVCur" in cm:
            cols["oc_mvrv"] = cm["CapMVRVCur"]
            cols["oc_mvrv_z"] = _z(cm["CapMVRVCur"], 730)
        if "AdrActCnt" in cm:
            a = np.log(cm["AdrActCnt"].replace(0, np.nan))
            cols["oc_addr_30_365"] = a.rolling(30).mean() - a.rolling(365, min_periods=180).mean()
        if "TxTfrValAdjUSD" in cm:
            v = np.log(cm["TxTfrValAdjUSD"].replace(0, np.nan))
            cols["oc_txval_30_365"] = v.rolling(30).mean() - v.rolling(365, min_periods=180).mean()
        if "NVTAdj" in cm:
            cols["oc_nvt_z"] = _z(np.log(cm["NVTAdj"].replace(0, np.nan)), 365)
        if "RevUSD" in cm:
            cols["oc_puell"] = cm["RevUSD"] / cm["RevUSD"].rolling(365, min_periods=180).mean()
        if "FeeTotUSD" in cm:
            f = np.log(cm["FeeTotUSD"].replace(0, np.nan))
            cols["oc_fees_30_365"] = f.rolling(30).mean() - f.rolling(365, min_periods=180).mean()
        if "HashRate" in cm:
            h = cm["HashRate"]
            cols["oc_hash_ribbon"] = h.rolling(30).mean() / h.rolling(60).mean() - 1
    bc = _read("bc_btc") if asset == "btc" else None
    if bc is not None and "miners_revenue" in bc and "oc_puell" not in cols:
        mr = bc["miners_revenue"].resample("D").last().ffill()
        cols["oc_puell"] = mr / mr.rolling(365, min_periods=180).mean()
    if asset == "btc" and "oc_hash_ribbon" not in cols:
        if bc is not None and "hash_rate" in bc:
            h = bc["hash_rate"].resample("D").last().ffill()
            cols["oc_hash_ribbon"] = h.rolling(30).mean() / h.rolling(60).mean() - 1
    return pd.DataFrame(cols) if cols else pd.DataFrame()


def market_wide() -> pd.DataFrame:
    cols = {}
    st = _read("stablecoins")
    if st is not None:
        s = np.log(st["stable_usd"].replace(0, np.nan)).resample("D").last().ffill()
        cols["stable_chg30"] = s - s.shift(30)
        cols["stable_chg90"] = s - s.shift(90)
    fg = _read("fng")
    if fg is not None:
        f = fg["fng"].resample("D").last().ffill()
        cols["fng"] = f
        cols["fng_chg7"] = f - f.shift(7)
    return pd.DataFrame(cols) if cols else pd.DataFrame()


def btc_context(btc: pd.DataFrame) -> pd.DataFrame:
    """Features del BTC para usar en las alts (el BTC 'manda' en cripto)."""
    c = btc["Close"]
    return pd.DataFrame({
        "btc_ret30": np.log(c / c.shift(30)),
        "btc_ret90": np.log(c / c.shift(90)),
        "btc_dist_ma200": c / c.rolling(200).mean() - 1,
        "btc_rvol30": np.log(c / c.shift(1)).rolling(30).std() * np.sqrt(365),
    })
