# Rotación sectorial Valor + Momentum (11 Select Sector SPDR)

**Conclusión corta: no funciona, ni siquiera sin costos.** De 792 configuraciones, solo el 3% le gana a
SPY B&H en 2000-2026 (la mejor por +1,7 pp/año, sin significancia) y ninguna le gana en el tramo
fuera de muestra 2015-2026. Sin costos, el 15% le gana al equal weight de los 11 sectores (mediana -1,2 pp).
Con costos de CEDEAR en IOL (1,14% por lado), las versiones mensuales pierden 5 a 9 pp/año contra SPY.

## Lógica de la estrategia

Cada mes (o trimestre) se rankean los sectores por **valor** (más barato primero) y por **momentum**
(mejor retorno de 3, 6 o 12 meses), se promedian los rangos y se compran en partes iguales los top 3 o 4.
La idea es comprar sectores baratos que ya empezaron a subir: el valor solo compra "cuchillos que caen" y el
momentum solo compra caro; combinados, en teoría, se cubren entre sí (Asness, Moskowitz y Pedersen 2013,
*Value and Momentum Everywhere*: correlación negativa entre ambos factores).

Variantes conocidas:
- **Solo momentum** (Faber, "Relative Strength Strategies", 2010): top 3 por retorno 3-12 meses.
- **Cheapskate** (solo valor): los 3 sectores con menor P/E.
- **Bridesmaid**: en enero comprar el sector que salió *segundo* el año anterior (el primero suele revertir).
- **Filtro de tendencia**: solo invertir si SPY está sobre su SMA 200; si no, liquidez.
- Top 3 vs top 4, mensual vs trimestral, **buffer** (no vender un sector mientras siga en el top k+2).

## Implementación con CEDEARs

Los **11 ETFs tienen CEDEAR en BYMA**. XLE y XLF ya existían; XLK, XLV, XLP, XLI, XLY, XLB, XLC y XLRE
se agregaron en enero de 2025 ([BYMA](https://www.byma.com.ar/newsroom/se-incorporan-13-nuevos-cedears-de-etf-al-mercado-argentino));
XLU también cotiza. Liquidez en BYMA (promedio diario dic-2026, ARS): XLV 675M, XLP 576M, XLE 528M,
XLU 344M, XLK 241M, XLI 108M, XLRE 79M, XLC 67M, XLB 29M, XLY 26M; XLF sin dato en la base (cotiza como
BCBA:XLF, volumen bajo). Ratios: XLK 46, XLY 43, XLV 29, XLI 28, XLC 19, XLB 18, XLP 16, XLU 15, XLRE 9, XLE 2.
Se backtestea también el **universo líquido de 8** (sin XLF, XLY, XLB).

## Valor point-in-time (la limitación importante)

No hay P/E histórico por sector gratis, y usar el P/E de hoy para el pasado es leakage. Se usaron tres
proxies que sí se conocían en cada fecha:
- `dy`: dividend yield trailing 12 meses del ETF (dividendos con fecha ex en los últimos 365 días / precio sin ajustar).
  Coincide con el yield que publica yfinance hoy (XLE 2,4%, XLU 2,7%, XLK 0,5%).
- `dyz`: ese yield contra su propia historia de 5 años (barato respecto de sí mismo; corrige que tecnología siempre rinde poco).
- `rev5`: menos el retorno de 5 años (proxy de valor de Asness et al. para activos sin balance).

El P/E real habría que armarlo sumando el EPS de cada constituyente desde SEC EDGAR con la composición
histórica de cada sector (que no es pública gratis; con la composición de hoy hay sesgo de supervivencia).
No se hizo. Es posible que el P/E real funcione distinto que el dividend yield, pero el resultado del factor
valor puro (abajo) no lo vuelve prometedor. **Para la selección de hoy sí se usa el P/E trailing actual.**

## Supuestos del backtest

Mismo motor que el resto del repo (`bt/engine.py`): señal al cierre del primer día hábil del mes,
ejecución a la **apertura siguiente**, **0,94% por lado + 0,2% slippage**, SPY B&H paga su entrada,
liquidez sin rendimiento. Universo variable: un sector entra cuando tiene historia para su ventana de momentum (XLRE nace
oct-2015, XLC jun-2018); si a un sector le falta historia para el valor, recibe rango neutro. Tramos: IS 2000-2014,
OOS 2015-2026. El default se fijó antes de mirar: momentum 6m + `dy`, 50/50, top 3, mensual.

## Resultados (2000-01 a 2026-12, con costos IOL)

| Estrategia | CAGR | Vol | Sharpe | Max DD | Ops/año | CAGR 2010+ | CAGR OOS 2015+ |
|---|---|---|---|---|---|---|---|
| **SPY B&H** | **8,0%** | 19,3% | 0,50 | -55% | 0 | 13,5% | 13,0% |
| **EW 11 sectores** (rebalanceo anual) | **8,6%** | 17,8% | 0,56 | -53% | 4 | 12,2% | 11,1% |
| Valor+Momentum default (6m, dy, top3, mensual) | 1,0% | 17,5% | 0,15 | -51% | 28 | 3,4% | 2,1% |
| idem trimestral | 4,6% | 17,9% | 0,34 | -54% | 14 | 6,9% | 6,9% |
| idem + filtro SMA200 | 0,5% | 13,5% | 0,10 | -54% | 25 | -2,7% | -4,5% |
| Valor+Momentum 12m top 4 | 3,6% | 17,5% | 0,29 | -52% | 27 | 5,6% | 5,5% |
| Solo momentum 6m top 3 | -0,6% | 18,6% | 0,06 | -56% | 30 | 1,8% | 1,3% |
| Solo momentum 12m top 3 | 1,8% | 18,5% | 0,19 | -55% | 26 | 5,4% | 4,7% |
| Cheapskate (solo valor, dy) top 3 | 6,8% | 19,5% | 0,44 | -65% | 16 | 10,5% | 9,8% |
| Cheapskate (solo valor, rev5) top 3 | 6,2% | 21,6% | 0,39 | -63% | 17 | 10,8% | 9,9% |
| Bridesmaid | 3,3% | 21,8% | 0,26 | -64% | 2 | 6,9% | 3,3% |
| Default sobre 8 CEDEAR líquidos | 3,8% | 16,6% | 0,31 | -49% | 26 | 7,5% | 6,0% |
| Elegida en IS por Sharpe (valor dy, SMA200, buffer 2) | 6,0% | 13,0% | 0,52 | -47% | 13 | 3,5% | **1,3%** |

La elegida en IS tuvo Sharpe 0,86 en 2000-2014 y 0,16 en 2015-2026: la correlación entre el Sharpe IS y
el OOS de las 792 configuraciones es **-0,11** (lo que anduvo antes no predice lo que anda después).

### El problema son los costos, pero no solo los costos

CAGR 2000-2026 según costo por lado (`results/costos.csv`):

| Costo por lado | 0% | 0,1% | 0,25% | 0,5% | 1,14% (IOL) |
|---|---|---|---|---|---|
| Default mensual | 8,8% | 8,1% | 7,1% | 5,3% | 1,0% |
| Solo momentum 12m | 8,7% | 8,1% | 7,2% | 5,7% | 1,8% |
| Cheapskate dy | 8,4% | 8,3% | 8,1% | 7,7% | 6,8% |
| Valor+Mom 12m top 4 | 9,3% | 8,8% | 8,0% | 6,8% | 3,6% |
| EW 11 sectores | 8,7% | 8,7% | 8,7% | 8,7% | 8,6% |
| SPY B&H | 8,0% | 8,0% | 8,0% | 8,0% | 8,0% |

Con costo cero la estrategia empata con el EW de los sectores (8,8% vs 8,7%). O sea, **la selección de
sectores no agrega nada desde 2000**; lo poco que le gana a SPY sin costos viene de pesar parejo los
sectores (menos tecnología en 2000-2002), no del ranking. Una rotación mensual cambia ~1 sector por mes:
2,3% de ida y vuelta sobre un tercio de la cartera son ~9% al año en un broker argentino.

## Sensibilidad (mediana de la grilla, `results/sensibilidad.csv`)

- **Peso del valor**: es lo único que mueve la aguja, porque reduce la rotación. CAGR mediana 2,6% con 0%
  de valor (solo momentum) → 5,6% con 100% (solo valor). Sin costos da todo lo mismo (7,4-7,8%).
- **Momentum 3/6/12m**: 2,5% / 4,2% / 3,8%. 3 meses es el peor (más rotación).
- **Top 2/3/4**: 2,7% / 3,7% / 4,2%. Más sectores = más parecido al EW = mejor.
- **Mensual vs trimestral**: 2,7% vs 4,2%. **Buffer 0 vs 2**: 2,5% vs 4,4%.
- **Filtro SMA200**: baja el drawdown mediano (-58% a -48%) pero resta 1,1 pp de CAGR en todo el período
  y 6,8 pp en OOS (2015-2026 tuvo muchas caídas cortas: 2018, 2020, 2022, 2025).
- Mapa top 3, mensual, sin buffer, `dy` (CAGR con costos):

| Momentum \ peso valor | 0 | 0,25 | 0,5 | 0,75 | 1 |
|---|---|---|---|---|---|
| 3m | -3,7% | -3,7% | -2,0% | 4,6% | |
| 6m | -0,6% | -0,5% | 1,0% | 5,1% | 6,8% |
| 12m | 1,8% | 1,5% | 1,6% | 5,7% | |

Grilla: mom {3,6,12} × valor {dy, dyz, rev5} × peso {0, .25, .5, .75, 1} × top {2,3,4} × {M, Q} × SMA200
{no, sí} × buffer {0, 2} = 792 combinaciones únicas. Distribución en `results/curvas_y_grilla.png`.

## Selección actual (cierre 2026-12-04)

| Versión | Top 3 | Top 4 |
|---|---|---|
| Default (6m + dividend yield) | XLE, XLP, XLV | + XLRE/XLU (empate) |
| 12m + dividend yield | XLE, XLP, XLRE | + XLV/XLB (empate) |
| **"De libro": P/E trailing actual + momentum 6m** | **XLE, XLF, XLP** | + XLU/XLB (empate) |
| P/E trailing actual + momentum 12m | XLE, XLB, XLF | + XLP |
| Solo momentum 6m / 12m | XLV, XLP, XLE / XLE, XLV, XLP | |
| Cheapskate dy / P/E | XLRE, XLU, XLE / XLE, XLF, XLC | |
| Con filtro SMA200 | **liquidez** (SPY 728,1 < SMA200 732,4) | |

P/E trailing hoy (yfinance): XLE 13,9 · XLF 16,0 · XLC 17,2 · XLU 18,5 · XLB 23,8 · XLK 24,7 · XLY 25,1 ·
XLP 26,6 · XLI 26,9 · XLRE 29,6 · XLV 31,7 (SPY 22,1). Forward P/E no viene para ETFs. Todo
`results/seleccion_actual.csv`.

La señal más consistente entre versiones es **XLE** (más barato por P/E y por yield, y el mejor momentum
de 12 meses, +41%), y después XLP. Tecnología (XLK) sale última en casi todas.

## Archivos

- `backtest.py`: estrategias, grilla, IS/OOS, costos, sensibilidad, selección actual y gráfico.
- `download_sector_data.py`: XLRE, dividendos, precios sin ajustar y P/E actual (corre en GitHub Actions
  dentro del workflow semanal, porque el container no llega a Yahoo).
- `results/`: `resumen.csv` (estrategias con nombre por tramo), `grilla.csv` (las 792), `sensibilidad.csv`,
  `mapa_cagr_k3/k4.csv`, `costos.csv`, `seleccion_actual.csv`, `curvas.csv`, `curvas_y_grilla.png`.

Correr: `python sector_rotation/backtest.py` (~4 min con 4 núcleos).
