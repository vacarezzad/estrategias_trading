# Proyecto Alpha — Fase 3: tablero de paper trading

Simulación prospectiva sin dinero real. Reglas congeladas en `alpha/fase2_spec.py` (sha256 `a0f199b47164e3b7…`). Se regenera en cada corrida.

> Todavía no hay ejecuciones: las carteras arrancan en la primera corrida con BYMA en rueda posterior a la primera señal. Las métricas aparecen desde ese día.

Corridas registradas: 9; última: 2026-12-16T05:10:50-03:00 (ok)

## Señales mensuales

| Fin de mes | Registrada | Estrategia | Exposición | SPY | SPXL | Liquidez | Tendencia ok | Empleo ok | Peligro | Pánico | Caída desde máx. |
|---|---|---|---:|---:|---:|---:|---|---|---|---|---:|
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | A GT-L 1,5x/0,5x | 1.50x | 75% | 25% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B Pánico 1x/1,5x | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | B2 Pánico con salida por peligro | 1.00x | 100% | 0% | 0% | True | True | False | False | -4.2% |
| 2026-11-30 | 2026-12-05T21:07:22-03:00 | C Combinado (exploratoria) | 1.25x | 88% | 12% | 0% | True | True | False | False | -4.2% |

## Último libro registrado (2026-12-16T05:10:50-03:00)

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 20170.0 | 20190.0 | 8.0 | 7500.0 | 0.10% | +0.17% | 421754.0 |
| SPXL | 13100.0 | 13140.0 | 51.0 | 3000.0 | 0.30% | +0.11% | 20180.0 |
| GGAL | 5230.0 | 5240.0 | 251.0 | 54800.0 | 0.19% | n/d | 5117316.0 |

CCL GGAL 1755.5332171612 · CCL SPY 1758.5289653038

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

## Corridas (últimas 10)

| Inicio | Evento | Rueda | BYMA abierto | CCL | Estado | Incidentes |
|---|---|---|---|---:|---|---:|
| 2026-12-05T21:07:22-03:00 | workflow_dispatch | False | False | 1753.0153117706 | ok | 1 |
| 2026-12-08T03:17:26-03:00 | schedule | False | True | 1749.063670412 | parcial | 2 |
| 2026-12-08T03:28:35-03:00 | schedule | False | True | 1749.0636204333 | ok | 1 |
| 2026-12-08T23:56:26-03:00 | schedule | False | False | 1746.6392382628 | ok | 2 |
| 2026-12-10T04:11:49-03:00 | schedule | False | False | 1750.3672714379 | parcial | 2 |
| 2026-12-11T05:42:30-03:00 | schedule | False | False | 1757.925057552 | ok | 1 |
| 2026-12-12T05:58:31-03:00 | schedule | False | False | 1759.6222715517 | ok | 0 |
| 2026-12-15T10:30:50-03:00 | schedule | False | False | 1778.7263932533 | parcial | 3 |
| 2026-12-16T05:10:50-03:00 | schedule | False | False | 1755.5332171612 | ok | 1 |

