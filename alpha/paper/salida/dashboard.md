# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (4 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 20; última: 2026-12-21T16:16:35-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 614 | 7.46% | 7.87% | n/d | 0.00% | -0.69% | n/d | n/d | +2.84 pp | +0.60 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.93x | 1.49x | 1.50x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 597 | 4.62% | 5.01% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.70 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 597 | 4.62% | 5.01% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.47 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 606 | 6.14% | 6.54% | n/d | 0.00% | -0.70% | n/d | n/d | +1.52 pp | +0.10 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.96x | 1.26x | 1.26x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 597 | 4.62% | 5.01% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 610 | 6.86% | 7.27% | n/d | 0.00% | -0.69% | n/d | n/d | +2.24 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.94x | 1.38x | 1.39x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 601 | 5.31% | 5.71% | n/d | 0.00% | -0.69% | n/d | n/d | +0.70 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.96x | 1.11x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 600 | 5.09% | 5.49% | n/d | 0.00% | -0.68% | n/d | n/d | +0.47 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.95x | 1.07x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 605 | 6.04% | 6.44% | n/d | 0.00% | -0.68% | n/d | n/d | +1.42 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.94x | 1.24x | 1.24x | 1 | 0 | 1 | 0 | 0 |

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

## Último libro registrado (2026-12-21T16:16:35-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21400.0 | 21410.0 | 1.0 | 40822.0 | 0.05% | +0.18% | 438902.0 |
| SPXL | 15700.0 | 15730.0 | 104.0 | 11125.0 | 0.19% | +0.16% | 15384.0 |
| GGAL | 5635.0 | 5640.0 | 6923.0 | 2461.0 | 0.09% | n/d | 2956187.0 |

CCL GGAL 1755.4101526888 · CCL SPY 1758.5923886994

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
| 2026-12-16T16:16:35-03:00 | workflow_dispatch | True | True | 1747.4490022653 | ok | 0 |
| 2026-12-16T20:36:45-03:00 | schedule | False | True | 1747.3027736553 | ok | 1 |
| 2026-12-17T16:16:38-03:00 | workflow_dispatch | True | True | 1746.0567403112 | ok | 0 |
| 2026-12-17T18:33:01-03:00 | schedule | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-17T23:07:32-03:00 | workflow_dispatch | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-18T15:16:34-03:00 | workflow_dispatch | True | True | 1746.3062223398 | ok | 0 |
| 2026-12-18T16:16:20-03:00 | workflow_dispatch | True | True | 1747.4563098025 | ok | 0 |
| 2026-12-18T18:20:37-03:00 | schedule | False | True | 1746.875 | ok | 1 |
| 2026-12-21T15:16:28-03:00 | workflow_dispatch | True | True | 1758.1170005478 | ok | 0 |
| 2026-12-21T16:16:35-03:00 | workflow_dispatch | True | True | 1755.4101526888 | ok | 0 |

