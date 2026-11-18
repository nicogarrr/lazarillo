# Arquitectura unificada de Lazarillo

Estado: describe el HEAD de este repo (`40ecc354`, ver `git rev-parse HEAD`;
el CI lo imprime en el summary), con la integracion CSI del PR #151 ya mergeada.
Procedencia completa en `UPSTREAM.md`. Distingue lo integrado hoy
de lo propuesto. Nada de lo aqui descrito esta validado en hardware real: las
placas del TFM aun no se han comprado y toda la evidencia es de banco host,
emulador, simulacion calibrada o datasets publicos.

Etiquetas de evidencia usadas en este documento:
- `[leido: archivo]` = comprobado leyendo ese archivo del repo.
- `[medido ...]` = banco propio (host, emulador, replay o dataset publico).
- `[sim]` = simulacion, incluso calibrada con datos reales.
- `[pendiente]` = no existe todavia en el repo.

Lazarillo es un unico sistema de localizacion y sensado indoor que junta:

1. **UWB (primario, con tag):** posicion 3D metrica de la persona o jugador.
2. **WiFi CSI (contexto, sin tag):** presencia, movimiento y respiracion por
   habitacion.
3. **Fusion:** el CSI se acota con los rangos UWB (ADR-144) y el UWB usa el
   CSI como confirmacion o priorizador, nunca para suprimir alarmas
   [leido: `Indoor-UWB/docs/ARQUITECTURA_FUSION.md`].
4. **Escaneo de la sala:** laboratorio local que convierte un escaneo
   LiDAR/fotogrametria (PLY) en paredes, zonas y anclas registradas a mano,
   para calibrar el simulador y preparar el despliegue
   [leido: `Indoor-UWB/tools/scan-room/README.md`].

## Diagrama de flujo

```
            TAG (en la persona)                          ANCLAS (6, fijas)
  Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino   Indoor-UWB/firmware/anchors/
  DS-TWR con las anclas, WLSQ + Kalman,         anchor/anchor.ino (un unico
  FreeRTOS dual-core, IMU opcional [sim]        firmware; ID_PONG 1-6)
        |  rangos UWB  ^                                ^
        v______________|________________________________|
        |
        |-- MQTT :1883 --> uwb/tag/<ID>/status (JSON con posicion)
        |                  uwb/tag/<ID>/diag            [leido: uwb_tag.ino]
        |-- HTTP :80 (/, /data, /config) y WebSocket /ws:
        |   la web UI la sirve el propio tag            [leido: uwb_tag.ino]
        v
  Indoor-UWB/mqtt/uwb_data_collector.py
  (suscribe uwb/tag/logs, uwb/tag/+/status, uwb/indoor/logs,
   uwb/tag/+/raw)                                     [leido: uwb_data_collector.py]
        |-- CSV en uwb_data/ --> replay/movement_replay.py,
        |   analyze_performance.py, scripts/precision_analysis.py
        v
  Indoor-UWB/tests/: replay golden, emulador, simulacion, host

  NODO CSI (ESP32-S3/C6, Indoor-UWB/modules/csi/firmware/esp32-csi-node)
        |-- tramas CSI por UDP (formato ADR-018)   [leido: docs/adr/ADR-018]
        v
  Servidor/agregador CSI  [pendiente en lite: el pipeline v1 de RuView se
  midio roto y no se copio. Ver Indoor-UWB/modules/csi/README.md]
        |-- MQTT con autodiscovery --> Home Assistant (21 entidades/nodo)
        [leido: Indoor-UWB/modules/csi/docs/integrations/home-assistant.md,
         documento upstream conservado como referencia; no validado contra
         un servidor lite]

  FUSION: Indoor-UWB/modules/csi/fusion/range-constraint
  Crate Rust autonomo (ADR-144 con 3 arreglos Lazarillo: tag_id, pesos por
  calidad/edad, gate adaptativo con prior debil + multilateracion UWB-only
  de respaldo) + adaptador `lazarillo` (src/lazarillo.rs): acepta
  observaciones UWB tipadas (tag_id, boot_id, frame_id, antiguedad, calidad)
  y un prior CSI EXPLICITAMENTE asociado, valida identidad/reloj/marco y
  llama al solver extraido. Tests sinteticos; sin transporte en vivo ni
  driver [leido: src/lazarillo.rs y docs/one-repo.md].
  Contrato CSI: las tramas UDP (ADR-018) NO traen boot_id ni tiempo de
  captura validado, asi que no se exigen: la identidad/boot/marco entran
  por la asociacion explicita desde el lado UWB. La ausencia de CSI nunca
  inhibe una alarma [leido: src/lazarillo.rs]

  SCAN-ROOM: Indoor-UWB/tools/scan-room
  Visor PLY 100% local (three.js 0.180.0 vendored bajo MIT, sin backend ni
  subidas). Paredes y anclas marcadas a mano; zonas sinteticas de hogar y
  pista; genera preview MQTT lazarillo/sim/... pero NUNCA conecta ni envia
  [leido: Indoor-UWB/tools/scan-room/README.md]
        |-- room-walls.json / anchors JSON --> alimentan el simulador
            ("tunel de viento") y la preparacion del despliegue real
```

## Los tres usos sobre el mismo montaje

Un solo hardware ESP32 sirve los tres escenarios (decision del proyecto,
WhatsApp 29-oct-2026). Lo que cambia es la configuracion, no la plataforma.

| Uso | Que aporta cada capa | Estado real |
|---|---|---|
| **Hogar con Home Assistant** | UWB da posicion por zonas; CSI da presencia sin tag; todo confluye en MQTT hacia HA con autodiscovery | Zonas sinteticas `fixtures/home.json` y preview MQTT simulado en scan-room [leido]; servidor CSI lite y flujo MQTT unificado [pendiente] |
| **Personas mayores que viven solas** | UWB primario: candidato de caida por z en 0.71 s [medido emu lote 36]; CSI de respiracion como PRIORIZADOR (confirmada / por verificar), nunca para suprimir [medido real lotes 37/43]; IMU: experimento separado y desactivado por defecto (ver seccion IMU), no ruta de alarmas | Arquitectura propuesta y medida en emu/sim/datasets [leido: `Indoor-UWB/docs/ARQUITECTURA_FUSION.md`]. NO es una alarma medica validada; sin hardware |
| **Pista deportiva indoor** (futbol sala y similares) | Un solo equipo lleva tags (~4 jugadores en futbol sala; el portero no lo necesita, decision del proyecto 29-oct); posicion por zonas de pista; CSI no es necesario | Zonas de pista sinteticas `fixtures/court.json`, dimensiones declaradas por el usuario, no reglamentarias [leido: scan-room README] |

## IMU opcional (experimento separado, desactivado por defecto)

- No hay IMU fisico, driver ni fusion en vivo: `OPTIONAL_DESIGN_ONLY` en
  `components.json`, y el adaptador Rust no acepta IMU hasta que exista un
  contrato probado de forma independiente [leido: components.json,
  `Indoor-UWB/modules/csi/fusion/range-constraint/src/lazarillo.rs`].
- Se audita como experimento separado y desactivado por defecto, NO como
  ruta de alarmas. La linea base UWB-only nunca se suprime ni se sustituye
  por IMU o CSI [leido: docs/one-repo.md].
- La rama `15-implementar-imu` del TFG no se importo a este repo
  [leido: README raiz, "Alcance de la importacion"].
- Exploracion solo simulada: `Indoor-UWB/tests/sim/imu_fall_rules_sim.py` e
  `imu_shimfall_explore.py` (dataset publico ShimFall, Zenodo 3901285,
  CC BY-NC-ND 4.0, no redistribuido en el repo) [leido].
- Un futuro contrato IMU exigiria tag_id, boot_id, timestamp monotono,
  marco/orientacion, unidades de aceleracion y calibracion; un IMU ausente
  o viejo nunca puede convertirse en evidencia de movimiento cero
  [leido: docs/one-repo.md].
- La propuesta historica de fusion (IMU como alarma candidata mas rapida,
  sin distinguir "tag soltado" de "persona caida") queda en
  `Indoor-UWB/docs/ARQUITECTURA_FUSION.md` como diseno medido en sim,
  no como capacidad integrada.

## Capas de prueba (todo sin hardware)

| Capa | Donde | Que prueba | Limite |
|---|---|---|---|
| Host | `Indoor-UWB/tests/host/` | Codigo real del sketch extraido verbatim y compilado con g++ y mocks Arduino | Mocks; no prueba SPI, radio ni tiempos [leido: tests/README.md] |
| Emulador DW3000 | `Indoor-UWB/tests/host/emu/` | Firmware real del tag contra un DW3000 emulado con canal simulado | Canal simulado, aunque el ruido se calibre con CSV reales |
| Simulacion Python | `Indoor-UWB/tests/sim/` | "Tunel de viento": Monte Carlo, CRLB, calibracion desde CSV, autocalibracion de anclas, IMU/baro | Simulado; la fidelidad global del 95% NO esta medida [leido: FIDELIDAD_TUNEL.md] |
| Replay | `Indoor-UWB/tests/replay/` | CSV historicos reales por el pipeline, regresion golden | Reejecutar datos viejos no es una prueba nueva en hardware |
| Web UI | `Indoor-UWB/tests/host/webui/` | Invariantes de la web del tag con Node 22 | Navegador contra mocks |
| Crate de fusion + adaptador | `Indoor-UWB/modules/csi/fusion/range-constraint/` | Tests Rust del solver extraido y del adaptador `lazarillo` | Sinteticos; sin transporte en vivo ni driver |
| Compilacion ESP32 | `Indoor-UWB/tests/build/` | Tag y anchor compilan para ESP32 WROVER (core 2.0.17) | Compilar no verifica radio, coexistencia ni tiempos en placa |
| Entrada comun | `scripts/test_lazarillo.sh` | `quick`: `contracts/tests/run_contract_tests.sh` + zonas/geometria/registro + tests Rust; `full`: + banco UWB, webui, navegador y nucleo CSI con cJSON 1.7.19 fijado | Host/compilacion no son prueba en placa [leido: scripts/test_lazarillo.sh] |
| CI | `.github/workflows/ci.yml` | Todo lo anterior en cada push/PR; imprime HEAD y `components.json` en el summary | Un solo job; los pasos de deriva del emulador y entrega CSI son informativos, no bloqueantes |

## Que esta integrado hoy y que no

Integrado:
- Repo unico con los historiales de los origenes intactos (3 repos + 1 vendor,
  ver `UPSTREAM.md`). El arbol paralelo `RuView/` y sus 10 gitlinks ya se
  retiraron en `e029756c`; no hay `.gitmodules` ni submódulos. La seleccion
  CSI conserva `LICENSE`, `NOTICE` e inventario en `modules/csi/provenance`.
- Seleccion CSI y crate de fusion dentro de `Indoor-UWB/modules/csi`
  (PR #151), con el adaptador Rust `lazarillo`: observaciones UWB tipadas
  al solver extraido, validando identidad/boot/marco/antiguedad; tests
  sinteticos [leido: docs/one-repo.md].
- Entrada comun de pruebas `scripts/test_lazarillo.sh` (quick/full) y
  manifiesto de componentes `components.json` [leido].
- Scan-room con zonas sinteticas de los tres usos y validacion con un PLY
  real licenciado (no iPhone) [leido: tools/scan-room/evidence/SOURCE.md].
- CI ejecutando el banco completo en cada PR.

Pendiente:
- Servidor/agregador CSI lite (el v1 de RuView se midio roto: decia "hay
  persona" el 98.5% del tiempo incluso con ruido puro) [leido:
  Indoor-UWB/modules/csi/README.md].
- Transporte en vivo hacia el crate (UART/MQTT real), asociacion
  persona-CSI, certificacion de la geometria de anclas y driver IMU
  [leido: docs/one-repo.md].
- Flujo MQTT unificado UWB + CSI hacia Home Assistant (hoy los topics
  `lazarillo/...` son solo preview simulado del scan-room).
- Licencia del TFM: decision de Nico pendiente antes de publicar
  [leido: docs/TFM-PLAN.md].
- Validacion en placas reales: todo lo anterior es host/emu/sim.

## Actualización tras PR157-162

Consumidor host real en Indoor-UWB/modules/fusion: JSON UWB del firmware,
UDP32byte edge_vitals, normalización CSI y solverRustIPC para rangos declarados
SIMULADOS. Live queda UWB_ONLY_CSI_ADVISORY porque faltan edades/sigmas por
rango y marco medido. No se infiere posición ni persona a partir de actividad.
BridgeHA simulado, eldercare24tests y marco de pista22tests ya integrados.
Open3D/ GTSAM son opcionales offline. Esta actualización sustituye las etiquetas
"pendiente" de consumidor/bridge en el diagrama histórico anterior, no las de
drivers, hardware, calibración ni garantías clínicas.
