# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Datos prospectivos desde 2026-12-16 (10 ruedas). CAGR se muestra desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60; beta, tracking error y referencias equivalentes desde 60 y alfa anual desde 252. Con menos de 24 meses ninguna diferencia es evidencia estadística (ver PROTOCOLO.md).

Corridas registradas: 40; última: 2026-12-30T15:16:24-03:00 (ok)

## Métricas por cartera

| Cartera | Capital inicial USD | Capital actual USD | Retorno acum. (USD) | Retorno acum. (ARS) | CAGR | DD actual | DD máx. | Vol. anual | Sharpe | Dif. vs SPY | Dif. vs constante | Beta vs SPY | Tracking error | Alfa anual | Dif. vs β-equiv. (ex post) | Dif. vs vol-equiv. (ex post) | Costos obs. ARS | Costos modelo ARS | Rotación | Expo. media | Expo. máx. | Señales | Cambios expo. | Rebalanceos | Incid. liquidez | Ejec. incompletas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A GT-L 1,5x/0,5x | 571 | 611 | 7.08% | 7.12% | n/d | -2.41% | -2.41% | n/d | n/d | +2.59 pp | +0.54 pp | n/d | n/d | n/d | n/d | n/d | 6,909 | 8,997 | 0.91x | 1.50x | 1.51x | 1 | 0 | 1 | 0 | 0 |
| B Pánico 1x/1,5x | 571 | 597 | 4.49% | 4.53% | n/d | -1.58% | -1.58% | n/d | n/d | +0.00 pp | -0.64 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.93x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| B2 Pánico con salida por peligro | 571 | 597 | 4.49% | 4.53% | n/d | -1.58% | -1.58% | n/d | n/d | +0.00 pp | -0.43 pp | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.93x | 0.98x | 0.98x | 1 | 0 | 1 | 0 | 0 |
| C Combinado (exploratoria) | 571 | 605 | 5.88% | 5.91% | n/d | -2.03% | -2.03% | n/d | n/d | +1.38 pp | +0.09 pp | n/d | n/d | n/d | n/d | n/d | 6,954 | 8,633 | 0.94x | 1.26x | 1.27x | 1 | 0 | 1 | 0 | 0 |
| SPY comprar y mantener | 571 | 597 | 4.49% | 4.53% | n/d | -1.58% | -1.58% | n/d | n/d | +0.00 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,718 | 7,938 | 0.93x | 0.98x | 0.98x | 0 | 0 | 1 | 0 | 0 |
| Exposición constante 1.379x (equiv. A) | 571 | 608 | 6.54% | 6.57% | n/d | -2.24% | -2.24% | n/d | n/d | +2.04 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,913 | 8,817 | 0.92x | 1.39x | 1.40x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.12x (equiv. B) | 571 | 600 | 5.13% | 5.16% | n/d | -1.79% | -1.79% | n/d | n/d | +0.64 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,854 | 8,284 | 0.94x | 1.11x | 1.11x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.104x (equiv. B2) | 571 | 599 | 4.92% | 4.96% | n/d | -1.72% | -1.72% | n/d | n/d | +0.43 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,750 | 8,115 | 0.93x | 1.07x | 1.07x | 1 | 0 | 1 | 0 | 0 |
| Exposición constante 1.263x (equiv. C) | 571 | 604 | 5.79% | 5.82% | n/d | -2.00% | -2.00% | n/d | n/d | +1.29 pp | n/d | n/d | n/d | n/d | n/d | n/d | 6,814 | 8,468 | 0.92x | 1.24x | 1.25x | 1 | 0 | 1 | 0 | 0 |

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

## Último libro registrado (2026-12-30T15:16:24-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21300.0 | 21320.0 | 10674.0 | 15137.0 | 0.09% | +0.06% | 304644.0 |
| SPXL | 15500.0 | 15530.0 | 5000.0 | 2.0 | 0.19% | -0.07% | 27074.0 |
| GGAL | 5465.0 | 5475.0 | 3533.0 | 152.0 | 0.18% | n/d | 593547.0 |

CCL GGAL 1752.0820372537 · CCL SPY 1753.0678587777

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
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
| 2026-12-29T19:53:23-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 19:53:23.487716 fuera de 11:00-17:00; no se ejecuta |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-25T15:16:33-03:00 | workflow_dispatch | True | False | 1752.6579362821 | ok | 1 |
| 2026-12-25T16:16:22-03:00 | workflow_dispatch | True | False | 1752.6579362821 | ok | 1 |
| 2026-12-25T19:14:01-03:00 | schedule | False | False | 1752.6579362821 | ok | 1 |
| 2026-12-28T15:16:56-03:00 | workflow_dispatch | True | True | 1748.0577221098 | ok | 0 |
| 2026-12-28T16:16:34-03:00 | workflow_dispatch | True | True | 1742.640067556 | ok | 0 |
| 2026-12-28T22:18:54-03:00 | schedule | False | True | 1742.9467293066 | ok | 2 |
| 2026-12-29T15:16:29-03:00 | workflow_dispatch | True | True | 1739.8541029523 | ok | 0 |
| 2026-12-29T16:16:12-03:00 | workflow_dispatch | True | True | 1734.9683334861 | ok | 0 |
| 2026-12-29T19:53:23-03:00 | schedule | False | True | 1732.3520017621 | ok | 1 |
| 2026-12-30T15:16:24-03:00 | workflow_dispatch | True | True | 1752.0820372537 | ok | 0 |

