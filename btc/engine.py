"""Simulador de trades para BTC con SL/TP intrabarra, trailing stop, apalancamiento y long/short.

Reglas (conservadoras):
- La señal se calcula al cierre de t; se entra a la APERTURA de t+1.
- Stop y take se fijan al entrar, en múltiplos de ATR diario medido en t.
- Dentro de una barra, si se tocan stop y take, se asume que se tocó primero el STOP.
- Si la apertura salta más allá del stop (gap), se ejecuta a la apertura.
- Trailing (chandelier): el stop sube (baja en cortos) a máx_desde_entrada - trail·ATR; solo se mueve a favor.
- Break-even: con ganancia >= be_r·R, el stop pasa al precio de entrada.
- Salida por señal opuesta (a la apertura siguiente) y por máximo de barras.
- Costos: comisión+slippage por lado sobre el nocional (= equity·apalancamiento). Funding de perpetuos por
  barra: los largos pagan la tasa, los cortos la cobran.
- Liquidación: si la pérdida en una barra llega a 1/apalancamiento (menos 0,5% de margen de mantenimiento),
  la operación se cierra con pérdida total del margen.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit


@njit(cache=True)
def simulate(o, h, l, c, sig, a, funding_bar, sl_k, tp_k, trail_k, be_r, levs, c_in, c_tp, c_out, max_bars, exit_on_flat):
    n = len(o)
    eq = np.ones(n)
    pos_arr = np.zeros(n)
    # registro de trades: entrada_idx, salida_idx, dir, ret_sobre_equity, R_multiple
    tr = np.zeros((n, 5))
    nt = 0
    E = 1.0
    pos = 0
    entry = 0.0
    stop = 0.0
    take = 0.0
    risk = 0.0
    ext = 0.0
    eidx = 0
    E_entry = 1.0
    L = 1.0
    for t in range(1, n):
        # 1) ejecutar órdenes a la apertura de t según la señal de t-1
        s = sig[t - 1]
        if pos != 0:
            close_now = False
            if s == -pos:
                close_now = True
            elif exit_on_flat and s == 0:
                close_now = True
            elif t - eidx >= max_bars:
                close_now = True
            if close_now:
                px = o[t]
                r = pos * (px / c[t - 1] - 1.0) * L
                E = E * (1.0 + r) * (1.0 - c_out * L)
                tr[nt, 0] = eidx
                tr[nt, 1] = t
                tr[nt, 2] = pos
                tr[nt, 3] = E / E_entry - 1.0
                tr[nt, 4] = pos * (px - entry) / risk if risk > 0 else 0.0
                nt += 1
                pos = 0
        if pos == 0 and s != 0 and not np.isnan(a[t - 1]) and a[t - 1] > 0:
            pos = int(s)
            L = levs[t - 1]
            entry = o[t]
            risk = sl_k * a[t - 1]
            stop = entry - pos * risk
            take = entry + pos * tp_k * a[t - 1] if tp_k > 0 else np.nan
            ext = entry
            eidx = t
            E_entry = E
            E = E * (1.0 - c_in * L)
            ref = entry
        else:
            ref = c[t - 1]
        # 2) evolución intrabarra
        if pos != 0:
            exit_px = np.nan
            is_tp = False
            if pos == 1:
                if o[t] <= stop and t > eidx:
                    exit_px = o[t]
                elif l[t] <= stop:
                    exit_px = stop
                elif tp_k > 0 and h[t] >= take:
                    exit_px = take
                    is_tp = True
            else:
                if o[t] >= stop and t > eidx:
                    exit_px = o[t]
                elif h[t] >= stop:
                    exit_px = stop
                elif tp_k > 0 and l[t] <= take:
                    exit_px = take
                    is_tp = True
            # liquidación (peor precio de la barra antes del stop)
            worst = l[t] if pos == 1 else h[t]
            adverse = -pos * (worst / ref - 1.0)
            liq = adverse * L >= 0.995 and (np.isnan(exit_px) or -pos * (exit_px / ref - 1.0) * L >= 0.995)
            if liq:
                E = E * 0.0 + 1e-9
                tr[nt, 0] = eidx
                tr[nt, 1] = t
                tr[nt, 2] = pos
                tr[nt, 3] = -1.0
                tr[nt, 4] = -99.0
                nt += 1
                pos = 0
            elif not np.isnan(exit_px):
                r = pos * (exit_px / ref - 1.0) * L
                E = E * (1.0 + r) * (1.0 - (c_tp if is_tp else c_out) * L)
                tr[nt, 0] = eidx
                tr[nt, 1] = t
                tr[nt, 2] = pos
                tr[nt, 3] = E / E_entry - 1.0
                tr[nt, 4] = pos * (exit_px - entry) / risk
                nt += 1
                pos = 0
            else:
                r = pos * (c[t] / ref - 1.0) * L
                E = E * (1.0 + r) - pos * funding_bar[t] * L * E
                # actualizar trailing / break-even con el cierre
                if pos == 1:
                    ext = max(ext, h[t])
                    if trail_k > 0:
                        stop = max(stop, ext - trail_k * a[t])
                    if be_r > 0 and c[t] - entry >= be_r * risk:
                        stop = max(stop, entry)
                else:
                    ext = min(ext, l[t])
                    if trail_k > 0:
                        stop = min(stop, ext + trail_k * a[t])
                    if be_r > 0 and entry - c[t] >= be_r * risk:
                        stop = min(stop, entry)
        eq[t] = E
        pos_arr[t] = pos
        if E <= 1e-8:
            for k in range(t, n):
                eq[k] = E
            break
    return eq, pos_arr, tr[:nt]


def run(df: pd.DataFrame, sig: pd.Series, atr_d: pd.Series, funding_bar: pd.Series, *, sl=2.0, tp=0.0,
        trail=0.0, be=0.0, lev=1.0, cost=0.001, max_days=60, bpd=1, exit_on_flat=False, maker=None):
    """maker=None: `cost` en todo. maker=(c_maker, c_taker): entradas y TP con órdenes límite, stops/salidas taker."""
    c_in, c_tp, c_out = (cost, cost, cost) if maker is None else (maker[0], maker[0], maker[1])
    s = sig.reindex(df.index).fillna(0).values.astype(np.float64)
    eq, pos, tr = simulate(df["Open"].values, df["High"].values, df["Low"].values, df["Close"].values, s,
                           atr_d.reindex(df.index).values.astype(np.float64),
                           funding_bar.reindex(df.index).fillna(0).values.astype(np.float64),
                           float(sl), float(tp), float(trail), float(be),
                           (lev.reindex(df.index).fillna(1.0).values.astype(np.float64) if isinstance(lev, pd.Series)
                            else np.full(len(df), float(lev))), float(c_in), float(c_tp), float(c_out),
                           int(max_days * bpd), bool(exit_on_flat))
    trades = pd.DataFrame(tr, columns=["i_in", "i_out", "dir", "ret", "R"])
    if len(trades):
        trades["entrada"] = df.index[trades["i_in"].astype(int)]
        trades["salida"] = df.index[trades["i_out"].astype(int)]
    return pd.Series(eq, df.index), pd.Series(pos, df.index), trades


def metrics(eq: pd.Series, pos: pd.Series, trades: pd.DataFrame, bpd: int) -> dict:
    eq = eq[eq.index >= eq.index[0]]
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    r = eq.pct_change().dropna()
    ann = 365 * bpd
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if yrs > 0 and eq.iloc[-1] > 0 else -1.0
    sharpe = r.mean() / r.std() * np.sqrt(ann) if r.std() > 0 else np.nan
    mdd = (eq / eq.cummax() - 1).min()
    out = {"cagr": cagr, "sharpe": sharpe, "max_dd": mdd, "calmar": cagr / abs(mdd) if mdd < 0 else np.nan,
           "exposicion": float((pos != 0).mean()), "trades_año": len(trades) / yrs if yrs > 0 else np.nan}
    if len(trades):
        w = trades["ret"] > 0
        gw, gl = trades.loc[w, "ret"].sum(), -trades.loc[~w, "ret"].sum()
        out.update({
            "win_rate": float(w.mean()),
            "payoff": trades.loc[w, "ret"].mean() / -trades.loc[~w, "ret"].mean() if (~w).any() and w.any() else np.nan,
            "profit_factor": gw / gl if gl > 0 else np.nan,
            "R_medio": float(trades["R"].clip(lower=-5).mean()),
            "R_ganadores": float(trades.loc[w, "R"].mean()) if w.any() else np.nan,
            "dias_prom": float((trades["i_out"] - trades["i_in"]).mean() / bpd),
            "pct_cortos": float((trades["dir"] < 0).mean()),
            "liquidaciones": int((trades["R"] <= -99).sum()),
        })
    return out
