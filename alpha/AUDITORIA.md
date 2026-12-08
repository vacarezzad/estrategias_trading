# Auditoría metodológica (fase 1.5, paso 1)

Todos los hallazgos están documentados **antes** de tocar el código. Cada uno tiene evidencia reproducible:
- `tests/test_alpha_engine.py`: 11 pruebas con carteras sintéticas. Antes de corregir: **7 pasan y 4 fallan**.
- Los chequeos de datos que se citan abajo.

Severidad:
- **C (crítica):** puede cambiar una conclusión.
- **M (media):** sesga números, pero no el signo.
- **B (baja):** cosmética o despreciable.

## A. Supervivencia y universo de acciones

| ID | Sev. | Hallazgo | Evidencia | Impacto |
|---|---|---|---|---|
| A1 | **C** | **El universo de acciones es 100% sobrevivientes.** yfinance no tiene precios de empresas deslistadas, adquiridas o quebradas. De los 1.420 tickers históricos del S&P 500, 959 tienen precio y **ninguna serie termina antes de oct-2026**. Cada acción que el backtest pudo comprar en 1998 o 2008 existe hoy. | Chequeo: 0 series con último dato < 2026-10-01 | Todo resultado de selección de acciones (B1, B2, ML, sector-momentum, momentum CEDEAR) elige solo entre ganadores futuros. El equiponderado PIT rinde 12,35% vs RSP 10,86% (2003+): **~+1,5%/año de sesgo** en el universo. Por estrategia puede ser mayor: momentum y calidad concentran en sobrevivientes. |
| A2 | **C** | **La cobertura PIT es baja al principio**: 39% en 1997, 47% en 2000, 55% en 2006, 67% en 2012, 80% en 2018, 94% en 2024. | `stock_engine.coverage_report()` | Antes de ~2012 el "S&P 500" del backtest es una muestra chica y sesgada (empresas que llegaron a 2026). Los IS 1998-2011 de B1 son poco confiables. |
| A3 | M | **Retorno terminal.** El motor trata un precio faltante como retorno 0 y sale al último precio en el siguiente rebalanceo, sin retorno de deslistado. Hoy no se activa (A1: no hay series que terminen), pero es incorrecto si se cargan datos con deslistadas. | Prueba `test_deslistado_aplica_retorno_terminal` falla | Sin efecto actual. Se corrige: retorno terminal configurable, por defecto −30% (Shumway 1997, deslistados por desempeño), con 0% y −100% como sensibilidad. |
| A4 | M | **Huecos de precios.** `pct_change(fill_method=None)` deja NaN el primer día después de un hueco y el motor lo toma como 0: **se pierde todo el movimiento ocurrido durante el hueco**. | Prueba `test_hueco_de_precios_no_pierde_el_movimiento` falla; en los datos hay 1 hueco (USBC, 1 día) | Despreciable en los datos actuales; se corrige igual. |
| A5 | M | **Recorte de retornos a [−95%, +300%]**: trunca quiebras reales (−100%) y saltos legítimos. | Prueba `test_sin_recorte_de_retornos_reales` falla; 52 retornos diarios fuera de rango en todo el panel, ninguno en períodos elegibles | Bajo hoy; se elimina el recorte por defecto. |
| A6 | M | **Reutilización de tickers y spin-offs mal ajustados en yfinance.** JCI 2007-07-02 −53% es la historia de Tyco (el JCI actual es la ex Tyco), con la escisión de Covidien/TE sin ajustar. DHR 2016-07-05 +61% (escisión de Fortive). Se descartaron 146 períodos con precio que arranca >30 días después del ingreso al índice. | Retornos diarios elegibles con |r|>40%: 76 (32 negativos, 44 positivos), la mayoría reales (2008-09) | Pocas observaciones, efecto acotado; se documentan y quedan como sensibilidad. |
| A7 | M | **Exclusión de tickers enteros** con ≥6 saltos diarios >50%: COMS, CPWR, DIGI, EP, FMCC, FNMA, GME, GNW, MCIC, MI, PARA, PMI, POM, STI, UPC, USBC. Algunos son datos basura (ticker reutilizado); otros son reales (GME, FNMA, GNW). | `S["quality"]` | Sesgo leve a favor (se sacan algunos perdedores reales). Se medirá el efecto de reincluirlos. |

## B. Backtester

| ID | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| B1 | OK | Ejecución t+1: la señal al cierre de t se ejecuta al cierre de t+1 y rinde desde t+2. | `test_ejecucion_t_mas_1`, `test_sin_fuga_de_informacion` pasan |
| B2 | OK | La deriva de pesos entre rebalanceos es correcta. | `test_deriva_de_pesos_sin_rebalanceo` pasa |
| B3 | OK | El costo se aplica sobre Σ|Δw|, incluida la compra inicial. | `test_costo_de_entrada` pasa |
| B4 | **C** | **Costo único de 1,14% por lado para todo:** ETFs muy líquidos, acciones, CEDEARs ilíquidos y SPXL. El costo real explícito en IOL Gold es comisión 0,5% + IVA (0,605%) más derechos 0,05% + IVA (0,06%) = **0,67%**. Además hay un spread o prima que va de ~0,2% (SPY, MSFT) a 1-3% (CEDEARs chicos). | Tarifario IOL (dic-2026); dispersión de la prima CEDEAR en Supabase (nov-dic 2026) | Sobrecastiga a las estrategias de ETF y castiga poco a las de CEDEARs ilíquidos. Se reemplaza por 3 escenarios por tipo de instrumento (sección C). |
| B5 | OK | Dividendos y splits: se usan precios ajustados de yfinance (retorno total). La retención de 30% sobre dividendos de CEDEARs no está modelada, ni en la estrategia ni en el SPY. | — |
| B6 | M | **Liquidez y capacidad no se modelan.** No hay límite por volumen. Con capital de ARS 0,5-1M no es restrictivo para CEDEARs líquidos, pero sí para los chicos. SPXL y TQQQ **no figuran** en la tabla de CEDEARs de Supabase: su liquidez no es verificable. | Supabase `cedear_ccl_diario` | — |
| B7 | OK | La liquidez residual rinde T-bill − 1% (caución/MM USD). El motor de acciones no permite apalancamiento. | — |
| B8 | OK | Retornos apalancados: el 3x sintético (3r − 2·T-bill − 2,2%) replica SPXL real (CAGR 27,2% vs 27,4% desde 2008-11, correlación 0,997) y TQQQ (38,4% vs 38,6%). El costo de 2,2% está calibrado contra SPXL, así que no es una validación independiente. | Chequeo de esta auditoría |
| B9 | B | `market_cap`: el factor de splits incluye los splits del mismo día. | Despreciable |
| B10 | B | Las etiquetas de ML usan el cierre de fin de mes y no t+1 (solo afecta el entrenamiento). | — |

## C. Costos

Se reemplazan por `alpha/costs.py`, con escenarios por lado:

| Componente | Optimista | Base | Conservador |
|---|---|---|---|
| Comisión (+IVA) | 0,363% (Platinum 0,3%) | 0,605% (Gold 0,5%) | 1,21% (hasta 1% para clientes referidos) |
| Derechos de mercado (+IVA) | 0,061% | 0,061% | 0,061% |
| Spread + prima: ETF líquido (SPY, QQQ, DIA, IVV) | 0,05% | 0,15% | 0,30% |
| Spread + prima: acción CEDEAR líquida | 0,15% | 0,30% | 0,60% |
| Spread + prima: CEDEAR ilíquido o apalancado (SPXL, TQQQ) | 0,30% | 0,60% | 1,20% |
| Financiación del apalancamiento | dentro del ETF 3x (2,2%/año sobre T-bill) | ídem | ídem + 0,5%/año |

Totales por lado:

| Tipo | Optimista | Base | Conservador |
|---|---|---|---|
| ETF líquido | 0,47% | 0,82% | 1,57% |
| Acción líquida | 0,57% | 0,97% | 1,87% |
| Ilíquido / 3x | 0,72% | 1,27% | 2,47% |

## D. Validación estadística

| Prueba | Hipótesis nula / alternativa | Hallazgo | Sev. |
|---|---|---|---|
| Bootstrap por bloques (`block_bootstrap_excess`) | H0: CAGR estrategia ≤ CAGR SPY; H1: mayor | Correcto, y es **la prueba adecuada para "más patrimonio"**. Bloques de 6 meses. | OK |
| Deflated Sharpe | H0: el Sharpe observado no supera al máximo esperado entre N pruebas con Sharpe verdadero 0 | (1) **N = 900 + conteo**: los 900 son una estimación a ojo de rondas anteriores, no reconstruida. (2) La varianza entre pruebas se **asume** (0,25 o 0,04), no se mide. (3) Se aplicó al retorno activo para juzgar GT-L, que **no mide patrimonio**. | **C** |
| PSR | H0: Sharpe verdadero ≤ 0 (o ≤ SR*) | Fórmula correcta (curtosis no excedente, (γ4−1)/4). | OK |
| Newey-West | H0: retorno activo medio = 0 | Correcto (rezagos 6 o 12). | OK |
| Memmel (Jobson-Korkie corregido) | H0: Sharpe estrategia = Sharpe SPY | Usa retornos **totales**, no en exceso de la tasa libre de riesgo. | M |
| Sharpe en `metrics` | — | Divide la media del exceso por el desvío del retorno total, no del exceso. | B (`test_sharpe_usa_desvio_del_exceso` falla) |
| Walk-forward GT | H0: la regla re-elegida con datos pasados no supera al SPY fuera de muestra | Correcto en espíritu. No cobra la transición al cambiar de parámetros. Solo re-elige las ventanas, no L ni off. | B |
| Ventanas móviles | % de ventanas de 5/10/20 años con CAGR > SPY | Correcto. Las ventanas se superponen: no son independientes (no es un test, es una descripción). | OK |
| p de operaciones (`exp_trades_lev`) | H0: el exceso medio de 14 operaciones no supera al de 14 ventanas al azar | La base de comparación usa ventanas superpuestas; no corrige por las 9 variantes probadas. | M |

## E. Otras observaciones

- **E1 (M).** El desempleo se toma de la serie **revisada actual** (BLS), no de los datos tal como se publicaron (vintage). Las revisiones de UNRATE son chicas (ajuste estacional, ~0,1 pp), pero pueden cambiar el signo de "desempleo vs media de 12 meses" cerca del umbral. Afecta a GT, GT-L y "caída sin recesión". Se mide con sensibilidad: rezago adicional y ruido de ±0,1 pp.
- **E2 (M).** La etapa A (factores French) estima los costos con una rotación **supuesta** por cartera, no medida.
- **E3 (C, fase B).** GT-L se comparó con SPY y con apalancamiento fijo 1,5x, pero **no** con exposición constante igual a su exposición media (1,38x), ni con benchmarks de beta (1,20) o volatilidad equivalente.
- **E4 (M).** El rezago del desempleo es inconsistente: 1 mes en overlay/trades, 2 en entradas. Ambos son válidos (BLS publica M en la primera semana de M+1, así que con señal a fin de mes M el último dato es M−1), pero conviene unificar.

## Plan de corrección (paso 2)

1. `lib.backtest`:
   - retorno terminal configurable (A3);
   - retornos calculados contra el último precio válido a través de huecos (A4);
   - sin recorte por defecto (A5);
   - costo por activo, que puede ser un vector (B4).
2. `lib.metrics`: Sharpe con el desvío del exceso. `memmel` con exceso sobre la tasa libre de riesgo.
3. `alpha/costs.py`: escenarios por tipo de instrumento.
4. Conteo de pruebas: N efectivo reconstruido con los experimentos de alpha/ y su correlación. El "900" se reporta solo como sensibilidad. La varianza entre pruebas se mide sobre las grillas.
5. Criterios de éxito separados (patrimonio / riesgo ajustado / drawdown) y benchmarks equivalentes (fase B).

## Defectos encontrados durante la fase 1.5 (después de la auditoría inicial)

- **B11. Reducciones de peso ignoradas (alto).** Con `keep_drift=True`, una posición que seguía en cartera con peso objetivo menor (p. ej. 100% → 80% SPY, o 100% → 75% SPY + 25% SPXL) no se reducía: el motor la mantenía y no le dejaba lugar a las nuevas. Corregido: si el objetivo de una posición que sigue cambia más de 10% respecto del objetivo anterior, se ejecuta el cambio. Las posiciones igual-ponderadas que siguen conservan su deriva. Test: `test_reduccion_de_exposicion_se_ejecuta`. Afectó la primera corrida de `exp_correcciones.main` (familias A, C, D y QQQ50, que parecían ganar) y las reglas `rs_vs_spy` de `exp_etf_rotacion`. Ambas se re-corrieron. No afecta los experimentos de exposición (`simulate`) ni la fase 1 (`regime_floor` no se usó).
- **B-RSP (medio).** El benchmark RSP se medía desde 2001 con precio faltante (quedaba en liquidez). Ahora se mide desde 2003-05, en el período común.
