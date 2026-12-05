"""Etapa A: evidencia a nivel factor con datos SIN sesgo de supervivencia (Ken French, CRSP, 1963-2026).

Pregunta: ¿qué primas existen entre las ACCIONES GRANDES (las que tienen CEDEAR) y sobreviven a costos realistas?
Se usan las carteras "BIG" (mitad grande por capitalización NYSE, ponderadas por capitalización) de los sorteos 2x3,
los deciles extremos, industrias y reglas macro. Benchmark: mercado total CRSP (≈ SPY).

Costos: turnover estimado por literatura (Novy-Marx & Velikov 2016; Frazzini, Israel & Moskowitz 2018) para
carteras de acciones grandes: momentum 12-1 ~ 250%/año, valor ~ 40%, rentabilidad ~ 35%, inversión ~ 50%,
baja beta/volatilidad ~ 60%, industrias top-k mensual se mide directo. × 2 lados × 1,14%.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

OUT = os.path.join(lib.RES, "factores")
os.makedirs(OUT, exist_ok=True)
C = lib.COST


def col(df, *keys):
    for c in df.columns:
        cc = c.upper().replace(" ", "")
        if all(k.upper().replace(" ", "") in cc for k in keys):
            return df[c]
    raise KeyError(f"{keys} no está en {list(df.columns)}")


def load():
    ff = lib.french_main("F-F_Research_Data_Factors")
    mkt = ff["Mkt-RF"] + ff["RF"]
    rf = ff["RF"]
    p = {}
    mom = lib.french_main("6_Portfolios_ME_Prior_12_2")
    p["big_mom_hi"] = col(mom, "BIG", "HiPRIOR")
    p["big_mom_lo"] = col(mom, "BIG", "LoPRIOR")
    bm = lib.french_main("6_Portfolios_2x3")
    p["big_value"] = col(bm, "BIG", "HiBM")
    p["big_growth"] = col(bm, "BIG", "LoBM")
    op = lib.french_main("6_Portfolios_ME_OP_2x3")
    p["big_prof"] = col(op, "BIG", "HiOP")
    inv = lib.french_main("6_Portfolios_ME_INV_2x3")
    p["big_cons_inv"] = col(inv, "BIG", "LoINV")
    for name, key, c in [("Portfolios_Formed_on_BETA", "lowbeta_q1", "Lo 20"), ("Portfolios_Formed_on_VAR", "lowvar_q1", "Lo 20"),
                         ("Portfolios_Formed_on_RESVAR", "lowresvar_q1", "Lo 20"), ("Portfolios_Formed_on_AC", "lowaccr_q1", "Lo 20"),
                         ("Portfolios_Formed_on_NI", "lownetiss_q1", "Lo 20"), ("Portfolios_Formed_on_E-P", "ep_q5", "Hi 20"),
                         ("Portfolios_Formed_on_CF-P", "cfp_q5", "Hi 20"), ("Portfolios_Formed_on_OP", "op_q5", "Hi 20")]:
        try:
            d = lib.french_main(name)
            p[key] = d[c]
        except Exception as e:  # noqa: BLE001
            print("sin", name, e)
    try:
        d = lib.french_main("32_Portfolios_ME_BEME_OP_2x4x4")
        bigc = [c for c in d.columns if c.upper().startswith("BIG") or c.upper().startswith("ME2")]
        # BIG: alto BM y alta rentabilidad (esquina valor+calidad, Buffett/Greenblatt)
        p["big_value_prof"] = d["BIG HiBM HiOP"]
        p["big_growth_prof"] = d["BIG LoBM HiOP"]
    except Exception as e:  # noqa: BLE001
        print("sin 32 BEME OP", e)
    try:
        d = lib.french_main("32_Portfolios_ME_OP_INV_2x4x4")
        bigc = [c for c in d.columns if c.upper().startswith("BIG") or c.upper().startswith("ME2")]
        p["big_prof_consinv"] = d["BIG HiOP LoINV"]
    except Exception as e:  # noqa: BLE001
        print("sin 32 OP INV", e)
    me = lib.french_main("Portfolios_Formed_on_ME")
    p["mega_top10"] = me[[c for c in me.columns if c.strip().upper() in ("HI 10", "HI10")][0]]
    m10 = lib.french_main("10_Portfolios_Prior_12_2")
    p["mom_decile_hi_all"] = m10[m10.columns[-1]]
    return mkt, rf, pd.DataFrame(p)


TURN = {"big_mom_hi": 2.5, "big_mom_lo": 2.5, "big_value": 0.4, "big_growth": 0.4, "big_prof": 0.35,
        "big_cons_inv": 0.5, "lowbeta_q1": 0.6, "lowvar_q1": 0.6, "lowresvar_q1": 0.6, "lowaccr_q1": 0.8,
        "lownetiss_q1": 0.5, "ep_q5": 0.5, "cfp_q5": 0.5, "op_q5": 0.35, "big_value_prof": 0.7, "big_growth_prof": 0.7, "big_prof_consinv": 0.7,
        "mega_top10": 0.1, "mom_decile_hi_all": 3.5}


def stats_block(r: pd.Series, b: pd.Series, rf: pd.Series, name: str, turnover: float) -> dict:
    m = lib.metrics(r, b, rf, ppy=12, turnover=turnover)
    out = {"estrategia": name, **{k: m.get(k) for k in ("cagr", "bench_cagr", "exceso_cagr", "vol", "sharpe", "mdd",
                                                        "beta", "alpha", "ir", "t_activo", "turnover_anual")}}
    out["nw_t_activo"] = lib.nw_tstat(r - b)
    for y in (10, 20):
        out.update(lib.rolling_win(r, b, y, ppy=12))
    for a, z in (("1963", "1989"), ("1990", "2007"), ("2008", "2026")):
        rr, bb = r.loc[a:z], b.loc[a:z]
        mm = lib.metrics(rr, bb, rf, ppy=12)
        out[f"exc_{a}_{z[-2:]}"] = mm.get("exceso_cagr")
    end = r.index[-1]
    for y in (5, 10, 20):
        rr, bb = r.loc[end - pd.DateOffset(years=y):], b.loc[end - pd.DateOffset(years=y):]
        mm = lib.metrics(rr, bb, rf, ppy=12)
        out[f"cagr_{y}a"] = mm["cagr"]
        out[f"spy_{y}a"] = mm["bench_cagr"]
    return out


def industry_momentum(nind=49, k=5, look=12, skip=1, every=1, cost=C):
    d = lib.french_main(f"{nind}_Industry_Portfolios").loc["1963-07":]
    d = d.where(d > -0.99)
    lr = np.log1p(d)
    sc = lr.rolling(look).sum().shift(skip) if skip else lr.rolling(look).sum()
    W = pd.DataFrame(0.0, index=d.index, columns=d.columns)
    held = []
    for i, t in enumerate(d.index):
        if i % every == 0:
            s = sc.loc[t].dropna().sort_values(ascending=False)
            held = list(s.index[:k])
        if held:
            W.loc[t, held] = 1 / len(held)
    Wl = W.shift(1)  # pesos decididos a fin de t, rinden en t+1
    gross = (Wl * d).sum(axis=1)
    # deriva intra-mes ignorada; turnover = |Δw| en cada rebalanceo
    turn = (W - W.shift(1)).abs().sum(axis=1)
    net = gross - cost * turn.shift(1).fillna(0)
    return net.iloc[look + 1:], turn.iloc[look + 1:].sum() / 2 / (len(d) / 12)


def factor_momentum(P: pd.DataFrame, look=12, k=2, cost=C, turn_inner=None):
    lr = np.log1p(P)
    sc = lr.rolling(look).sum()
    W = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    for t in P.index[look:]:
        s = sc.loc[t].dropna().sort_values(ascending=False)
        W.loc[t, s.index[:k]] = 1 / k
    Wl = W.shift(1)
    gross = (Wl * P).sum(axis=1)
    sw = (W - W.shift(1)).abs().sum(axis=1)
    inner = (Wl * pd.Series(turn_inner or {}, dtype=float).reindex(P.columns).fillna(0.5) / 12).sum(axis=1)
    net = gross - cost * (sw.shift(1).fillna(0) + 2 * inner)
    return net.iloc[look + 1:], sw.sum() / 2 / (len(P) / 12)


def main():
    mkt, rf, P = load()
    start = "1963-07-31"
    mkt, rf, P = mkt.loc[start:], rf.loc[start:], P.loc[start:]
    rows, series = [], {}
    # 1) Carteras estáticas de factor (long-only, grandes), netas de costos estimados
    for c in P.columns:
        r = P[c].dropna()
        net = r - TURN.get(c, 0.5) * 2 * C / 12
        rows.append(stats_block(net, mkt, rf, f"A_{c}", TURN.get(c, 0.5)))
        rows[-1]["cagr_bruto"] = lib.metrics(r, mkt, rf, ppy=12)["cagr"]
        series[f"A_{c}"] = net
    # 2) Combinaciones 1/N de sleeves (rebalanceo anual, costo de rebalanceo despreciable)
    combos = {
        "B_mom_prof": ["big_mom_hi", "big_prof"],
        "B_mom_value": ["big_mom_hi", "big_value"],
        "B_mom_prof_value": ["big_mom_hi", "big_prof", "big_value"],
        "B_qvm_lowvol": ["big_mom_hi", "big_prof", "big_value", "lowvar_q1"],
        "B_prof_consinv_mom": ["big_prof_consinv", "big_mom_hi"],
        "B_valueprof_mom": ["big_value_prof", "big_mom_hi"],
    }
    for name, cs in combos.items():
        cs = [c for c in cs if c in series or f"A_{c}" in series]
        r = pd.concat([series[f"A_{c}"] for c in cs], axis=1).dropna().mean(axis=1)
        rows.append(stats_block(r, mkt, rf, name, np.mean([TURN.get(c, 0.5) for c in cs])))
        series[name] = r
    # 3) Momentum de industrias (Moskowitz-Grinblatt), varias configuraciones
    grid = []
    for nind in (12, 49):
        for k in ((2, 3, 4) if nind == 12 else (3, 5, 8, 12)):
            for look in (3, 6, 12):
                for every in (1, 3, 6):
                    r, to = industry_momentum(nind, k, look, 1 if look == 12 else 0, every)
                    m = lib.metrics(r, mkt, rf, ppy=12)
                    grid.append({"nind": nind, "k": k, "look": look, "every": every, "cagr": m["cagr"],
                                 "exceso": m["exceso_cagr"], "sharpe": m["sharpe"], "turnover": to,
                                 "exc_ins_63_94": lib.metrics(r.loc[:"1994"], mkt, rf, ppy=12)["exceso_cagr"],
                                 "exc_oos_95_26": lib.metrics(r.loc["1995":], mkt, rf, ppy=12)["exceso_cagr"]})
    g = pd.DataFrame(grid)
    g.to_csv(os.path.join(OUT, "industrias_grilla.csv"), index=False)
    lib.count_trials("A_industrias", len(g))
    best_is = g.sort_values("exc_ins_63_94", ascending=False).iloc[0]
    r, to = industry_momentum(int(best_is.nind), int(best_is.k), int(best_is.look),
                              1 if best_is.look == 12 else 0, int(best_is.every))
    rows.append(stats_block(r, mkt, rf, f"C_indmom_IS_{int(best_is.nind)}_{int(best_is.k)}_{int(best_is.look)}m_{int(best_is.every)}", to))
    series["C_indmom_IS"] = r
    r, to = industry_momentum(12, 3, 12, 1, 3)
    rows.append(stats_block(r, mkt, rf, "C_indmom_12_k3_12m_trim", to))
    series["C_indmom_12_k3"] = r
    # 4) Momentum de factores (Ehsani & Linnainmaa 2022) entre sleeves grandes + mercado
    base = P[["big_mom_hi", "big_value", "big_prof", "big_cons_inv", "lowvar_q1"]].assign(mkt=mkt).dropna()
    for look, k in ((12, 1), (12, 2), (6, 2), (1, 2)):
        r, to = factor_momentum(base, look, k, turn_inner=TURN)
        rows.append(stats_block(r, mkt, rf, f"D_factormom_{look}m_top{k}", to))
        series[f"D_factormom_{look}_{k}"] = r
    lib.count_trials("A_factores_estaticos", len(P.columns) + len(combos) + 4 + 2)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, "resumen.csv"), index=False)
    pd.DataFrame(series).to_csv(os.path.join(OUT, "series.csv"))
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(res[["estrategia", "cagr", "bench_cagr", "exceso_cagr", "sharpe", "mdd", "beta", "nw_t_activo",
               "roll10_win", "roll20_win", "exc_1963_89", "exc_1990_07", "exc_2008_26", "cagr_10a", "spy_10a"]]
          .round(3).to_string())
    print(g.sort_values("exc_oos_95_26", ascending=False).head(10).round(3).to_string())
    print("IS-best:", best_is.to_dict())


if __name__ == "__main__":
    main()
