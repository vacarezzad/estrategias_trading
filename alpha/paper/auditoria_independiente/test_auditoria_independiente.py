"""Pruebas de la auditoría independiente pre-ejecución (fase 3).

- Las expectativas se calculan a mano o con oraculo.py (que no comparte código con el sistema).
- Las pruebas marcadas `xfail(strict=True)` documentan HALLAZGOS: describen el comportamiento correcto y hoy fallan.
  Cuando se corrija el hallazgo, la prueba pasa y pytest avisa (XPASS estricto = hay que quitar la marca).
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(__file__))
import oraculo as O  # noqa: E402

from alpha import fase2_spec as spec  # noqa: E402  (solo para comparar contra el oráculo)
from alpha.paper import motor  # noqa: E402
from alpha.paper import registro as R  # noqa: E402

HALLAZGO = pytest.mark.xfail(strict=True, reason="hallazgo documentado en AUDITORIA_INDEPENDIENTE_PRE_EJECUCION.md")


# ============================================================================ mercado sintético controlable
class Mercado:
    """Libro y fuentes sintéticas. Por defecto: CCL = 1000 exacto (GGAL BYMA 10.000 × 10 / GGAL NYSE 100),
    CEDEAR SPY 9.990/10.010 (medio 10.000), CEDEAR SPXL 4.990/5.010 (medio 5.000), mucha cantidad."""

    def __init__(self, mp, tmp):
        self.hoy = "2026-12-05"
        self.abierto = True           # Yahoo .BA con barras de hoy
        self.byma_vol = None          # volumen BYMA open data (None = según self.abierto)
        self.book = {"SPY": [9990, 10010, 10_000, 10_000, 10_000], "SPXL": [4990, 5010, 10_000, 10_000, 5000]}
        self.ggal_ba, self.ggal_ny = 10_000.0, 100.0
        self.caidas = set()           # fuentes que fallan
        self.eventos = []
        self.ny_fijo = {}             # dividendos / desdoblamientos que publica "Yahoo"
        self.irx = ("2026-12-04", 3.6)
        mp.setattr(R, "DATOS", str(tmp / "datos"))
        for n in ("fetch_data912", "fetch_byma", "fetch_yf_intraday", "fetch_yf_quote", "fetch_daily", "fetch_bls",
                  "fetch_eventos_yf", "fetch_irx"):
            mp.setattr(R, n, getattr(self, n))
        idx = pd.bdate_range("1993-02-01", "2026-12-04")
        lvl = pd.Series(np.linspace(30, 700, len(idx)), idx)  # tendencia alcista sin caídas
        self.adj = pd.DataFrame({"SPY": lvl, "SPXL": lvl / 3, "SPY.BA": lvl * 1000 / 60, "SPXL.BA": lvl * 1000 / 75})
        per = pd.period_range("2023-01", "2026-11", freq="M")
        self.un = pd.Series(4.0, index=[str(p) for p in per])

    def _chk(self, n):
        if n in self.caidas:
            raise RuntimeError(f"{n} caída (simulada)")

    def fetch_data912(self, kind="arg_cedears"):
        self._chk("data912")
        if kind == "arg_stocks":
            return {"GGAL": {"symbol": "GGAL", "px_bid": self.ggal_ba - 5, "px_ask": self.ggal_ba + 5, "q_bid": 1e4,
                             "q_ask": 1e4, "c": self.ggal_ba, "v": 1e6, "q_op": 100}}
        return {s: {"symbol": s, "px_bid": b[0], "px_ask": b[1], "q_bid": b[2], "q_ask": b[3], "c": b[4], "v": 1e5,
                    "q_op": 10} for s, b in self.book.items()}

    def fetch_byma(self):
        self._chk("byma")
        v = self.byma_vol if self.byma_vol is not None else (1000.0 if self.abierto else 0.0)
        return [{"symbol": "SPY", "settlementType": "2", "bidPrice": 9990, "offerPrice": 10010, "quantityBid": 1,
                 "quantityOffer": 1, "trade": 10000, "volume": v, "volumeAmount": v * 1e4, "numberOfOrders": 1,
                 "denominationCcy": "ARS"}]

    def fetch_yf_intraday(self):
        self._chk("yahoo")
        d = self.hoy if self.abierto else "2026-12-04"
        h = f"{d}T15:40:00-03:00"
        spy_ny = self.ny_fijo.get("SPY", self.book["SPY"][4] * 60 / 1000)
        return {"SPY": {"ultimo": spy_ny, "hora_dato": h, "volumen": 1}, "GGAL": {"ultimo": self.ggal_ny, "hora_dato": h,
                "volumen": 1}, "SPXL": {"ultimo": self.book["SPXL"][4] * 25 / 1000, "hora_dato": h, "volumen": 1},
                "SPY.BA": {"ultimo": 10000.0, "hora_dato": h, "volumen": 1}}

    def fetch_yf_quote(self, t):
        raise RuntimeError("sin cotización NYSE")

    def fetch_daily(self):
        self._chk("yahoo_diario")
        return self.adj, self.adj

    def fetch_eventos_yf(self):
        self._chk("yahoo")
        return list(self.eventos)

    def fetch_irx(self):
        self._chk("yahoo")
        return self.irx

    def fetch_bls(self):
        self._chk("bls")
        return self.un


@pytest.fixture
def mk(monkeypatch, tmp_path):
    return Mercado(monkeypatch, tmp_path)


def ts(s):
    return pd.Timestamp(s, tz=R.TZ)


def csv_(n):
    return O.leer(R.DATOS, n)


def dia(mk, fecha, hora="15:47"):
    mk.hoy = fecha
    return R.main(ts(f"{fecha} {hora}"))


def arrancar(mk):
    dia(mk, "2026-12-05", "19:00")   # sábado: señal
    dia(mk, "2026-12-09")            # primera rueda


# ============================================================================ 1. motor financiero (valores a mano)
def test_ejecucion_conocida_a_mano(mk):
    arrancar(mk)
    e = [r for r in csv_("ejecuciones")]
    # capital idéntico: ARS 1.000.000 / CCL 1000 = USD 1000 en las 9 carteras, en la misma corrida
    ap = [r for r in e if r["lado"] == "aporte"]
    assert len(ap) == 9 and {r["run_id"] for r in ap} == {ap[0]["run_id"]}
    assert all(abs(float(r["cash_usd_delta"]) - 1000.0) < 1e-9 for r in ap)
    # B (1,0x): objetivo floor(1e6/10.000)=100; alcanza para floor(1e6 / (10.010 × 1,006655)) = 99
    b = [r for r in e if r["cartera"] == "B" and r["simbolo"] == "SPY"][0]
    assert b["lado"] == "compra" and int(b["cant_ejecutada"]) == 99 and float(b["precio_ejecutable"]) == 10010
    assert abs(float(b["monto_ars"]) - 990_990) < 1e-6
    assert abs(float(b["comision_ars"]) - 4954.95) < 1e-6          # 0,5%
    assert abs(float(b["derechos_ars"]) - 495.495) < 1e-6          # 0,05%
    assert abs(float(b["iva_ars"]) - 1144.593450) < 1e-6           # 21% de las dos anteriores
    assert abs(float(b["costo_spread_ars"]) - 990) < 1e-6           # 99 × (10.010 − 10.000)
    # A (1,5x): SPXL primero: floor(250.000/5.000)=50 → 250.500 + 1.667,0775; SPY: floor(747.832,9225/10.076,61655)=74
    a = {r["simbolo"]: r for r in e if r["cartera"] == "A" and r["lado"] != "aporte"}
    assert int(a["SPXL"]["cant_ejecutada"]) == 50 and int(a["SPY"]["cant_ejecutada"]) == 74
    foto = {r["cartera"]: r for r in csv_("carteras")}
    cash_a = 1_000_000 - 250_500 * 1.006655 - 740_740 * 1.006655
    assert abs(float(foto["A"]["cash_usd"]) - cash_a / 1000) < 1e-9
    v_a = 74 * 10_000 + 50 * 5_000 + cash_a
    assert abs(float(foto["A"]["valor_ars"]) - v_a) < 1e-6
    assert abs(float(foto["A"]["exposicion_efectiva"]) - (740_000 + 3 * 250_000) / v_a) < 1e-9
    # B&H, B y B2 son idénticas el día 1; CTE con su exposición
    assert foto["B"]["valor_ars"] == foto["SPY_BH"]["valor_ars"] == foto["B2"]["valor_ars"]


def test_cantidades_enteras_y_sin_negativos(mk):
    arrancar(mk)
    for r in csv_("carteras"):
        assert float(r["qty_SPY"]).is_integer() and float(r["qty_SPXL"]).is_integer()
        assert float(r["cash_usd"]) >= -1e-12 and int(r["qty_SPY"]) >= 0 and int(r["qty_SPXL"]) >= 0


def test_oraculo_reconstruye_todo_y_conserva_patrimonio(mk):
    arrancar(mk)
    mk.book["SPY"] = [10990, 11010, 50, 50, 11000]      # +10%, poca punta
    mk.book["SPXL"] = [6490, 6510, 7, 3, 6500]          # +30%, punta mínima
    dia(mk, "2026-12-10")
    mk.book["SPY"] = [8990, 9010, 10_000, 10_000, 9000]
    dia(mk, "2026-12-11")
    res = O.reconstruir(R.DATOS)
    assert res["errores"] == [], res["errores"][:5]
    assert res["conservacion"] and max(abs(d) for _, _, d in res["conservacion"]) < 1e-4
    for n in R.ARCHIVOS:
        assert O.cadena_ok(R.DATOS, n)[0], n


def test_shock_de_precios_sin_crear_ni_destruir_patrimonio(mk):
    arrancar(mk)
    q = {r["cartera"]: r for r in csv_("carteras")}
    mk.book["SPY"] = [7990, 8010, 10_000, 10_000, 8000]      # SPY −20%
    mk.book["SPXL"] = [1990, 2010, 10_000, 10_000, 2000]     # SPXL −60%
    dia(mk, "2026-12-10")
    hoy = {r["cartera"]: r for r in csv_("carteras") if r["fecha"] == "2026-12-10"}
    for k, r in hoy.items():
        if k in ("A", "B", "B2", "C", "SPY_BH", "CTE_A", "CTE_B", "CTE_B2", "CTE_C"):
            cash = float(q[k]["cash_usd"]) * (1 + (0.036 - 0.01) / 365)   # 1 día de interés: IRX 3,6% − 1 pp
            esperado = int(q[k]["qty_SPY"]) * 8000 + int(q[k]["qty_SPXL"]) * 2000 + cash * 1000
            assert abs(float(r["valor_ars"]) - esperado) < 1e-6, k


def test_shock_ccl_solo_cambia_la_conversion(mk):
    arrancar(mk)
    q = {r["cartera"]: r for r in csv_("carteras")}
    mk.ggal_ba = 13_000.0                     # CCL 1000 → 1300
    dia(mk, "2026-12-10")
    hoy = {r["cartera"]: r for r in csv_("carteras") if r["fecha"] == "2026-12-10"}
    for k, r in hoy.items():
        ced = int(q[k]["qty_SPY"]) * 10_000 + int(q[k]["qty_SPXL"]) * 5_000
        cash = float(q[k]["cash_usd"]) * (1 + 0.026 / 365)
        assert abs(float(r["valor_usd"]) - (ced / 1300 + cash)) < 1e-9
        assert abs(float(r["valor_ars"]) - (ced + cash * 1300)) < 1e-6


def test_parcial_y_pendiente_se_completa(mk):
    mk.book["SPXL"] = [4990, 5010, 10_000, 3, 5000]
    arrancar(mk)
    e = csv_("ejecuciones")
    a = [r for r in e if r["cartera"] == "A" and r["simbolo"] == "SPXL"][0]
    assert int(a["cant_ejecutada"]) == 3 and int(a["cant_pendiente"]) == 47
    assert a["motivo_pendiente"] == "cantidad_insuficiente_en_punta" and a["objetivo_completo"] == "False"
    mk.book["SPXL"] = [4990, 5010, 10_000, 10_000, 5000]
    dia(mk, "2026-12-10")
    a2 = [r for r in csv_("ejecuciones") if r["cartera"] == "A" and r["fecha"] == "2026-12-10" and r["lado"] != "interes"]
    assert a2 and all(r["objetivo_completo"] == "True" for r in a2)
    assert O.reconstruir(R.DATOS)["errores"] == []


def test_metricas_del_tablero_contra_oraculo(mk, monkeypatch, tmp_path):
    from alpha.paper import dashboard as D
    arrancar(mk)
    for i, (fecha, spy) in enumerate((("2026-12-10", 10500), ("2026-12-11", 9500), ("2026-12-14", 9800))):
        mk.book["SPY"] = [spy - 10, spy + 10, 10_000, 10_000, spy]
        dia(mk, fecha)
    monkeypatch.setattr(D, "SALIDA", str(tmp_path / "salida"))
    d = D.construir()
    M = d["M"].set_index("cartera")
    ref = O.metricas(csv_("carteras"))
    for k, m in ref.items():
        assert abs(M.loc[k, "retorno_acum"] - m["retorno"]) < 1e-12
        assert abs(M.loc[k, "dd_max"] - m["dd_max"]) < 1e-12
        assert abs(M.loc[k, "dd_actual"] - m["dd_actual"]) < 1e-12
        assert math.isnan(M.loc[k, "cagr"]) and math.isnan(M.loc[k, "sharpe"])  # muestra insuficiente


# ============================================================================ 2. señal e información futura
def _camino(rng, n=420):
    r = rng.normal(0.007, 0.045, n)
    for _ in range(3):                       # caídas fuertes
        i = rng.integers(20, n - 10)
        r[i:i + 4] -= 0.07
    lvl = 100 * np.cumprod(1 + r)
    meses = pd.date_range("1990-01-31", periods=n, freq="ME")
    u = 5 + np.cumsum(rng.normal(0, 0.12, n))
    une = {m.strftime("%Y-%m"): float(round(x, 1)) for m, x in zip(meses, u)}
    for m in rng.choice(list(une), 6, replace=False):    # meses sin publicar
        une.pop(m)
    return [(m.date().isoformat(), float(v)) for m, v in zip(meses, lvl)], une


def test_senal_oraculo_igual_a_spec_en_caminos_aleatorios():
    """Oráculo (texto de la spec, aritmética de Python) vs fase2_spec (pandas) en 40 caminos con caídas y meses sin
    dato. Toda diferencia debe ser un empate exacto de desempleo (ver hallazgo de punto flotante)."""
    rng = np.random.default_rng(7)
    n_cmp = n_pan = n_pel = n_emp = 0
    dif_en_empate, dif_sin_empate = [], []
    for _ in range(40):
        niv, une = _camino(rng)
        lvl = pd.Series({pd.Timestamp(d): v for d, v in niv})
        un = pd.Series({pd.Timestamp(k + "-01") + pd.offsets.MonthEnd(0): v for k, v in une.items()}).sort_index()
        for i in range(30, len(niv), 7):
            M = lvl.index[i]
            S, E, _ = R.calcular_senal(lvl.loc[:M], un, M)
            o = O.senal(niv[: i + 1], une)
            if not o["valido"]:
                assert not len(E) or E.index[-1] != M
                continue
            n_cmp += 1
            n_pan += o["panico"]
            n_pel += o["peligro"]
            n_emp += bool(o["empates"])
            igual = all(float(E.iloc[-1][spec.NAMES[k]]) == o["expo"][k] for k in ("A", "B", "B2", "C")) and \
                all(bool(S.iloc[-1][c]) == o[c] for c in ("tendencia_ok", "empleo_ok", "peligro", "caida", "panico"))
            if not igual:
                (dif_en_empate if o["empates"] else dif_sin_empate).append(M)
    assert n_cmp > 1000 and n_pan > 20 and n_pel > 20
    assert dif_sin_empate == []
    # con datos de 1 decimal los empates existen y a veces el redondeo los decide distinto que la aritmética exacta
    assert n_emp > 0 and len(dif_en_empate) > 0


def test_H_empate_de_desempleo_en_datos_reales():
    """Hallazgo documental: en UNRATE 1948-2026 hubo 2 empates exactos (1981-09 y 2007-02) en 934 meses; en 1981-09
    la implementación con pandas decide distinto que la aritmética exacta. No se corrige (la spec congelada es el
    código y los insumos quedan guardados, así que el resultado es reproducible), pero se debe registrar."""
    p = os.path.join(ROOT, "alpha", "data", "bls_unrate.csv")
    if not os.path.exists(p):
        pytest.skip("sin datos históricos")
    from fractions import Fraction
    from alpha import exp_fase2 as X
    u = X.unrate(False).dropna()
    m = u.rolling(12, min_periods=10).mean()
    vals = list(u.items())
    empates, distintos = [], []
    for i in range(11, len(vals)):
        w = [Fraction(str(round(v, 1))) for _, v in vals[i - 11: i + 1]]
        cur = Fraction(str(round(vals[i][1], 1)))
        if cur == sum(w) / 12:
            empates.append(vals[i][0])
            if (cur <= sum(w) / 12) != (vals[i][1] <= m.iloc[i]):
                distintos.append(vals[i][0])
    assert len(empates) == 2 and len(distintos) == 1


def test_senal_registrada_real_coincide_con_oraculo():
    p = os.path.join(ROOT, "alpha", "paper", "datos", "insumos", "senal_2026-11-30.json")
    if not os.path.exists(p):
        pytest.skip("insumos reales solo en la rama por defecto")
    ins = json.load(open(p))
    niv = sorted(ins["nivel_SPY_adj_mensual"].items())
    o = O.senal(niv, ins["desempleo_publicado"])
    assert o["valido"] and o["expo"] == {"A": 1.5, "B": 1.0, "B2": 1.0, "C": 1.25}


def test_sin_informacion_futura(mk):
    """La señal de M no cambia si se alteran datos posteriores a M: niveles de diciembre y el desempleo de
    noviembre (publicado el 4-dic, después de M), ni si Yahoo re-ajusta por dividendos toda la historia."""
    dia(mk, "2026-12-05", "19:00")
    base = [(r["estrategia_id"], r["exposicion"], r["tendencia_ok"], r["empleo_ok"]) for r in csv_("senales")]
    for variante in ("futuro", "dividendo"):
        sub = os.path.join(os.path.dirname(R.DATOS), variante)
        R.DATOS = sub
        adj = mk.adj.copy()
        if variante == "futuro":
            mk.un = mk.un.copy()
            mk.un["2026-11"] = 9.9                          # dato de t (no de t−1)
            extra = pd.DataFrame(adj.iloc[-1:].values * 0.5, index=[pd.Timestamp("2026-12-04")], columns=adj.columns)
            adj = pd.concat([adj.iloc[:-1], extra])         # derrumbe en diciembre (después de M)
        else:
            adj = adj * 0.97                                # re-ajuste proporcional de toda la serie
        mk.adj = adj
        dia(mk, "2026-12-05", "19:00")
        got = [(r["estrategia_id"], r["exposicion"], r["tendencia_ok"], r["empleo_ok"]) for r in csv_("senales")]
        assert got == base, variante


def test_datos_desactualizados_no_generan_senal(mk):
    mk.adj = mk.adj.loc[:"2026-11-20"]
    dia(mk, "2026-12-05", "19:00")
    assert csv_("senales") == []
    assert any(r["tipo"] == "datos_desactualizados" for r in csv_("incidentes"))


# ============================================================================ 3. estrés y fallas
def test_mercado_cerrado_y_fuera_de_horario(mk):
    dia(mk, "2026-12-05", "19:00")
    mk.abierto = False
    dia(mk, "2026-12-09")
    assert csv_("ejecuciones") == []
    mk.abierto = True
    dia(mk, "2026-12-10", "10:59")
    dia(mk, "2026-12-10", "17:00")
    assert csv_("ejecuciones") == []


def test_caida_de_fuentes_no_ejecuta_ni_corrompe(mk):
    dia(mk, "2026-12-05", "19:00")
    mk.caidas = {"data912"}
    assert dia(mk, "2026-12-09") == 0
    assert csv_("ejecuciones") == [] and csv_("carteras") == []
    mk.caidas = {"bls", "yahoo_diario"}
    dia(mk, "2026-12-10", "15:47")      # sin BLS ni diario: igual ejecuta la señal ya registrada
    assert len([r for r in csv_("ejecuciones") if r["lado"] == "aporte"]) == 9
    assert O.reconstruir(R.DATOS)["errores"] == []


def test_reinicio_de_corrida_no_duplica(mk):
    arrancar(mk)
    n = {k: len(csv_(k)) for k in ("ejecuciones", "carteras", "senales")}
    dia(mk, "2026-12-09", "16:17")
    dia(mk, "2026-12-09", "16:40")
    assert {k: len(csv_(k)) for k in n} == n


def test_ccl_de_respaldo_si_falla_ggal(mk):
    dia(mk, "2026-12-05", "19:00")
    mk.ggal_ny = 0.0
    dia(mk, "2026-12-09")
    c = csv_("corridas")[-1]
    assert c["fx_fuente"] == "CCL_SPY" and abs(float(c["fx_ccl"]) - 1000) < 1e-9


def test_A4_sin_cotizacion_de_spxl_no_anula_carteras_sin_spxl(mk):
    """A4 (corregido): si SPXL no tiene puntas ni último, las carteras sin SPXL (B, B2, SPY_BH) operan y se valúan;
    las que necesitan SPXL compran SPY y dejan SPXL pendiente."""
    dia(mk, "2026-12-05", "19:00")
    mk.book["SPXL"] = [0, 0, 0, 0, 0]
    dia(mk, "2026-12-09")
    mk.book["SPXL"] = [4990, 5010, 10_000, 10_000, 5000]
    fotos = {r["cartera"]: r for r in csv_("carteras")}
    assert "SPY_BH" in fotos and not math.isnan(float(fotos["SPY_BH"]["valor_ars"]))
    a = [r for r in csv_("ejecuciones") if r["cartera"] == "A" and r["simbolo"] == "SPXL"][0]
    assert a["motivo_pendiente"] == "libro_invalido" and a["objetivo_completo"] == "False"
    # al día siguiente con SPXL cotizando, completa; y si vuelve a faltar, valúa con el último medio registrado
    dia(mk, "2026-12-10")
    mk.book["SPXL"] = [0, 0, 0, 0, 0]
    dia(mk, "2026-12-11")
    f11 = {r["cartera"]: r for r in csv_("carteras") if r["fecha"] == "2026-12-11"}
    assert float(f11["A"]["px_SPXL_medio"]) == 5000.0 and len(f11) == 9
    assert O.reconstruir(R.DATOS)["errores"] == []


@HALLAZGO
def test_H_spread_extraordinario_no_debe_ejecutarse(mk):
    """Con un spread de 40% no debería suponerse una compra (ningún operador la haría); hoy se ejecuta."""
    dia(mk, "2026-12-05", "19:00")
    mk.book["SPXL"] = [4000, 6000, 10_000, 10_000, 5000]
    dia(mk, "2026-12-09")
    a = [r for r in csv_("ejecuciones") if r["cartera"] == "A" and r["simbolo"] == "SPXL"][0]
    assert int(a["cant_ejecutada"]) == 0


def test_A3_volumen_de_la_rueda_anterior_no_abre_el_mercado(mk):
    """A3 (corregido). Feriado en BYMA: Yahoo no tiene barras de hoy, pero BYMA open data sigue mostrando el volumen de la rueda
    anterior (pasó el 8-dic a las 03:17). Antes eso habilitaba una ejecución con el libro viejo."""
    dia(mk, "2026-12-05", "19:00")
    mk.abierto, mk.byma_vol = False, 6893.0
    dia(mk, "2026-12-08")
    assert csv_("ejecuciones") == []


def test_A1_dividendo_de_spy_se_acredita_neto_de_retencion(mk):
    """A1 (corregido). Ex-dividendo el 10-dic: USD 1,80 por acción. B&H tenía 99 CEDEARs SPY (ratio 60) al cierre
    del 9: cobra 99/60 × 1,80 × 0,70 = USD 2,079. Quien compra el mismo día ex no cobra."""
    arrancar(mk)
    antes = {r["cartera"]: r for r in csv_("carteras")}
    mk.eventos = [{"tipo": "dividendo", "simbolo": "SPY", "fecha_ex": "2026-12-10", "valor": 1.80}]
    mk.book["SPY"] = [9960, 9980, 10_000, 10_000, 9970]          # el CEDEAR baja ~0,3%
    dia(mk, "2026-12-10")
    div = {r["cartera"]: r for r in csv_("ejecuciones") if r["lado"] == "dividendo"}
    assert abs(float(div["SPY_BH"]["cash_usd_delta"]) - 99 / 60 * 1.80 * 0.70) < 1e-12
    hoy = {r["cartera"]: r for r in csv_("carteras") if r["fecha"] == "2026-12-10"}
    caida = 99 * 30                                                 # ARS
    cobro = 99 / 60 * 1.80 * 0.70 * 1000
    interes = float(antes["SPY_BH"]["cash_usd"]) * 0.026 / 365 * 1000
    assert abs(float(hoy["SPY_BH"]["valor_ars"]) - (float(antes["SPY_BH"]["valor_ars"]) - caida + cobro + interes)) < 1e-6
    dia(mk, "2026-12-11")                                           # no se acredita dos veces
    assert len([r for r in csv_("ejecuciones") if r["lado"] == "dividendo"]) == len(div)
    assert O.reconstruir(R.DATOS)["errores"] == []


def test_A1_cambio_de_ratio_sin_cargar_bloquea_y_cargado_ajusta(mk, monkeypatch, tmp_path):
    """A1 (corregido). Si el CEDEAR SPY pasa de 60:1 a 120:1 sin cargarlo, la prima da −50% y la corrida se bloquea
    (no se valúa ni se opera). Cargado en eventos_cedear.csv, la cantidad se duplica y el patrimonio se conserva."""
    from alpha.paper import eventos as EV
    arrancar(mk)
    antes = {r["cartera"]: r for r in csv_("carteras")}
    mk.ny_fijo["SPY"] = 600.0                                       # el subyacente no se mueve
    mk.book["SPY"] = [4995, 5005, 10_000, 10_000, 5000]
    dia(mk, "2026-12-10")
    assert not [r for r in csv_("carteras") if r["fecha"] == "2026-12-10"]
    assert any(r["tipo"] == "posible_cambio_ratio" for r in csv_("incidentes"))
    man = tmp_path / "eventos_cedear.csv"
    man.write_text("fecha_efectiva,simbolo,ratio_anterior,ratio_nuevo,fuente\n2026-12-10,SPY,60,120,prueba\n")
    monkeypatch.setattr(EV, "MANUAL", str(man))
    dia(mk, "2026-12-11")
    hoy = {r["cartera"]: r for r in csv_("carteras") if r["fecha"] == "2026-12-11"}
    assert int(hoy["SPY_BH"]["qty_SPY"]) == 2 * int(antes["SPY_BH"]["qty_SPY"])
    assert abs(float(hoy["SPY_BH"]["valor_ars"]) / float(antes["SPY_BH"]["valor_ars"]) - 1) < 0.001


def test_A2_liquidez_rinde_tbills_menos_1pp(mk):
    """A2 (corregido). fase2_spec: la liquidez rinde T-bills − 1 pp (piso 0), por días corridos / 365."""
    arrancar(mk)
    c0 = {r["cartera"]: float(r["cash_usd"]) for r in csv_("carteras")}
    mk.irx = ("2026-12-11", 0.5)                      # tasa bajo 1%: piso 0
    dia(mk, "2026-12-14")                             # lunes: 5 días desde el 9 con IRX 3,6% registrado el 9
    i = {r["cartera"]: float(r["cash_usd_delta"]) for r in csv_("ejecuciones") if r["lado"] == "interes"}
    # la tasa vigente al devengar es la última registrada (0,5% -> piso 0)
    assert all(v == 0.0 for v in i.values())
    mk.irx = ("2026-12-14", 4.6)
    dia(mk, "2026-12-16")
    i2 = [r for r in csv_("ejecuciones") if r["lado"] == "interes" and r["fecha"] == "2026-12-16"]
    for r in i2:
        assert abs(float(r["cash_usd_delta"]) - c0[r["cartera"]] * 0.036 * 2 / 365) < 1e-9   # 10 decimales
    assert O.reconstruir(R.DATOS)["errores"] == []


# ============================================================================ A5: métricas relativas
def test_A5_beta_te_alfa_y_referencias_equivalentes():
    """Serie sintética: la estrategia rinde exactamente 1,5 × SPY por día y la liquidez 0. Entonces β = 1,5,
    TE = 0,5·σ_SPY·√252, la referencia β-equivalente y la vol-equivalente coinciden con la estrategia (dif. 0) y el
    alfa anual no se muestra con menos de 252 ruedas."""
    import random
    from alpha.paper import dashboard as D
    rnd = random.Random(7)
    for n, alfa_visible in ((70, False), (260, True)):
        fechas = [str(d.date()) for d in pd.bdate_range("2027-01-04", periods=n + 1)]
        rb = [0.0] + [rnd.gauss(0.0004, 0.01) for _ in range(n)]
        vb, vs = [1000.0], [1000.0]
        for r in rb[1:]:
            vb.append(vb[-1] * (1 + r))
            vs.append(vs[-1] * (1 + 1.5 * r))
        g = pd.DataFrame({"fecha": fechas, "valor_usd": vs})
        bh = pd.DataFrame({"fecha": fechas, "valor_usd": vb})
        res = D.relativas(g, bh, None)
        m = sum(rb[1:]) / n
        sd = (sum((r - m) ** 2 for r in rb[1:]) / (n - 1)) ** 0.5
        assert res["n_obs_rel"] == n
        assert abs(res["beta"] - 1.5) < 1e-9 and abs(res["k_vol"] - 1.5) < 1e-9
        assert abs(res["te_anual"] - 0.5 * sd * 252 ** 0.5) < 1e-9
        assert abs(res["dif_vs_beta_eq_pp"]) < 1e-9 and abs(res["dif_vs_vol_eq_pp"]) < 1e-9
        assert (not math.isnan(res["alfa_anual"])) == alfa_visible
        if alfa_visible:
            assert abs(res["alfa_anual"]) < 1e-12
    # con pocas observaciones no se informa nada relativo
    corto = D.relativas(g.head(30), bh.head(30), None)
    assert math.isnan(corto["beta"]) and math.isnan(corto["te_anual"])


def test_A5_liquidez_de_referencia_sin_mirar_adelante():
    """La tasa de la liquidez entre t−1 y t usa el último ^IRX publicado hasta t−1, nunca uno posterior."""
    from alpha.paper import dashboard as D
    mac = pd.DataFrame({"serie": ["^IRX", "^IRX"], "periodo": ["2027-01-04", "2027-01-06"], "valor": ["5.0", "50.0"]})
    r = D.tasa_liquidez_diaria(pd.Series(["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07"]), mac)
    assert r[0] == 0.0
    assert abs(r[1] - 0.04 / 365) < 1e-15 and abs(r[2] - 0.04 / 365) < 1e-15   # el 50% del 6 no se usa el 6
    assert abs(r[3] - 0.49 / 365) < 1e-15
