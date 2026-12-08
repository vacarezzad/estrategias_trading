# Proyecto Alpha, fase 1.5: auditoría, revalidación y nuevas hipótesis

> Los p-values de este documento se calcularon con un bootstrap que no imponía la hipótesis nula. Quedan reemplazados por los de [FASE2.md](FASE2.md).

Fecha: 2026-12-05. Esto es solo investigación: no se tocó Supabase, no hay bot y no se hicieron operaciones.
El código y los resultados están en `alpha/`. Cada experimento queda contado en `results/conteo_pruebas.json`.

## 0. Resumen

1. **Ninguna estrategia de selección le gana a su propio universo con evidencia.** Probé momentum entre CEDEARs (648 configuraciones), rotación de ETFs y sectores (410) y calidad + sorpresas de ganancias + momentum (75). En el universo point-in-time (los miembros del S&P 500 de cada momento que hoy tienen CEDEAR) ninguna supera de forma consistente a la cartera igual-ponderada del mismo universo.
2. **Los éxitos aparentes de selección venían de sesgos de datos.** El primero es usar la lista de CEDEARs de hoy, que incluye nombres que se listaron justamente porque venían subiendo: es información del futuro. El segundo es trabajar solo con empresas sobrevivientes. Medí la escalera de sesgo: la igual-ponderada del S&P 500 vía RSP rinde 11,3% anual; con precios disponibles, 12,2%; restringida a lo que hoy tiene CEDEAR, 14,5%; y con todos los CEDEARs actuales, 16,4%.
3. **Lo que sí acumula más patrimonio que SPY es la gestión de la exposición, y casi todo el resultado viene de la exposición y del apalancamiento.**
   - La candidata principal es el **Combinado**: 1,25x normal, 1,75x durante 12 meses tras una caída del 15% con empleo sano y 0,5x en "zona de peligro" (tendencia bajista y desempleo en suba).
   - 1955-2026: 13,6% anual contra 10,9% de SPY, con caída máxima de −46% contra −55%.
   - Le gana a SPY en el 100% de las ventanas móviles de 10 años y en las cuatro subépocas.
   - Supera en patrimonio a los benchmarks de beta y de volatilidad equivalentes (p 0,001 y 0,012).
   - Frente a la exposición media constante (1,26x) gana 1,8 pp por año (p 0,024 en 1955-2026 y p 0,077 en 1995-2026 con datos reales).
4. **La evidencia de habilidad de timing no sobrevive la corrección por pruebas múltiples.** El Sharpe deflactado de los retornos activos da como máximo 0,53, cuando el umbral es 0,95. Desde 2010 el timing no aporta frente a la exposición constante (−0,2 pp por año) y en los últimos 5 años la candidata pierde 3,2 pp por año contra SPY.
5. **La regla más limpia es "pánico con empleo sano"**: agregar 0,5x con SPXL durante 12 meses tras una caída del 15%.
   - Tiene pocas señales (unos 14 episodios desde 1955) y ningún parámetro ajustado al período reciente.
   - Con datos reales de 1995-2026 le gana a SPY (p < 0,001) y a la exposición constante (p 0,02), y suma +1,8 pp en los últimos 5 años.
   - Con la muestra larga de 1955-2026 frente a la exposición constante solo es significativa con salida por zona de peligro (p 0,018).

**Conclusión honesta.** No encontré una fuente de alfa que sobreviva una validación independiente. El mercado no es "imbatible", pero lo que sistemáticamente produjo más patrimonio que SPY fue tomar más exposición, apalancado con SPXL, y sacarla en la combinación tendencia bajista + desempleo en suba. Esto reduce las caídas y aporta entre 1 y 2 pp por año frente a apalancarse de forma fija. Es una mejora de gestión de riesgo del apalancamiento, no predicción de ganadores. Antes de usarla en producción la condición es observarla fuera de muestra, en tiempo real.

## 1. Auditoría (detalle en `AUDITORIA.md`)

| Defecto | Gravedad | Corrección |
|---|---|---|
| A1. El universo de acciones es 100% sobreviviente (yfinance no tiene deslistadas) | Crítico | Retorno terminal de −30% al deslistarse (Shumway), cobertura point-in-time medida (39% en 1997 → 94% en 2024) y escalera de sesgo |
| A2. La lista actual de CEDEARs se usaba como universo histórico | Crítico | Universo U1 = miembros del S&P 500 point-in-time ∩ CEDEAR; U2 (lista actual) queda solo como medida del sesgo |
| B4. Un único costo para todos los instrumentos | Alto | `costs.py`: tres escenarios por tipo de instrumento (ETF líquido, acción líquida, ilíquido/3x), más financiación extra en el 3x |
| B11 (nuevo). Si bajaba el peso objetivo de un activo que seguía en cartera (100% → 80%), el motor lo ignoraba | Alto | Corregido en `lib.backtest` con un test. Afectó la primera corrida de acumulación en correcciones (re-corrida) y las reglas `rs_vs_spy` de rotación ETF (re-corrida). No afecta la fase 1 |
| B-RSP. El benchmark RSP se medía desde antes de que existiera | Medio | Se compara en el período común desde 2003-05 |
| D. El DSR usaba 900 pruebas y una varianza supuesta | Alto | `trials.py`: conteo reconstruido (2.893 configuraciones en alpha más 900 previas), correlación medida (ρ 0,971 en la grilla de exposición), varianza del Sharpe medida (0,041, desvío 0,20) y N efectivo de 425 (central) a 1.325 (con las previas) |
| E3. GT-L no se comparaba contra exposición equivalente | Alto | Benchmarks de exposición media constante, beta equivalente y volatilidad equivalente |
| Sharpe y test de Memmel sin restar la tasa libre de riesgo | Medio | Corregido |

Tests: `tests/test_alpha_engine.py`, 12 de 12 pasan. Cubren ejecución en t+1, costos, deriva de pesos, ausencia de fuga de información, deslistado, huecos, 3x sintético, métricas y reducción de exposición.

Costos por lado (comisión IOL Gold + derechos de mercado + IVA + spread/slippage):

| Instrumento | Optimista | Base | Conservador |
|---|---|---|---|
| ETF líquido (SPY, QQQ) | 0,47% | 0,82% | 1,57% |
| Acción líquida | 0,57% | 0,97% | 1,87% |
| Ilíquido / 3x (SPXL) | 0,72% | 1,27% | 2,47% (+0,5% anual de financiación) |

SPXL y TQQQ no están en `cedear_ccl_diario` de Supabase, así que su liquidez real no está verificada.

## 2. Hipótesis nuevas (paso 6)

### 6a. Momentum entre CEDEARs (`exp_cedear_mom.py`, 648 configuraciones)

Grilla: top 5/10/15/20; momentum 3/6/9/12 y 12-1; fuerza relativa vs SPY y vs sector; máximo de 52 semanas; momentum + volatilidad; rebalanceo mensual/trimestral/semestral; ponderación igual, inversa a la volatilidad y por puntaje.

| Universo | Igual-ponderada | Configuraciones que le ganan | Mediana vs igual-ponderada |
|---|---|---|---|
| U1 (point-in-time) | 12,1% | 2,8% (ninguna en los dos tramos, dentro y fuera de muestra) | mom 12-1 −1,6 pp; máximo 52 semanas −13,5 pp |
| U2 (lista actual, con sesgo) | 15,3% | 64% | +7,7 pp (mejores entre 30% y 38% anual: es el sesgo) |

El costo del rebalanceo mensual ronda 6% por año. La fuerza relativa vs SPY ordena igual que el momentum crudo.

### 6b. Rotación de ETFs y sectores (`exp_etf_rotacion.py`, 410 variantes, 2001-2026)

- 15% de las variantes le ganan a SPY (28% fuera de muestra), solo el 4% en los dos tramos y el 3% le gana a QQQ.
- La mediana es negativa en todos los universos (sectores, growth/value, SPY/QQQ/IWM/EFA, amplio).
- La mejor variante (sectores + semis, top 1, 12-1, trimestral) pierde dentro de muestra y gana fuera de muestra por el auge de los semiconductores: es una selección a posteriori.
- SPY vs liquidez o vs IEF (momentum absoluto) no mejora a SPY.
- Benchmarks: SPY 9,1%, QQQ 11,8%, RSP 10,0% (desde 2003).

### 6c. Acumulación en correcciones (`exp_correcciones.py`, 432 variantes, 2000-2026, re-corrida tras B11)

| Familia | Mediana vs SPY | Mediana vs exposición equivalente | Comentario |
|---|---|---|---|
| A. Reserva de 20% en liquidez que entra a SPY tras la caída (1 o 2 tramos) | −0,7 pp | +0,3 pp | Menos patrimonio que SPY: la liquidez cuesta más de lo que suma comprar en la caída. Caída máxima −47% vs −55% |
| B. Rotar a QQQ/XLK/SMH/sector más castigado durante el episodio | −0,1 a −1,4 pp | negativa | No funciona |
| C. +0,5x SPXL durante el episodio | +0,8 pp (98% de las variantes positivas) | +0,6 pp | Con 15%/12 meses: +2,3 pp vs SPY, +2,0 pp vs equivalente (p 0,002 / 0,005) |
| D. C con confirmación de tendencia | +0,7 pp | — | No mejora a C |

Umbrales: 15-20% es lo mejor; con 10% se dispara demasiado seguido. Las salidas por máximo o por peligro no mejoran a la salida fija.

### 6d. Regímenes, votos y promedios de modelos (`exp_regimenes.py`, 13 modelos, 1975-2026)

- Exposición aprendida walk-forward por régimen (tendencia × empleo, Merton acotado a 0-2): pierde contra la regla fija y contra la exposición constante.
- Voto de 5 señales (tendencia, empleo, curva, inflación y tasas, CAPE): +0,6 pp vs SPY, −0,3 pp vs exposición constante. En la ablación ninguna señal aporta de forma clara.
- Promedio GT-L + pánico + regímenes: queda por debajo de GT-L.
- Conclusión: las reglas simples ganan a las combinaciones aprendidas.

### 6e. Calidad + sorpresas de ganancias + momentum (`exp_earnings.py`, 75 corridas)

Datos: el consenso de EPS previo a cada anuncio y el EPS reportado (yfinance), con cobertura del 97-100% en U1 desde 2002. Las **revisiones** de consenso point-in-time no están disponibles gratis (hacen falta I/B/E/S o Zacks) y no se sustituyeron con datos actuales.

| Período | Hipótesis (mediana, costos base) | vs igual-ponderada U1 | Dentro de muestra | Fuera de muestra |
|---|---|---|---|---|
| 2011-2026 | **Q+S+M (principal)** | −3,0 pp | −3,4 | −2,4 |
| 2011-2026 | Calidad sola | −2,1 | −2,7 | −1,7 |
| 2011-2026 | Sorpresa sola | −5,8 | −5,5 | −6,7 |
| 2011-2026 | Sorpresa + momentum | −1,1 | −4,6 | +2,3 |
| 2003-2026 | Momentum 12-1 | −1,7 | −4,2 | +2,6 |

Ninguna es significativa contra la igual-ponderada (p ≥ 0,5). Con costos conservadores, todas pierden entre 3 y 12 pp por año.

## 3. Ablación de la exposición (paso D, `results/correcciones/ablacion.csv`, 1955-2026)

| Sistema | CAGR | Caída máxima | Sharpe | Gana a SPY en 10 años móviles |
|---|---|---|---|---|
| GT-L completo (1,5x / 0,5x en peligro) | 13,5% | −49% | 0,53 | 98% |
| sin filtro de empleo | 10,8% | −48% | | 54% |
| sin filtro de tendencia | 10,2% | | | 45% |
| sin apalancamiento | 11,1% | −37,5% | | |
| 1,5x siempre | 12,5% | −74% | | |
| 1,38x constante (misma exposición media) | 12,2% | −69% | | |
| Pánico +0,5x 12 meses | 12,0% | −62,5% | | |
| **Combinado 1,25x + pánico 1,75x + peligro 0,5x** | **13,6%** | **−46%** | **0,55** | **100%** |

Hacen falta los dos filtros (tendencia y empleo). El apalancamiento aporta el nivel de retorno y la salida en peligro aporta la caída máxima.

## 4. Candidatas (paso 7, costos base)

| Candidata | CAGR 1955-2026 | vs SPY | vs exp. cte. | p patrimonio vs SPY / cte / beta / vol | Caída máx. | Exceso 5a / 10a / 20a | Exceso con costos conservadores | 1995-2026 real |
|---|---|---|---|---|---|---|---|---|
| **Combinado** | 13,6% | +2,7 | +1,8 | 0,001 / 0,024 / 0,001 / 0,012 | −46% | −3,2 / +0,8 / +3,2 | +2,0 | 14,1% vs 10,9%; caída −40%; p 0,01 / 0,077 / 0,015 / 0,045 |
| GT-L 1,5x / 0,5x | 13,5% | +2,5 | +1,3 | 0,003 / 0,10 / 0,016 / 0,043 | −49% | −4,4 / −0,9 / +2,8 | +1,9 | 13,6%; p 0,025 / 0,19 |
| GT-L 1,25x / 0,5x | 12,3% | +1,4 | +0,8 | 0,013 / 0,14 / 0,02 / 0,05 | −44% | −3,9 / −1,8 / +1,3 | +0,9 | 12,3% |
| Pánico +0,5x 12m | 12,0% | +1,0 | +0,6 | 0,04 / 0,14 / 0,16 / 0,20 | −62,5% | +1,8 / +3,8 / +2,5 | +0,8 | 12,9%; p 0,000 / 0,02 / 0,007 / 0,012 |
| Pánico con salida por peligro | 12,2% | +1,3 | +0,9 | 0,000 / 0,018 / 0,014 / 0,02 | −55% | +0,6 / +2,5 / +1,8 | +1,0 | 12,6%; p 0,004 / 0,036 |
| GT sin apalancar | 11,1% | +0,2 | +1,0 | 0,47 / 0,14 / 0,001 / 0,08 | −34% | −7,0 / −5,7 / −0,7 | −0,2 | 10,8%: **no da más patrimonio**; sí menos riesgo |

Subperíodos (exceso por año, `results/seleccion/candidatas.csv`):

| Candidata | Período | 1955-74 | 1975-94 | 1995-2009 | 2010-26 |
|---|---|---|---|---|---|
| Combinado | vs SPY | +2,2 | +1,4 | +5,4 | +2,2 |
| Combinado | vs cte. | +2,1 | +0,1 | +5,6 | −0,2 |
| GT-L 1,5x | vs SPY | +2,4 | +1,2 | +5,6 | +1,3 |
| GT-L 1,5x | vs cte. | +2,3 | −0,8 | +6,0 | −2,1 |
| Pánico | vs SPY | −0,6 | +1,3 | +0,8 | +3,0 |
| Pánico | vs cte. | −0,6 | +0,6 | +0,9 | +2,0 |

**De dónde sale el resultado (Combinado, 1955-2026, +2,7 pp vs SPY):** unos +0,9 pp vienen de la exposición media más alta (1,26x constante rinde 11,8%) y +1,8 pp del timing. El timing gana sobre todo en 1955-74 y 1995-2009 (salir en 2001-02 y 2008); desde 2010 no agrega nada frente a la exposición constante. No hay aporte de sector, momentum de acciones ni calidad.

**Sobreajuste.** El Sharpe deflactado de los retornos activos vs SPY da 0,53 con el N de la familia de exposición (28,6), 0,06 con el N global (425) y 0,015 con las previas (1.325). Vs la exposición constante da como máximo 0,09. Ninguno llega a 0,95. El Combinado se armó mirando la ablación, así que no tiene muestra independiente. GT-L se encontró en la muestra completa. El pánico se descubrió en 2000-2026 y 1955-1999 funcionó como validación; ahí da −0,6 pp en 1955-74 y +1,3 pp en 1975-94: mixto.

**Qué es histórico, replicable o sintético:**
- Replicable hoy con CEDEARs: SPY + SPXL (CEDEAR desde jun-2025, ratio 25:1, liquidez sin verificar).
- Antes de 2008-11 el tramo 3x es sintético (3r − 2rf − 2,2% anual, validado contra SPXL real: 27,2% vs 27,4% de CAGR).
- Antes de 1993 el "SPY" es el mercado CRSP ponderado por capitalización.
- El desempleo es la serie revisada actual, no la que se conocía en cada momento (vintage): es un riesgo leve de información futura.

## 5. Recomendación

1. **No hay evidencia suficiente para implementar en producción.** Lo que más se acerca es el Combinado o, en versión más simple y conservadora, el pánico con salida por peligro. Ambos son decisiones de exposición/apalancamiento sobre SPY con SPXL, no selección de activos.
2. **Validación independiente pendiente**: seguimiento en tiempo real (paper) de 12 a 24 meses. También sirve una validación en otros mercados (índices de Europa y Japón con desempleo local), que requiere datos que hoy no tengo.
3. Hay que verificar la liquidez y el spread real del CEDEAR SPXL antes de cualquier uso.
4. Selección (momentum, sectores, calidad, ganancias): descartada con los datos disponibles. Sorpresa y revisiones solo se podrían reevaluar con I/B/E/S/Zacks point-in-time.
5. Se puede borrar la rama temporal `claude/project-thread-97vfjc` de `rotacion_cartera`, que se usó para bajar EDGAR.
