"""Eventos corporativos y rendimiento de la liquidez (correcciones A1 y A2 de la auditoría pre-ejecución).

A1. Dividendos: el CEDEAR paga al tenedor el dividendo del subyacente, en USD y neto de la retención de EE.UU.
    Se acredita en la primera corrida en rueda con fecha >= fecha ex, a las carteras que tenían el CEDEAR al cierre
    del día hábil anterior a la fecha ex: cantidad / ratio × dividendo por acción × (1 − RETENCION_DIV).
    Desdoblamientos del subyacente: se registran y generan un incidente (BYMA puede o no cambiar el ratio).
    Cambios de ratio del CEDEAR: se cargan a mano en eventos_cedear.csv (fecha_efectiva, simbolo, ratio_anterior,
    ratio_nuevo, fuente) y se aplican a la cantidad (la fracción se liquida en efectivo al precio medio).
    Guardia: si la prima de un CEDEAR contra su valor teórico supera ±15%, se bloquea la corrida (posible cambio de
    ratio no cargado).
A2. Liquidez: rinde la tasa de T-bills (^IRX) − 1 pp, piso 0 (fase2_spec). Se devenga en días corridos / 365 sobre el
    efectivo en USD, en cada corrida en rueda, por los días transcurridos desde el último devengamiento.
"""
from __future__ import annotations

import csv
import math
import os

from alpha.paper import motor

HERE = os.path.dirname(os.path.abspath(__file__))
RETENCION_DIV = 0.30          # retención de EE.UU. a no residentes sin convenio (Argentina); a confirmar con el custodio
SPREAD_TBILL = 0.01           # fase2_spec: T-bills − 1 pp
UMBRAL_PRIMA_RATIO = 0.15
MANUAL = os.path.join(HERE, "eventos_cedear.csv")
LADOS_EVENTO = ("dividendo", "interes", "ajuste_ratio")


def leer_manual() -> list[dict]:
    if not os.path.exists(MANUAL):
        return []
    with open(MANUAL, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("fecha_efectiva")]


def ratio_vigente(sym: str, fecha: str, eventos: list[dict]) -> float:
    r = motor.RATIO[sym]
    for e in sorted((e for e in eventos if e["tipo"] == "ratio_cedear" and e["simbolo"] == sym),
                    key=lambda e: e["fecha_ex"]):
        if e["fecha_ex"] <= fecha:
            r = float(e["valor"])
    return r


def vigentes(eventos: list[dict]) -> dict:
    """Último valor registrado por (tipo, símbolo, fecha) (las revisiones reemplazan)."""
    out = {}
    for e in eventos:
        out[(e["tipo"], e["simbolo"], e["fecha_ex"])] = e
    return out


def cantidad_al(ejec: list[dict], cartera: str, sym: str, fecha_limite: str) -> int:
    """CEDEARs en cartera al cierre del día anterior a fecha_limite (operaciones con fecha < fecha_limite)."""
    q = 0
    for r in ejec:
        if r["cartera"] != cartera or r["simbolo"] != sym or r["fecha"] >= fecha_limite:
            continue
        n = int(float(r.get("cant_ejecutada") or 0))
        if r["lado"] in ("compra", "ajuste_ratio"):
            q += n
        elif r["lado"] == "venta":
            q -= n
    return q


def tasa_liquidez(irx_pct: float) -> float:
    return max(irx_pct / 100 - SPREAD_TBILL, 0.0)


def interes(cash_usd: float, irx_pct: float, dias: int) -> float:
    if cash_usd <= 0 or dias <= 0 or math.isnan(irx_pct):
        return 0.0
    return cash_usd * tasa_liquidez(irx_pct) * dias / 365
