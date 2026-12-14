<div align="center">

# Lazarillo

### Cuidar en casa sin convertir la casa en un hospital

**Producto completo de cuidado domiciliario para personas mayores que viven solas:**<br>
localización indoor sin cámaras, móvil simplificado, apps de familia y nube segura por familia.

[![Estado](https://img.shields.io/badge/estado-piloto_en_validaci%C3%B3n-14705f)](#estado-y-evidencia)
[![Sin cámaras](https://img.shields.io/badge/privacidad-sin_c%C3%A1maras-123c36)](#seguridad-y-privacidad)
[![ESP32 UWB CSI](https://img.shields.io/badge/hardware-ESP32_%C2%B7_UWB_DW3000_%C2%B7_Wi--Fi_CSI-f2a541)](#1-lazarillo-localización-indoor-y-sensores)
[![Android e iOS](https://img.shields.io/badge/apps-Android_%C2%B7_iOS-2e9b7f)](#2-lazarilloos-sistema-del-mayor-y-apps-de-familia)
[![Licencias](https://img.shields.io/badge/licencias-mapa_por_componente-496b65)](LICENSE)

[Producto](#el-producto-completo) · [Capturas](#así-se-ve) · [Evidencia](#estado-y-evidencia) ·
[Inicio rápido](#inicio-rápido-banco-local-sin-hardware) · [Documentación](#documentación) ·
[Contribuir](CONTRIBUTING.md) · [English](README.en.md)

![Lazarillo: vivienda con anclas ESP32 y tag UWB, móvil simplificado LazarilloOS y app de familia](docs/assets/lazarillo-hero.svg)

</div>

> **En una frase:** anclas ESP32 con UWB DW3000 y Wi-Fi CSI ayudan a saber
> en qué habitación está la persona sin cámaras; lleva un **tag** —un
> colgante pequeño— y tiene un móvil simplificado para llamar, seguir sus
> medicinas y pedir ayuda; la familia acompaña desde su app. Todo conectado.

## El producto completo

| Pieza | Qué hace por la persona | Qué hay en este repo |
|---|---|---|
| **Casa sin cámaras** | Localización por habitación y contexto de actividad sin grabar imagen | Anclas y tag ESP32/DW3000, nodo Wi-Fi CSI, sensores IMU, solver de fusión y túnel de viento |
| **LazarilloOS** | Un móvil que no da miedo: llamar, fotos, radio, medicinas, agenda, bus y **AYUDA** en botones grandes | Kiosco Android con perfiles Esencial/Medio/Avanzado, SOS, anti-estafa y funcionamiento sin red |
| **App Familia** | Acompañar sin vigilar: estado, contactos, medicinas, agenda, volumen y avisos | Apps Android e iOS, vinculación por invitación y confirmaciones Voy / Llamo / No puedo |
| **Nube por familia** | Cada familia ve solo a su mayor; lo local sigue funcionando si cae la red | Supabase Auth + Postgres con RLS, Storage privado y Edge Functions |
| **Banco de pruebas** | Probar casas, fallos y anclas muertas antes de instalar en una vivienda real | Simulador, casas sintéticas, HIL, visualización Blender de simulación y tests host |

### Así se ve

<p align="center">
  <img src="apps/lazarilloos/tests/out/profile-esencial.png" width="240" alt="LazarilloOS en perfil Esencial: llamar, fotos, radio y ayuda en botones grandes">
  <img src="apps/lazarilloos/tests/out/mejora5-sos-confirmacion.png" width="240" alt="Confirmación de ayuda de LazarilloOS con cuenta atrás y botones Estoy bien y Necesito ayuda">
  <img src="apps/familia-android/tests/out/mejora6-familia-estado-pulsera.png" width="240" alt="App Familia con datos de ejemplo: estado, habitación, mapa y lugares en silencio">
</p>

<p align="center"><em>Capturas de banco con datos de ejemplo: LazarilloOS Esencial · confirmación de ayuda · app Familia.</em></p>

## Estado y evidencia

> **Estado honesto, 14-dic-2026 — producto completo en validación de
> piloto, todavía no validado como producto sanitario.** El TFG 2025 midió
> localización UWB en hardware real (5 anclas + 1 tag, futsal, P95
> 27,6 cm). El código actual suma 6 anclas/1 tag, firmware de 2 tags, CSI,
> apps y nube, con el banco de host verde sobre el HEAD auditado el
> 13-dic-2026: kiosco 426/426, Familia 169/169, SQL 001–030, Edge
> Functions en Deno real, ESP32 compila y tests del solver z ejecutados.
> Aun así está probado en host, emulador y simulación, **no validado en
> placa, móvil ni Supabase reales**. El canal de aviso real existe **tras
> flag apagado** (`PUSH_REAL_CHANNEL`, con escalado y confirmaciones
> Voy/Llamo/No puedo), sin credenciales FCM/APNs ni familia piloto: hasta
> encenderlo, todo aviso a personas es **SIMULADO**. No sustituye a la
> teleasistencia ni al 112.

| Pregunta | Respuesta |
|---|---|
| ¿Qué problema resuelve? | Que el mayor viva solo con red: ayuda en un toque, medicinas y agenda sin fricción, familia informada y contexto indoor sin cámaras |
| ¿Qué está medido? | UWB del TFG 2025 en hardware real; migraciones Supabase en PostgreSQL local; suites en host; túnel de viento en simulación |
| ¿Qué falta para piloto? | Canal de aviso con credenciales y familia piloto, placa y móvil reales, Supabase/Firebase/Apple reales, CI verde y decisiones de marca/licencia/firma |
| ¿Es teleasistencia? | No. Es una capa de accesibilidad y conexión familiar; sin central 24 h |
| ¿Es código abierto? | El repo es público y cada componente conserva su licencia; no hay una licencia global única. Ver [LICENSE](LICENSE) y [NOTICE](NOTICE) |

## Cómo encaja todo

```text
  CASA DEL MAYOR                                   FAMILIA
 ┌──────────────────────────────────┐          ┌────────────────────┐
 │ Anclas UWB DW3000 (pared)        │          │ App Familia        │
 │ Tag UWB (pastilla/colgante)      │          │ Android / iOS      │
 │ Nodo WiFi CSI (presencia)        │          │ estado · medicinas │
 │        │ rangos / CSI            │          │ agenda · avisos    │
 │ Solver de fusión + zonas         │          │ volumen · fotos    │
 │        │ posición, eventos       │          └─────────▲──────────┘
 │ Móvil kiosco LazarilloOS         │                    │ RLS por familia
 │ SOS · llamadas · medicinas       │          ┌─────────┴──────────┐
 │ agenda · bus · anti-estafa       │◄────────►│ Supabase           │
 └──────────────────────────────────┘  sync    │ Auth · Postgres    │
        cola local si no hay red               │ Storage · Edge Fn  │
                                               └────────────────────┘
```

Reglas de diseño que no se negocian:

1. **Sin cámaras.** Posición por radio (UWB/CSI), no por imagen.
2. **CSI es advisory:** aporta presencia/vitales, pero nunca suprime ni
   cierra una alarma. UWB aporta la posición.
3. **Una caída no se infiere:** se registra lo que declara la fuente y se
   pide confirmación; sin validación clínica no se promete detección.
4. **Local-first:** el móvil funciona sin red y encola; la nube sincroniza.
5. **Etiquetas de evidencia en todo:** MEDIDO, SIMULADO o DISEÑO. Nada se
   vende como probado si no lo está.

---

## 1. Lazarillo: localización indoor y sensores

### Sensores

| Sensor | Qué aporta | Estado |
|---|---|---|
| **UWB DW3000** (anclas ESP32 en pared + tag) | Posición indoor por trilateración adaptativa + doble Kalman; TDMA entre tags | TFG 2025 **MEDIDO** (5/1); HEAD 6 anclas/1 tag + firmware 2 tags (~15 Hz/tag de diseño) **sin validar en placa** |
| **WiFi CSI** (nodo ESP32) | Presencia, respiración y actividad sin llevar nada encima; crate Rust de vitales | Host/simulación; **sin captura real** en el HEAD; advisory, nunca cierra alarmas |
| **Solver de fusión** (Rust) | Fusión UWB+CSI, robusto ante ancla muerta (opt-in), fail-closed | Simulación: RMSE z con ancla muerta 0,702 → 0,060 tras el solver robusto |
| **Móvil del mayor** | Acelerómetro (caída como CANDIDATO), geocerca, SOS | Tests host; **sin móvil real** ni validación clínica |
| **Pastilla wearable** (SOS, IMU, barómetro, DW3000) | Caída por impacto + altura + posición tumbada, pre-alarma 25 s | **DISEÑO**: hardware v2 sin construir |
| **Radar de presencia, sensores de puerta** | Baño/dormitorio, rutinas | **DISEÑO** |
| **Pulsera BLE** | Botón y presencia | Puente **SIMULADO**; sin hardware |

### Evidencia real del TFG (2025)

Medido en futsal con **5 anclas + 1 tag MakerFabs ESP32-UWB-DW3000**. Es la
base medida; el HEAD actual es otra línea y no hereda estas cifras.

| Métrica | Resultado |
|---|---|
| Precisión global | P95 **27,6 cm** |
| Latencia extremo a extremo | 98 ms de media, P95 112 ms |
| Disponibilidad | 97 % |
| Pérdida de paquetes | <2 %; 92 % de los gaps <50 ms |
| TDMA / MQTT | Slot de 40 ms (25 Hz) / 13-18 Hz |
| GDOP | <2,1 con anclas a 1,8-2,0 m |
| Pérdida de anclas | Pierde 2 con <20 % de degradación |
| Autonomía | 9-11 h: **cálculo teórico, no medido** |
| Coste de materiales | ~70 €/tag; pista de 8 anclas + 5 tags ≈ 1.094 € (estimación) |

Límites: un solo tag, futsal, altura `z` sin verdad (`z_true`) y poco
fiable según el autor, sin CSI ni multi-tag en esa medición.

### Firmware ESP32 (ancla y tag)

`Indoor-UWB/firmware/` contiene el firmware de ancla y tag DW3000. Auditoría
del 13-dic-2026: 24 hallazgos parcheados (timestamps TX/RX obsoletos que
corrompían rangos, rearmado de RX tras trama ajena, TDMA invadiendo slot
ajeno, sigma congelada que fingía precisión, watchdogs MQTT, Serial
bloqueante en el camino caliente), bug grave de PLL que pisaba la
configuración en cada arranque e identidad coordinada ancla↔tag
fail-closed, con tests host ASan/UBSan verdes (ancla 130, tag 188) y
**compilación ESP32 verificada** en el banco de HEAD. **Pendiente
imprescindible:** banco con ancla y tag juntos en placa real
(reflasheando ambos a la vez) antes de afirmar nada en hardware.

### Túnel de viento

Banco de pruebas software para no descubrir los fallos en casa del mayor:
emulador con firmware real, simulador RF, casas sintéticas (3 pisos
españoles CC0 con schema y validador) y diseño HIL. Mejoras del 13-dic-2026:
tests 6 → 20, cobertura 69,8 % → 81,5 %, métricas sin contaminar y
fail-closed. Diseño, matriz de experimentos y criterios de salida en
[docs/TUNEL_VIENTO.md](docs/TUNEL_VIENTO.md). Un PASS en el túnel es
evidencia de simulación, no fidelidad de instalación. La escena Blender
(`Indoor-UWB/tests/sim/houses/escena_blender.py`) visualiza ese túnel
—mapa de error, anclas y recorrido, rotulado SIMULADO—; visualizar no
valida precisión de campo.

### Producto físico

`hardware/`: CAD paramétrico, BOM, impresión 3D, montaje, ensayos, antena,
IP67 y certificación como **diseño de referencia, sin prototipo construido**.
Materiales del prototipo v2 estimados: ~96 € mínimo / ~499 € recomendado /
~609 € completo (+35 % envío/IVA estimado); no es precio de venta.

---

## 2. LazarilloOS: sistema del mayor y apps de familia

### App del mayor (Android, kiosco)

Un Android barato convertido en un aparato de un solo trabajo: botones
grandes, perfiles **Esencial/Medio/Avanzado** según la persona, y nada que
se pueda romper tocando.

- **Ayuda/SOS** con cancelación y recreación tras cancelar; 112 apagado por
  defecto (una app normal solo abre el marcador; auto-112 es diseño de fase
  posterior con acuerdo y legal).
- **Llamadas y contactos con foto**, tarjeta de llamadas perdidas y SMS
  leídos en voz alta.
- **Medicinas** a varias horas (hasta 6 tomas/día, 2 h entre tomas, copiar
  a otra hora), confirmación por toma y escalado a la familia a los
  30/60/120 min sin confirmar; las de ayunas nunca escalan.
- **Agenda** de citas, cumpleaños y visitas con aviso la víspera y el mismo
  día, por voz; solo eventos firmados por la familia, en las tres apps
  con cola offline que sincroniza al volver la red.
- **Micrófono de confirmación** «toca y di que sí»: un turno de escucha
  tras toque y permiso, sin escucha continua. **OTA** de la app con
  verificación de firma, tras flag.
- **Bus** (EMTUSA): ficha de parada y horarios; Edge Function en modo
  SIMULADO sin secrets, sin probar contra EMTUSA real.
- **Escudo anti-estafa:** navegador INTERNET sencillo **apagado por
  defecto** (lo activa la familia con PIN), antibanco falso, bloqueo web
  bancaria durante llamada y 2 min después, lista blanca familiar opcional
  y registro local de bloqueos sin contenido.
- **Geocerca**, alarma en llamada, asistente por voz sin IA en la nube,
  volumen mínimo remoto con suelos de emergencia (timbre 50 %, llamadas
  40 %, radio/voz 30 %) tras flag apagado.
- **Kiosk/Device Owner**, rendimiento con comprobaciones en segundo plano
  (SOS y medicinas siempre síncronos).

Límite: **no probado en móvil real** (ROM/OEM, rol SMS y escapes del kiosk
pendientes) y los avisos a personas son **SIMULADOS**.

### Apps de familia (Android e iOS)

La familia configura y acompaña sin convertir el móvil del mayor en un
panel de control: vinculación por invitación de 128 bits con caducidad y
cuotas, estado, contactos y fotos, medicinas con confirmación visible,
agenda, avisos, bus, volumen mínimo y descubrimiento de mayores. Android
con Keystore; iOS con Keychain y **paridad de código** (medicinas,
agenda, avisos), **sin compilar** aquí (sin Xcode; XCTest sin ejecutar).
Canal de aviso real tras flag apagado: escalado CRÍTICO 0/2/5/10 min,
confirmaciones Voy/Llamo/No puedo y claim para que una sola persona se
encargue; tokens push cableados (028) sin credenciales FCM/APNs
todavía: hasta encenderlo la familia lee y sondea, no recibe push
inmediata.

### Nube Supabase

Auth + Postgres con **RLS multi-familia**: cada familia ve solo a su mayor.
Migraciones `001-030`: device por mayor, invitaciones, fotos en bucket
privado, bus EMTUSA, seguridad/ack/GDPR, alta multi-familia, alarmas,
modo exterior, escalado de avisos (022), agenda con tombstones y topes
anti-abuso (023), exposición por columnas (024), volumen remoto (026),
escalado de medicinas tras flag (027) y tokens push + worker de escalado
tras flag (028), seguridad local (029: barrido anon, viewer sin GPS tras flag, cola de huérfanos de Storage y RGPD completo) y cliente de vaciado de huérfanos + retención de datos tras flag (030, `retention-worker`). Cadena verificada en
PostgreSQL 16 local con tests SQL verdes e idempotencia; **sin probar
contra un Supabase real** (Auth/GoTrue, Storage y Edge Functions).

### De dónde viene LazarilloOS

Las apps parten de **AbueloOS** (`htsecurity/movil-abuelos`, MIT) con
mejoras propias. El 13-dic-2026 se importó su v0.3.0 (navegador, agenda,
volumen remoto, medicinas multihora, rendimiento) adaptada y reforzada:
navegador y volumen tras flag apagado, suelos de volumen más altos, RLS
reescrita al modelo multi-familia de Lazarillo y atribución completa en
[NOTICE](NOTICE) y `LICENSES/AbueloOS-MIT.txt`. Ese repo no es nuestro; su
licencia MIT se respeta en cada fichero importado.

---

## Qué es SIMULADO y qué NO está probado

| Área | Hoy | Límite honesto |
|---|---|---|
| Avisos a personas | Canal real tras flag apagado + cola local y registro en Supabase | Sin credenciales FCM/APNs, familia piloto ni acuse en vivo; **el P0 número uno** |
| Caídas | Detector del móvil como CANDIDATO, umbrales sintéticos | Sin caídas reales ni validación clínica |
| 112 / teleasistencia | Etiquetas; 112 apagado por defecto | Legal pendiente; sin llamada automática |
| Pulsera BLE | Puente simulado | Sin hardware ni firmware |
| Bus EMTUSA | Datos simulados sin secrets | Sin desplegar ni probar contra EMTUSA |
| UWB/CSI del HEAD | Emulador, simulador, datasets | Sin validar en placa; fusión UWB+CSI sin captura real |
| iOS | Código y tests escritos | Sin compilar ni ejecutar |
| CI remota | 4 workflows definidos | Actions sin ejecutar jobs desde el 8-dic; **no verde** |

Tampoco están probados: móvil Android real y escapes del kiosk, Supabase
real, borrado GDPR completo de cuenta, ni uso con un mayor de verdad.

## Seguridad y privacidad

- **Sin cámaras y local-first:** posición por radio; el móvil encola sin red.
- **RLS por familia** en cada tabla; invitaciones de 128 bits con rotación,
  caducidad, cuotas y rate limit; fotos en bucket privado.
- **Agenda firmada:** solo eventos de la familia vinculada; textos sin
  enlaces ni teléfonos, topes anti-abuso, export GDPR y borrado en cascada.
- **Anti-estafa:** antibanco, bloqueo en llamada, lista blanca y registro
  local sin contenido; navegador apagado hasta que la familia lo activa.
- **Secretos:** escáner en el repo (0 hallazgos en la última pasada
  heurística), auth por tokens en MQTT y CSI (firmante), ACL MQTT y
  SBOM/checksums; broker Mosquitto/TLS real **sin probar**.
- **Distribución:** guarda única con firma fail-closed sin secretos,
  instalador web y bootstrap reproducible; firma de tienda y keystores
  con copia cifrada pendientes de decisión.
- **Salud:** bienestar de bajo riesgo mientras no haya validación clínica;
  sin PPG/ECG ni constantes vitales médicas. Ver [docs/SALUD.md](docs/SALUD.md).

## Inicio rápido (banco local, sin hardware)

Requisitos: bash, Python 3, Node 22, g++ C++17, Rust/cargo, Java 17 y
Android SDK (build-tools 35, plataforma 36). El replay completo añade
NumPy/pandas/SciPy/scikit-learn/Matplotlib; CSI exige `CJSON_DIR` con
cJSON 1.7.19.

```bash
# 1. Producto offline con datos de ejemplo (no avisa a nadie)
python3 Indoor-UWB/product/lazarillo.py \
  --config Indoor-UWB/product/config.sim.json \
  --input Indoor-UWB/product/examples/demo.jsonl

# 2. Banco rápido del núcleo indoor
bash scripts/test_lazarillo.sh quick

# 3. Tests host de las apps Android (sin emulador)
export ANDROID_SDK_ROOT=/ruta/al/android-sdk
bash apps/lazarilloos/tests/run.sh
bash apps/familia-android/tests/run.sh

# 4. Migraciones + tests RLS en PostgreSQL local
bash supabase/tests/run_local_tests.sh
```

Provisionado del móvil: un único `apps/lazarilloos/.env` (desde
`.env.example`), `apps/lazarilloos/build.sh` y
`apps/lazarilloos/scripts/provision_phone.sh`; detalle en
[INTEGRACION.md](INTEGRACION.md) y
[docs/INSTALACION-SIN-ORDENADOR.md](docs/INSTALACION-SIN-ORDENADOR.md).
**No ejecutado en un móvil real en esta verificación.**
iOS: `cd apps/familia-ios && xcodegen generate` y el `xcodebuild` de
`.github/workflows/ios-build.yml`; no ejecutado aquí.

## Tests y verificación

Conteos estáticos del 13-dic-2026; un PASS es evidencia con alcance
declarado, no garantía médica ni de instalación.

| Banco | Alcance |
|---|---|
| Java `@Test` | Banco de HEAD `ca9eca10` verde en log-foto: kiosco **426/426** y Familia Android **169/169** |
| XCTest iOS | 69 escritos, no ejecutados (sin macOS/Xcode) |
| Python `test_` | 836 en `Indoor-UWB/` + `scripts/`; subconjuntos ejecutados en host |
| Rust | Solver y crate `vitals`; conteo en [docs/ESTADO-2026-12.md](docs/ESTADO-2026-12.md) |
| SQL / Edge | Cadena 001-030 verificada en PostgreSQL 16 local y Edge Functions ejecutadas en Deno real, en el mismo banco auditado |
| Firmware ESP32 | Tests host ASan/UBSan verdes y compilación verificada; sin placa real |
| Túnel de viento | 20 tests, cobertura 81,5 % en simulación |
| CI remota | 4 workflows (`ci`, `android-tests`, `ios-build`, `supabase-tests`) definidos; **sin jobs desde el 8-dic** |

## Roadmap

Sin fechas inventadas; prioridades y criterios de salida en
[docs/ROADMAP.md](docs/ROADMAP.md).

| Fase | Objetivo | Estado |
|---|---|---|
| P0 producto | Encender el canal de aviso tras flag: credenciales, familia piloto con RGPD y acuse en vivo | CÓDIGO TRAS FLAG |
| P0 producto | CI que vuelva a ejecutar checks; móvil y Supabase reales | Pendiente |
| P0 TFM | Medir el HEAD en placa (6 anclas/1 tag, 2 tags), `z_true`, fusión UWB+CSI medida | NO PROBADO |
| 1 | Alcance UWB en vivienda real | DISEÑO |
| 2 | Posición 3D + barómetro | DISEÑO |
| 3 | Pastilla wearable y fiabilidad (caída, batería, carga) | DISEÑO |
| 4 | Piloto familiar con un mayor | DISEÑO |
| 5 | Exterior y 112 con acuerdo, legal y seguro | DISEÑO |

## Mercado y posicionamiento

Análisis con fuentes en [docs/MERCADO.md](docs/MERCADO.md): teleasistencia
en España ~260 M€ y ~1,365 M usuarios (2025), ~92 % pública; la privada
ronda 20-40 €/mes. Lazarillo **no se posiciona como teleasistencia** (sin
central 24 h): es accesibilidad y conexión familiar sobre Android barato,
con el indoor UWB/CSI como foso técnico. Existe una app «Lazarillo» de
Lazarillo LLC y riesgo de confusión de marca; decisión en
[docs/MARCA.md](docs/MARCA.md).

## Estructura

| Ruta | Qué es |
|---|---|
| `apps/lazarilloos/` | App Android del mayor: kiosco, SOS, medicinas, agenda, bus, anti-estafa |
| `apps/familia-android/` · `apps/familia-ios/` | Apps de familia |
| `supabase/` | Migraciones 001-030, tests SQL y Edge Functions (push, escalado, EMTUSA) |
| `Indoor-UWB/firmware/` | Firmware ESP32 de ancla y tag DW3000 |
| `Indoor-UWB/modules/csi/` | Nodo WiFi CSI, vitales y fusión Rust |
| `Indoor-UWB/product/` · `service/` | Entrada offline integrada y servicio local loopback |
| `Indoor-UWB/security/` | Tokens, escáner de secretos, ACL MQTT, SBOM |
| `Indoor-UWB/tests/sim/houses/` | Casas sintéticas del túnel de viento |
| `hardware/` | CAD, BOM y ensayos del producto físico (diseño) |
| `docs/` | Estado, arquitectura, seguridad, TFM y roadmap |
| `scripts/` · `.github/workflows/` | Banco local y CI definida (no verde) |

## Documentación

| Documento | Contenido |
|---|---|
| [Estado 2026-12](docs/ESTADO-2026-12.md) | Foto con evidencia y huecos P0/P1/P2 |
| [Arquitectura](docs/ARQUITECTURA.md) · [LazarilloOS](docs/ARQUITECTURA-LAZARILLOOS.md) | Cómo encajan UWB, CSI, apps y nube |
| [Roadmap](docs/ROADMAP.md) · [Mercado](docs/MERCADO.md) · [Marca](docs/MARCA.md) | Prioridades, posicionamiento y riesgo de marca |
| [Seguridad](docs/SEGURIDAD.md) · [Salud](docs/SALUD.md) · [112](docs/EMERGENCIAS-112.md) | Amenazas, límites clínicos y emergencias |
| [Agenda](docs/AGENDA.md) · [Volumen remoto](docs/VOLUMEN_REMOTO.md) | Contratos importados de AbueloOS y reforzados |
| [Micrófono de confirmación](docs/MICROFONO-CONFIRMACION.md) | «TOCA Y DI QUE SÍ»: un turno de escucha tras toque y permiso, sin escucha continua |
| [Túnel de viento](docs/TUNEL_VIENTO.md) · [Plan del TFM](docs/TFM-PLAN.md) | Banco de pruebas y experimentos E1-E6 |
| [Instalación](docs/INSTALACION-SIN-ORDENADOR.md) · [QR](docs/QR-PROVISIONING.md) · [Integración](INTEGRACION.md) | Provisionado del móvil |
| [Guía de arranque](docs/GUIA_ARRANQUE.md) · [Mapa de módulos](docs/MAPA_MODULOS.md) | Banco sin hardware y procedencia por directorio |
| [Validación indoor](Indoor-UWB/docs/RESUMEN_VALIDACION.md) | Medido, simulado y pendiente en el núcleo |
| [Protocolo de validación](docs/VALIDACION-PILOTO.md) | Placa, móvil y Supabase: métricas y criterios pasa/no pasa |

Si un documento histórico contradice a `ESTADO-2026-12.md`, prevalece el
estado fechado y con evidencia.

## Contribuir y seguridad

- Lee [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir una PR: evidencia
  etiquetada (MEDIDO / SIMULADO / DISEÑO), tests del área tocada y nada de
  datos personales, secretos ni afirmaciones clínicas sin validación.
- Vulnerabilidades: sigue [SECURITY.md](SECURITY.md); no publiques detalles
  explotables en un issue.
- Conducta: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licencias y atribución

- **AbueloOS (MIT)** — `htsecurity/movil-abuelos` v0.3.0, © AbueloOS
  contributors: base de las apps y origen de navegador, agenda, volumen
  remoto y medicinas multihora, adaptados con mejoras. Atribución en
  [NOTICE](NOTICE), texto íntegro en `LICENSES/AbueloOS-MIT.txt` y cabecera
  de procedencia en cada fichero importado. Ese repo no es nuestro.
- **Apps LazarilloOS**: MIT con mejoras propias; ver `LICENSE.apps`.
- **DW3000** (`Indoor-UWB/DW3000/`): GPLv3; el firmware que lo enlaza queda
  sujeto a GPLv3 (`Indoor-UWB/firmware/NOTICE-GPLv3.md`).
- **CSI**: derivado de RuView (MIT), avisos conservados en
  `Indoor-UWB/modules/csi/provenance/`. Otros terceros (three.js, Open3D,
  GTSAM, esphome-uwb, ArduinoJson, cJSON) en [NOTICE](NOTICE).
- **Resto del repo**: sin licencia explícita; «todos los derechos
  reservados» del autor. Licencia del TFM pendiente de decisión.
- **Marca**: el producto visible es LazarilloOS; identificadores internos
  `org.lazarillo.*` sin renombrar. Riesgo de marca en
  [docs/MARCA.md](docs/MARCA.md).

---

*Lazarillo no sustituye a la teleasistencia ni al 112. Si una persona está
en peligro, llama al 112.*
