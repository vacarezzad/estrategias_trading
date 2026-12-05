"""Registro prospectivo (paper trading) de las estrategias congeladas de fase 2. SIN operaciones reales.

Corre una vez por día hábil durante la rueda de BYMA (objetivo 16:30 hora argentina) en GitHub Actions.
Los archivos son de solo agregado: una fila escrita no se recalcula ni se borra.

  libro.csv        foto del libro (mejor compra/venta, cantidades, último, volumen) de SPY, SPXL, SPYD, SPXLD
                   según data912 en cada corrida. Sirve para medir spread y profundidad reales del CEDEAR SPXL.
  senales.csv      una fila por estrategia y fin de mes: fecha y hora de registro, indicadores disponibles,
                   exposición objetivo, pesos por instrumento, precio de referencia (cierre del fin de mes),
                   precio ejecutable (punta del libro al ejecutar), spread y costo estimado.
  ejecuciones.csv  la orden de cada señal se "ejecuta" en la primera corrida dentro del horario de rueda
                   posterior al fin de mes, a la punta compradora o vendedora del libro de ese momento.
  seguimiento.csv  DERIVADO (se recalcula de los anteriores): valor diario en USD (subyacentes NYSE) de cada
                   estrategia, de SPY buy & hold y de la exposición constante equivalente fijada ex ante (EXPO_CTE).

La especificación es alpha/fase2_spec.py (congelada el 2026-12-05). No modificar durante la evaluación.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from alpha import costs  # noqa: E402
from alpha import fase2_spec as spec  # noqa: E402

TZ = "America/Argentina/Buenos_Aires"
UA = {"User-Agent": "Mozilla/5.0 (research paper log)"}
SYMS = ["SPY", "SPXL", "SPYD", "SPXLD"]
RATIO = {"SPY": 60.0, "SPXL": 25.0}  # verificados empíricamente (fase 2)
# exposición media histórica de cada estrategia (1955-2026, fase 1.5), fijada ex ante como benchmark constante
EXPO_CTE = {spec.NAMES["A"]: 1.379, spec.NAMES["B"]: 1.120, spec.NAMES["B2"]: 1.104, spec.NAMES["C"]: 1.263}
INICIO = "2026-11-30"  # primera señal del período prospectivo


def _path(n):
    return os.path.join(HERE, n)


def _append(name, rows):
    if not rows:
        return
    df = pd.DataFrame(rows)
    p = _path(name)
    df.to_csv(p, mode="a", header=not os.path.exists(p), index=False)


def now_ar():
    return pd.Timestamp.now(tz=TZ)


def in_session(t):
    return t.weekday() < 5 and dt.time(11, 0) <= t.time() <= dt.time(17, 0)


def book():
    r = requests.get("https://data912.com/live/arg_cedears", headers=UA, timeout=60)
    r.raise_for_status()
    b = pd.DataFrame(r.json())
    b = b[b.symbol.isin(SYMS)].set_index("symbol")
    return b


def closes():
    import yfinance as yf
    d = yf.download(["SPY", "SPXL", "SPY.BA", "SPXL.BA"], period="max", auto_adjust=False, progress=False)
    adj, cl = d["Adj Close"], d["Close"]
    adj.index = pd.to_datetime(adj.index).tz_localize(None)
    cl.index = adj.index
    return adj, cl


def unrate_bls():
    """Tasa de desempleo publicada por BLS (LNS14000000) tal como está hoy: queda registrada en cada señal."""
    y = dt.date.today().year
    body = {"seriesid": ["LNS14000000"], "startyear": str(y - 3), "endyear": str(y)}
    r = requests.post("https://api.bls.gov/publicAPI/v2/timeseries/data/", json=body, headers=UA, timeout=60)
    data = r.json()["Results"]["series"][0]["data"]
    s = pd.Series({pd.Timestamp(int(x["year"]), int(x["period"][1:]), 1) + pd.offsets.MonthEnd(0):
                   pd.to_numeric(x["value"], errors="coerce")
                   for x in data if x["period"].startswith("M") and x["period"] != "M13"}).sort_index()
    return s.dropna()  # BLS publica "-" en meses sin dato (p. ej. oct-2025, cierre del gobierno)


def last_month_end(adj, t):
    me = adj["SPY"].dropna().resample("ME").last().index
    me = me[me < pd.Timestamp(t.date()).replace(day=1)]
    return me[-1]


def instruments(e):
    if e <= 1:
        return {"SPY": e, "SPXL": 0.0, "liquidez": 1 - e}
    w3 = (e - 1) / 2
    return {"SPY": 1 - w3, "SPXL": w3, "liquidez": 0.0}


def main():
    t = now_ar()
    stamp = t.isoformat(timespec="seconds")
    try:
        b = book()
        _append("libro.csv", [{"hora": stamp, "en_rueda": in_session(t), "simbolo": s, "bid": r.px_bid, "ask": r.px_ask,
                               "q_bid": r.q_bid, "q_ask": r.q_ask, "ultimo": r.c, "volumen": r.v,
                               "spread": (r.px_ask - r.px_bid) / ((r.px_ask + r.px_bid) / 2) if r.px_ask > 0 and r.px_bid > 0 else np.nan}
                              for s, r in b.iterrows()])
    except Exception as e:  # noqa: BLE001
        print("libro: error", e)
        b = None
    adj, cl = closes()
    M = last_month_end(adj, t)
    sen = pd.read_csv(_path("senales.csv"), parse_dates=["fin_de_mes"]) if os.path.exists(_path("senales.csv")) else None
    have = set(sen.fin_de_mes) if sen is not None else set()
    if M >= pd.Timestamp(INICIO) and M not in have:
        lvl = adj["SPY"].dropna().resample("ME").last().loc[:M]
        u = unrate_bls()
        u_known = u.loc[: M - pd.offsets.MonthEnd(1)]  # spec: dato del mes t−1
        un = u_known.copy()
        un.index = un.index + pd.offsets.MonthEnd(1)  # valor conocido a fin de cada mes
        S = spec.signals(lvl, un.reindex(lvl.index))  # caída medida contra el máximo de toda la historia
        E = spec.exposures(S)
        s_last, e_last = S.iloc[-1], E.iloc[-1]
        prev = sen[sen.fin_de_mes == sen.fin_de_mes.max()].set_index("estrategia") if sen is not None else None
        rows = []
        for k, e in e_last.items():
            w = instruments(float(e))
            wprev = instruments(float(prev.loc[k, "exposicion"])) if prev is not None and k in prev.index else {"SPY": 0, "SPXL": 0}
            row = {"fin_de_mes": M.date(), "hora_registro": stamp, "estrategia": k, "exposicion": float(e),
                   "peso_SPY": w["SPY"], "peso_SPXL": w["SPXL"], "peso_liquidez": w["liquidez"],
                   "nivel_SPY_adj": float(lvl.iloc[-1]), "sma10": float(lvl.iloc[-10:].mean()),
                   "maximo_historico": float(adj["SPY"].dropna().loc[:M].max()),
                   "caida_desde_maximo": float(lvl.iloc[-1] / adj["SPY"].dropna().loc[:M].max() - 1),
                   "desempleo_t_1": float(u_known.iloc[-1]), "desempleo_mes": str(u_known.index[-1].date()),
                   "desempleo_media12": float(u_known.iloc[-12:].mean()),
                   **{f"senal_{c}": bool(s_last[c]) for c in ("tendencia_ok", "empleo_ok", "peligro", "caida", "panico")},
                   "ref_SPY_usd": float(cl["SPY"].loc[M]), "ref_SPXL_usd": float(cl["SPXL"].loc[M]),
                   "ref_SPY_ars": float(cl["SPY.BA"].loc[:M].dropna().iloc[-1]),
                   "ref_SPXL_ars": float(cl["SPXL.BA"].loc[:M].dropna().iloc[-1]),
                   "expo_cte_equivalente": EXPO_CTE[k], "estado": "pendiente"}
            for s in ("SPY", "SPXL"):
                row[f"delta_{s}"] = w[s] - wprev.get(s, 0)
            rows.append(row)
        _append("senales.csv", rows)
        print("señal registrada", M.date(), e_last.to_dict())
    # ejecución de señales pendientes, dentro de la rueda, a la punta del libro
    if b is not None and in_session(t) and os.path.exists(_path("senales.csv")):
        sen = pd.read_csv(_path("senales.csv"), parse_dates=["fin_de_mes"])
        ex = pd.read_csv(_path("ejecuciones.csv"), parse_dates=["fin_de_mes"]) if os.path.exists(_path("ejecuciones.csv")) else None
        done = set(zip(ex.fin_de_mes, ex.estrategia)) if ex is not None else set()
        rows = []
        for _, r in sen.iterrows():
            if (r.fin_de_mes, r.estrategia) in done:
                continue
            row = {"fin_de_mes": r.fin_de_mes.date(), "estrategia": r.estrategia, "hora_ejecucion": stamp}
            cost_total = 0.0
            for s in ("SPY", "SPXL"):
                d = float(r[f"delta_{s}"])
                q = b.loc[s]
                px = q.px_ask if d > 0 else q.px_bid
                mid = (q.px_ask + q.px_bid) / 2
                kind = "etf_liquido" if s == "SPY" else "iliquido"
                fee = costs.COMISION["base"] * costs.IVA + costs.DERECHOS * costs.IVA
                row.update({f"{s}_lado": "compra" if d > 0 else ("venta" if d < 0 else "-"), f"{s}_precio_ejecutable": px,
                            f"{s}_medio": mid, f"{s}_spread": (q.px_ask - q.px_bid) / mid if mid > 0 else np.nan,
                            f"{s}_cant_punta": q.q_ask if d > 0 else q.q_bid, f"{s}_delta_peso": d,
                            f"{s}_costo_modelo": costs.per_side(kind)})
                if d != 0 and mid > 0:
                    cost_total += abs(d) * (fee + abs(px / mid - 1))
            row["costo_efectivo_sobre_cartera"] = cost_total
            rows.append(row)
        _append("ejecuciones.csv", rows)
    seguimiento(adj, cl)


def seguimiento(adj, cl):
    """Valor diario en USD (subyacentes NYSE, cierre ajustado) desde la primera ejecución de cada estrategia.
    Los pesos derivan entre rebalanceos; el día de cada ejecución se vuelve al objetivo y se descuenta el costo
    efectivo registrado. Se recalcula entero desde los archivos de solo agregado (es determinístico) y se reescribe."""
    if not os.path.exists(_path("ejecuciones.csv")):
        return
    ex = pd.read_csv(_path("ejecuciones.csv"), parse_dates=["fin_de_mes"])
    ex["dia"] = pd.to_datetime(ex.hora_ejecucion, utc=True).dt.tz_convert(TZ).dt.tz_localize(None).dt.normalize()
    sen = pd.read_csv(_path("senales.csv"), parse_dates=["fin_de_mes"])
    r = adj[["SPY", "SPXL"]].pct_change()
    rows = []
    for k, g in ex.groupby("estrategia"):
        g = g.sort_values("dia")
        days = r.loc[g.dia.iloc[0]:].index
        w = wc = None
        nav = {"e": 1.0, "bh": 1.0, "c": 1.0}
        for d in days:
            if w is not None:  # retorno del día con pesos derivados
                rr = np.array([r.loc[d, "SPY"], r.loc[d, "SPXL"], 0.0])
                for key, ww in (("e", w), ("c", wc)):
                    port = float(ww @ rr)
                    nav[key] *= 1 + port
                    ww *= (1 + rr) / (1 + port)
                nav["bh"] *= 1 + float(rr[0])
            todays = g[g.dia == d]
            if len(todays):  # ejecución al cierre del día (aprox.: el precio ejecutable ya pagó la punta)
                a = todays.iloc[-1]
                srow = sen[(sen.fin_de_mes == a.fin_de_mes) & (sen.estrategia == k)].iloc[0]
                t_ = instruments(float(srow.exposicion))
                w = np.array([t_["SPY"], t_["SPXL"], t_["liquidez"]])
                c_ = instruments(float(srow.expo_cte_equivalente))  # el benchmark también se rebalancea
                wc = np.array([c_["SPY"], c_["SPXL"], c_["liquidez"]])
                nav["e"] *= 1 - float(a.costo_efectivo_sobre_cartera)
            rows.append({"fecha": d.date(), "estrategia": k, "nav": nav["e"], "nav_bh": nav["bh"], "nav_cte": nav["c"]})
    pd.DataFrame(rows).to_csv(_path("seguimiento.csv"), index=False)


if __name__ == "__main__":
    main()
