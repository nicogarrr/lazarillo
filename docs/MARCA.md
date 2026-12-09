# Marca: Lazarillo / LazarilloOS

Decisión de Nico (9 dic 2026): **Lazarillo** es el producto completo,
**LazarilloOS** es la app del móvil del mayor y **LazarilloOS Familia** es la
app de la familia (Android e iOS). La persona usuaria se nombra en pantalla
como **“mayor”**; el nombre real lo configura la familia.

El repositorio ya no usa el nombre anterior en rutas, paquetes, clases, RPC,
variables de entorno, preferencias, keystore, `User-Agent`, textos visibles ni
nombres de ficheros. La única excepción es el aviso de copyright MIT original
que se conserva en [`LICENSE.apps`](../LICENSE.apps) por obligación legal.
`scripts/check_branding.py` falla si el nombre reaparece fuera de ese fichero y
está conectado a `scripts/ci_local.sh` y al workflow `ci.yml`.

## Identificadores actuales

| Superficie | Valor actual |
|---|---|
| App del mayor (Android) | `apps/lazarilloos/`; paquete `org.lazarillo.os` |
| App Familia (Android) | `apps/familia-android/`; paquete `org.lazarillo.familia` |
| App Familia (iOS) | `apps/familia-ios/`; target/bundle `LazarilloOSFamilia` / `org.lazarillo.familia` |
| RPC de Supabase | `lazarillo_*` (por ejemplo `lazarillo_create_family`, `lazarillo_claim_device`) |
| Variables de entorno | `LAZARILLO_*` |
| Preferencias Android | `lazarillo_*` |
| Keystore de firma | `keystore/lazarilloos.jks`, alias `lazarilloos` |
| Clave AndroidKeyStore | alias `lazarilloos_secret_v1` |
| `User-Agent` | `LazarilloOSFamilia-Android/1.0` |
| Código semilla legado | `LAZARILLO01` (rotado por la migración 015) |
| Licencia de las apps | [`LICENSE.apps`](../LICENSE.apps) (MIT; aviso original conservado) |

## Cambios que rompen compatibilidad

Este renombrado es limpio, no una migración transparente. Es un prototipo y
**no hay usuarios en producción**, pero hay que tenerlo claro antes de instalar
o desplegar:

- **Android / Device Owner:** cambia el `applicationId` a `org.lazarillo.os`.
  Un móvil aprovisionado con el paquete anterior no actualiza a este APK; hay
  que desinstalar/liberar el Device Owner y volver a aprovisionar.
- **iOS:** cambia el bundle id y el target a `LazarilloOSFamilia`; es una app
  nueva para el sistema, no una actualización de la anterior.
- **Keystore y preferencias:** el keystore y las claves de preferencias cambian
  de nombre. Una actualización firmada con otra clave o con preferencias
  antiguas no conserva datos; instala limpio y vuelve a configurar.
- **Supabase:** las funciones RPC usan ahora `lazarillo_*`. Las migraciones 001–016 están pensadas para una base
  nueva; en una base ya desplegada hay que recrear el esquema o preparar una
  migración coordinada antes de desplegar las apps.
- **APK y scripts:** el artefacto es `lazarilloos.apk`; los scripts de
  aprovisionamiento y las variables `LAZARILLO_*` deben usarse juntos. No mezclar
  un APK nuevo con un `.env` antiguo.

## Fuente única del nombre por superficie

| Superficie | Dónde está el nombre | Valor |
|---|---|---|
| App del mayor (Android) | `apps/lazarilloos/res/values/strings.xml` → `brand_name`, `app_name`, `brand` | `LazarilloOS` |
| App Familia (Android) | `apps/familia-android/res/values/strings.xml` → `app_name` | `LazarilloOS Familia` |
| App Familia (iOS) | `apps/familia-ios/Sources/Theme.swift` → `Brand.name` / `Brand.familyAppName` | `LazarilloOS` / `LazarilloOS Familia` |
| Documentación | README y `docs/` | `Lazarillo` / `LazarilloOS` |

Regla: ningún texto visible lleva el nombre escrito a mano en código; se usa la
fuente de arriba. Al cambiar la marca se tocan esas líneas y los docs, nada más.

## Riesgo de marca y mercado (2026-12-09)

Lazarillo LLC existe y usa comercialmente la marca: es la desarrolladora de la
app “Lazarillo - Accessible GPS” (Google Play y App Store), una solución de
navegación accesible para personas ciegas y con baja visión, con más de 100.000
descargas en Android y presencia en varios países. La nota de Nico del 8-dic
afirma registro en EE. UU. y Chile; esta auditoría no ha verificado el registro
en fuentes abiertas, lo que no prueba que no exista.

El riesgo no es solo el nombre: Lazarillo LLC trabaja en el mismo territorio
semántico (accesibilidad) y puede generar confusión en España y en la UE. Antes
de invertir en marca (dominio, tienda de apps, materiales, campañas o packaging),
hacer un clearance con un profesional en España/UE y, si se prevé EE. UU.,
también allí. Si el clearance es desfavorable, valorar otro nombre. Esta nota no
es asesoría legal.

La decisión de producto vigente en el repo no cambia: **LazarilloOS**. Contexto
y fuentes: [MERCADO.md](MERCADO.md), resumen ejecutivo, competencia y marca.
