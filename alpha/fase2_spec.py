"""Especificación CONGELADA de las estrategias de fase 2 (no modificar durante la evaluación).

Fecha de congelamiento: 2026-12-05. Cualquier cambio invalida la evaluación prospectiva y debe registrarse como
una estrategia nueva.

Datos de señal (mensuales, al cierre del último día hábil del mes t):
  - NIVEL: índice de retorno total del mercado de EE.UU. Desde 1993-02 es SPY (cierre ajustado por dividendos);
    antes, el mercado CRSP ponderado por capitalización (Ken French, Mkt-RF + RF). En otros mercados: el índice
    local (ver exp_fase2_intl).
  - DESEMPLEO: última tasa de desempleo publicada a la fecha de la señal. En el backtest se usa el dato del mes
    t−1 (publicado el primer viernes del mes t); con vintages point-in-time cuando están disponibles.

Señales (todas con datos hasta t inclusive):
  - tendencia_ok   = NIVEL_t > promedio simple de NIVEL en los últimos 10 fines de mes (incluye t).
  - empleo_ok      = DESEMPLEO_(t−1) <= promedio de DESEMPLEO en los 12 meses que terminan en t−1.
                     Mes sin dato publicado (oct-2025): vale el último publicado y el promedio usa los meses con dato.
  - peligro        = (no tendencia_ok) y (no empleo_ok).
  - caida          = NIVEL_t / máximo histórico de NIVEL hasta t (inclusive) − 1 <= −15%.
  - panico_activo  = en algún mes s de t−11..t se cumplió (caida_s y empleo_ok_s): 12 meses desde la ÚLTIMA señal
                     válida (cada nueva señal reinicia el plazo).

Exposiciones objetivo (múltiplo del índice):
  A. GT-L:                 1,5x; 0,5x si peligro.
  B. Pánico:               1,0x; 1,5x si panico_activo.
  B2. Pánico con salida:   como B, pero si peligro la exposición es 1,0x (el peligro prevalece sobre el pánico).
  C. Combinado (exploratoria, no validada de forma independiente):
                           1,25x; 1,75x si panico_activo; 0,5x si peligro. Prioridad: peligro > pánico > normal.

Implementación: exposición e <= 1 -> e en el índice (SPY) y 1 − e en liquidez; e > 1 -> (1 − w3) en el índice y
w3 = (e − 1)/2 en el 3x (SPXL), sin deuda. Rebalanceo mensual a la exposición objetivo, ejecutado al cierre del
día hábil siguiente a la señal (t+1). La liquidez rinde la tasa de T-bills − 1 pp (piso 0).
"""
from __future__ import annotations

import pandas as pd

FROZEN = {
    "fecha_congelamiento": "2026-12-05",
    "tendencia_meses": 10, "empleo_meses": 12, "caida": -0.15, "panico_meses": 12,
    "A_GT-L": {"normal": 1.5, "peligro": 0.5},
    "B_Panico": {"normal": 1.0, "panico": 1.5},
    "B2_Panico_salida_peligro": {"normal": 1.0, "panico": 1.5, "peligro": 1.0},
    "C_Combinado": {"normal": 1.25, "panico": 1.75, "peligro": 0.5, "prioridad": "peligro > panico > normal"},
}
NAMES = {"A": "A GT-L 1,5x/0,5x", "B": "B Pánico 1x/1,5x", "B2": "B2 Pánico con salida por peligro",
         "C": "C Combinado (exploratoria)"}


def signals(level_m: pd.Series, unrate_m: pd.Series, emp_ok_override: pd.Series | None = None) -> pd.DataFrame:
    """level_m: nivel a fin de mes. unrate_m: desempleo YA DESFASADO (valor conocido a fin de cada mes).
    emp_ok_override: empleo_ok calculado con vintages point-in-time (misma regla, otra fuente de datos)."""
    f = FROZEN
    un = unrate_m.reindex(level_m.index)
    trend_ok = level_m > level_m.rolling(f["tendencia_meses"]).mean()
    # meses sin dato publicado (p. ej. oct-2025, cierre del gobierno de EE.UU.): el dato vigente es el último publicado
    # y el promedio de 12 meses se toma sobre los meses con dato (mínimo 10)
    emp_ok = un.ffill(limit=2) <= un.rolling(f["empleo_meses"], min_periods=f["empleo_meses"] - 2).mean()
    if emp_ok_override is not None:
        emp_ok = emp_ok_override.reindex(level_m.index).astype("boolean").fillna(emp_ok).astype(bool)
    peak = level_m.cummax()
    caida = level_m / peak - 1 <= f["caida"]
    trig = caida & emp_ok
    panico = trig.astype(float).rolling(f["panico_meses"], min_periods=1).max().astype(bool)
    valid = (level_m.rolling(f["tendencia_meses"]).mean().notna()
             & un.rolling(f["empleo_meses"], min_periods=f["empleo_meses"] - 2).mean().notna())
    S = pd.DataFrame({"tendencia_ok": trend_ok, "empleo_ok": emp_ok, "peligro": (~trend_ok) & (~emp_ok),
                      "caida": caida, "gatillo_panico": trig, "panico": panico, "valido": valid})
    return S


def exposures(S: pd.DataFrame) -> pd.DataFrame:
    f = FROZEN
    pel, pan = S["peligro"].fillna(False), S["panico"].fillna(False)
    one = pd.Series(1.0, index=S.index)
    A = one * f["A_GT-L"]["normal"]
    A[pel] = f["A_GT-L"]["peligro"]
    B = one * f["B_Panico"]["normal"]
    B[pan] = f["B_Panico"]["panico"]
    B2 = B.copy()
    B2[pel] = f["B2_Panico_salida_peligro"]["peligro"]
    C = one * f["C_Combinado"]["normal"]
    C[pan] = f["C_Combinado"]["panico"]
    C[pel] = f["C_Combinado"]["peligro"]  # el peligro prevalece
    E = pd.DataFrame({NAMES["A"]: A, NAMES["B"]: B, NAMES["B2"]: B2, NAMES["C"]: C})
    return E[S["valido"]]
