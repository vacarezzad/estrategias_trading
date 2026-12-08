"""Fase 1.5, H2: rotación de ETFs con CEDEAR (sectores, growth/value, semis, núcleo-satélite, renta variable/fija).

Diferencias con rondas previas (sector_rotation, GEM de ronda 4): costos por tipo (ETF líquido ~0,8% por lado, no
1,14%), universos nuevos (SMH, growth/value, núcleo-satélite), fuerza relativa contra SPY como regla de entrada
(mantener el ETF solo si le gana al SPY; si no, SPY) y benchmarks QQQ y RSP además de SPY.
Renta fija: no hay CEDEAR de bonos del Tesoro -> IEF se prueba solo como referencia de investigación (no replicable);
la alternativa replicable es liquidez (caución/MM USD ~ T-bill − 1%).
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib  # noqa: E402

OUT = os.path.join(lib.RES, "etf_rotacion")
os.makedirs(OUT, exist_ok=True)
START, SPLIT = "2001-07-01", "2013-12-31"
UNIV = {
    "growth_value": ["IVW", "IVE"],
    "sectores_6+semis": ["XLK", "SMH", "XLF", "XLE", "XLV", "XLY", "XLP"],
    "amplio_12": ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "SMH", "QQQ", "IWM"],
    "spy_qqq_iwm_efa": ["SPY", "QQQ", "IWM", "EFA"],
}


def run(W, P, cash, scen="base", extra_cost=None):
    cv = costs.vector(P.columns, scen)
    if extra_cost is not None:
        cv = cv.combine_first(extra_cost)
        cv.update(extra_cost)
    return lib.backtest(W.reindex(columns=P.columns).fillna(0), P, cost=cv, start=START, cash_rate=cash)


def stats(bt, P, name, tag):
    r = bt.daily.loc[START:].iloc[1:]
    spy = P["SPY"].pct_change().reindex(r.index).fillna(0)
    row = {"estrategia": name, **tag}
    for lab, a, b in (("full", None, None), ("is", None, SPLIT), ("oos", SPLIT, None)):
        rr, ss = r.loc[a:b], spy.loc[a:b]
        m = lib.metrics(rr, ss)
        row.update({f"{lab}_cagr": m["cagr"], f"{lab}_exceso": m["exceso_cagr"], f"{lab}_sharpe": m["sharpe"],
                    f"{lab}_mdd": m["mdd"]})
        for t in ("QQQ", "RSP"):
            if lab == "full" and t in P:
                # período común: desde el primer precio del benchmark (RSP empieza en 2003-05)
                c0 = max(rr.index[0], P[t].first_valid_index() + pd.Timedelta(days=1))
                bt_r = P[t].pct_change().reindex(rr.loc[c0:].index).fillna(0)
                row[f"vs_{t}"] = lib.metrics(rr.loc[c0:])["cagr"] - lib.metrics(bt_r)["cagr"]
    m = lib.metrics(r, spy)
    row.update({"beta": m["beta"], "vol": m["vol"], "turnover": bt.turnover, "costo_anual": bt.cost_drag,
                **lib.rolling_win(r, spy, 10)})
    return row


def main():
    Pall = lib.px("adjclose")
    tick = sorted(set(sum(UNIV.values(), [])) | {"SPY", "IEF", "QQQ", "RSP"})
    P = Pall[tick]
    irx = lib.px("close")["^IRX"].reindex(P.index).ffill() / 100 / 252
    cash = (irx - 0.01 / 252).clip(lower=0).fillna(0)
    me = lib.month_ends(P.index)
    lp = np.log(P.reindex(me))
    moms = {"3m": lp - lp.shift(3), "6m": lp - lp.shift(6), "12m": lp - lp.shift(12),
            "12_1": lp.shift(1) - lp.shift(12), "mix_3_6_12": (lp - lp.shift(3) + lp - lp.shift(6) + lp - lp.shift(12)) / 3}
    rows = []
    rows.append(stats(run(pd.DataFrame({"SPY": 1.0}, index=me[:1]), P, cash), P, "SPY B&H", {"familia": "bench"}))
    for t in ("QQQ", "RSP"):
        t0 = me[me >= P[t].first_valid_index()][0]
        rows.append(stats(run(pd.DataFrame({t: 1.0}, index=[t0]), P, cash), P, f"{t} B&H (desde {t0:%Y-%m})",
                          {"familia": "bench"}))
    for (un, names), (ml, mom), k, every, regla in itertools.product(UNIV.items(), moms.items(), (1, 2, 3), (1, 3),
                                                                   ("relativo", "rs_vs_spy", "dual_cash", "nucleo50")):
        if k > len(names) - 1 and k > 1:
            continue
        dates = me[(me >= pd.Timestamp(START) - pd.Timedelta(days=40))][::every]
        W = pd.DataFrame(0.0, index=dates, columns=P.columns)
        for d in dates:
            s = mom.loc[d, names].dropna().sort_values(ascending=False)
            if s.empty:
                W.loc[d, "SPY"] = 1.0
                continue
            top = list(s.index[:k])
            if regla == "relativo":
                W.loc[d, top] = 1.0 / k
            elif regla == "rs_vs_spy":  # solo los que le ganan al SPY; el resto del peso en SPY
                sp = mom.loc[d, "SPY"]
                for t in top:
                    W.loc[d, t if s[t] > sp else "SPY"] += 1.0 / k
            elif regla == "dual_cash":  # momentum absoluto: si el retorno es < T-bill, liquidez
                for t in top:
                    if s[t] > 0:
                        W.loc[d, t] += 1.0 / k
            elif regla == "nucleo50":
                W.loc[d, "SPY"] += 0.5
                W.loc[d, top] += 0.5 / k
        bt = run(W, P, cash)
        rows.append(stats(bt, P, f"{un} {regla} top{k} {ml} c/{every}m",
                          {"familia": "rotacion", "universo": un, "regla": regla, "k": k, "mom": ml, "every": every}))
    # renta variable / renta fija (IEF solo referencia, no replicable)
    for ml, mom in moms.items():
        for alt in ("IEF", "cash"):
            W = pd.DataFrame(0.0, index=me[me >= pd.Timestamp(START) - pd.Timedelta(days=40)], columns=P.columns)
            for d in W.index:
                on = mom.loc[d, "SPY"] > (0 if alt == "cash" else mom.loc[d, "IEF"])
                if on:
                    W.loc[d, "SPY"] = 1.0
                elif alt == "IEF":
                    W.loc[d, "IEF"] = 1.0
            bt = run(W, P, cash, extra_cost=pd.Series({"IEF": costs.per_side("etf_liquido")}))
            rows.append(stats(bt, P, f"SPY vs {alt} ({ml})", {"familia": "rv_rf", "alt": alt, "mom": ml,
                                                            "replicable": alt == "cash"}))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("etf_rotacion", len(df) - 3)
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    df = main()
    print(df[df.familia == "bench"][["estrategia", "full_cagr", "full_sharpe", "full_mdd"]].round(3))
    r = df[df.familia == "rotacion"]
    print(r.groupby(["universo", "regla"])[["full_exceso", "oos_exceso", "vs_QQQ", "full_mdd", "turnover"]].median().round(3))
    print("% configs que baten SPY:", (r.full_exceso > 0).mean().round(3), "OOS:", (r.oos_exceso > 0).mean().round(3))
    print(r.sort_values("full_sharpe", ascending=False).head(10)[["estrategia", "full_cagr", "full_exceso", "is_exceso",
                                                                  "oos_exceso", "full_mdd", "vs_QQQ"]].round(3).to_string())
    print(df[df.familia == "rv_rf"][["estrategia", "full_cagr", "full_exceso", "oos_exceso", "full_mdd"]].round(3))
