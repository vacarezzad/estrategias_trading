"""Fase 1.5, H4: acumulación en correcciones (sin apalancamiento y con), y ablación de los sistemas de timing.

Señal base: el SPY cae ≥ X desde su máximo y el desempleo (dato del mes anterior) ≤ su media de 12 meses.
Instrumentos reales (ETFs con CEDEAR), 2000-07 a 2026, costos base por tipo (alpha/costs.py), ejecución t+1.
Variantes:
  A) Sin apalancar con reserva: (1−f) en SPY + f en liquidez; en la señal se despliega la reserva (todo o en tramos).
  B) Sin apalancar, siempre invertido: SPY normalmente; en la señal se rota a QQQ / XLK / SMH / sector más castigado.
  C) Con apalancamiento: +0,5x con SPXL (referencia, ya estudiada).
Salidas: a los H meses (6/12/18/24), al recuperar el máximo, o por zona de peligro.
Todo se evalúa como patrimonio total vs SPY B&H y vs su benchmark de exposición equivalente.
Ablación (1955-2026, CRSP): GT-L y "pánico" con y sin cada componente.
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402
from alpha.exp_apalancado import daily_data, simulate  # noqa: E402

OUT = os.path.join(lib.RES, "correcciones")
os.makedirs(OUT, exist_ok=True)
START = "2000-07-01"
SECT = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"]


def base_data():
    P = lib.px("adjclose")
    cols = ["SPY", "QQQ", "SMH", "SPXL"] + SECT
    P = P[cols].copy()
    # SPXL antes de existir: sintético 3x del SPY (para la variante C)
    irx = lib.px("close")["^IRX"].reindex(P.index).ffill() / 100 / 252
    r = P["SPY"].pct_change()
    syn = (1 + (3 * r - 2 * irx - 0.022 / 252).fillna(0)).cumprod()
    first = P["SPXL"].first_valid_index()
    scale = P.loc[first, "SPXL"] / syn.loc[first]
    P["SPXL"] = P["SPXL"].where(P.index >= first, syn * scale)
    cash = ((irx - 0.01 / 252).clip(lower=0)).fillna(0)
    me = lib.month_ends(P.index)
    lvl = P["SPY"].reindex(me)
    un = lib.fred()["UNRATE"].reindex(me, method="ffill")
    un = lib.fred()["UNRATE"].resample("ME").last().reindex(me.to_period("M").to_timestamp("M")).values
    un = pd.Series(un, index=me).shift(1)
    emp_ok = un <= un.rolling(12).mean()
    trend = lvl > lvl.rolling(10).mean()
    return P, cash, me, lvl, emp_ok, trend


def episode_mask(entry: pd.Series, H: int, exit_rule: str, lvl: pd.Series, danger: pd.Series) -> pd.Series:
    """Activo desde el mes de la señal hasta la salida."""
    on = pd.Series(False, index=entry.index)
    active, k, peak = False, 0, None
    for i, d in enumerate(entry.index):
        if not active and entry.iloc[i]:
            active, k, peak = True, 0, lvl.loc[:d].max()
        elif active:
            k += 1
            stop = k >= H
            if exit_rule == "maximo" and lvl.iloc[i] >= peak:
                stop = True
            if exit_rule == "peligro" and (danger.iloc[i] or k >= H):
                stop = True
            if stop:
                active = False
        on.iloc[i] = active
    return on


def run_weights(W: pd.DataFrame, P, cash, scen="base"):
    """Exposición: re-balanceo mensual completo a los pesos objetivo (keep_drift=False), también para los
    benchmarks de exposición constante (una fila se expande a todos los fines de mes). Corrige el bug de la
    primera corrida, donde las reducciones de peso de una posición que seguía se ignoraban."""
    cvec = costs.vector(P.columns, scen)
    if len(W) == 1:
        me = lib.month_ends(P.index)
        me = me[me >= W.index[0]]
        W = pd.DataFrame(np.repeat(W.values, len(me), axis=0), index=me, columns=W.columns)
    return lib.backtest(W.reindex(columns=P.columns).fillna(0), P, cost=cvec, start=START, cash_rate=cash,
                        keep_drift=False)


def summarize(bt, P, name, extra=None, bench_bt=None):
    r = bt.daily.loc[START:].iloc[1:]
    spy = P["SPY"].pct_change().reindex(r.index).fillna(0)
    m = lib.metrics(r, spy)
    out = {"estrategia": name, **{k: m[k] for k in ("cagr", "bench_cagr", "exceso_cagr", "sharpe", "sortino", "mdd",
                                                     "calmar", "vol", "beta", "alpha")},
           "turnover": bt.turnover, "costo_anual": bt.cost_drag}
    for y in (5, 10, 20):
        s0 = r.index[-1] - pd.DateOffset(years=y)
        out[f"exc_{y}a"] = lib.metrics(r.loc[s0:], spy.loc[s0:])["exceso_cagr"]
    out.update(lib.rolling_win(r, spy, 10))
    rm = (1 + r).resample("ME").prod() - 1
    sm = (1 + spy).resample("ME").prod() - 1
    out["p_patrimonio_vs_spy"] = lib.block_bootstrap_excess(rm, sm, n_boot=600)["boot_p_no_supera"]
    if bench_bt is not None:
        b = bench_bt.daily.loc[r.index]
        out["exceso_vs_equiv"] = m["cagr"] - lib.metrics(b)["cagr"]
        bm = (1 + b).resample("ME").prod() - 1
        out["p_patrimonio_vs_equiv"] = lib.block_bootstrap_excess(rm, bm, n_boot=600)["boot_p_no_supera"]
    if extra:
        out.update(extra)
    return out


def main():
    P, cash, me, lvl, emp_ok, trend = base_data()
    danger = (~trend) & (~emp_ok)
    dd = lvl / lvl.cummax() - 1
    rows = []
    me2 = me[me >= pd.Timestamp("1999-06-30")]
    spy_bt = run_weights(pd.DataFrame({"SPY": 1.0}, index=me2[:1]), P, cash)
    rows.append(summarize(spy_bt, P, "SPY B&H", {"familia": "benchmark"}))
    # sector más castigado y beta alta
    sect_dd = P[SECT].reindex(me) / P[SECT].reindex(me).cummax() - 1
    for th, H, ex in itertools.product((0.10, 0.15, 0.20, 0.25), (6, 12, 18, 24), ("fijo", "maximo", "peligro")):
        entry = (dd <= -th) & emp_ok
        on = episode_mask(entry.loc[me2], H, ex, lvl.loc[me2], danger.loc[me2])
        tag = {"umbral": th, "H": H, "salida": ex}
        frac_on = on.mean()
        # A) reserva sin apalancar: 80/20 normal, 100% SPY en el episodio (y en tramos: 1/2 al umbral, 1/2 a umbral+10)
        for f in (0.2,):
            W = pd.DataFrame({"SPY": np.where(on, 1.0, 1 - f)}, index=me2)
            bt = run_weights(W, P, cash)
            eq = run_weights(pd.DataFrame({"SPY": 1 - f + f * frac_on}, index=me2[:1]), P, cash)
            rows.append(summarize(bt, P, f"A reserva {int(f*100)}% -> SPY", {"familia": "A_sin_apalancar", **tag}, eq))
            deep = (dd <= -(th + 0.10)) & emp_ok
            on2 = episode_mask(deep.loc[me2], H, ex, lvl.loc[me2], danger.loc[me2])
            W = pd.DataFrame({"SPY": np.where(on2, 1.0, np.where(on, 1 - f / 2, 1 - f))}, index=me2)
            bt = run_weights(W, P, cash)
            rows.append(summarize(bt, P, f"A reserva {int(f*100)}% en 2 tramos", {"familia": "A_sin_apalancar", **tag}, eq))
        # B) siempre invertido, rotación en el episodio
        for tgt in ("QQQ", "XLK", "SMH", "castigado", "QQQ50"):
            if tgt == "castigado":
                worst = sect_dd.loc[me2].idxmin(axis=1)
                W = pd.DataFrame(0.0, index=me2, columns=P.columns)
                W["SPY"] = np.where(on, 0.0, 1.0)
                for d in me2[on.values]:
                    W.loc[d, worst.loc[d]] = 1.0
                bench_w = {"SPY": 1.0}
            elif tgt == "QQQ50":
                W = pd.DataFrame({"SPY": np.where(on, 0.5, 1.0), "QQQ": np.where(on, 0.5, 0.0)}, index=me2)
                bench_w = {"SPY": 1 - 0.5 * frac_on, "QQQ": 0.5 * frac_on}
            else:
                W = pd.DataFrame({"SPY": np.where(on, 0.0, 1.0), tgt: np.where(on, 1.0, 0.0)}, index=me2)
                bench_w = {"SPY": 1 - frac_on, tgt: frac_on}
            bt = run_weights(W, P, cash)
            eq = run_weights(pd.DataFrame(bench_w, index=me2[:1]), P, cash)
            rows.append(summarize(bt, P, f"B rotar a {tgt}", {"familia": "B_rotacion_sin_apalancar", **tag}, eq))
        # C) +0,5x con SPXL
        W = pd.DataFrame({"SPY": np.where(on, 0.75, 1.0), "SPXL": np.where(on, 0.25, 0.0)}, index=me2)
        bt = run_weights(W, P, cash)
        eq = run_weights(pd.DataFrame({"SPY": 1 - 0.25 * frac_on, "SPXL": 0.25 * frac_on}, index=me2[:1]), P, cash)
        rows.append(summarize(bt, P, "C +0,5x SPXL", {"familia": "C_apalancado", **tag}, eq))
        # D) confirmación de tendencia: entrar solo cuando además el precio recupera la media de 10 meses
        entry_t = entry.astype(float).rolling(6, min_periods=1).max().astype(bool) & trend
        on_t = episode_mask(entry_t.loc[me2], H, ex, lvl.loc[me2], danger.loc[me2])
        W = pd.DataFrame({"SPY": np.where(on_t, 0.75, 1.0), "SPXL": np.where(on_t, 0.25, 0.0)}, index=me2)
        bt = run_weights(W, P, cash)
        rows.append(summarize(bt, P, "D +0,5x SPXL con confirmación de tendencia", {"familia": "D_tendencia", **tag}))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("correcciones", len(df) - 1)
    return df


def ablation():
    """1955-2026, CRSP + 3x sintético, costos base. Cada sistema con y sin cada componente."""
    m, r3, cash, rf = daily_data()
    c = (costs.per_side("etf_liquido"), costs.per_side("iliquido"))
    lvl = (1 + m).cumprod().resample("ME").last()
    un = lib.fred()["UNRATE"].reindex(lvl.index).shift(1)
    emp_ok = un <= un.rolling(12).mean()
    trend = lvl > lvl.rolling(10).mean()
    dd = lvl / lvl.cummax() - 1
    one = pd.Series(1.0, index=lvl.index)

    def E(base, cond, val):
        e = base.copy()
        e[cond.fillna(False)] = val
        return e
    cfg = {
        "GT-L completo (1,5x; 0,5x si tendencia↓ y desempleo↑)": E(one * 1.5, (~trend) & (~emp_ok), 0.5),
        "  sin filtro de empleo (solo tendencia)": E(one * 1.5, ~trend, 0.5),
        "  sin filtro de tendencia (solo desempleo)": E(one * 1.5, ~emp_ok, 0.5),
        "  sin apalancamiento (1x / 0,5x)": E(one, (~trend) & (~emp_ok), 0.5),
        "  sin reducción (1,5x siempre)": one * 1.5,
        "  sin timing, exposición media constante": None,
        "Pánico completo (+0,5x 12m tras −15% con empleo sano)": E(one, ((dd <= -0.15) & emp_ok).astype(float).rolling(12, min_periods=1).max().astype(bool), 1.5),
        "  sin filtro de empleo": E(one, (dd <= -0.15).astype(float).rolling(12, min_periods=1).max().astype(bool), 1.5),
        "  con salida por zona de peligro": E(E(one, ((dd <= -0.15) & emp_ok).astype(float).rolling(12, min_periods=1).max().astype(bool), 1.5), (~trend) & (~emp_ok), 1.0),
        "Combinado: GT-L 1,25x + pánico 1,75x": E(E(one * 1.25, ((dd <= -0.15) & emp_ok).astype(float).rolling(12, min_periods=1).max().astype(bool), 1.75), (~trend) & (~emp_ok), 0.5),
        "Combinado sin apalancar: GT (0x) + pánico rota a 1x": E(one * 0.8, ((dd <= -0.15) & emp_ok).astype(float).rolling(12, min_periods=1).max().astype(bool), 1.0),
    }
    gt_mean = cfg["GT-L completo (1,5x; 0,5x si tendencia↓ y desempleo↑)"].loc["1955":].mean()
    cfg["  sin timing, exposición media constante"] = one * gt_mean
    rows = []
    bench = m.loc["1955":]
    for name, e in cfg.items():
        out, to = simulate(e, m, r3, cash, cost=c)
        out = out.loc["1955":]
        mt = lib.metrics(out, bench, rf)
        row = {"sistema": name, "expo_media": e.loc["1955":].mean(), "turnover": to,
               **{k: mt[k] for k in ("cagr", "exceso_cagr", "sharpe", "mdd", "calmar", "beta", "alpha")}}
        for y in (10, 20):
            s0 = out.index[-1] - pd.DateOffset(years=y)
            row[f"exc_{y}a"] = lib.metrics(out.loc[s0:], bench.loc[s0:])["exceso_cagr"]
        row.update(lib.rolling_win(out, bench, 10))
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "ablacion.csv"), index=False)
    lib.count_trials("ablacion", len(df))
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    a = ablation()
    print(a.round(3).to_string())
    df = main()
    print(df.groupby("estrategia")[["exceso_cagr", "exceso_vs_equiv", "mdd", "exc_10a", "exc_5a"]].median().round(3))
