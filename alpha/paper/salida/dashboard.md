# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Todavía no hay ejecuciones: las carteras arrancan en la primera corrida con BYMA en rueda posterior a la primera señal. Las métricas aparecen desde ese día.

Corridas registradas: 1; última: 2026-12-05T21:07:22-03:00 (ok)

## Señales mensuales

| Fin de mes | Registrada | Estrategia | Exposición | SPY | SPXL | Liquidez | Tendencia ok | Empleo ok | Peligro | Pánico | Caída desde máx. |
|---|---|---|---:|---:|---:|---:|---|---|---|---|---:|
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | A GT-L 1,5x/0,5x | 1.50x | 75% | 25% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B Pánico 1x/1,5x | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B2 Pánico con salida por peligro | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | C Combinado (exploratoria) | 1.25x | 88% | 12% | 0% | True | True | False | False | -4.2% |

## Último libro registrado (2026-12-05T21:07:22-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21290.0 | 21340.0 | 7500.0 | 7500.0 | 0.23% | +0.19% | 387059.0 |
| SPXL | 16400.0 | 16440.0 | 11.0 | 3004.0 | 0.24% | +0.32% | 26432.0 |
| GGAL | 4792.5 | 4800.0 | 3720.0 | 6700.0 | 0.16% | n/d | 3240898.0 |

CCL GGAL 1753.0153117706 · CCL SPY 1756.3448241698

## Incidentes (últimos 15)

| Hora | Tipo | Severidad | Detalle |
|---|---|---|---|
| 2026-12-05T21:07:22-03:00 | inicio_tardio | bajo | La señal de 2026-11-30 se registra el 2026-12-05 porque el sistema se activó después del día hábil t+1; su ejecución será en la primera rueda disponible |

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-05T21:07:22-03:00 | workflow_dispatch | False | False | 1753.0153117706 | ok | 1 |

