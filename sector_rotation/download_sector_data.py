"""Datos extra para la rotación sectorial (corre en GitHub Actions, no en la Mac ni en el container).

- data/prices/XLRE.csv (OHLCV ajustado; XLRE nace oct-2015)
- data/sector/dividends.csv: dividendos por ETF (fecha ex, monto por cuota, ajustado por splits)
- data/sector/close_raw.csv: cierre SIN ajustar por dividendos (sí por splits), para dividend yield
- data/sector/snapshot_YYYY-MM-DD.csv: P/E trailing, P/E forward, P/B y yield actuales (yfinance info).
  El snapshot SOLO se usa para la selección de hoy, nunca en el backtest.
"""
import datetime as dt
import os

import pandas as pd
import yfinance as yf

SECTORS = ["XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLB", "XLU", "XLRE", "XLC"]
OUT = "data/sector"


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs("data/prices", exist_ok=True)
    raw = yf.download(SECTORS + ["SPY"], start="1998-01-01", auto_adjust=False, actions=True,
                      progress=False, group_by="ticker", threads=True)
    closes, divs = {}, []
    for t in SECTORS + ["SPY"]:
        df = raw[t].dropna(subset=["Close"])
        closes[t] = df["Close"]
        d = df["Dividends"]
        d = d[d > 0]
        divs += [(i.date().isoformat(), t, float(v)) for i, v in d.items()]
    pd.DataFrame(closes).round(6).to_csv(f"{OUT}/close_raw.csv", index_label="Date")
    pd.DataFrame(divs, columns=["date", "ticker", "dividend"]).to_csv(f"{OUT}/dividends.csv", index=False)
    adj = yf.download("XLRE", start="2015-01-01", auto_adjust=True, progress=False)
    if isinstance(adj.columns, pd.MultiIndex):
        adj.columns = adj.columns.get_level_values(0)
    adj[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).round(6).to_csv("data/prices/XLRE.csv")
    rows = []
    for t in SECTORS + ["SPY"]:
        try:
            info = yf.Ticker(t).info
        except Exception as e:  # noqa: BLE001
            print(t, "sin info", e)
            info = {}
        rows.append({"ticker": t, **{k: info.get(k) for k in (
            "trailingPE", "forwardPE", "priceToBook", "yield", "dividendYield", "trailingAnnualDividendYield",
            "navPrice", "previousClose", "totalAssets", "ytdReturn", "threeYearAverageReturn")}})
    snap = pd.DataFrame(rows)
    print(snap.to_string())
    snap.to_csv(f"{OUT}/snapshot_{dt.date.today().isoformat()}.csv", index=False)


if __name__ == "__main__":
    main()
