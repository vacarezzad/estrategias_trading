# Auditoría inicial del paper trading (fase 3)

Estado: **completa. Parte 1 (señal inicial) 2026-12-05; parte 2 (primera rueda ejecutada) 2026-12-16, al final.** La parte 2, sobre las primeras ejecuciones y fotos de cartera,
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

---

# Parte 2: primera rueda ejecutada (2026-12-16)

## 7. Calendario real hasta la primera ejecución

La primera ejecución fue el **miércoles 16 de diciembre a las 15:16**, no el 9 como estaba previsto. Entre el 7 y el
15 de diciembre se perdieron **6 ruedas** (7, 9, 10, 11, 14 y 15) porque GitHub corrió los horarios programados con
6 a 12 horas de demora, siempre de madrugada (ver `corridas.csv`: 03:17, 23:56, 04:11, 05:42, 05:58, 10:30 y 05:10).
Ninguna de esas corridas ejecutó: todas registraron `corrida_fuera_de_rueda`, que es lo correcto. El 8 fue feriado.
Desde el 16 una tarea programada de Claude lanza el workflow por la API (`workflow_dispatch`) los días hábiles a las
15:15 y 16:15. Las dos corridas del 16 arrancaron en menos de un minuto.

| Corrida | Hora | Rueda | BYMA abierto | Resultado |
|---|---|---|---|---|
| `20261216T151613-49869544373` | 15:16 | sí | sí (barras Yahoo .BA de las 14:55) | 9 aportes, 18 compras, 9 fotos |
| `20261216T161635-49882190909` | 16:16 | sí | sí | solo mercado (idempotente: ya había ejecutado en el día) |

## 8. Aportes y compras

Las 9 carteras recibieron ARS 1.000.000 = **USD 570,945405** al CCL GGAL de la corrida (1.751,48), en la misma
corrida. Todas las compras fueron a la punta vendedora de data912 y ninguna quedó limitada por la cantidad de la punta.

| | Bid | Ask | Cant. bid | Cant. ask | Spread | Prima vs teórico | Demanda conjunta |
|---|---:|---:|---:|---:|---:|---:|---:|
| CEDEAR SPY | 20.270 | 20.280 | 48 | 49.009 | 0,05% | +0,26% | 396 |
| CEDEAR SPXL | 13.330 | 13.360 | 1 | 10.452 | 0,22% | +0,25% | 57 |

| Cartera | Expo. objetivo | SPY | SPXL | Efectivo USD | Expo. efectiva | Valor ARS |
|---|---:|---:|---:|---:|---:|---:|
| A GT-L | 1,500 | 36 | 18 | 13,12 | 1,461 | 993.091 |
| B Pánico | 1,000 | 48 | 0 | 11,47 | 0,980 | 993.282 |
| B2 Pánico con salida | 1,000 | 48 | 0 | 11,47 | 0,980 | 993.282 |
| C Combinado | 1,250 | 43 | 9 | 0,64 | 1,241 | 993.046 |
| SPY B&H | 1,000 | 48 | 0 | 11,47 | 0,980 | 993.282 |
| CTE_A | 1,379 | 39 | 14 | 8,87 | 1,361 | 993.087 |
| CTE_B | 1,120 | 46 | 4 | 4,06 | 1,100 | 993.146 |
| CTE_B2 | 1,104 | 46 | 3 | 11,74 | 1,060 | 993.250 |
| CTE_C | 1,263 | 42 | 9 | 12,29 | 1,220 | 993.186 |

El faltante de exposición viene de las cantidades enteras: con 49 CEDEARs SPY, B, B2 y SPY B&H se pasaban de
ARS 1.000.000 por las comisiones, y quedó 1 pendiente con motivo `efectivo_insuficiente_redondeo` (sin efectivo para
completarlo, no es una orden viva). El caso más alejado es CTE_B2: 1,060 contra 1,104, porque un CEDEAR SPXL mueve
~4 puntos de exposición.

## 9. Costos observados vs modelados

| Instrumento | CEDEARs | Monto ARS | Costo observado | Costo modelado (`costs.per_side`) |
|---|---:|---:|---:|---:|
| SPY | 396 | 8.030.880 | 0,690% | 0,815% |
| SPXL | 57 | 761.520 | 0,778% | 1,265% |

El costo observado es comisión 0,5% + derechos 0,05% + IVA = 0,6655%, más el medio spread pagado (0,025% en SPY,
0,11% en SPXL). Por cartera, entre ARS 6.718 (B, B2 y SPY B&H) y ARS 6.954 (C), es decir 0,67% a 0,70% del capital.
Hoy el supuesto del backtest es **conservador**: con SPXL, entre 0,4 y 0,5 puntos por lado.

## 10. Shortfall contra el cierre del 30-nov

Todas las carteras compraron más barato que el cierre del día de la señal: el CEDEAR SPY 5,3% abajo (21.410 → 20.280)
y el SPXL 19,5% abajo (16.590 → 13.360, que incluye la distribución de USD 9,986 por acción de SPXL con fecha ex
10-dic). El shortfall va de −5,6% del monto (B, B2, SPY B&H) a −10,2% (A). Es movimiento de mercado durante las
dos semanas y media de demora, no costo de ejecución, y no favorece a ninguna estrategia frente a su referencia:
todas las carteras arrancaron el mismo día, al mismo precio.

## 11. Eventos e interés

- `eventos.csv`: Yahoo registró la distribución de SPXL (USD 9,986, ex 10-dic). No se acreditó a nadie, porque
  ninguna cartera tenía SPXL ese día (correcto). El próximo evento es el dividendo trimestral de SPY, cuya fecha ex
  probable es el viernes 18-dic: será la primera prueba real de A1.
- `macro.csv`: ^IRX registrado a diario desde el 8-dic (4,24% a 4,28%). El primer devengamiento de interés será en la
  próxima rueda: con 4,275%, la liquidez rinde 3,275% anual.

## 12. Auditoría con filas

- `auditar.py`: 17 controles OK, incluidos los de ejecuciones (27 filas) y carteras (9 filas).
- Oráculo independiente (`auditoria_independiente/oraculo.py`, sin compartir código con el sistema): reconstruye las
  27 ejecuciones y las 9 fotos **sin ninguna diferencia**. La conservación da 0,000000 ARS en las 9 carteras: el
  patrimonio cae exactamente en comisiones + derechos + IVA + medio spread.

## 13. Observaciones nuevas

- **O1. Detección de huecos.** `paso_huecos` cuenta como cubierto cualquier día con una corrida, aunque haya sido de
  madrugada. Por eso no hay incidente `corrida_faltante` del 10, 11 y 15 de diciembre, aunque esas ruedas se
  perdieron. Corrección propuesta, hacia adelante: un día hábil está cubierto solo si tuvo una corrida en rueda.
- **O2. Diferencia entre data912 y BYMA open data** en la misma consulta. Las puntas vendedoras eran 20.280 contra
  20.310 en SPY (0,15%) y 13.360 contra 13.410 en SPXL (0,37%). data912 puede ir algo atrasado. El efecto es de
  ~ARS 1.400 a 2.000 por cartera, casi igual en todas. Refuerza la recomendación M1, que sigue abierta.
- **O3. Dependencia operativa.** La corrida diaria depende ahora de la tarea programada de Claude. El cron de GitHub
  queda de respaldo y la detección de huecos (una vez corregida O1) lo hace visible si falla.
