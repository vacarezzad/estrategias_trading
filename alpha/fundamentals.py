"""Fundamentales point-in-time desde SEC EDGAR companyfacts (alpha/data/edgar.parquet).

Reglas anti look-ahead:
- Cada número cuenta desde el día hábil SIGUIENTE a su `filed` (fecha en que se hizo público).
- Para cada período (start, end) se usa la PRIMERA publicación; las re-expresiones posteriores se ignoran.
- Flujos (ventas, resultados, caja) en TTM = último anual + YTD actual − YTD del año anterior (sirve igual para
  estados de resultados trimestrales y para flujos de caja que solo vienen acumulados).
- Stocks (activos, patrimonio, deuda) = último balance publicado.
Salida: panel mensual (fin de mes x ticker) por métrica, alineado a precios.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from . import lib

FLOW = {
    "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
            "RevenuesNetOfInterestExpense", "Revenue"],
    "gp": ["GrossProfit"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    "oi": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "ni": ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
    "buyback": ["PaymentsForRepurchaseOfCommonStock"],
    "divs": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
    "intexp": ["InterestExpense"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization"],
    "rd": ["ResearchAndDevelopmentExpense"],
}
STOCK = {
    "assets": ["Assets"], "ca": ["AssetsCurrent", "CurrentAssets"], "liab": ["Liabilities"],
    "cl": ["LiabilitiesCurrent", "CurrentLiabilities"], "equity": ["StockholdersEquity", "Equity"],
    "ltd": ["LongTermDebtNoncurrent", "LongTermDebt"], "std": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents"],
    "shares": ["EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
    "ppe": ["PropertyPlantAndEquipmentNet"],
}
D = pd.Timedelta


def _first_pub(x: pd.DataFrame) -> pd.DataFrame:
    return x.sort_values("filed").drop_duplicates(["start", "end"], keep="first")


def _combine_tags(d: pd.DataFrame, tags: list[str]) -> pd.DataFrame:
    sub = None
    for t in tags:
        x = d[d.tag == t]
        if x.empty:
            continue
        units = x.unit.astype(str)
        u = "USD" if (units == "USD").any() else ("shares" if (units == "shares").any() else units.value_counts().index[0])
        x = x[units == u]
        if sub is None:
            sub = x
        else:
            key = set(zip(sub.start.fillna(pd.Timestamp(0)), sub.end))
            m = [(s, e) not in key for s, e in zip(x.start.fillna(pd.Timestamp(0)), x.end)]
            sub = pd.concat([sub, x[m]])
    return sub if sub is not None else d.iloc[:0]


def _ttm_series(d: pd.DataFrame) -> pd.DataFrame:
    """Serie TTM por fecha de fin de período: columnas end, ttm, avail (fecha en que todo lo necesario era público)."""
    d = _first_pub(d.dropna(subset=["start"]))
    if d.empty:
        return pd.DataFrame(columns=["end", "ttm", "avail"])
    d = d.assign(dur=(d.end - d.start).dt.days)
    fy = d[(d.dur >= 350) & (d.dur <= 380)]
    ytd = d[(d.dur >= 80) & (d.dur < 350)]
    out = []
    for r in fy.itertuples():
        out.append((r.end, r.val, r.filed))
    fy_sorted = fy.sort_values("end")
    for r in ytd.itertuples():
        # año fiscal al que pertenece: el FY cuyo fin es el anterior al inicio del YTD
        prev_fy = fy_sorted[(fy_sorted.end >= r.start - D(days=12)) & (fy_sorted.end <= r.start + D(days=5))]
        if prev_fy.empty:
            continue
        f = prev_fy.iloc[-1]
        # YTD del año anterior con la misma duración
        p = ytd[(abs((ytd.end - (r.end - D(days=364))).dt.days) <= 12) & (abs(ytd.dur - r.dur) <= 12)]
        if p.empty:
            continue
        p = p.iloc[0]
        out.append((r.end, f.val + r.val - p.val, max(r.filed, f.filed, p.filed)))
    o = pd.DataFrame(out, columns=["end", "ttm", "avail"]).sort_values(["end", "avail"])
    return o.drop_duplicates("end", keep="first")


def _quarter_series(d: pd.DataFrame) -> pd.DataFrame:
    """Valores trimestrales discretos (para SUE): 3 meses directos o diferencia de YTD."""
    d = _first_pub(d.dropna(subset=["start"]))
    if d.empty:
        return pd.DataFrame(columns=["end", "q", "avail"])
    d = d.assign(dur=(d.end - d.start).dt.days)
    q = d[(d.dur >= 80) & (d.dur <= 100)][["end", "val", "filed"]].rename(columns={"val": "q", "filed": "avail"})
    cum = d[(d.dur > 100) & (d.dur <= 380)]
    rows = []
    for r in cum.itertuples():
        prev = cum[(cum.start == r.start) & (cum.end < r.end - D(days=80)) & (cum.end > r.end - D(days=100))]
        if len(prev):
            p = prev.iloc[0]
            rows.append((r.end, r.val - p.val, max(r.filed, p.filed)))
        elif r.dur > 160 and r.dur < 200:
            pass
    if rows:
        extra = pd.DataFrame(rows, columns=["end", "q", "avail"])
        extra = extra[~extra.end.isin(q.end)]
        q = pd.concat([q, extra])
    return q.sort_values(["end", "avail"]).drop_duplicates("end", keep="first")


def _stock_series(d: pd.DataFrame) -> pd.DataFrame:
    d = d.sort_values("filed").drop_duplicates(["end"], keep="first")
    return d[["end", "val", "filed"]].rename(columns={"val": "v", "filed": "avail"}).sort_values("end")


def _asof(series: pd.DataFrame, valcol: str, dates: pd.DatetimeIndex, max_age_days: int = 450,
          lag_years: int = 0) -> np.ndarray:
    """Valor vigente en cada fecha: el del fin de período más reciente que ya era público (avail < fecha).
    lag_years=1 -> el del período ~1 año anterior a ese (para crecimientos). Vectorizado."""
    if series.empty:
        return np.full(len(dates), np.nan)
    s = series.dropna(subset=[valcol]).sort_values(["avail", "end"]).reset_index(drop=True)
    if s.empty:
        return np.full(len(dates), np.nan)
    ends = s.end.values.astype("datetime64[ns]")
    cm = np.maximum.accumulate(ends)
    by_end = dict(zip(s.end.values.astype("datetime64[ns]"), s[valcol].values))
    vals = np.array([by_end[e] for e in cm])
    if lag_years:
        e_sorted = np.array(sorted(by_end))
        lagv = np.full(len(cm), np.nan)
        for i, e in enumerate(cm):
            tgt = e - np.timedelta64(365 * lag_years, "D")
            k = np.searchsorted(e_sorted, tgt)
            for j in (k - 1, k):
                if 0 <= j < len(e_sorted) and abs((e_sorted[j] - tgt) / np.timedelta64(1, "D")) <= 25:
                    lagv[i] = by_end[e_sorted[j]]
                    break
        vals = lagv
    ev = pd.DataFrame({"avail": (s.avail.values.astype("datetime64[ns]") + np.timedelta64(1, "D")),
                       "end": cm.astype("datetime64[ns]"), "v": vals})
    ev = ev.drop_duplicates("avail", keep="last")
    q = pd.DataFrame({"date": pd.DatetimeIndex(dates).astype("datetime64[ns]")})
    m = pd.merge_asof(q, ev, left_on="date", right_on="avail", direction="backward")
    age = (m.date - m.end).dt.days
    return np.where(age <= max_age_days, m.v.values, np.nan)


def build_panels(dates: pd.DatetimeIndex, tickers: list[str] | None = None, cache: bool = True) -> dict[str, pd.DataFrame]:
    """Paneles (fechas x tickers) de métricas fundamentales crudas, point-in-time."""
    f = os.path.join(lib.DATA, "fund_panels.parquet")
    if cache and os.path.exists(f):
        long = pd.read_parquet(f)
        long = long[long.date.isin(dates)]
        return {c: long.pivot(index="date", columns="ticker", values=c).reindex(dates) for c in long.columns
                if c not in ("date", "ticker")}
    e = pd.read_parquet(os.path.join(lib.DATA, "edgar.parquet"))
    for c in ("ticker", "tag", "unit", "form"):
        e[c] = e[c].astype(str)
    e = e[e.form.str.match(r"^(10-K|10-Q|20-F|40-F|10-KT|10-QT|6-K|8-K)")]
    e = e.dropna(subset=["val", "end", "filed"])
    for c in ("start", "end", "filed"):
        e[c] = pd.to_datetime(e[c]).astype("datetime64[ns]")
    tickers = tickers or sorted(e.ticker.unique())
    recs = []
    for n, t in enumerate(tickers):
        d = e[e.ticker == t]
        if d.empty:
            continue
        row = {"date": dates, "ticker": t}
        for k, tags in FLOW.items():
            s = _ttm_series(_combine_tags(d, tags))
            row[k] = _asof(s, "ttm", dates)
            if k in ("rev", "ni", "gp", "oi", "ocf"):
                row[k + "_1y"] = _asof(s, "ttm", dates, lag_years=1)
        q = _quarter_series(_combine_tags(d, FLOW["ni"]))
        if len(q) >= 9:
            q = q.sort_values("end").reset_index(drop=True)
            q["d4"] = q.q - q.q.shift(4)
            q.loc[(q.end - q.end.shift(4)).dt.days.sub(365).abs() > 25, "d4"] = np.nan
            q["sd"] = q.d4.rolling(8, min_periods=4).std().shift(1)
            q["sue"] = q.d4 / q.sd
            row["sue"] = _asof(q.dropna(subset=["sue"]), "sue", dates, max_age_days=200)
        else:
            row["sue"] = np.full(len(dates), np.nan)
        for k, tags in STOCK.items():
            s = _stock_series(_combine_tags(d, tags))
            row[k] = _asof(s, "v", dates, max_age_days=400 if k != "shares" else 200)
            if k in ("assets", "shares", "equity"):
                row[k + "_1y"] = _asof(s, "v", dates, max_age_days=400, lag_years=1)
        recs.append(pd.DataFrame(row))
        if n % 100 == 0:
            print(f"  fundamentales {n}/{len(tickers)}", flush=True)
    long = pd.concat(recs, ignore_index=True)
    if cache:
        long.to_parquet(f, compression="zstd")
    return {c: long.pivot(index="date", columns="ticker", values=c).reindex(dates) for c in long.columns
            if c not in ("date", "ticker")}
