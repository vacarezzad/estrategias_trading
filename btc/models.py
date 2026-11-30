"""Modelos y walk-forward con purga.

Walk-forward expansivo: se reentrena cada `step_days`; el set de entrenamiento termina `purge` barras antes
del inicio del bloque de test (el horizonte del target), para que ninguna etiqueta de train mire dentro del test.
Los escaladores (logit, LSTM) se ajustan SOLO con train. Hiperparámetros fijos y conservadores (no se
optimizan sobre el test).
"""
from __future__ import annotations

import os
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
N_JOBS = int(os.environ.get("N_JOBS", "4"))


def make_model(name: str, seed: int = 0):
    if name == "logit":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=2000))
    if name == "rf":
        return RandomForestClassifier(n_estimators=300, min_samples_leaf=50, max_features=0.3,
                                      n_jobs=N_JOBS, random_state=seed)
    if name == "et":
        return ExtraTreesClassifier(n_estimators=300, min_samples_leaf=50, max_features=0.3,
                                    n_jobs=N_JOBS, random_state=seed)
    if name == "lgbm":
        return lgb.LGBMClassifier(n_estimators=300, learning_rate=0.02, num_leaves=15, min_child_samples=80,
                                  subsample=0.8, subsample_freq=1, colsample_bytree=0.6, reg_lambda=5.0,
                                  verbose=-1, n_jobs=N_JOBS, random_state=seed)
    raise ValueError(name)


# ---------------------------------------------------------------- LSTM
def _lstm_fit_predict(Xtr, ytr, Xte_full, te_mask, seq, seed=0, epochs=25):
    """Xtr: matriz de train (ya cortada); Xte_full: matriz desde el inicio (para armar secuencias de test).
    Devuelve probas para las filas de test (te_mask sobre Xte_full)."""
    import torch
    from torch import nn

    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(N_JOBS)
    mu, sd = np.nanmean(Xtr, 0), np.nanstd(Xtr, 0) + 1e-9

    def norm(X):
        Z = (X - mu) / sd
        return np.nan_to_num(np.clip(Z, -5, 5))

    Ztr = norm(Xtr)

    def seqs(Z, idx):
        return np.stack([Z[i - seq + 1:i + 1] for i in idx]).astype(np.float32)

    tr_idx = np.array([i for i in range(seq - 1, len(Ztr)) if not np.isnan(ytr[i])])
    if len(tr_idx) < 200:
        return None
    n_val = int(len(tr_idx) * 0.15)
    fit_idx, val_idx = tr_idx[:-n_val], tr_idx[-n_val:]
    Xf, yf = torch.tensor(seqs(Ztr, fit_idx)), torch.tensor(ytr[fit_idx], dtype=torch.float32)
    Xv, yv = torch.tensor(seqs(Ztr, val_idx)), torch.tensor(ytr[val_idx], dtype=torch.float32)

    class Net(nn.Module):
        def __init__(self, k):
            super().__init__()
            self.lstm = nn.LSTM(k, 32, batch_first=True)
            self.drop = nn.Dropout(0.3)
            self.out = nn.Linear(32, 1)

        def forward(self, x):
            o, _ = self.lstm(x)
            return self.out(self.drop(o[:, -1])).squeeze(-1)

    net = Net(Xf.shape[2])
    opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)
    lossf = nn.BCEWithLogitsLoss()
    best, best_state, bad = 1e9, None, 0
    for _ in range(epochs):
        net.train()
        perm = torch.randperm(len(Xf))
        for b in range(0, len(Xf), 256):
            ib = perm[b:b + 256]
            opt.zero_grad()
            loss = lossf(net(Xf[ib]), yf[ib])
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            vl = lossf(net(Xv), yv).item()
        if vl < best - 1e-4:
            best, bad = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 4:
                break
    net.load_state_dict(best_state)
    Zall = norm(Xte_full)
    te_idx = np.where(te_mask)[0]
    te_idx = te_idx[te_idx >= seq - 1]
    net.eval()
    with torch.no_grad():
        p = torch.sigmoid(net(torch.tensor(seqs(Zall, te_idx)))).numpy()
    out = np.full(len(te_mask), np.nan)
    out[te_idx] = p
    return out[te_mask]


def walk_forward(X: pd.DataFrame, y: pd.Series, model: str, *, purge: int, oos_start: str, step_days: int,
                 bpd: int, seq: int = 30, min_train_days: int = 900, seed: int = 0) -> pd.Series:
    """Probabilidades OOS de y=1 para cada barra desde oos_start."""
    idx = X.index
    pred = pd.Series(np.nan, index=idx)
    starts = pd.date_range(oos_start, idx[-1], freq=f"{step_days}D")
    Xv = X.values.astype(np.float64)
    yv = y.reindex(idx).values.astype(np.float64)
    first_valid = np.argmax(~np.isnan(Xv).any(axis=1)) if model in ("logit",) else 0
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else idx[-1] + pd.Timedelta(days=1)
        te = (idx >= s) & (idx < e)
        if not te.any():
            continue
        t0 = np.argmax(te)
        tr_end = t0 - purge  # excluye etiquetas que miran dentro del bloque de test
        if tr_end < min_train_days * bpd:
            continue
        tr_sl = slice(0, tr_end)
        Xtr, ytr = Xv[tr_sl], yv[tr_sl]
        if model == "lstm":
            p = _lstm_fit_predict(Xtr, ytr, Xv[: te.nonzero()[0][-1] + 1], te[: te.nonzero()[0][-1] + 1], seq, seed)
            if p is not None:
                pred[te] = p
            continue
        ok = ~np.isnan(ytr)
        if model == "logit":
            ok &= ~np.isnan(Xtr).any(axis=1)
            ok[:first_valid] = False
        if ok.sum() < 300 or len(np.unique(ytr[ok])) < 2:
            continue
        m = make_model(model, seed)
        Xt = Xtr[ok]
        if model in ("rf", "et", "logit"):
            med = np.nanmedian(Xt, axis=0)
            Xt = np.where(np.isnan(Xt), med, Xt)
            Xte = np.where(np.isnan(Xv[te]), med, Xv[te])
        else:
            Xte = Xv[te]
        m.fit(Xt, ytr[ok])
        pred[te] = m.predict_proba(Xte)[:, 1]
    return pred
