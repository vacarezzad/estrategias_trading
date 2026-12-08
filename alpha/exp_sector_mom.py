"""Etapa E (pedido de Diego): momentum de acciones dentro del sector con mejores resultados, solo CEDEARs.

Sector point-in-time: cada fin de mes, cada acción se asigna al Select Sector SPDR (XL*) con el que más correlaciona
su retorno en exceso del SPY en los últimos 252 días (no usa información futura).
Sector líder: (a) momentum del ETF sectorial, (b) crecimiento interanual de la ganancia neta TTM agregada del sector
(EDGAR point-in-time, 2011+), (c) mezcla de ambos. Dentro de los sectores líderes se eligen las k acciones con más
momentum. Universo: S&P 500 histórico ∩ CEDEARs disponibles hoy (tiene sesgo de supervivencia: ver README).
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib, stock_engine as se  # noqa: E402

OUT = os.path.join(lib.RES, "sector_mom")
XL = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"]


GICS2XL = {"Information Technology": "XLK", "Financials": "XLF", "Energy": "XLE", "Health Care": "XLV",
           "Industrials": "XLI", "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Utilities": "XLU",
           "Materials": "XLB", "Real Estate": "XLRE", "Communication Services": "XLC"}


def sector_map(S) -> pd.DataFrame:
    """GICS oficial (lista actual del S&P 500) para quienes están hoy; antes de que existan XLC (2018-06) y XLRE
    (2015-10) se usan XLK y XLF, que era su clasificación GICS de entonces. Para ex miembros sin GICS: el XL* con
    mayor correlación de retornos diarios (crudos) en 252 días."""
    g = pd.read_csv(os.path.join(lib.DATA, "sp500_gics_actual.csv"))
    gics = dict(zip(g.Symbol.str.replace(".", "-"), g["GICS Sector"].map(GICS2XL)))
    corr = _corr_map(S)
    out = corr.copy()
    for t in out.columns:
        if t in gics:
            out[t] = gics[t]
    out = out.where(corr.notna())
    out = out.mask((out == "XLC") & np.asarray(out.index < pd.Timestamp("2018-07-31"))[:, None], "XLK")
    out = out.mask((out == "XLRE") & np.asarray(out.index < pd.Timestamp("2015-11-30"))[:, None], "XLF")
    return out


def _corr_map(S) -> pd.DataFrame:
    P = S["P"]
    r = P.pct_change(fill_method=None)
    ex = r
    out = {}
    for d in S["me"]:
        if d < pd.Timestamp("1999-12-31"):
            continue
        w = ex.loc[:d].iloc[-252:]
        xs = [x for x in XL if w[x].notna().sum() > 200]
        el = S["elig_ced"].loc[d]
        names = el[el].index.tolist()
        if not names:
            continue
        A = w[names]
        B = w[xs]
        A = (A - A.mean()) / A.std()
        B = (B - B.mean()) / B.std()
        C = A.fillna(0).T.dot(B.fillna(0)) / len(w)
        out[d] = C.idxmax(axis=1)
    return pd.DataFrame(out).T


def sector_scores(S, smap: pd.DataFrame) -> dict[str, pd.DataFrame]:
    P = S["P"]
    me = S["me"]
    pm = P[XL].reindex(me)
    mom12 = pm.shift(1) / pm.shift(12) - 1
    mom6 = pm.shift(1) / pm.shift(6) - 1
    mom3 = pm / pm.shift(3) - 1
    # crecimiento de ganancias sectorial (agregado sobre todo el S&P elegible, no solo CEDEARs)
    f = pd.read_parquet(os.path.join(lib.DATA, "fund_panels.parquet"))
    ni = f.pivot(index="date", columns="ticker", values="ni")
    ni1 = f.pivot(index="date", columns="ticker", values="ni_1y")
    # mapa sectorial para todo el S&P elegible
    full = S.get("_smap_full")
    eg = {}
    for d in smap.index:
        if d not in ni.index:
            continue
        sec = full.loc[d] if full is not None and d in full.index else smap.loc[d]
        a = ni.loc[d].reindex(sec.index)
        b = ni1.loc[d].reindex(sec.index)
        ok = a.notna() & b.notna()
        g = {}
        for x, grp in sec[ok].groupby(sec[ok]):
            sa, sb = a[grp.index].sum(), b[grp.index].sum()
            g[x] = (sa - sb) / abs(sb) if abs(sb) > 0 and len(grp) >= 3 else np.nan
        eg[d] = pd.Series(g)
    eg = pd.DataFrame(eg).T.reindex(columns=XL)
    rk = lambda x: x.rank(axis=1, pct=True)  # noqa: E731
    return {"mom12": mom12, "mom6": mom6, "mom3": mom3, "earn": eg,
            "earn+mom6": (rk(eg) + rk(mom6.reindex(eg.index))) / 2}


def full_sector_map(S) -> pd.DataFrame:
    """Mismo mapa pero para todo el S&P elegible (para agregar ganancias sectoriales)."""
    S2 = dict(S)
    S2["elig_ced"] = S["elig"]
    return sector_map(S2)


def run():
    os.makedirs(OUT, exist_ok=True)
    S = se.setup()
    cache = os.path.join(OUT, "smap.parquet")
    cache_f = os.path.join(OUT, "smap_full.parquet")
    if os.path.exists(cache):
        smap = pd.read_parquet(cache)
        sfull = pd.read_parquet(cache_f)
    else:
        smap = sector_map(S)
        sfull = full_sector_map(S)
        smap.to_parquet(cache)
        sfull.to_parquet(cache_f)
    S["_smap_full"] = sfull
    sc = sector_scores(S, smap)
    hoy = smap.iloc[-1].value_counts()
    print("sectores CEDEAR hoy:", hoy.to_dict())
    sig = S["sig"]
    ced_cols = S["cols"]
    rows = []
    grid = list(itertools.product(["mom12", "mom6", "mom3", "earn", "earn+mom6", "ninguno"], [1, 2, 3],
                                  ["mom12_1", "mom6_1"], [5, 10], [1, 3, 6]))
    for sname, nsec, stk, k, every in grid:
        if sname == "ninguno" and nsec > 1:
            continue
        score = sig[stk].copy()
        extra = None
        if sname != "ninguno":
            ss = sc[sname]
            allow = pd.DataFrame(False, index=smap.index, columns=ced_cols)
            for d in smap.index:
                if d not in ss.index:
                    continue
                s = ss.loc[d].dropna()
                if s.empty:
                    continue
                top = s.sort_values(ascending=False).index[:nsec]
                m = smap.loc[d]
                names = m[m.isin(top)].index
                allow.loc[d, [c for c in names if c in allow.columns]] = True
            extra = allow
        start = "2011-07-01" if sname.startswith("earn") else "2001-01-01"
        bt = se.run_topk(score, k=k, every=every, buffer=k // 2, ced=True, start=start, extra_elig=extra)
        split = "2018-12-31" if start.startswith("2011") else "2012-12-31"
        row = {"sector": sname, "n_sec": nsec, "senal_accion": stk, "k": k, "every": every, "inicio": start}
        for lab, a, b in (("full", start, None), ("is", start, split), ("oos", split, None)):
            m = se.summarize(bt, "x", a, b)
            row.update({f"{lab}_{x}": m[x] for x in ("cagr", "bench_cagr", "exceso_cagr", "sharpe", "mdd",
                                                       "t_activo")})
        row["turnover"] = bt.turnover
        rows.append(row)
        print(sname, nsec, stk, k, every, f"{row['full_cagr']:.3f} vs {row['full_bench_cagr']:.3f} "
              f"oos {row['oos_exceso_cagr']:+.3f}", flush=True)
    g = pd.DataFrame(rows)
    # benchmark: CEDEARs equiponderados
    for start in ("2001-01-01", "2011-07-01"):
        ew = se.ew_universe(1, ced=True, start=start)
        m = se.summarize(ew, "ew", start)
        g.loc[g.inicio == start, "ew_ced_cagr"] = m["cagr"]
    g.to_csv(os.path.join(OUT, "grilla.csv"), index=False)
    lib.count_trials("sector_mom", len(g))
    # selección de hoy, configuración más simple: sector top-1 por ganancias y por momentum 6m, top 10 mom12-1
    d = smap.index[-1]
    sel = {}
    for sname in ("earn", "mom6"):
        s = sc[sname].loc[:d].dropna(how="all").iloc[-1].dropna().sort_values(ascending=False)
        top = s.index[:1]
        names = [c for c in smap.loc[d][smap.loc[d].isin(top)].index if S["elig_ced"].loc[d, c]]
        mom = sig["mom12_1"].loc[d, names].sort_values(ascending=False)
        sel[sname] = {"ranking_sectores": s.round(3).to_dict(), "top10": mom.head(10).round(3).to_dict()}
    pd.Series(sel).to_json(os.path.join(OUT, "seleccion_hoy.json"), force_ascii=False, indent=1)
    return g, sel


if __name__ == "__main__":
    g, sel = run()
    print(g.groupby("sector")[["full_exceso_cagr", "oos_exceso_cagr"]].median())
    print(sel)
