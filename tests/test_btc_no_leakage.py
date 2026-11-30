"""Las features de BTC calculadas con datos truncados a t deben coincidir con las calculadas con toda la
historia (si alguna mira el futuro, falla). Usa datos sintéticos para no depender de descargas."""
import numpy as np
import pandas as pd
import pytest

from btc import features


def _synth(freq, n, bpd):
    rng = np.random.default_rng(0)
    idx = pd.date_range("2012-01-01", periods=n, freq=freq)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.03 / np.sqrt(bpd), n)))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame(dict(Open=o, High=np.maximum(o, c) * 1.01, Low=np.minimum(o, c) * 0.99, Close=c,
                             Volume=rng.lognormal(5, 0.5, n)), index=idx)


@pytest.mark.parametrize("freq,bpd,n", [("D", 1, 1200), ("4h", 6, 4000)])
def test_btc_features_truncation(freq, bpd, n):
    df = _synth(freq, n, bpd)
    macro = pd.DataFrame({"vix": np.linspace(10, 30, 2000)}, index=pd.date_range("2011-06-01", periods=2000, freq="D"))
    full = features.build(df, bpd, macro)
    rng = np.random.default_rng(1)
    for i in sorted(rng.choice(np.arange(n // 2, n), 8, replace=False)):
        part = features.build(df.iloc[: i + 1], bpd, macro[macro.index <= df.index[i]]).iloc[-1]
        a, b = full.iloc[i].values.astype(float), part[full.columns].values.astype(float)
        assert np.allclose(a, b, equal_nan=True, rtol=1e-6, atol=1e-9), \
            [c for c, x, y in zip(full.columns, a, b) if not np.isclose(x, y, equal_nan=True)]
