# Auditoría inicial del paper trading (fase 3)

Estado: **parte 1 de 2 (señal inicial), 2026-12-05.** La parte 2, sobre las primeras ejecuciones y fotos de cartera,
se agrega cuando corra la primera rueda disponible (prevista el miércoles 2026-12-09).

> **Corrección 2026-12-08** (auditoría independiente pre-ejecución): esta parte dice que el 7 de diciembre era no
> laborable y que no habría rueda. Es un error: BYMA operó ese día. Las corridas programadas arrancaron 11,5 horas
> tarde y la rueda se perdió. El texto original se mantiene abajo sin cambios.

## 1. Activación

| Ítem | Valor |
|---|---|
| Workflow | `.github/workflows/alpha_paper.yml` en la rama por defecto `claude/project-thread-1e2h42` (commit `94c2e7e`) |
| Horarios | días hábiles 18:47 y 19:17 UTC (15:47 y 16:17 hora argentina) + ejecución manual |
| Spec congelada | `alpha/fase2_spec.py`, sha256 `a0f199b47164e3b772b3e3738cc7c8ab01257199ca6ce4f647b1174aa1cc29c0` |
| Corrida de prueba (sin guardar) | run 47585869855, 2026-12-05 21:05 ART: todas las fuentes respondieron, auditoría OK |
| Primera corrida real | run 47586005920, id `20261205T210722-47586005920`, 2026-12-05 21:07:22 ART, commit de datos `ff8bf25` |

## 2. Primera corrida real: qué quedó registrado

**Fuentes que respondieron:** data912 CEDEARs y acciones, BYMA open data, Yahoo 1 minuto, Yahoo cotización, BLS,
Yahoo diario. Ninguna caída.

**Mercado (sábado, libro del cierre del viernes 4 de diciembre):**

| Símbolo | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico |
|---|---:|---:|---:|---:|---:|---:|
| CEDEAR SPY | 21.290 | 21.340 | 7.500 | 7.500 | 0,23% | +0,19% |
| CEDEAR SPXL | 16.400 | 16.440 | 11 | 3.004 | 0,24% | +0,32% |
| GGAL (para el CCL) | 4.792,5 | 4.800 | 3.720 | 6.700 | 0,16% | |

CCL GGAL 1.753,02 · CCL SPY 1.756,34 (diferencia 0,19%). BYMA open data devolvió ceros y Yahoo mostró como último
dato el viernes 4, así que el sistema marcó correctamente `byma_abierto = False` y no intentó ejecutar.

Observación de liquidez: la punta compradora de SPXL tenía solo 11 CEDEARs (~ARS 180.000). Para comprar alcanza
(3.004 del lado vendedor), pero una reducción grande de SPXL en un día podría quedar parcial; el motor lo registraría
como ejecución incompleta.

**Macro:** 46 observaciones de desempleo BLS (2023-01 a 2026-11, sin 2025-10, que BLS no publicó) cargadas como
`carga_inicial`. Desde ahora, cada dato nuevo o revisado queda con la hora en que el sistema lo vio por primera vez.

**Señal de fin de noviembre de 2026** (registrada 2026-12-05 21:07:22 ART; insumos congelados en
`datos/insumos/senal_2026-11-30.json`, sha256 `f090f17b…a6f1526`):

| Indicador | Valor | Regla | Resultado |
|---|---|---|---|
| Nivel SPY ajustado (30-nov) | 732,92 | > SMA de 10 fines de mes (730,20) | tendencia OK (margen 0,37%) |
| Desempleo t−1 (octubre 2026) | 4,1% | ≤ media de 12 meses (4,27%) | empleo OK |
| Peligro | | tendencia mal y empleo mal | no |
| Caída desde el máximo mensual (765,15, ago-2026) | −4,2% | ≤ −15% | no |
| Pánico (gatillo en los últimos 12 meses) | | | no |

| Estrategia | Exposición | SPY | SPXL | Liquidez | Exposición constante de control |
|---|---:|---:|---:|---:|---:|
| A GT-L | 1,50x | 75% | 25% | 0% | 1,379x |
| B Pánico | 1,00x | 100% | 0% | 0% | 1,120x |
| B2 Pánico con salida | 1,00x | 100% | 0% | 0% | 1,104x |
| C Combinado | 1,25x | 87,5% | 12,5% | 0% | 1,263x |

Precios de referencia (cierre del 30-nov): SPY USD 732,92, SPXL USD 237,56, CEDEAR SPY ARS 21.410, CEDEAR SPXL
ARS 16.590. Contra ellos se medirá el shortfall de la primera ejecución.

## 3. Controles de la auditoría automática (`salida/auditoria.md`)

Los 16 controles dieron OK: cadenas de hash de los 7 registros, spec sin cambios, la señal re-derivada desde sus
insumos congelados coincide en exposición, banderas y pesos, y no hay duplicados. Los controles de ejecuciones y
carteras todavía no tienen filas.

Verificación manual adicional: SMA10 = promedio de los cierres mensuales feb-nov 2026 = 7.302,0 / 10 = 730,20;
media de desempleo nov-2025 a oct-2026 (12 meses, todos con dato) = 51,2 / 12 = 4,267. Coinciden con lo registrado.

## 4. Diferencias con el piloto de fase 2

El piloto (`alpha/paper/senales.csv` de la rama del PR) registró la misma señal con las mismas exposiciones. Su
columna informativa `maximo_historico` usaba el máximo **diario** (779,09, caída −5,9%); la regla congelada usa el
máximo de los **cierres mensuales** (765,15, caída −4,2%), que es lo que registra fase 3. Ninguna bandera cambia. El
piloto queda como archivo de fase 2 y no forma parte del registro prospectivo.

## 5. Incidentes

| Tipo | Severidad | Detalle |
|---|---|---|
| `inicio_tardio` | bajo | La señal de 2026-11-30 se registró el 5 de diciembre porque el sistema se activó después del día hábil t+1. La ejecución será en la primera rueda disponible (el 7 de diciembre es día no laborable y el 8 feriado). Es la única desviación de calendario prevista y afecta a las 9 carteras por igual. |

## 6. Pendiente para la parte 2

- Corridas del lunes 7 y martes 8: deben registrar `mercado_cerrado` si BYMA no opera, sin ejecutar.
- Primera rueda: aporte inicial de las 9 carteras, compras a la punta vendedora, cantidades limitadas por la punta,
  costos observados vs modelados, shortfall contra el cierre del 30-nov, y primeras fotos de cartera.
- Auditoría automática con filas en los controles de ejecuciones y carteras.
