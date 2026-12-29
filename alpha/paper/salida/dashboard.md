# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (9 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 37; última: 2026-12-29T15:16:29-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 620 | 8.60% | 7.88% | n/d | -1.02% | -1.02% | n/d | n/d | +3.13 pp | +0.66 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.91x | 1.50x | 1.51x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 602 | 5.48% | 4.78% | n/d | -0.65% | -0.67% | n/d | n/d | +0.00 pp | -0.77 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.94x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 602 | 5.48% | 4.78% | n/d | -0.65% | -0.67% | n/d | n/d | +0.00 pp | -0.52 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.94x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 612 | 7.15% | 6.44% | n/d | -0.85% | -0.85% | n/d | n/d | +1.67 pp | +0.11 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.94x | 1.26x | 1.27x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 602 | 5.48% | 4.78% | n/d | -0.65% | -0.67% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.94x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 616 | 7.95% | 7.23% | n/d | -0.94% | -0.94% | n/d | n/d | +2.47 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.92x | 1.39x | 1.40x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 607 | 6.25% | 5.54% | n/d | -0.74% | -0.74% | n/d | n/d | +0.77 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.94x | 1.11x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 605 | 6.00% | 5.29% | n/d | -0.71% | -0.71% | n/d | n/d | +0.52 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.93x | 1.07x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 611 | 7.04% | 6.33% | n/d | -0.84% | -0.84% | n/d | n/d | +1.56 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.92x | 1.24x | 1.25x | 1 | 0 | 1 | 0 | 0 |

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

## Último libro registrado (2026-12-29T15:16:29-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21360.0 | 21370.0 | 2.0 | 14339.0 | 0.05% | +0.14% | 305472.0 |
| SPXL | 15820.0 | 15860.0 | 4974.0 | 1252.0 | 0.25% | +0.02% | 5143.0 |
| GGAL | 5485.0 | 5490.0 | 724.0 | 1075.0 | 0.09% | n/d | 1176141.0 |

CCL GGAL 1739.8541029523 · CCL SPY 1742.2919198547

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
| 2026-12-16T05:10:50-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 05:10:50.604879 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-16T20:36:45-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 20:36:45.462753 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-17T18:33:01-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 18:33:01.954047 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-17T23:07:32-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 23:07:32.664278 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-18T18:20:37-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 18:20:37.647267 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-21T20:51:15-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 20:51:15.240613 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-22T15:16:13-03:00 | fuente_caida | bajo | BYMA open data: HTTPSConnectionPool(host='open.bymadata.com.ar', port=443): Max retries exceeded with url: /vanoms-be-core/rest/api/bymadata/free/cedears (Cause |
| 2026-12-22T19:32:31-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 19:32:31.522000 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-23T19:19:39-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 19:19:39.733945 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-24T19:15:14-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 19:15:14.029890 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-25T15:16:33-03:00 | mercado_cerrado | bajo | BYMA sin operaciones hoy (feriado o sin datos); no se ejecuta |
| 2026-12-25T16:16:22-03:00 | mercado_cerrado | bajo | BYMA sin operaciones hoy (feriado o sin datos); no se ejecuta |
| 2026-12-25T19:14:01-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 19:14:01.328820 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-28T22:18:54-03:00 | fuente_caida | bajo | BYMA open data: HTTPSConnectionPool(host='open.bymadata.com.ar', port=443): Max retries exceeded with url: /vanoms-be-core/rest/api/bymadata/free/cedears (Cause |
| 2026-12-28T22:18:54-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 22:18:54.784665 fuera de 11:00-17:00; no se ejecuta |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-24T15:16:24-03:00 | workflow_dispatch | True | True | 1755.7848906734 | ok | 0 |
| 2026-12-24T16:16:27-03:00 | workflow_dispatch | True | True | 1766.7292310427 | ok | 0 |
| 2026-12-24T19:15:14-03:00 | schedule | False | True | 1766.7292310427 | ok | 1 |
| 2026-12-25T15:16:33-03:00 | workflow_dispatch | True | False | 1752.6579362821 | ok | 1 |
| 2026-12-25T16:16:22-03:00 | workflow_dispatch | True | False | 1752.6579362821 | ok | 1 |
| 2026-12-25T19:14:01-03:00 | schedule | False | False | 1752.6579362821 | ok | 1 |
| 2026-12-28T15:16:56-03:00 | workflow_dispatch | True | True | 1748.0577221098 | ok | 0 |
| 2026-12-28T16:16:34-03:00 | workflow_dispatch | True | True | 1742.640067556 | ok | 0 |
| 2026-12-28T22:18:54-03:00 | schedule | False | True | 1742.9467293066 | ok | 2 |
| 2026-12-29T15:16:29-03:00 | workflow_dispatch | True | True | 1739.8541029523 | ok | 0 |

