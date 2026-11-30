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
