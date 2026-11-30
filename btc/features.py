"""Features para BTC, todas calculadas con información disponible al CIERRE de cada barra (sin mirar adelante).

Las ventanas se definen en días y se convierten a barras con `bpd` (barras por día: 1 diario, 6 en 4h).
Grupos:
- tendencia: primaria (MA200d), secundaria (MA50d), terciaria (MA20d): distancia, pendiente, alineación.
- momentum/osciladores: retornos multi-horizonte, RSI, estocástico, MACD, Bollinger.
- volatilidad: realizada, ATR, ratio corto/largo.
- volumen/VWAP: z-score de volumen, VWAP rolling 20/50d, OBV normalizado.
- ciclo: fase del ciclo de halving (fechas fijas conocidas de antemano), DPO, Pi-cycle, drawdown desde ATH,
  posición en el rango de 52 semanas.
- macro (diario, con 1 día de rezago): VIX, tasas (fed funds, 2y, 10y, pendiente), dólar (DXY), funding.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HALVINGS = pd.to_datetime(["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20", "2028-04-15"])

GROUPS: dict[str, list[str]] = {}


def _rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    pc = df["Close"].shift(1)
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - pc).abs(), (df["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def halving_phase(idx: pd.DatetimeIndex) -> pd.DataFrame:
    pos = np.searchsorted(HALVINGS.values, idx.values, side="right") - 1
    pos = np.clip(pos, 0, len(HALVINGS) - 2)
    last, nxt = HALVINGS.values[pos], HALVINGS.values[pos + 1]
    frac = (idx.values - last) / (nxt - last)
    frac = np.where(idx.values < HALVINGS.values[0], np.nan, frac).astype(float)
    return pd.DataFrame({"halv_phase": frac, "halv_sin": np.sin(2 * np.pi * frac),
                         "halv_cos": np.cos(2 * np.pi * frac)}, index=idx)


def build(df: pd.DataFrame, bpd: int, macro: pd.DataFrame | None = None) -> pd.DataFrame:
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    w = lambda d: max(int(round(d * bpd)), 2)  # noqa: E731
    f = {}
    g = {k: [] for k in ["tendencia", "momentum", "volatilidad", "volumen", "ciclo", "macro"]}

    def add(group, name, s):
        f[name] = s
        g[group].append(name)

    # --- tendencias (Dow): terciaria 20d, secundaria 50d, primaria 200d
    mas = {}
    for name, d in [("ter", 20), ("sec", 50), ("pri", 200)]:
        m = c.rolling(w(d)).mean()
        mas[name] = m
        add("tendencia", f"dist_ma_{name}", c / m - 1)
        add("tendencia", f"slope_ma_{name}", m / m.shift(w(max(d // 4, 5))) - 1)
    add("tendencia", "ter_gt_sec", (mas["ter"] > mas["sec"]).astype(float))
    add("tendencia", "sec_gt_pri", (mas["sec"] > mas["pri"]).astype(float))
    add("tendencia", "align", np.sign(c - mas["ter"]) + np.sign(mas["ter"] - mas["sec"]) + np.sign(mas["sec"] - mas["pri"]))
    ema_f, ema_s = c.ewm(span=w(12), adjust=False).mean(), c.ewm(span=w(26), adjust=False).mean()
    macd = ema_f - ema_s
    add("tendencia", "macd_hist", (macd - macd.ewm(span=w(9), adjust=False).mean()) / c)

    # --- momentum
    for d in [1, 3, 7, 14, 30, 90, 180, 365]:
        add("momentum", f"ret_{d}d", np.log(c / c.shift(w(d) if d > 0 else 1)))
    if bpd > 1:
        add("momentum", "ret_1bar", np.log(c / c.shift(1)))
    add("momentum", "rsi14", _rsi(c, w(14)))
    add("momentum", "rsi_bar14", _rsi(c, 14))
    ll, hh = l.rolling(w(14)).min(), h.rolling(w(14)).max()
    add("momentum", "stoch14", (c - ll) / (hh - ll))
    m20, s20 = c.rolling(w(20)).mean(), c.rolling(w(20)).std()
    add("momentum", "bb_pctb", (c - (m20 - 2 * s20)) / (4 * s20))

    # --- volatilidad
    lr = np.log(c / c.shift(1))
    for d in [7, 30, 90]:
        add("volatilidad", f"rvol_{d}d", lr.rolling(w(d)).std() * np.sqrt(365 * bpd))
    a14 = atr(df, w(14))
    add("volatilidad", "atr_pct", a14 / c)
    add("volatilidad", "vol_ratio", f["rvol_7d"] / f["rvol_90d"])
    add("volatilidad", "bb_width", 4 * s20 / m20)

    # --- volumen y VWAP
    lv = np.log1p(v)
    add("volumen", "vol_z30", (lv - lv.rolling(w(30)).mean()) / lv.rolling(w(30)).std())
    add("volumen", "vol_ratio_7_30", v.rolling(w(7)).mean() / v.rolling(w(30)).mean())
    tp = (h + l + c) / 3
    for d in [20, 50]:
        vw = (tp * v).rolling(w(d)).sum() / v.rolling(w(d)).sum()
        add("volumen", f"dist_vwap{d}", c / vw - 1)
    obv = (np.sign(c.diff()).fillna(0) * v)
    add("volumen", "obv_norm20", obv.rolling(w(20)).sum() / v.rolling(w(20)).sum())

    # --- ciclo
    hp = halving_phase(df.index)
    for col in hp:
        add("ciclo", col, hp[col])
    n = w(20)
    add("ciclo", "dpo20", (c.shift(n // 2 + 1) - c.rolling(n).mean()) / c)
    add("ciclo", "pi_cycle", c.rolling(w(111)).mean() / (2 * c.rolling(w(350)).mean()))
    add("ciclo", "dd_ath", c / c.cummax() - 1)
    lo52, hi52 = l.rolling(w(365)).min(), h.rolling(w(365)).max()
    add("ciclo", "pos_52w", (c - lo52) / (hi52 - lo52))

    out = pd.DataFrame(f, index=df.index)

    # --- macro: series diarias, se usan con 1 día de rezago (lo publicado hasta el día anterior)
    if macro is not None and len(macro):
        m = macro.sort_index().copy()
        m.index = m.index + pd.Timedelta(days=1)
        m = m.reindex(m.index.union(out.index)).ffill().reindex(out.index)
        for col in m.columns:
            add("macro", col, m[col])
            out[col] = m[col]

    GROUPS.clear()
    GROUPS.update(g)
    return out.replace([np.inf, -np.inf], np.nan)


def macro_frame(vix: pd.Series | None, rates: pd.DataFrame | None, dxy: pd.Series | None,
                funding: pd.Series | None) -> pd.DataFrame:
    """Construye features macro diarias a partir de series crudas (índice = fecha del dato)."""
    cols = {}
    if vix is not None:
        vix = vix.dropna()
        cols["vix"] = vix
        cols["vix_chg5"] = np.log(vix / vix.shift(5))
        cols["vix_rel50"] = vix / vix.rolling(50).mean() - 1
    if rates is not None:
        r = rates.ffill()
        if "DFF" in r:
            cols["fed_funds"] = r["DFF"]
            cols["fed_chg90"] = r["DFF"] - r["DFF"].shift(90)
        if "DGS10" in r:
            cols["ust10"] = r["DGS10"]
            cols["ust10_chg20"] = r["DGS10"] - r["DGS10"].shift(20)
        if "DGS10" in r and "DGS2" in r:
            cols["slope_10_2"] = r["DGS10"] - r["DGS2"]
        elif "DGS10" in r and "DFF" in r:
            cols["slope_10_3m"] = r["DGS10"] - r["DFF"]
        if "T10YIE" in r:
            cols["breakeven10"] = r["T10YIE"]
    if dxy is not None:
        dxy = dxy.dropna()
        cols["dxy_ret20"] = np.log(dxy / dxy.shift(20))
        cols["dxy_rel200"] = dxy / dxy.rolling(200).mean() - 1
    if funding is not None:
        fd = funding.resample("D").mean() * 24 * 365  # anualizado
        cols["funding_7d"] = fd.rolling(7, min_periods=3).mean()
        cols["funding_30d"] = fd.rolling(30, min_periods=10).mean()
    if not cols:
        return pd.DataFrame()
    m = pd.concat({k: s for k, s in cols.items()}, axis=1)
    return m.ffill()
