"""Más oportunidades de entrada al 3x: disparadores frecuentes evaluados semanalmente, salida fija a H días hábiles.

Mercado: CRSP diario (French) 1955-2026 y 3x sintético (3r − 2rf − 2,2%/año); VIX desde 1995.
Desempleo: a cualquier día del mes X se usa el dato del mes X−2 (conservador frente a la fecha de publicación).
Cada operación: compra 3x al cierre del día siguiente a la señal, vende H días después; no se superponen.
Exceso = retorno 3x neto de 1,14% por lado − retorno del mercado en la misma ventana.
Base de comparación: todas las ventanas de H días que empiezan cada semana (entrada al azar).
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa
from alpha.exp_apalancado import daily_data  # noqa

OUT = os.path.join(lib.RES, "entradas"); os.makedirs(OUT, exist_ok=True)


def setup():
    m, r3, _, _ = daily_data()
    m = m.loc["1950-01-01":]; r3 = r3.loc[m.index]
    px = (1 + m).cumprod()
    un = lib.fred()["UNRATE"]
    un_ok_m = (un <= un.rolling(12).mean())
    # disponible con 2 meses de rezago
    key = (m.index.to_period("M") - 2)
    ok = pd.Series(un_ok_m.reindex(un_ok_m.index).values, index=un_ok_m.index.to_period("M"))
    emp_ok = pd.Series(ok.reindex(key).values, index=m.index).fillna(False).astype(bool)
    vix = lib.px("close")["^VIX"].reindex(m.index)
    return m, r3, px, emp_ok, vix


def signals(px, vix):
    r = px.pct_change()
    sma200 = px.rolling(200).mean()
    hi = px.rolling(252).max()
    d = px.diff(); up = d.clip(lower=0); dn = -d.clip(upper=0)
    rsi2 = 100 - 100 / (1 + up.ewm(alpha=1/2).mean() / dn.ewm(alpha=1/2).mean())
    S = {}
    for x in (0.05, 0.075, 0.10):
        S[f"caida52s_{int(x*1000)/10}%"] = px <= hi * (1 - x)
    for x in (0.04, 0.06):
        S[f"caida5d_{int(x*100)}%"] = px / px.shift(5) - 1 <= -x
    for x in (0.07, 0.10):
        S[f"caida20d_{int(x*100)}%"] = px / px.shift(20) - 1 <= -x
    S["retroceso_en_alza"] = (px > sma200) & (px / px.shift(10) - 1 <= -0.03)
    S["rsi2<10_en_alza"] = (px > sma200) & (rsi2 < 10)
    S["vix>=25"] = vix >= 25
    S["vix>=30"] = vix >= 30
    S["vix_salto30%"] = vix / vix.rolling(20).mean() >= 1.3
    return S


def run_trades(sig, m, r3, H, start):
    idx = m.index
    week_end = pd.Series(idx, index=idx).groupby(idx.to_period("W")).transform("max") == idx
    ev = np.where(sig.values & week_end.values & (idx >= pd.Timestamp(start)))[0]
    g3 = np.log1p(r3.values).cumsum(); gm = np.log1p(m.values).cumsum()
    out, nxt = [], 0
    for t in ev:
        a = t + 1
        if a < nxt or a + H >= len(idx):
            continue
        b = a + H
        w3 = np.exp(g3[b] - g3[a]) * (1 - lib.COST) ** 2 - 1
        wm = np.exp(gm[b] - gm[a]) - 1
        out.append((idx[a], w3, wm)); nxt = b
    return pd.DataFrame(out, columns=["entrada", "r3", "mkt"])


def baseline(m, r3, H, start):
    idx = m.index
    week_end = pd.Series(idx, index=idx).groupby(idx.to_period("W")).transform("max") == idx
    g3 = np.log1p(r3.values).cumsum(); gm = np.log1p(m.values).cumsum()
    a = np.where(week_end.values & (idx >= pd.Timestamp(start)))[0] + 1
    a = a[a + H < len(idx)]
    e = np.exp(g3[a + H] - g3[a]) * (1 - lib.COST) ** 2 - np.exp(gm[a + H] - gm[a])
    return pd.Series(e, index=idx[a])


def main():
    m, r3, px, emp_ok, vix = setup()
    S = signals(px, vix)
    rng = np.random.default_rng(0)
    rows = []
    for name, s in S.items():
        start = "1995-02-01" if name.startswith("vix") else "1955-01-01"
        for filt in (True, False):
            sig = (s & emp_ok) if filt else s
            sig = sig.fillna(False)
            for H in (21, 63, 126):
                t = run_trades(sig, m, r3, H, start)
                if len(t) < 5:
                    continue
                t["exc"] = t.r3 - t.mkt
                base = baseline(m, r3, H, start)
                boots = np.array([rng.choice(base.values, len(t)).mean() for _ in range(4000)])
                pre = t[t.entrada < "1990-01-01"].exc; post = t[t.entrada >= "1990-01-01"].exc
                bpre = base.loc[:"1989-12-31"].mean(); bpost = base.loc["1990-01-01":].mean()
                yrs = (m.index[-1] - pd.Timestamp(start)).days / 365.25
                rows.append({"senal": name, "filtro_empleo": filt, "H_dias": H, "n": len(t),
                             "ops_por_anio": len(t) / yrs, "gana": (t.exc > 0).mean(), "exc_medio": t.exc.mean(),
                             "base_gana": (base > 0).mean(), "base_exc": base.mean(),
                             "ventaja": t.exc.mean() - base.mean(), "p_boot": (boots >= t.exc.mean()).mean(),
                             "exc_pre90_vs_base": pre.mean() - bpre if len(pre) > 2 else np.nan,
                             "exc_post90_vs_base": post.mean() - bpost if len(post) > 2 else np.nan,
                             "peor": t.exc.min(), "pct_tiempo": len(t) * H / (yrs * 252)})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "disparadores.csv"), index=False)
    lib.count_trials("entradas", len(df))
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    df = main()
    print(df.round(3).sort_values(["filtro_empleo", "H_dias", "ventaja"], ascending=[False, True, False]).to_string())
