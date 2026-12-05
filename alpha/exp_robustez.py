"""Etapa E: robustez del candidato "growth-trend con apalancamiento moderado" (GT-L).

1. Grilla de parámetros (media de desempleo, media de tendencia, L, exposición en riesgo) -> distribución.
2. Walk-forward: cada 5 años se eligen los parámetros con mejor Sharpe en la historia previa (expansiva) y se
   aplican los 5 años siguientes. Es la cifra honesta de "elegir y usar".
3. Bootstrap por bloques de la diferencia de CAGR vs mercado, test de diferencia de Sharpe (Memmel), Deflated Sharpe
   con todas las pruebas del proyecto.
4. Validación con instrumentos reales: SPY (1993+) y SPY 3x sintético desde SPY (1998+) y SPXL real (2009+).
5. Regímenes: décadas, crisis (1973-74, 1987, 2000-02, 2008-09, 2020, 2022).
"""
from __future__ import annotations

import itertools
import math
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402
from alpha.exp_apalancado import daily_data, simulate  # noqa: E402

OUT = os.path.join(lib.RES, "robustez")
os.makedirs(OUT, exist_ok=True)


def gt_signal(un_ma=12, tr_ma=10, mkt=None, unrate=None):
    lvl = (1 + mkt).cumprod()
    trend_up = lvl > lvl.rolling(tr_ma).mean()
    un = unrate.reindex(mkt.index).shift(1)
    un_up = un > un.rolling(un_ma).mean()
    return (~trend_up) & un_up


def exposure(off_sig, L, off):
    E = pd.Series(L, index=off_sig.index, dtype=float)
    E[off_sig.fillna(False)] = off
    return E


def memmel(r1, r2, rf=None):
    """Test de igualdad de Sharpe (Jobson-Korkie con corrección de Memmel 2003) sobre retornos en exceso de la tasa
    libre de riesgo. H0: SR1 = SR2; H1: SR1 > SR2. Devuelve z y p (una cola)."""
    a, b = r1.align(r2, join="inner")
    if rf is not None:
        f = rf.reindex(a.index).fillna(0)
        a, b = a - f, b - f
    s1, s2 = a.mean() / a.std(), b.mean() / b.std()
    rho = np.corrcoef(a, b)[0, 1]
    T = len(a)
    v = (2 - 2 * rho + 0.5 * (s1 ** 2 + s2 ** 2 - 2 * s1 * s2 * rho ** 2)) / T
    z = (s1 - s2) / math.sqrt(v)
    return z, 1 - stats.norm.cdf(z)


def main():
    m, r3, cash, rf = daily_data()
    ff = lib.french_main("F-F_Research_Data_Factors")
    mkt = ff["Mkt-RF"] + ff["RF"]
    unrate = lib.fred()["UNRATE"]
    start = "1955-01-01"
    bench = m.loc[start:]
    mb = (1 + bench).resample("ME").prod() - 1
    # 1) grilla
    rows = []
    cache = {}
    grid = list(itertools.product((6, 9, 12, 18), (6, 8, 10, 12), (1.25, 1.5, 1.75, 2.0), (0.0, 0.25, 0.5, 0.75)))
    for un_ma, tr_ma, L, off in grid:
        sig = gt_signal(un_ma, tr_ma, mkt, unrate)
        r, to = simulate(exposure(sig, L, off), m, r3, cash)
        r = r.loc[start:]
        mm = lib.metrics(r, bench, rf)
        row = {"un_ma": un_ma, "tr_ma": tr_ma, "L": L, "off": off, "cagr": mm["cagr"], "exceso": mm["exceso_cagr"],
               "sharpe": mm["sharpe"], "mdd": mm["mdd"], "turnover": to}
        for a, z in (("1955", "1979"), ("1980", "1999"), ("2000", "2026")):
            row[f"exc_{a}"] = lib.metrics(r.loc[a:z], bench.loc[a:z], rf)["exceso_cagr"]
        rows.append(row)
        cache[(un_ma, tr_ma, L, off)] = r
    g = pd.DataFrame(rows)
    g.to_csv(os.path.join(OUT, "grilla_gt.csv"), index=False)
    lib.count_trials("E_grilla_gt", len(grid))
    mk = lib.metrics(bench, None, rf)
    print(f"Mercado 1955-2026: CAGR {mk['cagr']:.2%} Sharpe {mk['sharpe']:.2f} MDD {mk['mdd']:.1%}")
    print(f"Grilla {len(g)}: bate al mercado {(g.exceso > 0).mean():.0%}; Sharpe > mercado {(g.sharpe > mk['sharpe']).mean():.0%}; "
          f"MDD mejor que mercado {(g.mdd > mk['mdd']).mean():.0%}; las 3 subperíodos > 0: {((g.exc_1955 > 0) & (g.exc_1980 > 0) & (g.exc_2000 > 0)).mean():.0%}")
    print(g.groupby("L")[["exceso", "sharpe", "mdd"]].median().round(3).to_string())
    print(g.groupby("off")[["exceso", "sharpe", "mdd"]].median().round(3).to_string())
    print(g.groupby(["un_ma"])[["exceso", "sharpe"]].median().round(3).to_string())
    print(g.groupby(["tr_ma"])[["exceso", "sharpe"]].median().round(3).to_string())
    # 2) walk-forward: re-elegir (un_ma, tr_ma) cada 5 años por Sharpe previo; L y off fijos por perfil de riesgo
    wf = {}
    for L, off in ((1.5, 0.5), (1.5, 0.25), (1.25, 0.5), (2.0, 0.5)):
        pieces = []
        chosen = []
        for y0 in range(1975, 2026, 5):
            best, bs = None, -9
            for un_ma, tr_ma in itertools.product((6, 9, 12, 18), (6, 8, 10, 12)):
                r = cache[(un_ma, tr_ma, L, off)].loc["1955":f"{y0 - 1}"]
                s = r.mean() / r.std()
                if s > bs:
                    bs, best = s, (un_ma, tr_ma)
            chosen.append((y0, best))
            pieces.append(cache[(best[0], best[1], L, off)].loc[f"{y0}":f"{y0 + 4}"])
        r = pd.concat(pieces)
        wf[(L, off)] = r
        mm = lib.metrics(r, bench.loc[r.index[0]:], rf)
        print(f"WF L{L} off{off} 1975-2026: CAGR {mm['cagr']:.2%} vs {mm['bench_cagr']:.2%}, Sharpe {mm['sharpe']:.2f}, "
              f"MDD {mm['mdd']:.1%}; elegidos {chosen}")
    # 3) estadística del candidato por defecto (parámetros de la literatura, no optimizados: 12m y 10m)
    rows = []
    for L, off in ((1.25, 0.5), (1.5, 0.5), (1.5, 0.25), (2.0, 0.5)):
        r = cache[(12, 10, L, off)]
        rm = (1 + r).resample("ME").prod() - 1
        z, p = memmel(rm, mb, (1 + rf).resample("ME").prod() - 1)
        bs = lib.block_bootstrap_excess(rm, mb, n_boot=3000, block=12)
        dsr = lib.deflated_sharpe(rm, lib.n_trials(), ppy=12)
        dsr_act = lib.deflated_sharpe(rm, lib.n_trials(), ppy=12, bench=mb, var_sr_annual=0.04)
        mm = lib.metrics(r, bench, rf)
        rows.append({"L": L, "off": off, "cagr": mm["cagr"], "mkt": mm["bench_cagr"], "sharpe": mm["sharpe"],
                     "mdd": mm["mdd"], "memmel_z": z, "memmel_p": p, **bs, "dsr_retorno": dsr["dsr"],
                     "ir_anual": dsr_act["sr_anual"], "dsr_activo": dsr_act["dsr"], "psr_activo": dsr_act["psr0"],
                     "n_trials": dsr["n_trials"], "nw_t_activo": lib.nw_tstat(rm - mb, 12)})
    st = pd.DataFrame(rows)
    st.to_csv(os.path.join(OUT, "estadistica_gt.csv"), index=False)
    print(st.round(3).to_string())
    # 5) crisis
    crisis = {"1973-74": ("1973-01", "1974-12"), "1987": ("1987-08", "1987-12"), "2000-02": ("2000-03", "2002-10"),
              "2007-09": ("2007-10", "2009-03"), "2020": ("2020-02", "2020-04"), "2022": ("2022-01", "2022-10"),
              "recuperación 2009-13": ("2009-03", "2013-12"), "estanflación 1977-81": ("1977-01", "1981-12")}
    cr = []
    for k, (a, z) in crisis.items():
        row = {"periodo": k, "mercado": (1 + bench.loc[a:z]).prod() - 1}
        for L, off in ((1.5, 0.5), (2.0, 0.5)):
            row[f"GT_L{L}_off{off}"] = (1 + cache[(12, 10, L, off)].loc[a:z]).prod() - 1
        row["fijo_1.5x"] = None
        cr.append(row)
    r_fix, _ = simulate(pd.Series(1.5, index=mkt.index), m, r3, cash)
    for row, (k, (a, z)) in zip(cr, crisis.items()):
        row["fijo_1.5x"] = (1 + r_fix.loc[a:z]).prod() - 1
    cr = pd.DataFrame(cr)
    cr.to_csv(os.path.join(OUT, "crisis_gt.csv"), index=False)
    print(cr.round(3).to_string())
    # décadas
    dec = []
    r = cache[(12, 10, 1.5, 0.5)]
    for y in range(1955, 2026, 10):
        a, z = str(y), str(min(y + 9, 2026))
        x = lib.metrics(r.loc[a:z], bench.loc[a:z], rf)
        dec.append({"decada": f"{a}-{z}", "cagr": x["cagr"], "mkt": x["bench_cagr"], "exceso": x["exceso_cagr"],
                    "mdd": x["mdd"], "mkt_mdd": lib.metrics(bench.loc[a:z], None, rf)["mdd"]})
    dec = pd.DataFrame(dec)
    dec.to_csv(os.path.join(OUT, "decadas_gt.csv"), index=False)
    print(dec.round(3).to_string())
    pd.DataFrame({f"GT_{k[0]}_{k[1]}_L{k[2]}_off{k[3]}": cache[k] for k in [(12, 10, 1.5, 0.5), (12, 10, 2.0, 0.5),
                                                                                (12, 10, 1.25, 0.5)]}
                 ).assign(mercado=bench).to_parquet(os.path.join(OUT, "series_gt_diarias.parquet"))


if __name__ == "__main__":
    main()
