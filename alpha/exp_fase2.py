"""Fase 2: resultados recalculados de las estrategias congeladas (alpha/fase2_spec.py) con inferencia corregida.

Períodos (sin llamar SPY a la serie CRSP):
  P1  1955-01 → 1992-12  Mercado EE.UU. CRSP (ponderado por capitalización); 3x SINTÉTICO del CRSP.
  P2  1993-02 → 2008-10  SPY real; 3x SINTÉTICO del SPY (3r − 2rf − 2,2% anual).
  P3  2008-11 → 2026-11  SPY real; SPXL REAL.
  P23 1993-02 → 2026-11  SPY real (3x sintético hasta 2008-10, real después).
  SIM 1955-01 → 2026-11  simulación encadenada P1+P23 (solo referencia).
Benchmarks por período: Buy & Hold del índice del período, exposición media constante, beta equivalente y
volatilidad equivalente (todos con el mismo motor, costos y liquidez).
Inferencia: alpha/inference.py (nula impuesta, IC del diferencial de CAGR, bloques 6/12/24/36, Romano-Wolf,
Reality Check y SPA sobre la familia de exposición de la que se seleccionaron las reglas).
Desempleo: serie revisada actual (por defecto) y, si existe alpha/data/pit/, vintages point-in-time.
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import costs, inference as inf, lib  # noqa: E402
from alpha import fase2_spec as spec  # noqa: E402
from alpha.exp_apalancado import simulate  # noqa: E402

OUT = os.path.join(lib.RES, "fase2")
os.makedirs(OUT, exist_ok=True)
FEE3 = 0.022
PERIODS = {
    "P1 1955-1992 CRSP (3x sintético)": ("1955-01-01", "1992-12-31"),
    "P2 1993-2008 SPY real (3x sintético)": ("1993-02-01", "2008-10-31"),
    "P3 2008-2026 SPY + SPXL reales": ("2008-11-01", "2026-11-30"),
    "P23 1993-2026 SPY real": ("1993-02-01", "2026-11-30"),
    "SIM 1955-2026 encadenada": ("1955-01-01", "2026-11-30"),
}


def spy_spxl_daily():
    f = os.path.join(lib.DATA, "cedear", "yf_daily.parquet")
    if os.path.exists(f):
        d = pd.read_parquet(f)
        spy, spxl = d[("Adj Close", "SPY")].dropna(), d[("Adj Close", "SPXL")].dropna()
    else:  # sin la descarga nueva: SPY desde 1995
        P = lib.px("adjclose")
        spy, spxl = P["SPY"].dropna(), P["SPXL"].dropna()
    spy.index = pd.to_datetime(spy.index).tz_localize(None)
    spxl.index = pd.to_datetime(spxl.index).tz_localize(None)
    return spy, spxl


def unrate(pit: bool = False) -> pd.Series:
    """Desempleo conocido a cada fin de mes. Revisado: dato de t−1. PIT: vintage disponible a fin de t."""
    if pit:
        from alpha import pit_unrate
        s = pit_unrate.known_at_month_end()
        if s is not None:
            return s
    u = lib.fred()["UNRATE"].dropna()
    u.index = u.index.to_period("M").to_timestamp("M")
    return u.shift(1)


def build_inputs():
    """Serie diaria encadenada: CRSP hasta 1993-01, SPY después; 3x sintético o SPXL real; liquidez."""
    d = lib.french_main("F-F_Research_Data_Factors_daily")
    crsp = d["Mkt-RF"] + d["RF"]
    spy, spxl = spy_spxl_daily()
    r_spy = spy.pct_change().dropna()
    irx = lib.px("close")["^IRX"].dropna() / 100 / 252
    irx.index = pd.to_datetime(irx.index)
    idx = crsp.loc[:"1993-01-31"].index.union(r_spy.loc["1993-02-01":].index)
    rf = d["RF"].reindex(idx)
    rf = rf.fillna(irx.reindex(idx).ffill()).fillna(0)
    m = pd.concat([crsp.loc[:"1993-01-31"], r_spy.loc["1993-02-01":]]).reindex(idx).fillna(0)
    r3 = 3 * m - 2 * rf - FEE3 / 252
    r_spxl = spxl.pct_change().reindex(idx)
    first3 = spxl.index[0]
    r3 = r3.where(r3.index <= first3, r_spxl).fillna(0)
    cash = (rf - 0.01 / 252).clip(lower=0)
    level = (1 + m).cumprod().resample("ME").last()
    return m, r3, cash, rf, level


def cost_pair(scen):
    return (costs.per_side("etf_liquido", scen), costs.per_side("iliquido", scen))


def gt_family(level, un):
    """Familia de exposición de la que salieron las reglas (grilla GT 256 + pánico 32), para Reality Check/SPA."""
    fam = {}
    trend_ok = {k: level > level.rolling(k).mean() for k in (6, 8, 10, 12)}
    emp_bad = {k: un > un.rolling(k).mean() for k in (6, 9, 12, 18)}
    for ue, tr, L, off in itertools.product((6, 9, 12, 18), (6, 8, 10, 12), (1.25, 1.5, 1.75, 2.0),
                                            (0.0, 0.25, 0.5, 0.75)):
        e = pd.Series(L, index=level.index)
        e[(~trend_ok[tr]) & emp_bad[ue].reindex(level.index).fillna(False)] = off
        fam[f"GT u{ue} t{tr} L{L} off{off}"] = e
    dd = level / level.cummax() - 1
    emp_ok = un.reindex(level.index) <= un.reindex(level.index).rolling(12).mean()
    for th, H, add in itertools.product((0.10, 0.15, 0.20, 0.25), (6, 12, 18, 24), (0.5, 1.0)):
        on = ((dd <= -th) & emp_ok).astype(float).rolling(H, min_periods=1).max().astype(bool)
        e = pd.Series(1.0, index=level.index)
        e[on] = 1 + add
        fam[f"Pánico {th} {H}m +{add}"] = e
    return fam


def run(pit=False, scen="base", n_boot=5000):
    m, r3, cash, rf, level = build_inputs()
    un = unrate(False)
    eo = None
    if pit:
        from alpha import pit_unrate
        eo = pit_unrate.emp_ok_pit(level.index)
    S = spec.signals(level, un.reindex(level.index), eo)
    E = spec.exposures(S)
    c = cost_pair(scen)
    r3s = r3 - costs.FIN_EXTRA_3X[scen] / 252
    sims = {k: simulate(E[k], m, r3s, cash, cost=c)[0] for k in E.columns}
    rows, tests, rw_rows = [], [], []
    for plabel, (a, z) in PERIODS.items():
        bh = m.loc[a:z]
        bhm = inf.monthly(bh)
        mb = lib.metrics(bh, None, rf.loc[a:z])
        R_bench = {}
        for k in E.columns:
            out = sims[k].loc[a:z]
            mt = lib.metrics(out, bh, rf.loc[a:z])
            em = E[k].loc[a:z].mean()
            volr = mt["vol"] / mb["vol"]
            bms = {"B&H": bh}
            for bn, lev in (("Exposición constante", em), ("Beta equivalente", mt["beta"]), ("Vol. equivalente", volr)):
                bms[bn] = simulate(pd.Series(lev, index=E.index), m, r3s, cash, cost=c)[0].loc[a:z]
            row = {"periodo": plabel, "escenario": scen, "desempleo": "PIT" if pit else "revisado", "estrategia": k,
                   "expo_media": em, "beta": mt["beta"], "cagr": mt["cagr"], "vol": mt["vol"], "sharpe": mt["sharpe"],
                   "mdd": mt["mdd"], "bh_cagr": mb["cagr"], "bh_mdd": mb["mdd"], "bh_sharpe": mb["sharpe"]}
            om = inf.monthly(out)
            for bn, b in bms.items():
                bm_ = inf.monthly(b)
                R_bench.setdefault(bn, {})[k] = bm_
                mbn = lib.metrics(b, None, rf.loc[a:z])
                row[f"{bn}|cagr"] = mbn["cagr"]
                row[f"{bn}|mdd"] = mbn["mdd"]
                for blk in inf.BLOCKS:
                    t = inf.cagr_diff_test(om, bm_, block=blk, n_boot=n_boot)
                    tests.append({"periodo": plabel, "escenario": scen, "desempleo": row["desempleo"],
                                  "estrategia": k, "benchmark": bn, **t})
            for y in (5, 10, 20):
                s0 = out.index[-1] - pd.DateOffset(years=y)
                if out.index[0] <= s0:
                    row[f"exc_{y}a_vs_bh"] = lib.metrics(out.loc[s0:])["cagr"] - lib.metrics(bh.loc[s0:])["cagr"]
            row.update(lib.rolling_win(out, bh, 10))
            rows.append(row)
        # Romano-Wolf entre las 4 estrategias congeladas, por benchmark
        R = pd.DataFrame({k: inf.monthly(sims[k].loc[a:z]) for k in E.columns})
        for bn in ("B&H", "Exposición constante", "Beta equivalente", "Vol. equivalente"):
            B = pd.DataFrame(R_bench[bn])
            for blk in (12, 24):
                rc = inf.reality_check(R, B if bn != "B&H" else bhm, block=blk, n_boot=n_boot)
                for _, rr in rc.iterrows():
                    rw_rows.append({"periodo": plabel, "escenario": scen, "desempleo": "PIT" if pit else "revisado",
                                    "benchmark": bn, "bloque": blk, **rr.to_dict(),
                                    "p_rc_mejor": rc.attrs["p_reality_check"], "p_spa_mejor": rc.attrs["p_spa"]})
    return pd.DataFrame(rows), pd.DataFrame(tests), pd.DataFrame(rw_rows), (m, r3s, cash, level, un, c)


def family_check(ctx, n_boot=3000):
    """Reality Check / SPA sobre la familia completa (288 reglas) vs B&H: corrige por haber elegido la mejor."""
    m, r3s, cash, level, un, c = ctx
    fam = gt_family(level, un.reindex(level.index))
    out = []
    sims = {k: simulate(e, m, r3s, cash, cost=c)[0] for k, e in fam.items()}
    for plabel in ("P1 1955-1992 CRSP (3x sintético)", "P23 1993-2026 SPY real", "SIM 1955-2026 encadenada"):
        a, z = PERIODS[plabel]
        R = pd.DataFrame({k: inf.monthly(s.loc[a:z]) for k, s in sims.items()})
        bh = inf.monthly(m.loc[a:z])
        for blk in (12, 24):
            rc = inf.reality_check(R, bh, block=blk, n_boot=n_boot)
            best = rc.sort_values("t_obs", ascending=False).iloc[0]
            for name in ("GT u12 t10 L1.5 off0.5", "Pánico 0.15 12m +0.5"):
                r_ = rc[rc.estrategia == name].iloc[0]
                out.append({"periodo": plabel, "bloque": blk, "regla": name, "K": rc.attrs["K"],
                            "p_individual": r_.p_individual, "p_romano_wolf": r_.p_romano_wolf,
                            "p_rc_mejor": rc.attrs["p_reality_check"], "p_spa_mejor": rc.attrs["p_spa"],
                            "mejor": best.estrategia, "t_mejor": best.t_obs})
    return pd.DataFrame(out)


def family_check_cte(ctx, n_boot=3000):
    """Reality Check / SPA / Romano-Wolf de la familia (288 reglas), cada una contra SU exposición media constante
    en el período: corrige la selección y aísla el timing del efecto del apalancamiento."""
    m, r3s, cash, level, un, c = ctx
    fam = gt_family(level, un.reindex(level.index))
    sims = {k: simulate(e, m, r3s, cash, cost=c)[0] for k, e in fam.items()}
    cache = {}

    def cte(lev):
        key = round(float(lev), 3)
        if key not in cache:
            cache[key] = simulate(pd.Series(key, index=level.index), m, r3s, cash, cost=c)[0]
        return cache[key]

    out = []
    for plabel in ("P1 1955-1992 CRSP (3x sintético)", "P2 1993-2008 SPY real (3x sintético)",
                   "P3 2008-2026 SPY + SPXL reales", "P23 1993-2026 SPY real", "SIM 1955-2026 encadenada"):
        a, z = PERIODS[plabel]
        R = pd.DataFrame({k: inf.monthly(s.loc[a:z]) for k, s in sims.items()})
        B = pd.DataFrame({k: inf.monthly(cte(fam[k].loc[a:z].mean()).loc[a:z]) for k in sims})
        for blk in (12, 24):
            rc = inf.reality_check(R, B, block=blk, n_boot=n_boot)
            best = rc.sort_values("t_obs", ascending=False).iloc[0]
            for name in ("GT u12 t10 L1.5 off0.5", "Pánico 0.15 12m +0.5"):
                r_ = rc[rc.estrategia == name].iloc[0]
                out.append({"periodo": plabel, "bloque": blk, "regla": name, "K": rc.attrs["K"], "t_obs": r_.t_obs,
                            "p_individual": r_.p_individual, "p_romano_wolf": r_.p_romano_wolf,
                            "p_rc_mejor": rc.attrs["p_reality_check"], "p_spa_mejor": rc.attrs["p_spa"],
                            "mejor": best.estrategia, "t_mejor": best.t_obs,
                            "frac_reglas_t_pos": float((rc.t_obs > 0).mean())})
    return pd.DataFrame(out)


def main():
    res, tests, rw, ctx = [], [], [], None
    for scen in ("base", "conservador"):
        a, b, c, ctx_ = run(False, scen)
        res.append(a); tests.append(b); rw.append(c)
        if scen == "base":
            ctx = ctx_
    pit_dir = os.path.join(lib.DATA, "pit")
    if os.path.isdir(pit_dir) and os.listdir(pit_dir):
        a, b, c, _ = run(True, "base")
        res.append(a); tests.append(b); rw.append(c)
    R, T, W = pd.concat(res), pd.concat(tests), pd.concat(rw)
    R.to_csv(os.path.join(OUT, "resultados.csv"), index=False)
    T.to_csv(os.path.join(OUT, "tests_cagr.csv"), index=False)
    W.to_csv(os.path.join(OUT, "romano_wolf.csv"), index=False)
    F = family_check(ctx)
    F.to_csv(os.path.join(OUT, "reality_check_familia.csv"), index=False)
    F2 = family_check_cte(ctx)
    F2.to_csv(os.path.join(OUT, "reality_check_familia_vs_cte.csv"), index=False)
    lib.count_trials("fase2_congeladas", 0)  # sin nuevas configuraciones: solo re-evaluación
    return R, T, W, F


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    R, T, W, F = main()
    print(R[R.escenario == "base"][["periodo", "estrategia", "cagr", "bh_cagr", "Exposición constante|cagr", "mdd",
                                    "bh_mdd"]].round(3).to_string())
    t = T[(T.escenario == "base") & (T.desempleo == "revisado")]
    print(t.pivot_table(index=["periodo", "estrategia", "benchmark"], columns="bloque", values="p_h0").round(3).to_string())
    print(F.round(3).to_string())
