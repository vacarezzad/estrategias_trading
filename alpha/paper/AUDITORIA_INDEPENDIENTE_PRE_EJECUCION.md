# Auditoría independiente pre-ejecución — paper trading de fase 3

Fecha: 2026-12-08 (antes de la primera rueda con ejecución). Alcance: `alpha/paper/` en la rama por defecto
(commit de código `94c2e7e`, registros hasta `9d378e8`). Restricciones respetadas: no se modificó ninguna estrategia,
parámetro, registro ni regla del protocolo; no se corrigió nada antes de presentar estos hallazgos.

> **Dictamen actualizado 2026-12-16: APROBADO CON OBSERVACIONES.** La re-auditoría de la primera rueda ejecutada
> (16-dic) no encontró diferencias: el oráculo independiente reconstruye las 27 ejecuciones y las 9 fotos, y la
> conservación da 0 en las 9 carteras. Observaciones abiertas en la sección 9.
>
> **Actualización 2026-12-08, tarde.** Diego aprobó corregir C1, A1-A5 y M3 (no M2). Están implementadas y probadas
> (sección 8). Estado: **pendiente de re-auditar la primera rueda ejecutada**; si el oráculo no encuentra diferencias
> sobre los registros reales, el dictamen pasa a APROBADO CON OBSERVACIONES. El texto de las secciones 1 a 7 es el
> dictamen original y no se modificó.

## 1. Resumen ejecutivo

**Dictamen: NO APROBADO en su estado actual.** Pasa a **APROBADO CON OBSERVACIONES** si se corrigen el hallazgo
crítico C1 y los altos A1 a A5 (sección 6).

**Lo que está bien.**
- La contabilidad es exacta y reconstruible. Un oráculo escrito aparte, sin compartir código con el sistema,
  reconstruye cada CEDEAR, cada costo, cada movimiento de efectivo y cada foto diaria desde los CSV crudos, sin
  diferencias. Operar no crea ni destruye patrimonio más allá de las comisiones y el medio spread, con error menor
  a ARS 0,0001.
- La señal no usa información futura. Probado alterando datos posteriores al fin de mes y el ajuste por dividendos.
- La señal real del 30-nov coincide con la del oráculo.
- Las cadenas de hash están íntegras.

**Lo que impide aprobar.**
- **(C1) La programación de GitHub no es confiable.** El lunes 7 de diciembre BYMA operó, pero las dos corridas
  programadas para ese día arrancaron 11,5 horas tarde, a las 03:17 del martes. La primera ejecución prospectiva se
  perdió y el sistema la registró como corrida faltante.
- **(A1) Dividendos y cambios de ratio no se modelan.** La señal usa precios ajustados por dividendos, pero las
  carteras no cobran el dividendo del CEDEAR SPY. Eso destruye patrimonio de forma artificial: ~0,3% por trimestre en
  SPY B&H. El primer ex-dividendo de SPY cae alrededor del 18-dic. El sesgo no es parejo, porque depende del peso de
  SPY en cada cartera.
- **(A2) La liquidez no rinde lo que dice la spec congelada.** La spec dice que rinde T-bills − 1 pp y el motor le
  asigna 0%.
- **(A3) El detector de "BYMA abierto" no mira la fecha.** En un feriado puede habilitar una ejecución con el libro
  de la rueda anterior.
- **(A4) Si SPXL queda sin cotización, la corrida entera falla**, incluso para las carteras que no tienen SPXL.
- **(A5) Faltan dos benchmarks pedidos:** beta equivalente y volatilidad equivalente.

## 2. Hallazgos

### Crítico

**C1. Corridas programadas con demora extrema: se perdió la primera rueda.**
- Evidencia: runs 48000926321 y 48002463706 (evento `schedule`), creados el 2026-12-08 a las 06:16 y 06:28 UTC.
  Los únicos horarios programados son 18:47 y 19:17 UTC, así que son las corridas del lunes 7 con unas 11,5 h de
  demora.
- `mercado.csv` de esa corrida muestra barras de Yahoo del 7-dic hasta las 16:59 y volumen BYMA de SPY de 108.799
  CEDEARs: BYMA operó el lunes 7.
- `incidentes.csv`: `corrida_faltante 2026-12-07` y dos `corrida_fuera_de_rueda` a las 03:17 y 03:28.
- Además, la documentación (`README`, `PROTOCOLO`, `AUDITORIA_INICIAL`) afirmaba que el 7-dic no habría rueda. Era un
  día no laborable, pero el mercado operó.
- Impacto: con dos horarios por día, una demora de GitHub de más de 1 hora 13 minutos deja el día sin ejecución.
  Las señales se ejecutan en días distintos a t+1 y en el peor caso no se ejecutan. Para el protocolo es una falla
  operativa, no financiera.
- Archivo: `.github/workflows/alpha_paper.yml`.

### Altos

**A1. Dividendos, desdoblamientos y cambios de ratio no se modelan.**
- Archivos: `motor.py` (`valuar`, `Estado`), `registro.py`.
- Prueba `test_H_dividendo_de_spy_debe_acreditarse`: una baja ex-dividendo de ARS 30 por CEDEAR reduce SPY_BH de
  992.415 a 989.445 sin acreditar nada.
- Prueba `test_H_cambio_de_ratio_del_cedear_no_debe_destruir_patrimonio`: si BYMA cambia el ratio 2:1, SPY_BH pierde
  el 49,9% de su valor.
- Impacto 1, sesgo absoluto de ~−1,1% por año bruto (~−0,8% neto de una retención del 30%) en carteras con SPY. La señal usa niveles con dividendos, la cartera no.
- Impacto 2, sesgo relativo, porque no todas tienen el mismo peso en SPY: B&H 100%, A 75%, CTE_A 81%, C 87,5%.
- Impacto 3, destrucción falsa de patrimonio si cambia un ratio. Es poco probable, pero si pasa es catastrófico.
- Los dividendos de CEDEAR se cobran en dólares, netos de la retención de EE.UU., según el
  [circuito de cobro](https://www.cronista.com/finanzas-mercados/como-funciona-el-cobro-de-un-dividendo-si-tenes-el-cedear-y-no-la-accion-original-el-circuito-paso-a-paso/).
  La tasa efectiva hay que confirmarla con el custodio.

**A2. La liquidez no devenga interés, y la spec congelada dice que sí.**
- Evidencia: `fase2_spec.py`, docstring: "La liquidez rinde la tasa de T-bills − 1 pp (piso 0)". En `motor.py` el
  efectivo queda fijo.
- Prueba `test_H_liquidez_debe_rendir_lo_que_dice_la_spec`.
- Impacto: hoy es 0, porque ninguna cartera tiene liquidez. Si se activa "peligro", A y C pasan a 50% de liquidez y
  quedan penalizadas unos 1,5 a 2 pp por año frente a lo que se validó. Es una desviación de la regla congelada.
  Afecta solo a las estrategias, nunca a las constantes, así que la comparación deja de ser homogénea.

**A3. "BYMA abierto" no verifica la fecha del volumen.**
- Evidencia: `registro.paso_mercado`, `abierto_byma = any(volume > 0)`. En la corrida del 8-dic a las 03:17, día
  feriado, BYMA open data seguía mostrando el volumen del lunes y el sistema registró `byma_abierto = True`.
- Prueba `test_H_volumen_de_la_rueda_anterior_no_debe_abrir_el_mercado`: en un feriado dentro del horario se
  ejecutan las 9 carteras con el libro de la rueda anterior (27 filas).
- Impacto: ejecuciones con precios viejos en feriados de BYMA si el horario cae dentro de 11:00 a 17:00.

**A4. Un símbolo sin cotización hace fallar la corrida entera.**
- Evidencia: `motor.Punta.medio` devuelve NaN y `0 × NaN = NaN`. Después `int(math.floor(NaN))` lanza `ValueError`
  en `rebalancear`.
- Prueba `test_H_sin_cotizacion_de_spxl_no_debe_anular_carteras_sin_spxl`: no se ejecuta ni se valúa ninguna
  cartera, ni siquiera SPY B&H.
- Impacto: con un CEDEAR poco líquido como SPXL es plausible que algún día falten puntas. Ese día se pierde para
  todo el experimento.

**A5. Faltan los benchmarks de beta equivalente y de volatilidad equivalente.**
- Evidencia: `motor.CARTERAS` solo incluye la exposición constante y SPY B&H. `dashboard.py` no calcula beta, alfa,
  tracking error ni exceso de retorno.
- Impacto: no se puede hacer la comparación de cuatro vías que pidió la auditoría, que sí estaba en fase 2.
- Nota: por construcción, ambas referencias se definen ex post, con la beta o la volatilidad realizada. Hay que
  presentarlas como referencia analítica y no como cartera ejecutada.

### Medios

| Id | Hallazgo | Evidencia | Impacto |
|---|---|---|---|
| M1 | El libro de data912 no trae hora y no se contrasta con otra fuente: un libro viejo o congelado no se detecta | `mercado.csv`, `hora_dato` vacío para data912 | ejecución a precios viejos |
| M2 | Spread extraordinario se ejecuta igual | `test_H_spread_extraordinario_no_debe_ejecutarse`: con 40% de spread compra 50 SPXL | costos irreales; ningún operador compraría |
| M3 | Carrera en el workflow: la corrida hace checkout del commit del disparo; si otra corrida empujó antes, el `pull --rebase` choca (ambas agregan al final del mismo CSV) y la corrida se pierde | `alpha_paper.yml` | pérdida de una corrida (falla cerrada, sin corrupción) |
| M4 | Los insumos JSON se escriben antes que `senales.csv`; si algo falla entre ambos, la señal de ese mes queda bloqueada para siempre (`insumo_existente`) | `registro.paso_senal` | un mes sin señal |
| M5 | El auditor automático no es independiente: reutiliza `calcular_senal`, `estado_desde_ejecuciones` y `valuar` del sistema | `auditar.py` | un error común no se detecta; el oráculo nuevo lo resuelve |
| M6 | Métricas anualizadas con muestras cortas: CAGR desde 90 días, volatilidad desde 20 ruedas y Sharpe desde 60 | `dashboard.py` | anualizaciones inestables |
| M7 | Consistencia temporal del CCL: GGAL BYMA (data912, sin hora) contra GGAL NYSE (Yahoo, con hora); Yahoo .BA tiene demora | `paso_mercado` | ruido de ~0,1-0,3% en la valuación en USD; con NYSE cerrado, CCL viejo |

### Bajos

| Id | Hallazgo |
|---|---|
| B1 | Empate exacto de desempleo: si u(t−1) es igual a su media de 12 meses, decide el redondeo de `pandas.rolling`, que depende de la historia previa. En UNRATE 1948-2026 hubo 2 empates en 934 meses y uno (1981-09) se decide distinto que con aritmética exacta. No se corrige (la spec es el código y los insumos quedan guardados); se recomienda registrarlo como incidente. |
| B2 | Sharpe sin tasa libre (rf = 0 en USD); falta indicarlo o restar la tasa de T-bills. |
| B3 | La rotación incluye la compra inicial. |
| B4 | El shortfall contra el cierre del fin de mes mezcla demora y movimiento de mercado. La primera señal tendrá más de 7 días de deriva; conviene registrar también una referencia del momento de la ejecución. |
| B5 | Solo `fase2_spec.py` está protegido por hash. Los supuestos de `motor.py` quedan identificados por el `git_sha` de cada corrida, pero no se bloquean. |
| B6 | La cadena de hash puede recalcularse entera por quien tenga escritura. El ancla real es el historial de git. Conviene registrar el último hash de cada archivo en `corridas.csv`. |
| B7 | Supuestos documentados que no son conservadores: CCL sin costo de conversión, liquidación T+1 ignorada, y cada cartera usa la punta entera para ella sola (aunque la demanda conjunta queda registrada). |

## 3. Evidencia y archivos

- Código auditado: `motor.py`, `registro.py`, `ledger.py`, `dashboard.py`, `auditar.py`, `alpha_paper.yml`.
- Registros reales: `datos/corridas.csv` (3 corridas), `mercado.csv` (54 filas), `senales.csv` (4), `macro.csv`
  (46), `incidentes.csv` (4), `insumos/senal_2026-11-30.json`.
- Auditoría nueva (no toca código existente):
  - `auditoria_independiente/oraculo.py`: reimplementa desde el texto de la spec y del README, sin pandas ni
    módulos del sistema.
  - `auditoria_independiente/test_auditoria_independiente.py`.

Liquidez real observada de SPXL, en las fotos de cierre:

| Fecha | Bid × cant. | Ask × cant. | Spread | Volumen del día |
|---|---|---|---:|---|
| 4-dic (cierre) | 16.400 × 11 | 16.440 × 3.004 | 0,24% | 26.432 CEDEARs (data912) |
| 7-dic (cierre) | 15.570 × 48 | 15.920 × 50 | 2,2% | 6.893 CEDEARs, ARS 109,6 M ≈ USD 63 mil |

La demanda inicial conjunta de SPXL de las 4 carteras que lo usan es ~47 CEDEARs (A 15, CTE_A 12, CTE_C 8, C 7).
Cada una por separado entra en la punta de cierre del 7-dic. La punta compradora llegó a tener 11 CEDEARs: una
salida por "peligro" de A (15 CEDEARs) podría ser parcial. El spread de cierre del 7-dic (2,2%) es 9 veces el del 4-dic.

## 4. Pruebas realizadas y resultados

22 pruebas en `auditoria_independiente/`: 16 pasan y 6 son hallazgos marcados `xfail` estricto, que hoy fallan
como se espera.

| Prueba | Qué verifica (expectativa calculada a mano o por el oráculo) | Resultado |
|---|---|---|
| ejecución conocida a mano | capital idéntico USD 1.000 en las 9; B compra 99 SPY a 10.010; monto 990.990; comisión 4.954,95; derechos 495,495; IVA 1.144,59345; spread 990; A compra 50 SPXL y 74 SPY; efectivo, valor y exposición exactos | OK |
| enteros y sin negativos | cantidades enteras, sin posiciones ni efectivo negativos | OK |
| oráculo reconstruye todo | 3 ruedas con subas, puntas mínimas y parciales: cantidades, efectivo, valor en ARS y USD, costos; conservación de patrimonio | OK, 0 diferencias |
| shock de precios | SPY −20% y SPXL −60%: el valor cambia exactamente por cantidad × precio | OK |
| shock de CCL | +30%: el valor en ARS de los CEDEARs no cambia; en USD se divide por 1,3; el efectivo en USD queda fijo | OK |
| parcial y pendiente | 3 de 50 con punta de 3; se completa al día siguiente | OK |
| métricas del tablero | retorno acumulado, DD máximo y DD actual iguales al oráculo; CAGR y Sharpe en n/d con muestra corta | OK |
| señal oráculo vs spec | 40 caminos aleatorios, más de 1.000 meses comparados, con pánico y peligro: idénticos salvo empates exactos | OK |
| empates reales | 2 empates en UNRATE 1948-2026, 1 decidido por redondeo | documentado (B1) |
| señal real 30-nov | el oráculo da A 1,5 / B 1,0 / B2 1,0 / C 1,25 desde los insumos congelados | OK |
| sin información futura | alterar el desempleo de noviembre (dato de t), derrumbar diciembre o re-ajustar toda la serie por dividendos no cambia la señal | OK |
| datos desactualizados | sin cierre del fin de mes no hay señal y se registra incidente | OK |
| cerrado / fuera de horario | sin barras de hoy, 10:59 o 17:00: no ejecuta | OK |
| fuentes caídas | sin data912 no ejecuta ni escribe fotos; sin BLS ni diario igual ejecuta la señal ya registrada; el oráculo valida | OK |
| reinicio de corrida | 3 corridas el mismo día: sin duplicados | OK |
| CCL de respaldo | sin GGAL NYSE usa CCL del CEDEAR SPY | OK |
| sin cotización de SPXL | debería operar y valuar SPY B&H | **falla (A4)** |
| spread extraordinario | no debería ejecutar con 40% de spread | **falla (M2)** |
| volumen de la rueda anterior | feriado: no debería ejecutar | **falla (A3)** |
| dividendo de SPY | debería acreditarse | **falla (A1)** |
| cambio de ratio | no debería destruir patrimonio | **falla (A1)** |
| interés de la liquidez | debería devengar T-bills − 1 pp | **falla (A2)** |

Sobre los registros reales, el oráculo verificó las 5 cadenas de hash, la reconstrucción y la señal del 30-nov.
Todo OK; todavía no hay ejecuciones.

Homogeneidad de benchmarks:

| Aspecto | Estado |
|---|---|
| Moneda | igual para las 9 (CEDEAR en pesos, medido en USD al CCL de GGAL) |
| Fecha de inicio | igual para las 9 (las 9 arrancan en la misma corrida) |
| Costos | iguales para las 9 |
| Dividendos | **no homogéneo** (A1) |
| Liquidez | **no homogénea** (A2) |
| Beta y volatilidad equivalentes | **faltan** (A5) |

## 5. Riesgos financieros residuales (con correcciones aplicadas)

- Profundidad: solo se ve la mejor punta. Una orden mayor que la punta se difiere en lugar de pagar el costo de
  caminar el libro, lo que subestima el costo y agrega demora.
- SPXL en BYMA tiene días con spread de cierre de 2% y puntas de una decena de CEDEARs. Para el capital de Diego es
  operable, pero el costo observado puede superar al modelado (1,27% por lado).
- Fuentes no oficiales (data912, Yahoo): pueden caer o cambiar de formato sin aviso.
- 24 meses no alcanzan para una conclusión estadística (bandas ex ante del protocolo).

## 6. Correcciones recomendadas (no implementadas; cada una por separado y hacia adelante)

| Id | Corrección | Cambia reglas | Urgencia |
|---|---|---|---|
| C1 | Horarios cada 20 minutos de 14:10 a 19:50 UTC (11:10 a 16:50 ART). Solo la primera corrida en rueda de cada día ejecuta (ya es idempotente); las demás solo registran mercado. Opcional: un disparador externo. | no | antes de la próxima rueda |
| A1 | Archivo `eventos.csv` de dividendos, desdoblamientos y cambios de ratio (Yahoo `dividends`/`splits`, más guardia de prima > 10% contra el valor teórico). Acreditar el dividendo neto de retención en USD el día de pago y ajustar cantidades en cambios de ratio. | no (corrige la valuación) | antes del 18-dic |
| A2 | Devengar diariamente T-bills − 1 pp (`^IRX`, registrado en `macro.csv`) sobre la liquidez en USD, como dice la spec. | no (alinea con la spec) | antes de un "peligro" |
| A3 | "Abierto" solo si hay barras de Yahoo .BA **de hoy** o BYMA open data con volumen y puntas, contrastado con un calendario de feriados de BYMA versionado. | no | antes del próximo feriado |
| A4 | Valuar con el último precio válido registrado si falta la cotización (con incidente); `0 × precio faltante = 0`; no operar el símbolo sin puntas, pero sí los demás. | no | alta |
| A5 | Referencias analíticas de beta equivalente y volatilidad equivalente (ex post, desde los retornos diarios de SPY_BH y la liquidez, con los mismos costos modelados), más beta, alfa, exceso de retorno y tracking error en el tablero, marcados como ex post. | no | antes de la revisión de 30 días |
| M1 | Contrastar el libro de data912 con BYMA open data (puntas en rueda); si difieren más de 1%, no ejecutar. | no | media |
| M2 | No ejecutar si el spread supera 3% o la prima contra el valor teórico supera 3%; queda pendiente con incidente. | sí (supuesto de ejecución nuevo, requiere aprobación) | media |
| M3 | `git fetch && git reset --hard origin/<rama>` antes de correr. | no | con C1 |
| M4 | Escribir los insumos después de registrar la señal, o aceptar un insumo existente idéntico. | no | media |
| M5 | Sumar el oráculo independiente al workflow, al lado de `auditar.py`. | no | media |
| M6 | Anualizar recién con 252 ruedas; antes, solo retornos del período. | no (presentación) | media |
| M7 | Registrar la hora de cada precio; si NYSE está cerrado, marcar el CCL como viejo. | no | baja |
| B1-B7 | Incidente por empate de desempleo; Sharpe con T-bills; rotación sin compra inicial; shortfall también contra el medio de la ejecución; hash de `motor.py`; últimos hashes en `corridas`; documentar B7. | no | baja |

Todo cambio se registra como incidente `correccion_operativa` con el commit y no reescribe filas existentes.

**Corrección documental:** el 7-dic hubo rueda. La fecha base del protocolo pasa a ser la primera rueda con
ejecución efectiva, sea cual sea.

## 7. Dictamen

**NO APROBADO** como sistema de evaluación prospectiva en su estado actual.
- La contabilidad, la reconstrucción y la ausencia de información futura **sí cumplen** el criterio pedido: cada
  peso, CEDEAR, costo y movimiento de efectivo se reconstruye exactamente desde los datos originales.
- Lo que falla es la fidelidad y la operación, por tres motivos:
  1. no garantiza correr en rueda (C1);
  2. ignora dividendos y el rendimiento de la liquidez que la spec establece (A1, A2), lo que sesga de forma
     desigual a las carteras;
  3. puede ejecutar con precios viejos o perder días enteros (A3, A4).

**Condición para APROBADO CON OBSERVACIONES:** implementar C1, A1 a A5 y M3, con pruebas (las 6 pruebas `xfail`
deben pasar), y repetir esta auditoría sobre la primera rueda ejecutada.

**Primera ejecución:** si ocurre antes de las correcciones, su contabilidad igual será auditable y válida como
registro, porque los dividendos recién impactan desde el 18-dic y la liquidez está en 0. Lo que no está garantizado
es que ocurra.

## 8. Correcciones aplicadas (2026-12-08, aprobadas por Diego)

Todas hacia adelante: no se reescribió ninguna fila. El cambio queda registrado como incidente
`correccion_operativa` en la primera corrida con el código nuevo. Estrategias, parámetros y protocolo sin cambios
(`SPEC_SHA256` intacto).

| Id | Qué se hizo | Diferencia con lo recomendado | Prueba |
|---|---|---|---|
| C1 | Horarios cada 10 minutos de 15:00 a 16:50 ART (12 por día). Solo la primera corrida en rueda ejecuta; las demás registran mercado. | Se mantiene la franja del cierre del diseño original (15:47) en lugar de 11:10-16:50: una demora de hasta ~2 h todavía cae en rueda. | workflow desplegado; `test_reinicio_de_corrida_no_duplica` (idempotencia) |
| M3 | El workflow hace `git fetch` + `reset --hard` de la rama antes de correr. | — | desplegado |
| A1 | `eventos.py` + `eventos.csv` (dividendos y desdoblamientos de Yahoo; cambios de ratio cargados a mano en `eventos_cedear.csv`). Dividendo neto de 30% de retención acreditado en USD sobre los CEDEARs al cierre previo a la fecha ex; ajuste de cantidades en cambios de ratio. Guardia: prima > ±15% contra el valor teórico bloquea ejecución y valuación. | Se acredita en la fecha ex (convención de retorno total, sin desfase contra la caída del precio) y no en la de pago. Umbral 15% en lugar de 10%: la prima normal es ±1-3% y un cambio de ratio produce ≥ 50%. | `test_A1_dividendo_*`, `test_A1_cambio_de_ratio_*` |
| A2 | Interés diario de la liquidez en USD: max(^IRX − 1 pp, 0) × días / 365, con la última tasa publicada; ^IRX se registra en `macro.csv`. Va antes de los cobros del día. | — | `test_A2_liquidez_*`; el oráculo recalcula cada fila |
| A3 | BYMA cuenta como abierto solo con barras de Yahoo .BA fechadas hoy. Sin Yahoo, no se ejecuta (incidente `apertura_no_verificable`). | Sin calendario de feriados versionado: la fecha de la barra ya distingue feriado de rueda. | `test_A3_volumen_*` |
| A4 | Sin cotización: se valúa con el último medio registrado (incidente `precio_de_respaldo`), `0 × precio faltante = 0`, el símbolo sin puntas queda pendiente y el resto opera. | — | `test_A4_sin_cotizacion_*` (también reconstruido por el oráculo, que busca el último medio válido de corridas anteriores) |
| A5 | Tablero: beta y tracking error contra SPY B&H (≥ 60 ruedas), alfa anual (≥ 252), diferencia contra β-equivalente y vol-equivalente, ambas rotuladas ex post. | Las referencias se calculan sin costos (son analíticas); la comparación con costos ya la da la exposición constante operada. | `test_A5_*` |

Pendientes no aprobados: **M2** (no ejecutar con spread > 3%) sigue como prueba `xfail` porque cambia un supuesto
de ejecución y necesita aprobación aparte. M1, M4-M7 y B1-B7 siguen como recomendaciones.

Pruebas: `alpha/paper/tests` y `alpha/paper/auditoria_independiente` pasan completas (27 pasan, 1 omitida por
red, 1 `xfail` = M2). El oráculo reconstruye sin errores los registros reales actuales y los de las pruebas con
dividendos, interés, cambio de ratio y precio de respaldo.

## 9. Re-auditoría sobre la primera rueda ejecutada (2026-12-16)

**Dictamen: APROBADO CON OBSERVACIONES.**

- La primera ejecución fue el 16-dic, a las 15:16. Entre el 7 y el 15 se perdieron 6 ruedas porque el cron de
  GitHub corrió una vez por día y de madrugada, aun con los 12 horarios de C1. C1 quedó resuelto con un disparador
  externo, que Diego aprobó el 16-dic: una tarea programada de Claude lanza `workflow_dispatch` a las 15:15 y 16:15.
  El cron queda de respaldo.
- El oráculo reconstruye las 27 ejecuciones y las 9 fotos sin diferencias. Ninguna compra quedó limitada por la
  punta. El costo observado es de 0,69% en SPY y 0,78% en SPXL, contra 0,82% y 1,27% modelados.
- No se usó información futura: el libro y el CCL son de la misma consulta (15:16:13) y la señal es del 30-nov.
- La apertura se detectó con barras de Yahoo .BA fechadas hoy (A3). La distribución de SPXL del 10-dic quedó
  registrada y no se acreditó, porque nadie tenía SPXL (A1). ^IRX se registra a diario (A2).

Observaciones abiertas, todas para corregir hacia adelante:
- **O1.** La detección de huecos acepta como cubierto un día con corridas solo de madrugada. Propuesta: exigir una
  corrida en rueda. Es la corrección más útil ahora.
- **O2 / M1.** data912 dio puntas entre 0,15% y 0,37% más bajas que BYMA open data en la misma consulta. El efecto
  es chico y parejo entre carteras.
- **O3.** La operación depende de la tarea programada.
- M2, M4-M7 y B1-B7 siguen como estaban en la sección 6.

Detalle en AUDITORIA_INICIAL.md, parte 2.
