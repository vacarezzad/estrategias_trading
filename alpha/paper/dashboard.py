"""Tablero del paper trading de fase 3 (derivado: se regenera en cada corrida desde alpha/paper/datos/).

Escribe en alpha/paper/salida/: dashboard.md (GitHub), dashboard.html (autocontenido), metricas.csv y graficos/*.png.
Base de medición: valor de cada cartera en USD al CCL implícito de GGAL (también se informa en pesos).
Las métricas anualizadas (CAGR, volatilidad, Sharpe) se muestran solo con historia mínima, para no extrapolar
pocas semanas; ninguna métrica de este tablero es evidencia estadística antes de la revisión de 24 meses.
"""
from __future__ import annotations

import base64
import html
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from alpha.paper import ledger, motor  # noqa: E402
from alpha.paper import registro as R  # noqa: E402

SALIDA = os.environ.get("ALPHA_PAPER_SALIDA") or os.path.join(HERE, "salida")
MIN_DIAS_CAGR = 90       # días corridos
MIN_OBS_VOL = 20         # observaciones diarias
MIN_OBS_SHARPE = 60
MIN_OBS_BETA = 60        # beta, tracking error y referencias equivalentes (ex post)
MIN_OBS_ALFA_ANUAL = 252 # alfa anualizado: recién con un año de ruedas
# paleta categórica validada (3 series por panel: estrategia, su exposición constante, SPY)
COL = {"estr": "#257de0", "cte": "#f47230", "spy": "#00b894"}
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _df(name):
    rows = ledger.read(R.path(name))
    return pd.DataFrame(rows)


def _num(df, cols):
    for c in cols:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def tasa_liquidez_diaria(fechas: pd.Series, mac: pd.DataFrame | None) -> pd.Series:
    """Rendimiento de la liquidez entre fechas consecutivas: max(IRX − 1 pp, 0) × días / 365, con la última tasa
    ^IRX publicada hasta la fecha anterior (sin mirar adelante). Sin datos de tasa: 0."""
    f = pd.to_datetime(pd.Series(fechas).reset_index(drop=True))
    out = pd.Series(0.0, index=range(len(f)))
    if mac is None or mac.empty or "serie" not in mac:
        return out
    irx = mac[mac.serie == "^IRX"].copy()
    if irx.empty:
        return out
    irx["periodo"] = pd.to_datetime(irx.periodo)
    irx["valor"] = pd.to_numeric(irx.valor, errors="coerce")
    irx = irx.dropna(subset=["valor"]).sort_values("periodo")
    for i in range(1, len(f)):
        prev = irx[irx.periodo <= f[i - 1]]
        if len(prev):
            out[i] = max(prev.valor.iloc[-1] / 100 - 0.01, 0.0) * (f[i] - f[i - 1]).days / 365
    return out


def relativas(g: pd.DataFrame, bh: pd.DataFrame, mac: pd.DataFrame | None) -> dict:
    """A5: beta, tracking error y alfa contra SPY B&H, y dos referencias analíticas EX POST (no carteras operadas):
    beta-equivalente r = β·r_SPY + (1−β)·r_liq y vol-equivalente k = σ_s/σ_SPY, r = k·r_SPY + (1−k)·r_liq."""
    nan = float("nan")
    res = {"n_obs_rel": 0, "beta": nan, "te_anual": nan, "alfa_anual": nan,
           "dif_vs_beta_eq_pp": nan, "dif_vs_vol_eq_pp": nan, "k_vol": nan}
    if bh is None or bh.empty:
        return res
    a = g[["fecha", "valor_usd"]].merge(bh[["fecha", "valor_usd"]], on="fecha", suffixes=("_s", "_b")).sort_values("fecha")
    if len(a) < 2:
        return res
    rs = a.valor_usd_s.pct_change().iloc[1:].reset_index(drop=True)
    rb = a.valor_usd_b.pct_change().iloc[1:].reset_index(drop=True)
    rc = tasa_liquidez_diaria(a.fecha, mac).iloc[1:].reset_index(drop=True)
    n = len(rs)
    res["n_obs_rel"] = n
    if n < MIN_OBS_BETA or rb.var() <= 0:
        return res
    beta = float(((rs - rs.mean()) * (rb - rb.mean())).sum() / ((rb - rb.mean()) ** 2).sum())
    k = float(rs.std() / rb.std())
    r_beta = beta * rb + (1 - beta) * rc
    r_vol = k * rb + (1 - k) * rc
    acum = lambda r: float((1 + r).prod() - 1)  # noqa: E731
    res.update(beta=beta, k_vol=k, te_anual=float((rs - rb).std() * math.sqrt(252)),
               dif_vs_beta_eq_pp=(acum(rs) - acum(r_beta)) * 100,
               dif_vs_vol_eq_pp=(acum(rs) - acum(r_vol)) * 100)
    if n >= MIN_OBS_ALFA_ANUAL:
        res["alfa_anual"] = float((rs - rc - beta * (rb - rc)).mean() * 252)
    return res


def metricas(car: pd.DataFrame, eje: pd.DataFrame, sen: pd.DataFrame, mac: pd.DataFrame | None = None) -> pd.DataFrame:
    out = []
    bh = car[car.cartera == "SPY_BH"]
    ret_final = {}
    for k in motor.IDS:
        g = car[car.cartera == k].sort_values("fecha")
        if g.empty:
            continue
        cap = float(g.capital_inicial_usd.iloc[0])
        v = pd.concat([pd.Series([cap]), g.valor_usd.reset_index(drop=True)])
        ret = float(v.iloc[-1] / cap - 1)
        ret_final[k] = ret
        d0, d1 = pd.Timestamp(g.fecha.iloc[0]), pd.Timestamp(g.fecha.iloc[-1])
        dias = (d1 - d0).days
        dd = v / v.cummax() - 1
        lr = np.log(g.valor_usd).diff().dropna()
        e = eje[(eje.cartera == k) & eje.lado.isin(["compra", "venta"])] if not eje.empty else eje
        e_ok = e[e.cant_ejecutada > 0] if len(e) else e
        incompletas = e[e.motivo_pendiente.isin(["cantidad_insuficiente_en_punta", "libro_invalido"])] if len(e) else e
        tipo = motor.CARTERA[k]["tipo"]
        if tipo == "estrategia" and not sen.empty:
            s = sen[sen.estrategia_id == k].sort_values("fin_de_mes")
            n_sen, n_camb = len(s), int((s.exposicion.diff().fillna(0) != 0).sum())
        else:
            n_sen, n_camb = (len(sen.fin_de_mes.unique()) if tipo == "cte" and not sen.empty else 0), 0
        out.append({
            "cartera": k, "nombre": motor.CARTERA[k]["nombre"], "inicio": g.fecha.iloc[0], "ultimo": g.fecha.iloc[-1],
            "dias_obs": len(g), "capital_inicial_ars": float(g.capital_inicial_ars.iloc[0]), "capital_inicial_usd": cap,
            "capital_actual_usd": float(g.valor_usd.iloc[-1]), "capital_actual_ars": float(g.valor_ars.iloc[-1]),
            "retorno_acum": ret,
            "retorno_acum_ars": float(g.valor_ars.iloc[-1] / g.capital_inicial_ars.iloc[0] - 1),
            "cagr": (1 + ret) ** (365.25 / dias) - 1 if dias >= MIN_DIAS_CAGR else float("nan"),
            "dd_actual": float(dd.iloc[-1]), "dd_max": float(dd.min()),
            "vol_anual": float(lr.std() * math.sqrt(252)) if len(lr) >= MIN_OBS_VOL else float("nan"),
            "sharpe": float(lr.mean() / lr.std() * math.sqrt(252)) if len(lr) >= MIN_OBS_SHARPE and lr.std() > 0 else float("nan"),
            "costos_obs_ars": float(g.costos_acum_ars.iloc[-1]),
            "costos_modelo_ars": float(g.costos_modelo_acum_ars.iloc[-1]),
            "costos_pct_capital": float(g.costos_acum_ars.iloc[-1] / g.capital_inicial_ars.iloc[0]),
            "turnover": float(g.operado_acum_ars.iloc[-1] / g.valor_ars.mean()),
            "expo_media": float(g.exposicion_efectiva.mean()), "expo_max": float(g.exposicion_efectiva.max()),
            "expo_actual": float(g.exposicion_efectiva.iloc[-1]),
            "senales": n_sen, "cambios_exposicion": n_camb,
            "rebalanceos": int(e_ok.fecha.nunique()) if len(e_ok) else 0,
            "operaciones": int(len(e_ok)),
            "incidentes_liquidez": int(len(incompletas)),
            "ejecuciones_incompletas": int(incompletas.fecha.nunique()) if len(incompletas) else 0,
            "orden_pendiente": str(g.orden_pendiente.iloc[-1]) == "True",
            **relativas(g, bh, mac),
        })
    M = pd.DataFrame(out)
    if M.empty:
        return M
    M["dif_vs_spy_pp"] = (M.retorno_acum - ret_final.get("SPY_BH", float("nan"))) * 100
    M["dif_vs_cte_pp"] = [(r.retorno_acum - ret_final.get(f"CTE_{r.cartera}", float("nan"))) * 100
                          if motor.CARTERA[r.cartera]["tipo"] == "estrategia" else float("nan") for r in M.itertuples()]
    return M


def graficos(car: pd.DataFrame) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(os.path.join(SALIDA, "graficos"), exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": BASE,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.spines.top": False, "axes.spines.right": False})
    files = []
    if car.empty:
        return files
    fig, axes = plt.subplots(4, 3, figsize=(13, 12), sharex=True)
    for i, k in enumerate(("A", "B", "B2", "C")):
        series = {"spy": "SPY_BH", "cte": f"CTE_{k}", "estr": k}  # la estrategia se dibuja arriba
        for key, cid in series.items():
            g = car[car.cartera == cid].sort_values("fecha")
            if g.empty:
                continue
            x = pd.to_datetime(g.fecha)
            cap = float(g.capital_inicial_usd.iloc[0])
            idx = 100 * g.valor_usd / cap
            dd = 100 * (g.valor_usd / np.maximum.accumulate(np.r_[cap, g.valor_usd.values])[1:] - 1)
            lab = {"estr": motor.CARTERA[k]["nombre"], "cte": f"Constante {motor.EXPO_CTE[k]}x", "spy": "SPY B&H"}[key]
            mk = "o" if len(g) < 15 else None
            axes[i, 0].plot(x, idx, color=COL[key], lw=2, label=lab, marker=mk, ms=4)
            axes[i, 1].plot(x, dd, color=COL[key], lw=2, label=lab, marker=mk, ms=4)
            if key != "spy":
                axes[i, 2].step(x, g.exposicion_efectiva, where="post", color=COL[key], lw=2, label=lab)
        axes[i, 0].set_ylabel(motor.CARTERA[k]["nombre"], color=INK, fontsize=9)
        axes[i, 2].axhline(1.0, color=BASE, lw=1)
        axes[i, 2].set_ylim(0.3, 2.0)  # misma escala en todas las filas (rango posible 0,5x-1,75x)
        for j in range(3):
            axes[i, j].grid(axis="y", color=GRID, lw=0.6)
        h, lb = axes[i, 0].get_legend_handles_labels()
        axes[i, 0].legend(h[::-1], lb[::-1], frameon=False, fontsize=8, loc="upper left")
    axes[0, 0].set_title("Capital (USD CCL, base 100)", color=INK, loc="left")
    axes[0, 1].set_title("Drawdown (%)", color=INK, loc="left")
    axes[0, 2].set_title("Exposición efectiva (x)", color=INK, loc="left")
    fig.autofmt_xdate()
    fig.tight_layout()
    p = os.path.join(SALIDA, "graficos", "carteras.png")
    fig.savefig(p, dpi=110, facecolor="white")
    plt.close(fig)
    files.append(p)
    return files


def _fmt(v, kind):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/d"
    if kind == "pct":
        return f"{v * 100:,.2f}%"
    if kind == "pp":
        return f"{v:+,.2f} pp"
    if kind == "usd":
        return f"{v:,.0f}"
    if kind == "x":
        return f"{v:.2f}x"
    if kind == "f2":
        return f"{v:.2f}"
    return str(v)


COLS = [("nombre", "Cartera", "s"), ("capital_inicial_usd", "Capital inicial USD", "usd"),
        ("capital_actual_usd", "Capital actual USD", "usd"), ("retorno_acum", "Retorno acum. (USD)", "pct"),
        ("retorno_acum_ars", "Retorno acum. (ARS)", "pct"), ("cagr", "CAGR", "pct"),
        ("dd_actual", "DD actual", "pct"), ("dd_max", "DD máx.", "pct"), ("vol_anual", "Vol. anual", "pct"),
        ("sharpe", "Sharpe", "f2"), ("dif_vs_spy_pp", "Dif. vs SPY", "pp"), ("dif_vs_cte_pp", "Dif. vs constante", "pp"),
        ("beta", "Beta vs SPY", "f2"), ("te_anual", "Tracking error", "pct"), ("alfa_anual", "Alfa anual", "pct"),
        ("dif_vs_beta_eq_pp", "Dif. vs β-equiv. (ex post)", "pp"), ("dif_vs_vol_eq_pp", "Dif. vs vol-equiv. (ex post)", "pp"),
        ("costos_obs_ars", "Costos obs. ARS", "usd"), ("costos_modelo_ars", "Costos modelo ARS", "usd"),
        ("turnover", "Rotación", "x"), ("expo_media", "Expo. media", "x"), ("expo_max", "Expo. máx.", "x"),
        ("senales", "Señales", "s"), ("cambios_exposicion", "Cambios expo.", "s"), ("rebalanceos", "Rebalanceos", "s"),
        ("incidentes_liquidez", "Incid. liquidez", "s"), ("ejecuciones_incompletas", "Ejec. incompletas", "s")]


def construir() -> dict:
    car = _num(_df("carteras"), ["valor_usd", "valor_ars", "capital_inicial_usd", "capital_inicial_ars",
                                 "exposicion_efectiva", "costos_acum_ars", "costos_modelo_acum_ars", "operado_acum_ars"])
    eje = _num(_df("ejecuciones"), ["cant_ejecutada", "cant_deseada", "costo_total_ars", "costo_modelo_ars"])
    sen = _num(_df("senales"), ["exposicion"])
    cor, inc, mer = _df("corridas"), _df("incidentes"), _df("mercado")
    M = metricas(car, eje, sen, _df("macro")) if not car.empty else pd.DataFrame()
    os.makedirs(SALIDA, exist_ok=True)
    if not M.empty:
        M.to_csv(os.path.join(SALIDA, "metricas.csv"), index=False)
    imgs = graficos(car)
    return {"M": M, "car": car, "eje": eje, "sen": sen, "cor": cor, "inc": inc, "mer": mer, "imgs": imgs}


def _tabla_md(df: pd.DataFrame, cols) -> list[str]:
    L = ["| " + " | ".join(c[1] for c in cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        L.append("| " + " | ".join(_fmt(r.get(c[0]), c[2]) for c in cols) + " |")
    return L


def secciones(d: dict) -> dict:
    """Bloques comunes al md y al html."""
    cor, sen, inc, mer, M = d["cor"], d["sen"], d["inc"], d["mer"], d["M"]
    info = {}
    info["estado"] = (f"Corridas registradas: {len(cor)}; última: {cor.hora_inicio.iloc[-1]} ({cor.estado.iloc[-1]})"
                      if len(cor) else "Sin corridas todavía.")
    if M.empty:
        info["aviso"] = ("Todavía no hay ejecuciones: las carteras arrancan en la primera corrida con BYMA en rueda "
                         "posterior a la primera señal. Las métricas aparecen desde ese día.")
    else:
        info["aviso"] = (f"Datos prospectivos desde {M.inicio.min()} ({int(M.dias_obs.max())} ruedas). CAGR se muestra "
                         f"desde {MIN_DIAS_CAGR} días, volatilidad desde {MIN_OBS_VOL} ruedas y Sharpe desde "
                         f"{MIN_OBS_SHARPE}; beta, tracking error y referencias equivalentes desde {MIN_OBS_BETA} y alfa anual "
                         f"desde {MIN_OBS_ALFA_ANUAL}. Con menos de 24 meses ninguna diferencia es evidencia estadística "
                         "(ver PROTOCOLO.md).")
    return info


def escribir_md(d: dict):
    info = secciones(d)
    M, sen, inc, mer, cor = d["M"], d["sen"], d["inc"], d["mer"], d["cor"]
    L = ["# Proyecto Alpha — Fase 3: tablero de paper trading", "",
         "Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` "
         f"(sha256 `{R.spec_esperado()[:16]}…`). Se regenera en cada corrida.", "",
         f"> {info['aviso']}", "", info["estado"], ""]
    if not M.empty:
        L += ["## Métricas por cartera", ""] + _tabla_md(M, COLS) + [""]
        L += ["Costos: observados = comisión + derechos + IVA + medio spread pagado; modelo = `costs.per_side` "
              "(escenario base de fase 1.5) sobre el mismo monto. Rotación = monto operado acumulado / valor medio.", "",
              "Retorno absoluto (USD) y diferencias son cosas distintas: \"Dif. vs SPY\" es retorno acumulado menos el de "
              "SPY B&H; \"Dif. vs constante\" compara con la cartera de exposición constante operada con los mismos "
              "costos. β-equivalente y vol-equivalente son referencias analíticas EX POST (β y σ se estiman con los "
              "mismos datos que se evalúan; la liquidez rinde T-bills − 1 pp): no son carteras operadas ni ex ante.", ""]
        L += ["![Carteras](graficos/carteras.png)", ""]
    if not sen.empty:
        L += ["## Señales mensuales", "", "| Fin de mes | Registrada | Estrategia | Exposición | SPY | SPXL | Liquidez | "
              "Tendencia ok | Empleo ok | Peligro | Pánico | Caída desde máx. |", "|---|---|---|---:|---:|---:|---:|---|---|---|---|---:|"]
        for _, r in sen.iterrows():
            L.append(f"| {r.fin_de_mes} | {r.hora_registro} | {r.estrategia} | {float(r.exposicion):.2f}x | "
                     f"{float(r.peso_SPY):.0%} | {float(r.peso_SPXL):.0%} | {float(r.peso_liquidez):.0%} | {r.tendencia_ok} | "
                     f"{r.empleo_ok} | {r.peligro} | {r.panico} | {float(r.caida_desde_maximo):.1%} |")
        L.append("")
    if not mer.empty:
        last = mer[mer.run_id == mer.run_id.iloc[-1]]
        b = last[(last.fuente == "data912") & last.simbolo.isin(["SPY", "SPXL", "GGAL"])]
        if len(b):
            L += [f"## Último libro registrado ({last.hora_consulta.iloc[0]})", "",
                  "| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
            for _, r in b.iterrows():
                sp, pr = pd.to_numeric(r.spread_pct, errors="coerce"), pd.to_numeric(r.prima_vs_teorico, errors="coerce")
                L.append(f"| {r.simbolo} | {r.bid} | {r.ask} | {r.q_bid} | {r.q_ask} | "
                         f"{'n/d' if pd.isna(sp) else f'{sp:.2%}'} | {'n/d' if pd.isna(pr) else f'{pr:+.2%}'} | {r.volumen} |")
            L += ["", f"CCL GGAL {r.ccl_ggal} · CCL SPY {r.ccl_spy}", ""]
    if not inc.empty:
        L += ["## Incidentes (últimos 15)", "", "| Hora | Tipo | Severidad | Detalle |", "|---|---|---|---|"]
        for _, r in inc.tail(15).iterrows():
            L.append(f"| {r.hora} | {r.tipo} | {r.severidad} | {str(r.detalle)[:160].replace('|', '/')} |")
        L.append("")
    if not cor.empty:
        L += ["## Corridas (últimas 10)", "", "| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |",
              "|---|---|---|---|---:|---|---:|"]
        for _, r in cor.tail(10).iterrows():
            L.append(f"| {r.hora_inicio} | {r.evento} | {r.en_horario} | {r.byma_abierto} | {r.fx_ccl} | {r.estado} | {r.incidentes} |")
        L.append("")
    open(os.path.join(SALIDA, "dashboard.md"), "w").write("\n".join(L) + "\n")


def escribir_html(d: dict):
    info = secciones(d)
    M = d["M"]
    css = """.viz-root{color-scheme:light;--surface-1:#fff;--page:#f9f9f9;--text-primary:#191919;--text-secondary:#666;
--grid:#e7e7e7;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--page);color:var(--text-primary);
margin:0;padding:24px}.card{background:var(--surface-1);border:1px solid rgba(11,11,11,.1);border-radius:8px;padding:16px;
margin-bottom:16px;overflow-x:auto}table{border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
th,td{padding:4px 8px;border-bottom:1px solid var(--grid);text-align:right;white-space:nowrap}th{color:var(--text-secondary);
font-weight:600}td:first-child,th:first-child{text-align:left}.aviso{color:var(--text-secondary)}img{max-width:100%}"""
    body = [f"<h1>Proyecto Alpha — Fase 3: paper trading</h1><p class='aviso'>{html.escape(info['aviso'])}</p>",
            f"<p>{html.escape(info['estado'])}</p>"]
    if not M.empty:
        th = "".join(f"<th>{html.escape(c[1])}</th>" for c in COLS)
        trs = "".join("<tr>" + "".join(f"<td>{html.escape(_fmt(r.get(c[0]), c[2]))}</td>" for c in COLS) + "</tr>"
                      for _, r in M.iterrows())
        body.append(f"<div class='card'><h2>Métricas por cartera</h2><table><tr>{th}</tr>{trs}</table></div>")
    for p in d["imgs"]:
        b64 = base64.b64encode(open(p, "rb").read()).decode()
        body.append(f"<div class='card'><img alt='Capital, drawdown y exposición por estrategia' "
                    f"src='data:image/png;base64,{b64}'></div>")
    md = open(os.path.join(SALIDA, "dashboard.md")).read()
    body.append(f"<div class='card'><h2>Detalle</h2><pre style='white-space:pre-wrap;font-size:11px'>"
                f"{html.escape(md.split('## Señales mensuales', 1)[-1] if '## Señales' in md else '')}</pre></div>")
    doc = (f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>Proyecto Alpha — Fase 3</title>"
           f"<style>{css}</style></head><body class='viz-root'>{''.join(body)}</body></html>")
    open(os.path.join(SALIDA, "dashboard.html"), "w").write(doc)


def main():
    d = construir()
    escribir_md(d)
    escribir_html(d)
    print("tablero:", os.path.join(SALIDA, "dashboard.md"), "carteras:", 0 if d["M"].empty else len(d["M"]))


if __name__ == "__main__":
    main()
