# tests/ — Banco de pruebas del firmware del tag UWB (sin hardware)

Ejecuta **el código real del sketch** (`uwb_tag.ino`) en host: las funciones
matemáticas y de estado se extraen **verbatim** del `.ino` en cada ejecución
(`host/extract_core.py` → `generated/tag_core.cpp`) y se compilan con g++.
Si el sketch cambia, los tests prueban la versión nueva automáticamente; si la
extracción no encuentra una función, falla en voz alta (nunca testa una copia
"parecida").

## Qué contiene

| Pieza | Fichero | Qué hace |
|---|---|---|
| Extractor | `host/extract_core.py` | Saca verbatim: WLSQ, inversión 4×4, Kalman ×2, mediana, `anchorsPos`, TDMA, estado y constantes. |
| Driver host | `host/pipeline.cpp` | `selftest` (T1–T9: unitarios + property-based + fuzz 20 000 ciclos) y `run` (lee ciclos de ranging por stdin). El "pegamento" inline de `TaskUWB` (skipping de anchors, smooth limits, floor fix, fallback 2 s) está portado línea a línea y marcado como NO verbatim. |
| Simulador DW3000 | `sim/dw3000_sim.py` | Rangos con ruido LOS gaussiano, sesgo NLOS positivo, dropouts y anchors muertos; RSSI por modelo log-distancia. NO emula SPI ni tiempos de radio. |
| Cotas teóricas | `sim/crlb.py` | CRLB (trilateración óptima) y covarianza teórica del estimador exacto del firmware, para la geometría real de `anchorsPos`. |
| Monte Carlo | `sim/montecarlo.py` | S1 estático, S2 caída A3+A6 (coplanar), S3 los 15 subsets de 4 anchors, S4 movimiento + NLOS + dropouts. Compara medido vs teoría. |
| Replay | `replay/replay_csv.py` | Mete los CSV reales de `uwb_data/` por el pipeline: invariantes, determinismo, regresión golden (`replay/golden/`) y plausibilidad contra lo grabado. |
| Banco de escenarios | `sim/scenario_bench.py` | "Túnel de viento" por caso de uso: casa (domótica y persona mayor, 12 anclas, 12×8 m con paredes), pista de fútbol sala (6 anclas, 25×16 m, sprints de 4,5 m/s) y variantes NLOS con cuerpo cruzando, todo [SIMULADO] con el código real del sketch y semillas fijas. Métricas (fix, CEP95, RMSE x/y/z, reenganche, asentamiento de caída) comparables antes/después contra `results/scenario_bench_baseline.json` (`--check` en `run_all.sh`; regenerar solo a mano con `--update-baseline`). |
| Banco UWB por pisos | `sim/wind_tunnel_bench.py` | Matriz acotada [SIMULADO] sobre los 3 pisos CC0 de `sim/houses/layouts/`: 3 casas × static/walk/fall/lie/sit × 2/5/10 Hz × 3 semillas. Métricas xy/z/CEP95/fix/bias_z/baja altura/outliers/asentamiento, baseline committed en `results/wind_tunnel_bench_baseline.json` (`--check`, `--update-baseline`) y comparación medida de solvers robustos/geometría en `results/wind_tunnel_bench.md`. No es placa ni vivienda real. |
| Alternativas | `sim/evaluate_alternatives.py` | Compara el firmware real contra Gauss-Newton, WLSQ+rechazo por residuo, EKF y z fija, con mismos rangos y métricas (RMSE x/y/z, CEP95, fix, excursiones). |

## Uso

```bash
./run_all.sh                              # contra el sketch del checkout actual
SKETCH=/ruta/a/uwb_tag.ino ./run_all.sh   # contra otro (p. ej. la rama de la PR #5)
```

Notas:
- `main` incluye las correcciones de la antigua PR #5. En la línea base
  `09a374c2` el banco completo pasa. T2/T7/T8 son regresiones de bugs ya
  corregidos, no fallos esperados de `main`.
- Los golden de `replay/golden/` son expectativas de regresión: una diferencia
  requiere diagnóstico y revisión. No borrarlos ni regenerarlos solo para
  hacer pasar una ejecución.
- Los CSV de julio-2025 tienen 5 anchors (A6 no respondía) y se tratan así.
- `run_all.sh` ejecuta los tests del collector y de `analyze_performance`.
  NumPy y pandas son dependencias obligatorias. El collector usa un stub de
  paho en sus tests: no necesita conexión a un broker.
- Los tests host adicionales necesitan ArduinoJson 6.21.5 mediante
  `ARDUINOJSON_SRC`; la web necesita Node.js. Ver los comandos del
  [README raíz](../../README.md#ejecutar-las-pruebas-sin-hardware).

## Resultados medidos en host

Ver `INFORME.md` (misma carpeta): resultados completos, notas por pieza,
comparativa de estimadores, qué NO es verificable sin hardware y checklist
físico mínimo.

## Qué no acredita este banco

El código se ejecuta en host con mocks o con radio simulada, no en una placa
ESP32. El replay usa capturas históricas, pero no crea una nueva medición
física. Los resultados de caídas o CSI sintético son de escenarios simulados,
no una validación clínica o una prueba de transferencia entre hogares.
Tampoco hay un porcentaje global de fidelidad validado frente a hardware;
ver [FIDELIDAD_TUNEL.md](../docs/FIDELIDAD_TUNEL.md).

### Thirty-seed stress sensitivity (simulation only)

`results/fall_current_30seed_stress.txt` reproduces the current detector on
30 seeds with laboratory-calibrated noise and an unvalidated S8 stress profile.
The S8 file is synthetic, not household measurements. Slowfall has5 misses
and a23.31s detection tail; fast fall also reaches13.95s for one seed.
No runtime FDE, RSSI gate, intermediate rule or default is changed.
Seed arguments on emu_fall are bounded; summary rejects malformed/nonfinite
fixes, nonmonotonic timestamps and missing scenario/seed groups.
