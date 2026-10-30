# cir-quality: calidad LOS/NLOS desde el CIR del DW3000

Modulo propio de Lazarillo para puntuar cada ranging con caracteristicas del
CIR (respuesta al impulso del canal), mas alla del margen
`totalPower - fpPower` que ya usa `rangingQuality()` del firmware
(`tests/host/sim_nlos_decision.cpp`).

## Procedencia y licencia

- **Idea citada, codigo propio**: [yws94/UWB_CIR_DW3000](https://github.com/yws94/UWB_CIR_DW3000)
  @`800f4e1` (5-oct-2021) es un proyecto STM32Cube que modifica el ejemplo
  Qorvo `ex_02c_rx_diagnostics` para, tras cada RX buena, leer los diagnosticos
  ipatov (`ipatovFpIndex>>6`, F1/F2/F3, `ipatovPower`, `ipatovPeak`) y volcar
  el acumulador CIR con `dwt_readaccdata(buf, 6097, 0)` (1016 muestras,
  24 bits con signo por muestra) por UART/USB para clasificar LoS/NLoS fuera
  de linea. **El repo NO tiene licencia** (revisado 31-oct-2026): todos los
  derechos reservados, asi que no se copio ni una linea; `src/cir_quality.h`
  es una reimplementacion limpia de la idea, y de paso evita sus bugs
  (reuso del buffer de muestras como buffer de snprintf, longitudes fijas).
- Los nombres de registros/diagnosticos (`dwt_rxdiag_t`, F1/F2/F3,
  `ipatovPower`, `ipatovPeak`, `dwt_readaccdata`) son de la API publica del
  DW3000 de Qorvo.

## Que aporta frente a lo que ya hay

| Pieza | Estado |
|---|---|
| Margen potencia total - primer camino (`rangingQuality`, firmware actual) | Ya existe; solo usa registros acumulados del chip |
| Puntuacion con acumulador completo: fp/peak, retardo del pico, dispersion de retardo | **Nuevo aqui**; detecta el caso "primer camino atenuado pero margen agregado normal" |
| Puntuacion solo-registros con asimetria F1/F3 + distancia pico-primer camino | **Nuevo aqui**; complementa el margen sin coste de lectura extra |

## Estado y evidencia

- Tests host (`tests/host/run_tests.sh`, solo g++): verdes el 31-oct-2026
  [MEDIDO en host]. Con vectores sinteticos [SIMULADO, ruido gaussiano + picos
  gaussianos]: LOS score 0.21 / NLOS 0.90 (umbral 0.5), deteccion del primer
  camino en [743,750] para un fp real en 748, ruido puro marcado sin
  confianza, 1.64 us por vector de 1016 muestras (g++ -O2, x86-64).
- **Los pesos de la puntuacion NLOS son [SUPUESTO]**: hay que calibrarlos con
  capturas reales del DW3000 de Nico (protocolo F3 de `docs/TFM-PLAN.md`).
- **Bloqueo de integracion [LEIDO]**: la libreria Fhilb/DW3000_Arduino que usa
  el firmware NO expone lectura del acumulador (grep `readacc` en
  `Indoor-UWB/DW3000/src`: 0 resultados). El acceso CIR requiere el API Qorvo
  (`dwt_readaccdata`), disponible en el port Makerfabs ya evaluado, o anadir
  el accesor a la libreria actual. Hasta entonces, `analyze()` se valida solo
  en host y `score_from_diag()` puede alimentarse de los registros que el mock
  ya modela (`tests/host/mock/DW3000.h`: f1/f2/f3, pac, dgc, ip_diag1_raw).

## Uso previsto

1. Firmware tag: tras cada ranging, `score_from_diag()` gratis (registros ya
   leidos) como segundo voto junto a `rangingQuality()`.
2. Cuando haya accesor CIR: `analyze()` por ancla y ranging, peso WLS por
   score, y log del vector crudo para calibrar los pesos [SUPUESTO] con datos
   reales (etiquetado UWB = verdad del TFM).
