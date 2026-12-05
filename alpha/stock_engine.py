"""Universo point-in-time de acciones del S&P 500 y corrida estándar de estrategias top-k."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from . import features, lib

_S: dict = {}


def setup(min_hist: int = 252):
    if _S:
        return _S
    P = lib.px("adjclose")
    me = lib.month_ends(P.index)
    me = me[me >= pd.Timestamp("1996-12-31")]
    memb = lib.membership(me)
    cols = [c for c in memb.columns if c in P.columns]
    hist = P[cols].notna().rolling(min_hist, min_periods=1).sum().reindex(me) >= min_hist * 0.95
    alive = P[cols].reindex(me).notna()
    elig = memb[cols] & hist & alive
    ced = lib.cedear_list()
    elig_ced = elig & pd.DataFrame({c: c in ced for c in cols}, index=[0]).reindex(me, method="ffill").fillna(False).values
    spy = P["SPY"]
    irx = lib.px("adjclose")["^IRX"] if "^IRX" in P.columns else None
    cash = ((irx.ffill() / 100 - 0.01).clip(lower=0) / 252) if irx is not None else None
    sig = features.price_signals(P[cols], me, spy)
    _S.update(P=P, me=me, memb=memb, cols=cols, elig=elig, elig_ced=elig_ced, spy=spy, cash=cash, sig=sig)
    return _S


def coverage_report() -> pd.DataFrame:
    """Cuántos miembros del S&P 500 de cada año tienen precios (los que faltan son mayormente deslistados)."""
    S = setup()
    memb = S["memb"]
    have = memb[[c for c in memb.columns if c in S["P"].columns]]
    rows = []
    for y in range(1997, 2027):
        d = memb.loc[str(y)]
        if d.empty:
            continue
        d0 = d.index[0]
        n = memb.loc[d0].sum()
        h = (memb.loc[d0, have.columns] & S["P"][have.columns].reindex([d0]).notna().iloc[0]).sum()
        rows.append({"anio": y, "miembros": int(n), "con_precio": int(h), "cobertura": h / n})
    return pd.DataFrame(rows)


def ew_universe(every: int = 1, ced: bool = False, cost: float = lib.COST, start=None, end=None):
    S = setup()
    el = S["elig_ced"] if ced else S["elig"]
    dates = lib.rebal_dates(S["me"], every)
    W = el.loc[dates].astype(float)
    W = W.div(W.sum(axis=1), axis=0)
    return lib.backtest(W, S["P"][S["cols"]], cost=cost, start=start, end=end, cash_rate=S["cash"])


def run_topk(score: pd.DataFrame, k: int = 20, every: int = 3, buffer: int = 0, ced: bool = False,
             weight: str = "equal", start=None, end=None, cost: float = lib.COST, regime: str | None = None,
             regime_floor: float = 0.0, extra_elig: pd.DataFrame | None = None, offset: int = 0):
    S = setup()
    el = (S["elig_ced"] if ced else S["elig"]).copy()
    if extra_elig is not None:
        el = el & extra_elig.reindex(index=el.index, columns=el.columns).fillna(False)
    dates = lib.rebal_dates(S["me"], every, offset)
    if start is not None:
        dates = dates[dates >= pd.Timestamp(start) - pd.Timedelta(days=40)]
    iv = 1 / S["sig"]["vol252"] if weight == "invvol" else None
    W = lib.topk_with_buffer(score.reindex(columns=S["cols"]), dates, k, buffer, el, weight, iv)
    if regime:
        spy = S["spy"]
        sma = spy.rolling(200).mean() if regime == "sma200" else spy.rolling(210).mean()
        on = (spy > sma).reindex(S["me"])
        # el régimen se evalúa todos los meses (no solo en rebalanceos)
        W = W.reindex(S["me"]).ffill().dropna(how="all")
        scale = on.reindex(W.index).map({True: 1.0, False: regime_floor}).astype(float)
        W = W.mul(scale, axis=0)
    return lib.backtest(W, S["P"][S["cols"]], cost=cost, start=start, end=end, cash_rate=S["cash"])


def summarize(bt, name: str, start=None, end=None, extra: dict | None = None) -> dict:
    S = setup()
    r = bt.daily.loc[start:end]
    r = r.iloc[1:] if len(r) else r
    spy = S["spy"].pct_change().reindex(r.index).fillna(0)
    rf = S["cash"].reindex(r.index).fillna(0) if S["cash"] is not None else None
    m = lib.metrics(r, spy, rf, turnover=bt.turnover, weights=bt.weights.reindex(r.index).ffill())
    m.update({"nombre": name, "costo_anual": bt.cost_drag})
    for y in (5, 10):
        m.update(lib.rolling_win(r, spy, y))
    if extra:
        m.update(extra)
    return m
