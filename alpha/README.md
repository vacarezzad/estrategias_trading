# Proyecto Alpha: ¿existe un sistema de baja rotación que le gane al SPY?

> **Fase 2 (validación independiente con reglas congeladas): ver [FASE2.md](FASE2.md). Reemplaza los p-values de las fases anteriores.**
>
> **Fase 1.5 (auditoría, revalidación y nuevas hipótesis): ver [FASE15.md](FASE15.md) y [AUDITORIA.md](AUDITORIA.md).** La fase 1.5 reemplaza las cifras de este documento donde difieren (costos por instrumento, deslistados, benchmarks de exposición equivalente, conteo de pruebas reconstruido).

Fase 1, solo investigación. Supabase se usó en modo lectura; no hay bot ni operaciones.
Todo el código está en `alpha/` y cada número de este documento sale de un CSV en `alpha/results/`.

## Resumen ejecutivo

**No encontré una ventaja (alpha) estadísticamente robusta.** Probé 66 hipótesis (1.823 configuraciones
contadas, incluyendo las ~900 de rondas anteriores). Ninguna estrategia de selección de acciones, factores,
timing macro ni machine learning le gana al SPY de forma consistente después de costos, sin sesgo de supervivencia
y fuera de muestra.

Lo único que genera **más riqueza que el SPY con un drawdown parecido** es **GT-L**:
- Usa una regla de *growth-trend*: reduce exposición solo cuando el S&P está bajo su media de 10 meses **y** el
  desempleo está sobre su media de 12 meses.
- Con apalancamiento moderado (1,5x vía SPY + SPXL) en régimen normal y 0,5x en régimen de riesgo.
- Rinde **13,6% vs 11,0% anual en 1955-2026**, con MDD −49% vs −55%.

Pero:
- Su ventaja viene casi toda del apalancamiento. El timing solo agrega ~1 pp/año y recorta drawdowns.
- El alfa CAPM es de 1,3%/año con t ≈ 1,2: no es significativo.
- La diferencia de Sharpe no es significativa (Memmel).
- En los últimos 5 años pierde (−2,6 pp/año) y en los últimos 10 empata.
- Usa apalancamiento, que tu restricción base excluye. La versión sin apalancar sí recorta riesgo, pero no le gana
  al SPY en CAGR en la última década.

**Recomendación:** no implementar nada como "sistema que le gana al SPY". Si querés exposición con mejor perfil de
riesgo, GT sin apalancar (o 1,25x si aceptás algo de leverage) es lo más defendible, presentado honestamente como
gestión de riesgo y no como alfa.

---

## A. Diagnóstico de datos

| Fuente | Qué aporta | Limitación |
|---|---|---|
| Supabase (lectura) | `cedear_ccl_diario` (ratios), `ccl_history`, `cma_series_obs` (macro: curva, spreads, CPI) | No hay OHLCV largo de acciones ni fundamentales point-in-time |
| Ken French Data Library (CRSP) | Portafolios por factores, deciles, 49 industrias, factores diarios desde 1926/1963; **sin sesgo de supervivencia** | Portafolios, no acciones individuales |
| AQR | QMJ y BAB long-short | Solo series de factores |
| S&P 500 histórico (fja05680/sp500) | Composición point-in-time desde 1996 | — |
| yfinance (vía GitHub Actions) | Precios de 959/1.420 tickers del S&P histórico + CEDEARs + ETFs | **No tiene deslistadas**: la cobertura PIT es 39% en 1997, 66% en 2011, 80% en 2018 y 98% en 2026 |
| SEC EDGAR companyfacts | Fundamentales PIT (primera publicación, disponible desde filed+1) para 844 empresas | XBRL útil recién desde ~2010 |
| BLS, Shiller, French RF | Desempleo desde 1948, CAPE, T-bill | FRED no es accesible desde Actions; reconstruí sus series |

**Sesgo de supervivencia medido:** el universo equiponderado PIT rinde 12,35% vs RSP 10,86% (2003-06 en adelante),
o sea **~+1,5%/año de sesgo**. Por eso las conclusiones sobre factores usan French/CRSP y los backtests de acciones
se leen como cota superior.

**Faltantes para una fase 2:**
- Precios de deslistadas (Norgate/CRSP, pagos).
- Estimaciones de analistas PIT.
- FRED con API key (desde tu Mac o un secret).
- Liquidez real del CEDEAR SPXL.

## B. Bitácora de investigación

Registro completo en `alpha/results/registro.csv` (ID, hipótesis, fundamento, variables, parámetros, período,
métricas vs benchmark, limitaciones, decisión). Mapa visual: `alpha/results/mapa_hipotesis.png`.

| Etapa | Hipótesis | Qué se probó | Resultado | Aprendizaje |
|---|---|---|---|---|
| A. Factores (French, 1963-2026) | H01-H16 | Momentum, valor, E/P, CF/P, rentabilidad, inversión, baja vol/beta, accruals, emisión, combos AQR, momentum de industrias (54 configs), momentum de factores | Netos de costos, **ninguno supera al mercado en 2008-2026**. E/P quintil +1,9% en total pero −2,0% en 2008-26. Momentum: 13,4% bruto → 7,2% neto | Las primas existen en papel, pero se decaen (QMJ Sharpe 0,59 → 0,16; BAB 1,29 → 0,29) y los costos de CEDEAR (1,14% por lado) se las comen |
| A2. Timing macro (1955-2026) | H17-H23 | Growth-trend, curva + tendencia, crédito, CAPE, vol-managed, votación, inflación + Fed | Nada sube el CAGR. Growth-trend: 10,9% vs 11,0%, **Sharpe 0,54 vs 0,50, MDD −34% vs −50%** | El timing macro sirve como gestión de riesgo, no como fuente de retorno |
| B1. Precio en S&P 500 PIT (1998-2026) | H24-H32 | 9 señales × k × frecuencia × buffer = 288 configs; IS 1998-2011, OOS 2012-2026 | La config mediana pierde vs SPY; menos de 22% le gana OOS. Mejor: momentum 12-1 k50 anual 9,7% vs 9,1%, con sesgo a favor | Confirma lo de rondas anteriores: el análisis técnico/relativo no alcanza |
| B2. Fundamentales PIT (EDGAR, 2011-2026) | H33-H56 | 24 hipótesis (Novy-Marx, Buffett, Greenblatt, Piotroski, Lynch, O'Neil, Terry Smith, Asness, Pabrai…) × 9 configs = 216 | Solo **accruals** se sostiene: mediana +2,7%/año, OOS +3,7%, 8/9 configs ganan; mejor 20,2% vs 13,6% (t 1,8). Magic Formula −3,3%, Piotroski −1,2%, QMJ −3%, GARP −5,8% | Accruals es interesante pero tiene solo 15 años, sesgo de supervivencia y t < 2 → lista de seguimiento |
| C. Machine learning | H57-H59b | LightGBM, Ridge y composite, walk-forward anual con purga; precio (2005+) y precio + fundamentales (2016+) | Precio: 4,8% vs 10,7% (IC 0,012). Con fundamentales: 12,5% vs 14,8% | El "éxito" de E4 en rotacion_cartera venía del universo de 30 elegido a mano; en un universo sin sesgo no aparece |
| D. Exposición dinámica apalancada (1955-2026) | H60-H64 | Leverage fijo, vol targeting, tendencia, curva + tendencia y growth-trend con 1,25-2x / 0-0,75x (46 variantes + grilla de 256) | **GT-L es la única familia que gana en CAGR en los tres subperíodos** con MDD similar | Más riqueza = convertir un mejor perfil de riesgo en exposición. No es alfa, es beta gestionada |

**Descartados con evidencia:**
- Momentum de acciones.
- Valor puro en la era 2008+.
- Baja volatilidad, porque sacrifica CAGR.
- Momentum de factores e industrias, que no se sostienen OOS.
- CAPE timing.
- Vol targeting, por costos.
- Magic Formula, Piotroski, GARP y CAN SLIM.
- ML.
- Leverage fijo, por MDD de −74%.

## C. Ranking top 10

Criterio: retorno, riesgo, robustez (OOS, subperíodos, grilla) y factibilidad con CEDEARs.

| # | Estrategia | Período | CAGR vs bench | Sharpe vs bench | MDD vs bench | Robustez | Factibilidad CEDEAR |
|---|---|---|---|---|---|---|---|
| 1 | GT-L 1,5x / 0,5x (SPY+SPXL) | 1955-2026 | 13,6% vs 11,0% | 0,53 vs 0,48 | −49% vs −55% | Alta en grilla y WF; alfa no significativo; flojo en 5-10 años | Media (SPXL desde jun-2025, liquidez sin verificar) |
| 2 | GT-L 1,25x / 0,5x | 1955-2026 | 12,4% vs 11,0% | 0,53 vs 0,48 | −44% vs −55% | Ídem, menos apalancado | Media |
| 3 | GT-L 2x / 0,5x | 1955-2026 | 15,7% vs 11,0% | 0,53 vs 0,48 | −59% vs −55% | Ídem, más riesgo | Media |
| 4 | Curva + tendencia 1,5x / 0,5x | 1955-2026 | 13,1% vs 11,0% | 0,51 vs 0,48 | −47% vs −55% | Alternativa a GT | Media |
| 5 | GT sin apalancar (SPY / liquidez) | 1995-2026 | 11,8% vs 11,0% | 0,64 vs 0,52 | −34% vs −55% | Buena como defensa; −4,5 pp/año en 10 años | Alta |
| 6 | Accruals top 10-20 anual | 2011-2026 | 20,2% vs 13,6% | 0,86 vs 0,77 | −42% vs −34% | t 1,8; 15 años; con sesgo | Media (no todas tienen CEDEAR) |
| 7 | ROE alto | 2011-2026 | 15,8% vs 13,6% | 0,87 vs 0,77 | −35% vs −34% | OOS ≈ 0 | Media |
| 8 | E/P quintil alto (French) | 1963-2026 | 12,7% vs 10,9% | 0,53 vs 0,48 | −52% vs −55% | Negativo 2008-26 | Baja |
| 9 | Momentum 12-1 k50 anual (S&P PIT) | 1998-2026 | 9,7% vs 9,1% | 0,45 | −59% | Mediana de la grilla pierde | Baja (50 papeles) |
| 10 | Equiponderado S&P 500 (RSP) | 2003-2026 | 10,9% vs ~10,5% | — | — | Prima de tamaño, no alfa | Alta (CEDEAR RSP) |

## D. Estrategia candidata: GT-L (growth-trend con apalancamiento moderado)

- **Fundamento:**
  - Los grandes bear markets (1973-74, 2001-02, 2008-09) coinciden con recesiones. Una caída del mercado sin
    deterioro del empleo (1987, 2020, 2022) suele recuperarse rápido.
  - Filtrar la tendencia con el ciclo laboral evita la mayoría de los whipsaws del SMA puro.
  - El apalancamiento moderado convierte el mejor Sharpe en más riqueza (Druckenmiller y Tudor Jones en la gestión
    de riesgo; Frazzini-Pedersen en la aversión al apalancamiento).
- **Universo:** SPY (CEDEAR ratio 20) y SPXL (CEDEAR ratio 25, 3x diario). Liquidez: USD/caución.
- **Indicadores** (fin de mes):
  - Precio del S&P 500 vs su media de 10 meses.
  - Tasa de desempleo (BLS) vs su media de 12 meses.
- **Regla:**
  - Riesgo bajo: tendencia arriba **o** desempleo bajo su media → exposición L = 1,5x (75% SPY + 25% SPXL).
  - Riesgo alto: tendencia abajo **y** desempleo sobre su media → exposición 0,5x (50% SPY + 50% liquidez).
- **Ejecución:** al día hábil siguiente a la señal mensual. Se rebalancea solo cuando cambia el régimen o cuando la
  exposición se desvía más de una banda.
- **Rotación:** 0,24 vueltas por año, unos 2-3 cambios de régimen por década.
- **Riesgo:**
  - El leverage está topeado en 1,5x.
  - No hay stop-loss: se testeó y empeora todo en rondas anteriores.
  - Riesgo de decaimiento del 3x en mercados laterales volátiles, ya incluido en la simulación.
- **Señal actual** (datos al 04-12-2026):
  - El S&P está bajo su media de 10 meses.
  - El desempleo (4,0%) está bajo su media de 12 meses (4,23%).
  - Por lo tanto **no** es régimen de riesgo y la exposición es plena.

## E. Comparación vs SPY (instrumentos reales: SPY desde 1995, SPXL real desde 2008-11 y sintético antes)

| Horizonte | GT-L 1,5x / 0,5x | SPY B&H | Exceso | MDD GT-L | MDD SPY | Sharpe GT-L | Sharpe SPY |
|---|---|---|---|---|---|---|---|
| 1995-2026 | 14,6% | 11,0% | +3,7 pp | −46% | −55% | 0,60 | 0,52 |
| 20 años | 13,8% | 10,6% | +3,2 pp | −46% | −55% | 0,60 | 0,53 |
| 10 años | 14,7% | 14,6% | +0,1 pp | −46% | −34% | 0,57 | 0,70 |
| 5 años | 8,9% | 11,5% | −2,6 pp | −37% | −24% | 0,31 | 0,48 |
| Desde 2009 (SPXL real) | 16,7% | 14,4% | +2,3 pp | −46% | −34% | 0,70 | 0,77 |

GT sin apalancar: +0,8 pp en el total, 0 en 20 años, −4,5 en 10 años, −4,7 en 5 años, con MDD −34%.
Gráficos: `alpha/results/curvas_candidata.png`.

**Ventanas móviles (1955-2026):** GT-L 1,5x le gana al mercado en el 98% de las ventanas de 10 años (peor: −0,5 pp)
y en el 100% de las de 20 años (peor: +0,9 pp). Por décadas, el exceso es positivo en todas salvo 2025-26 (−1,8 pp);
2015-24 fue apenas +0,5 pp.

**Crisis:**

| Período | Mercado | GT-L 1,5x | Leverage fijo 1,5x |
|---|---|---|---|
| 1973-74 | −42% | −40% | −60% |
| 1987 | −22% | −33% | −33% |
| 2000-02 | −37% | −39% | −57% |
| 2007-09 | −45% | −29% | −63% |
| 2020 | −9% | −16% | −16% |
| 2022 | −19% | −30% | −30% |

Protege en recesiones lentas y empeora en caídas rápidas sin recesión, donde está apalancado.

## F. Validación

| Prueba | Resultado | Lectura |
|---|---|---|
| IS/OOS por subperíodos (1955-79, 1980-99, 2000-26) | Exceso +2,1, +3,2 y +2,6 pp | Consistente |
| Sensibilidad (grilla de 256 configs: medias 6-18m, L 1,25-2, off 0-0,75) | 100% gana en CAGR y Sharpe; 95% positivo en los tres subperíodos; 58% mejora el MDD | No depende de un parámetro fino |
| Walk-forward (reoptimización cada 5 años, 1975-2026) | 15,1% vs 12,7%; casi siempre elige 12/10 | Sin sobreajuste de parámetros |
| Bootstrap por bloques del exceso | p(no superar) = 0,001-0,006 | Más riqueza, sí, pero porque tiene más beta |
| Memmel (diferencia de Sharpe) | z de −1,9 a 0,3: **no significativo** | El Sharpe no es distinto del mercado |
| Alfa CAPM (Newey-West) | 1,0-1,9%/año, t ≈ 1,2 | **No significativo** |
| Henriksson-Merton (timing) | No significativo | — |
| Deflated Sharpe del retorno activo (1.820 pruebas) | 0,001-0,05 | **No sobrevive** al control por múltiples pruebas |
| Monte Carlo/bootstrap de accruals (B2) | t 1,8, 15 años | Insuficiente |

**Conclusión de validación:** GT-L supera al SPY en riqueza de forma robusta a parámetros y subperíodos, pero esa
superioridad se explica por la exposición media de 1,38x y beta 1,2. El componente de timing reduce drawdowns en
recesiones, aunque no es estadísticamente distinguible del ruido una vez ajustado por riesgo y por la cantidad de
pruebas. **No cumple el estándar de "estrategia exitosa" del brief.**

### Implementación con CEDEARs (evaluación preliminar)

- **Ratios:** SPY 20:1, SPXL 25:1 (SPXL cotiza en BYMA desde jun-2025; liquidez y spread sin verificar).
- **Costos:** IOL Gold cobra ~0,5% + 0,05% de derechos + IVA ≈ 0,67% por lado. El backtest usa 1,14% por lado
  (conservador). Con 0,24 vueltas por año el arrastre es ~0,3%/año.
- **CCL:** medido en USD afecta igual a estrategia y benchmark. Lo que pesa es la prima o el descuento del CEDEAR al
  operar, que está modelado como slippage.
- **Impuestos:**
  - La ganancia de capital por CEDEARs está exenta para personas humanas residentes (el gobierno retiró en nov-2026
    la propuesta de gravarla; conviene revalidarlo con tu contador).
  - Los dividendos tributan: retención de EE.UU. ~30% en SPY. SPXL casi no paga dividendos.
- **Riesgos operativos:** SPXL es un ETF 3x diario. El CEDEAR depende del market maker, y en momentos de estrés el
  spread puede abrirse justo cuando se necesita rebalancear.

## G. Recomendación final

1. **No hay evidencia de un sistema que genere alfa robusto vs SPY** con datos sin sesgo, costos de CEDEAR y
   control por múltiples pruebas. Lo honesto es decirlo: después de 66 hipótesis y 1.823 configuraciones, el SPY
   sigue siendo muy difícil de batir.
2. Si el objetivo es **más riqueza que el SPY a largo plazo con un drawdown parecido**, GT-L 1,25-1,5x es lo mejor
   que encontré. Pero es una decisión de apalancamiento (tuya), no un hallazgo de alfa, y viene floja en los últimos
   5-10 años.
3. Si mantenés la restricción de **no apalancamiento**, GT sin apalancar ofrece mejor Sharpe (0,64 vs 0,52) y MDD
   (−34% vs −55%), a cambio de un CAGR similar o menor.
4. **Para seguir investigando:**
   - Accruals con precios de deslistadas (Norgate) para confirmar o descartar.
   - Verificar la liquidez de SPXL en BYMA.
   - Paper trading de GT/GT-L antes de cualquier implementación.

## Reproducir

```
python alpha/build_macro.py      # series macro
python alpha/exp_factores.py     # A
python alpha/exp_macro.py        # A2
python alpha/exp_acciones.py     # B1
python alpha/exp_fund.py         # B2
python alpha/exp_ml.py [--fund]  # C
python alpha/exp_apalancado.py   # D
python alpha/exp_robustez.py     # F
python alpha/exp_real.py         # E
python alpha/registro.py         # registro, gráficos
```

Los datos se bajan con `.github/workflows/alpha_data.yml`. EDGAR se bajó en una rama temporal de rotacion_cartera
(`claude/project-thread-97vfjc`, que tiene el secret SEC_UA) y se copió acá; esa rama se puede borrar.

## Anexo: momentum dentro del sector líder, solo CEDEARs (pedido posterior)

`alpha/exp_sector_mom.py` → `results/sector_mom/`. 192 configuraciones.
- **Universo:** S&P 500 histórico ∩ CEDEARs.
- **Sector:** GICS oficial; para los ex miembros, el sector ETF más correlacionado.
- **Sector líder:** momentum del ETF de 3, 6 o 12 meses, crecimiento interanual de la ganancia neta agregada del
  sector (EDGAR), o ganancia + momentum.
- **Selección:** top 1-3 sectores; dentro de ellos, las 5 o 10 acciones con más momentum (12-1 o 6-1), rebalanceo
  1/3/6 meses.

| Sector líder por | Configs | CAGR mediano | SPY | CEDEARs EW | % gana a SPY | % gana a EW |
|---|---|---|---|---|---|---|
| Ganancias del sector (2011+) | 36 | 8,0% | 13,6% | 15,9% | 6% | 0% |
| Ganancias + momentum (2011+) | 36 | 3,0% | 13,6% | 15,9% | 11% | 3% |
| Momentum sector 12m (2001+) | 36 | 9,9% | 8,8% | 12,1% | 56% | 19% |
| Momentum sector 6m | 36 | 5,9% | 8,8% | 12,1% | 28% | 3% |
| Momentum sector 3m | 36 | −0,7% | 8,8% | 12,1% | 8% | 0% |
| Sin filtro sectorial (solo momentum) | 12 | 10,7% | 8,8% | 12,1% | 75% | 17% |

**Lectura:**
- Elegir el sector por sus resultados llega tarde: cuando las ganancias ya crecieron, el precio ya lo descontó.
- Concentrarse en un sector suma volatilidad y rotación (costos de 2-7% por año).
- Lo que "le gana" al SPY se explica porque la lista de CEDEARs es la de hoy, o sea empresas que sobrevivieron y
  crecieron. Comprarlas todas en partes iguales rinde más que cualquier selección por momentum o sector.

## Anexo: ¿cuándo sumar apalancamiento sobre SPY/QQQ ya en cartera? (pedido posterior)

`alpha/exp_overlay.py` → `results/overlay/`.
- **Base:** 1x siempre invertido.
- **Overlay:** sube a 1,5x con SPXL o TQQQ (sintéticos antes de existir) cuando se cumple la condición.
- Período 2000-2026, costos 1,14% por lado.

**Retorno del mes siguiente según régimen (2000-2026):**
- La única zona con retorno esperado negativo es *tendencia bajista + desempleo subiendo*: SPY −0,34%/mes,
  QQQ −0,59%/mes.
- La mejor para SPY es *caída ≥15% desde el máximo sin deterioro del empleo*: +1,58%/mes, Sharpe 1,33.
- Para QQQ, la mejor es *volatilidad baja*: Sharpe 1,05 vs 0,11.

**Overlay +0,5x:**

| Condición | SPY: exceso 2000-26 / 10a / 5a | MDD (B&H −55%) | QQQ: exceso 2000-26 / 10a / 5a | MDD (B&H −83%) |
|---|---|---|---|---|
| Siempre 1,5x | +0,4 / +3,8 / +1,2 | −75% | −0,9 / +5,3 / −0,3 | −95% |
| Salvo en zona de peligro (GT) | +1,7 / +1,1 / −2,1 | −58% | +1,3 / +3,2 / −3,4 | −91% |
| Caída ≥15% sin recesión, 12 meses | **+2,0 / +3,4 / +1,8** | **−55%** | +0,1 / +2,3 / +1,3 | −91% |
| Volatilidad baja | 0 / +0,1 / −0,1 | −58% | +1,2 / −0,2 / −0,5 | −85% |

**Robustez de "caída sin recesión" en SPY:**
- Umbral 10-25% y mantenimiento de 6-18 meses (12 variantes): las 12 positivas, mediana +1,1%/año, sin empeorar
  el MDD.
- Sin el filtro de empleo, la mediana queda en ~0.
- En QQQ no funciona (mediana −0,3%).
- Limitación: son ~6 episodios (1998, 2002-05, 2010-11, 2020, 2022-23), así que no es estadísticamente
  concluyente.

## Anexo: modelo de entrada/salida en el CEDEAR apalancado ("pánico sin recesión")

`alpha/exp_trades_lev.py` → `results/overlay/operaciones*.csv`.

**Reglas** (se evalúan al cierre del último día hábil del mes y se ejecutan al día hábil siguiente):
- **Entrada:** el SPY está 15% o más debajo de su máximo histórico **y** el desempleo del último dato es menor o
  igual a su media de 12 meses → comprar SPXL.
- **Salida:** a los 12 meses, o antes si aparece la zona de peligro (SPY bajo su media de 10 meses y desempleo
  sobre su media de 12) → vender SPXL y volver a SPY.

**Historia 1955-2026** (mercado CRSP y 3x sintético, 1,14% por lado):
- 14 operaciones; 11 le ganaron al mercado en su ventana (79%).
- Exceso medio +31 pp por operación, mediano +27 pp.
- Peores: 1973 −20 pp y 2000-01 −18 pp. En ambos la recesión llegó después y la regla de salida cortó la pérdida.

**Ventanas de 12 meses al azar con 3x:** 61% ganan, exceso medio +12 pp, peor −54 pp.
- p (bootstrap) de un exceso medio ≥ 31 pp en 14 ventanas al azar: 0,03.
- Grilla de umbral 10/15/20% × 6/12/18 meses: las 9 variantes tienen exceso medio positivo (+9 a +31 pp) y ganan
  en 63-79% de las operaciones.

**Instrumentos reales (2000-2026), señal SPY:**
- Con SPXL: 7 operaciones, 6 ganadas, exceso medio +31 pp, caída máxima dentro de una operación −45% (2022).
- Con TQQQ: exceso medio +37 pp, pero la peor operación da −21 pp y la peor caída dentro de una operación, −58%.
- Usar la caída del propio QQQ como señal no funciona.

**Limitaciones:** pocas operaciones (14). No sobrevive a un Deflated Sharpe con más de 1.800 pruebas. Dentro de
cada operación hay caídas fuertes.

## Anexo: ¿hay disparadores más frecuentes para entrar al 3x?

`alpha/exp_entradas.py` y `alpha/exp_entradas_combo.py` → `results/entradas/`.
- **Disparadores probados (12):** caídas de 5/7,5/10% desde el máximo de 52 semanas, caídas de 4-6% en 5 días o de
  7-10% en 20 días, retroceso en tendencia alcista, RSI(2) < 10 en tendencia alcista, VIX ≥ 25/30 y salto del VIX.
- **Variantes:** con y sin filtro de empleo, salida a 1, 3 o 6 meses (72 variantes en total).
- **Evaluación:** semanal; cada operación se compara con entradas al azar del mismo plazo (1955-2026; VIX 1995+).

**Resultado:**
- Los disparadores frecuentes (1-4 operaciones por año: caídas de 5-10%, RSI, retrocesos) tienen ventaja de 0 a
  1 pp por operación sobre una entrada al azar (p 0,2-0,5): **no predicen**.
- Solo los eventos extremos y raros muestran algo: caída rápida (5 días ≤ −6% o 20 días ≤ −10%) a 3 meses da
  +7-8 pp, p ≈ 0,01, ~0,35 operaciones por año; VIX ≥ 30 da +3,5 pp a 1 mes.
- Pero con 72 variantes se esperan ~3-4 con p < 0,05 por azar, y eso es justo lo que aparece.
- Sumar caídas rápidas y VIX a la regla del 15% (con 1/3 en 3x) sube las operaciones de 0,2 a 0,4 por año, pero
  **baja** el resultado: CAGR 12,2% vs 12,7% con la regla sola, y MDD −73% vs −66%.

**Conclusión:** más oportunidades = menos capacidad predictiva. La ventaja aparece solo en caídas grandes sin
recesión, que son raras por naturaleza.
