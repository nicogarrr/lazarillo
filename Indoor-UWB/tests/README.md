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
| Alternativas | `sim/evaluate_alternatives.py` | Compara el firmware real contra Gauss-Newton, WLSQ+rechazo por residuo, EKF y z fija, con mismos rangos y métricas (RMSE x/y/z, CEP95, fix, excursiones). |

## Uso

```bash
./run_all.sh                              # contra el sketch del checkout actual
SKETCH=/ruta/a/uwb_tag.ino ./run_all.sh   # contra otro (p. ej. la rama de la PR #5)
```

Notas:
- Contra `main` los tests T2/T7/T8 **fallan a propósito**: reproducen los bugs
  que corrige la PR #5 (TDMA sin turno para TAG_ID≥2, WLSQ NaN/salidas fuera de
  cota con geometría degenerada). Contra `fix/uwb-tag-firmware-hardening` todo
  pasa.
- Los golden de `replay/golden/` se generaron con el código de la PR #5. Si se
  ejecuta sobre `main` la regresión marcará diferencia esperada; bórralos para
  regenerar.
- Los CSV de julio-2025 tienen 5 anchors (A6 no respondía) y se tratan así.

## Resultados medidos en el sandbox

Ver `INFORME.md` (misma carpeta): resultados completos, notas por pieza,
comparativa de estimadores, qué NO es verificable sin hardware y checklist
físico mínimo.
