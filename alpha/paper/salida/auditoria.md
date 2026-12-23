# Auditoría automática del paper trading (fase 3)

Resultado: **TODOS LOS CONTROLES OK**  
Generado: 2026-12-23T16:16:24-03:00 (se regenera en cada corrida; la fuente de verdad son los CSV de alpha/paper/datos/)

| Control | Resultado | Filas | Detalle |
|---|---|---:|---|
| cadena de hash: corridas.csv | OK | 26 |  |
| cadena de hash: macro.csv | OK | 57 |  |
| cadena de hash: mercado.csv | OK | 455 |  |
| cadena de hash: senales.csv | OK | 4 |  |
| cadena de hash: ejecuciones.csv | OK | 81 |  |
| cadena de hash: carteras.csv | OK | 54 |  |
| cadena de hash: incidentes.csv | OK | 20 |  |
| cadena de hash: eventos.csv | OK | 2 |  |
| fase2_spec.py sin cambios (sha256 = SPEC_SHA256) | OK | 1 | a0f199b47164e3b772b3e3738cc7c8ab01257199ca6ce4f647b1174aa1cc29c0 |
| cada señal se calculó con la spec congelada | OK | 4 | 0 distintas |
| señales re-derivadas desde insumos congelados | OK | 4 |  |
| ejecuciones: punta registrada, cantidad disponible, rueda y costos | OK | 15 |  |
| carteras: estado y valuación reconstruidos desde ejecuciones y mercado | OK | 54 |  |
| sin duplicados en señales | OK | 4 |  |
| sin duplicados en fotos diarias | OK | 54 |  |
| sin duplicados en ejecuciones | OK | 81 |  |
| sin duplicados en corridas | OK | 26 |  |

## Resumen

- **corridas**: 26
- **corridas_por_estado**: {'ok': 23, 'parcial': 3}
- **dias_habiles_sin_corrida**: ['No hubo corrida el 2026-12-07 (día hábil)', 'No hubo corrida el 2026-12-09 (día hábil)', 'No hubo corrida el 2026-12-14 (día hábil)']
- **senales_mensuales**: ['2026-11-30']
- **ejecuciones**: 15
- **ejecuciones_incompletas**: 0
- **incidentes_por_tipo**: {'inicio_tardio': 1, 'corrida_faltante': 3, 'corrida_fuera_de_rueda': 13, 'correccion_operativa': 1, 'fuente_caida': 2}
- **primera_corrida**: 2026-12-05T21:07:22-03:00
- **ultima_corrida**: 2026-12-23T16:16:16-03:00
