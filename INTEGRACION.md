# Integración de LazarilloOS (antes AbueloOS) en Lazarillo

Contenido añadido por la PR de integración (rama `integracion/abueloos`).
No borra ni mueve nada de lo existente: solo añade `apps/`, `supabase/` y
`docs/` nuevos.

## Contenido

- `apps/abueloos/` — app Android del móvil del mayor (con tests Robolectric),
  más `scripts/` de aprovisionamiento y `.env.example` (plantilla sin secretos).
- `apps/familia-android/` — app Android de la familia (con tests).
- `apps/familia-ios/` — app iPhone de la familia.
- `supabase/migrations/` + `supabase/tests/` — esquema multi-familia 001-007
  y su banco de pruebas con Postgres local.
- `docs/ARQUITECTURA-LAZARILLOOS.md` — cómo encaja con Indoor-UWB.
- `docs/PERFILES-SIMPLIFICACION.md` — perfiles Esencial/Medio/Avanzado (v2.5).
- `docs/MARCA.md` — decisión de marca LazarilloOS y su única fuente.
- `docs/MAPEO-CONTRATOS-ALERTAS.md` — correspondencia policy.py ↔ AlertEngine.
- `LICENSE.abueloos` — licencia MIT del repo de origen
  (htsecurity/movil-abuelos), que hay que conservar.

## Origen y licencia

Copiado de https://github.com/htsecurity/movil-abuelos (MIT) con las mejoras
1-6 pedidas por Nico (botón AYUDA siempre visible, Auth+RLS, esquema de
pulsera + tele, módulo BLE + simulador, escalado de alertas, pantalla de
estado familia, subida del log de alertas, perfil 112 simultáneo opt-in y
reglas de bienestar de baño). El historial de las mejoras se conserva en el
repo `lazarillo-abueloos` (bundle git entregado aparte).

**No se incluyen** (decisión reversible): el sitio web de promoción del repo
de origen (`docs/` de movil-abuelos: index.html, vídeo, badges), sus
plantillas de issues, su `backend/waitlist/` y los keystores locales de firma
(que el repo de origen tiene en .gitignore; cada quien genera los suyos con
build.sh).

## Estado honesto

- **Todo aviso a personas es SIMULADO** (cola local + log en nube); no hay
  canal real autorizado.
- **Sin hardware**: ni pulsera, ni anclas, ni móvil del mayor probados en
  dispositivo real; los tests son host (Robolectric, Postgres local, sim).
- **Perfil 112 simultáneo: APAGADO por defecto** y siempre simulado;
  verificación legal pendiente.
- **Sin validación clínica**: las reglas (caída, bienestar) son hipótesis.

## Verificación

- `apps/abueloos/tests/run.sh` → 74 tests OK [medido, 8 dic 2026].
- `apps/familia-android/tests/run.sh` → 7 tests OK [medido, 8 dic 2026].
- `supabase/tests/run_local_tests.sh` → migraciones 001-007 + RLS en verde
  sobre Postgres local [medido, 8 dic 2026].

## Pendiente (bloquea producción, no la integración)

- Canal de aviso real a personas: hoy todo es cola SIMULADA [leído: cola.py].
- Verificación legal del aviso al 112 (perfil simultáneo, OFF por defecto).
- `Indoor-UWB/security/secretos.py`: marcado para revisar con Nico (no leído).
