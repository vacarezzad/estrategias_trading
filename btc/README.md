# Modelo ML para BTC (diario y 4h)

`python run_btc.py 1d 4h` genera `results_btc/`: AUC por target y modelo (`*_auc.csv`), predicciones OOS
(`*_preds.csv`), la grilla completa de backtests (`*_grid.csv`) y los trades y la curva de la configuración elegida.
Los datos se bajan con el workflow `Datos BTC` (`scripts/download_btc.py`): Bitstamp 1d/4h desde 2011, VIX,
tasas 3m y 10a, DXY (Yahoo) y funding del perpetuo de Deribit desde 2019.

## Protocolo
- Walk-forward expansivo con purga del horizonte del target; reentreno cada 6 meses (1d) o 12 meses (4h, LSTM).
- Validación 2018-2021 para elegir. Test 2022-2026 intocado.
- Entrada a la apertura siguiente; SL/TP intrabarra (si se tocan ambos, cuenta el SL); gaps; 0,10% por lado;
  funding real (largos pagan, cortos cobran); liquidación si la pérdida llega al margen.
- Grilla de reglas: SL 1,5/2,5 ATR; salida TP 2R, TP 3R o trailing 3 ATR con break-even; 1x/2x/3x;
  con y sin cortos; umbral 0/5/10 pp sobre la tasa base; salida o no cuando la señal se apaga (216 combinaciones).
- `tests/test_btc_no_leakage.py`: las features truncadas a t coinciden con las calculadas con toda la historia.

## Resultado (2026-11-30)
BTC buy & hold: validación 36% anual (DD -81%), test 4% anual (DD -67%, Sharpe 0,33).

| | Test 2022-26 CAGR | Max DD | Sharpe |
|---|---|---|---|
| Config elegida en validación (diario, ExtraTrees, triple barrera 1,5/3 ATR 10d, SL 2,5 ATR, TP 3R, long+short, 1x) | 22% | -38% | 0,80 |
| Misma, 2x | 36% | -67% | 0,81 |
| Mediana de las 25 mejores en validación, diario 1x | 7-11% | -40% | 0,4-0,47 |
| Ídem 2x / 3x | 5-7% / -3 a -5% | -70% / -85% | 0,4 |
| Mediana de las 25 mejores en validación, 4h 1x | 3-6% | -70% | 0,3 |
| Ídem 4h 2x / 3x | -10% / -35% | -94% / -99% | 0,27 |

Config elegida (2018-2026 completo, 1x): 44% anual, DD -44%, 6 trades/año, win rate 49%, payoff 2,65,
profit factor 2,5, 25% cortos. Solo ~30 trades en test: muestra chica.

Lecturas
- Targets: `dir_1` (próxima vela) es ruido (AUC 0,50-0,54). Los que funcionan son triple barrera y retorno a 14-30 días.
  Parte del AUC de triple barrera es predecir volatilidad (si se toca alguna barrera), no dirección.
- Modelos: árboles (ET/RF/LGBM) y su ensamble rinden parecido; la LSTM no le gana a los árboles en diario.
- Features: momentum/osciladores, ciclo (fase del halving, Pi-cycle, DD desde ATH) y macro (tasas, VIX) pesan; volumen
  y VWAP aportan ~3-4% de la importancia. La fase del halving es de las más importantes pero hay solo 3 ciclos: riesgo
  de sobreajuste.
- 4h es peor que diario: más trades, más costos y lo elegido en validación se cae en test.
- El apalancamiento sube el retorno de la mejor config, pero en la mediana de configs razonables destruye capital.

## Refinamiento (run_btc_refine.py, 2026-11-30)
Test 2022-26 ya se había mirado una vez: tomar estos números con esa salvedad.
- Semillas: la config elegida (ET, tb 1,5/3 10d, SL 2,5 ATR, TP 3R, L/S, 1x) da 17-22% en test con 5 semillas. No es suerte
  de la semilla, pero la mediana de la grilla con ET es ~6%: depende mucho de la regla elegida.
- Halving: sin las features de fase del halving, la misma config baja a 10% en test; sin todo el bloque ciclo, a 5%.
  El edge depende en buena parte del ciclo de 4 años (solo 3 ciclos en la muestra).
- Consenso (promedio de edges de 3 targets triple barrera × ET/RF/LGBM): mediana de grilla en test 14% (vs 6%), Sharpe 0,55;
  top-25 de validación: 14%, Sharpe 0,67, DD -31%. Más robusto que un único modelo.
- Tamaño: por riesgo (pérdida en SL = 2-4% del capital) baja el DD a -12/-25% con Sharpe 0,69 pero CAGR 5-10%.
  Vol-target 60% anual con tope 2x: mediana test 21%, DD -45%. Apalancamiento fijo 2x no mejora el Sharpe y duplica el DD.
- Filtro de régimen MA200: no ayuda.
- Candidato: consenso + vol-target 60% tope 2x, solo largos, umbral 5 pp, SL 2,5 ATR, TP 3R
  (elegido en validación: 59-72% anual, DD -33%) -> test 20-24% anual, DD -36/-47%, Sharpe 0,65-0,82, win rate 38-48%.

## v2: más muestras, datos on-chain, meta-labeling y validación dura (2026-11-30)
Scripts: `run_btc_v2.py` (pooled + datos extra), `run_btc_meta.py` (meta-labeling, PBO, DSR, CPCV), `btc/validation.py`.
Datos extra (workflow): ETH/LTC/XRP Bitstamp, SOL Yahoo; Coin Metrics community (MVRV, direcciones activas, hash rate);
blockchain.com (hash rate, ingresos de mineros -> Puell); DefiLlama stablecoins; Fear & Greed; funding ETH; DVOL (sin usar, desde 2021).

**Pooled y datos extra empeoran** (consenso, BTC, mediana de grilla en test con vol-target 60% tope 2x):
E1 solo BTC base 31% (Sharpe 0,83) · E2 BTC + on-chain/sentimiento 20% · E3 pooled 5 cripto 20% · E4 pooled + extra 10%.
Lo mismo en validación. Las alts tienen otra dinámica (y SOL/LTC/XRP derrumbes propios); el on-chain gratuito agrega ruido.

**Meta-labeling**: AUC 0,60-0,61 sobre si la operación termina bien, pero en validación (2018-21, alcista) filtrar o
dimensionar por p recorta el CAGR de 50% a 10-20%. En test sube el win rate de 39% a 48% y baja el DD de -47% a -35%
con CAGR parecido. Según el protocolo no se elige; queda como "modo defensivo" opcional.

**Validación dura** (E1, candidato: SL 2,5 ATR, TP 3R, solo largos, umbral 5 pp, vol-target 60% tope 2x):
- CPCV 6 grupos / 2 de test, 5 caminos 2013-2026: CAGR 33-48% (B&H 57%), Sharpe 0,98-1,12 (B&H 0,99),
  DD -45% a -58% (B&H -85%). Último tramo (jun-2024 a nov-2026): 5% vs B&H -4%.
- PBO de la grilla de reglas x tamaños: 0,61 -> elegir la "mejor" regla está sobreajustado; usar reglas por defecto.
- DSR del candidato en test: PSR vs 0 = 0,96; deflactado 0,81 (10 pruebas), 0,62 (100), 0,46 (1.000), 0,26 (40.000).
  Con la cantidad real de pruebas hechas, no es estadísticamente concluyente.
Conclusión: retorno ajustado por riesgo similar a buy & hold con ~30-40 pp menos de drawdown. No es una máquina de
retorno alto; su valor es la protección en bajadas. Siguiente paso honesto: paper trading.

## Velas de 1 hora (run_btc_1h.py, 2026-11-30)
Targets intradiarios (próxima vela, 4/12/24 h, triple barrera 6-24 h), LightGBM y logit, stops en ATR horario, máx. 48 h.
- El modelo predice algo más que en diario/4h en términos de AUC (LGBM 0,55-0,61), pero opera 200-1.200 veces por año.
- Taker 0,10% por lado: 0% de las 6.000 configuraciones gana en test; mediana -64%/año a 1x, -97% a 3x.
- Maker 0,03% (optimista): 9% de las configs gana en test; las 25 mejores en validación dan -9%/año en test (DD -76%).
- Conclusión: operar seguido en BTC con este tipo de señal no es viable; el costo por operación supera el edge.

## v3: derivados, ensamble de reglas y ejecución maker (run_btc_v3.py, 2026-12-01)
- **Derivados Binance** (data.binance.vision: funding 2020+, open interest y ratios long/short y taker 2021-12+;
  basis y volumen del perpetuo solo cubren 2020-2022 en el volcado mensual). Evaluado 2023-01 a hoy con el mismo
  walk-forward: no mejora (ensamble activo, riesgo 3%: 20% -> 19% anual; DD -22% -> -16%; Sharpe igual 1,07).
- **Ensamble de reglas**: promedio diario de 12 reglas por defecto (SL 1,5/2,5 ATR x TP 2R/3R/trailing x umbral 0/5 pp
  x salir o no al apagarse la señal). No hay que elegir regla, así que val y test quedan alineados.
- **Maker** (0,02% en entradas y TP con órdenes límite, taker 0,10% en stops): +2-4 pp anuales.

| Modo (maker) | Tamaño | Val 2018-21 | Test 2022-26 | CPCV 2013-26 (5 caminos) | Ops/año por regla |
|---|---|---|---|---|---|
| Activo (largo/corto) | riesgo 3%, tope 2x | 20%, DD -12% | 21%, DD -24% | 12-19% (med 16%), Sharpe 1,07, DD -40% | 23-32 |
| Activo | riesgo 4%, tope 3x | 26%, DD -16% | 28%, DD -31% | 16-25% (med 22%), DD -50% | 23-32 |
| Solo largos | riesgo 4%, tope 3x | 23%, DD -12% | 16%, DD -16% | 16-22% (med 19%), Sharpe 1,25, DD -18% | 7-14 |
| Buy & hold BTC | | 36%, DD -81% | 4%, DD -67% | 57%, Sharpe 0,99, DD -85% | |
