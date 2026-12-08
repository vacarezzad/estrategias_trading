import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import inference as inf  # noqa: E402


def _pair(n, mu_s, mu_b, seed, rho=0.9, vol=0.045):
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((n, 2))
    b = mu_b + vol * z[:, 0]
    s = mu_s + vol * (rho * z[:, 0] + np.sqrt(1 - rho ** 2) * z[:, 1])
    idx = pd.date_range("1960-01-31", periods=n, freq="ME")
    return pd.Series(np.expm1(s), idx), pd.Series(np.expm1(b), idx)


def test_tamano_bajo_h0():
    """Con medias logarítmicas iguales, rechaza al 5% cerca del 5% de las veces (no más de 10%)."""
    rej = 0
    reps = 200
    for k in range(reps):
        s, b = _pair(240, 0.007, 0.007, k)
        rej += inf.cagr_diff_test(s, b, block=6, n_boot=400, seed=k)["p_h0"] < 0.05
    assert rej / reps <= 0.10


def test_potencia_con_diferencia_grande():
    s, b = _pair(600, 0.009, 0.006, 1)
    r = inf.cagr_diff_test(s, b, block=12, n_boot=2000)
    assert r["p_h0"] < 0.01 and r["ic95_inf"] > 0


def test_romano_wolf_no_menor_que_individual():
    s1, b = _pair(400, 0.0075, 0.007, 3)
    s2, _ = _pair(400, 0.008, 0.007, 4)
    R = pd.DataFrame({"a": s1, "b": s2.values}, index=s1.index)
    out = inf.reality_check(R, b, block=6, n_boot=1000)
    assert (out.p_romano_wolf >= out.p_individual - 1e-12).all()
    assert out.attrs["p_reality_check"] >= out.p_individual.min() - 1e-12


def test_bloques_circulares():
    idx = inf.paired_blocks(10, 4, 3, seed=0)
    assert idx.shape == (3, 10)
    d = np.diff(idx[:, :4], axis=1) % 10
    assert (d == 1).all()
