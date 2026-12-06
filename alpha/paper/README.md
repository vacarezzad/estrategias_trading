# Proyecto Alpha — Fase 3: paper trading prospectivo y auditoría operativa

Simulación **prospectiva** durante 24 meses de las cuatro estrategias congeladas en fase 2. **No opera dinero real,
no conecta cuentas de inversión, no envía órdenes y no usa Supabase.** Todo lo que registra es lo que el mercado
mostraba en el momento de cada corrida; nada se recalcula hacia atrás.

| | |
|---|---|
| Especificación | `alpha/fase2_spec.py`, sha256 `a0f199b47164e3b772b3e3738cc7c8ab01257199ca6ce4f647b1174aa1cc29c0` (en `SPEC_SHA256`) |
| Período | señales de fin de mes desde 2026-11-30 hasta 2028-11-30 (25 señales, 24 meses de tenencia) |
| Automatización | `.github/workflows/alpha_paper.yml` en la rama por defecto, días hábiles 15:47 y 16:17 (hora argentina) |
| Registros | `alpha/paper/datos/*.csv` (solo agregado, encadenados con hash) + `datos/insumos/senal_*.json` |
| Derivados | `alpha/paper/salida/` (tablero, métricas, auditoría; se regeneran en cada corrida) |
| Protocolo | [`PROTOCOLO.md`](PROTOCOLO.md) |
| Auditoría inicial | [`AUDITORIA_INICIAL.md`](AUDITORIA_INICIAL.md) |
| Bandas ex ante 24 meses | `bandas_ex_ante.csv` (de `bandas_ex_ante.py`, calculadas antes de la primera ejecución) |

## 1. Qué hace cada corrida

`registro.py` (una vez por corrida, en este orden):

1. **Control de la especificación.** Calcula el sha256 de `fase2_spec.py` y lo compara con `SPEC_SHA256`. Si
   difiere, registra un incidente crítico, no calcula señales ni ejecuta, y el job falla (GitHub avisa por mail).
2. **Huecos.** Registra un incidente por cada día hábil sin corrida desde la última.
3. **Mercado.** Consulta y guarda en `mercado.csv`, con la hora de consulta:
   - data912 (BYMA, liquidación 24 hs): mejor compra y venta, cantidades en cada punta, último, volumen y número de
     operaciones de los CEDEARs SPY, SPXL, SPYD y SPXLD, y de GGAL;
   - BYMA open data: puntas, cantidades, volumen, monto y órdenes de SPY y SPXL (contado inmediato y 24 hs);
   - Yahoo Finance 1 minuto: último precio y hora del dato de SPY, SPXL y GGAL (NYSE) y SPY.BA, SPXL.BA, GGAL.BA;
   - Yahoo Finance cotización: bid/ask y tamaños en NYSE cuando Yahoo los informa;
   - CCL implícito de GGAL (GGAL BYMA × 10 / GGAL NYSE) y del CEDEAR SPY (SPY BYMA × 60 / SPY NYSE);
   - valor teórico de cada CEDEAR (precio NYSE / ratio × CCL GGAL) y su prima o descuento.
4. **Macro.** Descarga el desempleo de BLS (LNS14000000) y agrega a `macro.csv` solo las observaciones nuevas o
   revisadas, con la hora en que el sistema las vio por primera vez (`carga_inicial` en la primera corrida, después
   `nueva_publicacion` o `revision`). Esa hora es una cota superior de la publicación real.
5. **Señal.** Si cerró un mes nuevo y la fuente diaria ya tiene su último cierre, aplica `fase2_spec.signals` y
   `fase2_spec.exposures` con los datos disponibles en ese momento: nivel mensual de SPY ajustado (Yahoo, toda la
   historia desde 1993 para el máximo histórico) y desempleo del mes t−1 tal como estaba publicado. Congela los
   insumos completos en `datos/insumos/senal_AAAA-MM-DD.json` (archivo de una sola escritura) y escribe 4 filas en
   `senales.csv` (indicadores, señales, exposición objetivo, pesos SPY/SPXL/liquidez, precios de referencia, hash de
   la spec, commit del código y hash de los insumos).
6. **Ejecución virtual** (solo si BYMA está en rueda: día hábil, 11:00-17:00, y alguna fuente confirma operaciones
   del día). Para cada una de las 9 carteras con objetivo pendiente, `motor.rebalancear` lleva la cartera hacia los
   pesos objetivo con el libro registrado en el paso 3 (ver sección 3). Cada intento queda en `ejecuciones.csv`.
7. **Carteras.** Una foto por cartera y día de rueda en `carteras.csv`: cantidades, efectivo, precios, valor en
   pesos y en USD, pesos efectivos, exposición efectiva, costos y monto operado acumulados, orden pendiente.
8. **Incidentes y cierre.** `incidentes.csv` y una fila en `corridas.csv` (run id, commit, hash de la spec, rueda,
   CCL, fuentes que respondieron, filas escritas por archivo, estado `ok` / `parcial` / `error`).

Después el workflow corre `dashboard.py` y `auditar.py`, y guarda todo con un commit. Si la corrida tuvo un error o
un incidente crítico, o si la auditoría falla, el job termina en rojo después de guardar los registros.

## 2. Carteras virtuales

Las nueve arrancan con **ARS 1.000.000** convertidos a USD al CCL de GGAL de la primera rueda con ejecución.

| Id | Cartera | Exposición objetivo | Rebalanceo |
|---|---|---|---|
| A | GT-L 1,5x/0,5x | señal mensual | mensual |
| B | Pánico 1x/1,5x | señal mensual | mensual |
| B2 | Pánico con salida por peligro | señal mensual | mensual |
| C | Combinado (exploratoria) | señal mensual | mensual |
| SPY_BH | SPY comprar y mantener | 1,0x | nunca (solo compra inicial) |
| CTE_A / CTE_B / CTE_B2 / CTE_C | Exposición constante equivalente | 1,379x / 1,120x / 1,104x / 1,263x (fijadas ex ante en fase 1.5/2) | mensual, con las estrategias |

Implementación congelada: exposición e ≤ 1 → e en SPY y el resto líquido; e > 1 → (1−w3) en SPY y w3 = (e−1)/2 en
SPXL. Todas usan los mismos supuestos de costos, financiación y liquidez.

## 3. Supuestos de ejecución y costos

- **Instrumentos:** CEDEAR SPY (60:1) y CEDEAR SPXL (25:1) en pesos. Ratios verificados empíricamente en fase 2.
- **Precio:** compra a la mejor punta vendedora (ask), venta a la mejor compradora (bid) del libro registrado en la
  misma corrida. Nunca al cierre ideal.
- **Liquidez:** se ejecuta como máximo la cantidad publicada en esa punta. El resto queda **pendiente**, se registra
  un incidente `ejecucion_incompleta` y se reintenta en la próxima rueda (una vez por día y cartera). Si el libro
  está vacío o cruzado, no se opera ese símbolo. Si llega una señal nueva, reemplaza al objetivo pendiente.
- **Cantidades enteras.** Con ARS 1 M, un CEDEAR SPXL es ~1,6% del capital (~5% de exposición): el redondeo deja
  la exposición efectiva hasta ±0,05x del objetivo. Se compra primero SPXL para que el residuo caiga sobre SPY.
- **Costos explícitos:** comisión 0,5% + derechos de mercado 0,05%, ambos + IVA 21% (escenario base de
  `alpha/costs.py`, tarifario IOL). Impuestos de transacción: 0 (no hay sellos en operaciones de CEDEAR en BYMA).
- **Costos implícitos:** spread pagado = |precio ejecutado − punto medio| × cantidad. Deslizamiento dentro de la
  mejor punta = 0; como no se camina el libro, el exceso no se ejecuta (queda pendiente) en vez de suponer precio.
- **Costo modelado vs observado:** cada ejecución registra también `costs.per_side(tipo) × monto` (el supuesto de las
  fases 1.5 y 2: 0,82% por lado en SPY, 1,27% en SPXL) para comparar el modelo con lo observado.
- **Shortfall:** diferencia entre el precio ejecutado y el cierre del CEDEAR del día de la señal (`ref_*_ars`).
- **Liquidez (efectivo):** se mantiene en USD y se convierte al CCL de GGAL de la corrida, sin costo de conversión y
  sin interés. El backtest suponía T-bills − 1 pp; la diferencia afecta solo cuando la exposición es < 1 (A y C en
  peligro) y se informa en las revisiones.
- **Financiación del 3x:** está dentro del precio real de SPXL; no se agrega nada.
- **Independencia:** cada cartera se evalúa como si operara sola. Cuando la demanda conjunta supera la punta se
  registra un incidente informativo.

## 4. Inmutabilidad y reproducibilidad

- Cada CSV de `datos/` tiene dos columnas finales `hash_prev` y `hash` = sha256(hash_prev + JSON canónico de la fila).
  Cambiar, borrar o reordenar una fila rompe la cadena desde ese punto; `ledger.verify` lo detecta.
- Los insumos de cada señal se congelan en un JSON de una sola escritura con su sha256 en `senales.csv`, porque
  Yahoo reescribe hacia atrás el ajuste por dividendos.
- Claves idempotentes: una señal por fin de mes y estrategia; un intento de ejecución por cartera y día; una foto por
  cartera y día; un run id por corrida. La segunda corrida del día solo agrega una foto de mercado.
- `auditar.py` reconstruye todo desde los registros: cadenas de hash, spec, re-derivación de cada señal desde sus
  insumos, cada ejecución contra la punta registrada en `mercado.csv` (precio, cantidad, rueda, momento posterior a la
  señal, costos recalculados) y cada foto de cartera contra el estado reconstruido desde las ejecuciones.
- Para reconstruir cualquier resultado: `git checkout <commit>` y `python alpha/paper/auditar.py`. El commit del
  código que generó cada señal está en `senales.git_sha` y en `corridas.git_sha`.

## 5. Tablero

`salida/dashboard.md` (se ve en GitHub) y `salida/dashboard.html` (autocontenido) con, por cartera: capital inicial y
actual, retorno acumulado en USD y en pesos, CAGR, drawdown actual y máximo, volatilidad anual, Sharpe, diferencia
contra SPY y contra la exposición constante equivalente, costos observados y modelados, rotación, exposición media y
máxima, señales, cambios de exposición, rebalanceos, incidentes de liquidez y ejecuciones incompletas; gráficos de
capital, drawdown y exposición; señales, último libro, incidentes y corridas. El CAGR aparece desde 90 días, la
volatilidad desde 20 ruedas y el Sharpe desde 60, para no extrapolar pocas semanas.

## 6. Limitaciones conocidas

- Profundidad: las fuentes gratuitas solo dan la mejor punta. No se puede medir el impacto de órdenes mayores.
- data912 y Yahoo son fuentes no oficiales; Yahoo tiene demora. Cada fuente se registra por separado y su caída
  queda como incidente.
- La hora de "publicación" macro es la primera vez que el sistema vio el dato, no la hora oficial de BLS.
- GitHub puede demorar o saltear corridas programadas; por eso hay dos horarios y detección de huecos.
- El 7 de diciembre de 2026 es día no laborable y el 8 feriado nacional en Argentina; la primera señal (fin de noviembre)
  se registró el 5 de diciembre, y su ejecución ocurre en la primera rueda disponible (incidente `inicio_tardio`).
- El impuesto a las ganancias no se modela.
- Los archivos `alpha/paper/libro.csv` y `alpha/paper/senales.csv` de la rama del PR son el piloto de fase 2 y no
  forman parte del registro de fase 3.

## 7. Uso manual

- Prueba sin guardar nada: Actions → workflow → Run workflow con `prueba` = true (registros en carpeta temporal).
- Corrida real fuera de horario: Run workflow con `prueba` = false (registra mercado; ejecuta solo si hay rueda).
- Tests: `python -m pytest alpha/paper/tests`.
