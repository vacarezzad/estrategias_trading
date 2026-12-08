import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from alpha.paper import auditar, ledger, motor  # noqa: E402
from alpha.paper import registro as R  # noqa: E402


def _ts(s):
    return pd.Timestamp(s, tz=R.TZ)


class Fake:
    """Mercado simulado: se controla si BYMA operó, las puntas y la cantidad en la mejor punta de SPXL."""

    def __init__(self, monkeypatch, tmp_path):
        self.abierto = True
        self.q_ask_spxl = 3004
        self.hoy = "2026-12-05"
        monkeypatch.setattr(R, "DATOS", str(tmp_path / "datos"))
        monkeypatch.setattr(R, "fetch_data912", self.d912)
        monkeypatch.setattr(R, "fetch_byma", self.byma)
        monkeypatch.setattr(R, "fetch_yf_intraday", self.yfi)
        monkeypatch.setattr(R, "fetch_yf_quote", self.quote)
        monkeypatch.setattr(R, "fetch_daily", self.daily)
        monkeypatch.setattr(R, "fetch_bls", self.bls)
        monkeypatch.setattr(R, "fetch_eventos_yf", lambda: [])
        monkeypatch.setattr(R, "fetch_irx", lambda: ("2026-12-04", 3.6))
        idx = pd.bdate_range("1993-02-01", "2026-12-04")
        rng = np.random.default_rng(0)
        spy = pd.Series(30 * np.cumprod(1 + 0.0004 + 0.01 * rng.standard_normal(len(idx))), idx)
        spy.iloc[-30:] = spy.iloc[-31] * 1.001 ** np.arange(1, 31)  # tendencia positiva al final
        spxl = pd.Series(100 * np.cumprod(1 + 3 * spy.pct_change().fillna(0).values), idx)
        self.adj = pd.DataFrame({"SPY": spy, "SPXL": spxl, "SPY.BA": spy * 1500 / 60, "SPXL.BA": spxl * 1500 / 25})

    def d912(self, kind="arg_cedears"):
        if kind == "arg_stocks":
            return {"GGAL": {"symbol": "GGAL", "px_bid": 7490, "px_ask": 7510, "q_bid": 100, "q_ask": 100, "c": 7500,
                             "v": 1e6, "q_op": 10}}
        return {"SPY": {"symbol": "SPY", "px_bid": 21290, "px_ask": 21340, "q_bid": 7500, "q_ask": 7500, "c": 21300,
                        "v": 1e5, "q_op": 100},
                "SPXL": {"symbol": "SPXL", "px_bid": 16400, "px_ask": 16440, "q_bid": 11, "q_ask": self.q_ask_spxl,
                         "c": 16420, "v": 1e3, "q_op": 10},
                "SPYD": {"symbol": "SPYD", "px_bid": 14.2, "px_ask": 14.3, "q_bid": 10, "q_ask": 10, "c": 14.25, "v": 1}}

    def byma(self):
        v = 1000.0 if self.abierto else 0.0
        return [{"symbol": "SPY", "settlementType": "2", "bidPrice": 21290, "offerPrice": 21340, "quantityBid": 10,
                 "quantityOffer": 10, "trade": 21300, "volume": v, "volumeAmount": v * 21300, "numberOfOrders": 5,
                 "denominationCcy": "ARS"}]

    def yfi(self):
        d = self.hoy if self.abierto else "2026-12-04"
        h = f"{d}T15:40:00-03:00"
        return {"SPY": {"ultimo": 852.0, "hora_dato": h, "volumen": 1e6},
                "SPXL": {"ultimo": 273.6666666667, "hora_dato": h, "volumen": 1e5},
                "GGAL": {"ultimo": 50.0, "hora_dato": h, "volumen": 1e5},
                "SPY.BA": {"ultimo": 21300.0, "hora_dato": h, "volumen": 1e3}}

    def quote(self, t):
        raise RuntimeError("sin quote")

    def daily(self):
        return self.adj, self.adj

    def bls(self):
        per = pd.period_range("2023-01", "2026-11", freq="M")
        return pd.Series(4.0, index=[str(p) for p in per])


@pytest.fixture
def fk(monkeypatch, tmp_path):
    return Fake(monkeypatch, tmp_path)


def _csv(name):
    p = R.path(name)
    return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()


def test_flujo_completo(fk):
    # sábado: registra señal e insumos, no ejecuta
    fk.hoy = "2026-12-05"
    assert R.main(_ts("2026-12-05 19:00")) == 0
    s = _csv("senales")
    assert len(s) == 4 and set(s.fin_de_mes) == {"2026-11-30"}
    assert set(s.estrategia_id) == {"A", "B", "B2", "C"}
    assert _csv("ejecuciones").empty
    ins = os.path.join(R.insumos_dir(), "senal_2026-11-30.json")
    assert os.path.exists(ins)
    assert "inicio_tardio" in set(_csv("incidentes").tipo)
    assert "fx_divergente" not in set(_csv("incidentes").tipo)
    # lunes con BYMA cerrado (feriado): no ejecuta
    fk.hoy, fk.abierto = "2026-12-07", False
    R.main(_ts("2026-12-07 15:47"))
    assert _csv("ejecuciones").empty
    assert "mercado_cerrado" in set(_csv("incidentes").tipo)
    # miércoles en rueda, poca cantidad en la punta de SPXL: ejecución parcial y pendiente
    fk.hoy, fk.abierto, fk.q_ask_spxl = "2026-12-09", True, 3
    R.main(_ts("2026-12-09 15:47"))
    e = _csv("ejecuciones")
    assert set(e.cartera) == set(motor.IDS)
    assert (e.lado == "aporte").sum() == 9
    a = e[(e.cartera == "A") & (e.simbolo == "SPXL")].iloc[-1]
    assert a.lado == "compra" and a.cant_ejecutada == 3 and a.cant_pendiente > 0
    assert a.precio_ejecutable == 16440 and not a.objetivo_completo
    assert "corrida_faltante" in set(_csv("incidentes").tipo)  # martes 8 sin corrida
    b = e[(e.cartera == "B") & (e.simbolo == "SPY")].iloc[-1]
    assert b.objetivo_completo and b.cant_ejecutada > 0
    c = _csv("carteras")
    assert len(c) == 9
    bh = c[c.cartera == "SPY_BH"].iloc[0]
    assert 0.98 < bh.valor_ars / motor.CAPITAL_INICIAL_ARS < 1.0  # costos de entrada
    # jueves: A completa lo pendiente, el resto no se vuelve a operar
    fk.hoy, fk.q_ask_spxl = "2026-12-10", 3004
    R.main(_ts("2026-12-10 15:47"))
    e2 = _csv("ejecuciones")
    nuevas = e2.iloc[len(e):]
    assert set(nuevas[nuevas.lado == "interes"].cartera) == set(motor.IDS)  # 1 día de interés sobre el efectivo
    nuevas = nuevas[~nuevas.lado.isin(["interes", "dividendo", "ajuste_ratio"])]
    assert set(nuevas.cartera) == {"A", "C", "CTE_A", "CTE_C"}  # solo las que tenían SPXL pendiente
    assert nuevas[nuevas.cartera == "A"].objetivo_completo.all()
    # segunda corrida el mismo día: sin ejecuciones ni fotos duplicadas
    n_e, n_c = len(e2), len(_csv("carteras"))
    R.main(_ts("2026-12-10 16:10"))
    assert len(_csv("ejecuciones")) == n_e and len(_csv("carteras")) == n_c
    assert len(_csv("carteras")) == 18
    # cadenas de hash íntegras
    for n in R.ARCHIVOS:
        ok, _, msg = ledger.verify(R.path(n))
        assert ok, (n, msg)
    # el estado reconstruido desde las ejecuciones coincide con la última foto
    st = motor.estado_desde_ejecuciones(ledger.read(R.path("ejecuciones")))
    last = _csv("carteras").groupby("cartera").tail(1).set_index("cartera")
    for k in motor.IDS:
        assert st[k].qty["SPY"] == last.loc[k, "qty_SPY"] and st[k].qty["SPXL"] == last.loc[k, "qty_SPXL"]
        assert abs(st[k].cash_usd - last.loc[k, "cash_usd"]) < 1e-6
    # la auditoría independiente reconstruye todo y pasa
    res = auditar.auditar()
    assert res["ok"], [c for c in res["controles"] if not c["ok"]]
    assert res["resumen"]["ejecuciones_incompletas"] == 4


def test_spec_modificada_bloquea(fk, monkeypatch):
    monkeypatch.setattr(R, "spec_esperado", lambda: "0" * 64)
    assert R.main(_ts("2026-12-05 19:00")) == 1
    assert _csv("senales").empty
    assert "spec_modificada" in set(_csv("incidentes").tipo)
    assert _csv("corridas").iloc[-1].spec_ok == False  # noqa: E712


def test_ledger_detecta_alteracion(tmp_path):
    p = str(tmp_path / "x.csv")
    ledger.append(p, [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
    assert ledger.verify(p)[0]
    txt = open(p).read().replace("\n2,y,", "\n3,y,")
    open(p, "w").write(txt)
    ok, _, msg = ledger.verify(p)
    assert not ok and "modificado" in msg


def test_rebalancear_cantidades_enteras_y_costos():
    libro = {"SPY": motor.Punta(21290, 21340, 7500, 7500), "SPXL": motor.Punta(16400, 16440, 11, 3004)}
    est = motor.Estado(cash_usd=1_000_000 / 1500)
    new, filas, ok = motor.rebalancear(est, motor.instruments(1.5), libro, 1500.0)
    assert ok and all(isinstance(new.qty[s], int) for s in motor.SIMBOLOS)
    assert new.cash_usd >= 0
    f = {x["simbolo"]: x for x in filas}
    fee = (motor.TASA_COMISION + motor.TASA_DERECHOS) * motor.IVA
    assert abs((f["SPY"]["comision_ars"] + f["SPY"]["derechos_ars"] + f["SPY"]["iva_ars"]) - fee * f["SPY"]["monto_ars"]) < 1e-6
    assert abs(f["SPXL"]["costo_spread_ars"] - 20 * f["SPXL"]["cant_ejecutada"]) < 1e-6
    v = motor.valuar(new, libro, 1500.0)
    # con ARS 1 M un CEDEAR SPXL es ~1,6% del capital (~5% de exposición): el redondeo a enteros deja ±0,05x
    assert 1.42 < v["exposicion_efectiva"] < 1.52


def test_auditoria_detecta_insumo_alterado_y_tablero(fk, monkeypatch, tmp_path):
    from alpha.paper import dashboard
    R.main(_ts("2026-12-05 19:00"))
    fk.hoy = "2026-12-09"
    R.main(_ts("2026-12-09 15:47"))
    monkeypatch.setattr(dashboard, "SALIDA", str(tmp_path / "salida"))
    dashboard.main()
    md = open(tmp_path / "salida" / "dashboard.md").read()
    assert "Métricas por cartera" in md and "SPY comprar y mantener" in md
    assert os.path.exists(tmp_path / "salida" / "graficos" / "carteras.png")
    assert auditar.auditar()["ok"]
    fn = os.path.join(R.insumos_dir(), "senal_2026-11-30.json")
    d = json.load(open(fn))
    d["desempleo_publicado"]["2026-10"] = 9.9
    json.dump(d, open(fn, "w"))
    res = auditar.auditar()
    assert not res["ok"]
    assert any("insumos alterados" in c["detalle"] for c in res["controles"] if not c["ok"])
