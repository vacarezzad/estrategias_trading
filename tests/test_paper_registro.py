import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha.paper import registro as R  # noqa: E402


def _fake(tmp_path, monkeypatch, when):
    monkeypatch.setattr(R, "_path", lambda n: str(tmp_path / n))
    monkeypatch.setattr(R, "now_ar", lambda: pd.Timestamp(when, tz=R.TZ))
    idx = pd.bdate_range("2023-01-02", "2026-12-04")
    rng = np.random.default_rng(0)
    spy = pd.Series(400 * np.cumprod(1 + 0.0004 + 0.01 * rng.standard_normal(len(idx))), idx)
    spxl = pd.Series(100 * np.cumprod(1 + 3 * spy.pct_change().fillna(0).values), idx)
    adj = pd.DataFrame({"SPY": spy, "SPXL": spxl, "SPY.BA": spy * 1500 / 60, "SPXL.BA": spxl * 1500 / 25})
    monkeypatch.setattr(R, "closes", lambda: (adj, adj))
    un = pd.Series(4.0, index=pd.date_range("2023-01-31", "2026-11-30", freq="ME"))
    monkeypatch.setattr(R, "unrate_bls", lambda: un)
    b = pd.DataFrame({"px_bid": [21290, 16400, 12.9, 9.87], "px_ask": [21340, 16440, 12.93, 10.14],
                      "q_bid": [7500, 11, 464, 30], "q_ask": [7500, 3004, 700, 9], "c": [21340, 16400, 12.9, 9.97],
                      "v": [1, 1, 1, 1]}, index=pd.Index(R.SYMS, name="symbol"))
    monkeypatch.setattr(R, "book", lambda: b)


def test_registro_solo_agrega_y_ejecuta_en_rueda(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, "2026-12-05 19:00")  # sábado: registra señal, no ejecuta
    R.main()
    s = pd.read_csv(tmp_path / "senales.csv")
    assert len(s) == 4 and set(s.fin_de_mes) == {"2026-11-30"}
    assert not (tmp_path / "ejecuciones.csv").exists()
    _fake(tmp_path, monkeypatch, "2026-12-07 16:30")  # lunes en rueda: ejecuta, no duplica la señal
    R.main()
    s2 = pd.read_csv(tmp_path / "senales.csv")
    e = pd.read_csv(tmp_path / "ejecuciones.csv")
    assert len(s2) == 4 and len(e) == 4
    a = e[e.estrategia.str.startswith("A")].iloc[0]
    assert a.SPXL_lado == "compra" and a.SPXL_precio_ejecutable == 16440
    R.main()  # misma corrida repetida: nada nuevo
    assert len(pd.read_csv(tmp_path / "ejecuciones.csv")) == 4
    assert len(pd.read_csv(tmp_path / "libro.csv")) == 12
