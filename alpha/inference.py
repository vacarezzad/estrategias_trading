"""Fase 2: inferencia estadística corregida para comparar patrimonio (CAGR) de estrategias contra benchmarks.

Auditoría de `lib.block_bootstrap_excess` (fase 1 / 1.5):
  - Remuestrea bloques de pares de retornos y reporta P*(ΔCAGR* <= 0), la fracción de remuestras en que la
    estrategia no supera al benchmark. Eso NO es un p-value de H0: la distribución está centrada en la diferencia
    OBSERVADA (no se impone la nula). Es aproximadamente 1 − (nivel de confianza) de un intervalo percentil
    unilateral; coincide con un p-value solo si la distribución bootstrap es simétrica y pivotal.
  - Usa bloques estacionarios con largo medio fijo de 6 meses, sin sensibilidad al largo de bloque.
  - Se aplicó a cada comparación por separado, sin corrección por haber elegido la mejor de varias estrategias.

Este módulo implementa:
  - `paired_blocks`: índices de bootstrap circular por bloques de largo fijo (6, 12, 24, 36 meses), comunes a
    todas las series para preservar la dependencia cruzada.
  - `cagr_diff_test` (p principal = `p_h0_sin_student`; la versión studentizada `p_h0` es sensibilidad, da p más
    chicos y su calibración con 20-35 años de datos es menos confiable): diferencial de CAGR, intervalo de confianza percentil (90% y 95%) y p-value de H0
    con la nula IMPUESTA: H0: E[log(1+r_s) − log(1+r_b)] <= 0 (equivale a CAGR_s <= CAGR_b). Se recentra la serie
    de diferencias logarítmicas en cero y se calcula P*(T* >= T_obs), con T = media de las diferencias
    logarítmicas studentizada por el error estándar de bloques (estadístico pivotal, mejor comportamiento).
  - `reality_check`: White (2000) Reality Check y SPA de Hansen (2005, versión consistente) para la mejor de K
    estrategias, y p-values ajustados por stepdown de Romano-Wolf (2005) para cada una.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

BLOCKS = (6, 12, 24, 36)


def monthly(r_daily: pd.Series) -> pd.Series:
    return (1 + r_daily).resample("ME").prod() - 1


def paired_blocks(n: int, block: int, n_boot: int, seed: int = 0) -> np.ndarray:
    """Matriz (n_boot, n) de índices de bootstrap circular por bloques de largo fijo."""
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(n / block))
    starts = rng.integers(0, n, size=(n_boot, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    return idx.reshape(n_boot, -1)[:, :n]


def _block_se(d: np.ndarray, block: int) -> float:
    """Error estándar de la media por bloques (Bartlett/Newey-West con lag = block − 1)."""
    n = len(d)
    x = d - d.mean()
    lags = max(1, block - 1)
    v = x @ x / n
    for k in range(1, min(lags, n - 1) + 1):
        w = 1 - k / (lags + 1)
        v += 2 * w * (x[k:] @ x[:-k]) / n
    return math.sqrt(max(v, 1e-18) / n)


def cagr(r: np.ndarray, ppy: int = 12) -> float:
    return math.exp(np.log1p(r).mean() * ppy) - 1


def cagr_diff_test(rs: pd.Series, rb: pd.Series, block: int = 12, n_boot: int = 5000, seed: int = 0,
                   ppy: int = 12) -> dict:
    """rs, rb: retornos MENSUALES. Devuelve diferencial de CAGR, IC y p-value bajo H0 impuesta."""
    rs, rb = rs.align(rb, join="inner")
    ls, lb = np.log1p(rs.values), np.log1p(rb.values)
    d = ls - lb
    n = len(d)
    dcagr = math.exp(ls.mean() * ppy) - math.exp(lb.mean() * ppy)
    idx = paired_blocks(n, block, n_boot, seed)
    # IC: remuestreo sin recentrar del diferencial de CAGR
    boot = np.exp(ls[idx].mean(axis=1) * ppy) - np.exp(lb[idx].mean(axis=1) * ppy)
    # p-value: nula impuesta (diferencias recentradas en 0), estadístico studentizado
    se = _block_se(d, block)
    t_obs = d.mean() / se
    d0 = d - d.mean()
    db = d0[idx]
    mb = db.mean(axis=1)
    # error estándar de cada remuestra (aproximación por varianza de medias de bloques dentro de la remuestra)
    nb = n // block
    if nb >= 2:
        bm = db[:, : nb * block].reshape(n_boot, nb, block).mean(axis=2)
        se_b = bm.std(axis=1, ddof=1) / math.sqrt(nb)
    else:
        se_b = np.full(n_boot, se)
    t_b = mb / np.where(se_b > 0, se_b, se)
    return {
        "n_meses": n, "bloque": block, "dif_cagr": dcagr,
        "ic90_inf": float(np.quantile(boot, 0.05)), "ic90_sup": float(np.quantile(boot, 0.95)),
        "ic95_inf": float(np.quantile(boot, 0.025)), "ic95_sup": float(np.quantile(boot, 0.975)),
        "t_obs": float(t_obs),
        "p_h0": float((t_b >= t_obs).mean()),
        "p_h0_sin_student": float((mb >= d.mean()).mean()),
        "p_viejo_no_supera": float((boot <= 0).mean()),  # el estadístico de fase 1.5, para comparar
    }


def block_sensitivity(rs: pd.Series, rb: pd.Series, n_boot: int = 5000, seed: int = 0) -> pd.DataFrame:
    return pd.DataFrame([cagr_diff_test(rs, rb, b, n_boot, seed) for b in BLOCKS])


def reality_check(R: pd.DataFrame, rb: pd.Series | pd.DataFrame, block: int = 12, n_boot: int = 5000,
                  seed: int = 0) -> pd.DataFrame:
    """R: retornos mensuales de K estrategias (columnas). rb: benchmark común (Series) o uno por estrategia
    (DataFrame con las mismas columnas). Estadístico por estrategia: media de diferencias logarítmicas,
    studentizada. Devuelve p individual, Romano-Wolf stepdown, y (en atributos) Reality Check y SPA para la mejor."""
    if isinstance(rb, pd.Series):
        B = pd.DataFrame({c: rb for c in R.columns})
    else:
        B = rb[R.columns]
    R, B = R.align(B, join="inner", axis=0)
    D = np.log1p(R.values) - np.log1p(B.values)  # (n, K)
    n, K = D.shape
    se = np.array([_block_se(D[:, k], block) for k in range(K)])
    t_obs = D.mean(axis=0) / se
    idx = paired_blocks(n, block, n_boot, seed)
    D0 = D - D.mean(axis=0)
    Tb = np.stack([D0[idx[i]].mean(axis=0) for i in range(n_boot)]) / se  # (n_boot, K)
    p_ind = (Tb >= t_obs).mean(axis=0)
    # Romano-Wolf stepdown (max-t)
    order = np.argsort(-t_obs)
    p_rw = np.empty(K)
    active = list(order)
    prev = 0.0
    for k in order:
        mx = Tb[:, active].max(axis=1)
        p = max(prev, float((mx >= t_obs[k]).mean()))
        p_rw[k] = p
        prev = p
        active.remove(k)
    # White RC (max t, todas centradas) y Hansen SPA consistente (centra solo las que no son muy negativas)
    best = t_obs.max()
    p_rc = float((Tb.max(axis=1) >= best).mean())
    thr = -math.sqrt(2 * math.log(math.log(n)))
    shift = np.where(t_obs >= thr, 0.0, t_obs)  # las muy malas quedan con su media negativa
    p_spa = float(np.maximum((Tb + shift).max(axis=1), 0).__ge__(max(best, 0)).mean())
    out = pd.DataFrame({"estrategia": R.columns, "t_obs": t_obs, "p_individual": p_ind, "p_romano_wolf": p_rw,
                        "dif_cagr": [cagr(R.values[:, k]) - cagr(B.values[:, k]) for k in range(K)]})
    out.attrs.update({"p_reality_check": p_rc, "p_spa": p_spa, "mejor": R.columns[int(np.argmax(t_obs))], "K": K,
                      "bloque": block})
    return out
