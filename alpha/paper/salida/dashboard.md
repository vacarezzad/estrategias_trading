# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (2 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 14; última: 2026-12-17T18:33:01-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 595 | 4.13% | 3.81% | n/d | 0.00% | -0.69% | n/d | n/d | +1.64 pp | +0.35 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.96x | 1.47x | 1.49x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 585 | 2.50% | 2.18% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.40 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.97x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 585 | 2.50% | 2.18% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | -0.27 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.97x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 590 | 3.37% | 3.05% | n/d | 0.00% | -0.70% | n/d | n/d | +0.87 pp | +0.05 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.98x | 1.25x | 1.25x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 585 | 2.50% | 2.18% | n/d | 0.00% | -0.67% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.97x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 593 | 3.79% | 3.47% | n/d | 0.00% | -0.69% | n/d | n/d | +1.29 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.96x | 1.37x | 1.38x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 587 | 2.89% | 2.58% | n/d | 0.00% | -0.69% | n/d | n/d | +0.40 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.98x | 1.10x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 587 | 2.77% | 2.45% | n/d | 0.00% | -0.68% | n/d | n/d | +0.27 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.96x | 1.06x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 590 | 3.31% | 2.99% | n/d | 0.00% | -0.68% | n/d | n/d | +0.82 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.96x | 1.23x | 1.24x | 1 | 0 | 1 | 0 | 0 |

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

## Último libro registrado (2026-12-17T18:33:01-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 20880.0 | 20900.0 | 46.0 | 7500.0 | 0.10% | -0.12% | 453770.0 |
| SPXL | 14670.0 | 14710.0 | 3000.0 | 3000.0 | 0.27% | -0.60% | 29567.0 |
| GGAL | 5375.0 | 5385.0 | 10000.0 | 59547.0 | 0.19% | n/d | 7830738.0 |

CCL GGAL 1745.0535236178 · CCL SPY 1743.0362724971

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
| 2026-12-05T21:07:22-03:00 | inicio_tardio | bajo | La señal de 2026-11-30 se registra el 2026-12-05 porque el sistema se activó después del día hábil t+1; su ejecución será en la primera rueda disponible |
| 2026-12-08T03:17:26-03:00 | corrida_faltante | alto | No hubo corrida el 2026-12-07 (día hábil) |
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

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-10T04:11:49-03:00 | schedule | False | False | 1750.3672714379 | parcial | 2 |
| 2026-12-11T05:42:30-03:00 | schedule | False | False | 1757.925057552 | ok | 1 |
| 2026-12-12T05:58:31-03:00 | schedule | False | False | 1759.6222715517 | ok | 0 |
| 2026-12-15T10:30:50-03:00 | schedule | False | False | 1778.7263932533 | parcial | 3 |
| 2026-12-16T05:10:50-03:00 | schedule | False | False | 1755.5332171612 | ok | 1 |
| 2026-12-16T15:16:13-03:00 | workflow_dispatch | True | True | 1751.4809490124 | ok | 0 |
| 2026-12-16T16:16:35-03:00 | workflow_dispatch | True | True | 1747.4490022653 | ok | 0 |
| 2026-12-16T20:36:45-03:00 | schedule | False | True | 1747.3027736553 | ok | 1 |
| 2026-12-17T16:16:38-03:00 | workflow_dispatch | True | True | 1746.0567403112 | ok | 0 |
| 2026-12-17T18:33:01-03:00 | schedule | False | True | 1745.0535236178 | ok | 1 |

