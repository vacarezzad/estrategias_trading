"""Derivados de BTC desde el volcado público de Binance (data.binance.vision, futuros USDT-M BTCUSDT):
- fundingRate mensual (desde 2019-09) -> data/btc/bn_funding.csv
- premiumIndexKlines 1d mensual (basis perpetuo vs spot, desde 2020) -> data/btc/bn_premium_1d.csv
- metrics diario (open interest, long/short ratios, taker buy/sell, desde 2021-12) -> data/btc/bn_metrics.csv
- klines 1d del perpetuo (volumen de futuros) -> data/btc/bn_perp_1d.csv
Si data.binance.vision no responde desde el runner, el script lo informa y sale sin error.
"""
import io
import os
import sys
import time
import zipfile

import pandas as pd
import requests

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "btc")
BASE = "https://data.binance.vision/data/futures/um"
S = requests.Session()
S.headers["User-Agent"] = "research-backtester/1.0"


def zip_csv(url):
    for i in range(3):
        try:
            r = S.get(url, timeout=30)
            if r.status_code == 404:
                return None
            if r.status_code == 200:
                z = zipfile.ZipFile(io.BytesIO(r.content))
                with z.open(z.namelist()[0]) as f:
                    raw = f.read().decode()
                first = raw.split("\n", 1)[0]
                header = 0 if any(c.isalpha() for c in first) else None
                return pd.read_csv(io.StringIO(raw), header=header)
            print("HTTP", r.status_code, url)
        except Exception as e:  # noqa
            print("ERR", url, e)
        time.sleep(2 * (i + 1))
    return None


def months(start):
    return pd.period_range(start, pd.Timestamp.utcnow().tz_localize(None) - pd.offsets.MonthBegin(1), freq="M")


KL = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume", "count",
      "taker_buy_volume", "taker_buy_quote_volume", "ignore"]


def main():
    os.makedirs(OUT, exist_ok=True)
    test = zip_csv(f"{BASE}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2024-01.zip")
    if test is None:
        print("data.binance.vision no accesible desde aquí")
        return 0
    # funding
    fr = [d for m in months("2019-09") if (d := zip_csv(f"{BASE}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-{m}.zip")) is not None]
    if fr:
        f = pd.concat(fr)
        f.columns = [str(c) for c in f.columns]
        tcol = [c for c in f.columns if "time" in c.lower()][0]
        rcol = [c for c in f.columns if "rate" in c.lower()][-1]
        f = pd.DataFrame({"Date": pd.to_datetime(pd.to_numeric(f[tcol]), unit="ms"), "funding": pd.to_numeric(f[rcol])})
        f.drop_duplicates("Date").set_index("Date").sort_index().to_csv(f"{OUT}/bn_funding.csv")
        print("funding", len(f))
    # premium index y perpetuo diario
    for kind, name in [("premiumIndexKlines", "bn_premium_1d"), ("klines", "bn_perp_1d")]:
        ks = [d for m in months("2019-12") if (d := zip_csv(f"{BASE}/monthly/{kind}/BTCUSDT/1d/BTCUSDT-1d-{m}.zip")) is not None]
        if ks:
            k = pd.concat(ks).iloc[:, :12]
            k.columns = KL
            k = k[pd.to_numeric(k["open_time"], errors="coerce").notna()]
            k["Date"] = pd.to_datetime(pd.to_numeric(k["open_time"]), unit="ms")
            k = k.drop_duplicates("Date").set_index("Date").sort_index()
            cols = ["open", "high", "low", "close"] if kind == "premiumIndexKlines" else \
                ["close", "volume", "quote_volume", "taker_buy_quote_volume", "count"]
            k[cols].apply(pd.to_numeric).to_csv(f"{OUT}/{name}.csv")
            print(name, len(k))
    # metrics diarios (OI, long/short) desde 2021-12-01
    ms = []
    for d in pd.date_range("2021-12-01", pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(days=2), freq="D"):
        x = zip_csv(f"{BASE}/daily/metrics/BTCUSDT/BTCUSDT-metrics-{d.date()}.zip")
        if x is not None:
            ms.append(x.iloc[[-1]])  # último registro del día (cierre 00:00 UTC del día siguiente aprox.)
    if ms:
        m = pd.concat(ms)
        m["Date"] = pd.to_datetime(m["create_time"]).dt.normalize()
        keep = [c for c in m.columns if c not in ("create_time", "symbol", "Date")]
        m.set_index("Date")[keep].apply(pd.to_numeric, errors="coerce").to_csv(f"{OUT}/bn_metrics.csv")
        print("metrics", len(m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
