"""Fase 3 — paper trading prospectivo de las estrategias congeladas (alpha/fase2_spec.py). SIN dinero real,
sin cuentas de inversión, sin envío de órdenes.

Una corrida por día hábil cerca del cierre de BYMA (GitHub Actions, rama por defecto). Cada corrida:
  1. verifica que la especificación no cambió (sha256 contra alpha/paper/SPEC_SHA256);
  2. registra el mercado tal como está en ese momento (BYMA: mejor punta, cantidades, volumen; NYSE: último precio
     y punta si está disponible; CCL implícito; prima de cada CEDEAR contra su valor teórico);
  3. registra las observaciones macro nuevas o revisadas (BLS) con la hora en que el sistema las vio por primera vez;
  4. si cerró un mes nuevo, calcula la señal con datos disponibles en ese momento y congela sus insumos;
  5. si BYMA está en rueda, ejecuta virtualmente las órdenes pendientes de las 9 carteras con el libro real;
  6. registra la foto diaria de cada cartera y los incidentes, y cierra la corrida.

Todos los archivos de alpha/paper/datos/ son de solo agregado y están encadenados con hash (ver ledger.py).
Los derivados (tablero, auditoría) se regeneran en alpha/paper/salida/ y no son fuente de verdad.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import sys
import traceback

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from alpha import fase2_spec as spec  # noqa: E402
from alpha.paper import eventos as EV  # noqa: E402
from alpha.paper import ledger  # noqa: E402
from alpha.paper import motor  # noqa: E402

TZ = "America/Argentina/Buenos_Aires"
UA = {"User-Agent": "Mozilla/5.0 (research paper log)"}
INICIO = "2026-11-30"          # primera señal del período prospectivo (24 meses: hasta la señal de 2028-11-30)
FIN = "2028-11-30"
DATOS = os.environ.get("ALPHA_PAPER_DATOS") or os.path.join(HERE, "datos")  # otra ruta solo para pruebas
ARCHIVOS = ("corridas", "macro", "mercado", "senales", "ejecuciones", "carteras", "incidentes", "eventos")
# Cada corrección operativa se registra una vez como incidente `correccion_operativa` (no reescribe filas).
VERSION_MOTOR = ("v2 2026-12-08: correcciones de la auditoría pre-ejecución C1 (horarios), M3 (sincronización), "
                 "A1 (dividendos y ratios), A2 (interés de la liquidez T-bills − 1 pp), A3 (apertura con datos de hoy), "
                 "A4 (precio de respaldo si falta cotización), A5 (beta, alfa, TE y referencias equivalentes)")
SPEC_FILE = os.path.join(os.path.dirname(HERE), "fase2_spec.py")
CEDEARS = ["SPY", "SPXL", "SPYD", "SPXLD"]
YF_INTRA = ["SPY", "SPXL", "GGAL", "SPY.BA", "SPXL.BA", "GGAL.BA"]
RATIO_GGAL = 10.0
HORA_APERTURA, HORA_CIERRE = dt.time(11, 0), dt.time(17, 0)


def path(name: str) -> str:
    return os.path.join(DATOS, f"{name}.csv")


def insumos_dir() -> str:
    return os.path.join(DATOS, "insumos")


def now_ar() -> pd.Timestamp:
    return pd.Timestamp.now(tz=TZ)


def sha256_file(p: str) -> str:
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def spec_esperado() -> str:
    return open(os.path.join(HERE, "SPEC_SHA256")).read().strip()


# ----------------------------------------------------------------------------- fuentes (red; se reemplazan en tests)
def fetch_data912(kind: str = "arg_cedears") -> dict:
    r = requests.get(f"https://data912.com/live/{kind}", headers=UA, timeout=60)
    r.raise_for_status()
    return {x["symbol"]: x for x in r.json()}


def fetch_byma() -> list:
    body = {"excludeZeroPxAndQty": False, "T2": True, "T1": False, "T0": False}
    r = requests.post("https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free/cedears", json=body,
                      headers={**UA, "Content-Type": "application/json"}, timeout=60, verify=False)
    r.raise_for_status()
    return [x for x in r.json() if x.get("symbol") in ("SPY", "SPXL")]


def fetch_yf_intraday() -> dict:
    """Último precio de 1 minuto de cada ticker y su hora (NYSE y BYMA vía Yahoo, con demora de Yahoo)."""
    import yfinance as yf
    d = yf.download(YF_INTRA, period="1d", interval="1m", auto_adjust=False, progress=False)
    out = {}
    for t in YF_INTRA:
        try:
            c = d["Close"][t].dropna()
            v = d["Volume"][t].dropna()
            if len(c):
                out[t] = {"ultimo": float(c.iloc[-1]), "hora_dato": c.index[-1].tz_convert(TZ).isoformat(),
                          "volumen": float(v.sum())}
        except Exception:  # noqa: BLE001
            pass
    return out


def fetch_yf_quote(t: str) -> dict:
    import yfinance as yf
    i = yf.Ticker(t).info
    return {k: i.get(k) for k in ("bid", "ask", "bidSize", "askSize", "regularMarketPrice", "regularMarketTime",
                                  "regularMarketVolume")}


def fetch_daily():
    import yfinance as yf
    d = yf.download(["SPY", "SPXL", "SPY.BA", "SPXL.BA"], period="max", auto_adjust=False, progress=False)
    adj, cl = d["Adj Close"].copy(), d["Close"].copy()
    adj.index = pd.to_datetime(adj.index).tz_localize(None)
    cl.index = adj.index
    return adj, cl


def fetch_eventos_yf() -> list[dict]:
    """Dividendos y desdoblamientos de SPY y SPXL publicados por Yahoo desde el inicio del período."""
    import yfinance as yf
    out = []
    for t in ("SPY", "SPXL"):
        tk = yf.Ticker(t)
        for tipo, ser in (("dividendo", tk.dividends), ("split_subyacente", tk.splits)):
            for d, v in ser.items():
                f = pd.Timestamp(d).tz_localize(None).date().isoformat() if pd.Timestamp(d).tzinfo else \
                    pd.Timestamp(d).date().isoformat()
                if f >= INICIO and float(v) > 0:
                    out.append({"tipo": tipo, "simbolo": t, "fecha_ex": f, "valor": float(v)})
    return out


def fetch_irx() -> tuple[str, float]:
    """Tasa de T-bills a 13 semanas (^IRX, % anual) del último cierre disponible."""
    import yfinance as yf
    d = yf.download("^IRX", period="15d", auto_adjust=False, progress=False)["Close"]
    d = d.iloc[:, 0] if hasattr(d, "columns") else d
    d = d.dropna()
    return pd.Timestamp(d.index[-1]).date().isoformat(), float(d.iloc[-1])


def fetch_bls() -> pd.Series:
    y = dt.date.today().year
    body = {"seriesid": ["LNS14000000"], "startyear": str(y - 3), "endyear": str(y)}
    r = requests.post("https://api.bls.gov/publicAPI/v2/timeseries/data/", json=body, headers=UA, timeout=60)
    data = r.json()["Results"]["series"][0]["data"]
    s = pd.Series({f"{x['year']}-{x['period'][1:]}": pd.to_numeric(x["value"], errors="coerce")
                   for x in data if x["period"].startswith("M") and x["period"] != "M13"}).sort_index()
    return s.dropna()  # "-" = mes sin dato publicado (p. ej. oct-2025)


# ----------------------------------------------------------------------------- utilidades
def _num(x, default=float("nan")) -> float:
    try:
        v = float(x)
        return v if not math.isnan(v) else default
    except (TypeError, ValueError):
        return default


def _rows(name: str) -> list[dict]:
    return ledger.read(path(name))


def dia_habil(t: pd.Timestamp) -> bool:
    return t.weekday() < 5


def en_horario(t: pd.Timestamp) -> bool:
    return dia_habil(t) and HORA_APERTURA <= t.time() < HORA_CIERRE


# ----------------------------------------------------------------------------- pasos
def paso_mercado(ctx: dict) -> dict:
    """Registra todas las fuentes de mercado; devuelve libro (Puntas), fx y banderas de mercado abierto."""
    t, run, stamp = ctx["t"], ctx["run_id"], ctx["stamp"]
    rows, libro, d912, stocks, byma, yfi, nyq = [], {}, {}, {}, [], {}, {}
    try:
        d912 = fetch_data912("arg_cedears")
        ctx["fuentes_ok"].append("data912_cedears")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "alto", f"data912 arg_cedears: {e}")
    try:
        stocks = fetch_data912("arg_stocks")
        ctx["fuentes_ok"].append("data912_stocks")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "bajo", f"data912 arg_stocks: {e}")
    try:
        byma = fetch_byma()
        ctx["fuentes_ok"].append("byma_open_data")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "bajo", f"BYMA open data: {e}")
    try:
        yfi = fetch_yf_intraday()
        ctx["fuentes_ok"].append("yfinance_1m")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "medio", f"yfinance intradiario: {e}")
    for tk in ("SPY", "SPXL", "GGAL"):
        try:
            nyq[tk] = fetch_yf_quote(tk)
        except Exception:  # noqa: BLE001
            pass
    if nyq:
        ctx["fuentes_ok"].append("yfinance_quote")

    def nyse_last(tk):
        if tk in yfi:
            return yfi[tk]["ultimo"]
        return _num((nyq.get(tk) or {}).get("regularMarketPrice"))

    # CCL implícito
    g = stocks.get("GGAL") or {}
    g_bid, g_ask = _num(g.get("px_bid"), 0), _num(g.get("px_ask"), 0)
    g_mid = (g_bid + g_ask) / 2 if g_bid > 0 and g_ask >= g_bid else _num(g.get("c"))
    if (math.isnan(g_mid) or g_mid <= 0) and "GGAL.BA" in yfi:
        g_mid = yfi["GGAL.BA"]["ultimo"]
    ccl_ggal = g_mid * RATIO_GGAL / nyse_last("GGAL") if nyse_last("GGAL") > 0 else float("nan")
    s = d912.get("SPY") or {}
    s_mid = (_num(s.get("px_bid"), 0) + _num(s.get("px_ask"), 0)) / 2 if _num(s.get("px_bid"), 0) > 0 else _num(s.get("c"))
    evs = _rows("eventos")
    ratio = {sym: EV.ratio_vigente(sym, t.date().isoformat(), evs) for sym in motor.RATIO}
    ccl_spy = s_mid * ratio["SPY"] / nyse_last("SPY") if nyse_last("SPY") > 0 else float("nan")
    if not math.isnan(ccl_ggal) and ccl_ggal > 0:
        fx, fx_src = ccl_ggal, "CCL_GGAL"
    elif not math.isnan(ccl_spy) and ccl_spy > 0:
        fx, fx_src = ccl_spy, "CCL_SPY"
        ctx["incidente"]("fx_respaldo", "medio", "CCL de GGAL no disponible; se usa el CCL implícito del CEDEAR SPY")
    else:
        fx, fx_src = float("nan"), ""
    if fx_src and not math.isnan(ccl_spy) and not math.isnan(ccl_ggal) and abs(ccl_spy / ccl_ggal - 1) > 0.05:
        ctx["incidente"]("fx_divergente", "medio", f"CCL SPY {ccl_spy:.2f} vs GGAL {ccl_ggal:.2f} difieren más de 5%")

    base = {"run_id": run, "hora_consulta": stamp}
    for sym in CEDEARS:
        x = d912.get(sym)
        if not x:
            continue
        bid, ask, qb, qa, last = (_num(x.get(k), 0) for k in ("px_bid", "px_ask", "q_bid", "q_ask", "c"))
        und = sym.rstrip("D") if sym.endswith("D") else sym
        moneda = "USD" if sym.endswith("D") else "ARS"
        mid = (bid + ask) / 2 if bid > 0 and ask >= bid else float("nan")
        teor = nyse_last(und) / ratio[und] * (fx if moneda == "ARS" else 1.0) if und in ratio else float("nan")
        rows.append({**base, "fuente": "data912", "mercado": "BYMA", "simbolo": sym, "liquidacion": "24hs",
                     "moneda": moneda, "bid": bid, "ask": ask, "q_bid": qb, "q_ask": qa, "ultimo": last,
                     "volumen": _num(x.get("v")), "monto_operado": float("nan"), "n_operaciones": _num(x.get("q_op")),
                     "hora_dato": "", "medio": mid, "spread_pct": (ask - bid) / mid if mid > 0 else float("nan"),
                     "valor_teorico": teor, "prima_vs_teorico": mid / teor - 1 if mid > 0 and teor > 0 else float("nan"),
                     "ccl_ggal": ccl_ggal, "ccl_spy": ccl_spy, "profundidad": "solo_mejor_punta"})
        if sym in motor.SIMBOLOS:
            libro[sym] = motor.Punta(bid, ask, qb, qa, last)
    if g:
        rows.append({**base, "fuente": "data912", "mercado": "BYMA", "simbolo": "GGAL", "liquidacion": "24hs",
                     "moneda": "ARS", "bid": g_bid, "ask": g_ask, "q_bid": _num(g.get("q_bid")),
                     "q_ask": _num(g.get("q_ask")), "ultimo": _num(g.get("c")), "volumen": _num(g.get("v")),
                     "monto_operado": float("nan"), "n_operaciones": _num(g.get("q_op")), "hora_dato": "",
                     "medio": g_mid, "spread_pct": (g_ask - g_bid) / g_mid if g_bid > 0 else float("nan"),
                     "valor_teorico": float("nan"), "prima_vs_teorico": float("nan"), "ccl_ggal": ccl_ggal,
                     "ccl_spy": ccl_spy, "profundidad": "solo_mejor_punta"})
    for x in byma:
        bid, ask = _num(x.get("bidPrice"), 0), _num(x.get("offerPrice"), 0)
        mid = (bid + ask) / 2 if bid > 0 and ask >= bid else float("nan")
        rows.append({**base, "fuente": "byma_open_data", "mercado": "BYMA", "simbolo": x["symbol"],
                     "liquidacion": {"1": "CI", "2": "24hs"}.get(str(x.get("settlementType")), str(x.get("settlementType"))),
                     "moneda": x.get("denominationCcy", ""), "bid": bid, "ask": ask, "q_bid": _num(x.get("quantityBid")),
                     "q_ask": _num(x.get("quantityOffer")), "ultimo": _num(x.get("trade")),
                     "volumen": _num(x.get("volume")), "monto_operado": _num(x.get("volumeAmount")),
                     "n_operaciones": _num(x.get("numberOfOrders")), "hora_dato": "", "medio": mid,
                     "spread_pct": (ask - bid) / mid if mid > 0 else float("nan"), "valor_teorico": float("nan"),
                     "prima_vs_teorico": float("nan"), "ccl_ggal": ccl_ggal, "ccl_spy": ccl_spy,
                     "profundidad": "solo_mejor_punta"})
    for tk, x in yfi.items():
        rows.append({**base, "fuente": "yfinance_1m", "mercado": "BYMA" if tk.endswith(".BA") else "NYSE",
                     "simbolo": tk, "liquidacion": "", "moneda": "ARS" if tk.endswith(".BA") else "USD",
                     "bid": float("nan"), "ask": float("nan"), "q_bid": float("nan"), "q_ask": float("nan"),
                     "ultimo": x["ultimo"], "volumen": x["volumen"], "monto_operado": float("nan"),
                     "n_operaciones": float("nan"), "hora_dato": x["hora_dato"], "medio": float("nan"),
                     "spread_pct": float("nan"), "valor_teorico": float("nan"), "prima_vs_teorico": float("nan"),
                     "ccl_ggal": ccl_ggal, "ccl_spy": ccl_spy, "profundidad": ""})
    for tk, q in nyq.items():
        bid, ask = _num(q.get("bid"), 0), _num(q.get("ask"), 0)
        mid = (bid + ask) / 2 if bid > 0 and ask >= bid else float("nan")
        hora = ""
        if q.get("regularMarketTime"):
            hora = pd.Timestamp(int(q["regularMarketTime"]), unit="s", tz="UTC").tz_convert(TZ).isoformat()
        rows.append({**base, "fuente": "yfinance_quote", "mercado": "NYSE", "simbolo": tk, "liquidacion": "",
                     "moneda": "USD", "bid": bid, "ask": ask, "q_bid": _num(q.get("bidSize")),
                     "q_ask": _num(q.get("askSize")), "ultimo": _num(q.get("regularMarketPrice")),
                     "volumen": _num(q.get("regularMarketVolume")), "monto_operado": float("nan"),
                     "n_operaciones": float("nan"), "hora_dato": hora, "medio": mid,
                     "spread_pct": (ask - bid) / mid if mid > 0 else float("nan"), "valor_teorico": float("nan"),
                     "prima_vs_teorico": float("nan"), "ccl_ggal": ccl_ggal, "ccl_spy": ccl_spy,
                     "profundidad": "solo_mejor_punta"})
    ctx["n"]["mercado"] = ledger.append(path("mercado"), rows)

    hoy = t.date().isoformat()
    abierto_yf = any(yfi.get(k, {}).get("hora_dato", "")[:10] == hoy for k in ("SPY.BA", "SPXL.BA", "GGAL.BA"))
    abierto_nyse = any(yfi.get(k, {}).get("hora_dato", "")[:10] == hoy for k in ("SPY", "SPXL", "GGAL"))
    # A3: BYMA open data no trae fecha (en un feriado sigue mostrando el volumen de la rueda anterior), así que solo
    # cuenta como abierto si Yahoo tiene barras .BA FECHADAS HOY. Sin Yahoo no se puede verificar: no se ejecuta.
    fuentes_apertura = any(k in yfi for k in ("SPY.BA", "SPXL.BA", "GGAL.BA"))
    byma_abierto = abierto_yf
    if not fuentes_apertura and en_horario(t):
        ctx["incidente"]("apertura_no_verificable", "alto", "Sin barras de Yahoo .BA no se puede verificar que BYMA "
                         "opere hoy; no se ejecuta")
    # A4: si un CEDEAR no tiene punto medio, se valúa con el último precio medio registrado en carteras (y no se opera)
    previas = _rows("carteras")
    for sym in motor.SIMBOLOS:
        p = libro.get(sym)
        if p is not None and p.medio > 0 and not math.isnan(p.medio):
            continue
        resp = float("nan")
        for r in reversed(previas):
            v = _num(r.get(f"px_{sym}_medio"))
            if v > 0:
                resp = v
                break
        libro[sym] = motor.Punta(p.bid if p else 0.0, p.ask if p else 0.0, p.q_bid if p else 0.0,
                                 p.q_ask if p else 0.0, resp)
        ctx["incidente"]("precio_de_respaldo", "medio", f"{sym} sin cotización válida; se valúa con el último medio "
                         f"registrado ({resp}) y no se opera")
    # guardia de cambio de ratio no cargado: prima absurda contra el valor teórico
    bloqueo = False
    for r in rows:
        if r["fuente"] == "data912" and r["simbolo"] in motor.SIMBOLOS:
            pr = _num(r["prima_vs_teorico"])
            if not math.isnan(pr) and abs(pr) > EV.UMBRAL_PRIMA_RATIO:
                bloqueo = True
                ctx["incidente"]("posible_cambio_ratio", "critico", f"{r['simbolo']}: prima {pr:+.1%} contra el valor "
                                 "teórico. Si BYMA cambió el ratio, cargarlo en alpha/paper/eventos_cedear.csv. No se "
                                 "ejecuta ni se valúa hasta resolverlo")
    return {"libro": libro, "fx": fx, "fx_fuente": fx_src, "byma_abierto": byma_abierto, "nyse_abierto": abierto_nyse,
            "bloqueo": bloqueo}


def paso_macro(ctx: dict) -> pd.Series:
    """Agrega observaciones nuevas o revisadas de desempleo (BLS LNS14000000). Devuelve la serie vigente."""
    prev = _rows("macro")
    vigente = {}
    for r in prev:
        vigente[r["periodo"]] = (_num(r["valor"]), r["hora_consulta"], r["tipo"])
    try:
        s = fetch_bls()
        ctx["fuentes_ok"].append("bls")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "alto", f"BLS: {e}")
        s = pd.Series(dtype=float)
    rows = []
    for per, v in s.items():
        old = vigente.get(per)
        if old is None:
            tipo = "carga_inicial" if not prev else "nueva_publicacion"
        elif abs(old[0] - float(v)) > 1e-9:
            tipo = "revision"
        else:
            continue
        rows.append({"run_id": ctx["run_id"], "hora_consulta": ctx["stamp"], "fuente": "BLS API v2",
                     "serie": "LNS14000000", "periodo": per, "valor": float(v), "tipo": tipo,
                     "valor_anterior": old[0] if old else float("nan")})
        vigente[per] = (float(v), ctx["stamp"], tipo)
        if tipo == "revision":
            ctx["incidente"]("revision_macro", "bajo", f"BLS revisó {per}: {old[0]} -> {v}")
    ctx["n"]["macro"] = ledger.append(path("macro"), rows)
    ser = pd.Series({pd.Timestamp(p + "-01") + pd.offsets.MonthEnd(0): v[0] for p, v in vigente.items()}).sort_index()
    ctx["macro_vista"] = {p: v[1] for p, v in vigente.items()}
    return ser


def calcular_senal(lvl_m: pd.Series, unrate: pd.Series, M: pd.Timestamp):
    """Exactamente la regla congelada. lvl_m: nivel SPY ajustado a fin de mes hasta M. unrate: desempleo publicado
    por mes calendario (índice fin de mes). Devuelve (fila de señales, exposiciones, u_known)."""
    u_known = unrate.loc[: M - pd.offsets.MonthEnd(1)]          # spec: dato del mes t−1
    un = u_known.copy()
    un.index = un.index + pd.offsets.MonthEnd(1)                 # valor conocido a fin de cada mes
    S = spec.signals(lvl_m, un.reindex(lvl_m.index))
    E = spec.exposures(S)
    return S, E, u_known


def paso_senal(ctx: dict, adj: pd.DataFrame, cl: pd.DataFrame, unrate: pd.Series):
    t = ctx["t"]
    spy = adj["SPY"].dropna()
    me = spy.resample("ME").last()
    me = me[me.index < pd.Timestamp(t.date()).replace(day=1)]
    if not len(me):
        return
    M = me.index[-1]
    if M < pd.Timestamp(INICIO) or M > pd.Timestamp(FIN):
        return
    hechas = {r["fin_de_mes"] for r in _rows("senales")}
    if M.date().isoformat() in hechas:
        return
    ult_dato = spy.index[spy.index <= M].max()
    if ult_dato < M - pd.Timedelta(days=4):  # el cierre de fin de mes todavía no está en la fuente: reintentar
        ctx["incidente"]("datos_desactualizados", "alto", f"El último cierre diario de SPY es {ult_dato.date()}; "
                         f"no alcanza para la señal de {M.date()}. Se reintenta en la próxima corrida")
        return
    lvl = me.loc[:M]
    S, E, u_known = calcular_senal(lvl, unrate, M)
    if not len(E) or E.index[-1] != M:
        ctx["incidente"]("senal_invalida", "critico", f"La señal de {M.date()} no es válida (datos insuficientes)")
        return
    s_last, e_last = S.iloc[-1], E.iloc[-1]
    # insumos congelados: permiten re-derivar la señal aunque Yahoo reescriba el ajuste por dividendos
    ins = {"fin_de_mes": M.date().isoformat(), "run_id": ctx["run_id"], "hora_registro": ctx["stamp"],
           "spec_sha256": ctx["spec_sha"], "git_sha": ctx["git_sha"],
           "nivel_SPY_adj_mensual": {d.date().isoformat(): float(v) for d, v in lvl.items()},
           "desempleo_publicado": {d.strftime("%Y-%m"): float(v) for d, v in unrate.items()},
           "desempleo_primera_vista": ctx.get("macro_vista", {}),
           "fuentes": {"nivel": "Yahoo Finance SPY Adj Close (diario -> último del mes)", "desempleo": "BLS LNS14000000"}}
    os.makedirs(insumos_dir(), exist_ok=True)
    fn = os.path.join(insumos_dir(), f"senal_{M.date().isoformat()}.json")
    blob = json.dumps(ins, sort_keys=True, ensure_ascii=False, indent=1).encode("utf-8")
    if os.path.exists(fn):
        ctx["incidente"]("insumo_existente", "critico", f"{fn} ya existe y no se sobrescribe; señal no registrada")
        return
    open(fn, "wb").write(blob)
    h = hashlib.sha256(blob).hexdigest()

    def ref(df, col):
        x = df[col].loc[:M].dropna()
        return float(x.iloc[-1]) if len(x) else float("nan")

    per_t1 = u_known.index[-1].strftime("%Y-%m")
    rows = []
    for nombre, e in e_last.items():
        k = motor.ID_POR_NOMBRE[nombre]
        w = motor.instruments(float(e))
        rows.append({"run_id": ctx["run_id"], "hora_registro": ctx["stamp"], "fin_de_mes": M.date().isoformat(),
                     "estrategia_id": k, "estrategia": nombre, "spec_sha256": ctx["spec_sha"], "git_sha": ctx["git_sha"],
                     "insumos_archivo": os.path.basename(fn), "insumos_sha256": h,
                     "nivel_SPY_adj": float(lvl.iloc[-1]), "sma10": float(lvl.iloc[-10:].mean()),
                     "maximo_historico": float(lvl.max()), "caida_desde_maximo": float(lvl.iloc[-1] / lvl.max() - 1),
                     "desempleo_t_1": float(u_known.iloc[-1]), "desempleo_mes": per_t1,
                     "desempleo_primera_vista": ctx.get("macro_vista", {}).get(per_t1, ""),
                     "desempleo_media12": float(u_known.iloc[-12:].mean()),
                     "tendencia_ok": bool(s_last["tendencia_ok"]), "empleo_ok": bool(s_last["empleo_ok"]),
                     "peligro": bool(s_last["peligro"]), "caida": bool(s_last["caida"]),
                     "gatillo_panico": bool(s_last["gatillo_panico"]), "panico": bool(s_last["panico"]),
                     "exposicion": float(e), "peso_SPY": w["SPY"], "peso_SPXL": w["SPXL"], "peso_liquidez": w["liquidez"],
                     "ref_SPY_usd": ref(cl, "SPY"), "ref_SPXL_usd": ref(cl, "SPXL"),
                     "ref_SPY_ars": ref(cl, "SPY.BA"), "ref_SPXL_ars": ref(cl, "SPXL.BA")})
    ctx["n"]["senales"] = ledger.append(path("senales"), rows)
    if M.date().isoformat() == INICIO and ctx["t"].date() > (M + pd.offsets.BDay(1)).date():
        ctx["incidente"]("inicio_tardio", "bajo", f"La señal de {INICIO} se registra el {ctx['t'].date()} porque el "
                         "sistema se activó después del día hábil t+1; su ejecución será en la primera rueda disponible")


def paso_ejecucion(ctx: dict, mk: dict):
    t = ctx["t"]
    hoy = t.date().isoformat()
    sen = _rows("senales")
    if not sen:
        return
    ult = max(r["fin_de_mes"] for r in sen)
    expos = {r["estrategia_id"]: _num(r["exposicion"]) for r in sen if r["fin_de_mes"] == ult}
    refs = {r["fin_de_mes"]: {"SPY": _num(r["ref_SPY_ars"]), "SPXL": _num(r["ref_SPXL_ars"])} for r in sen}
    ejec = _rows("ejecuciones")
    libro, fx = mk["libro"], mk["fx"]
    if set(libro) != set(motor.SIMBOLOS) or not (fx > 0):
        ctx["incidente"]("sin_datos_para_ejecutar", "alto", "Faltan puntas de SPY/SPXL o el CCL; no se ejecuta")
        return
    for s in motor.SIMBOLOS:
        if not libro[s].valida:
            ctx["incidente"]("libro_invalido", "medio", f"{s}: bid {libro[s].bid} ask {libro[s].ask}")
    estados = motor.estado_desde_ejecuciones(ejec)
    nuevas = []
    for k in motor.IDS:
        c = motor.CARTERA[k]
        obj = "inicial" if c["tipo"] == "bh" else ult
        mias = [r for r in ejec if r["cartera"] == k and r["lado"] not in EV.LADOS_EVENTO]
        if any(r["senal"] == obj and r["objetivo_completo"] == "True" for r in mias):
            continue
        if any(r["fecha"] == hoy for r in mias):  # un intento por cartera y día (evita duplicados)
            continue
        intento = len({r["run_id"] for r in mias if r["senal"] == obj}) + 1
        comun = {"run_id": ctx["run_id"], "hora": ctx["stamp"], "fecha": hoy, "cartera": k, "senal": obj,
                 "intento": intento}
        est = estados[k]
        if not any(r["lado"] == "aporte" for r in mias):
            cap = motor.CAPITAL_INICIAL_ARS / fx
            nuevas.append({**comun, "exposicion_objetivo": float("nan"), "peso_obj_SPY": float("nan"),
                           "peso_obj_SPXL": float("nan"), "objetivo_completo": False, **_fila_aporte(cap, fx)})
            est.cash_usd += cap
        e_obj = motor.exposicion_objetivo(k, expos)
        w = motor.instruments(e_obj)
        new, filas, completo = motor.rebalancear(est, w, libro, fx, refs.get(ult) if obj != "inicial" else refs.get(ult))
        for f in filas:
            nuevas.append({**comun, "exposicion_objetivo": e_obj, "peso_obj_SPY": w["SPY"], "peso_obj_SPXL": w["SPXL"],
                           "objetivo_completo": completo, **f})
            if f["motivo_pendiente"] == "libro_invalido" and not f["cant_deseada"]:
                ctx["incidente"]("ejecucion_incompleta", "medio",
                                 f"{k} {f['simbolo']}: sin cotización válida no se puede calcular cuántos CEDEARs "
                                 f"comprar (peso objetivo {w[f['simbolo']]:.4f}); queda pendiente para la próxima corrida")
            elif f["motivo_pendiente"] in ("cantidad_insuficiente_en_punta", "libro_invalido"):
                ctx["incidente"]("ejecucion_incompleta", "medio",
                                 f"{k} {f['simbolo']} {f['lado']}: ejecutado {f['cant_ejecutada']} de {f['cant_deseada']} "
                                 f"({f['motivo_pendiente']}); el resto queda pendiente")
    ctx["n"]["ejecuciones"] = ledger.append(path("ejecuciones"), nuevas)
    dem = {}
    for r in nuevas:
        if r["lado"] in ("compra", "venta"):
            dem[(r["simbolo"], r["lado"])] = dem.get((r["simbolo"], r["lado"]), 0) + r["cant_deseada"]
    for (s, lado), q in dem.items():
        top = libro[s].q_ask if lado == "compra" else libro[s].q_bid
        if q > top:
            ctx["incidente"]("demanda_conjunta_supera_punta", "bajo",
                             f"{s} {lado}: las carteras juntas piden {q} y la punta ofrece {top:g} (cada cartera se "
                             "evalúa sola; dato informativo)")


def _fila_aporte(cap_usd: float, fx: float) -> dict:
    vacio = {k: float("nan") for k in ("bid", "ask", "q_bid", "q_ask", "medio", "spread_pct", "precio_ejecutable",
                                        "q_punta", "precio_referencia_ars")}
    ceros = {k: 0.0 for k in ("monto_ars", "comision_ars", "derechos_ars", "iva_ars", "impuestos_ars",
                              "costo_spread_ars", "slippage_ars", "costo_total_ars", "costo_modelo_ars",
                              "shortfall_vs_ref_ars")}
    return {"simbolo": "USD", "lado": "aporte", "cant_deseada": 0, "cant_ejecutada": 0, "cant_pendiente": 0,
            "motivo_pendiente": "", **vacio, **ceros, "fx_ccl": fx, "cash_usd_delta": cap_usd,
            "qty_post": float("nan"), "cash_usd_post": cap_usd}


def _fila_evento(comun: dict, lado: str, sym: str, cash_usd: float, qty: int, detalle: str, fx: float) -> dict:
    f = _fila_aporte(0.0, fx)
    f.update({**comun, "exposicion_objetivo": float("nan"), "peso_obj_SPY": float("nan"), "peso_obj_SPXL": float("nan"),
              "objetivo_completo": "", "simbolo": sym, "lado": lado, "cant_ejecutada": qty, "cash_usd_delta": cash_usd,
              "cash_usd_post": float("nan"), "motivo_pendiente": detalle})
    return f


def paso_registro_eventos(ctx: dict):
    """A1: registra eventos corporativos (Yahoo + carga manual de ratios). Va ANTES de leer el mercado, para que la
    prima contra el valor teórico ya use un cambio de ratio cargado hoy."""
    prev = _rows("eventos")
    vig = EV.vigentes(prev)
    nuevos = []
    fuente = []
    try:
        fuente += [{**e, "fuente": "yfinance"} for e in fetch_eventos_yf()]
        ctx["fuentes_ok"].append("yfinance_eventos")
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "medio", f"eventos corporativos (Yahoo): {e}")
    for m in EV.leer_manual():
        fuente.append({"tipo": "ratio_cedear", "simbolo": m["simbolo"], "fecha_ex": m["fecha_efectiva"],
                       "valor": float(m["ratio_nuevo"]), "fuente": f"manual: {m.get('fuente', '')}",
                       "detalle": f"ratio anterior {m['ratio_anterior']}"})
    for e in fuente:
        key = (e["tipo"], e["simbolo"], e["fecha_ex"])
        old = vig.get(key)
        if old is not None and abs(_num(old["valor"]) - e["valor"]) < 1e-12:
            continue
        det = e.get("detalle", "") + (f" (revisión de {old['valor']})" if old is not None else "")
        row = {"run_id": ctx["run_id"], "hora_consulta": ctx["stamp"], "fuente": e["fuente"], "tipo": e["tipo"],
               "simbolo": e["simbolo"], "fecha_ex": e["fecha_ex"], "valor": e["valor"], "detalle": det.strip()}
        nuevos.append(row)
        vig[key] = {k: str(v) for k, v in row.items()}
        if e["tipo"] == "split_subyacente":
            ctx["incidente"]("split_subyacente", "alto", f"{e['simbolo']} desdobla {e['valor']} el {e['fecha_ex']}: "
                             "verificar si BYMA cambia el ratio del CEDEAR y cargarlo en eventos_cedear.csv")
    ctx["n"]["eventos"] = ledger.append(path("eventos"), nuevos)


def paso_eventos(ctx: dict, mk: dict, rueda: bool):
    """A1/A2: registra la tasa de T-bills; en rueda, aplica ratios, dividendos e intereses."""
    vig = EV.vigentes(_rows("eventos"))
    # tasa de T-bills en macro.csv (una fila por fecha nueva)
    try:
        f_irx, irx = fetch_irx()
        ctx["fuentes_ok"].append("yfinance_irx")
        ya = {(r["serie"], r["periodo"]) for r in _rows("macro")}
        if ("^IRX", f_irx) not in ya:
            ledger.append(path("macro"), [{"run_id": ctx["run_id"], "hora_consulta": ctx["stamp"],
                                           "fuente": "Yahoo Finance", "serie": "^IRX", "periodo": f_irx, "valor": irx,
                                           "tipo": "nueva_publicacion", "valor_anterior": float("nan")}])
    except Exception as e:  # noqa: BLE001
        ctx["incidente"]("fuente_caida", "medio", f"^IRX (Yahoo): {e}")
    if not rueda:
        return
    irx_rows = sorted((r for r in _rows("macro") if r["serie"] == "^IRX"), key=lambda r: r["periodo"])
    irx_pct = _num(irx_rows[-1]["valor"]) if irx_rows else float("nan")
    if not irx_rows:
        ctx["incidente"]("sin_tasa_liquidez", "medio", "Sin ^IRX registrado: no se devenga interés de la liquidez")
    hoy = ctx["t"].date().isoformat()
    fx, libro = mk["fx"], mk["libro"]
    ejec = _rows("ejecuciones")
    estados = motor.estado_desde_ejecuciones(ejec)
    filas = []
    for k in motor.IDS:
        mias = [r for r in ejec if r["cartera"] == k]
        aportes = [r for r in mias if r["lado"] == "aporte"]
        if not aportes:
            continue
        hechos = {r["senal"] for r in mias if r["lado"] in EV.LADOS_EVENTO}
        comun = {"run_id": ctx["run_id"], "hora": ctx["stamp"], "fecha": hoy, "cartera": k, "intento": 0}
        est = estados[k]
        # interés de la liquidez desde el último devengamiento (o el aporte), sobre el efectivo que hubo en el
        # período: va antes que los cobros del día
        ult = max([r["fecha"] for r in mias if r["lado"] == "interes"] + [aportes[0]["fecha"]])
        dias = (pd.Timestamp(hoy) - pd.Timestamp(ult)).days
        i_usd = EV.interes(est.cash_usd, irx_pct, dias)
        if dias > 0 and est.cash_usd > 0 and not math.isnan(irx_pct):
            filas.append(_fila_evento({**comun, "senal": f"interes:{hoy}"}, "interes", "USD", i_usd, 0,
                                      f"USD {est.cash_usd:.6f} × max(IRX {irx_pct:g}% − 1 pp, 0) × {dias}/365", fx))
            est.cash_usd += i_usd
        # cambios de ratio del CEDEAR
        for (tipo, sym, f), e in sorted(vig.items(), key=lambda x: x[0][2]):
            clave = f"ratio:{sym}:{f}"
            if tipo != "ratio_cedear" or f > hoy or clave in hechos:
                continue
            ant = EV.ratio_vigente(sym, (pd.Timestamp(f) - pd.Timedelta(days=1)).date().isoformat(),
                                   [x for x in vig.values() if x["fecha_ex"] < f])
            nuevo_q = est.qty[sym] * _num(e["valor"]) / ant
            q_int = int(math.floor(nuevo_q + 1e-9))
            frac_usd = (nuevo_q - q_int) * libro[sym].medio / fx if est.qty[sym] else 0.0
            filas.append(_fila_evento({**comun, "senal": clave}, "ajuste_ratio", sym, frac_usd, q_int - est.qty[sym],
                                      f"ratio {ant:g} -> {_num(e['valor']):g}", fx))
            est.qty[sym] = q_int
            est.cash_usd += frac_usd
        # dividendos
        for (tipo, sym, f), e in sorted(vig.items(), key=lambda x: x[0][2]):
            clave = f"div:{sym}:{f}"
            if tipo != "dividendo" or f > hoy or clave in hechos:
                continue
            q = EV.cantidad_al(ejec, k, sym, f)
            if q <= 0:
                continue
            r_ = EV.ratio_vigente(sym, f, list(vig.values()))
            usd = q / r_ * _num(e["valor"]) * (1 - EV.RETENCION_DIV)
            filas.append(_fila_evento({**comun, "senal": clave}, "dividendo", sym, usd, 0,
                                      f"{q} CEDEARs / {r_:g} × USD {_num(e['valor']):g} × (1 − {EV.RETENCION_DIV:g})", fx))
            est.cash_usd += usd
    ctx["n"]["ejecuciones_eventos"] = ledger.append(path("ejecuciones"), filas)


def paso_carteras(ctx: dict, mk: dict):
    hoy = ctx["t"].date().isoformat()
    ejec = _rows("ejecuciones")
    hechas = {(r["fecha"], r["cartera"]) for r in _rows("carteras")}
    estados = motor.estado_desde_ejecuciones(ejec)
    libro, fx = mk["libro"], mk["fx"]
    if set(libro) != set(motor.SIMBOLOS) or not (fx > 0):
        return
    rows = []
    for k in motor.IDS:
        mias = [r for r in ejec if r["cartera"] == k]
        aportes = [r for r in mias if r["lado"] == "aporte"]
        if not aportes or (hoy, k) in hechas:
            continue
        v = motor.valuar(estados[k], libro, fx)
        if math.isnan(v["valor_ars"]):
            ctx["incidente"]("valuacion_imposible", "alto", f"{k}: sin precio para valuar; no se registra la foto")
            continue
        ops = [r for r in mias if r["lado"] in ("compra", "venta")]
        cap_usd = sum(_num(r["cash_usd_delta"]) for r in aportes)
        ult = [r for r in mias if r["lado"] not in EV.LADOS_EVENTO][-1]
        rows.append({"run_id": ctx["run_id"], "fecha": hoy, "hora": ctx["stamp"], "cartera": k,
                     "nombre": motor.CARTERA[k]["nombre"], "qty_SPY": estados[k].qty["SPY"],
                     "qty_SPXL": estados[k].qty["SPXL"], "cash_usd": estados[k].cash_usd,
                     "px_SPY_medio": libro["SPY"].medio, "px_SPXL_medio": libro["SPXL"].medio, "fx_ccl": fx,
                     "fx_fuente": mk["fx_fuente"], "valor_ars": v["valor_ars"], "valor_usd": v["valor_usd"],
                     "capital_inicial_usd": cap_usd, "capital_inicial_ars": motor.CAPITAL_INICIAL_ARS,
                     "peso_SPY": v["pesos"]["SPY"], "peso_SPXL": v["pesos"]["SPXL"], "peso_liquidez": v["pesos"]["liquidez"],
                     "exposicion_efectiva": v["exposicion_efectiva"],
                     "exposicion_objetivo": _num(ult.get("exposicion_objetivo")),
                     "costos_acum_ars": sum(_num(r["costo_total_ars"], 0) for r in ops),
                     "costos_modelo_acum_ars": sum(_num(r["costo_modelo_ars"], 0) for r in ops),
                     "operado_acum_ars": sum(_num(r["monto_ars"], 0) for r in ops),
                     "n_operaciones": sum(1 for r in ops if int(float(r["cant_ejecutada"] or 0)) > 0),
                     "orden_pendiente": ult.get("objetivo_completo") != "True" and ult.get("lado") != "aporte"})
    ctx["n"]["carteras"] = ledger.append(path("carteras"), rows)


def paso_huecos(ctx: dict, previas: list[dict]):
    """Detecta días hábiles sin corrida desde la última registrada."""
    if not previas:
        return
    fechas = {r["hora_inicio"][:10] for r in previas}
    ult = max(fechas)
    d = pd.Timestamp(ult) + pd.Timedelta(days=1)
    hoy = pd.Timestamp(ctx["t"].date())
    while d < hoy:
        if d.weekday() < 5 and d.date().isoformat() not in fechas:
            ctx["incidente"]("corrida_faltante", "alto", f"No hubo corrida el {d.date()} (día hábil)")
        d += pd.Timedelta(days=1)


def main(now: pd.Timestamp | None = None) -> int:
    t = now if now is not None else now_ar()
    stamp = t.isoformat(timespec="seconds")
    run_id = t.strftime("%Y%m%dT%H%M%S") + "-" + os.environ.get("GITHUB_RUN_ID", "local")
    os.makedirs(DATOS, exist_ok=True)
    incid = []

    def incidente(tipo, severidad, detalle):
        incid.append({"run_id": run_id, "hora": stamp, "tipo": tipo, "severidad": severidad, "detalle": detalle})
        print(f"[{severidad}] {tipo}: {detalle}")

    spec_sha = sha256_file(SPEC_FILE)
    ctx = {"t": t, "stamp": stamp, "run_id": run_id, "spec_sha": spec_sha, "git_sha": os.environ.get("GITHUB_SHA", "local"),
           "fuentes_ok": [], "incidente": incidente, "n": {}}
    previas = _rows("corridas")
    if any(r["run_id"] == run_id for r in previas):
        print("corrida duplicada, nada que hacer")
        return 0
    estado, mk = "ok", {}
    try:
        spec_ok = spec_sha == spec_esperado()
        if not spec_ok:
            incidente("spec_modificada", "critico", f"sha256 de fase2_spec.py = {spec_sha}; esperado {spec_esperado()}. "
                      "No se calculan señales ni ejecuciones.")
        paso_huecos(ctx, previas)
        if not any(r["tipo"] == "correccion_operativa" and r["detalle"] == VERSION_MOTOR for r in _rows("incidentes")):
            incidente("correccion_operativa", "bajo", VERSION_MOTOR)
        paso_registro_eventos(ctx)
        mk = paso_mercado(ctx)
        unrate = paso_macro(ctx)
        adj = cl = None
        try:
            adj, cl = fetch_daily()
            ctx["fuentes_ok"].append("yfinance_diario")
        except Exception as e:  # noqa: BLE001
            incidente("fuente_caida", "alto", f"yfinance diario: {e}")
        if spec_ok and adj is not None and len(unrate):
            paso_senal(ctx, adj, cl, unrate)
        rueda = en_horario(t) and mk.get("byma_abierto", False) and not mk.get("bloqueo", False)
        if spec_ok:
            paso_eventos(ctx, mk, rueda)
        if dia_habil(t) and not en_horario(t):
            incidente("corrida_fuera_de_rueda", "medio", f"Corrida a las {t.time()} fuera de 11:00-17:00; no se ejecuta")
        elif en_horario(t) and not mk.get("byma_abierto", False):
            incidente("mercado_cerrado", "bajo", "BYMA sin operaciones hoy (feriado o sin datos); no se ejecuta")
        if spec_ok and rueda:
            paso_ejecucion(ctx, mk)
        if rueda:
            paso_carteras(ctx, mk)
    except Exception:  # noqa: BLE001
        estado = "error"
        incidente("excepcion", "critico", traceback.format_exc()[-1500:])
    if estado == "ok" and any(i["severidad"] in ("alto", "critico") for i in incid):
        estado = "parcial"
    ledger.append(path("incidentes"), incid)
    ledger.append(path("corridas"), [{
        "run_id": run_id, "hora_inicio": stamp, "hora_fin": now_ar().isoformat(timespec="seconds") if now is None else stamp,
        "evento": os.environ.get("GITHUB_EVENT_NAME", "local"), "git_sha": ctx["git_sha"], "spec_sha256": spec_sha,
        "spec_ok": spec_sha == spec_esperado(), "dia_habil": dia_habil(t), "en_horario": en_horario(t),
        "byma_abierto": mk.get("byma_abierto", ""), "nyse_abierto": mk.get("nyse_abierto", ""),
        "fx_ccl": mk.get("fx", float("nan")), "fx_fuente": mk.get("fx_fuente", ""),
        "fuentes_ok": ";".join(ctx["fuentes_ok"]),
        **{f"filas_{k}": ctx["n"].get(k, 0) for k in ("mercado", "macro", "senales", "ejecuciones", "carteras")},
        "incidentes": len(incid), "estado": estado}])
    print("corrida", run_id, estado, ctx["n"])
    return 1 if estado == "error" or any(i["severidad"] == "critico" for i in incid) else 0


if __name__ == "__main__":
    sys.exit(main())
