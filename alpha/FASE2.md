# Proyecto Alpha, fase 2: validación independiente de las estrategias de exposición dinámica

Fecha: 2026-12-05. Solo investigación: no hay bot, no se tocó Supabase y no se hicieron operaciones. Las reglas se congelaron antes de esta evaluación y no se optimizó ningún parámetro.

## 0. Conclusión

**El criterio de éxito no se cumple: las estrategias siguen siendo una hipótesis.**

1. **Solo funcionan en EE.UU. y su ventaja sobre el mismo apalancamiento fijo se concentra en 1993-2008.**
   - Contra la exposición media constante (el benchmark que separa el timing del apalancamiento), los cuatro diseños ganan con claridad solo en 1993-2008, en buena parte por haber salido a tiempo en 2001-02 y 2008.
   - En 1955-1992 la ventaja es positiva pero no significativa (p entre 0,08 y 0,48).
   - En 2008-2026, el único período con SPY y SPXL reales, GT-L pierde contra el apalancamiento fijo (−1,1 pp por año) y el Combinado empata. El Pánico gana +1,4 pp, pero no es significativo (p 0,12).
2. **Corregida por selección, la evidencia de timing no sobrevive.** El Reality Check y el SPA sobre la familia de 288 reglas de la que salieron, cada una contra su propia exposición constante, no rechazan en ningún período (p ≥ 0,08). Contra buy & hold sí rechazan, pero eso mide el apalancamiento, no la habilidad.
3. **Cross-market: las reglas no se trasladan.** Probé 12 mercados con el desempleo local (Japón desde 1965, Reino Unido, Alemania, Francia, Canadá, Australia, Corea, España, Países Bajos, zona euro y Europa/Japón en USD). El promedio conjunto contra la exposición constante es negativo para las cuatro estrategias: GT-L −0,13 pp por año (p 0,56), Pánico −0,54 pp (p 0,90), Pánico con salida −0,23 pp (p 0,78) y Combinado −0,37 pp (p 0,71). Solo Canadá y España quedan positivos para GT-L, y ninguno es significativo.
4. **Operativamente, el CEDEAR SPXL es viable para el tamaño de Diego.**
   - Volumen mediano de unos USD 119 mil por día (el 10% de los días más flojos, unos USD 62 mil), frente a un capital de ARS 0,5-1 millón (unos USD 300-600).
   - Prima contra el valor teórico, medida relativa al CEDEAR SPY en barras de 5 minutos: mediana −0,05% y rango 5-95% de −0,34% a +0,16%. En los días de estrés de oct-nov 2026 se mantuvo dentro de ±1%.
   - Spread al cierre de 0,24% en la única foto disponible.
   - El costo modelado (1,27% por lado) es conservador frente a lo observado.
5. **Queda en marcha un registro prospectivo** (paper, sin operaciones) con la especificación congelada. La señal de fin de noviembre de 2026 ya está registrada. Para que corra todos los días hace falta que el workflow esté en la rama por defecto del repositorio.

## 1. Auditoría de la inferencia estadística

`lib.block_bootstrap_excess()` (fases 1 y 1.5) tenía tres problemas:

1. **No imponía la hipótesis nula.** Remuestreaba los pares de retornos y reportaba la fracción de remuestras con diferencia de CAGR ≤ 0. Esa distribución está centrada en la diferencia observada, así que el número es aproximadamente 1 − el nivel de un intervalo percentil unilateral, no un p-value de H0. Coincide con un p-value solo si la distribución es simétrica y pivotal.
2. Usaba bloques estacionarios de largo medio fijo (6 meses), sin análisis de sensibilidad.
3. Se aplicaba a cada comparación por separado, sin corregir por haber elegido la mejor de varias estrategias.

Lo nuevo está en `alpha/inference.py`, con tests en `tests/test_inference.py`:

- **H0: E[log(1+r_s) − log(1+r_b)] ≤ 0** (equivale a CAGR_estrategia ≤ CAGR_benchmark). H1: mayor.
- **Bootstrap bajo H0:** se recentran en cero las diferencias logarítmicas mensuales y p = P*(media* ≥ media observada). Esa es la versión principal. La versión studentizada se reporta como sensibilidad: da p más chicos y su calibración es menos confiable con 20-35 años de datos, así que no la uso para concluir.
- **Intervalos de confianza** percentil al 90% y al 95% del diferencial de CAGR.
- **Bootstrap circular por bloques de 6, 12, 24 y 36 meses**, con los mismos índices para todas las series (preserva la dependencia cruzada). Las conclusiones no cambian con el largo de bloque (`results/fase2/tests_cagr.csv`).
- **Corrección por selección:** Romano-Wolf stepdown entre las 4 estrategias congeladas; Reality Check de White y SPA de Hansen sobre la mejor; y los tres sobre la familia completa de 288 reglas (grilla GT de 256 más 32 variantes de pánico).
- El test de tamaño con datos simulados bajo H0 rechaza ≤ 10% al 5% nominal.

Comparación con la fase 1.5 (Combinado contra exposición constante, 1955-2026, bloque 12): el estadístico viejo daba 0,006, el p bajo H0 da 0,013 y el studentizado 0,001. En 1993-2026 para GT-L: viejo 0,067, nuevo 0,100. Los p-values de las fases anteriores quedan reemplazados por los de este documento.

## 2. Auditoría de benchmarks y datos

| Serie | Período | Uso |
|---|---|---|
| Mercado EE.UU. CRSP ponderado por capitalización (Ken French) | 1955-01 → 1992-12 | P1; **no es SPY** |
| SPY real (retorno total) | 1993-02 → 2026-11 | P2, P3, P23 |
| SPXL real | 2008-11 → 2026-11 | P3 |
| SPXL sintético (3r − 2rf − 2,2% anual) | antes de 2008-11 | solo simulación (P1, P2) |

- **Benchmarks** por período y con el mismo motor, costos y liquidez: buy & hold, exposición media constante, beta equivalente y volatilidad equivalente.
- **Desempleo:** serie revisada (por defecto) y point-in-time con las vintages trimestrales de la Fed de Filadelfia (desde 1965). Con datos point-in-time los resultados casi no cambian (sección 4).
- **Hallazgo de datos:** BLS no publicó el desempleo de octubre de 2025 (cierre del gobierno de EE.UU.). El promedio de 12 meses quedaba vacío por un año y `empleo_ok` daba falso en abr-oct 2026. No cambió ninguna exposición, porque la tendencia era alcista, pero la especificación congelada ahora lo trata explícitamente.
- **Error en datos auxiliares:** `alpha/data/cedear_ratios.csv` dice que el CEDEAR SPY es 20:1, pero empíricamente es **60:1** (verificado contra el CCL de GGAL). SPXL es 25:1, AAPL y QQQ 20:1.

## 3. Especificación congelada (`alpha/fase2_spec.py`, 2026-12-05)

- **Señales mensuales** al cierre del último día hábil del mes t.
  - NIVEL: SPY retorno total; CRSP antes de 1993.
  - DESEMPLEO: el último publicado, que en el backtest es el dato de t−1.
- **Reglas:**
  - tendencia_ok = NIVEL_t > promedio de los últimos 10 fines de mes.
  - empleo_ok = desempleo_(t−1) ≤ su promedio de 12 meses. Si falta un mes, vale el último publicado y el promedio usa los meses con dato.
  - peligro = no tendencia_ok y no empleo_ok.
  - caída = NIVEL_t ≤ 85% del máximo histórico.
  - pánico_activo = hubo (caída y empleo_ok) en alguno de los últimos 12 meses (12 meses desde la última señal válida).
- **Exposiciones:**
  - **A GT-L:** 1,5x; 0,5x en peligro.
  - **B Pánico:** 1x; 1,5x con pánico activo.
  - **B2 Pánico con salida:** igual que B, pero 1x en peligro.
  - **C Combinado (exploratoria):** 1,25x; 1,75x con pánico activo; 0,5x en peligro. Prioridad: peligro > pánico > normal.
- **Implementación:**
  - Si e ≤ 1, se pone e en SPY y el resto en liquidez. Si e > 1, (1 − w3) en SPY y w3 = (e − 1)/2 en SPXL.
  - Rebalanceo mensual ejecutado en t+1. La liquidez rinde la tasa de T-bills − 1 pp.
- **Costos base:** SPY 0,82% y SPXL 1,27% por lado. Escenario conservador: 1,57% / 2,47% más 0,5% anual de financiación del 3x.

## 4. Resultados recalculados (costos base, desempleo revisado)

p: bootstrap bajo H0, bloques de 12 / 24 meses. IC: intervalo del 90% de la diferencia de CAGR contra la exposición constante. Romano-Wolf: entre las 4 estrategias, contra la exposición constante, bloque 12.

### P1 1955-1992, mercado CRSP (3x sintético)
| Estrategia | CAGR | B&H | Exp. cte. | Beta eq. | Vol. eq. | Caída máx. (B&H / cte.) | p vs B&H | p vs cte. | IC 90% vs cte. | Romano-Wolf |
|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L | 12,9% | 11,0% | 12,0% | 11,8% | 11,9% | −46,8% (−48,2% / −62,0%) | 0,062 / 0,023 | 0,191 / 0,162 | −0,6 a +2,7 pp | 0,360 |
| B Pánico | 11,3% | 11,0% | 11,2% | 11,3% | 11,3% | −62,5% (−48,2% / −51,8%) | 0,352 / 0,386 | 0,480 / 0,499 | −1,3 a +1,2 pp | 0,480 |
| B2 Pánico + salida | 11,9% | 11,0% | 11,2% | 11,2% | 11,2% | −52,2% (−48,2% / −51,3%) | 0,045 / 0,053 | 0,084 / 0,105 | −0,1 a +1,5 pp | 0,209 |
| C Combinado | 12,9% | 11,0% | 11,6% | 11,4% | 11,6% | −44,4% (−48,2% / −57,2%) | 0,023 / 0,009 | 0,090 / 0,063 | −0,1 a +2,8 pp | 0,205 |

### P2 1993-2008, SPY real (3x sintético)
| Estrategia | CAGR | B&H | Exp. cte. | Beta eq. | Vol. eq. | Caída máx. (B&H / cte.) | p vs B&H | p vs cte. | IC 90% vs cte. | Romano-Wolf |
|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L | 11,9% | 7,0% | 6,4% | 6,9% | 6,7% | −43,3% (−47,5% / −60,6%) | 0,002 / 0,000 | 0,020 / 0,014 | +2,0 a +9,2 pp | 0,037 |
| B Pánico | 8,3% | 7,0% | 6,7% | 6,8% | 6,8% | −49,4% (−47,5% / −54,1%) | 0,071 / 0,058 | 0,048 / 0,042 | +0,1 a +3,0 pp | 0,048 |
| B2 Pánico + salida | 8,3% | 7,0% | 6,7% | 6,9% | 6,8% | −47,5% (−47,5% / −53,6%) | 0,052 / 0,046 | 0,040 / 0,037 | +0,2 a +2,9 pp | 0,047 |
| C Combinado | 12,0% | 7,0% | 6,5% | 6,9% | 6,8% | −38,5% (−47,5% / −58,0%) | 0,001 / 0,000 | 0,015 / 0,010 | +2,2 a +8,8 pp | 0,029 |

### P3 2008-2026, SPY y SPXL reales (único período totalmente replicable)
| Estrategia | CAGR | B&H | Exp. cte. | Beta eq. | Vol. eq. | Caída máx. (B&H / cte.) | p vs B&H | p vs cte. | IC 90% vs cte. | Romano-Wolf |
|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L | 16,5% | 13,9% | 17,6% | 16,0% | 16,5% | −46,0% (−33,7% / −44,6%) | 0,057 / 0,030 | 0,794 / 0,826 | −3,3 a +1,2 pp | 0,794 |
| B Pánico | 16,6% | 13,9% | 15,2% | 15,1% | 15,3% | −33,7% (−33,7% / −37,4%) | 0,029 / 0,022 | 0,118 / 0,114 | −0,3 a +3,5 pp | 0,266 |
| B2 Pánico + salida | 15,9% | 13,9% | 15,1% | 15,0% | 15,2% | −33,7% (−33,7% / −37,2%) | 0,036 / 0,028 | 0,200 / 0,186 | −0,7 a +2,5 pp | 0,370 |
| C Combinado | 16,8% | 13,9% | 16,8% | 15,5% | 16,2% | −40,0% (−33,7% / −42,3%) | 0,030 / 0,014 | 0,510 / 0,513 | −2,2 a +2,3 pp | 0,635 |

### P23 1993-2026, SPY real
| Estrategia | CAGR | B&H | Exp. cte. | Beta eq. | Vol. eq. | Caída máx. (B&H / cte.) | p vs B&H | p vs cte. | IC 90% vs cte. | Romano-Wolf |
|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L | 14,3% | 10,6% | 11,9% | 11,2% | 11,5% | −46,0% (−55,2% / −70,4%) | 0,002 / 0,002 | 0,100 / 0,102 | −0,2 a +5,4 pp | 0,100 |
| B Pánico | 12,6% | 10,6% | 11,2% | 11,1% | 11,1% | −55,2% (−55,2% / −61,1%) | 0,011 / 0,008 | 0,030 / 0,029 | +0,3 a +2,7 pp | 0,080 |
| B2 Pánico + salida | 12,3% | 10,6% | 11,1% | 11,0% | 11,1% | −55,2% (−55,2% / −60,8%) | 0,010 / 0,008 | 0,042 / 0,035 | +0,1 a +2,3 pp | 0,093 |
| C Combinado | 14,5% | 10,6% | 11,7% | 11,0% | 11,3% | −40,0% (−55,2% / −66,6%) | 0,001 / 0,000 | 0,051 / 0,053 | +0,5 a +5,6 pp | 0,093 |

### SIM 1955-2026, encadenada (solo referencia)
| Estrategia | CAGR | B&H | Exp. cte. | Caída máx. (B&H / cte.) | p vs B&H | p vs cte. | IC 90% vs cte. | Romano-Wolf |
|---|---|---|---|---|---|---|---|---|
| A GT-L | 13,6% | 10,8% | 12,0% | −46,8% (−55,2% / −70,3%) | 0,001 / 0,000 | 0,061 / 0,063 | +0,1 a +3,3 pp | 0,108 |
| B Pánico | 11,9% | 10,8% | 11,2% | −62,5% (−55,2% / −60,0%) | 0,026 / 0,029 | 0,083 / 0,091 | −0,2 a +1,6 pp | 0,108 |
| B2 Pánico + salida | 12,1% | 10,8% | 11,2% | −55,2% (−55,2% / −59,6%) | 0,003 / 0,003 | 0,015 / 0,013 | +0,3 a +1,6 pp | 0,037 |
| C Combinado | 13,7% | 10,8% | 11,6% | −44,4% (−55,2% / −65,4%) | 0,000 / 0,000 | 0,013 / 0,016 | +0,7 a +3,5 pp | 0,036 |

**Sensibilidad** (p vs exposición constante, bloque 12):

| Caso | Efecto |
|---|---|
| Desempleo point-in-time | P1: A 0,15, B2 0,14, C 0,07. P3: sin cambios. SIM: C 0,010, B2 0,021, A 0,042 |
| Costos conservadores | Bajan la diferencia 0,2-0,5 pp por año. SIM: C 0,040, B2 0,028, A 0,099 |

**Corrección por selección sobre la familia de 288 reglas** (`results/fase2/reality_check_familia_vs_cte.csv`; cada regla contra su exposición constante; bloque 12 / 24):

| Período | p Reality Check / SPA de la mejor regla | Romano-Wolf de GT-L | Romano-Wolf de Pánico 15%/12m | Reglas con diferencia > 0 |
|---|---|---|---|---|
| P1 1955-1992 | 0,61 / 0,64 | 0,77 | 0,98 | 73% |
| P2 1993-2008 | 0,10 / 0,08 | 0,11 | 0,22 | 100% |
| P3 2008-2026 | 0,39 / 0,42 | 0,93 | 0,51 | 11% |
| P23 1993-2026 | 0,11 / 0,12 | 0,38 | 0,19 | 100% |
| SIM 1955-2026 | 0,22 / 0,21 | 0,36 | 0,47 | 100% |

Contra buy & hold, el Reality Check sí rechaza (SIM p 0,005-0,021; P23 0,015-0,024). Pero eso mide que apalancarse dio más patrimonio que no hacerlo, no que el timing agregue algo.

**Lectura.** La ventaja frente al mismo apalancamiento fijo viene casi entera de 1993-2008. Antes es positiva pero no significativa, y en 2008-2026 desaparece para GT-L y el Combinado. El Pánico es el único que mantiene el signo en P2 y P3, pero en P1 empata y nunca sobrevive la corrección por familia.

## 5. Validación cross-market (`alpha/exp_fase2_intl.py`, `results/fase2/intl_*.csv`)

Reglas idénticas, sin reoptimizar. Para cada mercado: índice local, desempleo armonizado OECD (Reino Unido también ONS) con rezago de publicación de 1 mes (Canadá, Australia) o 2 meses (el resto), y tasa corta local OECD. MSCI Europe no está disponible desde acá (la API de MSCI no responde); lo reemplazo con el mercado europeo de Ken French en USD con retorno total. Los índices de yfinance son de precio (salvo el DAX), lo que afecta por igual a la estrategia y a la exposición constante.

| Mercado | Desde | B&H | A GT-L (vs cte., p) | B Pánico (vs cte., p) | B2 Pánico + salida (vs cte., p) | C Combinado (vs cte., p) |
|---|---|---|---|---|---|---|
| Japón (Nikkei 225) | 1965 | 6,7% | −0,4 pp (0,62) | −1,7 pp (0,99) | −1,2 pp (0,96) | −1,5 pp (0,86) |
| Reino Unido (FTSE 100) | 1984 | 5,4% | −0,7 (0,73) | −0,7 (0,83) | +0,2 (0,29) | −0,4 (0,66) |
| Alemania (DAX) | 1992 | 8,2% | 0,0 (0,45) | −0,9 (0,81) | 0,0 (0,51) | −0,1 (0,50) |
| Francia (CAC 40) | 1991 | 4,8% | −1,2 (0,85) | −0,4 (0,70) | −0,8 (0,82) | −1,8 (0,87) |
| Canadá (S&P/TSX) | 1980 | 6,5% | +1,1 (0,18) | +0,2 (0,37) | +0,8 (0,07) | +1,6 (0,10) |
| Australia (ASX 200) | 1993 | 4,6% | −1,1 (0,92) | −0,1 (0,58) | 0,0 (0,48) | −0,8 (0,88) |
| Zona euro (Euro Stoxx 50) | 2008 | 2,6% | −1,4 (0,74) | −1,5 (0,95) | −1,3 (0,89) | −2,4 (0,83) |
| Corea (KOSPI) | 1997 | 7,6% | −2,4 (0,94) | −0,5 (0,71) | −1,1 (0,83) | −2,9 (0,92) |
| Países Bajos (AEX) | 1993 | 6,0% | −1,3 (0,75) | −1,4 (0,91) | −1,3 (0,87) | −2,4 (0,86) |
| España (IBEX 35) | 1994 | 5,3% | +2,6 (0,09) | +0,3 (0,39) | +0,6 (0,29) | +2,4 (0,15) |
| Europa (Ken French, USD) | 1991 | 8,0% | −0,7 (0,65) | −0,7 (0,75) | −0,3 (0,63) | −0,9 (0,69) |
| Japón (Ken French, USD) | 1991 | 3,3% | +1,0 (0,22) | −0,1 (0,56) | +0,4 (0,32) | +1,2 (0,21) |
| **Conjunto (promedio entre mercados, desde 1984)** | | | **−0,13 pp (0,56)** | **−0,54 pp (0,90)** | **−0,23 pp (0,78)** | **−0,37 pp (0,71)** |

En casi todos los mercados las estrategias rinden menos que el buy & hold y tienen caídas mayores: en índices de menor retorno, el apalancamiento pierde por volatilidad. En Japón la regla de pánico queda activa casi permanentemente después de 1990, porque el índice nunca recuperó el máximo de 1989. Ese es un punto débil de medir la caída contra el máximo histórico.

## 6. Registro prospectivo (`alpha/paper/`, workflow `.github/workflows/alpha_paper.yml`)

- Corre cada día hábil a las 16:30 (hora argentina), dentro de la rueda de BYMA. Solo registra: no envía órdenes ni toca cuentas.
- Los archivos son de solo agregado:
  - `libro.csv`: foto del libro de data912 (mejor compra/venta, cantidades, último, volumen) para SPY, SPXL, SPYD y SPXLD.
  - `senales.csv`: por estrategia y fin de mes. Registra la hora, los indicadores disponibles (nivel, SMA10, máximo, caída, desempleo de t−1 tal como lo publica BLS ese día y su promedio de 12 meses), las cinco señales, la exposición objetivo, los pesos SPY/SPXL/liquidez, los precios de referencia (NYSE y BYMA al fin de mes) y la exposición constante equivalente fijada ex ante (A 1,379; B 1,120; B2 1,104; C 1,263).
  - `ejecuciones.csv`: la primera corrida dentro de la rueda posterior a la señal "ejecuta" a la punta del libro. Registra precio ejecutable, precio medio, spread, cantidad disponible en la punta, costo del modelo y costo efectivo sobre la cartera.
  - `seguimiento.csv`: es derivado y se recalcula de los anteriores. Lleva el valor diario en USD de cada estrategia, de SPY buy & hold y de la exposición constante equivalente, con deriva entre rebalanceos y costos efectivos descontados.
- **Estado:** la señal del 2026-11-30 quedó registrada (A 1,5x, B 1x, B2 1x, C 1,25x; tendencia y empleo sanos, sin peligro ni pánico, caída desde el máximo −5,9%). La ejecución queda pendiente hasta la primera corrida en horario de rueda.
- **Pendiente para activarlo:** GitHub solo ejecuta los cron desde la rama por defecto del repositorio (`claude/project-thread-1e2h42`). Hasta que el workflow llegue ahí, solo corre a mano.
- **Regla de evaluación:** no se modifica la estrategia durante el período (propuesta: 24 meses). Al final se compara cada estrategia contra la exposición constante equivalente con costos efectivos.

## 7. Viabilidad del CEDEAR SPXL (`alpha/exp_spxl_cedear.py`, `results/fase2/spxl_cedear_*.csv`)

| Métrica | Valor | Fuente |
|---|---|---|
| Inicio de cotización | 2025-06-10 (360 ruedas con datos) | yfinance SPXL.BA |
| Ratio | 25:1 (verificado empíricamente) | precio vs subyacente y CCL |
| Volumen diario operado | mediana USD 119 mil; 10% de los días más flojos, USD 62 mil; últimos 60 días, USD 142 mil | yfinance |
| Días sin operaciones | 0% | yfinance |
| Spread al cierre | 0,24% (SPXL), 0,23% (SPY); SPXLD (en dólares) 2,7% | data912, una foto (vie 4-dic) |
| Profundidad en las puntas al cierre | compra 11 / venta 3.004 CEDEARs (unos ARS 0,2 millones / 49 millones) | data912 |
| Prima vs valor teórico (relativa al CEDEAR SPY), barras de 5 minutos | mediana −0,05%; 5-95%: −0,34% a +0,16%; desvío 0,17% | yfinance 5m, sep-dic 2026 |
| Prima al cierre diario | mediana −0,04%; 5-95%: −0,52% a +0,46% | yfinance diario |
| Estrés (días de mayor caída del SPXL) | 5-nov-2026 (−13,1%): prima intradía −0,9% a +0,4%, USD 0,57 millones operados. 20-nov-2026 (−10,5%): −0,85% a +0,3% | 5m |
| Costo modelado por lado | 1,27% (comisión 0,5% + derechos 0,05% + IVA, más 0,6% de spread y slippage) | `costs.py` |

- **Lectura:** para Diego (ARS 0,5-1 millón, unos USD 300-600) el tamaño es irrelevante frente al volumen. El costo efectivo esperado es comisión + derechos (~0,67%) + medio spread (~0,12%) ≈ 0,8% por lado, por debajo del 1,27% modelado.
- **Cuidado 1:** el "+7,4%" de prima al cierre del 20-nov es un artefacto de horario. BYMA cierra a las 17:00 ART y NYSE a las 18:00 ART en invierno boreal. Con precios alineados en el tiempo, la prima fue de −0,1%.
- **Cuidado 2:** solo hay una foto del libro, tomada al cierre de un viernes. La distribución real de spreads y profundidad durante la rueda la va a dar `libro.csv`.
- **Cuidado 3:** el CEDEAR no vivió todavía un crash del tipo de 2008 o 2020 (la mayor caída diaria de SPY desde jun-2025 fue de −4,4%, el 5-nov-2026).

## 8. Limitaciones pendientes

1. **No hay muestra independiente para EE.UU.** Todas las reglas se diseñaron con datos de 1955-2026. Las únicas validaciones independientes posibles eran otros mercados, que fallaron, y el futuro (registro prospectivo).
2. El tramo 3x anterior a 2008-11 es sintético (validado contra SPXL real, pero sin los costos de los ETF apalancados en crisis como 1987).
3. El desempleo point-in-time usa vintages trimestrales. Los meses entre vintages se completan con la primera publicación posterior (aproximación).
4. Cross-market: índices de precio sin dividendos, tasas locales incompletas (Japón: tasa 0 antes de 1985 y tasa de call entre 1985 y 2002; Euro Stoxx sin tasa) y sin MSCI Europe.
5. El libro del CEDEAR SPXL tiene una sola foto. Faltan spread y profundidad en rueda, y su comportamiento en un crash.
6. El registro prospectivo necesita el workflow en la rama por defecto para correr todos los días.

**Veredicto:** la evidencia no es independiente (falla fuera de EE.UU.) ni reproducible en el único período con instrumentos reales (2008-2026, contra el apalancamiento fijo). La implementación sí es operativamente viable. Las estrategias siguen siendo una hipótesis. Lo único que se puede afirmar con confianza es que apalancarse moderadamente con SPXL dio más patrimonio que SPY en EE.UU., con caídas mayores, y eso no requiere timing.
