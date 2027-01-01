# Auditoría automática del paper trading (fase 3)

Resultado: **TODOS LOS CONTROLES OK**  
Generado: 2027-01-01T19:57:33-03:00 (se regenera en cada corrida; la fuente de verdad son los CSV de alpha/paper/datos/)

| Control | Resultado | Filas | Detalle |
|---|---|---:|---|
| cadena de hash: corridas.csv | OK | 48 |  |
| cadena de hash: macro.csv | OK | 62 |  |
| cadena de hash: mercado.csv | OK | 805 |  |
| cadena de hash: senales.csv | OK | 8 |  |
| cadena de hash: ejecuciones.csv | OK | 117 |  |
| cadena de hash: carteras.csv | OK | 90 |  |
| cadena de hash: incidentes.csv | OK | 35 |  |
| cadena de hash: eventos.csv | OK | 2 |  |
| fase2_spec.py sin cambios (sha256 = SPEC_SHA256) | OK | 1 | a0f199b47164e3b772b3e3738cc7c8ab01257199ca6ce4f647b1174aa1cc29c0 |
| cada señal se calculó con la spec congelada | OK | 8 | 0 distintas |
| señales re-derivadas desde insumos congelados | OK | 8 |  |
| ejecuciones: punta registrada, cantidad disponible, rueda y costos | OK | 15 |  |
| carteras: estado y valuación reconstruidos desde ejecuciones y mercado | OK | 90 |  |
| sin duplicados en señales | OK | 8 |  |
| sin duplicados en fotos diarias | OK | 90 |  |
| sin duplicados en ejecuciones | OK | 117 |  |
| sin duplicados en corridas | OK | 48 |  |

## Resumen

- **corridas**: 48
- **corridas_por_estado**: {'ok': 45, 'parcial': 3}
- **dias_habiles_sin_corrida**: ['No hubo corrida el 2026-12-07 (día hábil)', 'No hubo corrida el 2026-12-09 (día hábil)', 'No hubo corrida el 2026-12-14 (día hábil)']
- **senales_mensuales**: ['2026-11-30', '2026-12-31']
- **ejecuciones**: 15
- **ejecuciones_incompletas**: 0
- **incidentes_por_tipo**: {'inicio_tardio': 1, 'corrida_faltante': 3, 'corrida_fuera_de_rueda': 21, 'correccion_operativa': 1, 'fuente_caida': 3, 'mercado_cerrado': 6}
- **primera_corrida**: 2026-12-05T21:07:22-03:00
- **ultima_corrida**: 2027-01-01T19:57:25-03:00
