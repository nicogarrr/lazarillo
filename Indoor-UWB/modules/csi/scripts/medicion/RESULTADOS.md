# Resultados de medición (29-oct-2026, sandbox x86_64, 2 vCPU)

Banco: ruvnet/RuView @3686bc77 + dataset "WiFi CSI Dataset for Indoor Presence
Detection" (Zenodo 20359063, CC-BY-4.0, 2×ESP32-S3, HT40, 30 Hz, 8 sesiones
etiquetadas empty/occupied_still/occupied_moving, habitación residencial).

- `ruview_edge_port.py`: puerto fiel del pipeline edge (edge_processing.c, líneas
  citadas en cabecera). `eval_presence.py`: presencia sobre las 8 sesiones con
  leave-one-session-out. `eval_falls2.py`: aceleración de fase máxima real vs
  umbrales. `eval_v1_synth2.py`: pipeline v1 servidor con/sin persona/ruido.

## Cifras clave
- verify.py (prueba determinista de RuView): **PASS** (hash bit-exacto).
- Presencia edge (fase): FA 6.7% del tiempo en vacío; detección de ocupado 2-10%;
  sin separación (umbral autocalibrado se adapta al ruido). Fase incoherente:
  diff std 1.727 rad vs 1.814 uniforme.
- Amplitud (control): varianza en ventana 2 s: vacío med 2.85, quieto 0.68,
  movimiento 28.9 → separa; la señal existe, el algoritmo de fase la desperdicia.
- v1 servidor: 98.5% "hay persona" en señal con persona, sin persona y ruido
  puro (siempre-sí); crash 100% frames con entrada SISO.
- Head pretrained presencia: p=1.000 en las 6 sesiones (vacías y ocupadas).
- Caídas: thresh 15.0 → 0 alertas (max accel real 13.4, caída sintética 0.9);
  thresh 2.0 → ~680 alertas/hora.
- Vitales (crate actual, sintético): BR err ≤1 BPM (ideal) / +2-4 (realista),
  t1=10 s; HR err ≤0.45 BPM con amp 0.02, +9.8 con amp 0.005, t1=5 s;
  1.7-5 µs/frame (BR), 7.5-55 µs/frame (HR) en host x86_64.
- Vitales en datos reales (residuals de amplitud): persona quieta → 19-26 BPM
  (plausible, sin ground truth), habitación vacía → sin estimaciones.
- `cargo test -p wifi-densepose-vitals`: 109/109.
- `wifi-densepose-mat --no-default-features`: NO compila (tokio::process
  ausente; bug de feature-gating). ADR-144 extraído standalone: 4/4 tests
  originales + 5/5 nuevos tras los 3 arreglos.
- Wheel PyPI `ruview` 2.0.0a1: API vieja (HR sin `phases`), BR siempre
  "Unreliable" conf ~0.3, HR nunca estima → desfasado respecto al repo.
- `model.safetensors` (HF): carga OK hoy (issue #1522 obsoleto).

## Sin medir (exige hardware real o dataset grande)
- Cualquier métrica on-air del firmware (latencia <200 ms, through-wall ~5 m,
  sincronía ESP-NOW 99.56%, ~5 µA LP-core, C6 TWT).
- Benchmark MM-Fi de pose (82.69%): dataset con licencia de registro; no
  descargado. Artefactos y scripts existen en el repo/HF.
- CPU/RAM en ESP32 real (solo host medido).
- Conteo de personas en vivo (límite EDGE_MAX_PERSONS=4 verificado en código).

Full data attribution and analysis changes: ../../DATASETS.md.
