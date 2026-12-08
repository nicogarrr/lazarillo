# Perfiles de simplificación (diseño v2.5)

Estado: implementado en apps/abueloos, apps/familia-android y apps/familia-ios, con
migración 007. Todo aviso sigue SIMULADO; sin hardware; sin validación clínica.
Diseño de partida: `AbueloOS-perfiles-diseno-v2.5.pdf` (Nico, 8 dic 2026).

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
tienda de apps.

## Dónde vive

- **Nube (Supabase, migración 007)**: `elders.profile`, `profile_overrides` (jsonb),
  `profile_chosen_at/by`, `profile_version` (la sube un trigger en cada cambio),
  `consent_at/by`, `consent_text_version`. Los `show_*_tile` anteriores quedan
  backfillados como overrides; los elders existentes mantienen su aspecto
  (Esencial + sus overrides, cámara incluida).
- **Móvil del mayor**: `ProfileDefaults.resolve(perfil, overrides)` (Java puro)
  da la configuración efectiva; `AbueloStore` la guarda y `FamilySyncClient`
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
4. **RLS sin políticas nuevas**: la de 004 ya limita la escritura a admin; el
   device (móvil del mayor) solo lee. Ensayado en test_007.
5. **iOS**: campos nuevos opcionales en `ElderProfile` para no romper los datos
   guardados; chosen_by/consent_by quedan vacíos en iOS (sin uid de sesión a
   mano). [sin compilar en este entorno: no hay toolchain Swift]
6. **Handoff GPS/UWB (§7 del diseño) NO implementado**: sus números son
   supuestos a medir en la Fase 1 de Lazarillo; queda como diseño.
7. La vista previa de Familia muestra la cuadrícula a 2 columnas sea cual sea
   el perfil (limitación cosmética de la miniatura).

## Pruebas

- `apps/abueloos/tests/run.sh`: 74/74, con `ProfileDefaultsTest` y
  `ProfileScreenshotTest` (capturas reales por perfil en `tests/out/`).
- `apps/familia-android/tests/run.sh`: 7/7, con `ProfileSuggestTest` (asistente,
  override+espejo legacy, capturas de la sección de perfil).
- `supabase/tests/run_local_tests.sh`: 001-007 verdes (test_007: backfill,
  versiones, consentimiento, RLS admin/viewer/device/otra familia).
