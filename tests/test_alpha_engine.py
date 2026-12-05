"""Pruebas del backtester de alpha/ con carteras sintéticas de resultado conocido (auditoría fase 1.5).

Correr: python -m pytest tests/test_alpha_engine.py -q
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402
from alpha.exp_apalancado import simulate  # noqa: E402

IDX = pd.bdate_range("2020-01-01", periods=60)


def prices(**cols):
    return pd.DataFrame(cols, index=IDX)


def target(dates, **w):
    return pd.DataFrame({k: [v] * len(dates) for k, v in w.items()}, index=dates)


def test_precio_constante_sin_costo_rinde_cero():
    P = prices(A=np.full(60, 100.0))
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.0)
    assert abs((1 + bt.daily).prod() - 1) < 1e-12


def test_ejecucion_t_mas_1():
    # +1% diario. Señal al cierre del día 0 -> compra al cierre del día 1 -> gana desde el día 2.
    P = prices(A=100 * 1.01 ** np.arange(60))
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.0)
    assert np.isclose((1 + bt.daily).prod(), 1.01 ** 58)
    assert bt.daily.iloc[:2].abs().max() == 0


def test_costo_de_entrada():
    P = prices(A=np.full(60, 100.0))
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.01)
    assert np.isclose((1 + bt.daily).prod(), 0.99)


def test_deriva_de_pesos_sin_rebalanceo():
    # A se duplica linealmente en log, B constante; 50/50 sin rebalancear = promedio de las dos riquezas.
    a = 100 * 2 ** (np.arange(60) / 59)
    P = prices(A=a, B=np.full(60, 100.0))
    bt = lib.backtest(target(IDX[:1], A=0.5, B=0.5), P, cost=0.0)
    expected = 0.5 * a[-1] / a[1] + 0.5
    assert np.isclose((1 + bt.daily).prod(), expected)


def test_sin_fuga_de_informacion():
    # Señal "perfecta" que conoce el retorno del día t no debe capturarlo: se ejecuta en t+1.
    rng = np.random.default_rng(0)
    r = rng.normal(0, 0.02, 60)
    P = prices(A=100 * np.cumprod(1 + r), B=np.full(60, 100.0))
    sig = pd.DataFrame({"A": (r > 0).astype(float), "B": (r <= 0).astype(float)}, index=IDX)
    bt = lib.backtest(sig, P, cost=0.0)
    oracle = np.prod(1 + np.maximum(r[1:], 0))
    assert (1 + bt.daily).prod() < 0.8 * oracle  # el oráculo da +61%; t+1 no lo captura


def test_deslistado_aplica_retorno_terminal():
    # A deja de cotizar en el día 30. Sin dato de deslistado, la posición debe salir al último precio con el
    # retorno terminal configurado (por defecto −30%, Shumway 1997), no quedar en retorno cero.
    a = np.full(60, 100.0)
    a[30:] = np.nan
    P = prices(A=a)
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.0)
    assert np.isclose((1 + bt.daily).prod(), 0.70)


def test_hueco_de_precios_no_pierde_el_movimiento():
    # A: 100 -> (hueco 3 días) -> 120. El retorno a través del hueco tiene que contarse.
    a = np.full(60, 100.0)
    a[20:23] = np.nan
    a[23:] = 120.0
    P = prices(A=a)
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.0, delist_return=0.0)
    assert np.isclose((1 + bt.daily).prod(), 1.2)


def test_sin_recorte_de_retornos_reales():
    a = np.full(60, 100.0)
    a[40:] = 2.0  # caída de −98% real
    P = prices(A=a)
    bt = lib.backtest(target(IDX[:1], A=1.0), P, cost=0.0)
    assert np.isclose((1 + bt.daily).prod(), 0.02)


def test_sintetico_3x():
    m = pd.Series(0.001, index=IDX)
    r3 = 3 * m
    cash = pd.Series(0.0, index=IDX)
    E = pd.Series(3.0, index=lib.month_ends(IDX))
    out, _ = simulate(E, m, r3, cash, cost=0.0)
    # primera ejecución al día hábil siguiente al primer fin de mes; después rinde 3x diario
    k = IDX.searchsorted(lib.month_ends(IDX)[0]) + 1
    assert np.isclose((1 + out).prod(), 1.003 ** (len(IDX) - 1 - k))


def test_metricas_conocidas():
    r = pd.Series([0.1, -0.5, 1.0], index=pd.bdate_range("2020-01-01", periods=3))
    m = lib.metrics(r, ppy=3)
    assert np.isclose(m["ret_acum"], 1.1 * 0.5 * 2 - 1)
    assert np.isclose(m["mdd"], -0.5)
    assert np.isclose(m["cagr"], 0.1)


def test_sharpe_usa_desvio_del_exceso():
    rng = np.random.default_rng(1)
    r = pd.Series(rng.normal(0.0005, 0.01, 1000), index=pd.bdate_range("2000-01-01", periods=1000))
    rf = pd.Series(np.linspace(0, 0.0004, 1000), index=r.index)
    ex = r - rf
    m = lib.metrics(r, rf=rf)
    assert np.isclose(m["sharpe"], ex.mean() / ex.std() * np.sqrt(252))


def test_reduccion_de_exposicion_se_ejecuta():
    """Bug encontrado en fase 1.5: bajar el peso objetivo de un activo que sigue en cartera (100% -> 80%) se ignoraba."""
    idx = pd.bdate_range("2020-01-01", periods=60)
    P = pd.DataFrame({"A": 100 * 1.001 ** np.arange(60), "B": 50.0}, index=idx)
    W = pd.DataFrame({"A": [1.0, 0.8], "B": [0.0, 0.2]}, index=[idx[0], idx[30]])
    bt = lib.backtest(W, P, cost=0.0)
    w = bt.weights.iloc[-1]
    assert abs(w["A"] - 0.8) < 1e-9 and abs(w["B"] - 0.2) < 1e-9
    # y una posición igual-ponderada que sigue con el mismo objetivo conserva su deriva
    W2 = pd.DataFrame({"A": [0.5, 0.5], "B": [0.5, 0.5]}, index=[idx[0], idx[30]])
    w2 = lib.backtest(W2, P, cost=0.0).weights.iloc[-1]
    assert w2["A"] > 0.5
