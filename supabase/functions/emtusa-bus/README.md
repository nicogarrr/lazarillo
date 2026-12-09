# emtusa-bus — Edge Function (bus EMTUSA para el kiosk del mayor)

Proxy de la API pública de EMTUSA (Gijón) para que las apps no lleven
credenciales. Mejora F (9 dic 2026). 0 EUR: API municipal gratuita + free tier
de Supabase Functions (500.000 invocaciones/mes; el kiosk consulta cada 60 s
solo con la pantalla visible y la función cachea 30 s por parada).

> **Estado: EXPERIMENTAL, no MVP (9 dic 2026).** El transporte público no se
> considera una necesidad central del mayor en este momento. Esta función se
> conserva como adaptador de prueba y **no se presenta como parte del MVP**.
> La expansión nacional NAP/GTFS/GTFS-RT/SIRI queda **fuera de esta rama**; el
> prototipo, si se retoma, vive en la rama local `experimental/transporte-nacional`
> y no debe mezclarse con el núcleo. En esta rama no se añade el modo
> `EMTUSA_API_URL`/`EMTUSA_API_KEY`: solo existen el modo oficial
> (`EMTUSA_USER`/`EMTUSA_PASS`) y el SIMULADO ya descritos abajo. Retomarlo
> exige validación de producto, licencias, claves y pruebas reales.

## Qué hace

- `POST {action:"arrivals", elder_id}` → próximos buses de las paradas que la
  familia guardó en `elder_bus_stops` (migración 014). La función lee la tabla
  con el JWT del llamante: la RLS decide qué ve cada quién, la función no se
  salta ninguna política.
- `POST {action:"paradas", q, lat?, lon?}` → búsqueda de paradas por nombre
  (ignora tildes), ordenada por distancia si llegan coordenadas. Para la app
  Familia al elegir paradas.

Requiere sesión de USUARIO de Supabase. `verify_jwt` solo comprueba la firma y
la clave anon (pública en los APK) también pasa, así que la función valida
además el JWT contra `auth/v1/user`: con la clave anon responde 401 y no gasta
la cuenta EMTUSA. El usuario `device` del móvil del mayor y los usuarios de la
familia valen tal cual.

## Seguridad (auditoría A2, F1 v2)

- Credenciales EMTUSA en el BODY del login, nunca en la URL; los errores al
  cliente son genéricos (los del stack de Deno llevan la URL pedida) y el
  detalle va solo al log interno.
- Caché negativa del login (60 s): si falla no se reintenta en cada llamada.
- 401 con token cacheado: renueva el token y reintenta una vez.
- "Sin buses" (lista vacía real) es un dato; que falte el campo `llegadas` es
  "no sé" y la parada va con `error:"sin datos ahora"`. El fallo de una parada
  no tumba las demás.
- El par OAuth `api:api` (público, embebido en la app oficial de EMTUSA) es el
  valor por defecto de `EMTUSA_CLIENT_BASIC`; no es una cuenta.
- Límite de 4 paradas por mayor impuesto por trigger en la migración 014 (el
  upsert de una parada ya guardada no cuenta como quinta; mover paradas por
  UPDATE de elder_id también respeta el límite).
- Sesiones ANÓNIMAS de Supabase (si el proyecto las tuviera activadas): la
  función las rechaza (`is_anonymous`). Conviene además desactivarlas en el
  panel (Authentication → Sign In / Providers → Anonymous) [sin verificar en el
  proyecto real: sin acceso desde aquí].

## Despliegue (lo hace quien aplica las migraciones, con la CLI de Supabase)

```bash
supabase functions deploy emtusa-bus --project-ref <ref-del-proyecto>
supabase secrets set EMTUSA_USER=<email-de-la-cuenta> EMTUSA_PASS=<password>
# opcional: EMTUSA_CLIENT_BASIC si el Ayuntamiento diera otro client pair
```

La cuenta EMTUSA es gratuita (la misma de la app oficial del bus). El alta por
API está rota a día de 9 dic 2026 (HTTP 500 en `/usuarios/crear`, medido); hay
una vigilancia reintentándola y, si no, se crea a mano en la app oficial.

## Modo SIMULADO

Sin `EMTUSA_USER`/`EMTUSA_PASS` la función responde llegadas y catálogo de
mentira SIEMPRE con `"simulado": true`, y el kiosk los etiqueta como SIMULADO.
Sirve para probar toda la cadena antes de tener la cuenta. Nunca presenta
datos falsos como reales.

## Cachés [sin verificar en Supabase real]

En memoria del aislado: llegadas 30 s por parada, catálogo 1 h, token OAuth
hasta caducar menos 60 s. Dos instancias no comparten caché; el peor caso es
alguna llamada extra a EMTUSA.

## Ensayos

- `supabase/tests/test_014_bus.sql` (RLS de la tabla) — verde en Postgres
  local con `run_local_tests.sh` [medido].
- `supabase/functions/emtusa-bus/test.mjs` (`node test.mjs index.ts`, Node 22):
  11 ensayos sin red con fetch simulado — fuga de credenciales, clave anon,
  sesión anónima, auth caída (fail-closed), caché negativa, re-login con token
  nuevo, ausente≠vacío, fallo por parada y modo SIMULADO sin secrets [medido].
  Cada arreglo tiene un mutante que rompe el ensayo (medido).
- Vía real contra la API viva de EMTUSA (login por body, llegadas de la
  parada 2, catálogo ordenado por distancia) [medido 9 dic 2026].
