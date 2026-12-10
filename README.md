# Lazarillo / LazarilloOS

Repositorio privado de investigación, **no un producto validado**. Reúne dos
trabajos sobre el mismo árbol: LazarilloOS (apps Android/iOS para el mayor y su
familia, más Supabase) y el núcleo indoor UWB + WiFi CSI del TFM. El TFG 2025 sí
midió un montaje UWB real de 5 anclas + 1 tag en futsal; el HEAD actual (6
anclas/1 tag, firmware de 2 tags y CSI) **no está validado en placa**. No hay
validación clínica y **todo aviso a personas es SIMULADO**.

Estado: `main` en `22852e00`, 2026-12-09. La foto de estado con evidencia y
huecos está en [docs/ESTADO-2026-12.md](docs/ESTADO-2026-12.md); la hoja de ruta
en [docs/ROADMAP.md](docs/ROADMAP.md).

| Pregunta | Respuesta a 2026-12-09 |
|---|---|
| ¿Qué es? | Investigación y prototipo de accesibilidad + familia sobre Android barato, con un núcleo UWB/CSI de TFM |
| ¿Está validado? | El TFG 2025 midió 5 anclas/1 tag en hardware real (futsal); el HEAD actual 6 anclas/1 tag + firmware 2 tags + CSI no está validado en placa. Sin móvil real, sin Supabase/EMTUSA reales y sin validación clínica |
| ¿Avisa a personas? | No. Cola local + registro en Supabase; sin FCM, SMS ni llamada automática, sin acuse ni resolución |
| ¿La CI está verde? | No. GitHub Actions lleva desde el 8-dic en `startup_failure`/BuildFailed (0 jobs) y no hay checks en PRs |
| ¿Qué evidencia hay? | TFG 2025 medido en hardware real (5 anclas/1 tag, futsal); verificación local del 9-dic: escáner de secretos, Supabase 001-016 en PostgreSQL 16 Docker, suites Python y conteos de tests |

## Evidencia real del TFG (2025)

El TFG 2025 se midió en hardware real, en futsal, con **5 anclas y 1 tag
MakerFabs ESP32-UWB-DW3000**. No es el estado del HEAD actual: el repo ha
evolucionado a 6 anclas/1 tag (7 placas) y un firmware de 2 tags TDMA 33 ms
(~15 Hz/tag de diseño), **no validado en placa**. No confundir ambas líneas.

| Métrica | Resultado | Etiqueta / alcance |
|---|---|---|
| Montaje | 5 anclas + 1 tag MakerFabs ESP32-UWB-DW3000 | MEDIDO en hardware real, futsal |
| TDMA | 40 ms monotag (slot de 25 Hz) | MEDIDO |
| MQTT | 13-18 Hz | MEDIDO |
| Latencia extremo a extremo | 98 ms de media; P95 112 ms | MEDIDO |
| Precisión global | P95 27,6 cm | MEDIDO |
| Disponibilidad | 97 % | MEDIDO |
| Pérdida de paquetes | <2 %; 92 % de los gaps <50 ms | MEDIDO |
| GDOP | <2,1 | MEDIDO |
| Altura de anclas | 1,8-2,0 m | MEDIDO |
| Tolerancia a pérdida de anclas | Pierde 2 anclas con <20 % de degradación de precisión | MEDIDO |
| Algoritmo | Trilateración adaptativa + doble Kalman | MEDIDO |
| Autonomía | 9-11 h | **NO PROBADO**; cálculo teórico, no medido |
| Coste | ~70 €/tag; pista completa de 8 anclas + 5 tags = 1.094 € (218,80 €/jugador; 132 €/jugador con 12 tags) | Estimación de materiales |

Límites del TFG: un solo tag, 5 anclas, futsal, sin `z` validada (Nico reporta
`z` poco fiable), sin CSI y sin multi-tag. El HEAD actual (6 anclas/1 tag + firmware 2 tags +
CSI) es otra línea y **NO ESTÁ VALIDADO en placa**. Pregunta, experimentos
E1/E3c/E4/E5 y límites en [docs/TFM-PLAN.md](docs/TFM-PLAN.md).

## Qué hay implementado

| Área | Implementado | Evidencia / límite |
|---|---|---|
| App del mayor (Android) | Kiosk/Device Owner, SOS con cancelación y recreación, detección de caídas como CANDIDATO, teleasistencia como etiqueta, alarma en llamada, geocerca, ficha BUS + `BusActivity`, fotos de contacto, perfiles Esencial/Medio/Avanzado, escudo anti-estafa, alarmas de medicina | 228 `@Test` definidos; **NO PROBADO** en móvil real; avisos SIMULADOS |
| App Familia (Android) | Vinculación, estado, contactos, medicinas, avisos, bus, fotos, Keystore | 46 `@Test` definidos; **NO PROBADO** en móvil real; sin push/FCM |
| App Familia (iOS) | Descubrimiento de mayores, Avisos, Keychain, mismas pantallas por diseño | **SIN COMPILAR** aquí (sin Xcode); 6 XCTest escritos y no ejecutados |
| Supabase | 16 migraciones (001-016), Auth + RLS, device por mayor (011), invitaciones 128-bit/caducidad/cuotas (012), storage privado de fotos (013), bus EMTUSA (014), seguridad/ack/GDPR (015), alta multi-familia (016), log de alertas (006) | MEDIDO en PostgreSQL 16 Docker; **NO PROBADO** contra un Supabase real |
| Núcleo indoor | Firmware UWB tag/ancla, replay, emulador, CSI ESP32, solver Rust de fusión, entrada de producto offline, servicio local loopback, seguridad local | TFG 2025: 5 anclas/1 tag MEDIDO en hardware real; cadena del HEAD (6 anclas/1 tag + firmware 2 tags + CSI): MEDIDO en host/emulador/simulación, **NO PROBADO** en placas; sin `z_true` ni fusión UWB+CSI real en el HEAD |
| Seguridad | Escáner de secretos, auth por tokens, ACL MQTT de diseño, SBOM/checksums | Escáner local 0 hallazgos; tests host MEDIDOS; Mosquitto/TLS/ACL reales **NO PROBADOS** |

## Qué es SIMULADO

| Área | Qué se simula hoy | Límite honesto |
|---|---|---|
| Avisos a personas | Cola local `AlertEngine.SimulatedQueue` y subida del log a `elder_alert_messages` | No hay canal real, ni acuse, ni resolución; la familia solo lee |
| Caídas | Detector del móvil como CANDIDATO; umbrales sintéticos | Sin caídas reales ni validación clínica; falsos positivos/negativos esperables |
| 112 y teleasistencia | Etiquetas simbólicas; el 112 está apagado por defecto | Verificación legal pendiente; no hay llamada automática |
| Pulsera BLE | `SimulatedBandBridge`; `BleBandBridge` es solo compilable | Sin hardware ni firmware de pulsera; nada la instancia por defecto |
| BUS EMTUSA | La Edge Function responde datos simulados si faltan secrets | No probada contra EMTUSA real ni desplegada |
| UWB/CSI | Emulador, simulador y datasets históricos en el HEAD actual | El TFG 2025 sí hizo una captura real 5/1; el emulador no sustituye una captura real en la misma sala ni una instalación |
| Producto offline | Configuración y replay sintéticos | No publica en MQTT real, no avisa a nadie y no es un servicio instalado |

## Qué NO está probado

- Hardware del HEAD actual (6 anclas/1 tag + firmware 2 tags + CSI): radio, SPI, coexistencia
  WiFi, temporización y calibración de antena. El TFG 2025 sí midió 5 anclas/1
  tag, pero la altura `z` sigue sin `z_true` ni captura real con verdad.
- Fusión UWB + CSI real: el solver solo se ejecuta con rangos sintéticos; el
  firmware no emite esos campos.
- Móvil Android real, ROM/OEM, Device Owner, rol SMS, ADB desactivado y
  resistencia a escapes del kiosk.
- Supabase real: Auth/GoTrue, RLS desplegada, Storage y Edge Function EMTUSA.
- iOS: compilación, tests y flujo completo.
- CI remota: los 4 workflows están escritos, pero no ejecutan jobs desde el
  8-dic; no hay checks en PRs.
- Validación clínica, legal del 112 y canal de aviso autorizado.
- Borrado de cuenta/GDPR completo y carreras de concurrencia del motor.

## Novedades recientes

| Cambio | Estado |
|---|---|
| 011: device por mayor, no por familia | Implementado; MEDIDO en SQL local |
| 012: invitaciones de 128 bits, rotación, caducidad, cuotas, rate limit | Implementado; límites conocidos (solo cuenta éxitos) |
| 013: fotos de contacto en bucket privado + sync al kiosk | Implementado; probado con Storage simulado |
| 014: paradas de bus EMTUSA y Edge Function | Implementado; modo SIMULADO sin secrets |
| SOS: cancelación con doble toque y recreación tras cancelar | Implementado; tests host |
| Kiosk: fotos de contacto y escalado de imagen | Implementado; sin móvil real |
| Perfiles, escudo anti-estafa, alarmas de medicina, geocerca | Implementado; tests host, avisos SIMULADO |
| iOS: descubrimiento, Avisos y Keychain | Escrito; SIN COMPILAR |
| Cadena UWB offline + CSI advisory + solver Rust | MEDIDO en host/simulación; sin hardware del HEAD (el TFG 2025 sí midió UWB 5/1) |
| CI: 4 workflows (`ci`, `android-tests`, `ios-build`, `supabase-tests`) | Definidos; **NO VERDE**, 0 jobs desde el 8-dic |

## Arquitectura en 10 líneas

1. `apps/lazarilloos/`: app Android del mayor, kiosk/Device Owner y motor de alertas local.
2. `apps/familia-android/` y `apps/familia-ios/`: apps de la familia sobre la misma nube.
3. `supabase/`: Auth, RLS multi-familia, telemetría, avisos, fotos, bus y Edge Functions.
4. El móvil del mayor sincroniza con Supabase y mantiene una cola local de avisos.
5. `Indoor-UWB/firmware/`: tag y anclas DW3000; MQTT/CSV; el TFG 2025 midió 5/1, el HEAD (6 anclas/1 tag, firmware 2 tags) sigue sin validación en placa.
6. `Indoor-UWB/modules/csi/`: nodo CSI ESP32, vitales, crate de fusión y solver Rust.
7. `Indoor-UWB/product/`: entrada offline que encadena consumidor, zonas, eldercare y alertas.
8. `Indoor-UWB/service/`: servicio local loopback con paridad replay/vivo y panel HTTP.
9. `Indoor-UWB/security/`: tokens, escáner de secretos, ACL MQTT de diseño y SBOM.
10. `scripts/` y `.github/workflows/`: banco común y CI definida; la CI remota no está verde.

La regla se mantiene: UWB aporta posición; CSI es advisory y **nunca** suprime
ni cierra una alarma; una caída no se infiere, solo se registra lo que declara
la fuente. El móvil puede funcionar sin el servidor, pero hoy el aviso a
personas no sale de la cola simulada.

## Inicio rápido

Requisitos para el banco local: bash, Python 3, Node 22, g++ C++17, Rust/cargo,
Java 17 y Android SDK (build-tools 35, plataforma 36) para las apps. El replay
completo añade NumPy/pandas/SciPy/scikit-learn/Matplotlib; el núcleo CSI exige
`CJSON_DIR` fijado a cJSON 1.7.19.

```bash
# 1. Producto offline con la configuración de ejemplo (no avisa a nadie)
python3 Indoor-UWB/product/lazarillo.py \
  --config Indoor-UWB/product/config.sim.json \
  --input Indoor-UWB/product/examples/demo.jsonl

# 2. Banco rápido del núcleo indoor
bash scripts/test_lazarillo.sh quick

# 3. Tests host de las apps Android (no requieren emulador)
export ANDROID_SDK_ROOT=/ruta/al/android-sdk
bash apps/lazarilloos/tests/run.sh
bash apps/familia-android/tests/run.sh

# 4. Migraciones 001-016 + tests RLS en PostgreSQL local
bash supabase/tests/run_local_tests.sh
```

El provisionado del móvil usa un único `apps/lazarilloos/.env` (copiar
`.env.example`), `apps/lazarilloos/build.sh` y `apps/lazarilloos/scripts/provision_phone.sh`.
El detalle está en [INTEGRACION.md](INTEGRACION.md). **No se ha ejecutado en un
móvil real en esta verificación.**

iOS: `cd apps/familia-ios && xcodegen generate` y el `xcodebuild ... test` de
`.github/workflows/ios-build.yml`; **no ejecutado aquí** (sin Xcode).

## Tests y verificación

| Banco | Conteo / resultado | Alcance |
|---|---|---|
| Java `@Test` | 274: 228 app del mayor + 46 Familia Android | Conteo estático MEDIDO; no reejecutados aquí |
| XCTest iOS | 6 | Escritos; NO ejecutados (sin Xcode) |
| Python | 635 funciones `test_` | Conteo estático; subconjuntos ejecutados abajo |
| Rust | 131 `#[test]`: 22 solver + 109 crate `vitals` | Conteo estático; no reejecutados aquí |
| SQL | 12 ficheros de test; migraciones 001-016 | PostgreSQL 16 Docker: ALL GREEN |
| Escáner de secretos | 0 hallazgos | Heurístico; no prueba ausencia total |
| `tools` / `installer` / `eldercare` / `service` | 13/13, 23/23, 29/29, 27/27 | Ejecución local del 9-dic |
| `product` | 16/17 | Fallo preexistente de permisos POSIX 0600 en Windows, no lógica de producto |
| `wind_tunnel` / `houses` | 6/6 y 5/5 | Simulación y layouts sintéticos; ejecutados localmente |

Android, iOS y Rust **no se ejecutaron en esta verificación**. Un PASS es
evidencia local con alcance declarado, no fidelidad global ni garantía médica.

**CI remota:** hay 4 workflows en `.github/workflows/`, pero desde el 8-dic
GitHub Actions está en `startup_failure`/BuildFailed con 0 jobs; no hay checks
en PRs. El último run real con éxito conocido es del 31-oct-2026. Este README
no afirma CI verde.

## Propuesta de producto (v2, 8-dic-2026)

Propuesta del autor, no el estado del repositorio. Hoy existen como código la
app del móvil, las apps de familia y la nube; la pastilla, las balizas, el radar,
la tablet, el hub, la voz y el 112 son **DISEÑO**. Se organiza en tres piezas:

| Pieza | Contenido | Estado hoy |
|---|---|---|
| 1. Móvil Android kiosco LazarilloOS | App del mayor (perfiles, botón AYUDA), apps de familia y nube Supabase | Implementado como código; perfiles implementados; 274 `@Test` definidos; **NO PROBADO** en móvil real; avisos SIMULADOS; sin Supabase real |
| 2. Pastilla wearable | SOS, LSM6DSOX, BMP390, DW3000, vibración/pitido, carga magnética; caída por impacto + caída de altura >60 cm + posición tumbada; pre-alarma de 25 s | **DISEÑO**; no hay hardware construido |
| 3. Casa | 3-5 balizas UWB, radar de presencia en baño/dormitorio, sensores de puerta, tablet de 10" fija/hub, altavoz opcional | **DISEÑO**; no hay hardware construido |

La app de familia con cascada y “Me encargo” forma parte de la propuesta; en
este HEAD la cascada y “Me encargo” no están implementados y quedan como
**DISEÑO**. Las apps actuales cubren vinculación, estado, avisos, medicinas, bus
y fotos.

| Fase | Objetivo | Etiqueta |
|---|---|---|
| 0 | Medir la placa actual (6 anclas/1 tag + firmware 2 tags) | **NO PROBADO** |
| 1 | Alcance UWB en vivienda | **DISEÑO** |
| 2 | Posición 3D + barómetro | **DISEÑO** |
| 3 | Pastilla y fiabilidad (caída, batería, carga) | **DISEÑO** |
| 4 | Piloto familiar | **DISEÑO**; no se ha probado con ningún mayor |
| 5 | Exterior y 112 | **DISEÑO**; 112 automático apagado hasta esta fase |

| Concepto | Importe | Nota |
|---|---|---|
| Materiales del prototipo | ~96 € mínimo / ~499 € recomendado / ~609 € completo | No es precio de venta; +35 % de envío/IVA estimado |
| Tablet | ~100 € o reutilizada | Pieza de la casa; puede comprarse o reutilizarse |
| SIM de respaldo | 12 €/10 años | Estimación de la propuesta |

| Referencia | Coste | Lectura |
|---|---|---|
| Teleasistencia pública en Asturias | 196,56 €/año de servicio; el usuario aporta 21,71 €/año | Servicio con central; no equivale a Lazarillo |
| Durcal | 24,90 €/mes | Teleasistencia privada |
| SICOR | 1.434 €/5 años | Referencia de coste a cinco años |

Límites de la propuesta: **no hay central 24 h**, no es producto sanitario y no
sustituye al 112; el 112 automático está apagado hasta la Fase 5. Privacidad:
sin zonas privadas, sin pausa, sin registro de quién consulta la posición,
consentimiento solo en el alta y enfoque local-first. No se ha probado con
ningún mayor ni hay hardware construido. La propuesta del 8-dic decía 61/61
tests y perfiles “en diseño”; el HEAD actual tiene 274 `@Test` definidos y
perfiles implementados. Mercado en [docs/MERCADO.md](docs/MERCADO.md), fases y
criterios de salida en [docs/ROADMAP.md](docs/ROADMAP.md), y experimentos en
[docs/TFM-PLAN.md](docs/TFM-PLAN.md).

## Producto físico, túnel, salud y 112

El producto físico (pastilla, balizas y soportes) y su banco de pruebas están
en **DISEÑO**: no hay hardware de la v2 construido ni validado. El túnel parte
del software existente (emulador con firmware real, simulador y RF), añade casas
sintéticas y un futuro banco HIL, y separa siempre MEDIDO, SIMULADO y DISEÑO. La salud se limita a bienestar y bajo riesgo mientras no haya
validación clínica: la pastilla v2 no lleva PPG/ECG y no mide FC, SpO2, PA ni
apnea. El 112 no se llama solo: una app Android normal solo puede abrir el
marcador; el auto-112 queda para la Fase 6 con acuerdo, legal y seguro.

- [Producto físico y hardware 3D](hardware/): CAD paramétrico, BOM, impresión, montaje, ensayos, antena, IP67 y certificación (diseño de referencia, sin prototipo construido).
- [Túnel de viento](docs/TUNEL_VIENTO.md): diseño software + HIL, matriz de experimentos y criterios de salida; consume las [casas sintéticas](Indoor-UWB/tests/sim/houses/) (3 pisos españoles CC0, schema y validador; tests locales).
- [Salud](docs/SALUD.md): métricas, evidencia, riesgo regulatorio y qué medir ahora.
- [Emergencias 112](docs/EMERGENCIAS-112.md): límites de Android, flujo seguro, cascada y auto-112 de Fase 6.

## Mercado y posicionamiento

El análisis de mercado vive en [docs/MERCADO.md](docs/MERCADO.md), con fuentes
citadas; no es una encuesta propia. Resumen: la teleasistencia en España se
estima en ~260 M€ y ~1,365 M usuarios (2025); el conjunto del sector
(teleasistencia + ayuda a domicilio) es ~92 % público, y la teleasistencia
privada ronda 20-40 €/mes.

LazarilloOS **no debe posicionarse como teleasistencia**. La propuesta honesta
es una capa de accesibilidad y conexión familiar sobre Android barato, con el
TFM UWB/CSI como foso técnico a largo plazo. Existe una app “Lazarillo” de
Lazarillo LLC y riesgo de confusión de marca; no se ha verificado un registro
en fuentes abiertas, lo que no prueba que no exista. La decisión y el alcance
están en [docs/MARCA.md](docs/MARCA.md).

## Roadmap

Prioridades, esfuerzo/impacto y criterios de salida en
[docs/ROADMAP.md](docs/ROADMAP.md). Sin fechas inventadas. Los P0 de producto
son: canal real de aviso con acuse/resolución, PIN/provisionado sin nube,
rol SMS garantizado o degradado honesto, SOS que sobreviva a salir de pantalla
y CI que vuelva a ejecutar checks. Los P0 del TFM son medir el hardware del
HEAD, `z_true` y fusión UWB+CSI medida; el TFG 2025 ya midió UWB 5/1 en futsal.

## Estructura

| Ruta | Qué es | Estado |
|---|---|---|
| `apps/lazarilloos/` | App Android del mayor (kiosk, SOS, alertas, bus, fotos) | Implementada; tests host; sin móvil real |
| `apps/familia-android/` | App Familia Android | Implementada; tests host; sin móvil real |
| `apps/familia-ios/` | App Familia iOS | Escrita; SIN COMPILAR |
| `supabase/` | Migraciones 001-016, tests SQL y Edge Function EMTUSA | MEDIDO local; sin Supabase real |
| `Indoor-UWB/firmware/` | Tag y anclas DW3000 | Host/emulador; placas del HEAD sin validar (TFG 2025: 5/1 medido) |
| `Indoor-UWB/modules/csi/` | Nodo CSI, vitales y fusión Rust | Host/simulación; sin captura real |
| `Indoor-UWB/product/` | Entrada offline integrada | MEDIDO host; datos sintéticos |
| `Indoor-UWB/service/` | Servicio local loopback | MEDIDO host; no desplegado |
| `Indoor-UWB/security/` | Auth, secretos, ACL, SBOM | Tests host; broker real no probado |
| `docs/` | Estado, roadmap, arquitectura, seguridad, TFM | Documento vivo |
| `scripts/` | `test_lazarillo.sh` y utilidades | Banco local |
| `.github/workflows/` | CI de hosting | Definida pero no verde |

## Documentación

| Documento | Contenido |
|---|---|
| [Estado 2026-12](docs/ESTADO-2026-12.md) | Auditoría con evidencia, TFG medido, propuesta v2, módulos y huecos P0/P1/P2 |
| [Roadmap](docs/ROADMAP.md) | Prioridades, esfuerzo/impacto, fases de producto v2 y criterios de salida, sin fechas |
| [Mercado](docs/MERCADO.md) | Análisis de mercado y posicionamiento, con fuentes citadas |
| [Seguridad](docs/SEGURIDAD.md) | Amenazas, auth, secretos, broker y política de releases |
| [Estado del producto](docs/PRODUCTO_ESTADO.md) | Mapa de módulos y huecos del producto |
| [Arquitectura](docs/ARQUITECTURA.md) | Cómo encajan UWB, CSI, fusión y los tres usos |
| [Arquitectura LazarilloOS](docs/ARQUITECTURA-LAZARILLOOS.md) | Apps, Supabase y flujo de una alerta simulada |
| [Integración](INTEGRACION.md) | Diario de integración y provisionado |
| [Instalación sin ordenador](docs/INSTALACION-SIN-ORDENADOR.md) | Flujo real con ADB y comparativa de vías sin PC (sideload, Play, QR, EMM/ROM) |
| [QR provisioning](docs/QR-PROVISIONING.md) | Payload de Device Owner, DPC y lo que falta; no está implementado ni probado |
| [Marca](docs/MARCA.md) | LazarilloOS y riesgo de marca |
| [Plan del TFM](docs/TFM-PLAN.md) | Pregunta, experimentos E1-E6 y límites |
| [Túnel de viento](docs/TUNEL_VIENTO.md) | Diseño software + HIL, casas sintéticas, matriz de experimentos y criterios de salida |
| [Salud](docs/SALUD.md) | Métricas de bienestar frente a MDR, evidencia y límites |
| [Emergencias 112](docs/EMERGENCIAS-112.md) | Límites de Android, flujo seguro, cascada y auto-112 de Fase 6 |
| [Resumen de validación](Indoor-UWB/docs/RESUMEN_VALIDACION.md) | Qué está medido, simulado y pendiente en el núcleo indoor |
| [Guía de arranque](docs/GUIA_ARRANQUE.md) | Dependencias y banco sin hardware |
| [Mapa de módulos](docs/MAPA_MODULOS.md) | Cada directorio: qué es, procedencia, licencia y estado de validación |

Si un documento histórico contradice a `ESTADO-2026-12.md`, prevalece el estado
fechado y con evidencia de este último.

## Licencias y marca

- **Apps LazarilloOS**: copia MIT de `repositorio de origen (ver NOTICE)` con mejoras
  propias; licencia y atribución en `LICENSE.apps`.
- **DW3000** (`Indoor-UWB/DW3000/`): GPLv3. Cualquier firmware derivado que la
  enlace queda sujeto a GPLv3.
- **CSI**: selección derivada de RuView (MIT); `LICENSE` y `NOTICE` se
  conservan en `Indoor-UWB/modules/csi/provenance/`.
- **Resto del repo**: sin licencia explícita; tratar como “todos los derechos
  reservados” del autor. La licencia del TFM sigue pendiente de decisión.
- **Marca**: el producto visible se llama LazarilloOS; los identificadores
  internos `org.lazarillo.*` no se renombran. Riesgo de marca de Lazarillo LLC
  documentado en [docs/MARCA.md](docs/MARCA.md).

No hay submódulos ni árbol RuView paralelo: la procedencia y los avisos se
conservan, y el manifiesto vigente es `components.json`.
