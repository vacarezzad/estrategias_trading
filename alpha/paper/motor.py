"""Motor de paper trading de fase 3: funciones puras (sin red ni disco) para ejecutar y valuar carteras virtuales.

Supuestos de ejecución (iguales para las 9 carteras):
  - Instrumentos: CEDEAR SPY (60:1) y CEDEAR SPXL (25:1) en pesos, liquidación estándar de BYMA.
  - La liquidez se mantiene en dólares (CCL); para comprar o vender CEDEARs se convierte al CCL implícito de GGAL
    vigente en la corrida, sin costo de conversión (limitación documentada en README).
  - Cantidades enteras de CEDEARs. Venta a la mejor punta compradora (bid), compra a la mejor punta vendedora (ask).
  - Liquidez: solo se ejecuta hasta la cantidad publicada en la mejor punta. El remanente queda PENDIENTE, se registra
    como incidente y se reintenta en la próxima corrida en rueda (nunca se supone una ejecución completa).
  - Costos explícitos: comisión 0,5% + derechos de mercado 0,05%, ambos + IVA 21% (alpha/costs.py, escenario base).
    Costo implícito: spread = |precio ejecutado − punto medio| × cantidad. Deslizamiento dentro de la mejor punta = 0
    (no hay datos de profundidad gratuitos más allá de la mejor punta). Impuestos de transacción: 0 (no hay impuesto
    de sellos en operaciones de CEDEAR en BYMA); el impuesto a las ganancias no se modela.
  - Cada cartera se evalúa como si operara sola (las 9 no compiten por la misma punta); la demanda conjunta queda
    registrada para auditar.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from alpha import costs
from alpha import fase2_spec as spec

RATIO = {"SPY": 60.0, "SPXL": 25.0}       # verificados empíricamente en fase 2
SIMBOLOS = ("SPY", "SPXL")
KIND = {"SPY": "etf_liquido", "SPXL": "iliquido"}
CAPITAL_INICIAL_ARS = 1_000_000.0
TASA_COMISION = costs.COMISION["base"]
TASA_DERECHOS = costs.DERECHOS
IVA = costs.IVA

# exposición media histórica de cada estrategia (1955-2026), fijada ex ante en fase 1.5/2. No se recalibra.
EXPO_CTE = {"A": 1.379, "B": 1.120, "B2": 1.104, "C": 1.263}

CARTERAS = (
    {"id": "A", "nombre": spec.NAMES["A"], "tipo": "estrategia"},
    {"id": "B", "nombre": spec.NAMES["B"], "tipo": "estrategia"},
    {"id": "B2", "nombre": spec.NAMES["B2"], "tipo": "estrategia"},
    {"id": "C", "nombre": spec.NAMES["C"], "tipo": "estrategia"},
    {"id": "SPY_BH", "nombre": "SPY comprar y mantener", "tipo": "bh"},
    {"id": "CTE_A", "nombre": f"Exposición constante {EXPO_CTE['A']}x (equiv. A)", "tipo": "cte", "ref": "A"},
    {"id": "CTE_B", "nombre": f"Exposición constante {EXPO_CTE['B']}x (equiv. B)", "tipo": "cte", "ref": "B"},
    {"id": "CTE_B2", "nombre": f"Exposición constante {EXPO_CTE['B2']}x (equiv. B2)", "tipo": "cte", "ref": "B2"},
    {"id": "CTE_C", "nombre": f"Exposición constante {EXPO_CTE['C']}x (equiv. C)", "tipo": "cte", "ref": "C"},
)
IDS = tuple(c["id"] for c in CARTERAS)
CARTERA = {c["id"]: c for c in CARTERAS}
ID_POR_NOMBRE = {v: k for k, v in spec.NAMES.items()}


def instruments(e: float) -> dict:
    """Regla de implementación congelada: e<=1 -> e en SPY y el resto líquido; e>1 -> w3=(e−1)/2 en SPXL."""
    e = float(e)
    if e <= 1:
        return {"SPY": e, "SPXL": 0.0, "liquidez": 1.0 - e}
    w3 = (e - 1) / 2
    return {"SPY": 1 - w3, "SPXL": w3, "liquidez": 0.0}


def exposicion_objetivo(cartera_id: str, expos_senal: dict) -> float:
    """expos_senal: {'A': 1.5, 'B': 1.0, ...} de la señal mensual vigente."""
    c = CARTERA[cartera_id]
    if c["tipo"] == "estrategia":
        return float(expos_senal[cartera_id])
    if c["tipo"] == "cte":
        return EXPO_CTE[c["ref"]]
    return 1.0


@dataclass
class Punta:
    bid: float
    ask: float
    q_bid: float
    q_ask: float
    ultimo: float = float("nan")

    @property
    def valida(self) -> bool:
        return self.bid > 0 and self.ask > 0 and self.ask >= self.bid

    @property
    def medio(self) -> float:
        if self.valida:
            return (self.bid + self.ask) / 2
        return self.ultimo if self.ultimo and self.ultimo > 0 else float("nan")


@dataclass
class Estado:
    qty: dict = field(default_factory=lambda: {"SPY": 0, "SPXL": 0})
    cash_usd: float = 0.0

    def copia(self):
        return Estado(dict(self.qty), self.cash_usd)


def valuar(est: Estado, libro: dict, fx: float) -> dict:
    """Valor a punto medio (o último si no hay puntas). fx = ARS por USD (CCL)."""
    v = {s: (est.qty[s] * libro[s].medio if est.qty[s] else 0.0) for s in SIMBOLOS}  # 0 × precio faltante = 0
    cash_ars = est.cash_usd * fx
    tot = sum(v.values()) + cash_ars
    w = {s: (v[s] / tot if tot > 0 else 0.0) for s in SIMBOLOS}
    w["liquidez"] = cash_ars / tot if tot > 0 else 0.0
    return {"valor_ars": tot, "valor_usd": tot / fx, "pesos": w,
            "exposicion_efectiva": w["SPY"] + 3 * w["SPXL"], "valor_SPY_ars": v["SPY"], "valor_SPXL_ars": v["SPXL"]}


def tasa_fees() -> float:
    return (TASA_COMISION + TASA_DERECHOS) * IVA


def _fees(monto: float) -> dict:
    com, der = monto * TASA_COMISION, monto * TASA_DERECHOS
    iva = (com + der) * (IVA - 1)
    return {"comision_ars": com, "derechos_ars": der, "iva_ars": iva, "impuestos_ars": 0.0}


def rebalancear(est: Estado, pesos_obj: dict, libro: dict, fx: float, ref_ars: dict | None = None):
    """Lleva la cartera hacia los pesos objetivo con lo que el libro permite. Devuelve (estado_nuevo, filas, completo).

    filas: una por símbolo (aunque no se opere), con todos los componentes de costo.
    completo: False si quedó cantidad sin ejecutar por falta de cantidad en la punta o libro inválido.
    Faltantes por redondeo a enteros o por efectivo insuficiente para un CEDEAR más NO dejan la orden pendiente.
    """
    ref_ars = ref_ars or {}
    new = est.copia()
    val = valuar(est, libro, fx)
    V = val["valor_ars"]
    deseo = {}
    for s in SIMBOLOS:
        m = libro[s].medio
        ok = m and m > 0 and not math.isnan(m) and not math.isnan(V)
        tgt = int(math.floor(pesos_obj[s] * V / m + 1e-9)) if ok else est.qty[s]
        deseo[s] = tgt - est.qty[s]
        if not ok and pesos_obj[s] > 0 and est.qty[s] == 0:
            deseo[s] = 0  # sin precio no se puede dimensionar: queda pendiente (ver abajo)
    filas, completo = {}, True
    # ventas primero (liberan efectivo); en compras va primero SPXL: cada CEDEAR SPXL mueve 3 veces más exposición,
    # así el faltante por redondeo o por comisiones cae sobre SPY, que es más fino
    orden = sorted(SIMBOLOS, key=lambda s: (deseo[s] >= 0, s != "SPXL"))
    for s in orden:
        d, p = deseo[s], libro[s]
        lado = "venta" if d < 0 else ("compra" if d > 0 else "-")
        fila = {"simbolo": s, "lado": lado, "cant_deseada": abs(d), "cant_ejecutada": 0, "cant_pendiente": 0,
                "motivo_pendiente": "", "bid": p.bid, "ask": p.ask, "q_bid": p.q_bid, "q_ask": p.q_ask,
                "medio": p.medio, "spread_pct": (p.ask - p.bid) / p.medio if p.valida else float("nan"),
                "precio_ejecutable": float("nan"), "q_punta": float("nan"), "monto_ars": 0.0,
                "comision_ars": 0.0, "derechos_ars": 0.0, "iva_ars": 0.0, "impuestos_ars": 0.0,
                "costo_spread_ars": 0.0, "slippage_ars": 0.0, "costo_total_ars": 0.0, "costo_modelo_ars": 0.0,
                "precio_referencia_ars": ref_ars.get(s, float("nan")), "shortfall_vs_ref_ars": 0.0,
                "fx_ccl": fx, "cash_usd_delta": 0.0}
        sin_precio = not (p.medio and p.medio > 0 and not math.isnan(p.medio)) or math.isnan(V)
        if (d != 0 and not p.valida) or (sin_precio and pesos_obj[s] > 0):
            fila.update(cant_pendiente=abs(d), motivo_pendiente="libro_invalido")
            completo = False
        elif d < 0:
            q = min(-d, int(p.q_bid))
            px = p.bid
            monto = q * px
            f = _fees(monto)
            cash_in = monto - sum(f.values())
            new.qty[s] -= q
            new.cash_usd += cash_in / fx
            fila.update(_ejec(q, px, p, monto, f, s, ref_ars, venta=True), cash_usd_delta=cash_in / fx,
                        cant_pendiente=-d - q)
            if -d - q > 0:
                fila["motivo_pendiente"] = "cantidad_insuficiente_en_punta"
                completo = False
        elif d > 0:
            unit = p.ask * (1 + tasa_fees())
            afford = int(math.floor(new.cash_usd * fx / unit + 1e-9))
            q = min(d, int(p.q_ask), max(afford, 0))
            px = p.ask
            monto = q * px
            f = _fees(monto)
            cash_out = monto + sum(f.values())
            new.qty[s] += q
            new.cash_usd -= cash_out / fx
            pend = d - q
            fila.update(_ejec(q, px, p, monto, f, s, ref_ars, venta=False), cash_usd_delta=-cash_out / fx,
                        cant_pendiente=pend)
            if pend > 0:
                if int(p.q_ask) < d and q == int(p.q_ask):
                    fila["motivo_pendiente"] = "cantidad_insuficiente_en_punta"
                    completo = False
                else:
                    fila["motivo_pendiente"] = "efectivo_insuficiente_redondeo"
        fila["qty_post"] = new.qty[s]
        filas[s] = fila
    for s in SIMBOLOS:
        filas[s]["cash_usd_post"] = new.cash_usd
    return new, [filas[s] for s in SIMBOLOS], completo


def _ejec(q, px, p: Punta, monto, f, s, ref_ars, venta: bool) -> dict:
    spread_cost = abs(px - p.medio) * q
    ref = ref_ars.get(s, float("nan"))
    sf = (ref - px) * q if venta else (px - ref) * q  # positivo = peor que la referencia
    return {"cant_ejecutada": q, "precio_ejecutable": px, "q_punta": p.q_bid if venta else p.q_ask,
            "monto_ars": monto, **f, "costo_spread_ars": spread_cost, "slippage_ars": 0.0,
            "costo_total_ars": sum(f.values()) + spread_cost,
            "costo_modelo_ars": costs.per_side(KIND[s]) * monto,
            "shortfall_vs_ref_ars": sf if not math.isnan(ref) else float("nan")}


def estado_desde_ejecuciones(filas_ejec: list[dict]) -> dict:
    """Reconstruye el estado de cada cartera solo desde el registro de ejecuciones (aportes, operaciones, dividendos,
    intereses de la liquidez y ajustes por cambio de ratio).
    Se usa para continuar entre corridas y, en la auditoría, para verificar las fotos diarias de carteras."""
    st = {k: Estado() for k in IDS}
    for r in filas_ejec:
        k = r["cartera"]
        if k not in st:
            continue
        q = int(float(r.get("cant_ejecutada") or 0))
        if r["lado"] in ("compra", "ajuste_ratio"):   # ajuste_ratio: cantidad con signo (cambio de ratio del CEDEAR)
            st[k].qty[r["simbolo"]] += q
        elif r["lado"] == "venta":
            st[k].qty[r["simbolo"]] -= q
        st[k].cash_usd += float(r.get("cash_usd_delta") or 0)
    return st
