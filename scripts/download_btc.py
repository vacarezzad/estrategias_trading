"""Datos para el modelo BTC. Corre en GitHub Actions (el container de desarrollo no llega a APIs de mercado).
- BTC/USD velas 1d y 4h: Bitstamp (historia desde 2011), fallback Coinbase.
- Funding de perpetuos BTC: Deribit (desde 2019 aprox), opcional.
- Tasas: FRED (DFF fed funds, DGS2, DGS10), VIX ya está en data/prices/_VIX.csv.
"""
import os
import sys
import time

import pandas as pd
import requests

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "btc")
S = requests.Session()
S.headers["User-Agent"] = "research-backtester/1.0"


def get(url, params=None, tries=5):
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=30)
            if r.status_code == 200:
                return r
            print("HTTP", r.status_code, url, r.text[:200])
        except Exception as e:  # noqa
            print("ERR", url, e)
        time.sleep(2 * (i + 1))
    return None


def bitstamp(step, start="2011-09-01"):
    t = int(pd.Timestamp(start, tz="UTC").timestamp())
    now = int(time.time())
    rows = []
    while t < now:
        r = get("https://www.bitstamp.net/api/v2/ohlc/btcusd/", {"step": step, "limit": 1000, "start": t})
        if r is None:
            break
        data = r.json().get("data", {}).get("ohlc", [])
        if not data:
            break
        rows += data
        last = int(data[-1]["timestamp"])
        if last <= t:
            break
        t = last + step
        time.sleep(0.3)
    if not rows:
        return None
    df = pd.DataFrame(rows).astype(float)
    df["Date"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="s", utc=True).dt.tz_localize(None)
    df = df.drop_duplicates("Date").set_index("Date").sort_index()
    df = df.rename(columns=str.capitalize)[["Open", "High", "Low", "Close", "Volume"]]
    return df[df["Close"] > 0]


def coinbase(gran, start="2015-07-20"):
    t = pd.Timestamp(start)
    end = pd.Timestamp.utcnow().tz_localize(None)
    rows = []
    while t < end:
        t2 = min(t + pd.Timedelta(seconds=gran * 300), end)
        r = get("https://api.exchange.coinbase.com/products/BTC-USD/candles",
                {"granularity": gran, "start": t.isoformat(), "end": t2.isoformat()})
        if r is not None:
            rows += r.json()
        t = t2
        time.sleep(0.35)
    df = pd.DataFrame(rows, columns=["ts", "Low", "High", "Open", "Close", "Volume"])
    df["Date"] = pd.to_datetime(df["ts"], unit="s")
    return df.drop_duplicates("Date").set_index("Date").sort_index()[["Open", "High", "Low", "Close", "Volume"]]


def fred(series):
    r = get("https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": series}, tries=1)
    if r is None:
        return None
    from io import StringIO
    df = pd.read_csv(StringIO(r.text))
    df.columns = ["Date", series]
    df["Date"] = pd.to_datetime(df["Date"])
    df[series] = pd.to_numeric(df[series], errors="coerce")
    return df.set_index("Date")


def deribit_funding():
    # historial de funding horario del perpetuo BTC; se agrega a diario (suma de 8h-equivalente)
    end = int(time.time() * 1000)
    start = int(pd.Timestamp("2019-05-01").timestamp() * 1000)
    rows = []
    t = start
    while t < end:
        t2 = min(t + 30 * 86400 * 1000, end)
        r = get("https://www.deribit.com/api/v2/public/get_funding_rate_history",
                {"instrument_name": "BTC-PERPETUAL", "start_timestamp": t, "end_timestamp": t2})
        if r is not None:
            rows += r.json().get("result", [])
        t = t2
        time.sleep(0.2)
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["Date"] = pd.to_datetime(df["timestamp"], unit="ms")
    df = df.drop_duplicates("Date").set_index("Date").sort_index()
    return df[["interest_1h"]].rename(columns={"interest_1h": "funding_1h"})


def main():
    os.makedirs(OUT, exist_ok=True)
    ok = True
    for name, step in [("btc_1d", 86400), ("btc_4h", 14400), ("btc_1h", 3600)]:
        df = bitstamp(step)
        src = "bitstamp"
        if df is None or len(df) < 500:
            df = coinbase(step)
            src = "coinbase"
        print(name, src, len(df), df.index.min(), df.index.max())
        if len(df) < 500:
            ok = False
        df.round(2).to_csv(f"{OUT}/{name}.csv")
    rates = [fred(s) for s in ["DFF", "DGS2", "DGS10", "T10YIE"]]
    rates = [r for r in rates if r is not None]
    if rates:
        pd.concat(rates, axis=1).to_csv(f"{OUT}/rates.csv")
        print("rates", len(rates))
    f = deribit_funding()
    if f is not None:
        f.to_csv(f"{OUT}/funding_deribit.csv")
        print("funding", len(f), f.index.min())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
