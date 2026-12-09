# Perfiles de simplificación (diseño v2.5)

Estado a `22852e00` (2026-12-09): implementado en `apps/lazarilloos`,
`apps/familia-android` y `apps/familia-ios`, con la migración 007 y el resto
del esquema 001-016. Todo aviso sigue SIMULADO; sin hardware; sin validación
clínica; iOS no se ha compilado en este entorno. Diseño de partida:
`LazarilloOS-perfiles-diseno-v2.5.pdf` (Nico, 8 dic 2026).

Conteos: 274 `@Test` Java (228 app del mayor + 46 Familia Android), 6 XCTest
iOS escritos y no ejecutados, 16 migraciones Supabase (001-016) y 11 tests
SQL [medido 2026-12-09].

## Qué es

Tres perfiles: **Esencial**, **Medio** y **Avanzado**. Se eligen **una sola vez**,
en el alta, por el familiar admin que da de alta al mayor (titular), con
consentimiento registrado. Después solo la familia lo cambia, desde su app.
El mayor no puede subirlo ni bajarlo desde su móvil.

**Regla fija**: el perfil solo cambia lo que el mayor ve y toca. AYUDA/SOS, el
motor de alertas, la pulsera, la marca `[Lazarillo SIMULADO]` y el 112 opt-in
(apagado por defecto, simulado) funcionan igual en los tres perfiles.

| | Esencial | Medio | Avanzado |
|---|---|---|---|
| Fichas | Teléfono, Fotos, Radio | + Cámara, WhatsApp, Mensajes | + Banco, Mapas, «Más apps» |
| Columnas | 1 | 2 | 3 |
| Letra de ficha | ~28 sp | ~22 sp | ~18 sp |
| Antirrebote | 900 ms | 600 ms | 300 ms |
| Aviso inactividad del móvil | 6 h | 8 h | 12 h |

«Más apps» es la lista blanca de la familia (`profile_overrides.extra_apps`);
en Avanzado incluye Facebook por decisión de Nico (8 dic 2026 18:34). Nunca una
tienda de apps: Play Store y las puertas de escape quedan fuera del kiosk
aunque la familia las añada por error.

## Dónde vive

- **Nube (Supabase, migración 007)**: `elders.profile`, `profile_overrides` (jsonb),
  `profile_chosen_at/by`, `profile_version` (la sube un trigger en cada cambio),
  `consent_at/by`, `consent_text_version`. Los `show_*_tile` anteriores quedan
  backfillados como overrides; los elders existentes mantienen su aspecto
  (Esencial + sus overrides, cámara incluida). Las migraciones 011 (device por
  elder), 012 (invitaciones/cuotas), 013 (fotos) y 014 (BUS/EMTUSA) son
  adyacentes y no cambian la semántica de los perfiles.
- **Móvil del mayor**: `ProfileDefaults.resolve(perfil, overrides)` (Java puro)
  da la configuración efectiva; `LazarilloStore` la guarda y `FamilySyncClient`
  aplica la copia del servidor solo si su `profile_version` es mayor que la
  última aplicada (gana la versión más alta; un dato antiguo nunca pisa uno
  nuevo). `HomeActivity` dibuja columnas y letra según el perfil y redibuja
  solo cuando cambia el contenido.
- **App Familia**: asistente del alta (4 preguntas, sugerencia; la edad solo
  orienta) mientras `profile_chosen_at` sea nulo; después, estado + cambio con
  confirmación. Personalizar una ficha escribe el override y refleja la columna
  `show_*_tile` legacy (móviles aún sin perfiles ven lo mismo).

## Decisiones tomadas (reversibles)

1. **WhatsApp sale de Esencial**: el diseño v2.5 (confirmado por Nico 18:33)
   pone WhatsApp desde Medio; prevalece sobre «WhatsApp siempre por defecto» de
   la mejora 1. En Medio/Avanzado sigue por defecto; en Esencial la familia
   puede activarlo como override.
2. **Facebook en la lista blanca de Avanzado** (Nico 18:34).
3. **Cámara queda como override `true`** en el backfill: antes de los perfiles
   era fija, y los elders existentes no deben perderla.
4. **RLS sin políticas nuevas en la 007**: la de 004 ya limita la escritura a
   admin y el device (móvil del mayor) solo lee perfiles; la 011 lo limita
   además a su propio elder. Ensayado en test_007.
5. **iOS**: campos nuevos opcionales en `ElderProfile` para no romper los datos
   guardados; chosen_by/consent_by quedan vacíos en iOS (sin uid de sesión a
   mano). [sin compilar en este entorno: no hay toolchain Swift]
6. **Handoff GPS/UWB (§7 del diseño) NO implementado**: sus números son
   supuestos a medir en la Fase 1 de Lazarillo; queda como diseño.
7. La vista previa de Familia muestra la cuadrícula a 2 columnas sea cual sea
   el perfil (limitación cosmética de la miniatura).

## Pruebas

- `apps/lazarilloos/tests/run.sh`: 228 `@Test`, con `ProfileDefaultsTest` y
  `ProfileScreenshotTest` (capturas reales por perfil en `tests/out/`).
- `apps/familia-android/tests/run.sh`: 46 `@Test`, con `ProfileSuggestTest`
  (asistente, override+espejo legacy, capturas de la sección de perfil).
- `supabase/tests/run_local_tests.sh`: 001-016 verdes en PostgreSQL local
  (test_007: backfill, versiones, consentimiento, RLS
  admin/viewer/device/otra familia) [reportado 2026-12-09].
- `apps/familia-ios/Tests/FamilyLinkTextTests.swift`: 6 XCTest escritos; no
  compilados ni ejecutados aquí por falta de toolchain Swift [leído].
- El total Java del repo es 274 `@Test`; la CI de GitHub no está operativa
  desde el 8-dic-2026, así que estos resultados son locales, no CI remota.

## Lo que sigue simulado

| Pieza | Estado real | Límite |
|---|---|---|
| Avisos a personas | Cola local `sim_queue` y log en `elder_alert_messages` (006) | No hay push, SMS, WhatsApp ni llamada; la marca `[Lazarillo SIMULADO]` es obligatoria |
| Aviso al 112 | Opt-in, apagado por defecto y simulado | Sin verificación legal; los botones SOS son llamadas directas del mayor, no un aviso automático |
| Teleasistencia | Número local y rol simbólico en el último escalón de CRITICO | El motor no llama al centro; el destinatario es una etiqueta, no el número |
| BUS/EMTUSA | Tabla 014, Edge Function y modo simulado sin secretos; prueba real de API reportada el 9-dic | Sin despliegue de la función ni credenciales verificadas en el proyecto real |
| Fotos de contactos | Bucket privado 013 y reducción en la app | El ensayo usa un stub de Storage; no hay Supabase real |
| Sincronización de perfiles | Versión y overrides probados en host/local | Sin dispositivo real ni nube desplegada |
| iOS | Misma lógica por diseño | No compilado; 6 XCTest sin ejecutar |
| Hardware y clínica | Ninguno | Sin placas, sin sensores y sin validación clínica |
