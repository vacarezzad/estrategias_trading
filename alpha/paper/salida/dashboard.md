# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (3 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 18; última: 2026-12-18T18:20:37-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 608 | 6.51% | 6.20% | n/d | 0.00% | -0.69% | n/d | n/d | +2.51 pp | +0.53 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.94x | 1.48x | 1.50x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 594 | 4.00% | 3.69% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.61 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.96x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 594 | 4.00% | 3.69% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.42 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.96x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 601 | 5.34% | 5.03% | n/d | 0.00% | -0.70% | n/d | n/d | +1.34 pp | +0.08 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.97x | 1.25x | 1.26x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 594 | 4.00% | 3.69% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.96x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 605 | 5.98% | 5.67% | n/d | 0.00% | -0.69% | n/d | n/d | +1.98 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.95x | 1.38x | 1.39x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 597 | 4.61% | 4.30% | n/d | 0.00% | -0.69% | n/d | n/d | +0.61 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.97x | 1.11x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 596 | 4.42% | 4.11% | n/d | 0.00% | -0.68% | n/d | n/d | +0.42 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.95x | 1.06x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 601 | 5.25% | 4.94% | n/d | 0.00% | -0.68% | n/d | n/d | +1.26 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.95x | 1.23x | 1.24x | 1 | 0 | 1 | 0 | 0 |

Costos: observados = comisión + derechos + IVA + medio spread pagado; modelo = `costs.per_side` (escenario base de fase 1.5) sobre el mismo monto. Rotación = monto operado acumulado / valor medio.

Retorno absoluto (USD) y diferencias son cosas distintas: "Dif. vs SPY" es retorno acumulado menos el de SPY B&H; "Dif. vs constante" compara con la cartera de exposición constante operada con los mismos costos. β-equivalente y vol-equivalente son referencias analíticas EX POST (β y σ se estiman con los mismos datos que se evalúan; la liquidez rinde T-bills − 1 pp): no son carteras operadas ni ex ante.

![Carteras](graficos/carteras.png)

## Señales mensuales

| Fin de mes | Registrada | Estrategia | Exposición | SPY | SPXL | Liquidez | Tendencia ok | Empleo ok | Peligro | Pánico | Caída desde máx. |
|---|---|---|---:|---:|---:|---:|---|---|---|---|---:|
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | A GT-L 1,5x/0,5x | 1.50x | 75% | 25% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B Pánico 1x/1,5x | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B2 Pánico con salida por peligro | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | C Combinado (exploratoria) | 1.25x | 88% | 12% | 0% | True | True | False | False | -4.2% |

## Último libro registrado (2026-12-18T18:20:37-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21170.0 | 21230.0 | 7500.0 | 7500.0 | 0.28% | +0.12% | 526510.0 |
| SPXL | 15400.0 | 15460.0 | 3000.0 | 3000.0 | 0.39% | -0.06% | 26056.0 |
| GGAL | 5585.0 | 5595.0 | 7762.0 | 9688.0 | 0.18% | n/d | 6235755.0 |

CCL GGAL 1746.875 · CCL SPY 1748.9103742143

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
| 2026-12-08T03:17:26-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 03:17:26.186165 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-08T03:28:35-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 03:28:35.784861 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-08T23:56:26-03:00 | correccion_operativa | bajo | v2 2026-12-08: correcciones de la auditoría pre-ejecución C1 (horarios), M3 (sincronización), A1 (dividendos y ratios), A2 (interés de la liquidez T-bills − 1 p |
| 2026-12-08T23:56:26-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 23:56:26.974670 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-10T04:11:49-03:00 | corrida_faltante | alto | No hubo corrida el 2026-12-09 (día hábil) |
| 2026-12-10T04:11:49-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 04:11:49.067005 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-11T05:42:30-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 05:42:30.939656 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-15T10:30:50-03:00 | corrida_faltante | alto | No hubo corrida el 2026-12-14 (día hábil) |
| 2026-12-15T10:30:50-03:00 | fuente_caida | alto | BLS: Expecting value: line 1 column 1 (char 0) |
| 2026-12-15T10:30:50-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 10:30:50.328564 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-16T05:10:50-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 05:10:50.604879 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-16T20:36:45-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 20:36:45.462753 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-17T18:33:01-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 18:33:01.954047 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-17T23:07:32-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 23:07:32.664278 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-18T18:20:37-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 18:20:37.647267 fuera de 11:00-17:00; no se ejecuta |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-16T05:10:50-03:00 | schedule | False | False | 1755.5332171612 | ok | 1 |
| 2026-12-16T15:16:13-03:00 | workflow_dispatch | True | True | 1751.4809490124 | ok | 0 |
| 2026-12-16T16:16:35-03:00 | workflow_dispatch | True | True | 1747.4490022653 | ok | 0 |
| 2026-12-16T20:36:45-03:00 | schedule | False | True | 1747.3027736553 | ok | 1 |
| 2026-12-17T16:16:38-03:00 | workflow_dispatch | True | True | 1746.0567403112 | ok | 0 |
| 2026-12-17T18:33:01-03:00 | schedule | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-17T23:07:32-03:00 | workflow_dispatch | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-18T15:16:34-03:00 | workflow_dispatch | True | True | 1746.3062223398 | ok | 0 |
| 2026-12-18T16:16:20-03:00 | workflow_dispatch | True | True | 1747.4563098025 | ok | 0 |
| 2026-12-18T18:20:37-03:00 | schedule | False | True | 1746.875 | ok | 1 |

