"""Leverage Rotation Strategy (Gayed & Bilello, 2016): 100% S&P 3x si SPY > SMA(n), si no 100% T-bills.

Implementación pensada para CEDEARs en BYMA (Diego / InvertirOnline):
  - Activo de riesgo: CEDEAR SPXL (Direxion 3x, ratio 25:1). UPRO (ProShares 3x) no tiene CEDEAR; se usan los
    precios reales de UPRO/SPXL desde 2009 y un 3x sintético calibrado antes (1998-2009) para estresar 2000-02 y 2008.
  - Pata defensiva: no hay CEDEAR de T-bills. Escenarios: BIL real (referencia del paper), USD a 1% anual
    (caución colocadora en USD / FCI money market USD en IOL) y USD a 0% (quedarse en dólares MEP).

Ejecución (sin look-ahead): señal con el cierre de t.
  - "open":  se opera a la APERTURA de t+1 (default; la señal se conoce después del cierre de NYSE, que es
             a las 18:00 ART, cuando BYMA ya cerró a las 17:00).
  - "close": se opera al CIERRE de t (idealizado; en la práctica = calcular la señal con el precio de SPY
             ~15 min antes del cierre de BYMA y operar ahí).

Uso: python lev_rotation/backtest.py   -> escribe lev_rotation/results/*.csv, *.png y SENAL.md
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRICES = os.path.join(ROOT, "data", "prices")
OUT = os.path.join(ROOT, "lev_rotation", "results")

TRADING_DAYS = 252
UPRO_ER = 0.0091          # expense ratio UPRO (SPXL ~0.87-1.0%)
LEV_TICKER = os.environ.get("LEV_TICKER", "SPXL")  # SPXL = subyacente del CEDEAR; UPRO = el del paper
COST_SCENARIOS = {        # costo por lado (comisión + derechos + IVA + spread/prima CEDEAR)
    "sin_costos": 0.0,
    "broker_usa": 0.0005,
    "iol": 0.0094 + 0.0020,       # mismo supuesto que el resto del repo (0,94% + 0,20% slippage)
    "iol_spread_ancho": 0.0094 + 0.0060,  # SPXL CEDEAR es menos líquido que SPY: spread/prima peor
}
CASH_SCENARIOS = ("bil", "usd_1pct", "usd_0pct")


# ----------------------------------------------------------------------------------------------- datos
def load(ticker: str) -> pd.DataFrame | None:
    path = os.path.join(PRICES, f"{ticker.replace('^', '_')}.csv")
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path, parse_dates=["Date"], index_col="Date").sort_index()
    return df[~df.index.duplicated()]


def build_data() -> pd.DataFrame:
    """DataFrame diario con open/close de: señal (SPY), 3x real/sintético, cash."""
    spy = load("SPY")
    idx = spy.index
    d = pd.DataFrame(index=idx)
    d["spy_o"], d["spy_c"] = spy["Open"], spy["Close"]

    # tasa libre de riesgo diaria: ^IRX (T-bill 13 semanas, % anual) si existe; si no, BIL; si no, 0
    irx = load("^IRX")
    bil = load("BIL")
    if irx is not None:
        rf_y = (irx["Close"].reindex(idx).ffill() / 100).fillna(0)
    else:
        rf_y = pd.Series(0.02, index=idx)
    d["rf_d"] = (1 + rf_y) ** (1 / TRADING_DAYS) - 1

    # cash "BIL": BIL real desde 2007, antes acumulado de ^IRX
    bil_c = bil["Close"].reindex(idx) if bil is not None else pd.Series(np.nan, index=idx)
    bil_o = bil["Open"].reindex(idx) if bil is not None else pd.Series(np.nan, index=idx)
    d["bil_r_cc"] = bil_c.pct_change()
    d["bil_r_co"] = bil_o / bil_c.shift(1) - 1
    d.loc[d["bil_r_cc"].isna(), "bil_r_cc"] = d["rf_d"]
    d.loc[d["bil_r_co"].isna() | (d["bil_r_co"].abs() > 0.01), "bil_r_co"] = 0.0

    # 3x: sintético = 3*SPY - 2*rf - ER - spread de swap; calibrado contra UPRO real
    spy_cc = d["spy_c"].pct_change()
    spy_co = d["spy_o"] / d["spy_c"].shift(1) - 1   # gap overnight
    spread = calibrate_spread(d, spy_cc)
    drag = 2 * d["rf_d"] + (UPRO_ER + spread) / TRADING_DAYS
    synth_cc = 3 * spy_cc - drag
    synth_co = 3 * spy_co  # el drag se imputa en la pata intradía
    d["lev_r_cc"], d["lev_r_co"] = synth_cc, synth_co
    d["lev_src"] = "sintetico"
    upro = load(LEV_TICKER)
    if upro is not None:
        u = upro.reindex(idx)
        r_cc = u["Close"].pct_change()
        r_co = u["Open"] / u["Close"].shift(1) - 1
        ok = r_cc.notna() & r_co.notna()
        d.loc[ok, "lev_r_cc"], d.loc[ok, "lev_r_co"] = r_cc[ok], r_co[ok]
        d.loc[ok, "lev_src"] = LEV_TICKER
    d.attrs["swap_spread"] = spread
    return d.iloc[1:]


def calibrate_spread(d: pd.DataFrame, spy_cc: pd.Series) -> float:
    """Spread anual extra (costo de swaps) que iguala el CAGR del 3x sintético con UPRO real."""
    upro = load(LEV_TICKER)
    if upro is None:
        return 0.005  # supuesto si todavía no se bajó UPRO
    u = upro["Close"].reindex(d.index).pct_change()
    m = u.notna() & spy_cc.notna()
    real = np.prod(1 + u[m])
    lo, hi = -0.05, 0.10
    for _ in range(60):
        mid = (lo + hi) / 2
        syn = 3 * spy_cc[m] - 2 * d["rf_d"][m] - (UPRO_ER + mid) / TRADING_DAYS
        lo, hi = (mid, hi) if np.prod(1 + syn) > real else (lo, mid)
    return round((lo + hi) / 2, 5)


# ---------------------------------------------------------------------------------------------- señal
def signal(spy_c: pd.Series, n: int = 200, band: float = 0.0, confirm: int = 1) -> pd.Series:
    """1 = riesgo (3x), 0 = cash. Con banda: entra si C > SMA*(1+b), sale si C < SMA*(1-b), si no mantiene.
    confirm = días consecutivos que tiene que cumplirse la condición antes de cambiar."""
    sma = spy_c.rolling(n, min_periods=n).mean()
    up = (spy_c > sma * (1 + band)).astype(int)
    dn = (spy_c < sma * (1 - band)).astype(int)
    if confirm > 1:
        up = (up.rolling(confirm).sum() == confirm).astype(int)
        dn = (dn.rolling(confirm).sum() == confirm).astype(int)
    s = pd.Series(np.nan, index=spy_c.index)
    s[up == 1] = 1
    s[dn == 1] = 0
    s[sma.isna()] = np.nan
    return s.ffill()


# -------------------------------------------------------------------------------------------- backtest
def cash_returns(d: pd.DataFrame, cash: str) -> tuple[pd.Series, pd.Series]:
    if cash == "bil":
        return d["bil_r_cc"], d["bil_r_co"]
    rate = {"usd_1pct": 0.01, "usd_0pct": 0.0}[cash]
    r = pd.Series((1 + rate) ** (1 / TRADING_DAYS) - 1, index=d.index)
    return r, pd.Series(0.0, index=d.index)


def backtest(d: pd.DataFrame, sig: pd.Series, mode: str = "open", cost: float = 0.0114,
             cash: str = "bil", risk: str = "lev", start=None, end=None) -> pd.DataFrame:
    """Devuelve DataFrame con equity, posición y operaciones. Costo se cobra en cada cambio sobre la pata de
    riesgo (CEDEAR); la pata cash (caución/MEP) se asume sin costo relevante."""
    r_cc = d[f"{risk}_r_cc"] if risk != "spy" else d["spy_c"].pct_change().fillna(0)
    r_co = d[f"{risk}_r_co"] if risk != "spy" else (d["spy_o"] / d["spy_c"].shift(1) - 1).fillna(0)
    c_cc, c_co = cash_returns(d, cash)
    s = sig.reindex(d.index)
    s = s.fillna(0)
    # rendimiento intradía (apertura -> cierre) a partir de cc y co
    r_oc = (1 + r_cc) / (1 + r_co) - 1
    c_oc = (1 + c_cc) / (1 + c_co) - 1
    prev = s.shift(1).fillna(0)          # posición decidida con el cierre de t-1
    prev2 = s.shift(2).fillna(0)         # posición vigente antes de ejecutar esa orden
    if mode == "close":
        # se ejecuta al cierre de t-1: todo el día t lo vive la posición prev
        gross = np.where(prev == 1, r_cc, c_cc)
        change = (prev != prev2).astype(float)
        # en close el costo se paga el día de la señal, imputamos al día siguiente (mismo efecto en equity)
    elif mode == "open":
        # día t: overnight con la posición vieja (prev2), intradía con la nueva (prev)
        on = np.where(prev2 == 1, r_co, c_co)
        intra = np.where(prev == 1, r_oc, c_oc)
        gross = (1 + on) * (1 + intra) - 1
        change = (prev != prev2).astype(float)
    else:
        raise ValueError(mode)
    out = pd.DataFrame({"gross": gross, "pos": prev, "trade": change}, index=s.index)
    if start is not None:
        out = out[out.index >= pd.Timestamp(start)]
    if end is not None:
        out = out[out.index <= pd.Timestamp(end)]
    out = out.copy()
    # primer día del período: compra inicial si arranca invertido (sin contar el día anterior)
    out.iloc[0, out.columns.get_loc("trade")] = float(out["pos"].iloc[0] == 1)
    out["ret"] = (1 + out["gross"]) * (1 - cost * out["trade"]) - 1
    out = out.drop(columns="gross")
    out["equity"] = (1 + out["ret"]).cumprod()
    return out


def buy_hold(d: pd.DataFrame, col: str, cost: float, start=None, end=None) -> pd.DataFrame:
    r = d["spy_c"].pct_change() if col == "spy" else d[f"{col}_r_cc"]
    r = r.fillna(0)
    if start is not None:
        r = r[r.index >= pd.Timestamp(start)]
    if end is not None:
        r = r[r.index <= pd.Timestamp(end)]
    r = r.copy()
    r.iloc[0] = (1 + r.iloc[0]) * (1 - cost) - 1   # costo de entrada
    out = pd.DataFrame({"ret": r, "pos": 1.0, "trade": 0.0})
    out.iloc[0, out.columns.get_loc("trade")] = 1
    out["equity"] = (1 + out["ret"]).cumprod()
    return out


# --------------------------------------------------------------------------------------------- métricas
def metrics(bt: pd.DataFrame, rf_d: pd.Series) -> dict:
    r = bt["ret"]
    yrs = len(r) / TRADING_DAYS
    eq = bt["equity"]
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(TRADING_DAYS)
    ex = r - rf_d.reindex(r.index).fillna(0)
    sharpe = ex.mean() / r.std() * np.sqrt(TRADING_DAYS) if r.std() > 0 else np.nan
    dside = np.sqrt((np.minimum(ex, 0) ** 2).mean()) * np.sqrt(TRADING_DAYS)
    sortino = ex.mean() * TRADING_DAYS / dside if dside > 0 else np.nan
    dd = eq / eq.cummax() - 1
    mdd = dd.min()
    yearly = (1 + r).groupby(r.index.year).prod() - 1
    # duración del peor drawdown (días hábiles bajo el máximo previo)
    under = (dd < 0).astype(int)
    longest = (under.groupby((under == 0).cumsum()).cumsum()).max()
    return {
        "desde": r.index[0].date(), "hasta": r.index[-1].date(),
        "CAGR": cagr, "vol": vol, "sharpe": sharpe, "sortino": sortino, "MDD": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else np.nan,
        "peor_anio": yearly.min(), "mejor_anio": yearly.max(),
        "max_dias_bajo_agua": int(longest),
        "trades": int(bt["trade"].sum()), "trades_anio": bt["trade"].sum() / yrs,
        "tiempo_invertido": bt["pos"].mean(),
        "multiplo": eq.iloc[-1],
    }


def fmt(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ["CAGR", "vol", "MDD", "peor_anio", "mejor_anio", "tiempo_invertido"]:
        if c in df:
            df[c] = (df[c] * 100).round(1)
    for c in ["sharpe", "sortino", "calmar", "trades_anio", "multiplo"]:
        if c in df:
            df[c] = df[c].round(2)
    return df


# ------------------------------------------------------------------------------------------------ main
def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    d = build_data()
    rf = d["rf_d"]
    have_upro = (d["lev_src"] == LEV_TICKER).any()
    upro_start = d.index[d["lev_src"] == LEV_TICKER][0] if have_upro else pd.Timestamp("2009-06-26")
    start = max(upro_start, pd.Timestamp("2009-06-26"))
    print(f"datos hasta {d.index[-1].date()} | {LEV_TICKER} real: {have_upro} desde {upro_start.date()} | "
          f"spread swap calibrado {d.attrs['swap_spread']:.2%}")

    rows = []

    def add(name, bt, **kw):
        m = metrics(bt, rf)
        m.update({"estrategia": name, **kw})
        rows.append(m)
        return bt

    curves = {}
    base_sig = signal(d["spy_c"], 200)
    # 1) Principal: 2009-hoy, ejecución open y close, escenarios de costos y cash
    for mode in ("open", "close"):
        for cname, cost in COST_SCENARIOS.items():
            for cash in CASH_SCENARIOS:
                bt = backtest(d, base_sig, mode, cost, cash, start=start)
                add("UPRO/SMA200", bt, ejecucion=mode, costos=cname, cash=cash, lookback=200, banda=0.0)
                if mode == "open" and cname == "iol" and cash == "usd_1pct":
                    curves["UPRO/SMA200 (IOL, caución 1%)"] = bt["equity"]
                if mode == "open" and cname == "sin_costos" and cash == "bil":
                    curves["UPRO/SMA200 (sin costos, BIL)"] = bt["equity"]
    for cname, cost in COST_SCENARIOS.items():
        b = buy_hold(d, "spy", cost, start=start)
        add("SPY B&H", b, ejecucion="-", costos=cname, cash="-")
        if cname == "iol":
            curves["SPY B&H"] = b["equity"]
        bu = buy_hold(d, "lev", cost, start=start)
        add("UPRO B&H", bu, ejecucion="-", costos=cname, cash="-")
        if cname == "iol":
            curves["UPRO B&H"] = bu["equity"]
        bs = backtest(d, base_sig, "open", cost, "usd_1pct", risk="spy", start=start)
        add("SPY/SMA200 (1x)", bs, ejecucion="open", costos=cname, cash="usd_1pct", lookback=200)
    res = pd.DataFrame(rows)
    cols = ["estrategia", "ejecucion", "costos", "cash", "lookback", "banda", "desde", "hasta", "CAGR", "vol",
            "sharpe", "sortino", "MDD", "calmar", "peor_anio", "mejor_anio", "max_dias_bajo_agua", "trades",
            "trades_anio", "tiempo_invertido", "multiplo"]
    fmt(res)[[c for c in cols if c in res]].to_csv(os.path.join(OUT, "resumen_2009_hoy.csv"), index=False)

    # 2) Sensibilidad: lookback x banda x confirmación (open, IOL, caución 1%)
    rows.clear()
    for n in (50, 100, 150, 175, 200, 225, 250, 300):
        for band in (0.0, 0.01, 0.02, 0.03, 0.05):
            for conf in (1, 3):
                sg = signal(d["spy_c"], n, band, conf)
                for cname in ("sin_costos", "iol"):
                    bt = backtest(d, sg, "open", COST_SCENARIOS[cname], "usd_1pct", start=start)
                    add("UPRO/SMA", bt, lookback=n, banda=band, confirmacion=conf, costos=cname)
    sens = pd.DataFrame(rows)
    fmt(sens).to_csv(os.path.join(OUT, "sensibilidad.csv"), index=False)

    # 3) Sub-períodos: IS del paper (hasta 2015) vs OOS real (2016+ = después de publicado)
    rows.clear()
    for label, a, b in (("2009-2015 (dentro del paper)", start, "2015-12-31"),
                        ("2016-hoy (fuera de muestra)", "2016-01-01", None),
                        ("2020 covid", "2020-01-01", "2020-12-31"), ("2022", "2022-01-01", "2022-12-31"),
                        ("2025", "2025-01-01", "2025-12-31")):
        for n in (150, 200, 250):
            sg = signal(d["spy_c"], n)
            add(f"UPRO/SMA{n}", backtest(d, sg, "open", COST_SCENARIOS["iol"], "usd_1pct", start=a, end=b),
                periodo=label)
        add("UPRO/SMA200 banda 2%", backtest(d, signal(d["spy_c"], 200, 0.02), "open", COST_SCENARIOS["iol"],
                                             "usd_1pct", start=a, end=b), periodo=label)
        add("SPY B&H", buy_hold(d, "spy", COST_SCENARIOS["iol"], start=a, end=b), periodo=label)
        add("UPRO B&H", buy_hold(d, "lev", COST_SCENARIOS["iol"], start=a, end=b), periodo=label)
    fmt(pd.DataFrame(rows)).to_csv(os.path.join(OUT, "subperiodos.csv"), index=False)

    # 4) Estrés 1998-2009 con 3x sintético (2000-02 y 2008)
    rows.clear()
    long_start = d.index[0] + pd.Timedelta(days=300)
    for n in (150, 200, 250):
        for band in (0.0, 0.02):
            sg = signal(d["spy_c"], n, band)
            for cname in ("sin_costos", "iol"):
                for lbl, b in (("1999-hoy", None), ("1999-2009", "2009-06-25")):
                    add(f"3x/SMA{n}", backtest(d, sg, "open", COST_SCENARIOS[cname], "bil", start=long_start, end=b),
                        periodo=lbl, banda=band, costos=cname)
    for lbl, a, b in (("1999-hoy", long_start, None), ("1999-2009", long_start, "2009-06-25")):
        add("SPY B&H", buy_hold(d, "spy", COST_SCENARIOS["iol"], start=a, end=b), periodo=lbl, costos="iol")
        add("3x B&H", buy_hold(d, "lev", COST_SCENARIOS["iol"], start=a, end=b), periodo=lbl, costos="iol")
    fmt(pd.DataFrame(rows)).to_csv(os.path.join(OUT, "estres_1999_hoy.csv"), index=False)

    # 5) Anual + curvas + operaciones
    main_bt = backtest(d, base_sig, "open", COST_SCENARIOS["iol"], "usd_1pct", start=start)
    spy_bh = buy_hold(d, "spy", COST_SCENARIOS["iol"], start=start)
    upro_bh = buy_hold(d, "lev", COST_SCENARIOS["iol"], start=start)
    yr = pd.DataFrame({
        "UPRO/SMA200": (1 + main_bt["ret"]).groupby(main_bt.index.year).prod() - 1,
        "SPY B&H": (1 + spy_bh["ret"]).groupby(spy_bh.index.year).prod() - 1,
        "UPRO B&H": (1 + upro_bh["ret"]).groupby(upro_bh.index.year).prod() - 1,
        "trades": main_bt["trade"].groupby(main_bt.index.year).sum().astype(int),
        "pct_invertido": main_bt["pos"].groupby(main_bt.index.year).mean(),
    })
    (yr * [100, 100, 100, 1, 100]).round(1).to_csv(os.path.join(OUT, "anual.csv"), index_label="anio")
    pd.DataFrame(curves).to_csv(os.path.join(OUT, "curvas.csv"), float_format="%.5f")
    sw = main_bt[main_bt["trade"] == 1].copy()
    sw["accion"] = np.where(sw["pos"] == 1, "COMPRA SPXL", "VENDE SPXL -> USD")
    sw[["accion"]].to_csv(os.path.join(OUT, "operaciones.csv"), index_label="fecha_ejecucion_apertura")

    plot(curves, main_bt, spy_bh)
    write_signal(d)
    # chequeo de tracking: UPRO vs SPXL vs 3x sintético en el período común
    chk = {}
    for t in ("UPRO", "SPXL"):
        x = load(t)
        if x is not None:
            r = x["Close"].reindex(d.index).pct_change()
            r = r[r.index >= start].fillna(0)
            chk[t] = (1 + r).prod() ** (TRADING_DAYS / len(r)) - 1
    syn = 3 * d["spy_c"].pct_change() - 2 * d["rf_d"] - (UPRO_ER + d.attrs["swap_spread"]) / TRADING_DAYS
    syn = syn[syn.index >= start].fillna(0)
    chk["3x_sintetico"] = (1 + syn).prod() ** (TRADING_DAYS / len(syn)) - 1
    pd.Series(chk, name="CAGR").round(4).to_csv(os.path.join(OUT, "tracking_3x.csv"))
    print("tracking CAGR", {k: f"{v:.2%}" for k, v in chk.items()})
    return 0


def plot(curves: dict, main_bt: pd.DataFrame, spy_bh: pd.DataFrame) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    colors = {"SPY B&H": "#6b7280", "UPRO B&H": "#d1a054", "UPRO/SMA200 (IOL, caución 1%)": "#2563eb",
              "UPRO/SMA200 (sin costos, BIL)": "#93c5fd"}
    for k, s in curves.items():
        ax[0].plot(s.index, s.values, label=k, lw=1.6 if "IOL" in k else 1.1, color=colors.get(k))
    ax[0].set_yscale("log")
    ax[0].set_ylabel("USD 1 → (escala log)")
    ax[0].legend(frameon=False, fontsize=9)
    ax[0].set_title("Rotación UPRO/SPXL con SMA 200 de SPY vs buy & hold (2009-hoy, ejecución apertura t+1)")
    for name, bt, c in (("UPRO/SMA200", main_bt, "#2563eb"), ("SPY B&H", spy_bh, "#6b7280")):
        dd = bt["equity"] / bt["equity"].cummax() - 1
        ax[1].plot(dd.index, dd.values * 100, color=c, lw=1, label=name)
    ax[1].set_ylabel("drawdown %")
    ax[1].legend(frameon=False, fontsize=8)
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
        a.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "curvas.png"), dpi=130)


def write_signal(d: pd.DataFrame) -> None:
    c = d["spy_c"]
    lines = [f"# Señal rotación apalancada — cierre {c.index[-1].date()}", "",
             "| Lookback | SMA SPY | Cierre SPY | Distancia | Señal | Días en la señal actual |",
             "|---|---|---|---|---|---|"]
    for n, band in ((150, 0.0), (200, 0.0), (250, 0.0), (200, 0.02)):
        sma = c.rolling(n).mean().iloc[-1]
        s = signal(c, n, band)
        run = int((s[::-1] == s.iloc[-1]).cumprod().sum())
        lines.append(f"| {n}{' banda ±2%' if band else ''} | {sma:.2f} | {c.iloc[-1]:.2f} | {c.iloc[-1] / sma - 1:+.2%} | "
                     f"{'SPXL (3x)' if s.iloc[-1] == 1 else 'USD / caución'} | {run} |")
    lines += ["", "Precios de SPY ajustados por dividendos (yfinance). La señal se recalcula cada día hábil."]
    with open(os.path.join(ROOT, "lev_rotation", "SENAL.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())
