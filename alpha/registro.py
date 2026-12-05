"""Arma el registro de experimentos (alpha/results/registro.csv) y el ranking (alpha/results/ranking.csv)
a partir de las salidas de cada etapa, más los gráficos del informe."""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa: E402

R = lib.RES


def pct(x):
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:.1f}%"


def build():
    rows = []
    fac = pd.read_csv(os.path.join(R, "factores", "resumen.csv")).set_index("estrategia")
    mac = pd.read_csv(os.path.join(R, "macro", "resumen.csv")).set_index("regla")
    pr = pd.read_csv(os.path.join(R, "acciones", "grilla_precio.csv"))
    pr = pr[pr.familia == "precio"]
    fu = pd.read_csv(os.path.join(R, "fundamental", "grilla.csv")).dropna(subset=["k"])
    ap = pd.read_csv(os.path.join(R, "apalancado", "resumen.csv")).set_index("nombre")
    rb = pd.read_csv(os.path.join(R, "robustez", "grilla_gt.csv"))
    ml1 = pd.read_csv(os.path.join(R, "ml", "ml_precio.csv"))
    ml2 = pd.read_csv(os.path.join(R, "ml", "ml_precio_fund.csv"))

    def add(i, fam, hyp, fund, var, par, per, cagr, spy, sharpe, spy_sh, mdd, spy_mdd, turn, t, dec, lim, n=1):
        rows.append({"id": i, "familia": fam, "hipotesis": hyp, "fundamento": fund, "variables": var,
                     "parametros": par, "periodo": per, "cagr": cagr, "spy_cagr": spy, "sharpe": sharpe,
                     "spy_sharpe": spy_sh, "mdd": mdd, "spy_mdd": spy_mdd, "turnover": turn, "t_activo": t,
                     "decision": dec, "limitaciones": lim, "configs_probadas": n})

    mk = {"sharpe": 0.48, "mdd": -0.546}
    FAC = [
        ("H01", "A_big_mom_hi", "Momentum 12-1 en acciones grandes (Asness, Jegadeesh-Titman, O'Neil)",
         "Subreacción a noticias, herding", "retorno 12-1", "tercil alto, mitad grande NYSE, mensual"),
        ("H02", "A_big_value", "Valor B/M en grandes (Fama-French, Buffett/Graham)", "Prima de riesgo/extrapolación",
         "book-to-market", "tercil alto, grandes"),
        ("H03", "A_ep_q5", "Earnings yield alto (Greenblatt, Lynch)", "Valuación barata", "E/P", "quintil alto VW"),
        ("H04", "A_cfp_q5", "Cash-flow yield alto", "Valuación por caja", "CF/P", "quintil alto VW"),
        ("H05", "A_big_prof", "Rentabilidad operativa alta (Novy-Marx, Buffett, Terry Smith)", "Calidad subvaluada",
         "OP", "tercil alto, grandes"),
        ("H06", "A_big_cons_inv", "Inversión conservadora (Fama-French CMA)", "Sobreinversión destruye valor",
         "crecimiento de activos", "tercil bajo, grandes"),
        ("H07", "A_lowvar_q1", "Baja volatilidad (Haugen, Frazzini-Pedersen)", "Restricciones de apalancamiento",
         "varianza 60d", "quintil bajo VW"),
        ("H08", "A_lowbeta_q1", "Baja beta (BAB)", "Leverage aversion", "beta", "quintil bajo VW"),
        ("H09", "A_lowaccr_q1", "Bajos devengamientos (Sloan)", "Calidad de ganancias", "accruals", "quintil bajo VW"),
        ("H10", "A_lownetiss_q1", "Baja emisión neta / recompras", "Señal del management", "emisión neta",
         "quintil bajo VW"),
        ("H11", "A_big_prof_consinv", "Rentable + inversión conservadora (compounders)", "Calidad + disciplina",
         "OP, INV", "esquina 2x4x4"),
        ("H12", "A_mega_top10", "Megacaps (decil más grande)", "Concentración en ganadores", "capitalización",
         "decil 10"),
        ("H13", "B_mom_prof_value", "Combo momentum + rentabilidad + valor (AQR)", "Diversificación de primas",
         "3 sleeves 1/3", "anual"),
        ("H14", "B_qvm_lowvol", "Calidad + valor + momentum + baja vol", "Diversificación de primas",
         "4 sleeves", "anual"),
        ("H15", "C_indmom_IS_49_8_12m_6", "Momentum de industrias (Moskowitz-Grinblatt), mejor IS",
         "Difusión lenta sectorial", "49 industrias", "top 8, 12m, semestral"),
        ("H16", "D_factormom_12m_top2", "Momentum de factores (Ehsani-Linnainmaa)", "Persistencia de primas",
         "6 sleeves", "top 2 por 12m, mensual"),
    ]
    for i, k, hyp, fund, var, par in FAC:
        x = fac.loc[k]
        n = 54 if i == "H15" else (4 if i == "H16" else 1)
        dec = "descartar" if x.exceso_cagr < 0.005 or x.exc_2008_26 < 0 else "conservar como evidencia"
        add(i, "A. Factores (French, sin sesgo)", hyp, fund, var, par, "1963-2026", x.cagr, x.bench_cagr, x.sharpe,
            mk["sharpe"], x.mdd, mk["mdd"], x.turnover_anual, x.nw_t_activo, dec,
            f"Neto de costos estimados; bruto {pct(x.get('cagr_bruto'))}; 2008-26 exceso {pct(x.exc_2008_26)}", n)
    MAC = [("H17", "M02_growth_trend_unrate", "Growth-trend: salir si tendencia 10m baja Y desempleo sube (Druckenmiller/PTJ)",
            "Los bear markets fuertes coinciden con recesiones"),
           ("H18", "M07_curve_and_trend", "Curva invertida (18m) + tendencia bajista", "Curva anticipa recesión"),
           ("H19", "M08_credit_widening", "Spreads de crédito ensanchándose", "Condiciones financieras"),
           ("H20", "M13_cape_top_quartile_half", "CAPE en cuartil alto -> 50% (Marks)", "Valuación y retornos futuros"),
           ("H21", "M16_vol_managed_cap1", "Exposición gestionada por volatilidad (Moreira-Muir)", "Vol alta no paga más"),
           ("H22", "M11_composite_votes", "Votación macro (desempleo, crédito, curva, tendencia)", "Combinación de señales"),
           ("H23", "M10_inflation_tightening_half", "Inflación alta + Fed subiendo -> 50%", "Ciclo de política monetaria")]
    for i, k, hyp, fund in MAC:
        x = mac.loc[k]
        add(i, "A2. Timing macro (1955-2026)", hyp, fund, "FRED/BLS/Shiller", k, "1955-2026", x.cagr, x.mkt_cagr,
            x.sharpe, x.mkt_sharpe, x.mdd, x.mkt_mdd, x.cambios_anio, x.nw_t,
            "conservar como gestión de riesgo" if x.sharpe > x.mkt_sharpe else "descartar",
            f"No sube el CAGR; últimos 10 años {pct(x.exc_10a)}/año vs mercado", 1)
    names = {"mom12_1": ("H24", "Momentum 12-1 en S&P 500 point-in-time"), "mom6_1": ("H25", "Momentum 6-1"),
             "resid_mom": ("H26", "Momentum residual (Blitz)"), "mom_volscaled": ("H27", "Momentum ajustado por vol"),
             "high52": ("H28", "Cercanía al máximo de 52 semanas (George-Hwang)"), "lowvol": ("H29", "Baja volatilidad acciones"),
             "lowbeta": ("H30", "Baja beta acciones"), "mom_smooth": ("H31", "Momentum continuo (frog-in-the-pan)"),
             "rev1": ("H32", "Reversión de corto plazo (1 mes)")}
    for s, d in pr.groupby("senal"):
        i, hyp = names[s]
        b = d.sort_values("full_sharpe", ascending=False).iloc[0]
        add(i, "B1. Acciones S&P 500 PIT (precio)", hyp, "Anomalías de precio cross-section", s,
            f"mejor de {len(d)}: k{int(b.k)} cada {int(b.every)}m", "1998-2026", b.full_cagr, b.full_bench_cagr,
            b.full_sharpe, np.nan, b.full_mdd, np.nan, b.turnover, b.full_t_activo,
            "descartar", f"Mediana de la grilla {pct(d.full_exceso_cagr.median())}/año vs SPY; OOS 2012+ bate SPY "
                         f"en {(d.oos_exceso_cagr > 0).mean():.0%} de configs", len(d))
    fnames = {
        "F01_gpa_novymarx": ("H33", "Gross profitability (Novy-Marx)"), "F02_roic_buffett": ("H34", "ROIC alto (Buffett/Munger)"),
        "F03_roe": ("H35", "ROE alto"), "F04_magic_formula": ("H36", "Magic Formula (Greenblatt)"),
        "F05_fscore_piotroski": ("H37", "Piotroski F-score"), "F06_fscore_value": ("H38", "F-score + valor"),
        "F07_ep_value": ("H39", "E/P (valor)"), "F08_fcf_yield": ("H40", "FCF yield"),
        "F09_shareholder_yield": ("H41", "Shareholder yield (recompras + dividendos)"),
        "F10_low_asset_growth": ("H42", "Bajo crecimiento de activos"), "F11_accruals": ("H43", "Bajos devengamientos (Sloan)"),
        "F12_sue_pead": ("H44", "Sorpresa de resultados (PEAD)"), "F13_garp_lynch": ("H45", "GARP (Lynch)"),
        "F14_canslim_oneil": ("H46", "CAN SLIM aproximado (O'Neil)"), "F15_quality_terry_smith": ("H47", "Calidad (Terry Smith)"),
        "F16_qmj_like": ("H48", "Quality minus junk (Asness)"), "F17_quality_momentum": ("H49", "Calidad + momentum"),
        "F18_value_momentum": ("H50", "Valor + momentum"), "F19_qvm": ("H51", "Calidad + valor + momentum"),
        "F20_qvm_lowvol": ("H52", "QVM + baja volatilidad"), "F21_sue_momentum": ("H53", "PEAD + momentum"),
        "F22_growth_rs": ("H54", "Crecimiento + fuerza relativa"), "F23_compounders": ("H55", "Compounders (ROIC + crecimiento)"),
        "F24_deep_value_pabrai": ("H56", "Valor profundo (Pabrai)")}
    for h, d in fu.groupby("hipotesis"):
        i, hyp = fnames[h]
        b = d.sort_values("full_sharpe", ascending=False).iloc[0]
        med = d.full_exceso_cagr.median()
        dec = "seguir monitoreando" if med > 0.01 and (d.oos_exceso_cagr > 0).mean() > 0.6 else "descartar"
        add(i, "B2. Fundamentales PIT (EDGAR)", hyp, "Calidad/valor/crecimiento", h,
            f"mejor de {len(d)}: k{int(b.k)} cada {int(b.every)}m", "2011-2026", b.full_cagr, b.full_bench_cagr,
            b.full_sharpe, np.nan, b.full_mdd, np.nan, b.turnover, b.full_t_activo, dec,
            f"Mediana grilla {pct(med)}/año vs SPY; solo 15 años de XBRL; t máx {d.full_t_activo.max():.1f}", len(d))
    for df, per, lab in ((ml1, "2005-2026", "precio"), (ml2, "2016-2026", "precio+fundamentales")):
        for _, x in df.iterrows():
            i = {"lgbm": "H57", "ridge": "H58", "composite": "H59"}[x.modelo] + ("b" if lab != "precio" else "")
            add(i, "C. Machine Learning", f"{x.modelo} ranking cross-section ({lab})", "No linealidades/interacciones",
                lab, "h=3m, top 20 trimestral, walk-forward anual", per, x.cagr, x.bench_cagr, x.sharpe, np.nan,
                x.mdd, np.nan, x.turnover_anual, x.t_activo, "descartar",
                f"IC medio {x.ic_medio:.3f} (t {x.ic_t:.1f}); no supera a modelos simples ni a SPY", 1)
    for i, k, hyp in (("H60", "fijo_1.5x", "Apalancamiento fijo 1,5x (SPY+SPXL)"),
                      ("H61", "voltgt_18_cap1.5_rv1", "Vol targeting 18% con tope 1,5x"),
                      ("H62", "trend_L1.5_off0.5", "Tendencia 10m con 1,5x / 0,5x"),
                      ("H63", "ct_off_L1.5_off0.5", "Curva+tendencia con 1,5x / 0,5x"),
                      ("H64", "gt_off_L1.5_off0.5", "Growth-trend con 1,5x / 0,5x (GT-L)")):
        x = ap.loc[k]
        add(i, "D. Exposición dinámica apalancada (1955-2026)", hyp,
            "Convertir mejor perfil de riesgo en más riqueza (leverage aversion)", "CRSP, T-bill, desempleo",
            k, "1955-2026", x.cagr, x.mkt_cagr, x.sharpe, mk["sharpe"], x.mdd, mk["mdd"], x.turnover, np.nan,
            "CANDIDATA" if k.startswith("gt_off") else ("descartar" if x.sharpe < mk["sharpe"] else "alternativa"),
            f"Exceso 2000-26 {pct(x.exc_2000_26)}; últimos 10 años {pct(x.exc_10a)}; rolling 10a gana {x.roll10_win:.0%}",
            {"H62": 9, "H63": 9, "H64": 9, "H61": 12, "H60": 3}[i])
    reg = pd.DataFrame(rows)
    reg.to_csv(os.path.join(R, "registro.csv"), index=False)
    return reg


def charts():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    s = pd.read_parquet(os.path.join(R, "robustez", "series_gt_diarias.parquet"))
    c = pd.read_parquet(os.path.join(R, "real", "curvas.parquet"))
    spy = lib.px("adjclose")["SPY"].pct_change().reindex(c.index).fillna(0)
    fig, ax = plt.subplots(2, 2, figsize=(14, 9))
    for col, lab in (("mercado", "Mercado (CRSP) B&H"), ("GT_12_10_L1.25_off0.5", "GT 1,25x / 0,5x"),
                     ("GT_12_10_L1.5_off0.5", "GT 1,5x / 0,5x"), ("GT_12_10_L2.0_off0.5", "GT 2x / 0,5x")):
        eq = (1 + s[col].fillna(0)).cumprod()
        ax[0, 0].plot(eq.index, eq, label=lab, lw=1.6 if col == "mercado" else 1.1)
        ax[1, 0].plot(eq.index, eq / eq.cummax() - 1, lw=0.8, label=lab)
    ax[0, 0].set_yscale("log")
    ax[0, 0].set_title("1955-2026, datos sin sesgo (French) — riqueza, escala log")
    ax[1, 0].set_title("Drawdown")
    for col, lab in (("GT_L1.5_off0.5_SPXLreal", "GT 1,5x / 0,5x (SPY+SPXL real)"),
                     ("GT_L1.0_off0.0_SPXLreal", "GT sin apalancamiento (SPY / liquidez)")):
        eq = (1 + c[col].fillna(0)).cumprod()
        ax[0, 1].plot(eq.index, eq, label=lab)
        ax[1, 1].plot(eq.index, eq / eq.cummax() - 1, lw=0.8, label=lab)
    eq = (1 + spy.loc[c.index[0]:]).cumprod()
    ax[0, 1].plot(eq.index, eq, label="SPY B&H", color="k", lw=1.6)
    ax[1, 1].plot(eq.index, eq / eq.cummax() - 1, color="k", lw=0.8, label="SPY B&H")
    ax[0, 1].set_yscale("log")
    ax[0, 1].set_title("1995-2026 con SPY y SPXL reales (sintético antes de 2008-11)")
    ax[1, 1].set_title("Drawdown")
    for a in ax.flat:
        a.legend(fontsize=8)
        a.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(R, "curvas_candidata.png"), dpi=110)
    # mapa: exceso de CAGR vs SPY de todas las familias
    reg = pd.read_csv(os.path.join(R, "registro.csv"))
    reg["exceso"] = reg.cagr - reg.spy_cagr
    fig, ax = plt.subplots(figsize=(12, 9))
    reg = reg.sort_values("exceso")
    colors = ["#2a9d8f" if e > 0 else "#e76f51" for e in reg.exceso]
    ax.barh(reg.id + " " + reg.hipotesis.str.slice(0, 48), reg.exceso * 100, color=colors)
    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlabel("Exceso de CAGR vs benchmark (pp/año, neto de costos; mejor config de cada hipótesis)")
    ax.tick_params(axis="y", labelsize=6)
    fig.tight_layout()
    fig.savefig(os.path.join(R, "mapa_hipotesis.png"), dpi=110)


if __name__ == "__main__":
    reg = build()
    print(reg[["id", "familia", "hipotesis", "cagr", "spy_cagr", "sharpe", "mdd", "decision"]].round(3).to_string())
    print("configuraciones contadas:", lib.n_trials())
    charts()
