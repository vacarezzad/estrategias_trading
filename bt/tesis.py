"""Ronda 4 (dic-2026): tesis NUEVAS de baja rotación, todas implementables con CEDEARs de BYMA.

Ninguna es análisis técnico de entrar/salir de un activo (descartado en las rondas 1-3). Son ideas de
asignación con respaldo académico, que operan pocas veces por año porque en CEDEARs cada lado cuesta ~1,14%.

1. gem             Dual momentum de Antonacci (GEM): SPY vs internacional por retorno de L meses; si el
                   ganador no le gana a la liquidez, liquidez (no hay CEDEAR de bonos USA) u oro.
2. adm             Accelerating dual momentum: igual pero con puntaje 1+3+6 meses y SPY vs small/mid/intl.
3. voltarget       Volatility targeting (Moreira-Muir 2017): exposición al S&P = vol objetivo / vol reciente,
                   hasta 2x usando SPXL (3x) para la parte apalancada. Rebalanceo mensual con banda.
4. rp_lev          Paridad de riesgo SPY + oro, apalancada al nivel de riesgo objetivo con SPXL.
5. halloween       Estacionalidad "Sell in May": más exposición de noviembre a abril, menos de mayo a octubre.
6. dip_lev         Comprar el pánico: base 100% SPY; con VIX alto o caída fuerte del SPY sube a 1,5-2x por
                   unos meses y vuelve a 1x.
7. factor_mom      Rotación de factores con CEDEAR (RSP, SPHQ, VIG, IVE, IVW, IJH, SPY): el más fuerte.
                   factor_bh_*: buy & hold estructural de cada ETF de factor (referencia).
8. lowvol          Anomalía de baja volatilidad: las k acciones menos volátiles de los 30 CEDEARs, semestral.

Tickers sintéticos SPY3X (3x diario del S&P, para SPXL) y CASH (T-bills − 1 pp) en `bt/data.py`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import strategies as S
from .refine import UNIVERSE

FACTORS = ["SPY", "RSP", "SPHQ", "VIG", "IVE", "IVW", "IJH"]


def month_start(idx: pd.DatetimeIndex, months=None) -> np.ndarray:
    f = S.first_day_of_month(idx)
    if months is not None:
        f &= np.isin(idx.month, months)
    return f


FREQ_MONTHS = {"M": None, "3M": [1, 4, 7, 10], "6M": [1, 7]}


def ret(c: pd.DataFrame | pd.Series, n: int):
    return c / c.shift(n) - 1


def lev_weights(expo: float) -> dict:
    """Exposición al S&P (0..3) -> pesos SPY / SPY3X / liquidez con el mínimo de SPXL."""
    expo = float(np.clip(expo, 0, 3))
    if expo <= 1:
        return {"SPY": expo, "SPY3X": 0.0}
    x = (expo - 1) / 2  # (1-x)·1 + x·3 = expo
    return {"SPY": 1 - x, "SPY3X": x}


def from_exposure(idx, expo: pd.Series, reb: np.ndarray, band: float) -> pd.DataFrame:
    """Pasa una serie de exposición objetivo a pesos, rebalanceando solo en `reb` y si cambia más que `band`."""
    w = pd.DataFrame(np.nan, idx, ["SPY", "SPY3X"])
    cur = None
    ev = expo.values
    for i in np.nonzero(reb)[0]:
        e = ev[i]
        if not np.isfinite(e):
            continue
        if cur is None or abs(e - cur) > band:
            cur = e
            lw = lev_weights(e)
            w.iloc[i] = [lw["SPY"], lw["SPY3X"]]
    return w


# ---------------------------------------------------------------- 1. GEM
@S.strategy("gem", ["SPY", "EFA", "EEM", "GLD", "CASH"],
            grid={"intl": ["EFA", "EEM"], "L": [6, 9, 12], "out": ["cash", "GLD"]},
            default={"intl": "EFA", "L": 12, "out": "cash"},
            desc="SPY o internacional, el de mayor retorno de L meses; si ese retorno no supera a la liquidez, "
                 "sale a liquidez u oro. Mensual.")
def gem(px, intl="EFA", L=12, out="cash"):
    n = 21 * L
    c = px.close
    r = ret(c[["SPY", intl, "CASH"]], n)
    hist = c[intl].notna().rolling(n + 1).sum() > n
    if out == "GLD":
        hist &= c["GLD"].notna().rolling(22).sum() > 21
    cols = ["SPY", intl] + (["GLD"] if out == "GLD" else [])
    w = pd.DataFrame(np.nan, c.index, cols)
    reb = month_start(c.index) & hist.values
    for i in np.nonzero(reb)[0]:
        rs, ri, rc = r["SPY"].iloc[i], r[intl].iloc[i], r["CASH"].iloc[i]
        best, rb = ("SPY", rs) if rs >= ri else (intl, ri)
        row = dict.fromkeys(cols, 0.0)
        if rs > rc:  # Antonacci: el filtro absoluto se mira sobre el SPY
            row[best] = 1.0
        elif out == "GLD":
            row["GLD"] = 1.0
        w.iloc[i] = [row[k] for k in cols]
    return S.only_on_changes(w.dropna(how="all")).reindex(c.index)


# ---------------------------------------------------------------- 2. Accelerating dual momentum
@S.strategy("adm", ["SPY", "EFA", "IWM", "IJH", "EEM", "GLD", "CASH"],
            grid={"other": ["EFA", "IWM", "IJH", "EEM"], "out": ["cash", "GLD"]},
            default={"other": "EFA", "out": "cash"},
            desc="Puntaje = r1m + r3m + r6m. Si el mejor entre SPY y `other` es positivo, todo ahí; si no, "
                 "liquidez u oro. Mensual.")
def adm(px, other="EFA", out="cash"):
    c = px.close
    sc = sum(ret(c[["SPY", other]], 21 * m) for m in (1, 3, 6))
    hist = c[other].notna().rolling(127).sum() > 126
    if out == "GLD":
        hist &= c["GLD"].notna().rolling(22).sum() > 21
    cols = ["SPY", other] + (["GLD"] if out == "GLD" else [])
    w = pd.DataFrame(np.nan, c.index, cols)
    for i in np.nonzero(month_start(c.index) & hist.values)[0]:
        s = sc.iloc[i]
        best = s.idxmax()
        row = dict.fromkeys(cols, 0.0)
        if s[best] > 0:
            row[best] = 1.0
        elif out == "GLD":
            row["GLD"] = 1.0
        w.iloc[i] = [row[k] for k in cols]
    return S.only_on_changes(w.dropna(how="all")).reindex(c.index)


# ---------------------------------------------------------------- 3. Volatility targeting
@S.strategy("voltarget", ["SPY", "SPY3X", "CASH"],
            grid={"tv": [0.12, 0.15, 0.18, 0.21], "n": [21, 63], "lmax": [1.5, 2.0], "band": [0.1, 0.25]},
            default={"tv": 0.18, "n": 21, "lmax": 2.0, "band": 0.25},
            desc="Exposición al S&P = tv / vol realizada de n días (tope lmax, usa SPXL arriba de 1x). "
                 "Mensual, solo si la exposición cambia más que `band`.")
def voltarget(px, tv=0.18, n=21, lmax=2.0, band=0.25):
    c = px.close["SPY"]
    vol = c.pct_change().rolling(n).std() * np.sqrt(252)
    expo = (tv / vol).clip(upper=lmax)
    return from_exposure(c.index, expo, month_start(c.index), band)


@S.strategy("lev_fijo", ["SPY", "SPY3X", "CASH"],
            grid={"expo": [1.25, 1.5, 2.0]}, default={"expo": 1.5},
            desc="Control: exposición constante al S&P (SPY + SPXL), rebalanceo mensual con banda de 0,1.")
def lev_fijo(px, expo=1.5):
    c = px.close["SPY"]
    lw = lev_weights(expo)
    # la deriva se corrige solo si el peso de SPXL se aparta más de 0,05 (≈0,1 de exposición) del objetivo
    w = pd.DataFrame(np.nan, c.index, ["SPY", "SPY3X"])
    w.iloc[0] = [lw["SPY"], lw["SPY3X"]]
    r = c.pct_change().fillna(0).values
    x, x0 = lw["SPY3X"], lw["SPY3X"]
    ms = month_start(c.index)
    for i in range(1, len(c)):
        g3, g1 = 1 + 3 * r[i], 1 + r[i]
        x = x * g3 / (x * g3 + (1 - x) * g1)
        if ms[i] and abs(x - x0) > 0.05:
            w.iloc[i] = [lw["SPY"], lw["SPY3X"]]
            x = x0
    return w


# ---------------------------------------------------------------- 4. Paridad de riesgo apalancada
@S.strategy("rp_lev", ["SPY", "SPY3X", "GLD", "CASH"],
            grid={"tv": [0.10, 0.13, 0.16, 0.19], "n": [63, 126], "freq": ["M", "3M"], "lmax": [1.5, 2.0]},
            default={"tv": 0.13, "n": 126, "freq": "3M", "lmax": 2.0},
            desc="Pesos SPY/oro por inversa de la volatilidad, escalados a la vol objetivo con la covarianza de n días; "
                 "la exposición al S&P por encima de 1x va por SPXL (el oro no se apalanca). Banda 0,1.")
def rp_lev(px, tv=0.13, n=126, freq="3M", lmax=2.0):
    c = px.close[["SPY", "GLD"]]
    r = c.pct_change(fill_method=None)
    w = pd.DataFrame(np.nan, c.index, ["SPY", "SPY3X", "GLD"])
    hist = c["GLD"].notna().rolling(n + 1).sum() > n
    cur = None
    for i in np.nonzero(month_start(c.index, FREQ_MONTHS[freq]) & hist.values)[0]:
        win = r.iloc[i - n + 1: i + 1].dropna()
        cov = win.cov().values * 252
        iv = 1 / np.sqrt(np.diag(cov))
        b = iv / iv.sum()
        pv = float(np.sqrt(b @ cov @ b))
        k = tv / pv
        e_spy, e_gld = b[0] * k, b[1] * k
        e_gld = min(e_gld, 1.0)
        e_spy = min(e_spy, lmax)
        # la suma de pesos no puede pasar de 1: con oro + SPY + SPXL, SPY·1 + SPXL·3 = e_spy
        tgt = np.array([e_spy, e_gld])
        if cur is not None and np.abs(tgt - cur).max() <= 0.1:
            continue
        cur = tgt
        # SPY·1 + SPXL·3 = e_spy con SPY + SPXL + oro <= 1 y el mínimo de SPXL
        x = max(0.0, (e_spy + e_gld - 1) / 2)
        spy = e_spy - 3 * x
        if spy < 0:
            spy, x = 0.0, e_spy / 3
            e_gld = min(e_gld, 1 - x)
        w.iloc[i] = [spy, x, e_gld]
    return w


# ---------------------------------------------------------------- 5. Halloween
@S.strategy("halloween", ["SPY", "SPY3X", "CASH"],
            grid={"hi": [1.0, 1.5, 2.0], "lo": [0.0, 0.5, 1.0]},
            default={"hi": 1.0, "lo": 0.0},
            desc="Exposición `hi` al S&P de noviembre a abril y `lo` de mayo a octubre. Cambia el primer día hábil "
                 "de noviembre y de mayo (2 operaciones por año).")
def halloween(px, hi=1.0, lo=0.0):
    idx = px.index
    winter = np.isin(idx.month, [11, 12, 1, 2, 3, 4])
    expo = pd.Series(np.where(winter, hi, lo), idx, dtype=float)
    reb = month_start(idx, [5, 11])
    reb[0] = True
    return from_exposure(idx, expo, reb, band=-1)  # band<0: siempre fija el objetivo en las fechas de cambio


# ---------------------------------------------------------------- 6. Comprar el pánico con apalancamiento
@S.strategy("dip_lev", ["SPY", "SPY3X", "^VIX", "CASH"],
            grid={"kind": ["vix", "dd"], "lvl": [1, 2, 3], "L": [1.5, 2.0], "H": [3, 6, 12]},
            default={"kind": "vix", "lvl": 2, "L": 1.5, "H": 6},
            desc="Base 100% SPY. Disparo: VIX al cierre >= 25/30/35 (lvl 1/2/3) o caída del SPY desde su máximo "
                 "de 252 días >= 10/15/20%. Al dispararse, exposición L por H meses; después vuelve a 1x.")
def dip_lev(px, kind="vix", lvl=2, L=1.5, H=6):
    c = px.close["SPY"]
    if kind == "vix":
        trig = px.close["^VIX"] >= {1: 25, 2: 30, 3: 35}[lvl]
    else:
        trig = c / c.rolling(252, min_periods=1).max() - 1 <= -{1: 0.10, 2: 0.15, 3: 0.20}[lvl]
    tv = trig.fillna(False).values
    idx = c.index
    w = pd.DataFrame(np.nan, idx, ["SPY", "SPY3X"])
    w.iloc[0] = [1.0, 0.0]
    until = None
    lw = lev_weights(L)
    for i in range(len(idx)):
        d = idx[i]
        if until is not None and d >= until:
            w.iloc[i] = [1.0, 0.0]
            until = None
        if until is None and tv[i] and i > 0:
            w.iloc[i] = [lw["SPY"], lw["SPY3X"]]
            until = d + pd.DateOffset(months=H)
    return w


# ---------------------------------------------------------------- 7. Factores con CEDEAR
@S.strategy("factor_mom", FACTORS + ["CASH"],
            grid={"look": [6, 12], "k": [1, 2], "freq": ["3M", "6M"], "skip": [0, 1]},
            default={"look": 12, "k": 1, "freq": "6M", "skip": 1},
            desc="Rotación entre SPY y 6 ETFs de factor con CEDEAR (equiponderado, calidad, dividendos crecientes, "
                 "valor, crecimiento, mid caps): los k de mayor retorno de `look` meses (salteando `skip` mes).")
def factor_mom(px, look=12, k=1, freq="6M", skip=1):
    c = px.close[FACTORS]
    s = c.shift(21 * skip) / c.shift(21 * look) - 1
    ok = s.notna().all(axis=1)
    w = pd.DataFrame(np.nan, c.index, FACTORS)
    held = []
    for i in np.nonzero(month_start(c.index, FREQ_MONTHS[freq]) & ok.values)[0]:
        top = list(s.iloc[i].sort_values(ascending=False).index[:k])
        if set(top) == set(held):
            continue
        held = top
        w.iloc[i] = 0.0
        w.loc[c.index[i], held] = 1.0 / k
    return w


def _bh(t):
    def f(px):
        c = px.close[t]
        w = pd.DataFrame(np.nan, c.index, [t])
        i = int(np.argmax(c.notna().values))
        w.iloc[i] = 1.0
        return w
    return f


for _t in ["RSP", "SPHQ", "VIG", "IVE", "IVW", "IJH", "IWM", "QQQ"]:
    S.strategy(f"factor_bh_{_t}", [_t, "CASH"], desc=f"Referencia: buy & hold de {_t}.")(_bh(_t))


@S.strategy("factor_ew", FACTORS + ["CASH"],
            desc="Referencia: los 7 ETFs de factor en partes iguales, rebalanceo anual (enero).")
def factor_ew(px):
    c = px.close[FACTORS]
    ok = c.notna().all(axis=1).values
    w = pd.DataFrame(np.nan, c.index, FACTORS)
    reb = month_start(c.index, [1]) & ok
    first = int(np.argmax(ok))
    reb[first] = True
    w.iloc[np.nonzero(reb)[0]] = 1.0 / len(FACTORS)
    return w


# ---------------------------------------------------------------- 8. Baja volatilidad en acciones
@S.strategy("lowvol", UNIVERSE + ["CASH"],
            grid={"k": [5, 8, 10], "n": [126, 252], "freq": ["3M", "6M"]},
            default={"k": 8, "n": 252, "freq": "6M"},
            desc="Las k acciones de menor volatilidad de n días entre los 30 CEDEARs, partes iguales; rebalanceo "
                 "trimestral/semestral, solo cambia lo que sale del top k + 2.")
def lowvol(px, k=8, n=252, freq="6M"):
    c = px.close[UNIVERSE]
    vol = c.pct_change(fill_method=None).rolling(n).std()
    vol = vol.where(c.notna().rolling(n + 1).sum() > n)
    idx = c.index
    w = pd.DataFrame(np.nan, idx, UNIVERSE)
    held: list[str] = []
    for i in np.nonzero(month_start(idx, FREQ_MONTHS[freq]) & (idx >= pd.Timestamp("2004-01-01")))[0]:
        row = vol.iloc[i].dropna().sort_values()
        if len(row) < k + 2:
            continue
        ranked = list(row.index)
        keep = [t for t in held if t in ranked[: k + 2]]
        held = keep + [t for t in ranked if t not in keep][: k - len(keep)]
        w.iloc[i] = 0.0
        w.loc[idx[i], held] = 1.0 / k
    return w
