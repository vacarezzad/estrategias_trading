# Rotación apalancada: S&P 3x + filtro SMA 200 (Gayed & Bilello)

**Regla:** cada día, al cierre, si SPY > SMA 200 de SPY → 100% en el ETF 3x del S&P; si no → 100% en T-bills.
Sin stops ni otros filtros; solo se opera cuando cambia la señal. Paper original: Gayed & Bilello,
*Leverage for the Long Run* (2016, datos 1928-2015).

**Código:** `python lev_rotation/backtest.py` (lee `data/prices`, escribe `results/` y `SENAL.md`).

## Implementación con CEDEARs (IOL / BYMA)

| Pata | Paper | Lo que existe en BYMA | Usado en el backtest |
|---|---|---|---|
| Riesgo | UPRO (ProShares 3x) | **CEDEAR SPXL** (Direxion Daily S&P 500 Bull 3X, ratio 25:1, desde jun-2025). UPRO no tiene CEDEAR. | Precios reales de SPXL (2009+). UPRO y SPXL rinden prácticamente igual (CAGR 30,9% vs 30,7% desde 2009). |
| Defensa | BIL (T-bills 1-3 meses) | **No hay CEDEAR de T-bills** (ni BIL, SHV, SGOV, IEF ni TLT). | 3 escenarios: BIL real, USD al 1% anual, USD al 0%. |

Sustituto de T-bills operable en IOL, en orden de preferencia:
1. **Caución colocadora en USD** (IOL, desde USD 100, 1 a 120 días hábiles, tasa conocida de antemano, sin costo de entrada/salida relevante). Rinde bastante menos que un T-bill (~1-2% anual vs ~4%).
2. **FCI money market USD** (rescate T+0/T+1; TNA ~0,7% a mayo-2026 según PPI).
3. **Quedarse en USD MEP** (0%).

Las letras/ON cortas en USD agregan riesgo argentino y no son "cash" para esta regla. La diferencia entre
BIL y USD al 1% casi no mueve el resultado (la estrategia está ~85% del tiempo en SPXL): -0,1 pp de CAGR.

**Ratio y CCL:** el CEDEAR SPXL cotiza en ARS = precio SPXL / 25 × CCL implícito. Medido en USD, el CCL afecta
igual a la estrategia y a SPY; lo que pesa es la **prima/descuento** del CEDEAR respecto al CCL al entrar y salir.
En CEDEARs de ETF líquidos (QQQ, IVV, nov-2026) esa prima oscila con desvío ~1% diario; SPXL es bastante
menos líquido, así que se modela como slippage extra en el escenario `iol_spread_ancho`. Con 500k-1M ARS el
tamaño no es problema, pero hay que operar con límite y mirar la punta.

**Horario:** NYSE cierra 18:00 ART y BYMA 17:00 ART, así que la señal "al cierre de SPY" llega con BYMA cerrado.
- `open` (default): señal con el cierre de t, se opera a la apertura de t+1.
- `close`: idealizado. En la práctica equivale a mirar SPY ~16:45 ART y operar antes del cierre de BYMA.

## Resultados 2009-06-26 → 2026-12-04 (caución USD 1%)

| Estrategia | Ejecución | Costos | CAGR | Vol | Sharpe | Sortino | MDD | Peor año | Lados/año | % invertido |
|---|---|---|---|---|---|---|---|---|---|---|
| SPXL/SMA200 | open | sin costos | 20,2% | 36,4% | 0,65 | 0,88 | -58% | -35% | 5,3 | 85% |
| SPXL/SMA200 | close | sin costos | 23,1% | 36,3% | 0,72 | 0,98 | -52% | -39% | 5,3 | 85% |
| SPXL/SMA200 | open | IOL 1,14%/lado | **13,1%** | 36,6% | 0,48 | 0,65 | -65% | -45% | 5,3 | 85% |
| SPXL/SMA200 | close | IOL 1,14%/lado | 15,8% | 36,4% | 0,55 | 0,74 | -62% | -49% | 5,3 | 85% |
| SPXL/SMA200 banda ±2% | open | IOL | 21,0% | 37,5% | 0,66 | — | -56% | -41% | 1,6 | 84% |
| **SPY B&H** | — | IOL | **14,5%** | 17,1% | 0,80 | 1,12 | -34% | -18% | — | 100% |
| UPRO B&H | — | IOL | 30,7% | 51,1% | 0,75 | 1,06 | -77% | -57% | — | 100% |
| SPY/SMA200 (1x) | open | IOL | 3,0% | 12,5% | 0,19 | 0,25 | -39% | -26% | 5,3 | 85% |

"Lados/año" = compras + ventas (5,3 ≈ 2,7 idas y vueltas por año). Tablas completas: `results/resumen_2009_hoy.csv`.

### Lectura
- **Con costos de IOL y la regla exacta (SMA 200 sin banda) no le gana a SPY B&H** (13,1% vs 14,5%) y tiene el
  doble de volatilidad y casi el doble de drawdown. Sin costos sí le gana (20%), así que el problema es el whipsaw:
  ~93 operaciones en 17 años, cada una a 1,14% sobre un activo 3x.
- **Ejecutar al cierre vale ~3 pp/año** frente a la apertura siguiente: los gaps overnight de un 3x son grandes.
- **El filtro no protegió en los crashes rápidos:** 2020 (MDD -53%, el precio cruzó la SMA cuando ya había caído) y
  2022 (-45% en el año estando solo 19% del tiempo invertido: 15 operaciones de entrar y salir en rebotes).
- **2009-hoy es el mejor escenario posible para un 3x** (17 años de mercado alcista): UPRO B&H hizo 30,7% con
  MDD -77%. El backtest de estrés 1999-2009 con 3x sintético (calibrado contra SPXL real) muestra lo contrario:
  SMA200 sin banda **-11,7%/año con MDD -87%** (con costos IOL); SPY B&H -0,1%.

### Sensibilidad (open, IOL, caución 1%) — `results/sensibilidad.csv`

CAGR por lookback y banda (confirmación 1 día):

| Lookback | sin banda | ±1% | ±2% | ±3% | ±5% |
|---|---|---|---|---|---|
| 150 | 11,5% | 14,2% | 19,0% | 22,4% | 20,5% |
| 200 | 13,1% | 14,4% | 21,0% | 20,4% | 20,9% |
| 250 | 9,0% | 15,4% | 14,9% | 18,0% | 18,1% |

- Sin banda, 150/200/250 dan 9-13%: **todos por debajo de SPY** con costos. El 200 no es especial.
- **La banda es lo que más ayuda**, y de forma consistente: con ±2% o más baja a 1-2 cambios por año y el CAGR
  sube a 15-22% en casi toda la grilla. Exigir 3 días de confirmación logra algo parecido.
- Elegir "la mejor celda" (150 ±3%: 22,4%) es sobreajuste: la grilla es ruidosa (±3 pp entre celdas vecinas).

### Fuera de muestra y estrés
- 2016-hoy (después de publicado el paper), con costos IOL: SMA200 13,8% vs SPY 14,1%; con banda ±2%: 17,4%.
- 1999-hoy con 3x sintético, costos IOL: SMA200 3,0% (MDD -89%); banda ±2%: 13,2% (MDD -59%); SPY 8,8% (MDD -55%).

## Riesgos
1. **Volatility decay:** un 3x diario pierde valor en mercados laterales volátiles (2000, 2011, 2015, 2022). El filtro
   saca del mercado en tendencias bajistas largas, no en serruchos alrededor de la media.
2. **Path dependency / gaps:** un crash de 1-2 semanas (1987, 2020, abril 2025) llega antes que la señal. Un -20% del
   S&P en un día deja al 3x en -60%; el ETF puede quedar muy dañado antes de salir.
3. **Overfitting del lookback y la banda:** la regla viene de un paper que miró 1928-2015; el resultado depende
   mucho de parámetros elegidos mirando la historia.
4. **Costos y microestructura en BYMA:** SPXL CEDEAR tiene menos volumen y prima más volátil que SPY. Cada punto de
   costo por lado resta ~5 pp de CAGR en la regla sin banda.
5. **Costo de financiamiento:** los 3x pagan ~2× la tasa corta + ~1,3% de spread de swaps + 0,9% de gastos. Con tasas
   al 4%, el 3x necesita que el S&P suba bastante solo para empatar.
6. Impuestos no modelados.
