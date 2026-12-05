"""Pedido de Diego: modelo de entrada/salida en el CEDEAR apalancado (SPXL o TQQQ) para ganarle al SPY en ese lapso.

Señal mensual (fin de mes), ejecución al cierre del día hábil siguiente, 1,14% por lado en entrada y salida.
Entrada: el índice de señal cae >= umbral desde su máximo histórico y el desempleo (mes previo) <= su media 12m.
Salida: a los H meses, o antes si aparece la zona de peligro (precio < media 10m y desempleo > media 12m).
3x sintético (3r - 2·tasa - 2,2%/año) antes de que existan SPXL (2008-11) / TQQQ (2010-02).
Mide cada operación contra el SPY en la misma ventana.
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from alpha import lib  # noqa
from alpha.exp_overlay import inputs  # noqa

OUT = os.path.join(lib.RES, "overlay")


def trades(sig_tk, inst_tk, th=0.15, H=12, start="1999-01-01"):
    r_sig, _, _ = inputs(sig_tk)
    _, r3, _ = inputs(inst_tk)
    spy, _, _ = inputs("SPY")
    m = (1 + r_sig).cumprod().resample("ME").last()
    un = lib.fred()["UNRATE"].reindex(m.index).shift(1)
    emp_ok = un <= un.rolling(12).mean()
    danger = (m < m.rolling(10).mean()) & ~emp_ok
    entry = (m / m.cummax() - 1 <= -th) & emp_ok
    idx = r3.index
    out, pos, t0 = [], None, None
    for d in m.index[m.index >= start]:
        if pos is None and entry.get(d, False):
            pos, t0 = d, 0
        elif pos is not None:
            t0 += 1
            if t0 >= H or danger.get(d, False):
                out.append((pos, d)); pos = None
    if pos is not None:
        out.append((pos, None))
    rows = []
    for a, b in out:
        ia = idx.searchsorted(a) + 1
        ib = (idx.searchsorted(b) + 1) if b is not None else len(idx) - 1
        ib = min(ib, len(idx) - 1)
        w3 = (1 + r3.iloc[ia + 1:ib + 1]).prod() * (1 - lib.COST) ** 2 - 1
        ws = (1 + spy.reindex(idx).iloc[ia + 1:ib + 1].fillna(0)).prod() - 1
        p3 = (1 + r3.iloc[ia + 1:ib + 1]).cumprod()
        rows.append({"senal": sig_tk, "instrumento": inst_tk, "entrada": idx[ia].date(), "salida": idx[ib].date(),
                     "abierta": b is None, "meses": round((idx[ib] - idx[ia]).days / 30.4, 1),
                     "ret_apalancado": w3, "ret_spy": ws, "exceso": w3 - ws,
                     "peor_caida_dentro": (p3 / p3.cummax() - 1).min()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    allt, summ = [], []
    for sig, inst in (("SPY", "SPY"), ("QQQ", "QQQ"), ("SPY", "QQQ")):
        for th in (0.10, 0.15, 0.20):
            for H in (6, 12, 18):
                t = trades(sig, inst, th, H)
                t["umbral"], t["H"] = th, H
                allt.append(t)
                c = t[~t.abierta]
                summ.append({"senal": sig, "inst": {"SPY": "SPXL", "QQQ": "TQQQ"}[inst], "umbral": th, "H": H,
                             "n": len(c), "gana_spy": (c.exceso > 0).mean(), "exceso_medio": c.exceso.mean(),
                             "exceso_mediano": c.exceso.median(), "peor_exceso": c.exceso.min(),
                             "peor_caida": c.peor_caida_dentro.min()})
    lib.count_trials("trades_lev", len(summ))
    A = pd.concat(allt); A.to_csv(os.path.join(OUT, "operaciones.csv"), index=False)
    S = pd.DataFrame(summ); S.to_csv(os.path.join(OUT, "operaciones_resumen.csv"), index=False)
    print(S.round(3).to_string())
    for sig, inst in (("SPY", "SPY"), ("SPY", "QQQ")):
        print(A[(A.senal == sig) & (A.instrumento == inst) & (A.umbral == 0.15) & (A.H == 12)].round(3).to_string())
