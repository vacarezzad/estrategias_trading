"""Proyecto Alpha: utilidades comunes (datos, métricas, estadística, backtester mensual vectorizado, registro).

Convenciones (para que todos los experimentos sean comparables y honestos):
- Todo en USD, retornos totales (precios ajustados por dividendos y splits).
- Señal con datos hasta el cierre del último día hábil del mes t; ejecución al cierre del día hábil siguiente
  (t+1). Nunca se usa el mismo cierre que generó la señal.
- Costos por lado sobre el monto operado: 0,94% IOL + 0,20% slippage/prima CEDEAR = 1,14% (COST).
  El benchmark SPY B&H paga una entrada.
- Benchmark: SPY con dividendos reinvertidos.
- Cada corrida que se mira entra al registro (alpha/results/registro.csv) y cuenta para el Deflated Sharpe.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
RES = os.path.join(ROOT, "results")
REPO = os.path.dirname(ROOT)
COST = 0.0094 + 0.0020
PRIOR_TRIALS = 900  # pruebas previas en este proyecto (rondas 1-4, rotacion_cartera, BTC) para el DSR

# ----------------------------------------------------------------------------------------------- datos


_cache: dict = {}


def px(field: str = "adjclose") -> pd.DataFrame:
    """Precios diarios wide (fechas x tickers), calendario NYSE (días con SPY)."""
    key = "px_" + field
    if key not in _cache:
        d = pd.read_parquet(os.path.join(DATA, f"px_{field}.parquet")).astype("float64")
        d.index = pd.to_datetime(d.index)
        d = d[d["SPY"].notna()]
        _cache[key] = d
    return _cache[key]


def membership(index: pd.DatetimeIndex) -> pd.DataFrame:
    """Matriz booleana point-in-time de pertenencia al S&P 500 (fja05680/sp500, desde 1996).
    Después de la última fecha del archivo se mantiene la última composición."""
    if "memb" in _cache:
        m = _cache["memb"]
    else:
        h = pd.read_csv(os.path.join(DATA, "sp500_hist_components.csv"), parse_dates=["date"])
        rows = {r.date: set(t.replace(".", "-") for t in r.tickers.split(",")) for r in h.itertuples()}
        allt = sorted(set().union(*rows.values()))
        m = pd.DataFrame(False, index=sorted(rows), columns=allt)
        for d, s in rows.items():
            m.loc[d, list(s)] = True
        _cache["memb"] = m
    return m.reindex(index, method="ffill").fillna(False).astype(bool)


def cedear_list() -> set:
    return set(pd.read_csv(os.path.join(DATA, "cedear_ratios.csv")).ticker.str.replace(".", "-"))


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby([index.year, index.month]).max().values)


def read_french(name: str) -> dict[str, pd.DataFrame]:
    """Parsea un CSV de la Ken French Data Library -> {título de sección: DataFrame}, en decimales."""
    txt = open(os.path.join(DATA, "french", name + ".csv"), encoding="latin-1").read()
    lines = txt.splitlines()
    out, i = {}, 0
    title = "main"
    while i < len(lines):
        ln = lines[i]
        if ln.startswith(",") or (ln.strip().lower().startswith("date") is False and re.match(r"^\s*,", ln)):
            header = [c.strip() for c in ln.split(",")]
            rows = []
            i += 1
            while i < len(lines) and re.match(r"^\s*\d{4,8}\s*,", lines[i]):
                rows.append([c.strip() for c in lines[i].split(",")])
                i += 1
            if rows:
                df = pd.DataFrame(rows, columns=["date"] + header[1:len(rows[0])])
                dl = len(df.date.iloc[0])
                fmt = {4: "%Y", 6: "%Y%m", 8: "%Y%m%d"}[dl]
                idx = pd.to_datetime(df.date, format=fmt)
                if dl == 6:
                    idx = idx + pd.offsets.MonthEnd(0)
                df = df.drop(columns="date").apply(pd.to_numeric, errors="coerce")
                df.index = idx
                df = df.where(df > -99.98) / 100.0
                key = title if title not in out else f"{title} ({dl})"
                if dl == 4:
                    key = title + " [anual]"
                out[key] = df
            continue
        if ln.strip():
            title = ln.strip()
        i += 1
    return out


def french_main(name: str, contains: str = "Value Weight") -> pd.DataFrame:
    secs = read_french(name)
    for k, v in secs.items():
        if contains.lower() in k.lower() and "[anual]" not in k:
            return v
    return next(v for k, v in secs.items() if "[anual]" not in k)


def fred() -> pd.DataFrame:
    if "fred" not in _cache:
        _cache["fred"] = pd.read_csv(os.path.join(DATA, "fred.csv"), parse_dates=["date"], index_col="date")
    return _cache["fred"]


# --------------------------------------------------------------------------------------------- métricas


def _ann(n_per_year):
    return n_per_year


def metrics(r: pd.Series, bench: pd.Series | None = None, rf: pd.Series | None = None, ppy: int = 252,
            weights: pd.DataFrame | None = None, turnover: float | None = None) -> dict:
    """Métricas estándar de una serie de retornos periódicos (diaria por defecto)."""
    r = r.dropna()
    if len(r) < 3:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / ppy
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * math.sqrt(ppy)
    rfx = rf.reindex(r.index).fillna(0) if rf is not None else 0.0
    ex = r - rfx
    sharpe = ex.mean() / ex.std() * math.sqrt(ppy) if ex.std() > 0 else np.nan
    dn = ex[ex < 0]
    sortino = ex.mean() * ppy / (math.sqrt((dn ** 2).sum() / len(ex)) * math.sqrt(ppy)) if len(dn) else np.nan
    dd = eq / eq.cummax() - 1
    mdd = dd.min()
    m = (1 + r).groupby([r.index.year, r.index.month]).prod() - 1
    out = {"cagr": cagr, "ret_acum": eq.iloc[-1] - 1, "vol": vol, "sharpe": sharpe, "sortino": sortino,
           "mdd": mdd, "calmar": cagr / abs(mdd) if mdd < 0 else np.nan,
           "win_mes": (m > 0).mean(), "profit_factor": m[m > 0].sum() / abs(m[m < 0].sum()) if (m < 0).any() else np.nan,
           "anios": yrs}
    if bench is not None:
        b = bench.reindex(r.index).fillna(0)
        bx = b - rfx
        cov = np.cov(ex, bx)
        beta = cov[0, 1] / cov[1, 1]
        alpha = (ex.mean() - beta * bx.mean()) * ppy
        act = r - b
        te = act.std() * math.sqrt(ppy)
        beq = (1 + b).cumprod()
        bcagr = beq.iloc[-1] ** (1 / yrs) - 1
        out.update({"beta": beta, "alpha": alpha, "te": te, "ir": (act.mean() * ppy) / te if te > 0 else np.nan,
                    "bench_cagr": bcagr, "exceso_cagr": cagr - bcagr,
                    "t_activo": act.mean() / act.std() * math.sqrt(len(act)) if act.std() > 0 else np.nan})
    if weights is not None:
        w = weights.reindex(r.index).fillna(0)
        out["pct_invertido"] = (w.sum(axis=1) > 0.01).mean()
        out["expo_media"] = w.sum(axis=1).mean()
    if turnover is not None:
        out["turnover_anual"] = turnover
        out["permanencia_media_anios"] = (2.0 / turnover) if turnover > 0 else np.nan
    return out


def rolling_win(r: pd.Series, b: pd.Series, years: int, ppy: int = 252) -> dict:
    """Ventanas móviles (paso mensual) de `years` años: % de ventanas en que la estrategia supera al benchmark."""
    r, b = r.align(b, join="inner")
    lr, lb = np.log1p(r).cumsum(), np.log1p(b).cumsum()
    me = month_ends(r.index)
    n = years * ppy
    wins, diffs = [], []
    pos = {d: i for i, d in enumerate(r.index)}
    for d in me:
        i = pos[d]
        if i - n < 0:
            continue
        cr = math.exp((lr.iloc[i] - lr.iloc[i - n]) / years) - 1
        cb = math.exp((lb.iloc[i] - lb.iloc[i - n]) / years) - 1
        wins.append(cr > cb)
        diffs.append(cr - cb)
    if not wins:
        return {f"roll{years}_n": 0}
    return {f"roll{years}_n": len(wins), f"roll{years}_win": float(np.mean(wins)),
            f"roll{years}_exceso_med": float(np.median(diffs)), f"roll{years}_exceso_min": float(np.min(diffs))}


def horizons(r: pd.Series, b: pd.Series, rf=None, end=None) -> pd.DataFrame:
    """CAGR, Sharpe, MDD de estrategia y SPY en los últimos 5, 10 y 20 años (y período completo)."""
    end = end or r.index[-1]
    rows = []
    for y in (5, 10, 20, None):
        s = r.index[0] if y is None else end - pd.DateOffset(years=y)
        rr, bb = r.loc[s:end], b.loc[s:end]
        if y is not None and r.index[0] > s + pd.Timedelta(days=10):
            continue
        a, c = metrics(rr, bb, rf), metrics(bb, None, rf)
        rows.append({"horizonte": f"{y}a" if y else "total", "desde": rr.index[0].date(), "cagr": a["cagr"],
                     "spy_cagr": c["cagr"], "sharpe": a["sharpe"], "spy_sharpe": c["sharpe"], "mdd": a["mdd"],
                     "spy_mdd": c["mdd"], "vol": a["vol"], "spy_vol": c["vol"], "beta": a["beta"], "alpha": a["alpha"],
                     "ir": a["ir"]})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------ estadística


def psr(sr: float, n: int, skew: float, kurt: float, sr0: float = 0.0) -> float:
    """Probabilistic Sharpe Ratio (Bailey & López de Prado), sr en unidades por período."""
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def expected_max_sr(n_trials: int, var_sr: float) -> float:
    """Sharpe máximo esperado entre N pruebas independientes con SR verdadero 0 (por período)."""
    g = 0.5772156649
    n = max(n_trials, 2)
    return math.sqrt(var_sr) * ((1 - g) * stats.norm.ppf(1 - 1 / n) + g * stats.norm.ppf(1 - 1 / (n * math.e)))


def deflated_sharpe(r: pd.Series, n_trials: int, var_sr_annual: float | None = None, ppy: int = 12,
                    bench: pd.Series | None = None) -> dict:
    """DSR sobre retornos (o retornos activos si se pasa bench). var_sr_annual: varianza entre pruebas de los SR
    anualizados (si no se da, se usa 0,5^2/año, conservador para estrategias long-only de acciones)."""
    x = (r - bench.reindex(r.index).fillna(0)) if bench is not None else r
    x = x.dropna()
    sr = x.mean() / x.std()
    v = (var_sr_annual if var_sr_annual is not None else 0.25) / ppy
    sr0 = expected_max_sr(n_trials, v)
    return {"sr_periodo": sr, "sr_anual": sr * math.sqrt(ppy), "sr0_anual": sr0 * math.sqrt(ppy),
            "psr0": psr(sr, len(x), stats.skew(x), stats.kurtosis(x, fisher=False)),
            "dsr": psr(sr, len(x), stats.skew(x), stats.kurtosis(x, fisher=False), sr0), "n_trials": n_trials}


def block_bootstrap_excess(r: pd.Series, b: pd.Series, n_boot: int = 2000, block: int = 6, seed: int = 0,
                           ppy: int = 12) -> dict:
    """Bootstrap por bloques (estacionario) de retornos mensuales emparejados: distribución de la diferencia de
    CAGR estrategia − benchmark. Devuelve p(diferencia <= 0) e intervalo 90%."""
    r, b = r.align(b, join="inner")
    x = np.column_stack([np.log1p(r.values), np.log1p(b.values)])
    n = len(x)
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    for k in range(n_boot):
        idx = []
        while len(idx) < n:
            s = rng.integers(0, n)
            L = rng.geometric(1 / block)
            idx.extend(((s + np.arange(L)) % n).tolist())
        s = x[idx[:n]].sum(axis=0) * ppy / n
        diffs[k] = math.exp(s[0]) - math.exp(s[1])
    return {"boot_p_no_supera": float((diffs <= 0).mean()), "boot_dif_p05": float(np.quantile(diffs, 0.05)),
            "boot_dif_p50": float(np.median(diffs)), "boot_dif_p95": float(np.quantile(diffs, 0.95))}


def nw_tstat(x: pd.Series, lags: int = 6) -> float:
    """t de la media con errores Newey-West."""
    x = x.dropna().values
    n = len(x)
    mu = x.mean()
    e = x - mu
    s = (e @ e) / n
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        s += 2 * w * (e[L:] @ e[:-L]) / n
    return float(mu / math.sqrt(s / n))


# ------------------------------------------------------------------------------- backtester mensual


@dataclass
class BT:
    daily: pd.Series        # retorno diario neto
    gross: pd.Series        # retorno diario bruto
    weights: pd.DataFrame   # pesos objetivo en cada rebalanceo (fechas de ejecución)
    turnover: float         # turnover anual (un lado, suma |Δw| / 2 promedio anual... ver nota)
    cost_drag: float        # costo anual medio


DELIST_RETURN = -0.30  # retorno terminal si una serie deja de cotizar antes del final (Shumway 1997)


def backtest(target: pd.DataFrame, prices: pd.DataFrame, cost=COST, start=None, end=None,
             cash_rate: pd.Series | None = None, lag: int = 1, keep_drift: bool = True, trim: float = 2.0,
             delist_return: float = DELIST_RETURN, clip: tuple | None = None) -> BT:
    """Backtest de pesos objetivo por fecha de señal (cierre t). Ejecuta al cierre de t+lag días hábiles.
    Entre rebalanceos los pesos derivan con los precios. Lo no invertido rinde cash_rate (diaria) o 0.
    Costos: cost × Σ|w_nuevo − w_derivado| en cada ejecución (incluye la compra inicial).
    turnover anual reportado = Σ|Δw| / 2 por año (compras + ventas sobre 2)."""
    P = prices.reindex(columns=target.columns)
    idx = P.index
    if start is not None:
        idx = idx[idx >= pd.Timestamp(start)]
    if end is not None:
        idx = idx[idx <= pd.Timestamp(end)]
    P = P.loc[idx]
    P = P.where(P > 0)
    # retornos contra el último precio válido (un hueco no borra el movimiento ocurrido durante el hueco)
    R = P.ffill().pct_change(fill_method=None).values
    R = np.where(np.isfinite(R), R, 0.0)
    if clip is not None:
        R = np.clip(R, clip[0], clip[1])
    # deslistado: si la serie termina antes del final del período, el día siguiente al último precio se aplica
    # el retorno terminal y la posición pasa a liquidez
    lastv = P.apply(lambda x: x.last_valid_index())
    dead_at = {}
    for j, d in enumerate(lastv.values):
        if pd.notna(d):
            k = P.index.get_loc(d)
            if k < len(P) - 1:
                dead_at.setdefault(k + 1, []).append(j)
                R[k + 1, j] = delist_return
    cvec = (cost.reindex(P.columns).fillna(COST).values if isinstance(cost, pd.Series)
            else np.full(P.shape[1], float(cost)))
    pos = {d: i for i, d in enumerate(idx)}
    exec_w = {}
    for d, row in target.iterrows():
        j = idx.searchsorted(d)  # primer índice >= d
        if j >= len(idx):
            continue
        if idx[j] != d:  # señal en día sin cotización: ejecutar tras ese día
            j = j - 1 if j > 0 else j
        k = j + lag
        if k < len(idx):
            exec_w[k] = row.fillna(0.0).values
    n, m = len(idx), P.shape[1]
    cr = cash_rate.reindex(idx).fillna(0.0).values if cash_rate is not None else np.zeros(n)
    w = np.zeros(m)
    cash = 1.0
    gross = np.zeros(n)
    net = np.zeros(n)
    tot_turn = 0.0
    tot_cost = 0.0
    W = {}
    Pv = P.values
    prev_tgt = np.zeros(m)
    for t in range(n):
        if t > 0:
            rt = R[t]
            # si un activo deja de cotizar (NaN) su retorno se toma 0 hasta el próximo rebalanceo
            port = w @ rt + cash * cr[t]
            gross[t] = port
            net[t] = port
            tot = 1 + port
            w = w * (1 + rt) / tot
            cash = cash * (1 + cr[t]) / tot
            if t in dead_at:
                for j in dead_at[t]:
                    cash += w[j]
                    w[j] = 0.0
        if t in exec_w:
            tgt = exec_w[t]
            alive = ~np.isnan(Pv[t])
            tgt = np.where(alive, tgt, 0.0)
            raw_tgt = tgt.copy()
            if keep_drift and w.sum() > 0:
                # implementación realista: las posiciones que siguen NO se re-balancean (salvo que superen
                # `trim` veces su peso objetivo); lo vendido + la liquidez se reparte entre las nuevas.
                # Corrección (auditoría fase 1.5): si el peso OBJETIVO de una posición que sigue cambia más de
                # 10% respecto del objetivo anterior (p. ej. bajar la exposición de 100% a 80%), se ejecuta el
                # cambio; antes esas reducciones se ignoraban.
                changed = np.abs(tgt - prev_tgt) > 0.10 * np.maximum(prev_tgt, 1e-12)
                stay = (tgt > 0) & (w > 0) & ~changed
                capped = np.minimum(w, tgt * trim)
                fixed = (tgt > 0) & (w > 0) & changed
                new = (tgt > 0) & ~stay & ~fixed
                tgt2 = np.where(stay, capped, np.where(fixed, tgt, 0.0))
                room = max(0.0, tgt.sum() - tgt2.sum())
                if new.any():
                    tgt2 = np.where(new, tgt / tgt[new].sum() * room, tgt2)
                elif room > 0 and (tgt2 * stay).sum() > 0:
                    st = (tgt2 * stay).sum()
                    tgt2 = np.where(stay, tgt2 * (st + room) / st, tgt2)
                tgt = tgt2
            dwv = np.abs(tgt - w)
            dw = dwv.sum()
            c = float(cvec @ dwv)
            net[t] = (1 + net[t]) * (1 - c) - 1 if t > 0 else -c
            tot_turn += dw / 2
            tot_cost += c
            w = tgt.copy()
            cash = max(0.0, 1 - w.sum())
            W[idx[t]] = tgt
            prev_tgt = raw_tgt
    yrs = n / 252
    weights = pd.DataFrame.from_dict(W, orient="index", columns=P.columns)
    return BT(pd.Series(net, idx), pd.Series(gross, idx), weights, tot_turn / yrs, tot_cost / yrs)


def rebal_dates(index: pd.DatetimeIndex, every_months: int = 1, offset: int = 0) -> pd.DatetimeIndex:
    me = month_ends(index)
    return me[offset::every_months]


def topk_with_buffer(score: pd.DataFrame, dates, k: int, buffer: int = 0, eligible: pd.DataFrame | None = None,
                     weight: str = "equal", inv_vol: pd.DataFrame | None = None) -> pd.DataFrame:
    """Cartera top-k por score en cada fecha; con buffer: un activo en cartera se mantiene mientras esté en el
    top k+buffer. Pesos iguales o inversos a la volatilidad."""
    out = {}
    held: list = []
    for d in dates:
        if d not in score.index:
            continue
        s = score.loc[d]
        if eligible is not None:
            s = s.where(eligible.loc[d])
        s = s.dropna().sort_values(ascending=False)
        if len(s) == 0:
            out[d] = pd.Series(0.0, index=score.columns)
            held = []
            continue
        rank = pd.Series(np.arange(len(s)), index=s.index)
        keep = [h for h in held if h in rank.index and rank[h] < k + buffer]
        new = [t for t in s.index if t not in keep][: max(0, k - len(keep))]
        held = (keep + new)[:k]
        w = pd.Series(0.0, index=score.columns)
        if weight == "score":
            rk = np.arange(len(held), 0, -1, dtype=float)  # pesos lineales por ranking dentro de la cartera
            order = sorted(held, key=lambda h: rank[h])
            w[order] = rk / rk.sum()
        elif weight == "invvol" and inv_vol is not None:
            iv = inv_vol.loc[d, held].fillna(inv_vol.loc[d, held].median())
            w[held] = (iv / iv.sum()).values
        else:
            w[held] = 1.0 / len(held)
        out[d] = w
    return pd.DataFrame(out).T


# --------------------------------------------------------------------------------------------- registro

REG = os.path.join(RES, "registro.csv")
REG_COLS = ["id", "familia", "hipotesis", "fundamento", "variables", "parametros", "periodo", "cagr", "spy_cagr",
            "sharpe", "spy_sharpe", "mdd", "spy_mdd", "turnover", "t_activo", "decision", "limitaciones"]


def log_exp(**kw):
    os.makedirs(RES, exist_ok=True)
    row = {c: kw.get(c, "") for c in REG_COLS}
    for k, v in kw.items():
        if k not in row:
            row[k] = v
    if isinstance(row.get("parametros"), dict):
        row["parametros"] = json.dumps(row["parametros"], ensure_ascii=False)
    df = pd.DataFrame([row])
    if os.path.exists(REG):
        old = pd.read_csv(REG)
        old = old[old.id != row["id"]]
        df = pd.concat([old, df], ignore_index=True)
    df.to_csv(REG, index=False)


def n_trials() -> int:
    """Pruebas contadas: previas + configuraciones evaluadas en Alpha (archivo de conteo de grillas)."""
    f = os.path.join(RES, "conteo_pruebas.json")
    c = json.load(open(f)) if os.path.exists(f) else {}
    return PRIOR_TRIALS + int(sum(c.values()))


def count_trials(tag: str, n: int):
    f = os.path.join(RES, "conteo_pruebas.json")
    c = json.load(open(f)) if os.path.exists(f) else {}
    c[tag] = int(n)
    os.makedirs(RES, exist_ok=True)
    json.dump(c, open(f, "w"), indent=1)
