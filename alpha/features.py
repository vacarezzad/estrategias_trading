"""Señales a fin de mes calculadas SOLO con datos hasta ese cierre (sin look-ahead).
Entrada: precios diarios ajustados wide. Salida: paneles (fines de mes x tickers)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import lib


def price_signals(P: pd.DataFrame, me: pd.DatetimeIndex, spy: pd.Series) -> dict[str, pd.DataFrame]:
    P = P.where(P > 0)
    lp = np.log(P)
    r = P.pct_change(fill_method=None)
    out = {}

    def at(x):
        return x.reindex(me)

    out["mom12_1"] = at(lp.shift(21) - lp.shift(252))
    out["mom6_1"] = at(lp.shift(21) - lp.shift(126))
    out["mom3"] = at(lp - lp.shift(63))
    out["mom1"] = at(lp - lp.shift(21))
    out["mom12"] = at(lp - lp.shift(252))
    vol = r.rolling(252, min_periods=200).std() * np.sqrt(252)
    out["vol252"] = at(vol)
    out["vol63"] = at(r.rolling(63, min_periods=50).std() * np.sqrt(252))
    out["high52"] = at(P / P.rolling(252, min_periods=200).max())
    rs = spy.pct_change()
    cov = r.rolling(252, min_periods=200).cov(rs)
    beta = cov.div(rs.rolling(252, min_periods=200).var(), axis=0)
    out["beta252"] = at(beta)
    # momentum "suave" (frog in the pan): proporción de días positivos vs negativos en los 12-1 meses
    pos = (r > 0).astype(float).where(r.notna())
    neg = (r < 0).astype(float).where(r.notna())
    pp = pos.shift(21).rolling(231, min_periods=180).mean()
    nn = neg.shift(21).rolling(231, min_periods=180).mean()
    ret = out["mom12_1"]
    out["id_discrete"] = at(-(np.sign(lp.shift(21) - lp.shift(252)) * (nn - pp)))  # alto = continuo
    out["mom_volscaled"] = out["mom12_1"] / out["vol252"]
    # momentum residual (Blitz, Huij & Martens 2011): residuos de regresión mensual vs mercado, 36m,
    # suma de residuos t-12..t-2 / desvío de residuos
    mp = P.reindex(me)
    mr = mp.pct_change(fill_method=None)
    ms = spy.reindex(me).pct_change()
    res = pd.DataFrame(np.nan, index=me, columns=P.columns)
    X = ms.values
    R = mr.values
    for i in range(36, len(me)):
        y = R[i - 35:i + 1]
        x = X[i - 35:i + 1]
        ok = ~np.isnan(y)
        cnt = ok.sum(axis=0)
        good = cnt >= 30
        if not good.any():
            continue
        xm = np.where(ok, x[:, None], np.nan)
        mx = np.nanmean(xm, axis=0)
        my = np.nanmean(np.where(ok, y, np.nan), axis=0)
        cxy = np.nanmean((xm - mx) * (y - my), axis=0)
        vx = np.nanmean((xm - mx) ** 2, axis=0)
        b = cxy / vx
        a = my - b * mx
        e = y - (a + b * xm)
        win = e[-12:-1]
        s = np.nanstd(e[:-1], axis=0)
        val = np.nansum(win, axis=0) / s
        val[~good] = np.nan
        res.iloc[i] = val
    out["resid_mom"] = res
    return out


def zscore_cs(x: pd.DataFrame, elig: pd.DataFrame | None = None, winsor: float = 3.0) -> pd.DataFrame:
    if elig is not None:
        x = x.where(elig)
    mu = x.mean(axis=1)
    sd = x.std(axis=1)
    z = x.sub(mu, axis=0).div(sd, axis=0)
    return z.clip(-winsor, winsor)


def rank_cs(x: pd.DataFrame, elig: pd.DataFrame | None = None) -> pd.DataFrame:
    if elig is not None:
        x = x.where(elig)
    return x.rank(axis=1, pct=True)


def fundamental_signals(F: dict[str, pd.DataFrame], mcap: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Métricas de calidad, valor, crecimiento y señales compuestas (todas point-in-time)."""
    g = {}
    A = F["assets"].where(F["assets"] > 0)
    E = F["equity"]
    rev = F["rev"]
    gp = F["gp"].fillna(rev - F["cogs"])
    debt = F["ltd"].fillna(0) + F["std"].fillna(0)
    cash = F["cash"].fillna(0)
    ev = mcap + debt - cash
    fcf = F["ocf"] - F["capex"].fillna(0)
    g["gpa"] = gp / A                                    # Novy-Marx
    g["roe"] = F["ni"] / E.where(E > 0)
    ic = (E.where(E > 0) + debt - cash)
    g["roic"] = (F["oi"] * 0.79) / ic.where(ic > 0)
    g["accruals"] = -(F["ni"] - F["ocf"]) / A            # alto = menos devengamientos (mejor)
    g["om"] = F["oi"] / rev.where(rev > 0)
    g["ey"] = F["oi"] / ev.where(ev > 0)                 # EBIT/EV (Greenblatt)
    g["ep"] = F["ni"] / mcap
    g["fcfy"] = fcf / mcap
    g["sp"] = rev / mcap
    g["bp"] = E / mcap
    g["shyield"] = (F["buyback"].fillna(0) + F["divs"].fillna(0)) / mcap
    g["rev_g"] = rev / F["rev_1y"].where(F["rev_1y"] > 0) - 1
    g["ni_g"] = (F["ni"] - F["ni_1y"]) / A
    g["asset_g_inv"] = -(A / F["assets_1y"].where(F["assets_1y"] > 0) - 1)  # baja inversión = mejor
    g["sue"] = F["sue"]
    g["net_issuance_inv"] = -(F["shares"] / F["shares_1y"].where(F["shares_1y"] > 0) - 1)
    g["lev_inv"] = -(debt / A)
    # Piotroski F-score (aproximado con TTM vs TTM año anterior)
    ni1, ocf = F["ni_1y"], F["ocf"]
    roa = F["ni"] / A
    roa1 = ni1 / F["assets_1y"].where(F["assets_1y"] > 0)
    gm = gp / rev.where(rev > 0)
    gm1 = F["gp_1y"] / F["rev_1y"].where(F["rev_1y"] > 0)
    at_ = rev / A
    at1 = F["rev_1y"] / F["assets_1y"].where(F["assets_1y"] > 0)
    cr = F["ca"] / F["cl"].where(F["cl"] > 0)
    fs = ((roa > 0).astype(float) + (ocf > 0).astype(float) + (roa > roa1).astype(float) + (ocf > F["ni"]).astype(float)
          + (g["net_issuance_inv"] >= 0).astype(float) + (gm > gm1).astype(float) + (at_ > at1).astype(float)
          + (cr > 1).astype(float) + (g["lev_inv"] > -0.5).astype(float))
    g["fscore"] = fs.where(roa.notna() & ocf.notna())
    return g
