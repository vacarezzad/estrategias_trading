"""Auditoría reproducible del paper trading: reconstruye cada resultado desde los registros originales.

Verifica:
  1. cadenas de hash de los 7 registros (nada fue modificado, borrado ni reordenado);
  2. la especificación vigente coincide con la congelada y cada señal declara ese hash;
  3. cada señal se re-deriva desde sus insumos congelados con la regla de fase2_spec y da lo mismo;
  4. cada ejecución usa la punta registrada en mercado.csv en esa misma corrida, respeta la cantidad de la punta,
     ocurre en rueda y después de registrada la señal, y sus costos se recalculan exactamente;
  5. cada foto diaria de cartera coincide con el estado reconstruido desde las ejecuciones y su valuación con los
     precios de mercado de esa corrida;
  6. no hay claves duplicadas; lista días hábiles sin corrida.

Escribe alpha/paper/salida/auditoria.md y auditoria.json. Sale con código 1 si algún control falla.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from collections import Counter

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from alpha import costs  # noqa: E402
from alpha.paper import ledger, motor  # noqa: E402
from alpha.paper import registro as R  # noqa: E402

SALIDA = os.environ.get("ALPHA_PAPER_SALIDA") or os.path.join(HERE, "salida")
TOL = 1e-6


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def _close(a, b, rel=1e-9, abs_=1e-6):
    a, b = _f(a), _f(b)
    if math.isnan(a) and math.isnan(b):
        return True
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def auditar(datos: str | None = None) -> dict:
    if datos:
        R.DATOS = datos
    res = {"controles": [], "resumen": {}}

    def control(nombre, ok, n, detalle=""):
        res["controles"].append({"control": nombre, "ok": bool(ok), "n": n, "detalle": detalle})

    rows = {k: ledger.read(R.path(k)) for k in R.ARCHIVOS}
    # 1. cadenas de hash
    for k in R.ARCHIVOS:
        ok, n, msg = ledger.verify(R.path(k))
        control(f"cadena de hash: {k}.csv", ok, n, msg)
    # 2. especificación
    sha_now = R.sha256_file(R.SPEC_FILE)
    esperado = R.spec_esperado()
    control("fase2_spec.py sin cambios (sha256 = SPEC_SHA256)", sha_now == esperado, 1, sha_now)
    bad = [r for r in rows["senales"] if r["spec_sha256"] != esperado]
    control("cada señal se calculó con la spec congelada", not bad, len(rows["senales"]), f"{len(bad)} distintas")
    # 3. re-derivación de señales
    errs, n = [], 0
    for fin in sorted({r["fin_de_mes"] for r in rows["senales"]}):
        sen = {r["estrategia_id"]: r for r in rows["senales"] if r["fin_de_mes"] == fin}
        any_r = next(iter(sen.values()))
        fn = os.path.join(R.insumos_dir(), any_r["insumos_archivo"])
        if not os.path.exists(fn):
            errs.append(f"{fin}: falta {fn}")
            continue
        blob = open(fn, "rb").read()
        if hashlib.sha256(blob).hexdigest() != any_r["insumos_sha256"]:
            errs.append(f"{fin}: insumos alterados")
            continue
        ins = json.loads(blob)
        lvl = pd.Series({pd.Timestamp(k): v for k, v in ins["nivel_SPY_adj_mensual"].items()}).sort_index()
        un = pd.Series({pd.Timestamp(k + "-01") + pd.offsets.MonthEnd(0): v
                        for k, v in ins["desempleo_publicado"].items()}).sort_index()
        M = pd.Timestamp(fin)
        S, E, uk = R.calcular_senal(lvl, un, M)
        for k, r in sen.items():
            n += 1
            e = float(E.iloc[-1][motor.CARTERA[k]["nombre"]])
            flags = {c: str(bool(S.iloc[-1][c])) for c in ("tendencia_ok", "empleo_ok", "peligro", "caida", "panico")}
            if not _close(e, r["exposicion"]) or any(flags[c] != r[c] for c in flags):
                errs.append(f"{fin} {k}: re-derivada {e} {flags} vs registrada {r['exposicion']}")
            w = motor.instruments(e)
            if not all(_close(w[s], r[f"peso_{s}"]) for s in ("SPY", "SPXL", "liquidez")):
                errs.append(f"{fin} {k}: pesos no siguen la regla de implementación")
    control("señales re-derivadas desde insumos congelados", not errs, n, "; ".join(errs[:5]))
    # 4. ejecuciones
    merc = {}
    for r in rows["mercado"]:
        if r["fuente"] == "data912" and r["simbolo"] in motor.SIMBOLOS:
            merc[(r["run_id"], r["simbolo"])] = r
    corr = {r["run_id"]: r for r in rows["corridas"]}
    sen_hora = {}
    for r in rows["senales"]:
        sen_hora[r["fin_de_mes"]] = min(sen_hora.get(r["fin_de_mes"], r["hora_registro"]), r["hora_registro"])
    errs, n, fee = [], 0, motor.tasa_fees()
    for r in rows["ejecuciones"]:
        if r["lado"] not in ("compra", "venta"):
            continue
        n += 1
        q, px = int(float(r["cant_ejecutada"])), _f(r["precio_ejecutable"])
        m = merc.get((r["run_id"], r["simbolo"]))
        tag = f"{r['run_id']} {r['cartera']} {r['simbolo']}"
        if m is None:
            errs.append(f"{tag}: sin foto de mercado en esa corrida")
            continue
        punta = _f(m["ask"]) if r["lado"] == "compra" else _f(m["bid"])
        qp = _f(m["q_ask"]) if r["lado"] == "compra" else _f(m["q_bid"])
        if q > 0 and not _close(px, punta):
            errs.append(f"{tag}: precio {px} != punta registrada {punta}")
        if q > qp + TOL:
            errs.append(f"{tag}: ejecutó {q} > cantidad en punta {qp}")
        monto = q * px if q > 0 else 0.0
        mid = (_f(m["bid"]) + _f(m["ask"])) / 2
        esperado_c = {"monto_ars": monto, "comision_ars": monto * motor.TASA_COMISION,
                      "derechos_ars": monto * motor.TASA_DERECHOS,
                      "iva_ars": monto * (motor.TASA_COMISION + motor.TASA_DERECHOS) * (motor.IVA - 1),
                      "costo_spread_ars": abs(px - mid) * q if q > 0 else 0.0,
                      "costo_modelo_ars": costs.per_side(motor.KIND[r["simbolo"]]) * monto}
        esperado_c["costo_total_ars"] = monto * fee + esperado_c["costo_spread_ars"]
        for k, v in esperado_c.items():
            if not _close(r[k], v, rel=1e-8, abs_=1e-4):
                errs.append(f"{tag}: {k} {r[k]} != {v:.6f}")
        c = corr.get(r["run_id"])
        if c is None or c["en_horario"] != "True" or c["byma_abierto"] != "True":
            errs.append(f"{tag}: ejecutada fuera de rueda")
        if c is not None and not _close(c["fx_ccl"], r["fx_ccl"]):
            errs.append(f"{tag}: fx {r['fx_ccl']} != fx de la corrida {c['fx_ccl']}")
        if r["senal"] != "inicial" and pd.Timestamp(r["hora"]) < pd.Timestamp(sen_hora.get(r["senal"], "2100-01-01T00:00:00-03:00")):
            errs.append(f"{tag}: ejecutada antes de registrar la señal {r['senal']}")
    control("ejecuciones: punta registrada, cantidad disponible, rueda y costos", not errs, n, "; ".join(errs[:5]))
    # 5. carteras: estado reconstruido y valuación
    errs, n = [], 0
    ejec = rows["ejecuciones"]
    orden_run = [r["run_id"] for r in rows["corridas"]]
    for r in rows["carteras"]:
        n += 1
        upto = orden_run.index(r["run_id"]) if r["run_id"] in orden_run else len(orden_run)
        runs_prev = set(orden_run[: upto + 1])
        st = motor.estado_desde_ejecuciones([e for e in ejec if e["run_id"] in runs_prev])[r["cartera"]]
        if st.qty["SPY"] != int(float(r["qty_SPY"])) or st.qty["SPXL"] != int(float(r["qty_SPXL"])) \
                or not _close(st.cash_usd, r["cash_usd"], abs_=1e-6):
            errs.append(f"{r['fecha']} {r['cartera']}: estado no coincide con ejecuciones")
            continue
        m = {s: merc.get((r["run_id"], s)) for s in motor.SIMBOLOS}
        if any(v is None for v in m.values()):
            errs.append(f"{r['fecha']} {r['cartera']}: sin foto de mercado")
            continue
        libro = {s: motor.Punta(_f(v["bid"]), _f(v["ask"]), _f(v["q_bid"]), _f(v["q_ask"]), _f(v["ultimo"]))
                 for s, v in m.items()}
        val = motor.valuar(st, libro, _f(r["fx_ccl"]))
        if not _close(val["valor_ars"], r["valor_ars"], abs_=1e-4):
            errs.append(f"{r['fecha']} {r['cartera']}: valor {r['valor_ars']} != {val['valor_ars']:.4f}")
    control("carteras: estado y valuación reconstruidos desde ejecuciones y mercado", not errs, n, "; ".join(errs[:5]))
    # 6. duplicados y huecos
    for nombre, k, key in (("senales", "señales", ("fin_de_mes", "estrategia_id")),
                           ("carteras", "fotos diarias", ("fecha", "cartera")),
                           ("ejecuciones", "ejecuciones", ("run_id", "cartera", "simbolo", "lado", "senal")),
                           ("corridas", "corridas", ("run_id",))):
        cnt = Counter(tuple(r[c] for c in key) for r in rows[nombre])
        dup = [x for x, v in cnt.items() if v > 1]
        control(f"sin duplicados en {k}", not dup, len(rows[nombre]), str(dup[:3]) if dup else "")
    falt = [r["detalle"] for r in rows["incidentes"] if r["tipo"] == "corrida_faltante"]
    res["resumen"] = {
        "corridas": len(rows["corridas"]),
        "corridas_por_estado": dict(Counter(r["estado"] for r in rows["corridas"])),
        "dias_habiles_sin_corrida": falt,
        "senales_mensuales": sorted({r["fin_de_mes"] for r in rows["senales"]}),
        "ejecuciones": sum(1 for r in ejec if r["lado"] in ("compra", "venta") and int(float(r["cant_ejecutada"])) > 0),
        "ejecuciones_incompletas": sum(1 for r in ejec if r.get("motivo_pendiente") in
                                       ("cantidad_insuficiente_en_punta", "libro_invalido")),
        "incidentes_por_tipo": dict(Counter(r["tipo"] for r in rows["incidentes"])),
        "primera_corrida": rows["corridas"][0]["hora_inicio"] if rows["corridas"] else "",
        "ultima_corrida": rows["corridas"][-1]["hora_inicio"] if rows["corridas"] else "",
    }
    res["ok"] = all(c["ok"] for c in res["controles"])
    return res


def escribir(res: dict):
    os.makedirs(SALIDA, exist_ok=True)
    json.dump(res, open(os.path.join(SALIDA, "auditoria.json"), "w"), indent=1, ensure_ascii=False)
    L = ["# Auditoría automática del paper trading (fase 3)", "",
         f"Resultado: **{'TODOS LOS CONTROLES OK' if res['ok'] else 'HAY CONTROLES QUE FALLAN'}**  ",
         f"Generado: {pd.Timestamp.now(tz=R.TZ).isoformat(timespec='seconds')} (se regenera en cada corrida; "
         "la fuente de verdad son los CSV de alpha/paper/datos/)", "",
         "| Control | Resultado | Filas | Detalle |", "|---|---|---:|---|"]
    for c in res["controles"]:
        L.append(f"| {c['control']} | {'OK' if c['ok'] else 'FALLA'} | {c['n']} | {c['detalle'] if c['detalle'] != 'ok' else ''} |")
    L += ["", "## Resumen", ""]
    for k, v in res["resumen"].items():
        L.append(f"- **{k}**: {v}")
    open(os.path.join(SALIDA, "auditoria.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    r = auditar()
    escribir(r)
    print(json.dumps({c["control"]: c["ok"] for c in r["controles"]}, ensure_ascii=False, indent=1))
    sys.exit(0 if r["ok"] else 1)
