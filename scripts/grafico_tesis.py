"""Curvas de las tesis de la ronda 4 desde un inicio común (2005-07) contra SPY, con costos IOL."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from bt import data, engine, tesis  # noqa: F401
from bt.strategies import REGISTRY as R

S = "2005-07-01"
costs = engine.Costs(per_side=engine.IOL_COST_PER_SIDE, slippage=0.002)
cases = [("SPY buy & hold", "buy_hold_spy", {}),
         ("Paridad de riesgo SPY+oro a vol del SPY", "rp_lev", {"tv": 0.19, "n": 126, "freq": "3M", "lmax": 1.5}),
         ("Paridad de riesgo SPY+oro (default 13%)", "rp_lev", R["rp_lev"]["default"]),
         ("Baja volatilidad, 8 de los 30", "lowvol", R["lowvol"]["default"]),
         ("Pánico VIX>=30 -> 1,5x por 6 meses", "dip_lev", R["dip_lev"]["default"]),
         ("Dual momentum GEM", "gem", R["gem"]["default"]),
         ("Volatility targeting", "voltarget", R["voltarget"]["default"])]
fig, ax = plt.subplots(2, 1, figsize=(11, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
for lab, name, p in cases:
    px = data.load(R[name]["tickers"] + ["CASH"])
    w = R[name]["fn"](px.slice(S) if name == "buy_hold_spy" else px, **p)
    eq = engine.run(name, w, px, costs, start=S, cash_ticker="CASH").equity
    lw = 2.4 if name in ("buy_hold_spy", "rp_lev") and "vol del SPY" in lab or name == "buy_hold_spy" else 1.2
    ax[0].plot(eq.index, eq, lw=lw, color="black" if name == "buy_hold_spy" else None, label=f"{lab}  ({(eq.iloc[-1])**(365.25/(eq.index[-1]-eq.index[0]).days)-1:.1%}/año)")
    ax[1].plot(eq.index, eq / eq.cummax() - 1, lw=0.9, color="black" if name == "buy_hold_spy" else None)
ax[0].set_yscale("log"); ax[0].legend(fontsize=8, loc="upper left"); ax[0].set_title("Ronda 4: tesis nuevas vs SPY, con costos IOL (desde jul-2005, USD)")
ax[0].axvline(pd.Timestamp("2015-01-01"), color="grey", ls="--", lw=0.8); ax[1].set_ylabel("caída"); ax[0].grid(alpha=.3); ax[1].grid(alpha=.3)
plt.tight_layout(); plt.savefig("results_tesis/curvas.png", dpi=130)
