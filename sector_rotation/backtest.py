"""Rotación sectorial Valor + Momentum sobre los 11 Select Sector SPDR (todos tienen CEDEAR en BYMA).

Reglas (mismo contrato que bt/engine.py):
- Señal al cierre del primer día hábil del mes (o del trimestre / de enero), ejecución a la apertura siguiente.
- Costos IOL 0,94% por lado + 0,2% de slippage (prima CEDEAR/CCL + spread). B&H SPY paga su entrada.
- Universo variable: un sector entra cuando tiene historia suficiente para su momentum (XLRE oct-2015,
  XLC jun-2018). Si le falta historia para el factor valor, recibe rango neutro (la mediana).

Valor point-in-time (no hay P/E histórico sectorial gratis; usar el P/E de hoy para el pasado es leakage):
- dy:   dividend yield trailing 12m = dividendos con fecha ex en los últimos 365 días / cierre sin ajustar.
- dyz:  ese yield contra su propia historia (z-score de 5 años): "barato respecto de sí mismo", corrige
        que tecnología siempre rinde poco dividendo.
- rev5: reversión de largo plazo = menos el retorno de 5 años (proxy de valor de Asness, Moskowitz y
        Pedersen 2013, "Value and Momentum Everywhere", para activos sin balance).
Para la selección de HOY además se muestra el ranking con P/E trailing y forward actuales.

Uso: python sector_rotation/backtest.py  (lee data/prices y data/sector, escribe sector_rotation/results)
"""
from __future__ import annotations

import itertools
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from bt import data, engine, metrics  # noqa: E402
from bt.strategies import first_day_of_month  # noqa: E402

SECTORS = ["XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLB", "XLU", "XLRE", "XLC"]
# CEDEAR con volumen diario bajo o sin dato en BYMA (dic-2026): XLF, XLY, XLB
LIQUID = ["XLK", "XLV", "XLE", "XLI", "XLP", "XLU", "XLRE", "XLC"]
OUT = os.path.join(ROOT, "sector_rotation", "results")
START, SPLIT = "2000-01-01", "2014-12-31"
COSTS = engine.Costs(per_side=engine.IOL_COST_PER_SIDE, slippage=0.002)
M = 21  # días hábiles por mes

DEFAULT = dict(mom=6, value="dy", w_val=0.5, k=3, freq="M", trend=False, buffer=0)  # fijado antes de mirar
GRID = dict(mom=[3, 6, 12], value=["dy", "dyz", "rev5"], w_val=[0.0, 0.25, 0.5, 0.75, 1.0],
            k=[2, 3, 4], freq=["M", "Q"], trend=[False, True], buffer=[0, 2])


# ------------------------------------------------------------------ datos
def load():
    px = data.load(SECTORS + ["SPY"])
    raw = pd.read_csv(os.path.join(ROOT, "data/sector/close_raw.csv"), parse_dates=["Date"], index_col="Date")
    raw = raw.reindex(px.index).ffill()
    dv = pd.read_csv(os.path.join(ROOT, "data/sector/dividends.csv"), parse_dates=["date"])
    dps = pd.DataFrame(0.0, px.index, SECTORS)
    for t, g in dv.groupby("ticker"):
        if t not in SECTORS:
            continue
        for d, v in zip(g["date"], g["dividend"]):
            pos = px.index.searchsorted(d)  # fecha ex (o el día hábil siguiente si cae en feriado)
            if pos < len(px.index):
                dps.iloc[pos, SECTORS.index(t)] += v
    ttm = dps.rolling("365D").sum()
    first = px.close[SECTORS].apply(lambda s: s.first_valid_index())
    for t in SECTORS:  # no hay yield válido hasta tener 12 meses de historia
        ttm.loc[: first[t] + pd.Timedelta(days=365), t] = np.nan
    dy = ttm / raw[SECTORS]
    return px, dy


def factors(px, dy):
    c = px.close[SECTORS]
    f = {f"mom{L}": c / c.shift(L * M) - 1 for L in (3, 6, 12)}
    f["dy"] = dy
    mu, sd = dy.rolling(5 * 252, min_periods=3 * 252).mean(), dy.rolling(5 * 252, min_periods=3 * 252).std()
    f["dyz"] = (dy - mu) / sd
    f["rev5"] = -(c / c.shift(60 * M) - 1)
    f["ret_cal"] = c  # para bridesmaid
    return f


def rebal_days(idx, freq):
    first = first_day_of_month(idx)
    if freq == "Q":
        first &= np.isin(idx.month, [1, 4, 7, 10])
    elif freq == "A":
        first &= idx.month == 1
    return first


def spy_trend(px, n=200):
    c = px.close["SPY"]
    return c > c.rolling(n, min_periods=n).mean()


# ------------------------------------------------------------------ estrategias
def score_on(f, d, mom, value, w_val, univ):
    """Score compuesto = promedio ponderado de rangos percentiles (1 = mejor). Solo con datos al cierre de d."""
    m = f[f"mom{mom}"].loc[d, univ]
    elig = m.dropna().index
    if len(elig) == 0:
        return pd.Series(dtype=float)
    rm = m[elig].rank(pct=True)
    v = f[value].loc[d, elig]
    rv = v.rank(pct=True).fillna(0.5)  # sin historia de valor: neutro
    return (1 - w_val) * rm + w_val * rv


def valmom(px, f, mom=6, value="dy", w_val=0.5, k=3, freq="M", trend=False, buffer=0, univ=SECTORS):
    idx = px.index
    w = pd.DataFrame(np.nan, idx, univ)
    up = spy_trend(px)
    held: list[str] = []
    for i in np.nonzero(rebal_days(idx, freq))[0]:
        d = idx[i]
        s = score_on(f, d, mom, value, w_val, univ).sort_values(ascending=False)
        if len(s) == 0:
            continue
        kk = min(k, len(s))
        ranked = list(s.index)
        keep = [t for t in held if t in ranked[: kk + buffer]]  # buffer: no vender si sigue cerca del top
        new = keep + [t for t in ranked if t not in keep][: kk - len(keep)]
        held = new[:kk]
        row = pd.Series(0.0, univ)
        if not trend or bool(up.iloc[i]):
            row[held] = 1.0 / kk
        w.iloc[i] = row.values
    return w


def bridesmaid(px, f, pick=2, trend=False, univ=SECTORS):
    """En enero, comprar el sector que salió 'pick'-ésimo por retorno del año calendario anterior; sostener un año."""
    idx, c = px.index, f["ret_cal"][univ]
    w = pd.DataFrame(np.nan, idx, univ)
    up = spy_trend(px)
    days = np.nonzero(rebal_days(idx, "M" if trend else "A"))[0]
    choice = None
    for i in days:
        d = idx[i]
        if d.month == 1:
            prev = c.loc[c.index.year == d.year - 1]
            r = (prev.iloc[-1] / prev.bfill().iloc[0] - 1).dropna() if len(prev) else pd.Series(dtype=float)
            r = r[[t for t in r.index if c.loc[:d, t].notna().sum() > 230]]  # año completo de historia
            choice = r.sort_values(ascending=False).index[pick - 1] if len(r) >= pick else None
        if choice is None:
            continue
        row = pd.Series(0.0, univ)
        if not trend or bool(up.iloc[i]):
            row[choice] = 1.0
        w.iloc[i] = row.values
    return w


def ew(px, univ=SECTORS, freq="A"):
    """Equal weight de los sectores existentes; rebalanceo anual y cuando aparece un sector nuevo."""
    idx = px.index
    alive = px.close[univ].notna()
    w = pd.DataFrame(np.nan, idx, univ)
    flag = rebal_days(idx, freq)
    flag[1:] |= (alive.values[1:] & ~alive.values[:-1]).any(axis=1)
    for i in np.nonzero(flag)[0]:
        a = alive.iloc[i]
        w.iloc[i] = (a / a.sum()).values
    return w


def spy_bh(px):
    w = pd.DataFrame(np.nan, px.index, ["SPY"])
    w.iloc[0] = 1.0
    return w


# ------------------------------------------------------------------ corrida
def run_w(name, w, px, start, end=None, params=None, costs=None):
    s = max(pd.Timestamp(start), w.dropna(how="all").index[0])
    return engine.run(name, w, px, costs or COSTS, start=s, end=end, params=params)


_CACHE: dict = {}


def bench_for(px, res, end=None):
    s = res.equity.index[0]
    key = ("spy", s, end)
    if key not in _CACHE:
        _CACHE[key] = engine.run("SPY B&H", spy_bh(px.slice(s, end)), px, COSTS, start=s, end=end)
    return _CACHE[key]


def ew_for(px, w_ew, s, end=None):
    key = ("ew", id(w_ew), s, end)
    if key not in _CACHE:
        _CACHE[key] = run_w("EW", w_ew, px, s, end)
    return _CACHE[key]


def summarize(res, px, w_ew, end=None):
    b = bench_for(px, res, end)
    e = ew_for(px, w_ew, res.equity.index[0], end)
    m = metrics.summary(res, b)
    me = metrics.summary(res, e)
    m.update(cagr_ew=me["cagr_bench"], exceso_vs_ew=me["exceso_cagr"], t_vs_ew=me["t_exceso"],
             sharpe_spy=float(b.equity.pct_change().mean() / b.equity.pct_change().std() * np.sqrt(252)),
             vol_spy=float(b.equity.pct_change().std() * np.sqrt(252)))
    return m, b, e


def combos(grid):
    out = []
    for v in itertools.product(*grid.values()):
        p = dict(zip(grid, v))
        if p["w_val"] == 0.0 and p["value"] != "dy":  # sin peso de valor el proxy no importa
            continue
        if p["w_val"] == 1.0 and p["mom"] != 6:  # sin peso de momentum la ventana no importa
            continue
        out.append(p)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    px, dy = load()
    f = factors(px, dy)
    oos = (pd.Timestamp(SPLIT) + pd.Timedelta(days=1)).date().isoformat()
    w_ew = ew(px)
    rows, curves = [], {}

    def add(name, w, variante, params, universe="11 sectores", w_bench=w_ew):
        for tramo, (s, e) in {"completo": (START, None), "IS 2000-14": (START, SPLIT), "OOS 2015+": (oos, None),
                             "2010+": ("2010-01-01", None)}.items():
            r = run_w(name, w, px, s, e, params)
            m, b, ebench = summarize(r, px, w_bench, e)
            rows.append(m | {"variante": variante, "tramo": tramo, "universo": universe, "params": json.dumps(params)})
            if tramo == "completo":
                curves[name] = r.equity
                curves.setdefault("SPY B&H", b.equity)
                curves.setdefault("EW 11 sectores" if universe == "11 sectores" else f"EW {universe}", ebench.equity)
        return r

    # 1) estrategias "de manual" (sin optimizar)
    named = {
        "valmom_default (6m, dy, top3, M)": DEFAULT,
        "solo_momentum 6m top3": DEFAULT | dict(w_val=0.0),
        "solo_momentum 12m top3": DEFAULT | dict(w_val=0.0, mom=12),
        "cheapskate (solo valor dy) top3": DEFAULT | dict(w_val=1.0),
        "cheapskate (solo valor rev5) top3": DEFAULT | dict(w_val=1.0, value="rev5"),
        "valmom 12m dy top4": DEFAULT | dict(mom=12, k=4),
        "valmom_default + SMA200": DEFAULT | dict(trend=True),
        "valmom_default trimestral": DEFAULT | dict(freq="Q"),
    }
    for n, p in named.items():
        add(n, valmom(px, f, **p), "default", p)
    add("bridesmaid (2do del año previo)", bridesmaid(px, f), "default", {"pick": 2})
    add("bridesmaid + SMA200", bridesmaid(px, f, trend=True), "default", {"pick": 2, "trend": True})
    w_ewl = ew(px, LIQUID)
    add("valmom_default universo líquido (8)", valmom(px, f, **DEFAULT, univ=LIQUID), "default", DEFAULT,
        universe="8 líquidos", w_bench=w_ewl)
    add("EW 11 sectores (anual)", w_ew, "benchmark", {})
    print("estrategias con nombre: listo")

    # 2) grilla completa: período completo + IS (para elegir) ; la elegida en IS se mide en OOS
    global _G
    _G = (px, f, w_ew, oos)
    from multiprocessing import Pool
    with Pool(os.cpu_count()) as pool:
        grid_rows = pool.map(grid_one, combos(GRID), chunksize=4)
    g = pd.DataFrame(grid_rows)
    g.to_csv(f"{OUT}/grilla.csv", index=False, float_format="%.4f")
    best = g.sort_values("sharpe_is", ascending=False).iloc[0]
    bp = {k: (best[k].item() if hasattr(best[k], "item") else best[k]) for k in GRID}
    add("elegida en IS por Sharpe", valmom(px, f, **bp), "OOS (elegida en IS)", bp)
    print(f"grilla: {len(g)} combinaciones; elegida en IS: {bp}")

    cost_table(px, f, w_ew, named)
    s = pd.DataFrame(rows)
    s.to_csv(f"{OUT}/resumen.csv", index=False, float_format="%.4f")
    pd.DataFrame(curves).to_csv(f"{OUT}/curvas.csv", float_format="%.5f")
    sensitivity(g)
    current(px, f)
    plots(curves, g)


_G = None


def grid_one(p):
    px, f, w_ew, oos = _G
    if True:
        w = valmom(px, f, **p)
        r_full = run_w("g", w, px, START, None)
        r_is = run_w("g", w, px, START, SPLIT)
        r_oos = run_w("g", w, px, oos, None)
        mf, _, _ = summarize(r_full, px, w_ew)
        mi = metrics.summary(r_is, bench_for(px, r_is, SPLIT))
        mo, _, _ = summarize(r_oos, px, w_ew)
        r0 = run_w("g", w, px, START, None, costs=engine.Costs(per_side=0.0, slippage=0.0))
        e0 = run_w("EW", w_ew, px, r0.equity.index[0], None, costs=engine.Costs(per_side=0.0, slippage=0.0))
        return (p | {"cagr_sin_costos": metrics.cagr(r0.equity),
                     "exceso_vs_ew_sin_costos": metrics.cagr(r0.equity) - metrics.cagr(e0.equity),"cagr": mf["cagr"], "vol": mf["vol"], "sharpe": mf["sharpe"], "max_dd": mf["max_dd"],
                              "exceso_vs_spy": mf["exceso_cagr"], "exceso_vs_ew": mf["exceso_vs_ew"],
                              "t_vs_ew": mf["t_vs_ew"], "ops_anuales": mf["operaciones_anuales"],
                              "costo_anual": mf["costo_anual"], "sharpe_is": mi["sharpe"], "cagr_is": mi["cagr"],
                              "sharpe_oos": mo["sharpe"], "cagr_oos": mo["cagr"], "exceso_oos_vs_spy": mo["exceso_cagr"],
                              "exceso_oos_vs_ew": mo["exceso_vs_ew"]})


def cost_table(px, f, w_ew, named):
    """CAGR 2000-hoy de las estrategias con nombre según el costo por lado (comisión + slippage)."""
    out = []
    for c in (0.0, 0.001, 0.0025, 0.005, COSTS.total):
        cs = engine.Costs(per_side=c, slippage=0.0)
        row = {"costo_por_lado": c}
        for n, p in named.items():
            row[n] = metrics.cagr(run_w(n, valmom(px, f, **p), px, START, costs=cs).equity)
        row["bridesmaid"] = metrics.cagr(run_w("b", bridesmaid(px, f), px, START, costs=cs).equity)
        row["EW 11 sectores"] = metrics.cagr(run_w("ew", w_ew, px, START, costs=cs).equity)
        row["SPY B&H"] = metrics.cagr(run_w("spy", spy_bh(px), px, START, costs=cs).equity)
        out.append(row)
    pd.DataFrame(out).set_index("costo_por_lado").T.to_csv(f"{OUT}/costos.csv", float_format="%.4f")


def sensitivity(g):
    out = []
    for col in ["mom", "value", "w_val", "k", "freq", "trend", "buffer"]:
        t = g.groupby(col)[["cagr", "sharpe", "max_dd", "exceso_vs_spy", "exceso_vs_ew", "cagr_oos",
                            "exceso_oos_vs_ew", "ops_anuales", "cagr_sin_costos", "exceso_vs_ew_sin_costos"]].median()
        t.insert(0, "parametro", col)
        t.index = t.index.astype(str)
        out.append(t.rename_axis("valor").reset_index())
    pd.concat(out).to_csv(f"{OUT}/sensibilidad.csv", index=False, float_format="%.4f")
    base = g[(g.freq == "M") & (~g.trend) & (g.buffer == 0) & (g.value == "dy")]
    for k in (3, 4):
        base[base.k == k].pivot_table(index="mom", columns="w_val", values="cagr").to_csv(
            f"{OUT}/mapa_cagr_k{k}.csv", float_format="%.4f")


def current(px, f):
    d = px.index[-1]
    tab = pd.DataFrame({t: {"mom3": f["mom3"].loc[d, t], "mom6": f["mom6"].loc[d, t], "mom12": f["mom12"].loc[d, t],
                            "dy": f["dy"].loc[d, t], "dyz": f["dyz"].loc[d, t], "rev5": f["rev5"].loc[d, t]}
                        for t in SECTORS}).T
    snaps = sorted(x for x in os.listdir(os.path.join(ROOT, "data/sector")) if x.startswith("snapshot_"))
    if snaps:
        sn = pd.read_csv(os.path.join(ROOT, "data/sector", snaps[-1])).set_index("ticker")
        tab["pe_trailing"] = sn["trailingPE"].reindex(tab.index)
        tab["pe_forward"] = sn["forwardPE"].reindex(tab.index)
        tab["pb"] = sn["priceToBook"].reindex(tab.index)
    for name, p in {"default (6m + dy)": DEFAULT, "12m + dy": DEFAULT | dict(mom=12)}.items():
        tab[f"score {name}"] = score_on(f, d, p["mom"], p["value"], p["w_val"], SECTORS)
    if "pe_trailing" in tab:  # versión "de libro" con P/E de hoy (solo para la selección actual)
        for col in ("pe_trailing", "pe_forward"):
            if tab[col].notna().sum() >= 8:
                rv = (-tab[col]).rank(pct=True).fillna(0.5)
                for L in (6, 12):
                    tab[f"score {col} + mom{L}"] = 0.5 * tab[f"mom{L}"].rank(pct=True) + 0.5 * rv
    tab.index.name = f"sector ({d.date()})"
    tab.sort_values("score default (6m + dy)", ascending=False).to_csv(f"{OUT}/seleccion_actual.csv", float_format="%.4f")
    print(tab.sort_values("score default (6m + dy)", ascending=False).round(3).to_string())


def plots(curves, g):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    c = pd.DataFrame(curves)
    keep = ["valmom_default (6m, dy, top3, M)", "solo_momentum 6m top3", "cheapskate (solo valor dy) top3",
            "valmom_default + SMA200", "EW 11 sectores", "SPY B&H"]
    c = c[[k for k in keep if k in c]].dropna(how="all")
    c = c / c.bfill().iloc[0]
    fig, ax = plt.subplots(1, 2, figsize=(15, 5.5))
    for col in c:
        ax[0].plot(c.index, c[col], lw=2.2 if col in ("SPY B&H", "EW 11 sectores") else 1.3, label=col)
    ax[0].set_yscale("log"); ax[0].set_title("Patrimonio (log), 2000-hoy, con costos IOL"); ax[0].legend(fontsize=8)
    ax[0].grid(alpha=.3)
    ax[1].hist(g["exceso_vs_spy"] * 100, bins=40, alpha=.7, label="vs SPY B&H")
    ax[1].hist(g["exceso_vs_ew"] * 100, bins=40, alpha=.7, label="vs EW 11 sectores")
    ax[1].axvline(0, color="k", lw=1)
    ax[1].set_title(f"Grilla completa ({len(g)} combinaciones): exceso de CAGR, pp"); ax[1].legend()
    fig.tight_layout()
    fig.savefig(f"{OUT}/curvas_y_grilla.png", dpi=110)


if __name__ == "__main__":
    main()
