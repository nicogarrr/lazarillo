# Perfil UWB: más posiciones útiles por segundo, no solo más intentos

Comparación reproducible con el TaskUWB y seis anclas del banco de [#323](https://github.com/nicogarrr/lazarillo/pull/323), revisión `48c643d9458c4d83e56a44ed16af698cacb0d9a8`. Son pruebas de host, no una recomendación de activación en placa.

## Resultado

144 escenarios (540 series por tag), tres semillas y 30 s de medida por perfil después de 6,6 s de calentamiento. Tabla: peor tasa de posiciones 3D frescas **dentro del turno** y mayor hueco entre fixes frescos entre semillas/tags. El cambio entre habitaciones se evalúa aparte con [#321](https://github.com/nicogarrr/lazarillo/pull/321).

| Tags | Turno | Con pérdida 2%: Hz / hueco | Con carga: Hz / hueco |
|---:|---:|---:|---:|
| 1 | 16 ms | 60,07 / 34 ms | 33,27 / 607 ms |
| 1 | 20 ms | 49,83 / 41 ms | 30,93 / 464 ms |
| 1 | 28 ms | 35,55 / 56 ms | 30,68 / 392 ms |
| 1 | 33 ms | 30,17 / 65 ms | 27,61 / 332 ms |
| 2 | 28 ms | 17,79 / 113 ms | 13,46 / 1.117 ms |
| 2 | 33 ms | 15,08 / 133 ms | 14,09 / 457 ms |
| 4 | 33 ms | 7,51 / 264 ms | 7,04 / 529 ms |
| 8 | 33 ms | 3,75 / 528 ms | 3,52 / 796 ms |

- **Prioridad de banco:** un tag, un turno de 33 ms. En carga no hubo entregas fuera de su turno ni huecos >500 ms en las tres semillas. No cambia el firmware actual (dos turnos) ni demuestra el rendimiento real.
- **20 ms** es una prueba de velocidad, no el nuevo valor de fábrica. Con carga no completó ningún barrido con seis distancias aceptadas en la peor serie y tuvo hasta 236 cierres tardíos. En dos tags, 33 ms fue el único ancho ensayado que mantuvo todas las series de carga con huecos interiores <500 ms.
- 4 u 8 tags son ensayos de capacidad, no una garantía de frescura. No reducir los límites de detección ni reutilizar posiciones antiguas para elevar la tasa. En placas medir los huecos de extremo a extremo desde el tag hasta LazarilloOS, y repetir con pérdidas de sincronía y al cruzar entre habitaciones.
- Carga = 10 % de pérdida sintética de REPORT, 600±200 µs añadidos por envío, ±4 ms entre relojes vecinos (8 ms de diferencia) y 500 µs de ocupación hipotética cada 5 ms. El escenario al 2 % usa 300±100 µs, ±3 ms y la misma ocupación. No hay IMU física, SPI real, MQTT real ni medida de batería.

## Repetir

En un checkout de la revisión de #323, exporta la ruta al directorio `Indoor-UWB/tests/host/emu` como `UWB_EMU_DIR`. El comando solo escribe el CSV local y un binario temporal.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY' > uwb-perfiles.csv
import csv, math, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.environ["UWB_EMU_DIR"])
import capacity_task as m

with tempfile.TemporaryDirectory(prefix="uwb-profile-grid-") as name:
    sandbox = Path(name)
    env = m.prepare(sandbox)
    writer = None
    for tags in (1, 2, 4, 8):
        for slot in (16, 20, 22, 25, 28, 33):
            for name, drop, reply, jitter, skew in (
                ("domestic", .02, 300, 100, 3),
                ("loaded", .10, 600, 200, 4),
            ):
                for seed in (7, 17, 107):
                    case = m.Case(name, slot_ms=slot, slots=tags, tags=tags,
                                  seed=seed, drop=drop, reply_us=reply,
                                  jitter_us=jitter, skew_ms=skew,
                                  period_us=5000, busy_us=500)
                    warm = 6600000
                    stop = warm + math.ceil(30000000 / case.cycle_us) * case.cycle_us
                    trace = m.run(sandbox, env, case, stop)
                    for row in m.summarize(trace, case, warm, stop):
                        if writer is None:
                            writer = csv.DictWriter(sys.stdout, list(row))
                            writer.writeheader()
                        writer.writerow(row)
PY
```

Por escenario: mínimo de `timely_hz`; máximo de `gap_max_us` entre filas con al menos dos fixes (si no hay pares para una serie, no tratar como hueco cero); comprobar también `stale_pct`, `late` y `timely_six_hz`. En el ensayo completo las 540 series tuvieron 0 sondeos nuevos del ciclo anterior (`cross_cycle_polls`), lo que no equivale a cero colisiones o cero cierres tardíos.
