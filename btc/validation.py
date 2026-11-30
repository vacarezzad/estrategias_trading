"""Validación dura (López de Prado):
- cpcv_splits: Combinatorial Purged Cross-Validation (N grupos, k de test, purga + embargo).
- deflated_sharpe: probabilidad de que el Sharpe observado supere al máximo esperado por azar tras N pruebas.
- pbo: Probability of Backtest Overfitting por CSCV sobre una matriz de retornos (tiempo x configuraciones).
"""
from __future__ import annotations

import itertools
from math import comb

import numpy as np
import pandas as pd
from scipy import stats


def cpcv_splits(index: pd.DatetimeIndex, n_groups=6, k_test=2, purge=30, embargo=10):
    """Devuelve lista de (train_mask, test_mask, test_groups). purge/embargo en barras."""
    n = len(index)
    bounds = np.linspace(0, n, n_groups + 1).astype(int)
    groups = [(bounds[i], bounds[i + 1]) for i in range(n_groups)]
    out = []
    for tg in itertools.combinations(range(n_groups), k_test):
        test = np.zeros(n, bool)
        for g in tg:
            test[groups[g][0]:groups[g][1]] = True
        train = ~test
        # purga antes de cada bloque de test y embargo después
        for g in tg:
            a, b = groups[g]
            train[max(0, a - purge):a] = False
            train[b:min(n, b + embargo)] = False
        out.append((train, test, tg))
    return out, groups


def cpcv_paths(n_groups=6, k_test=2):
    """Asigna a cada grupo, en cada camino, el split que lo usa como test. Devuelve lista de caminos
    (cada uno: lista de (grupo, índice_de_split))."""
    combos = list(itertools.combinations(range(n_groups), k_test))
    n_paths = comb(n_groups - 1, k_test - 1)
    used = {g: [i for i, c in enumerate(combos) if g in c] for g in range(n_groups)}
    return [[(g, used[g][p]) for g in range(n_groups)] for p in range(n_paths)]


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    g = 0.5772156649
    if n_trials < 2:
        return 0.0
    return np.sqrt(var_sr) * ((1 - g) * stats.norm.ppf(1 - 1 / n_trials) + g * stats.norm.ppf(1 - 1 / (n_trials * np.e)))


def deflated_sharpe(returns: pd.Series, n_trials: int, var_sr_trials: float) -> dict:
    """Sharpe por período (no anualizado) para el cálculo; var_sr_trials también por período."""
    r = returns.dropna()
    T = len(r)
    sr = r.mean() / r.std()
    sk, ku = stats.skew(r), stats.kurtosis(r, fisher=False)
    sr0 = expected_max_sharpe(n_trials, var_sr_trials)
    z = (sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return {"sharpe_periodo": sr, "sharpe_max_esperado_azar": sr0, "DSR": float(stats.norm.cdf(z)),
            "PSR_vs_0": float(stats.norm.cdf(sr * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2))),
            "T": T, "n_trials": n_trials}


def pbo(R: np.ndarray, n_blocks=16, max_combos=4000, seed=0) -> dict:
    """R: matriz T x M de retornos por período. Para cada partición en mitades IS/OOS elige la config con mejor
    Sharpe IS y mira su rango relativo OOS. PBO = fracción de particiones donde ese rango queda bajo la mediana."""
    T, M = R.shape
    bl = np.array_split(np.arange(T), n_blocks)
    s1 = np.stack([R[b].sum(0) for b in bl])
    s2 = np.stack([(R[b] ** 2).sum(0) for b in bl])
    nb = np.array([len(b) for b in bl])
    combos = list(itertools.combinations(range(n_blocks), n_blocks // 2))
    rng = np.random.default_rng(seed)
    if len(combos) > max_combos:
        combos = [combos[i] for i in rng.choice(len(combos), max_combos, replace=False)]

    def sharpe(idx):
        n = nb[list(idx)].sum()
        m = s1[list(idx)].sum(0) / n
        v = s2[list(idx)].sum(0) / n - m ** 2
        return m / np.sqrt(np.maximum(v, 1e-18))

    logits, deg = [], []
    allb = set(range(n_blocks))
    for c in combos:
        is_, oos = sharpe(c), sharpe(tuple(allb - set(c)))
        best = int(np.nanargmax(is_))
        rank = (stats.rankdata(oos)[best]) / (M + 1)
        logits.append(np.log(rank / (1 - rank)))
        deg.append(oos[best])
    logits = np.array(logits)
    return {"PBO": float((logits <= 0).mean()), "logit_mediano": float(np.median(logits)),
            "sharpe_oos_del_mejor_IS_mediano": float(np.median(deg)), "particiones": len(combos), "configs": M}
