# Notas 0-10 de cada pieza de logica (lazarillo / Indoor-UWB)

Evidencia: [medido] = emulador full-stack o sim con numeros en tests/results/;
[inspeccion] = lectura de codigo; [teoria] = literatura citada en INFORME.
Criterio: 10 = correcto, robusto y verificado; 7 = correcto con casos borde
medidos; 5 = funciona en el caso feliz, fallos conocidos; 3 = defectuoso en
casos reales; 0-2 = roto o sin verificar.

## Firmware tag (main actual + lotes 4-5)

| Pieza | Nota | Criterio y evidencia |
|---|---|---|
| Solver WLSQ cuadratico (8 arg, con quality) | 6/10 | Rapido y estable como inicializador, pero es un coste LINEALIZADO: sesgado, y singular con anclas coplanares (uniform heights = cero fixes [medido en sim]). GN amortiguado encima corrige la mayor parte [medido: RMSEz 0.415->0.335 con NLOS+movimiento] |
| Refinamiento Gauss-Newton (1 iter, 0.7) | 8/10 | Solo puede mejorar (fallback a WLSQ si diverge) [inspeccion]; medido en sim y confirmado en emulador S1-S7. No llega a 10: comparte modelo de pesos heuristico |
| Pesos del solver (WLSQ+GN): RSSI/dist -> uniformes | 5/10 -> 8/10 | La heuristica 10^((rssi+90)/20)/(d^2+0.1) no tenia justificacion medida. Medido sobre 24 series (captura,ancla) de uwb_ranging_*: sigma residual NO correlaciona con RSSI (corr -0.17) ni con distancia (+0.06), R2=0.04 -> ruido ~homocedastico por ancla, peso optimo = constante x quality. A/B emulador vs verdad: RMSEz -20..-38% en S1/S2/S3/S6/S7c, fix 0.96->1.00, CEP95 menor o igual en todo [medido] |
| Ponderacion por calidad NLOS (0.25) | 8/10 | Efecto real y medido en emulador: RMSEz 0.212->0.182 en ventana NLOS (-14%) [S4]. Umbral NLOS_MARGIN_DB=6.0 sin calibrar con capturas reales [-1] |
| Filtro de mediana por ancla (ventana 5) | 7/10 | Elimina glitches de 1 muestra [medido E-tests]; anade ~2 muestras de latencia en sprints (contribuye al lag de futsal) [medido S3] |
| Kalman distancia: barrido de q/r base (0.002-0.06) | 0.06 confirmado [medido] | q=0.005-0.01 ganan en Monte Carlo sintetico (S1 z 0.184->0.153) pero PIERDEN en todos los escenarios realistas del emulador (S2 CEP95 0.185->0.219, S4 0.188->0.224, S7 0.452->0.513): con el filtro ya adaptativo por innovacion, la q base manda en regimen suave y bajarla alarga el lag. El MC con lissajous + ruido blanco solo NO basta para tunar: manda el emulador |
| Kalman distancia por ancla (q/r fijos 0.06) -> adaptativo (lote 4) | 5/10 -> 8/10 | Con q fijo lagaba ~2 ciclos a 4.5 m/s [medido S3 CEP95 1.12]. Con q~innovacion^2: CEP95 0.843 (-25%) sin degradar estatico [medido S1/S3]. No llega a 9: ganancia 2.0 y cap 1.0 ajustados en emulador, no en capturas reales |
| Kalman posicion 3D adaptativo | 6/10 -> 8/10 | Escalones (0.005/0.05/0.1) -> Q continua ~innov^2 (cap 0.5): S2 0.246->0.185, S3 1.12->0.84 [medido]. z sigue limitada por geometria, no por el filtro |
| Floor-fix z a 1.0 m | 4/10 | Silencioso en versiones antiguas: contaminaba estadisticas (precision_analysis ahora las filtra [medido]). Ahora viaja z_clamped en MQTT/CSV; sigue siendo una z inventada |
| TDMA 2 tags x 33 ms | 7/10 | Alineado: fix 0.96-0.97 y cero colisiones hasta 12 tags emulados [medido barrido]. Latencia p95 = N*slot estructural; con N>2 requiere cambiar constantes [hipotesis de despliegue] |
| Skip-logic + penalizacion fija 2 s -> backoff exponencial (lote 4) | 3/10 -> 8/10 | Con rafagas, la penalizacion fija colapsaba el fix a 1% [medido S7 BEFORE]. Backoff 250 ms x2 cap 2 s: fix 0.20 (rafaga 5%) y 0.90 (1%) [medido]. En apagon total la recuperacion mejora poco (0.63->0.56 s): no puede crear fixes sin radio |
| Gracia ante trama ajena (lote 4) | 7/10 | Logica correcta y acotada (una sola ventana extra) [inspeccion]; NO medida: el emulador (tick 1 ms > airtime 250 us) no reproduce solapes |
| Re-init escalonado del radio | 8/10 | Light recovery primero, full re-init solo con sweep completo fallido [inspeccion + medido S7: ya no pierde 300 ms por timeout] |
| getDataJson + cache por seq (lote 5) | 8/10 | Elimina ~70% de serializaciones redundantes a 50 Hz [inspeccion + cuenta]; cache dentro del mutex (sin JSON rasgado). Pendiente test en hardware |
| MQTT + anchor_rssi (lote 5) | 8/10 | Cierra el hueco de telemetria para analisis NLOS/salud; doc/buffer subidos a 1280 para evitar truncamiento silencioso [inspeccion] |

## Firmware ancla

| Pieza | Nota | Criterio |
|---|---|---|
| Responder DS-TWR (transcripcion emulador, 11 funciones) | 8/10 | Responde en slot, REPORT con timestamps wire-format; E1-E6 OK [medido]. Sin medida de jitter de scheduling en hardware |
| Correccion de deriva (clock offset) | 8/10 | +-80 ppm por ancla sin efecto medible [medido S6] |

## Pipeline

| Pieza | Nota | Criterio |
|---|---|---|
| uwb_data_collector.py | 4/10 -> 8/10 | Perdia toda la telemetria (sigma, fix_valid, z_clamped, rssi) [inspeccion]; bounds de stats con ejes cambiados. Lote 6: columnas nuevas compatibles + tests 13/13 [medido] |
| movement_replay.py | 4/10 -> 7/10 | Anclas mal dibujadas (A3 x=4.7 vs 4.0; y=6.40 vs 6.35) y area con ejes cambiados (x<=7) [inspeccion contra firmware]. Corregido en lote 6; queda mucha logica de animacion sin tests |
| precision_analysis.py | 5/10 -> 8/10 | Solo xy, sin filtrar z_clamped/fix_valid: el floor-fix contaminaba las metricas [inspeccion]. Lote 6: --gt-z + filtros reportados + test [medido] |
| analyze_performance.py | 6/10 | Estadisticas correctas pero sin tests y sin uso de telemetria nueva [inspeccion] |

## Banco de pruebas

| Pieza | Nota | Criterio |
|---|---|---|
| Emulador full-stack ancla+tag | 8/10 | Firmware real transcrito/extraido, canal con sesgos de CSV reales; A/B BEFORE/AFTER a nivel de bucle y de funciones [medido]. Limites declarados: tick 1 ms > airtime 250 us (sin colisiones), sin CSI |
| Sim Python (dw3000_sim + sweeps) | 8/10 | Calibrado con CSVs reales (sesgos +-0.10-0.19 m, sigma 5-6 cm) [medido]; barrido anclas 4-12: sweet spot 6-8 con separacion de alturas grande [medido] |
| Barrido multi-tag 6-12 | 8/10 | N x slot x escenario medido; sweet points por caso en results/emulador_multitag.txt. Desalineamiento no medible (limitacion de tick) |
