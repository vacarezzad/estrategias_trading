# Protocolo de evaluación prospectiva (fase 3)

Fijado el 2026-12-05, antes de la primera ejecución virtual. Este documento no se modifica durante la evaluación;
cualquier aclaración se agrega al final con fecha, sin borrar lo anterior.

## 1. Qué queda congelado 24 meses

- Reglas de señal y exposición: `alpha/fase2_spec.py` (sha256 en `SPEC_SHA256`; la corrida se bloquea si cambia).
- Regla de implementación (SPY + SPXL, w3 = (e−1)/2), ratios de CEDEAR, rebalanceo mensual, ejecución en la primera
  rueda posterior al fin de mes.
- Exposiciones constantes equivalentes: A 1,379x, B 1,120x, B2 1,104x, C 1,263x. No se recalibran.
- Supuestos de ejecución y costos de `motor.py` (puntas reales, límite de la mejor punta, comisión 0,5% + derechos
  0,05% + IVA), capital inicial ARS 1.000.000 por cartera.
- Definición de métricas del tablero y bandas ex ante de `bandas_ex_ante.csv`.

**Cambios permitidos:** solo correcciones operativas (una fuente que deja de responder, un error de registro). Se
documentan como incidente y en el mensaje del commit, se aplican hacia adelante y nunca reescriben filas existentes.
Un cambio en las reglas, parámetros o supuestos de ejecución es una estrategia nueva y su evaluación empieza de cero.

## 2. Calendario de revisiones

La fecha base es la primera rueda con ejecución efectiva: **2026-12-16** (estaba prevista el 2026-12-09; se perdieron
las ruedas del 7, 9, 10, 11, 14 y 15 por demoras de GitHub, ver AUDITORIA_INICIAL.md parte 2). Corrección del
2026-12-08: el 7 de diciembre BYMA operó, pero GitHub corrió los horarios de ese día 11,5 horas tarde y la rueda se
perdió (incidente `corrida_faltante`); el 8 fue feriado. Las fechas de la tabla se corren si la base cambia.

| Revisión | Fecha aproximada | Foco |
|---|---|---|
| 30 días | 2027-01-15 | A: ¿corre todos los días, registra bien, ejecuta las señales? Primer rebalanceo mensual completo (señal 2026-12-31) |
| 90 días | 2027-03-16 | A: estabilidad de fuentes, costos observados vs modelados, liquidez de SPXL |
| 6 meses | 2027-06-16 | A + primer vistazo a B, sin conclusiones |
| 12 meses | 2027-12-16 | A + B con bandas ex ante a 12 meses (informativo) |
| 24 meses | 2028-12-18 | Evaluación final A + B (sección 4) |

**Las revisiones no autorizan cambios de estrategia.** Solo pueden decidir correcciones operativas o, si la calidad
operativa falla, suspender la evaluación y declararla no concluyente.

## 3. A) Calidad operativa (se evalúa en cada revisión)

| Indicador | Fuente | Umbral de alerta |
|---|---|---|
| Días hábiles con corrida | `corridas.csv`, incidentes `corrida_faltante` | < 95% |
| Auditoría automática | `salida/auditoria.md` | cualquier control en FALLA |
| Señales registradas a tiempo | `senales.hora_registro` vs fin de mes | después del 3er día hábil |
| Ejecución dentro de 3 ruedas de la señal | `ejecuciones.csv` | alguna fuera de plazo sin incidente que lo explique |
| Ejecuciones incompletas por liquidez | `ejecuciones.motivo_pendiente` | > 20% de los rebalanceos con SPXL |
| Costos observados / modelados | tablero | > 1,5 (el modelo de fases 1.5/2 subestimaba) |
| Prima del CEDEAR vs teórico | `mercado.prima_vs_teorico` | desvío medio > 1% |
| Fuentes caídas | incidentes `fuente_caida` | una fuente crítica (data912, BLS, Yahoo diario) > 5 días |

Si a los 24 meses la calidad operativa falla, el resultado financiero no se interpreta.

## 4. B) Desempeño financiero

Comparaciones, en USD al CCL y también en pesos, netas de todos los costos:

1. cada estrategia contra **su exposición constante equivalente** (la pregunta central: ¿el timing agrega valor
   frente a apalancarse fijo?);
2. cada estrategia contra **SPY comprar y mantener**.

**Qué se puede concluir con 24 meses.** Casi nada en términos estadísticos. En la historia simulada (fase 2, mismas
reglas, costos base) la diferencia de retorno acumulado a 24 meses contra la exposición constante tuvo esta
dispersión (puntos porcentuales acumulados, ventanas con inicio mensual):

| Período histórico | Estrategia | p5 | p10 | Mediana | p90 | p95 | % ventanas > 0 |
|---|---|---:|---:|---:|---:|---:|---:|
| 1955-2026 | A | -11,1 | -8,9 | +1,0 | +14,8 | +24,2 | 62% |
| 1955-2026 | B | -7,3 | -5,2 | +0,3 | +11,2 | +13,9 | 52% |
| 1955-2026 | B2 | -5,2 | -4,0 | +0,4 | +11,1 | +13,4 | 53% |
| 1955-2026 | C | -8,4 | -5,5 | +0,0 | +15,9 | +22,7 | 50% |
| 2008-2026 | A | -21,7 | -16,8 | +0,3 | +5,3 | +6,8 | 52% |
| 2008-2026 | B | -4,7 | -4,0 | +1,4 | +16,1 | +30,6 | 52% |
| 2008-2026 | B2 | -4,2 | -3,5 | +0,0 | +14,6 | +22,0 | 50% |
| 2008-2026 | C | -17,8 | -7,1 | -0,2 | +14,4 | +15,6 | 38% |

(Tabla completa, también contra SPY y para 1993-2026, en `bandas_ex_ante.csv`.)

La mediana está cerca de cero y la mitad de las ventanas históricas de 24 meses fueron negativas: la ventaja de
estas reglas, si existe, aparece en pocos episodios (caídas fuertes con empleo sano, o mercados bajistas con
desempleo en alza). Un resultado positivo o negativo en 24 meses tranquilos no confirma ni refuta la hipótesis.

**Reglas de lectura fijadas ex ante (para cada estrategia contra su constante, período 1955-2026):**

- Debajo del p5 histórico: **evidencia en contra** (la estrategia rindió peor de lo que su propia historia hacía
  esperable, o la implementación real cuesta más que lo modelado). Se revisa primero la calidad operativa.
- Entre p5 y p95: **compatible con la historia; no concluyente.** Es el resultado esperable.
- Encima del p95: **compatible con ventaja, no prueba**; probablemente refleja un episodio de los que la regla busca.
- Además se informa si hubo algún episodio de los que las reglas buscan (peligro o pánico activos). Si no hubo
  ninguno, las estrategias B y B2 fueron iguales a SPY casi todo el período y la comparación no tiene contenido.

**No se declara éxito estadístico** con este período. La evidencia prospectiva se acumula con la de fase 2; la
decisión de operar dinero real no se toma con este protocolo.

## 5. Qué se publica en cada revisión

Un informe breve (`REVISION_<n>.md`) con: A) tabla de calidad operativa con sus umbrales; B) tablero del día,
diferencias contra SPY y contra la constante, posición dentro de las bandas ex ante (a 24 meses o la escala que
corresponda), costos observados vs modelados; y la lista de incidentes. Sin recomendaciones de cambio de reglas.
