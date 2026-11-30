"""Datos extra para el modelo BTC (corre en GitHub Actions):
- Velas diarias de ETH, SOL, LTC, XRP (Bitstamp; fallback Coinbase) -> data/btc/{sym}_1d.csv
- Funding de perpetuos Deribit ETH -> data/btc/funding_deribit_eth.csv
- On-chain Coin Metrics community (btc, eth, sol) -> data/btc/cm_{asset}.csv
- blockchain.com: hash rate, ingresos de mineros, transacciones -> data/btc/bc_btc.csv
- DefiLlama: oferta total de stablecoins -> data/btc/stablecoins.csv
- alternative.me Fear & Greed -> data/btc/fng.csv
- Deribit DVOL (volatilidad implícita BTC/ETH, desde 2021) -> data/btc/dvol_{btc,eth}.csv
Cada fuente es opcional: si falla, se registra y sigue.
"""
import os
import time

import pandas as pd

from download_btc import OUT, bitstamp, coinbase, get


def ohlc(sym):
    t = int(pd.Timestamp("2015-01-01", tz="UTC").timestamp())
    now = int(time.time())
    rows = []
    while t < now:
        r = get(f"https://www.bitstamp.net/api/v2/ohlc/{sym}usd/", {"step": 86400, "limit": 1000, "start": t})
        if r is None:
            break
        data = r.json().get("data", {}).get("ohlc", [])
        if not data:
            break
        rows += data
        last = int(data[-1]["timestamp"])
        if last <= t:
            break
        t = last + 86400
        time.sleep(0.3)
    if rows:
        df = pd.DataFrame(rows).astype(float)
        df["Date"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="s")
        df = df.drop_duplicates("Date").set_index("Date").sort_index().rename(columns=str.capitalize)
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        return df[df["Close"] > 0], "bitstamp"
    return None, None


def funding(inst):
    end = int(time.time() * 1000)
    t = int(pd.Timestamp("2019-05-01").timestamp() * 1000)
    rows = []
    while t < end:
        t2 = min(t + 30 * 86400 * 1000, end)
        r = get("https://www.deribit.com/api/v2/public/get_funding_rate_history",
                {"instrument_name": inst, "start_timestamp": t, "end_timestamp": t2})
        if r is not None:
            rows += r.json().get("result", [])
        t = t2
        time.sleep(0.2)
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["Date"] = pd.to_datetime(df["timestamp"], unit="ms")
    return df.drop_duplicates("Date").set_index("Date").sort_index()[["interest_1h"]].rename(
        columns={"interest_1h": "funding_1h"})


def coinmetrics(asset):
    metrics = ["CapMVRVCur", "AdrActCnt", "TxCnt", "TxTfrValAdjUSD", "HashRate", "CapMrktCurUSD", "SplyCur",
               "FeeTotUSD", "NVTAdj", "RevUSD"]
    out = []
    for m in metrics:
        url = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        params = {"assets": asset, "metrics": m, "frequency": "1d", "page_size": 10000, "start_time": "2010-01-01"}
        rows = []
        while url:
            r = get(url, params, tries=3)
            if r is None:
                break
            j = r.json()
            rows += j.get("data", [])
            url, params = j.get("next_page_url"), None
            time.sleep(0.7)
        if rows:
            df = pd.DataFrame(rows)
            df["Date"] = pd.to_datetime(df["time"]).dt.tz_localize(None)
            out.append(pd.to_numeric(df.set_index("Date")[m], errors="coerce"))
            print("  cm", asset, m, len(df))
    return pd.concat(out, axis=1) if out else None


def blockchain_com():
    out = []
    for ch in ["hash-rate", "miners-revenue", "n-transactions", "difficulty"]:
        r = get(f"https://api.blockchain.info/charts/{ch}", {"timespan": "all", "format": "json", "sampled": "false"})
        if r is None:
            continue
        v = r.json().get("values", [])
        if v:
            s = pd.Series({pd.to_datetime(x["x"], unit="s"): x["y"] for x in v}, name=ch.replace("-", "_"))
            out.append(s)
    return pd.concat(out, axis=1).sort_index() if out else None


def stablecoins():
    r = get("https://stablecoins.llama.fi/stablecoincharts/all")
    if r is None:
        return None
    rows = [(pd.to_datetime(int(x["date"]), unit="s"), x.get("totalCirculatingUSD", {}).get("peggedUSD"))
            for x in r.json()]
    return pd.DataFrame(rows, columns=["Date", "stable_usd"]).set_index("Date").sort_index()


def fng():
    r = get("https://api.alternative.me/fng/", {"limit": 0, "format": "json"})
    if r is None:
        return None
    d = pd.DataFrame(r.json()["data"])
    d["Date"] = pd.to_datetime(d["timestamp"].astype(int), unit="s")
    return d.set_index("Date").sort_index()[["value"]].astype(float).rename(columns={"value": "fng"})


def dvol(cur):
    end = int(time.time() * 1000)
    t = int(pd.Timestamp("2021-03-01").timestamp() * 1000)
    rows = []
    while t < end:
        t2 = min(t + 900 * 86400 * 1000, end)
        r = get("https://www.deribit.com/api/v2/public/get_volatility_index_data",
                {"currency": cur, "start_timestamp": t, "end_timestamp": t2, "resolution": "1D"})
        if r is not None:
            rows += r.json().get("result", {}).get("data", [])
        t = t2
    if not rows:
        return None
    d = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close"])
    d["Date"] = pd.to_datetime(d["ts"], unit="ms")
    return d.drop_duplicates("Date").set_index("Date").sort_index()[["close"]].rename(columns={"close": "dvol"})


def main():
    os.makedirs(OUT, exist_ok=True)
    for sym in ["eth", "sol", "ltc", "xrp"]:
        df, src = ohlc(sym)
        if df is not None and len(df) > 300:
            df.round(6).to_csv(f"{OUT}/{sym}_1d.csv")
            print(sym, src, len(df), df.index.min())
        else:
            print(sym, "sin datos")
    jobs = [("funding_deribit_eth", lambda: funding("ETH-PERPETUAL")), ("bc_btc", blockchain_com),
            ("stablecoins", stablecoins), ("fng", fng), ("dvol_btc", lambda: dvol("BTC")),
            ("dvol_eth", lambda: dvol("ETH"))] + [(f"cm_{a}", (lambda a=a: coinmetrics(a))) for a in ["btc", "eth", "sol"]]
    for name, fn in jobs:
        try:
            d = fn()
        except Exception as e:  # noqa
            print(name, "ERROR", e)
            continue
        if d is not None and len(d):
            d.to_csv(f"{OUT}/{name}.csv")
            print(name, len(d), d.index.min(), d.index.max())
        else:
            print(name, "sin datos")


if __name__ == "__main__":
    main()
