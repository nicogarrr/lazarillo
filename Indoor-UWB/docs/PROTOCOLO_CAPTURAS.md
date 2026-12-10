# Capturas para cerrar la brecha de fidelidad

Propuesta pendiente de hacer con placas. Ningún resultado del banco sustituye estas mediciones. Preparar una sesión de unos 30-40 minutos, ajustando la duración a los casos elegidos:

- Capturas estáticas de al menos 5 minutos con pose de antena medida con cinta, 2-3 poses y repetición en 2 días. Geometría de anclas y alturas conocidas.
- Rangos crudos antes de mediana/Kalman, junto con los filtrados. Hoy el status del firmware no contiene el rango crudo: falta implementar y presupuestar esa telemetría. `tests/host/test_capture_session.py` comprueba el contrato del verificador.
- RSSI total, first-path y decisión NLOS por ancla y muestra. Captura con cada ancla tapada a propósito, además de LOS.
- Timestamps crudos del DW3000 para caracterizar reloj/latencias, y timestamp de dispositivo, seq, boot_id, versión de firmware y de filtros.
- Movimiento con referencia externa independiente, no x/y del mismo solver como verdad-terreno.
- Para la campaña específica de altura/z (anclas a ≥2 alturas, rejilla, repeticiones y criterios de aceptación) usar `docs/PROTOCOLO_Z.md`.

## Metadatos obligatorios de la sesión

La plantilla legible por las herramientas es
[`z_capture_metadata.template.json`](z_capture_metadata.template.json). Rellenar
todos los campos; los `TODO` invalidan la captura. Campos mínimos:

- **Firmware**: `firmware.tag_sha256` y `firmware.anchor_sha256` (SHA-256 de
  los `.ino` compilados, no "la versión de main"), `firmware.filter_version`
  y fecha de compilación. Tag y anclas deben declarar el mismo protocolo.
- **Boot/clock**: `clock.boot_id` (cambia en cada reinicio), `clock.sntp_synced`,
  `clock.device_clock` (`millis` o `epoch`) y desfase UTC si se conoce. Anotar
  reinicios, caídas de WiFi y resincronizaciones SNTP durante la captura.
- **Hardware**: placa, revisión de chip DW3000, `tag_id`, IDs de ancla y
  posición física (geometría `geometry.anchors`, unidades m, fuente y
  tolerancia).
- **Inyección de fallos** (si aplica): `fault_injection.type` =
  `none|anchor_off|stage_drop|nlos_body|nlos_furniture`, parámetros (ancla,
  etapa, probabilidad, duración) y qué se espera observar. Una captura con
  fallos inyectados se analiza aparte y nunca se mezcla con LOS nominal.
- **Ficheros**: nombre y `sha256` del CSV de posiciones y del CSV de rangos.
  Sin hash no se puede demostrar que el análisis corresponde a esa captura.
- **Held-out**: personas y salas que NO se usan para calibrar ni ajustar
  umbrales; se declaran antes de medir.

## Qué invalida una captura

- Firmware distinto entre tag y anclas, o SHA declarado que no coincide con
  los ficheros analizados.
- Verdad de posición tomada del propio solver UWB (o de una fusión que lo
  incluya); la fuente debe ser cinta, láser, mocap o visión externa.
- Anclas movidas, recolocadas o alimentadas de forma distinta a la geometría
  declarada; falta de geometría o de tolerancia.
- Reinicios no registrados, `boot_id` que cambia a mitad de sesión, SNTP sin
  sincronizar cuando se afirma lo contrario, o timestamps sin zona horaria.
- Mezclar LOS y NLOS sin etiqueta, o usar datos held-out para calibrar.
- Menos repeticiones o puntos que los exigidos por `PROTOCOLO_Z.md` para la
  afirmación de z que se quiera hacer.

`python3 Indoor-UWB/scripts/capture_session.py --help` permite preparar metadatos y revisar un CSV. El verificador comprueba formato y coherencia declarada por el operador, no certifica hardware, identidad del operador ni precisión. Sus tolerancias son supuestas y revisables. CSV antiguos sin telemetría no pasan el contrato de nuevas capturas, aunque siguen siendo datos históricos útiles para replay.

La documentación de resultados distingue CSV real, simulación, compilación y ejecución host. Los diagnósticos condicionados a la trayectoria de test no son predicción ciega. No hay evidencia de fidelidad global >=95%, sensibilidad clínica ni detección de caídas validada.
