# Arquitectura unificada de Lazarillo

Estado: describe `main` en `22852e00` (2026-12-09). Distingue lo integrado hoy
de lo propuesto. El TFG 2025 sí midió hardware real (5 anclas + 1 tag, futsal;
ver "Línea base TFG 2025"). Lo que describe este HEAD (6 anclas + 1 tag, z y
CSI) no está validado en placa: las placas de esta evolución aún no se han
comprado y toda la evidencia de este árbol es de banco host, emulador,
simulación calibrada o datasets públicos. El árbol completo de RuView se
retiró y no hay `.gitmodules` ni submódulos.

Etiquetas de evidencia usadas en este documento:
- `[leído: archivo]` = comprobado leyendo ese archivo del repo.
- `[medido ...]` = banco propio (host, emulador, replay o dataset público).
- `[sim]` = simulación, incluso calibrada con datos reales.
- `[reportado 2026-12-09]` = resultado de la verificación local de esa fecha.
- `[pendiente]` = no existe todavía en el repo o no está validado.

Lazarillo es un único sistema de localización y sensado indoor que junta:

1. **UWB (primario, con tag):** posición 3D métrica de la persona o jugador.
2. **WiFi CSI (contexto, sin tag):** presencia, movimiento y respiración por
   habitación, tratados como evidencia advisory.
3. **Fusión:** el CSI se acota con los rangos UWB (ADR-144) y el UWB usa el
   CSI como confirmación o priorizador, nunca para suprimir alarmas
   [leído: `Indoor-UWB/docs/ARQUITECTURA_FUSION.md`]. A día de hoy la fusión
   real UWB+CSI no está validada en placa: el crate y su adaptador solo tienen
   pruebas sintéticas.
4. **Escaneo de la sala:** laboratorio local que convierte un escaneo
   LiDAR/fotogrametría (PLY) en paredes, zonas y anclas registradas a mano,
   para calibrar el simulador y preparar el despliegue
   [leído: `Indoor-UWB/tools/scan-room/README.md`].

## Diagrama de flujo

```
            TAG (en la persona)                          ANCLAS (6, fijas)
  Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino   Indoor-UWB/firmware/anchors/
  DS-TWR con las anclas, WLSQ + Kalman,         anchor/anchor.ino (un único
  FreeRTOS dual-core, IMU opcional [sim]        firmware; ID_PONG 1-6)
        |  rangos UWB  ^                                ^
        v______________|________________________________|
        |
        |-- MQTT :1883 --> uwb/tag/<ID>/status (JSON con position,
        |                  sigma_m, fix_valid, fix_age_ms, z_clamped,
        |                  seq y boot_id; timestamp_ms es uptime, no reloj
        |                  de pared; utc_s/utc_ms solo si el reloj está
        |                  sincronizado) y uwb/tag/<ID>/diag
        |                  [leído: uwb_tag.ino]
        |-- HTTP :80 (/, /data, /config) y WebSocket /ws:
        |   la web UI la sirve el propio tag            [leído: uwb_tag.ino]
        v
  Indoor-UWB/mqtt/uwb_data_collector.py
  (suscribe uwb/tag/logs, uwb/tag/+/status, uwb/indoor/logs,
   uwb/tag/+/raw)                                     [leído: uwb_data_collector.py]
        |-- CSV en uwb_data/ --> replay/movement_replay.py,
        |   analyze_performance.py, scripts/precision_analysis.py
        v
  Indoor-UWB/tests/: replay golden, emulador, simulación, host

  NODO CSI (ESP32-S3/C6, Indoor-UWB/modules/csi/firmware/esp32-csi-node)
        |-- tramas CSI por UDP (formato ADR-018)   [leído: docs/adr/ADR-018]
        |-- paquete edge-vitals de 32 bytes por UDP: sin boot_id, sin
        |   epoch de captura y sin autenticación [leído: modules/fusion/README.md]
        v
  Consumidor host / servicio local:
  Product.ingest_udp y ServiceCore (loopback) [leído: product/README.md,
  service/README.md]. No hay agregador CSI lite ni broker real: el pipeline
  v1 de RuView se midió roto y no se copió [leído: modules/csi/README.md].
        |-- MQTT con autodiscovery --> Home Assistant (21 entidades/nodo)
        [leído: modules/csi/docs/integrations/home-assistant.md, documento
         upstream conservado como referencia; no validado contra un servidor
         lite ni contra un HA real]

  FUSION: Indoor-UWB/modules/csi/fusion/range-constraint
  Crate Rust autónomo (ADR-144 con 3 arreglos Lazarillo: tag_id, pesos por
  calidad/edad, gate adaptativo con prior débil + multilateración UWB-only
  de respaldo) + adaptador `lazarillo` (src/lazarillo.rs): acepta
  observaciones UWB tipadas (tag_id, boot_id, frame_id, antigüedad, calidad)
  y un prior CSI EXPLÍCITAMENTE asociado, valida identidad/reloj/marco y
  llama al solver extraído. Si el resultado no es finito, cae a
  multilateración UWB-only; el CSI es advisory y nunca cierra ni suprime una
  alarma. Tests sintéticos; sin transporte en vivo ni driver
  [leído: src/lazarillo.rs y docs/one-repo.md].
  Contrato CSI: las tramas UDP (ADR-018) NO traen boot_id ni tiempo de
  captura validado, así que no se exigen: la identidad/boot/marco entran
  por la asociación explícita desde el lado UWB. La ausencia de CSI nunca
  inhibe una alarma [leído: src/lazarillo.rs].

  SCAN-ROOM: Indoor-UWB/tools/scan-room
  Visor PLY 100% local (three.js 0.180.0 vendored bajo MIT, sin backend ni
  subidas). Paredes y anclas marcadas a mano; zonas sintéticas de hogar y
  pista; genera preview MQTT lazarillo/sim/... pero NUNCA conecta ni envía
  [leído: Indoor-UWB/tools/scan-room/README.md]
        |-- room-walls.json / anchors JSON --> alimentan el simulador
            ("túnel de viento") y la preparación del despliegue real
```

## Los tres usos sobre el mismo montaje

Un solo hardware ESP32 sirve los tres escenarios (decisión del proyecto,
WhatsApp 29-oct-2026). Lo que cambia es la configuración, no la plataforma.

| Uso | Qué aporta cada capa | Estado real |
|---|---|---|
| **Hogar con Home Assistant** | UWB da posición por zonas; CSI da presencia sin tag; el puente HA es simulado y publica en un broker en proceso | Zonas sintéticas `fixtures/home.json` y preview MQTT simulado en scan-room [leído]; no hay flujo MQTT unificado UWB+CSI ni HA real [pendiente]. No afirmar que "todo confluye" en HA: hoy son vías separadas y simuladas |
| **Personas mayores que viven solas** | UWB primario: candidato de caída por z en 0.71 s [medido emu lote 36]; CSI de respiración como PRIORIZADOR (confirmada / por verificar), nunca para suprimir [medido real lotes 37/43]; IMU: experimento separado y desactivado por defecto (ver sección IMU), no ruta de alarmas | Arquitectura propuesta y medida en emu/sim/datasets [leído: `Indoor-UWB/docs/ARQUITECTURA_FUSION.md`]. NO es una alarma médica validada; este HEAD no tiene hardware probado y no hay z_true (el TFG 2025 midió 5/1 sin z fiable) |
| **Pista deportiva indoor** (fútbol sala y similares) | Un solo equipo lleva tags (~4 jugadores en fútbol sala; el portero no lo necesita, decisión del proyecto 29-oct); posición por zonas de pista; CSI no es necesario | Zonas de pista sintéticas `fixtures/court.json`, dimensiones declaradas por el usuario, no reglamentarias [leído: scan-room README] |

## Línea base TFG 2025 (medida)

El TFG original (2025) sí midió hardware real: 5 anclas + 1 tag MakerFabs
ESP32-UWB-DW3000 en una pista de futsal. Es una referencia histórica, no el
estado de este HEAD. Etiquetas: MEDIDO (campaña real), NO PROBADO (sin
medida), CALCULADO (aritmética) y LEÍDO (fuentes externas).

| Métrica | Valor | Etiqueta |
|---|---|---|
| Hardware | 5 anclas + 1 tag; anclas a 1,8-2,0 m | MEDIDO |
| Escenario | Pista de futsal; un solo tag | MEDIDO |
| TDMA | Slot de 40 ms, monotag (25 Hz de slot) | MEDIDO |
| MQTT | 13-18 Hz | MEDIDO |
| Latencia extremo a extremo | 98 ms media / P95 112 ms | MEDIDO |
| Precisión global (x/y) | P95 27,6 cm | MEDIDO |
| Disponibilidad | 97 % | MEDIDO |
| Pérdida | <2 %; 92 % de gaps <50 ms | MEDIDO |
| GDOP | <2,1 | MEDIDO |
| Tolerancia a fallos | Pierde 2 anclas con <20 % de pérdida de precisión | MEDIDO |
| Algoritmo | Trilateración adaptativa + doble Kalman | MEDIDO |
| Autonomía | 9-11 h | NO PROBADO (teórica) |
| Coste | ~70 €/tag; pista 8 anclas + 5 tags = 1.094 € (218,80 €/jugador; 132 €/jugador con 12 tags) | CALCULADO |
| Comparativa EPTS | Kinexon 1.000-1.500 €/jugador + licencia; Catapult 600 €/jugador/año; Second Spectrum >25.000 €/pista | LEÍDO (fuentes externas) |

Límites: un tag, 5 anclas, futsal, sin `z` validada (Nico la reporta poco
fiable), sin CSI y sin multi-tag; no es vivienda ni validación clínica. Esta
línea base no cubre la pregunta del TFM actual (z fiable + UWB+CSI) y no debe
citarse como evidencia del HEAD `22852e00`. No confundir cadencias: el TFG
2025 midió 13-18 Hz MQTT con slot de 40 ms; este HEAD diseña 2 tags x 33 ms
(~15 Hz/tag) y los CSV históricos dan 18,5-19,2 Hz con `NUM_TAGS=2`; el 15 Hz
es diseño/emulador.

## Cadena UWB/CSI actual (2026-12-09)

La tabla describe el HEAD `22852e00` (6 anclas + 1 tag físico, firmware TDMA
de 2 tags), no validado en placa; la línea base medida del TFG 2025 es 5/1
(arriba).

| Pieza | Estado real | Límite |
|---|---|---|
| Tiempo | El tag publica `timestamp_ms` como uptime; `utc_s`/`utc_ms` solo cuando el reloj está sincronizado. El consumidor/servicio ordena por `received_s` (monótono) y usa `wall_s` (epoch, estampado al encolar) para hora del día y alertas; si falta `wall_s`, avisa y cae a `received_s` [leído: `uwb_tag.ino`, `product/lazarillo.py`] | No hay epoch de captura verificado en el dispositivo ni edad de captura demostrada; el epoch del servicio es de recepción |
| CSI | Nodo ESP32 con firmware de captura; el camino real es el paquete UDP de 32 bytes que consume `Product.ingest_udp`; el topic `lazarillo/csi/+/activity` es LEGACY/TEST-ONLY sin productor de firmware [leído: `modules/fusion/README.md`, `service/README.md`] | Advisory y no autenticado; sin identidad de persona, sin boot_id en el cable y sin agregador CSI lite |
| Fusión Rust | `refine_associated` valida tag/boot/frame/edad/valores y llama al solver extraído; si el solver falla o todas las ramas se filtran, devuelve multilateración UWB-only finita [leído: `src/lazarillo.rs`] | Pruebas sintéticas; sin transporte en vivo, sin driver UWB serie/MQTT y sin marco medido |
| Cross-tag | El firmware exige que el report del stage 3 venga del ancla que se está midiendo (`getSenderID()`); hay regresión host/emu E7 [leído: `README` de tests y `test_tag.cpp`] | No probado con RF real en este HEAD; el TFG 2025 midió 5/1 sin multi-tag |
| z | El emulador y los CSV históricos sostienen las cifras de z; `z_bias_analysis.py`, `battery_z.py` y el banco de escenarios son herramientas de análisis/calibración [leído: `Indoor-UWB/tests/sim/`] | No hay `z_true` ni medida de z en placa en este HEAD; la altura sigue siendo el eje débil y Nico la reporta poco fiable ya en el TFG 2025 |
| MQTT / servicio | El tag publica MQTT anónimo en el prototipo; el servicio vivo solo acepta loopback/broker simulado, QoS0, sin auth/TLS/ACL [leído: `service/README.md`] | No hay broker real, HA real ni despliegue seguro; cualquier apertura a red es la brecha 3 |

## IMU opcional (experimento separado, desactivado por defecto)

- No hay IMU físico, driver ni fusión en vivo: `OPTIONAL_DESIGN_ONLY` en
  `components.json`, y el adaptador Rust no acepta IMU hasta que exista un
  contrato probado de forma independiente [leído: components.json,
  `Indoor-UWB/modules/csi/fusion/range-constraint/src/lazarillo.rs`].
- Se audita como experimento separado y desactivado por defecto, NO como
  ruta de alarmas. La línea base UWB-only nunca se suprime ni se sustituye
  por IMU o CSI [leído: docs/one-repo.md].
- La rama `15-implementar-imu` del TFG no se importó a este repo
  [leído: README raíz, "Alcance de la importación"].
- Exploración solo simulada: `Indoor-UWB/tests/sim/imu_fall_rules_sim.py` e
  `imu_shimfall_explore.py` (dataset público ShimFall, Zenodo 3901285,
  CC BY-NC-ND 4.0, no redistribuido en el repo) [leído].
- Un futuro contrato IMU exigiría tag_id, boot_id, timestamp monótono,
  marco/orientación, unidades de aceleración y calibración; un IMU ausente
  o viejo nunca puede convertirse en evidencia de movimiento cero
  [leído: docs/one-repo.md].
- La propuesta histórica de fusión (IMU como alarma candidata más rápida,
  sin distinguir "tag soltado" de "persona caída") queda en
  `Indoor-UWB/docs/ARQUITECTURA_FUSION.md` como diseño medido en sim,
  no como capacidad integrada.

## Capas de prueba de este HEAD (host, emulación y simulación)

Ninguna capa de esta sección usa hardware de esta evolución; la campaña
física del TFG 2025 (5/1) se resume arriba.

| Capa | Dónde | Qué prueba | Límite |
|---|---|---|---|
| Host | `Indoor-UWB/tests/host/` | Código real del sketch extraído verbatim y compilado con g++ y mocks Arduino | Mocks; no prueba SPI, radio ni tiempos [leído: tests/README.md] |
| Emulador DW3000 | `Indoor-UWB/tests/host/emu/` | Firmware real del tag contra un DW3000 emulado con canal simulado | Canal simulado, aunque el ruido se calibre con CSV reales |
| Simulación Python | `Indoor-UWB/tests/sim/` | "Túnel de viento": Monte Carlo, CRLB, calibración desde CSV, autocalibración de anclas, IMU/baro y análisis de z | Simulado; la fidelidad global del 95% NO está medida [leído: FIDELIDAD_TUNEL.md] |
| Replay | `Indoor-UWB/tests/replay/` | CSV históricos reales por el pipeline, regresión golden | Reejecutar datos viejos no es una prueba nueva en hardware |
| Web UI | `Indoor-UWB/tests/host/webui/` | Invariantes de la web del tag con Node 22 | Navegador contra mocks |
| Crate de fusión + adaptador | `Indoor-UWB/modules/csi/fusion/range-constraint/` | 22 tests Rust del solver extraído y del adaptador `lazarillo`; el total Rust del repo es 131 (22 solver + 109 vendored vitals) | Sintéticos; sin transporte en vivo ni driver |
| Compilación ESP32 | `Indoor-UWB/tests/build/` | Tag y anchor compilan para ESP32 WROVER (core 2.0.17) | Compilar no verifica radio, coexistencia ni tiempos en placa |
| Entrada común | `scripts/test_lazarillo.sh` | `quick`: alertas, seguridad, captura, IMU, cir-quality, anchor-matrix, Kalman, vitals, scan-room, MQTT, crate Rust, servicio, tuning, product-ui, product, installer y consumidor de fusión; `full`: + contratos, host, run_all, webui, navegador y núcleo CSI con cJSON 1.7.19 fijado; `esp32`: solo compilación | Host/compilación no son prueba en placa [leído: scripts/test_lazarillo.sh] |
| CI | `.github/workflows/` | Existen 4 workflows: `ci.yml`, `android-tests.yml`, `ios-build.yml`, `supabase-tests.yml` | GitHub Actions está en `startup_failure` desde el 8-dic-2026: 0 jobs y 0 check-runs en `22852e00`; el último run con éxito es del 31-oct-2026. No hay `host-tests.yml` [medido: gh run list / check-runs] |

## Qué está integrado hoy y qué no

Integrado:
- Repo único con los historiales de ambos orígenes intactos; el árbol
  paralelo `RuView/` se retiró y su procedencia queda en
  `Indoor-UWB/modules/csi/provenance` [leído].
- Selección CSI y crate de fusión dentro de `Indoor-UWB/modules/csi`
  (PR #151), con el adaptador Rust `lazarillo`: observaciones UWB tipadas
  al solver extraído, validando identidad/boot/marco/antigüedad; tests
  sintéticos y fallback UWB-only [leído: docs/one-repo.md].
- Entrada común de pruebas `scripts/test_lazarillo.sh` (quick/full/esp32) y
  manifiesto de componentes `components.json` [leído].
- Consumidor host `Indoor-UWB/modules/fusion/consumer.py` y servicio local
  loopback con paridad replay/vivo, ticks, backpressure y timers
  [leído: `modules/fusion/README.md`, `service/README.md`].
- Producto offline `Indoor-UWB/product/lazarillo.py` con una configuración
  única, y panel HTTP loopback con roles y ack [leído: `product/README.md`].
- Scan-room con zonas sintéticas de los tres usos y validación con un PLY
  real licenciado (no iPhone) [leído: tools/scan-room/evidence/SOURCE.md].
- Apps LazarilloOS Android/iOS y Supabase 001-016 (ver sección siguiente),
  con avisos simulados y sin canal real.
- 4 workflows de CI versionados, aunque no operativos a esta fecha.

Pendiente:
- CI operativa: los 4 workflows no arrancan desde el 8-dic-2026; no hay
  checks en el HEAD.
- Agregador CSI lite y flujo MQTT unificado UWB + CSI hacia Home Assistant;
  hoy el CSI real es UDP advisory y HA solo está simulado.
- Transporte en vivo hacia el crate (UART/MQTT real), asociación
  persona-CSI, certificación de la geometría de anclas y driver IMU
  [leído: docs/one-repo.md].
- Hardware de esta evolución: placas no compradas; sin validación de radio,
  SPI, coexistencia WiFi/UWB, z_true, calibración de anclas ni fusión UWB+CSI
  en placa. El TFG 2025 sí midió 5/1 (P95 27,6 cm, sin z fiable ni CSI).
- Broker/HA reales y despliegue seguro: MQTT anónimo, servicio loopback
  QoS0 sin auth/TLS/ACL.
- Canal real de avisos a personas, push, teleasistencia y 112; hoy todo es
  cola/etiqueta simulada y el 112 está apagado por defecto.
- Validación clínica y legal; la licencia del TFM sigue pendiente de Nico
  [leído: docs/TFM-PLAN.md].
- Oferta de fuente GPLv3 válida si se distribuyen binarios del firmware:
  el aviso actual apunta a un repositorio privado [leído: `LICENSE`,
  `Indoor-UWB/firmware/NOTICE-GPLv3.md`; verificado con `gh repo view`].

## Apps LazarilloOS y Supabase (2026-12-09)

| Pieza | Qué incluye | Evidencia / estado |
|---|---|---|
| `apps/lazarilloos/` (Android del mayor) | Kiosk/Device Owner, SOS con cancelación, candidato de caída, teleasistencia como etiqueta, geofence, BUS/EMTUSA, fotos de contactos, perfiles, escudo anti-estafa y motor de alertas local | 228 `@Test` Java; sin dispositivo real; avisos simulados sin push [reportado 2026-12-09] |
| `apps/familia-android/` | Estado, avisos, contactos, recordatorios, paradas de bus, subida de fotos y perfiles | 46 `@Test` Java; sin dispositivo real [reportado 2026-12-09] |
| `apps/familia-ios/` | App iPhone de la familia con la misma nube por diseño | 6 XCTest; no compilada ni ejecutada aquí (sin toolchain Swift) [leído] |
| `supabase/` | 16 migraciones (001-016), 12 tests SQL, RLS multi-familia, Storage de fotos y Edge Function `emtusa-bus` | Ensayo local 001-016 verde; sin despliegue real ni credenciales verificadas [reportado 2026-12-09] |

Las apps no cambian la regla de seguridad: ningún aviso llega a personas
reales mientras el canal siga siendo la cola simulada. El 112 sigue opt-in,
apagado por defecto y simulado; la teleasistencia es una etiqueta simbólica
del último escalón, nunca una llamada automática al centro.

## Verificación local y conteos (2026-12-09)

| Comprobación | Resultado |
|---|---|
| HEAD | `22852e00` (2026-12-09) |
| Ficheros rastreados | 1.125 con `git ls-files`; 1.191 en disco excluyendo `.git` [medido] |
| Java | 274 `@Test` (228 app del mayor + 46 Familia Android) [medido] |
| iOS | 6 XCTest en `apps/familia-ios/Tests/`; no ejecutados [leído] |
| Python | 635 funciones `def test_` [medido] |
| Rust | 131 `#[test]` (22 solver + 109 vendored vitals) [medido] |
| SQL | 16 migraciones 001-016 y 12 ficheros de test SQL [medido] |
| Escáner de secretos | 0 hallazgos [reportado 2026-12-09] |
| Supabase | 001-016 verde en el ensayo local [reportado 2026-12-09] |
| Suites locales | tools 13, installer 23, eldercare 29 y service 27 [reportado 2026-12-09] |
| Product | 16/17; el test de permisos 0600 no es fiable en Windows [reportado 2026-12-09] |
| CI | 4 workflows, `startup_failure`, 0 jobs/checks; último éxito 31-oct-2026 [medido] |

## Actualización 2026-12-09 (22852e00)

El consumidor host de `Indoor-UWB/modules/fusion` lee el JSON real de estado
UWB del firmware y el paquete UDP edge-vitals, rechaza estados inválidos,
viejos o reordenados y mantiene `UWB_ONLY_CSI_ADVISORY` cuando faltan
edades/sigmas por rango y marco medido. No infiere posición ni persona a
partir de actividad. El servicio local reutiliza la misma tubería con
transporte único, paridad replay/vivo, ticks y timers, pero sigue siendo
loopback QoS0 sin auth/TLS. El producto offline usa una configuración única
que incluye service y alerts; sus destinatarios son etiquetas simbólicas y
la cola es simulada.

Las apps y Supabase añaden el producto LazarilloOS: 16 migraciones, perfiles,
fotos, BUS/EMTUSA y un lector de avisos en Familia Android. Nada de eso
convierte la cadena en un servicio real: no hay hardware de esta evolución
validado, push, canal autorizado, HA real ni validación clínica. La CI sigue
caída; los resultados locales son la única evidencia de esta fecha. El TFG
2025 sí midió 5/1, pero no cubre z, CSI ni este producto.
