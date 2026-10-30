# Evaluacion: espressif/esp-csi como base CSI

Evaluado el 31-oct-2026 contra `modules/csi` (extraccion RuView ya integrada).
Repo: https://github.com/espressif/esp-csi @ `8633d67` (22-abr-2026, activo).
Licencia **Apache-2.0** (compatible; conservar cabeceras SPDX si se copia algo).

## Que se probo [MEDIDO host por autor de la evaluación]

Toolchain: ESP-IDF **v5.4.1** (clone 590 MB, install esp32s3 ~56 s), target
**esp32s3** (el chip que Nico cree usar). Los 5 ejemplos compilan:

| Ejemplo | Build esp32s3 | Tiempo | Binario | Libre en particion |
|---|---|---|---|---|
| get-started/csi_recv | OK | 56.6 s (limpio) | 727 088 B | 30 % de 1 MB |
| get-started/csi_send | OK | ~1 min (limpio) | 725 904 B | 30 % de 1 MB |
| get-started/csi_recv_router | OK | 3.6 s (incremental) | 743 184 B | 29 % de 1 MB |
| esp-radar/console_test | OK | 74.7 s (limpio) | 884 128 B | 53 % de 1.8 MB |
| esp-radar/wifi_sensing_demo | OK | 55.8 s (limpio) | 838 080 B | 20 % de 1 MB |

Notas del build: un ELF truncado por matar el proceso a mitad de link da
`Failed to read a valid ELF header` — se arregla borrando el `.elf` y
recompilando (no hace falta `rm -rf build`). El parseador GUI
`tools/csi_data_read_parse.py` NO se probo: requiere PyQt5 y display, el consumidor local actual sólo parsea paquetes UDP de vitales de32bytes;
no se importó aquí el parser general upstream.

## Comparativa con la base actual [LEIDO]

`firmware/esp32-csi-node/main/csi_collector.c` ya usa la **misma API oficial**
`esp_wifi_set_csi*` que esp-csi, con cobertura mayor que el ejemplo oficial:
modo promiscuo (sin asociarse al AP), bitfields WiFi 6 para C6
(`wifi_csi_acquire_config_t`), filtro MAC, ESP-NOW sync propio, LP-core, TWT.
Sustituir la base por esp-csi seria un retroceso en funciones y en tests
(la base actual tiene banco core host amplio; entregaCSI incompleta).

| Aspecto | esp-csi | modules/csi actual |
|---|---|---|
| Mantenimiento | Oficial Espressif, push abr-2026 | Extraccion propia verificada 29-oct |
| Config CSI S3 | `wifi_csi_config_t` legacy (lltf/htltf/stbc) | Igual + rama WiFi 6 C6 |
| Adquisicion | ESP-NOW par / ping al router | Promiscua + ESP-NOW sync |
| Algoritmos | componente `esp-radar` (presencia/movimiento) | DSP propio medido + IDEAS.md |
| Tests host | No (solo CI de formato) | Core host probado, entrega incompleta |

## Recomendacion

**No cambiar la base** por esp-csi (converge con la auditoria RuView del
carril hermano: lo enfermo era el modelo/algoritmo, no la captura). Adoptar
puntualmente:

1. **`csi_recv_router` como patron opcional del escenario casa** [LEIDO]:
   ping al router como emisor CSI -> un solo ESP32 + el router del cliente,
   sin segundo nodo. Documentado como topologia B en el plan de capturas.
2. **`espressif/esp_csi_gain_ctrl` (>=0.1.3, registro oficial)** [MEDIDO que
   enlaza en S3]: control de ganancia FFT/AGC que la base actual no tiene;
   candidato a dependencia gestionada si las capturas reales saturan.
3. **Componente `esp-radar`** (>=0.3.0; tira de `esp_radar_motion_dec`):
   referencia mantenida para algoritmos on-node; evaluar contra nuestra
   regla calibrada de amplitud (IDEAS.md n.1) cuando haya hardware, nunca
   como sustituto ciego (mismas puertas de medicion: LOSO, FA/hora).

## Atribucion

Espressif Systems (Shanghai) CO LTD, Apache-2.0. Si se copia codigo de
ejemplos concretos (p. ej. el bucle de ping de `csi_recv_router`), conservar
cabecera SPDX y anadir entrada al NOTICE del modulo.
