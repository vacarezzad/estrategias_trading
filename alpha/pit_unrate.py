"""Desempleo EE.UU. point-in-time con el Real-Time Data Set de la Fed de Filadelfia (RUC, vintages trimestrales,
fechadas a mediados de feb/may/ago/nov).

Para cada fin de mes t se arma la historia de desempleo tal como se conocía: los meses cubiertos por la última vintage
publicada antes de t se toman de esa vintage; los meses posteriores (hasta t−1, como mucho 3) se toman de su
primera publicación disponible en una vintage posterior (valor casi en tiempo real, con revisiones menores).
Con esa historia se calcula empleo_ok_t = u_(t−1) <= promedio(u_(t−12)..u_(t−1)).
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from alpha import lib

F = os.path.join(lib.DATA, "pit", "rucqvmd.xlsx")


def _load():
    if not os.path.exists(F):
        return None
    x = pd.read_excel(F)
    x.index = pd.PeriodIndex(x.pop("DATE").str.replace(":", "-"), freq="M").to_timestamp("M")
    vint = {}
    for c in x.columns:
        yy, q = int(c[3:5]), int(c[6])
        y = 1900 + yy if yy >= 60 else 2000 + yy
        vint[pd.Timestamp(y, 3 * q - 1, 15)] = x[c].astype(float)
    return pd.DataFrame(vint).sort_index(axis=1)


def emp_ok_pit(months: pd.DatetimeIndex, window: int = 12) -> pd.Series | None:
    V = _load()
    if V is None:
        return None
    first_rel = V.apply(lambda r: r.dropna().iloc[0] if r.notna().any() else np.nan, axis=1)
    out = {}
    vdates = V.columns
    for t in months:
        avail = vdates[vdates <= t]
        if len(avail) == 0:
            continue
        v = V[avail[-1]].dropna()
        hist = v.loc[: t - pd.offsets.MonthEnd(1)]
        need = pd.date_range(hist.index[-1] + pd.offsets.MonthEnd(1), t - pd.offsets.MonthEnd(1), freq="ME")
        if len(need):
            hist = pd.concat([hist, first_rel.reindex(need)])
        h = hist.dropna().iloc[-window:]
        if len(h) < window:
            continue
        out[t] = bool(h.iloc[-1] <= h.mean())
    return pd.Series(out)


def known_at_month_end():  # compatibilidad: devuelve None (la versión PIT se pasa como empleo_ok directo)
    return None
