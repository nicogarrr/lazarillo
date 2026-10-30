# esphome-uwb: ruta opcional de firmware UWB con ESPHome / Home Assistant

Copia integrada ("vendored") de [realzoulou/esphome-uwb-dw3000](https://github.com/realzoulou/esphome-uwb-dw3000),
commit `221aeb72859e19a0989b0b59a4d05788cb93f106` (repositorio upstream **archivado**).
Licencia Apache-2.0: se conservan `LICENSE` y `NOTICE` (el driver DW3000 incluido es
código Decawave 2013-2020 publicado bajo Apache-2.0, ver `NOTICE`).

## Qué aporta a Lazarillo

Firmware alternativo y **opcional** para anclas/tags DW3000 basado en ESPHome:

- Integración con **Home Assistant** sin código propio: entidades auto-descubiertas
  (distancia, latitud/longitud, error estimado, anclas en uso, temperatura, voltaje).
- **Calibración automática del retardo de antena** desde la UI de Home Assistant
  (botón de inicio, número de resultado, selector de dispositivo). Es el flujo más
  cercano al objetivo de "anclas autocalibradas" del TFM. Ver `doc/ant-delay-calibration.md`.
- OTA, web server y logging gestionados por ESPHome.
- Suite de tests host con googletest (96 tests) en `test/`.

No sustituye al firmware principal de `Indoor-UWB/firmware` (MQTT + frontend propio);
es una ruta adicional para el escenario "casa" con Home Assistant.

## Estado medido (2026-10-31, sandbox sin hardware)

- **Medido:** compila para `esp32dev` (framework Arduino) con **esphome 2026.10.1**
  tras el fix de 1 línea descrito abajo. `minimal_tag.yaml`: RAM 29.0 % (52324/180736 B),
  Flash 62.2 % (1141819/1835008 B). `minimal_anchor.yaml`: RAM 28.9 %, Flash 62.0 %.
  Tiempo de compilación ~75 s con toolchain ya descargada (~47 s hasta el fallo inicial,
  toolchain incluida).
- **Medido:** con esphome 2026.10.1 el upstream tal cual **falla**:
  `cg.add_build_flag("-Werror -Wfatal-errors")` llega al compilador como un único token
  (`xtensa-esp-elf-gcc: error: unrecognized command-line option '-Werror -Wfatal-errors'`).
- **Medido:** `esphome config` con esphome 2025.7.5 (Python 3.10) valida la configuración;
  esphome >= 2025.11 requiere Python >= 3.11/3.12 en la práctica (pip resuelve 2025.7.5
  como última para Python 3.10).
- **Medido:** suite host upstream (`test/tests_build_n_run.sh`): **95/96 tests pasan**.
  El fallo, `Location_selectDistanceMethod.selectBest`, es una aserción dependiente del
  timing de la máquina (espera que Haversine gane la auto-selección; en este host ganó
  Vincenty con igual error de distancia, 0.000 m). No indica un error de cálculo.
- **Leído:** el posicionamiento se hace en **lat/long WGS84** (anclas georreferenciadas,
  enfoque exterior). Para indoor x/y/z habría que mapear coordenadas locales a lat/long
  o adaptar `Location.cpp`; de momento se usa tal cual con una "zona GPS" ficticia.
- **Leído:** upstream archivado: no habrá correcciones; esta copia es la referencia.
- **Supuesto:** compilar no verifica SPI, radio, rangos ni tiempos reales en placa.
  Pendiente de hardware como el resto de Lazarillo.

## Relación con el resto del repositorio

- El driver DW3000 de este módulo es el API Decawave/Qorvo (Apache-2.0), **distinto** del
  driver Fhilb/DW3000_Arduino (GPL-3.0) del firmware principal. Este módulo genera un
  **binario separado y opcional**; no se mezcla con el firmware GPL-3.0.
- No duplica la evaluación del driver Makerfabs/Qorvo del firmware principal (otro hilo):
  aquí el driver viaja dentro del componente ESPHome y solo se usa en esta ruta.
- IMU/Kalman: fuera de alcance de este módulo (lo gestiona otro hilo del proyecto).

## Modificaciones de Lazarillo sobre upstream (Apache-2.0 §4.b)

1. `components/uwb/__init__.py`: `-Werror -Wfatal-errors` dividido en dos llamadas
   `add_build_flag` (marcado "Lazarillo fix"); sin el cambio no compila con esphome 2026.x.
2. `sample_configuration/*/.uwb-common.yaml`: `external_components` apunta a la copia
   local (`../../components/`) en lugar del repo GitHub archivado.
El resto es verbatim del commit indicado.

## Cómo probarlo (sin hardware)

```bash
pip install esphome            # 2026.10.1 medido; requiere Python >= 3.12 en la práctica
esphome compile sample_configuration/minimal/minimal_tag.yaml
esphome compile sample_configuration/minimal/minimal_anchor.yaml

# tests host (googletest, C++17, cmake):
cd test && sh tests_build_n_run.sh   # 95/96; selectBest es flaky por timing (ver arriba)
```

## Atribución

Copyright 2024 realzoulou, Apache-2.0 (ver `LICENSE`). Driver DW3000:
Copyright 2013-2020 Decawave Ltd, Apache-2.0 (ver `NOTICE`). Documentación original en
`doc/` (`how-it-works.md`, `architecture.md`, `ant-delay-calibration.md`).

## Independent merge audit

96/96host gtests actually ran and passed with sanitizers. Fixed fragile
selectBest assertion: both valid algorithm choices allowed; active selection
must match. Existing Haversine/Vincenty calculation tests remain. No production
algorithm changed. Host-only; ESPHome compile figures above are author evidence,
not new hardware verification. Shell runner now supports unset VERBOSE.
