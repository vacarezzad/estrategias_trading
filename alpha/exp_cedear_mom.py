"""Fase 1.5, H1: momentum cross-sectional en el universo CEDEAR, con el sesgo de supervivencia medido.

Universos:
  U1 = S&P 500 point-in-time ∩ CEDEARs actuales (sobrevivientes: ver AUDITORIA A1).
  U2 = todos los CEDEARs actuales con 1 año de historia (sin filtro PIT: máximo sesgo, solo referencia).
Escalera de sesgo: RSP (real, con deslistadas) -> EW S&P PIT con precios -> EW U1 -> EW U2.
La ventaja de la SEÑAL se mide contra el EW del mismo universo (neutraliza el sesgo del universo, no el de
interacción). Costos base por ticker (alpha/costs.py); los mejores se re-corren en optimista/conservador.
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "cedear_mom")
os.makedirs(OUT, exist_ok=True)
START, SPLIT = "2001-01-01", "2013-12-31"
XL = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"]


def universes(S):
    P = S["P"]
    me = S["me"]
    ced = sorted(c for c in lib.cedear_list() if c in P.columns and c not in costs.ETF_LIQUIDOS
                 and c not in costs.ILIQUIDOS_FORZADOS and not c.startswith("^"))
    hist = P[ced].notna().rolling(252, min_periods=1).sum().reindex(me) >= 240
    alive = P[ced].reindex(me).notna()
    u2 = (hist & alive)
    u1 = S["elig_ced"]
    return u1, u2, ced


def signals(S, cols):
    P = S["P"][cols].where(S["P"][cols] > 0)
    me = S["me"]
    lp = np.log(P)
    sig = {
        "mom3": (lp - lp.shift(63)).reindex(me),
        "mom6": (lp - lp.shift(126)).reindex(me),
        "mom9": (lp - lp.shift(189)).reindex(me),
        "mom12": (lp - lp.shift(252)).reindex(me),
        "mom12_1": (lp.shift(21) - lp.shift(252)).reindex(me),
        "high52": (P / P.rolling(252, min_periods=200).max()).reindex(me),
    }
    vol = (P.pct_change(fill_method=None).rolling(252, min_periods=200).std() * np.sqrt(252)).reindex(me)
    sig["mom_volscaled"] = sig["mom12_1"] / vol
    sig["mom_lowvol"] = sig["mom12_1"].rank(axis=1, pct=True) + (-vol).rank(axis=1, pct=True)
    # fuerza relativa contra el sector (GICS actual; ETF sectorial)
    g = pd.read_csv(os.path.join(lib.DATA, "sp500_gics_actual.csv"))
    from alpha.exp_sector_mom import GICS2XL
    gm = dict(zip(g.Symbol.str.replace(".", "-"), g["GICS Sector"].map(GICS2XL)))
    lx = np.log(S["P"][XL])
    smom = (lx.shift(21) - lx.shift(252)).reindex(me)
    rs = sig["mom12_1"].copy()
    for c in cols:
        x = gm.get(c)
        if x is None:
            rs[c] = np.nan
            continue
        if x in ("XLC", "XLRE"):
            alt = "XLK" if x == "XLC" else "XLF"
            ref = smom[x].fillna(smom[alt])
        else:
            ref = smom[x]
        rs[c] = sig["mom12_1"][c] - ref
    sig["rs_sector"] = rs
    return sig, vol


def run(score, el, k, every, weight, S, cols, cvec, vol, start=START):
    dates = lib.rebal_dates(S["me"], every)
    dates = dates[dates >= pd.Timestamp(start) - pd.Timedelta(days=40)]
    W = lib.topk_with_buffer(score.reindex(columns=cols), dates, k, k // 2, el.reindex(columns=cols).fillna(False),
                             weight, 1 / vol if weight == "invvol" else None)
    return lib.backtest(W, S["P"][cols], cost=cvec, start=start, cash_rate=S["cash"])


def ew(el, S, cols, cvec, start=START):
    dates = lib.rebal_dates(S["me"], 1)
    W = el.reindex(index=dates, columns=cols).fillna(False).astype(float)
    W = W.div(W.sum(axis=1), axis=0).fillna(0)
    return lib.backtest(W, S["P"][cols], cost=cvec, start=start, cash_rate=S["cash"])


def stats(bt, S, ref, label):
    out = {}
    spy = S["spy"].pct_change()
    for lab, a, b in (("full", START, None), ("is", START, SPLIT), ("oos", SPLIT, None)):
        r = bt.daily.loc[a:b].iloc[1:]
        m = lib.metrics(r, spy.reindex(r.index).fillna(0), S["cash"].reindex(r.index))
        rr = ref.loc[r.index]
        out.update({f"{lab}_cagr": m["cagr"], f"{lab}_spy_cagr": m["bench_cagr"], f"{lab}_sharpe": m["sharpe"],
                    f"{lab}_mdd": m["mdd"], f"{lab}_vs_ew": m["cagr"] - lib.metrics(rr)["cagr"]})
    out["turnover"] = bt.turnover
    out["costo_anual"] = bt.cost_drag
    return out


def main():
    S = se.setup()
    u1, u2, ced = universes(S)
    cols = sorted(set(S["cols"]) | set(ced))
    cvec = costs.vector(cols, "base")
    P = S["P"]
    # escalera de sesgo
    ladder = []
    spy = S["spy"].pct_change()
    for name, el in (("EW S&P PIT con precios", S["elig"]), ("EW U1 (S&P PIT ∩ CEDEAR)", u1),
                     ("EW U2 (todos los CEDEARs actuales)", u2)):
        b = ew(el, S, cols, cvec, "2003-05-01")
        ladder.append({"universo": name, "cagr_2003": lib.metrics(b.daily.loc["2003-05-02":])["cagr"]})
    for t in ("RSP", "SPY", "QQQ"):
        ladder.append({"universo": f"{t} (real)", "cagr_2003": lib.metrics(P[t].pct_change().loc["2003-05-02":])["cagr"]})
    pd.DataFrame(ladder).to_csv(os.path.join(OUT, "escalera_sesgo.csv"), index=False)
    print(pd.DataFrame(ladder).round(4).to_string())
    sig, vol = signals(S, cols)
    refs = {"U1": ew(u1, S, cols, cvec).daily, "U2": ew(u2, S, cols, cvec).daily}
    rows = []
    grid = list(itertools.product(["U1", "U2"], list(sig), [5, 10, 15, 20], [1, 3, 6], ["equal", "invvol", "score"]))
    for i, (un, sname, k, every, weight) in enumerate(grid):
        el = u1 if un == "U1" else u2
        bt = run(sig[sname], el, k, every, weight, S, cols, cvec, vol)
        rows.append({"universo": un, "senal": sname, "k": k, "every": every, "peso": weight,
                     **stats(bt, S, refs[un], un)})
        if i % 50 == 0:
            print(i, len(grid), rows[-1]["universo"], sname, k, every, weight, round(rows[-1]["full_cagr"], 3), flush=True)
            pd.DataFrame(rows).to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    g = pd.DataFrame(rows)
    for un in ("U1", "U2"):
        g.loc[g.universo == un, "ew_full_cagr"] = lib.metrics(refs[un].loc[START:].iloc[1:])["cagr"]
    g.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("cedear_mom", len(g))
    return g


if __name__ == "__main__":
    g = main()
    print(g.groupby(["universo", "senal"])[["full_cagr", "full_vs_ew", "oos_vs_ew", "full_mdd"]].median().round(3))
