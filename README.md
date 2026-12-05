# estrategias_trading

Backtester de estrategias de trading contra el **buy & hold de SPY**, pensado para operar CEDEARs en IOL
(swing, sin apalancamiento). El análisis se hace sobre el subyacente en USD.

## Reglas del motor (para que los números sean honestos)

| Regla | Detalle |
|---|---|
| Sin mirar el futuro | La estrategia decide con datos hasta el **cierre** de t y el motor ejecuta a la **apertura de t+1**. `tests/test_no_leakage.py` recalcula cada estrategia con la historia truncada en fechas al azar y exige el mismo resultado: si alguien usa un rolling sin shift, el test falla. |
| Costos | 0,94% por lado (comisión + derechos + IVA de IOL) + 0,2% de slippage por lado (prima o descuento del CEDEAR contra el CCL y spread). El B&H también paga su entrada. |
| CCL | Medido en USD, la suba o baja del CCL afecta igual a la estrategia y al SPY; lo que importa es la prima del CEDEAR al entrar y salir, que va en el slippage (`--slippage`). |
| Sin cherry-picking | Se corre la grilla completa de parámetros y se reporta su distribución. La cifra para comparar es la **OOS**: mejores parámetros elegidos hasta 2014 y medidos 2015 en adelante. |
| Datos | Precios diarios ajustados por dividendos (yfinance desde GitHub Actions), un CSV por ticker en `data/prices`. |

## Uso

```
pip install -r requirements.txt
python -m pytest -q tests          # test de leakage y de ejecución
python run_backtests.py            # todas las estrategias -> results/
python run_backtests.py --only sma_filter_spy --slippage 0.005
```

Salidas en `results/`: `resumen.csv` (default, OOS elegida en IS y OOS default), `grilla.csv` (todas las combinaciones),
`curvas.csv` y `anual.csv`.

## Agregar una estrategia

En `bt/strategies.py`, una función que recibe `Prices` y devuelve pesos objetivo (fechas x tickers), decorada con
`@strategy(nombre, tickers, grid=..., default=...)`. Fila NaN = no tocar la cartera.

## Resultados hasta ahora (2026-11-27)

**Ronda 1, 16 estrategias técnicas sobre SPY** (`results/`, y sin costos en `results_sin_costos/`): MACD, Bollinger (reversión y ruptura),
cruce de 2 y 3 EMAs, ribbon, estocástico, ATR trailing, filtro SMA 200 y 5 combinaciones. Ninguna le gana al B&H del SPY, ni sin costos.
Las de muchas operaciones (MACD, estocástico, Bollinger, ribbon, votación: 6 a 17 por año) mueren con los costos de IOL.
Las mejores (cruce EMA 50/200, compra de caídas en tendencia) rinden ~5,5% contra 8,0% del SPY (2000–2026) con caídas de −21% a −36% contra −55%.

**Ronda 2, afinado** (`results_afinado/`, desde fines de 2004): activo (SPY/QQQ), refugio al salir (liquidez, GLD, IEF) y piso de exposición (0%/50%).

| Variante | 2004–2026 CAGR | Caída máx | 2015–2026 CAGR | Caída máx |
|---|---|---|---|---|
| SPY B&H | 10,4% | −55% | 12,8% | −34% |
| QQQ B&H | 14,3% | −53% | 17,3% | −35% |
| QQQ + cruce EMA 50/200, baja a 50% al cruzar a la baja | 12,7% | −41% | 15,8% | −29% |
| QQQ + cruce EMA 50/200, sale del todo | 11,0% | −34% | 14,2% | −29% |
| SPY + compra de caídas en tendencia, 50% en IEF al salir | 8,7% | −27% | 9,3% | −24% |

Le gana al SPY solo quien tiene un activo más agresivo (QQQ, o las acciones del universo de rotación). Las reglas de timing
siempre rinden menos que mantener ese mismo activo y a cambio recortan la caída. Elegir QQQ mirando hacia atrás tiene sesgo.

**Ronda 3, técnico relativo** (`bt/relative.py`, `results_relativo/`, `results_ew/`, desde 2004): top k de los 30 CEDEARs por fuerza relativa.

| Variante | 2004–2026 CAGR | Caída máx | Sharpe | 2015–2026 CAGR |
|---|---|---|---|---|
| SPY B&H | 10,4% | −55% | | 12,8% |
| Los 30 en partes iguales (B&H) | 22,4% | −52% | 1,02 | 27,4% |
| Top 5 por momentum 12-1, mensual, buffer top 7 | 25,3% | −44% | 0,90 | 33,4% |
| ídem bimestral, 50% si SPY < SMA 200 | 25,2% | −40% | 0,94 | 29,2% |
| Elegida por Sharpe hasta 2014 (mom/vol, top 8, bimestral, 50%) | 18,5% | −36% | 0,91 | 18,5% |

Le gana al SPY por mucho, pero casi todo viene del universo (las 30 de hoy son ganadoras conocidas). Contra el B&H
equiponderado de los mismos 30 agrega ~3 pp por año con t ≈ 1,4: no es significativo, y la variante elegida en IS pierde fuera de muestra.
El máximo de 52 semanas no funciona. El modelo ML de rotacion_cartera (48%, t ≈ 3,5 contra el equiponderado) sigue siendo claramente mejor.

**Solo las 10 más líquidas** (NVDA, GOOGL, AMD, QQQ, MELI, VIST, META, MSFT, AMZN, GLD; `results_top10/`, desde 2004):
- Timing por activo (15 estrategias): la mejor es el filtro SMA 200, con 16,3% de CAGR promedio contra 20,3% del B&H de cada activo. Le gana en 2 de 10.
- Top 3 por momentum 12-1, mensual: 28,3% contra 24,5% del equiponderado de las 10 y 10,4% del SPY. Caída de −61%, t ≈ 1,4 contra el equiponderado.
  Desde 2015: 45% contra 37,8% del equiponderado y 12,8% del SPY. Con 50% invertido cuando el SPY está bajo la SMA 200, la caída baja a −39% y empata con el equiponderado.
  Las 32 combinaciones de la grilla le ganan al SPY (17,8% a 28,3%), pero casi todas pierden contra el equiponderado.
- Sesgo: las 10 más líquidas de hoy son las ganadoras de la última década; el equiponderado de las 10 ya hace 24,5%.

**Trades sobre la mejor de las 10, máximo 2 a la vez** (`single_best.py`, `results_top10/single_best_*.csv`): cada estrategia da la señal
por activo; si hay lugar, se entra en la(s) de mayor fuerza relativa (12-1 o 3 meses) y se sale con la señal de venta de esa estrategia.
- Mejor: cruce EMA 50/200, 2 posiciones de 50%, entrando en las 2 más fuertes que estén con EMA 50 > EMA 200 (modo "state").
  2004–2026: 28,2% (SPY 10,4%, equiponderado de las 10 24,5%), caída −50%, ~4,5 operaciones por año, 15 de 23 años mejor que el SPY.
  2015–2026 con parámetros elegidos hasta 2014: 48,4% (SPY 12,8%, equiponderado 37,8%). t ≈ 1,6 contra el equiponderado.
- Con 1 sola posición: 23,0% y caída −62%. Entrar solo el día del cruce (modo "event") rinde mucho menos.
- MACD, estocástico, Bollinger y votación siguen perdiendo plata también en este formato.

**Estrategias del notebook de Diego** (`bt/legacy.py`, 39 funciones de `funciones_algotrading_lab.ipynb` reimplementadas sin
pandas_ta/vectorbt; `legacy_per_asset.py` -> `results/notebook_por_activo.csv`). Cada una sobre cada activo contra su B&H, con y sin el stop de 2,5%.
- Ninguna le gana al B&H en promedio en las 10 líquidas (B&H promedio 20,7%). La mejor real es el cruce SMA 50/200: 16,8% y gana en 3 de 10.
- `bollinger_w_pattern` "empata" porque entra una vez y su regla de salida casi nunca se cumple: en la práctica es B&H.
- 7 nunca operan (condiciones contradictorias: ema_rsi, ema_mfi, ema_bollinger, divergencias). pivot_points opera ~88 veces por año y pierde ~58% anual.
- El stop de 2,5% empeora todas.
- Leakage corregido del original: CHIKOU de Ichimoku (close[t+26]) y cuantil de ATR sobre toda la serie.

## Conclusión (2026-11-27)

Diego descartó el trading por análisis técnico: en ninguna de las rondas (55 estrategias propias y del notebook, sobre SPY,
QQQ, las 10 y las 30 CEDEARs, con y sin costos) una regla técnica de entrar/salir le ganó al buy & hold del mismo activo.
Lo único que superó al SPY fue estar en activos más fuertes (fuerza relativa / el modelo de rotacion_cartera).
El motor queda disponible para probar otras ideas con la misma vara.

## Ronda 4: tesis nuevas de baja rotación (2026-12-05)

Pedido de Diego: "seguí buscando opciones para ganarle al S&P 500, al menos 5 nuevas". Se probaron **8 tesis** que
no son análisis técnico de entrar/salir (ya descartado), todas implementables con CEDEARs (lista BYMA abr-2026:
hay SPY, EFA, EEM, IWM, IJH, RSP, SPHQ, VIG, IVE, IVW, GLD, SPXL, TQQQ; **no** hay MTUM/QUAL/USMV/SPLV ni bonos USA,
así que "salir" = liquidez en USD). Código en `bt/tesis.py`, corrida en `tesis_nuevas.py`, resultados en `results_tesis/`.

Misma vara que el resto: señal al cierre y ejecución a la apertura siguiente, 1,14% por lado, test de truncado
(`tests/test_no_leakage.py`, ahora incluye las tesis), grilla completa, parámetros elegidos hasta 2014 y medidos 2015+.
Novedades del motor (`bt/data.py`): `SPY3X`, un 3x diario sintético del S&P para backtestear SPXL desde 1998
(calibrado contra SPXL/UPRO reales: 26,3% vs 26,6% anual 2008-2026, correlación 0,997), y `CASH`, liquidez que rinde
T-bills − 1 pp (proxy de caución USD), ~1,4% anual.

Para que la comparación sea justa, además del SPY cada tesis tiene una **referencia**: el equiponderado de los mismos
activos, o el S&P con **apalancamiento fijo** igual a la exposición media de la estrategia. Si una tesis apalancada no
le gana a "SPY 1,3x fijo", lo que aporta es apalancamiento y no timing.

| Tesis | Desde | CAGR | SPY | Referencia | Sin costos | Caída máx (vs SPY) | Órdenes/año | OOS 2015+ default / elegida en IS vs SPY |
|---|---|---|---|---|---|---|---|---|
| 1. Dual momentum GEM (SPY vs EFA, 12m, filtro absoluto) | 2002 | 5,8% | 11,0% | 9,4% (50/50 SPY+EFA) | 9,0% | −34% / −55% | 2,7 | 4,8% / 6,5% vs 13,0% |
| 2. Accelerating dual momentum (1+3+6m) | 2002 | 4,7% | 9,7% | 8,3% (50/50 SPY+EFA) | 10,3% | −24% / −55% | 4,6 | 3,0% / −1,3% vs 13,0% |
| 3. Volatility targeting 18% con SPXL (hasta 2x) | 2000 | 5,2% | 8,0% | 8,9% (S&P 1,35x fijo) | 9,0% | −50% / −55% | 11,7 | 9,6% / 8,3% vs 13,0% |
| 4. Paridad de riesgo SPY + oro, vol 13% (default) | 2005 | 10,2% | 10,7% | | 11,4% | −30% / −55% | 6,9 | 11,2% / 10,1% vs 13,0% |
| 4b. ídem a la vol del SPY (19%, trimestral, SPXL ≤ 1,5x) | 2005 | 12,7% | 10,7% | | | −40% / −55% | 5,9 | 13,3% vs 13,0% (caída −39% vs −34%) |
| 5. Halloween (S&P nov-abr, liquidez may-oct) | 2000 | 3,2% | 8,0% | | 5,6% | −36% / −55% | 2,0 | 3,6% / 8,4% vs 13,0% |
| 6. Comprar el pánico: VIX ≥ 30 → 1,5x por 6 meses | 2000 | 8,6% | 8,0% | 8,5% (S&P 1,21x fijo) | 9,6% | −69% / −55% | 3,2 | 15,6% / 16,7% vs 13,0% (1,23x fijo: 14,3%) |
| 7. Rotación de factores (RSP, SPHQ, VIG, IVE, IVW, IJH, SPY), top 1 semestral | 2007 | 6,3% | 10,3% | 10,0% (7 factores EW) | 9,3% | −58% / −55% | 2,4 | 9,5% / 5,9% vs 13,0% |
| 8. Baja volatilidad: 8 menos volátiles de los 30, semestral | 2004 | 11,0% | 10,4% | 22,5% (EW 30) | 11,5% | −29% / −55% | 8,3 | 12,1% / 14,5% vs 13,0% |

"Órdenes/año" cuenta cada compra o venta de un ticker (un cambio de activo son 2). Buy & hold estructural de los ETFs
de factor contra SPY (mismo período de cada uno): RSP +0,1 pp, IJH +1,2 pp, IVW 0, SPHQ −1,0, VIG −0,5, IVE −0,7;
desde 2015 todos pierden salvo IVW (+1,6 pp) y QQQ.

**Lectura por tesis**
- **GEM / ADM**: pierden por costos y por los latigazos (2020: sale abajo y vuelve arriba). ADM sin costos le gana al
  SPY (10,3% vs 9,8%), pero 4,6 órdenes por año a 1,14% se comen todo. Sin CEDEAR de bonos, "salir" rinde ~1%.
- **Volatility targeting**: sin costos empata con apalancar fijo 1,35x; los rebalanceos mensuales le cuestan 3,7% por año. Descartada.
- **Halloween**: pierde incluso sin costos; el verano también rinde.
- **Comprar el pánico**: le gana al SPY desde 2015 en 32 de 36 combinaciones, pero solo porque está apalancado en un
  mercado alcista: contra el S&P 1,2x fijo agrega 0,1 a 2,6 pp con t de 0,7 a 1,9, y hasta 2014 pierde contra el SPY con
  casi todas las combinaciones (en 2008 se apalancó en septiembre y siguió cayendo: −69%). Hoy está activa (VIX ≥ 30 el
  20-nov-2026) y la regla pediría 1,5x hasta mayo 2027.
- **Factores con CEDEAR**: ningún ETF de factor le gana al SPY de forma sostenida, y rotar entre ellos pierde 4 pp por año.
- **Baja volatilidad**: rinde algo más que el SPY con la mitad de caída (Sharpe 0,82 vs 0,63) y gana en 9 de 12
  combinaciones, pero en OOS el default pierde (12,1% vs 13,0%) y contra el equiponderado de los mismos 30 pierde por 11 pp.
  Es una versión defensiva del SPY, no una forma de ganarle. Elige hoy: QQQ, GLD, MCD, KO, PEP, V, WMT, JPM.
- **Paridad de riesgo SPY + oro apalancada**: la mejor de la ronda. Llevada a la volatilidad del SPY rinde 12,7% contra
  10,7% desde 2005 y gana en ambos tramos (2005-14: 12,1% vs 8,0%; 2015+: 13,3% vs 13,0%). Pero: en la práctica es ~60%
  oro + ~30% SPXL + ~10% SPY, así que depende de que el oro siga subiendo y descorrelacionado como en 2005-2026
  (GLD ~10% anual); desde 2015 apenas empata con caída mayor (−39% vs −34%); t = 0,6; y el nivel 19% se agregó a la
  grilla después de ver el resto. Cartera vigente (abr-2026, trimestral con banda): 51% SPY, 13% SPXL, 36% GLD.

**Ranking (qué seguir)**
1. Paridad de riesgo SPY + oro apalancada (4b): única que le gana al SPY en ambos tramos con pocas órdenes; vale paper trading, sabiendo que es una apuesta al oro.
2. Baja volatilidad en acciones: para la parte defensiva (mismo retorno que el SPY, mitad de caída). No supera al SPY.
3. Comprar el pánico con SPXL: solo si se acepta que es apalancamiento con reglas; no mejora a apalancar fijo de forma significativa.
4. Descartadas: GEM, ADM, volatility targeting, Halloween, rotación de factores.

Ninguna llega a t ≥ 2 contra su referencia con costos. El modelo E4 + sorpresa de earnings de rotacion_cartera
(t ≈ 3,5 contra el equiponderado) sigue siendo lo único con evidencia fuerte.
