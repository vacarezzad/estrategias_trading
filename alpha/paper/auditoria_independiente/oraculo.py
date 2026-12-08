"""Oráculo independiente para auditar el paper trading de fase 3.

Reglas de independencia: este módulo NO importa nada de alpha.paper ni de alpha.fase2_spec, ni pandas. Reimplementa
desde el texto de la especificación y desde las reglas escritas en README.md:
  - la señal mensual (tendencia, empleo, peligro, caída, pánico) y las exposiciones;
  - la contabilidad de cada cartera a partir de los CSV crudos (csv del estándar de Python);
  - la valuación diaria y las métricas básicas (retorno acumulado, drawdown).
Si el sistema y el oráculo coinciden, la coincidencia no depende de compartir código.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os

COMISION, DERECHOS, IVA = 0.005, 0.0005, 0.21     # README §3 (tarifario IOL, escenario base)
TASA = (COMISION + DERECHOS) * (1 + IVA)           # 0,006655 por lado
CAPITAL_ARS = 1_000_000.0
RETENCION = 0.30                                    # retención de EE.UU. sobre dividendos (README)
RATIO = {"SPY": 60.0, "SPXL": 25.0}


def _fecha(x):
    import datetime as _dt
    return _dt.date.fromisoformat(x[:10])
EXPO_CTE = {"CTE_A": 1.379, "CTE_B": 1.120, "CTE_B2": 1.104, "CTE_C": 1.263, "SPY_BH": 1.0}


# ----------------------------------------------------------------------------- señal (texto de fase2_spec)
def _mean(xs):
    return sum(xs) / len(xs)


def senal(niveles: list[tuple[str, float]], desempleo: dict[str, float], t_idx: int | None = None) -> dict:
    """niveles: [(AAAA-MM-DD fin de mes, nivel)] ordenado. desempleo: {'AAAA-MM': tasa publicada} (meses sin dato
    ausentes). Devuelve banderas y exposiciones del mes t_idx (por defecto, el último)."""
    n = len(niveles)
    t = n - 1 if t_idx is None else t_idx
    meses = [d[:7] for d, _ in niveles]
    L = [v for _, v in niveles]

    def mes_menos(ym, k):
        y, m = int(ym[:4]), int(ym[5:7])
        m -= k
        while m <= 0:
            m += 12
            y -= 1
        return f"{y:04d}-{m:02d}"

    empates = set()

    def empleo_ok(i):
        # desempleo vigente en el mes i = dato del mes i−1; si falta, el último publicado (hasta 2 meses atrás)
        ref = mes_menos(meses[i], 1)
        cur = None
        for k in range(0, 3):
            v = desempleo.get(mes_menos(ref, k))
            if v is not None:
                cur = v
                break
        ventana = [desempleo[m] for m in (mes_menos(ref, k) for k in range(12)) if m in desempleo]
        if cur is None or len(ventana) < 10:
            return None
        if abs(cur - _mean(ventana)) < 1e-9:   # empate exacto: lo decide el redondeo de punto flotante
            empates.add(meses[i])
        return cur <= _mean(ventana)

    def tendencia_ok(i):
        if i < 9:
            return None
        return L[i] > _mean(L[i - 9: i + 1])

    def caida(i):
        return L[i] / max(L[: i + 1]) - 1 <= -0.15

    tr, em = tendencia_ok(t), empleo_ok(t)
    valido = tr is not None and em is not None
    em_b = bool(em)
    peligro = (tr is False) and (not em_b)
    panico = False
    for s in range(max(0, t - 11), t + 1):
        e_s = empleo_ok(s)
        if caida(s) and e_s:
            panico = True
    expo = {
        "A": 0.5 if peligro else 1.5,
        "B": 1.5 if panico else 1.0,
        "B2": 1.0 if peligro else (1.5 if panico else 1.0),
        "C": 0.5 if peligro else (1.75 if panico else 1.25),
    }
    return {"valido": valido, "tendencia_ok": bool(tr), "empleo_ok": em_b, "peligro": peligro,
            "caida": caida(t), "panico": panico, "expo": expo, "empates": sorted(empates)}


def pesos(e: float) -> dict:
    if e <= 1:
        return {"SPY": e, "SPXL": 0.0, "liquidez": 1 - e}
    w3 = (e - 1) / 2
    return {"SPY": 1 - w3, "SPXL": w3, "liquidez": 0.0}


# ----------------------------------------------------------------------------- lectura cruda
def leer(datos: str, nombre: str) -> list[dict]:
    p = os.path.join(datos, f"{nombre}.csv")
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def cadena_ok(datos: str, nombre: str) -> tuple[bool, str]:
    """Verificación de la cadena de hash reimplementada (no usa ledger.py)."""
    prev = "0" * 64
    for i, r in enumerate(leer(datos, nombre)):
        body = {k: v for k, v in r.items() if k not in ("hash", "hash_prev")}
        if r["hash_prev"] != prev:
            return False, f"fila {i + 2}: hash_prev"
        h = hashlib.sha256((prev + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
        if h != r["hash"]:
            return False, f"fila {i + 2}: hash"
        prev = h
    return True, "ok"


def f(x, default=float("nan")):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------------------------- contabilidad independiente
def _medio(m):
    b, a, u = f(m["bid"]), f(m["ask"]), f(m["ultimo"])
    return (b + a) / 2 if b > 0 and a >= b else u


def reconstruir(datos: str) -> dict:
    """Recorre corridas en orden; para cada corrida aplica sus ejecuciones con los precios de mercado.csv de esa
    corrida y compara con lo registrado. Devuelve errores y el estado final por cartera."""
    corridas = leer(datos, "corridas")
    mercado = leer(datos, "mercado")
    ejec = leer(datos, "ejecuciones")
    fotos = leer(datos, "carteras")
    libro = {}
    for r in mercado:
        if r["fuente"] == "data912" and r["simbolo"] in ("SPY", "SPXL"):
            libro[(r["run_id"], r["simbolo"])] = r
    macro = leer(datos, "macro")
    eventos = leer(datos, "eventos")
    orden = {c["run_id"]: i for i, c in enumerate(corridas)}

    def tenencia(k, sym, fecha_ex):
        q = 0
        for e in ejec:
            if e["cartera"] == k and e["simbolo"] == sym and e["fecha"] < fecha_ex:
                n = int(f(e["cant_ejecutada"], 0))
                q += n if e["lado"] in ("compra", "ajuste_ratio") else (-n if e["lado"] == "venta" else 0)
        return q

    def ratio_al(sym, fecha):
        r = RATIO[sym]
        for ev in sorted((x for x in eventos if x["tipo"] == "ratio_cedear" and x["simbolo"] == sym),
                         key=lambda x: x["fecha_ex"]):
            if ev["fecha_ex"] <= fecha:
                r = f(ev["valor"])
        return r

    errores, st, conservacion = [], {}, []
    for c in corridas:
        run = c["run_id"]
        fx = f(c["fx_ccl"])
        filas = [e for e in ejec if e["run_id"] == run]
        por_cartera = {}
        for e in filas:
            por_cartera.setdefault(e["cartera"], []).append(e)
        for k, es in por_cartera.items():
            s = st.setdefault(k, {"SPY": 0, "SPXL": 0, "cash_usd": 0.0, "aporte_ars": 0.0})
            mid = {}
            for sym in ("SPY", "SPXL"):
                m = libro.get((run, sym))
                mid[sym] = (f(m["bid"]) + f(m["ask"])) / 2 if m else float("nan")
            v_antes = None
            for e in es:
                if e["lado"] == "aporte":
                    usd = CAPITAL_ARS / fx
                    if abs(f(e["cash_usd_delta"]) - usd) > 1e-6:
                        errores.append(f"{run} {k}: aporte {e['cash_usd_delta']} != {usd}")
                    s["cash_usd"] += usd
                    s["aporte_ars"] += CAPITAL_ARS
                elif e["lado"] == "interes":
                    # T-bills − 1 pp (piso 0) × días corridos / 365 sobre el efectivo previo
                    irx = [r for r in macro if r["serie"] == "^IRX" and orden[r["run_id"]] <= orden[run]]
                    tasa = max(f(sorted(irx, key=lambda r: r["periodo"])[-1]["valor"]) / 100 - 0.01, 0) if irx else 0
                    ult = s.get("ult_interes", s.get("inicio"))
                    dias = (_fecha(e["fecha"]) - _fecha(ult)).days
                    esperado = s["cash_usd"] * tasa * dias / 365
                    if abs(f(e["cash_usd_delta"]) - esperado) > 1e-9:
                        errores.append(f"{run} {k}: interés {e['cash_usd_delta']} != {esperado}")
                    s["cash_usd"] += esperado
                    s["ult_interes"] = e["fecha"]
                elif e["lado"] == "dividendo":
                    sym, fex = e["simbolo"], e["senal"].split(":")[2]
                    ev = [r for r in eventos if r["tipo"] == "dividendo" and r["simbolo"] == sym and r["fecha_ex"] == fex
                          and orden[r["run_id"]] <= orden[run]]
                    q_ex = tenencia(k, sym, fex)
                    esperado = q_ex / ratio_al(sym, fex) * f(ev[-1]["valor"]) * (1 - RETENCION) if ev else float("nan")
                    if not abs(f(e["cash_usd_delta"]) - esperado) <= 1e-9:
                        errores.append(f"{run} {k}: dividendo {e['cash_usd_delta']} != {esperado}")
                    s["cash_usd"] += esperado
                elif e["lado"] == "ajuste_ratio":
                    s[e["simbolo"]] += int(f(e["cant_ejecutada"]))
                    s["cash_usd"] += f(e["cash_usd_delta"])
                if e["lado"] == "aporte":
                    s["inicio"] = e["fecha"]
            v_antes = s["SPY"] * mid["SPY"] + s["SPXL"] * mid["SPXL"] + s["cash_usd"] * fx
            costos = 0.0
            for e in es:
                if e["lado"] not in ("compra", "venta"):
                    continue
                sym, q = e["simbolo"], int(f(e["cant_ejecutada"], 0))
                m = libro.get((run, sym))
                if m is None:
                    errores.append(f"{run} {k} {sym}: sin libro")
                    continue
                px = f(m["ask"]) if e["lado"] == "compra" else f(m["bid"])
                tope = f(m["q_ask"]) if e["lado"] == "compra" else f(m["q_bid"])
                if q > 0 and abs(f(e["precio_ejecutable"]) - px) > 1e-9:
                    errores.append(f"{run} {k} {sym}: precio {e['precio_ejecutable']} != punta {px}")
                if q > tope:
                    errores.append(f"{run} {k} {sym}: {q} > punta {tope}")
                monto = q * px
                fees = monto * TASA
                for col, val in (("monto_ars", monto), ("comision_ars", monto * COMISION),
                                 ("derechos_ars", monto * DERECHOS), ("iva_ars", monto * (COMISION + DERECHOS) * IVA)):
                    if abs(f(e[col], 0) - val) > 1e-4:
                        errores.append(f"{run} {k} {sym}: {col} {e[col]} != {val:.6f}")
                if e["lado"] == "compra":
                    s[sym] += q
                    s["cash_usd"] -= (monto + fees) / fx
                else:
                    s[sym] -= q
                    s["cash_usd"] += (monto - fees) / fx
                costos += fees + abs(px - mid[sym]) * q
                if s[sym] < 0:
                    errores.append(f"{run} {k}: posición negativa {sym}")
            if s["cash_usd"] < -1e-9:
                errores.append(f"{run} {k}: efectivo negativo {s['cash_usd']}")
            v_desp = s["SPY"] * mid["SPY"] + s["SPXL"] * mid["SPXL"] + s["cash_usd"] * fx
            if all(not math.isnan(x) for x in mid.values()):
                # conservación: operar a la punta cuesta exactamente comisiones + medio spread; nada más
                d = (v_antes - v_desp) - costos
                conservacion.append((run, k, d))
                if abs(d) > 1e-4:
                    errores.append(f"{run} {k}: patrimonio cambia {d:.6f} ARS más allá de los costos")
        # fotos diarias de la corrida
        for p in (x for x in fotos if x["run_id"] == run):
            s = st.get(p["cartera"])
            if s is None:
                errores.append(f"{run} {p['cartera']}: foto sin ejecuciones")
                continue
            if s["SPY"] != int(f(p["qty_SPY"])) or s["SPXL"] != int(f(p["qty_SPXL"])):
                errores.append(f"{run} {p['cartera']}: cantidades {p['qty_SPY']}/{p['qty_SPXL']} != {s['SPY']}/{s['SPXL']}")
            if abs(s["cash_usd"] - f(p["cash_usd"])) > 1e-6:
                errores.append(f"{run} {p['cartera']}: efectivo {p['cash_usd']} != {s['cash_usd']}")
            mid = {}
            for sym in ("SPY", "SPXL"):
                m = libro.get((run, sym))
                b, a, u = (f(m["bid"]), f(m["ask"]), f(m["ultimo"])) if m else (0, 0, 0)
                mid[sym] = (b + a) / 2 if b > 0 and a >= b else u
                if not mid[sym] > 0:
                    # sin cotización: el último medio válido de una corrida ANTERIOR (nunca posterior)
                    previos = [orden[rr] for (rr, ss) in libro if ss == sym and orden.get(rr, 1e18) < orden[run]
                               and _medio(libro[(rr, ss)]) > 0]
                    rr = [r for r, i in orden.items() if previos and i == max(previos)]
                    mid[sym] = _medio(libro[(rr[0], sym)]) if rr else float("nan")
            v = s["SPY"] * mid["SPY"] + s["SPXL"] * mid["SPXL"] + s["cash_usd"] * fx
            if not (abs(v - f(p["valor_ars"])) <= 1e-4):
                errores.append(f"{run} {p['cartera']}: valor {p['valor_ars']} != {v:.4f}")
            if abs(v / fx - f(p["valor_usd"])) > 1e-6:
                errores.append(f"{run} {p['cartera']}: valor USD {p['valor_usd']} != {v / fx:.6f}")
    return {"errores": errores, "estado": st, "conservacion": conservacion}


def metricas(fotos: list[dict]) -> dict:
    """Retorno acumulado y drawdown por cartera desde las fotos (capital inicial incluido como punto 0)."""
    out = {}
    for k in sorted({p["cartera"] for p in fotos}):
        g = [p for p in fotos if p["cartera"] == k]
        cap = f(g[0]["capital_inicial_usd"])
        serie = [cap] + [f(p["valor_usd"]) for p in g]
        pico, dd_min = serie[0], 0.0
        for v in serie:
            pico = max(pico, v)
            dd_min = min(dd_min, v / pico - 1)
        out[k] = {"retorno": serie[-1] / cap - 1, "dd_max": dd_min, "dd_actual": serie[-1] / pico - 1}
    return out
