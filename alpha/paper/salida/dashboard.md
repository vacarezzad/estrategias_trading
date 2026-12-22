# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (5 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 23; última: 2026-12-22T16:17:12-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 609 | 6.60% | 7.07% | n/d | -0.80% | -0.80% | n/d | n/d | +2.48 pp | +0.52 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.93x | 1.49x | 1.50x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 595 | 4.13% | 4.58% | n/d | -0.47% | -0.67% | n/d | n/d | +0.00 pp | -0.61 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 595 | 4.13% | 4.58% | n/d | -0.47% | -0.67% | n/d | n/d | +0.00 pp | -0.41 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 602 | 5.45% | 5.91% | n/d | -0.65% | -0.70% | n/d | n/d | +1.32 pp | +0.08 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.95x | 1.26x | 1.26x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 595 | 4.13% | 4.58% | n/d | -0.47% | -0.67% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.95x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 606 | 6.08% | 6.55% | n/d | -0.73% | -0.73% | n/d | n/d | +1.95 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.94x | 1.38x | 1.39x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 598 | 4.73% | 5.19% | n/d | -0.55% | -0.69% | n/d | n/d | +0.61 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.95x | 1.11x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 597 | 4.54% | 5.00% | n/d | -0.53% | -0.68% | n/d | n/d | +0.41 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.94x | 1.07x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 602 | 5.36% | 5.83% | n/d | -0.64% | -0.68% | n/d | n/d | +1.24 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.94x | 1.24x | 1.24x | 1 | 0 | 1 | 0 | 0 |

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

## Último libro registrado (2026-12-22T16:17:12-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21330.0 | 21350.0 | 2652.0 | 2910.0 | 0.09% | +0.11% | 354212.0 |
| SPXL | 15520.0 | 15560.0 | 6.0 | 6281.0 | 0.26% | +0.04% | 12168.0 |
| GGAL | 5690.0 | 5700.0 | 440.0 | 8470.0 | 0.18% | n/d | 2389198.0 |

CCL GGAL 1758.25875496 · CCL SPY 1760.1330507577

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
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
| 2026-12-21T20:51:15-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 20:51:15.240613 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-22T15:16:13-03:00 | fuente_caida | bajo | BYMA open data: HTTPSConnectionPool(host='open.bymadata.com.ar', port=443): Max retries exceeded with url: /vanoms-be-core/rest/api/bymadata/free/cedears (Cause |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-17T18:33:01-03:00 | schedule | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-17T23:07:32-03:00 | workflow_dispatch | False | True | 1745.0535236178 | ok | 1 |
| 2026-12-18T15:16:34-03:00 | workflow_dispatch | True | True | 1746.3062223398 | ok | 0 |
| 2026-12-18T16:16:20-03:00 | workflow_dispatch | True | True | 1747.4563098025 | ok | 0 |
| 2026-12-18T18:20:37-03:00 | schedule | False | True | 1746.875 | ok | 1 |
| 2026-12-21T15:16:28-03:00 | workflow_dispatch | True | True | 1758.1170005478 | ok | 0 |
| 2026-12-21T16:16:35-03:00 | workflow_dispatch | True | True | 1755.4101526888 | ok | 0 |
| 2026-12-21T20:51:15-03:00 | schedule | False | True | 1757.3643410853 | ok | 1 |
| 2026-12-22T15:16:13-03:00 | workflow_dispatch | True | True | 1759.1742708825 | ok | 1 |
| 2026-12-22T16:17:12-03:00 | workflow_dispatch | True | True | 1758.25875496 | ok | 0 |

