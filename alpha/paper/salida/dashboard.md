# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Todavía no hay ejecuciones: las carteras arrancan en la primera corrida con BYMA en rueda posterior a la primera señal. Las métricas aparecen desde ese día.

Corridas registradas: 3; última: 2026-12-08T03:28:35-03:00 (ok)

## Señales mensuales

| Fin de mes | Registrada | Estrategia | Exposición | SPY | SPXL | Liquidez | Tendencia ok | Empleo ok | Peligro | Pánico | Caída desde máx. |
|---|---|---|---:|---:|---:|---:|---|---|---|---|---:|
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | A GT-L 1,5x/0,5x | 1.50x | 75% | 25% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B Pánico 1x/1,5x | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B2 Pánico con salida por peligro | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | C Combinado (exploratoria) | 1.25x | 88% | 12% | 0% | True | True | False | False | -4.2% |

## Último libro registrado (2026-12-08T03:28:35-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 20970.0 | 21110.0 | 4.0 | 40.0 | 0.67% | +0.09% | 108778.0 |
| SPXL | 15570.0 | 15920.0 | 48.0 | 50.0 | 2.22% | -0.65% | 6893.0 |
| GGAL | 4655.0 | 4685.0 | 2298.0 | 100.0 | 0.64% | n/d | 562923.0 |

CCL GGAL 1749.0636204333 · CCL SPY 1750.6344741358

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
| 2026-12-05T21:07:22-03:00 | inicio_tardio | bajo | La señal de 2026-11-30 se registra el 2026-12-05 porque el sistema se activó después del día hábil t+1; su ejecución será en la primera rueda disponible |
| 2026-12-08T03:17:26-03:00 | corrida_faltante | alto | No hubo corrida el 2026-12-07 (día hábil) |
| 2026-12-08T03:17:26-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 03:17:26.186165 fuera de 11:00-17:00; no se ejecuta |
| 2026-12-08T03:28:35-03:00 | corrida_fuera_de_rueda | medio | Corrida a las 03:28:35.784861 fuera de 11:00-17:00; no se ejecuta |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-05T21:07:22-03:00 | workflow_dispatch | False | False | 1753.0153117706 | ok | 1 |
| 2026-12-08T03:17:26-03:00 | schedule | False | True | 1749.063670412 | parcial | 2 |
| 2026-12-08T03:28:35-03:00 | schedule | False | True | 1749.0636204333 | ok | 1 |

