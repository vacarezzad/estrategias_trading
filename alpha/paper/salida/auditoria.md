# Auditoría automática del paper trading (fase 3)

Resultado: **TODOS LOS CONTROLES OK**  
Generado: 2026-12-29T16:16:21-03:00 (se regenera en cada corrida; la fuente de verdad son los CSV de alpha/paper/datos/)

| Control | Resultado | Filas | Detalle |
|---|---|---:|---|
| cadena de hash: corridas.csv | OK | 38 |  |
| cadena de hash: macro.csv | OK | 60 |  |
| cadena de hash: mercado.csv | OK | 649 |  |
| cadena de hash: senales.csv | OK | 4 |  |
| cadena de hash: ejecuciones.csv | OK | 108 |  |
| cadena de hash: carteras.csv | OK | 81 |  |
| cadena de hash: incidentes.csv | OK | 27 |  |
| cadena de hash: eventos.csv | OK | 2 |  |
| fase2_spec.py sin cambios (sha256 = SPEC_SHA256) | OK | 1 | a0f199b47164e3b772b3e3738cc7c8ab01257199ca6ce4f647b1174aa1cc29c0 |
| cada señal se calculó con la spec congelada | OK | 4 | 0 distintas |
| señales re-derivadas desde insumos congelados | OK | 4 |  |
| ejecuciones: punta registrada, cantidad disponible, rueda y costos | OK | 15 |  |
| carteras: estado y valuación reconstruidos desde ejecuciones y mercado | OK | 81 |  |
| sin duplicados en señales | OK | 4 |  |
| sin duplicados en fotos diarias | OK | 81 |  |
| sin duplicados en ejecuciones | OK | 108 |  |
| sin duplicados en corridas | OK | 38 |  |

## Resumen

- **corridas**: 38
- **corridas_por_estado**: {'ok': 35, 'parcial': 3}
- **dias_habiles_sin_corrida**: ['No hubo corrida el 2026-12-07 (día hábil)', 'No hubo corrida el 2026-12-09 (día hábil)', 'No hubo corrida el 2026-12-14 (día hábil)']
- **senales_mensuales**: ['2026-11-30']
- **ejecuciones**: 15
- **ejecuciones_incompletas**: 0
- **incidentes_por_tipo**: {'inicio_tardio': 1, 'corrida_faltante': 3, 'corrida_fuera_de_rueda': 17, 'correccion_operativa': 1, 'fuente_caida': 3, 'mercado_cerrado': 2}
- **primera_corrida**: 2026-12-05T21:07:22-03:00
- **ultima_corrida**: 2026-12-29T16:16:12-03:00
