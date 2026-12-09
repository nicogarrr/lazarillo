# Instalación de LazarilloOS sin ordenador

Estado: auditoría a 2026-12-10 sobre `main` `37de5937`. Este documento separa
lo que está implementado, lo que está probado en host y lo que es una propuesta.
No hay ningún móvil real usado en esta auditoría: **ningún camino de instalación
está validado de punta a punta en un OEM concreto**.

Etiquetas: **LEÍDO** (código o documentación del HEAD), **MEDIDO** (test local
con alcance declarado), **NO PROBADO** (sin móvil, OEM, DPC o Play real) y
**DISEÑO** (propuesta, no implementada).

## 1. Resumen

| Camino | ¿Se puede sin PC? | ¿Da Device Owner y kiosco? | Estado real hoy |
|---|---|---|---|
| PC + USB + ADB + `dpm set-device-owner` | No | Sí | Implementado en scripts; **NO PROBADO** en móvil real |
| APK por sideload + launcher por defecto | Sí | No | Posible en Android 9+; sin kiosco, sin nube y sin actualizaciones automáticas |
| Play Store / internal testing | Sí | No por sí solo | No publicado; solo distribuye una app normal |
| QR provisioning de Device Owner | Sí, con otro dispositivo que muestre el QR | Sí, si el DPC lo implementa | **NO IMPLEMENTADO**: la app no es un DPC de provisioning |
| EMM / zero-touch | No en el móvil; sí en la organización | Sí | **NO DISPONIBLE**: requiere EMM, reseller y DPC homologado |
| ROM / preload | No | Sí, depende del OEM | **NO DISPONIBLE**: solo OEM/ODM |

La conclusión corta: **hoy LazarilloOS solo se puede dejar como kiosco con un
ordenador, un cable y un móvil limpio**. Sin ordenador se puede instalar como
una app normal y ponerla de pantalla de inicio, pero eso no es el kiosco que
describen los scripts. El QR de Device Owner es la vía más prometedora sin PC,
pero necesita un DPC que todavía no existe en este repositorio.

## 2. Flujo actual real: PC, USB y ADB

### 2.1 Requisitos

- Móvil Android **9 o superior**: `minSdkVersion=28` y
  `targetSdkVersion=36` en [`AndroidManifest.xml`](../apps/lazarilloos/AndroidManifest.xml).
  El QR oficial de Android empieza en Android 7, pero esta app no instala por
  debajo de Android 9.
- Móvil **recién restablecido de fábrica**, sin cuentas Google y sin otro
  Device Owner. `dpm set-device-owner` falla si ya hay cuentas o un
  administrador; no hay reintento ni rodeo en el script.
- Cable USB de datos, depuración USB activada y huella RSA aceptada.
- Ordenador con bash. En macOS/Linux se puede usar el `build.sh` actual; en
  Windows hace falta Git Bash o WSL. El `build.sh` de `main` asume Homebrew y
  `zip`; los scripts portables de Windows están en la rama
  `audit/android-build-migration` (commit `9c135c43`), **no fusionada** en este
  HEAD.
- Android SDK con `build-tools/35.0.0`, `platforms/android-36`, JDK 17, Python
  3 y Pillow. Es el mismo toolchain de [`GUIA_ARRANQUE.md`](GUIA_ARRANQUE.md).
- `apps/lazarilloos/.env` copiado de
  [`apps/lazarilloos/.env.example`](../apps/lazarilloos/.env.example). Es el
  único `.env`: lo usan la firma del APK y los scripts de nube. Nunca se
  commitea.
- Opcional para la nube: proyecto Supabase con las migraciones 001-016, RLS
  activo, `Confirm email` desactivado para crear el usuario `device`, y una
  fila de mayor creada desde la app de familia. Sin esto el móvil funciona
  offline, pero no sincroniza.

### 2.2 Compilar

```bash
bash apps/lazarilloos/build.sh
```

Sale `apps/lazarilloos/lazarilloos.apk`, firmado con
`keystore/lazarilloos.jks`. La contraseña se guarda en
`apps/lazarilloos/.env` como `LAZARILLO_KS_PASS` y la clave se crea en el
primer build. **Hay que conservar el keystore y la contraseña**: sin ellos no
se puede actualizar la app con la misma firma. El build no usa Gradle
[LEÍDO: `apps/lazarilloos/build.sh`].

En Windows, el `build.sh` de `main` no es el camino probado; los scripts
portables citados existen solo en la rama de migración. No se afirma que el
build de `main` funcione en PowerShell.

La app de familia se compila aparte con `apps/familia-android/build.sh`
(`familia.apk`, `minSdkVersion=26`, Android 8+). No necesita Device Owner ni
ADB: se instala en el móvil de un familiar como una app normal, con su propio
keystore y su propia contraseña; también se puede distribuir por Play si se
publica.

### 2.3 Preparar el móvil

1. Restablecer de fábrica.
2. En la bienvenida, **saltar Wi-Fi y saltar la cuenta Google**. El script
   exige cero cuentas.
3. Ajustes > Acerca del teléfono > tocar 7 veces «Número de compilación».
4. Ajustes > Sistema > Opciones para desarrolladores > activar «Depuración por
   USB».
5. Conectar el cable, aceptar «Permitir siempre» en el móvil.
6. Quitar el PIN de la tarjeta SIM antes de entregar el móvil.

El propio [`provision_phone.sh`](../apps/lazarilloos/scripts/provision_phone.sh)
repite estas instrucciones en su cabecera. Son **LEÍDO**, no una prueba de que
todos los OEM permitan saltar la cuenta o activar ADB igual.

### 2.4 Ejecutar el aprovisionamiento

```bash
bash apps/lazarilloos/scripts/provision_phone.sh
```

Qué hace, en orden [LEÍDO: `provision_phone.sh`]:

1. Comprueba `adb wait-for-device`, modelo y SDK.
2. Compila el APK si no existe e instala con `adb install -r`.
3. Instala apps opcionales verificadas por firma:
   - WhatsApp solo si `vendor/WhatsApp.apk` existe y su certificado coincide
     con el SHA-256 esperado.
   - `vendor/extra_apps.tsv` para apps de familia (sanidad, banco…), también
     con SHA-256 obligatorio. Si falta `apksigner` o el hash no coincide, la
     app **no se instala**.
4. Activa Device Owner con
   `adb shell dpm set-device-owner org.lazarillo.os/.LazarilloDeviceAdminReceiver`.
5. Activa la navegación de 3 botones.
6. Pide los roles `HOME`, `DIALER`, `CALL_SCREENING` y `SMS`. Los tres primeros
   se lanzan con `|| true`; el de SMS captura la salida y avisa si Android lo
   rechaza. Es decir: **un fallo de rol HOME/DIALER/CALL_SCREENING puede quedar
   silencioso**; el de SMS se declara best effort y no garantiza el filtro.
7. Concede por `appops` permisos especiales: escribir ajustes, alarmas
   exactas, No Molestar y exención de batería.
8. Desactiva el bloqueo de pantalla, fija brillo/tiempos/animaciones, ajusta
   radios de modo avión y envía la hora al receptor de Device Owner.
9. Silencia notificaciones de apps de fábrica (Motorola, YouTube, Fotos).
10. Abre `HomeActivity`.
11. Genera el PIN familiar si no hay uno válido en `.env` (4-8 dígitos), lo
    guarda y envía un broadcast **solo-PIN** a `CloudConfigReceiver`. El panel
    técnico no abre sin PIN.
12. Envía extras opcionales del `.env`: MAC de pulsera, webhook, token y tema
    ntfy. Se validan antes de viajar.
13. Si hay `LAZARILLO_SUPABASE_URL`, ejecuta `connect_cloud.sh`. Si no, el
    móvil queda offline.
14. **Desactiva ADB** al final, salvo `LAZARILLO_KEEP_ADB=1`. Sin ADB no se
    puede reprovisionar por cable; hay que reactivarlo a mano en Opciones para
    desarrolladores.

### 2.5 Roles y componentes

| Rol / función | Componente | Cómo se activa | Límite real |
|---|---|---|---|
| Pantalla de inicio | `HomeActivity` | rol `HOME`, `addPersistentPreferredActivity` si es Device Owner | Sin Device Owner se puede cambiar desde Ajustes |
| Teléfono / marcador | `DialerActivity`, `LazarilloInCallService` | rol `DIALER`, `InCallService` | El rol se pide con `|| true`; puede fallar sin aviso |
| Filtro de llamadas | `LazarilloCallScreeningService` | rol `CALL_SCREENING` | Mismo riesgo de fallo silencioso |
| SMS anti-estafa | `SmsNoticeReceiver` | rol `SMS` best effort | Si no se concede, no ve todos los SMS; la app lo muestra, no lo garantiza |
| Device Owner / kiosco | `LazarilloDeviceAdminReceiver`, `KioskPackages` | `dpm set-device-owner` | Solo en móvil limpio; OEM puede rechazarlo |
| Configuración de nube | `CloudConfigReceiver` | broadcast ADB protegido por `android.permission.DUMP` | No hay pantalla para escribir URL/key en el móvil |

El rol SMS no está garantizado en el código: el receptor solo filtra si el rol
está concedido y el panel muestra el estado real
[LEÍDO: `SmsNoticeReceiver.java`, `SmsRoleStatus.java`]. Si el objetivo es
prometer filtrado de SMS, falta probarlo en un móvil real y en un OEM concreto.

### 2.6 Kiosco

Con Device Owner activo, `LazarilloDeviceAdminReceiver` aplica
[LEÍDO: `LazarilloDeviceAdminReceiver.java:126-254`]:

- backup de Android activado (para WhatsApp Drive);
- volumen maestro sin silenciar y bloqueo de pantalla desactivado;
- concesión automática de permisos runtime de la lista;
- restricciones: instalar apps desconocidas, reset de fábrica, safe boot, otro
  usuario, idioma, modo avión y configuración de red móvil;
- GPS encendido;
- apps de bloatware ocultas salvo que la familia las permita;
- `HomeActivity` como launcher persistente;
- gestos del asistente desactivados;
- `LockTask` con la lista base + `extra_apps` de la familia - paquetes
  denegados; Play Store, Ajustes, instaladores y launchers OEM nunca entran
  [LEÍDO: `KioskPackages.java`];
- barra de estado desactivada; solo quedan Home y el menú de apagado.

La ventana de mantenimiento se abre manteniendo 4 segundos la parte derecha de
la franja de la hora [LEÍDO: `Header.java`, `HomeActivity.java`]. Dura 15
minutos o se cierra con el botón «Móvil blindado». Durante esa ventana se
levantan `LockTask`, la barra y las restricciones de instalación; es el único
momento en que la familia puede tocar Ajustes o Play Store. Es una ventana
**física**: cualquiera con el móvil y el PIN puede usarla.

**Cuenta Google (opcional, después del Device Owner).** Para apps de España que
la piden (Cl@ve, tarjeta sanitaria) se puede añadir una cuenta Google después
de aprovisionar, dentro de la ventana de mantenimiento. El script
[`add_google_account.sh`](../apps/lazarilloos/scripts/add_google_account.sh)
solo comprueba el Device Owner y abre Ajustes > Añadir cuenta; la cuenta se
elige en el móvil. Play Store sigue fuera del kiosco y se usa solo en
mantenimiento; los paquetes instalados hay que permitirlos en `extra_apps` para
que el mayor los vea. `DISALLOW_MODIFY_ACCOUNTS` no se aplica, pero
`DISALLOW_INSTALL_UNKNOWN_SOURCES` sigue activo [LEÍDO:
`LazarilloDeviceAdminReceiver.java`, `INTEGRACION.md`]. Sin PC, el mismo flujo
se puede hacer a mano desde Ajustes en la ventana de mantenimiento; el script
es solo un atajo por USB. No está probado con Cl@ve ni con la tarjeta
sanitaria.

### 2.7 Nube y `.env`

El camino soportado es [LEÍDO: `connect_cloud.sh`]:

1. `connect_cloud.sh` lee `apps/lazarilloos/.env` sin ejecutarlo.
2. Si no hay `LAZARILLO_DEVICE_EMAIL`/`PASSWORD`, crea el usuario Auth del
   dispositivo con la anon key (`/auth/v1/signup`) y lo guarda en `.env`.
3. Inicia sesión como ese usuario y comprueba la fila del mayor con la sesión
   del dispositivo, no con la anon key.
4. Si el mayor no es visible y hay `LAZARILLO_DEVICE_CLAIM_CODE`, lo canjea por
   la Edge Function `device-claim` (límite 10/h). No llama a la RPC
   directamente.
5. Envía URL, anon key, `elder_id`, nombre, email/password, PIN y extras al
   `CloudConfigReceiver` por broadcast ADB.
6. Espera hasta 40 s a ver `sync ok/failed/skipped` en `logcat`.

Sin `.env` y sin ADB **no hay forma de configurar la nube desde la app**. La
app no pide URL ni clave en ninguna pantalla; el panel técnico solo muestra la
identidad y abre Ajustes. Esto es la limitación principal del camino sin PC.

### 2.8 Qué está probado y qué no

| Elemento | Evidencia | Estado |
|---|---|---|
| Sintaxis y flujo estático de `provision_phone.sh` | `ProvisionScriptTest` comprueba PIN 4-8, claim por Edge Function y ADB desactivado al final | **MEDIDO** en host |
| App Android | 228 `@Test` definidos; no ejecutados en esta auditoría | **MEDIDO** solo como conteo; sin móvil |
| Device Owner en móvil real | No hay registro de ejecución | **NO PROBADO** |
| Roles HOME/DIALER/CALL_SCREENING/SMS | El script los pide; no hay prueba de concesión | **NO PROBADO** |
| Kiosco y escapes OEM | Sin móvil/OEM real | **NO PROBADO** |
| `connect_cloud.sh` contra Supabase real | Solo lectura; los docs dicen que no se ha probado | **NO PROBADO** |
| ADB apagado al final | Test estático; no móvil | **MEDIDO** en host, **NO PROBADO** en dispositivo |
| Google account + Play en mantenimiento | Script y diseño; flujo completo no probado | **NO PROBADO** |

La CI remota no es evidencia: los workflows llevan desde el 8-dic-2026 en
`startup_failure` con 0 jobs [LEÍDO: `docs/ESTADO-2026-12.md`]. Un test host no
sustituye la prueba en un móvil.

## 3. Qué pasa hoy sin ordenador

### 3.1 Lo que sí se puede hacer

- Descargar el APK desde un navegador o recibirlo como archivo y abrirlo con
  el instalador del móvil, permitiendo «instalar apps desconocidas» para esa
  fuente. No hay verificación de firma en la pantalla: la familia tendría que
  comparar el SHA-256 del APK por otro canal.
- Poner LazarilloOS como pantalla de inicio en Ajustes > Aplicaciones >
  Aplicación de inicio. En Android 10+ también se puede pedir el rol de
  teléfono, SMS y filtro de llamadas desde Ajustes.
- Conceder permisos a mano y desactivar la optimización de batería.
- Usar las funciones locales: marcador, llamadas, contactos, recordatorios,
  radio, cámara/lupa, fotos locales, SOS local y avisos locales.

**El panel técnico queda cerrado si no hay PIN.** `HomeActivity` no abre el
panel cuando `LazarilloStore.familyPin()` está vacío: muestra «Configura el PIN
desde la app Familia o el aprovisionamiento» [LEÍDO: `HomeActivity.java:537-568`].
En este HEAD la app Familia no envía el PIN y el único camino real es el
broadcast ADB de `provision_phone.sh`/`connect_cloud.sh`. Por tanto, en un
sideload sin PC **no se puede fijar el PIN ni entrar al panel**; el mensaje de
la app es engañoso en ese punto. Es un hueco de onboarding, no una función
disponible.

### 3.2 Lo que se pierde

| Función | Sin Device Owner / sin PC |
|---|---|
| Kiosco `LockTask` | No existe. El mayor puede salir a Ajustes, abrir otra app o desinstalar. |
| Bloqueo de barra y gestos | No existe. |
| Concesión silenciosa de permisos | No existe; hay que concederlos a mano. |
| `HomeActivity` persistente | No existe; el usuario puede cambiar el launcher. |
| Ocultar bloatware | No existe. |
| Desactivar bloqueo de pantalla / poner hora | No existe. |
| Filtro SMS garantizado | Depende del rol que el usuario conceda; no se promete. |
| Panel técnico y PIN | El panel no abre sin PIN; sin ADB no hay forma de fijarlo en este HEAD. |
| Nube familiar | No se puede configurar sin `.env` + ADB. |
| Contactos/recordatorios/geocerca/fotos/bus desde la app Familia | No llegan sin nube. |
| Subida de avisos y SOS al log de la familia | No funciona sin nube; los avisos siguen siendo locales/simulados. |
| Actualizaciones | Manuales; misma firma; sin Play salvo que se publique. |
| Verificación de la firma del APK | No hay UI; solo un hash fuera de banda. |

Además, un APK sideload normal no puede convertirse en Device Owner después:
Android solo permite el Device Owner en un dispositivo sin provisionar. Si se
instala después de la bienvenida, ya no hay vuelta atrás sin restablecer de
fábrica. El ADB inalámbrico no se documenta como camino sin PC: exige depuración
inalámbrica, otro dispositivo y emparejamiento; no está probado y no se
considera un flujo familiar.

## 4. Comparativa de caminos

### 4.1 APK sideload + launcher por defecto (sin Device Owner)

**Requisitos.** Android 9+, APK firmado, permiso para instalar apps
desconocidas, acceso a Ajustes. No hace falta PC si el APK se descarga en el
propio móvil.

**Pasos.**
1. Descargar o recibir `lazarilloos.apk`.
2. Instalarlo permitiendo la fuente.
3. Abrirlo y seguir la bienvenida.
4. Ajustes > Aplicaciones > Aplicación de inicio > LazarilloOS.
5. Ajustes > Aplicaciones > Aplicaciones predeterminadas > Teléfono, SMS y
   filtro de llamadas.
6. Conceder permisos y batería sin restricciones.
7. Asumir que **no hay panel técnico ni PIN**: el panel no abre sin PIN y sin
   ADB no hay forma de fijarlo en este HEAD (ver sección 3.1).

**Android/OEM.** Funciona en Android 9+ en teoría. Algunos OEM (Xiaomi, OPPO,
vivo, Samsung con optimizaciones) matan el servicio en segundo plano o
revierten el launcher; no hay prueba en ninguno. Android 13+ añade ajustes
restringidos para apps sideload en algunos permisos sensibles; el launcher no
suele estar afectado, pero hay que probarlo.

**Seguridad.** No toca el bootloader ni Play Integrity. Pero no hay control
empresarial: el usuario puede desinstalar, borrar datos, cambiar permisos o
abrir Ajustes. Un APK de origen desconocido es un riesgo de suplantación; la
única defensa práctica es verificar el SHA-256 y la firma antes de instalar.

**Actualizaciones.** Manuales, con la misma firma y el mismo `applicationId`.
Sin Play no hay actualización automática. Si el móvil no permite instalar apps
desconocidas, ni siquiera se puede actualizar sin PC.

**Límites.** No es kiosco: no hay `LockTask`, no se oculta la barra, no se
bloquean escapes, no se conceden permisos en silencio y no se puede configurar
la nube. Sirve para una prueba de producto o para una familia que solo quiere
un lanzador grande, **no** para el móvil «blindado» del mayor.

### 4.2 Play Store / internal testing

**Requisitos.** Cuenta de Google Play Console, ficha de la app, APK/AAB firmado
(Play App Signing), política de privacidad, formulario de seguridad de datos,
clasificación de contenido, testers con cuenta Google y un móvil con Play
Services.

**Pasos.**
1. Subir el artefacto a un canal de prueba interna.
2. Añadir los correos de los testers.
3. Compartir el enlace de opt-in.
4. Instalar desde Play Store.
5. Poner la app como launcher y conceder permisos a mano.

**Android/OEM.** Android 9+ con GMS. Un Huawei sin Play Services no puede.
Los móviles de prueba deben tener Play Store y cuenta.

**Seguridad.** Play firma y protege la distribución; hay revisión y Play
Protect. Pero la app sigue siendo una app normal: no es Device Owner, no hay
kiosco y el usuario puede desinstalarla. El enlace de prueba interna se puede
filtrar; no es un canal de producción.

**Actualizaciones.** Las gestiona Play, con la misma firma. Es el camino más
cómodo para actualizar una app normal.

**Límites.** **Play Store no convierte la app en Device Owner.** El Device Owner
solo se puede establecer durante la configuración inicial (QR, NFC, zero-touch,
EMM o ADB). Instalar desde Play después de la bienvenida llega tarde. Para
usar Play como distribución de un DPC haría falta un EMM/zero-touch que instale
el DPC durante el aprovisionamiento; internal testing por sí solo no lo hace.
Además, Play Store queda visible para el mayor si no hay kiosco.

### 4.3 QR provisioning de Device Owner

**Requisitos.** Móvil restablecido de fábrica, con GMS, Android 7+ oficial
(para esta app, Android 9+ por `minSdk 28`), bootloader bloqueado y ROM de
fábrica; conexión a internet; otro dispositivo o una impresión para mostrar el
QR; APK firmado alojado en una URL HTTPS directa; checksum; y un **DPC** que
implemente el flujo de aprovisionamiento.

**Pasos oficiales.**
1. Restablecer de fábrica.
2. En la pantalla de bienvenida, tocar 6 veces en el mismo sitio.
3. Conectar Wi-Fi (o incluir Wi-Fi en el QR).
4. Escanear el QR.
5. El setup descarga el APK, verifica el checksum y lo instala.
6. El sistema inicia el aprovisionamiento de Device Owner.
7. El DPC aplica las políticas y termina la configuración.
8. La familia configura PIN y nube (esto **no** está resuelto hoy sin PC).

**Android/OEM.** Android 7+ según Google; Android 9+ para esta app. El lector
QR está preinstalado en Android 9+; en Android 7-8 el setup puede descargarlo y
necesita Play Services. Dispositivos sin GMS (Huawei nuevos, AOSP puro) no son
un camino fiable. Algunos OEM cambian el setup, bloquean el modo QR o tienen su
propio flujo; no hay prueba en ninguno. Android 12+ exige que el DPC implemente
`ACTION_GET_PROVISIONING_MODE` y `ACTION_ADMIN_POLICY_COMPLIANCE`; si no,
el aprovisionamiento falla.

**Seguridad.** El QR puede contener credenciales Wi-Fi y extras: cualquiera que
lo fotografíe las ve. El APK debe ir por HTTPS, con checksum de paquete o de
firma; el setup verifica antes de instalar. El Device Owner no se puede quitar
sin la app o un reset; el móvil queda gestionado. Si el aprovisionamiento falla,
el camino habitual es restablecer de fábrica otra vez.

**Actualizaciones.** El QR no actualiza nada después. Hay que mantener la misma
firma y actualizar por MDM, Play (si el paquete y la firma coinciden y Play está
permitido) o ADB. Si se usa checksum de paquete, cada build obliga a regenerar
el QR; el checksum de firma es estable entre versiones. No hay canal de
actualización probado.

**Límites.** En este repositorio **no está implementado**: no hay activities de
provisioning, no se leen los `ADMIN_EXTRAS`, no hay DPC descargable en Play ni
EMM, no hay hosting y no hay pruebas. El generador de payload añadido en esta
rama solo produce el JSON; no genera la imagen QR ni hace que el móvil se
aprovise. Ver [`QR-PROVISIONING.md`](QR-PROVISIONING.md).

### 4.4 EMM / zero-touch y ROM/precarga

**EMM.** Un EMM (Intune, Workspace ONE, etc.) aporta consola, políticas,
inventario, actualizaciones y borrado remoto. Requiere Android Enterprise,
cuenta de empresa, DPC compatible y, a menudo, licencia por dispositivo. El
móvil se aprovisiona durante el setup con QR, NFC, token o zero-touch. La app
actual no es un DPC de EMM ni está en managed Google Play; no se puede usar
como está.

**Zero-touch.** Requiere comprar el dispositivo a un reseller autorizado,
Android 8+ (Pixel 7.1+), GMS siempre activo, cuenta zero-touch y un EMM. El
móvil se aprovisiona solo al encenderlo. Es la vía más cómoda para un lote,
pero **no vale para un móvil cualquiera comprado en una tienda** y no es un
camino familiar.

**ROM/precarga.** Un OEM/ODM puede preinstalar la app como app de sistema,
dejarla como launcher por defecto y configurar Device Owner en la imagen o en
el primer arranque. Requiere acuerdo con el fabricante, licencias GMS,
actualizaciones OTA, control de cadena de suministro y pruebas de Play
Integrity. No está disponible para este proyecto y no se debe prometer.

| Aspecto | EMM | Zero-touch | ROM/precarga |
|---|---|---|---|
| Requisitos | Android Enterprise, cuenta de empresa, DPC compatible, consola y licencias | Dispositivo comprado a reseller autorizado, Android 8+ (Pixel 7.1+), GMS, cuenta y EMM | Acuerdo OEM/ODM, imagen de sistema, GMS, OTA y control de cadena |
| Pasos | Alta de la organización, configuración de políticas, aprovisionamiento por QR/NFC/token/zero-touch | El reseller asigna el dispositivo; al encender, descarga el DPC y se aprovisiona | El OEM preinstala la app, fija launcher/permisos y configura Device Owner en imagen o primer arranque |
| OEM/Android | Depende del EMM y del DPC; el móvil debe ser compatible | Solo modelos y lotes elegibles; no vale un móvil cualquiera de tienda | Solo el fabricante; no está al alcance de una familia |
| Seguridad | Control central, borrado remoto, compliance y auditoría; privacidad de la organización | Atestación del dispositivo y protección de reventa; el dispositivo queda gestionado | Mayor control, pero también mayor dependencia y riesgo de cadena de suministro |
| Actualizaciones | El EMM actualiza el DPC y las apps; puede haber coste por dispositivo | El EMM gestiona el ciclo de vida; el dispositivo se puede reconfigurar en cada reset | OTA del OEM; cada versión exige certificación y pruebas |
| Límites | Dependencia de terceros, coste, privacidad y DPC homologado | No es un camino familiar ni para un móvil suelto | No disponible para este proyecto; no se debe prometer |

**Límites comunes.** Dependencia de terceros, coste, privacidad, bloqueo del
dispositivo por la organización, y necesidad de que el DPC esté homologado y
probado. Para una familia con un móvil suelto no son alternativas realistas
hoy.

### 4.5 Configuración familiar por QR o deep link en vez de `.env`

Hoy la configuración de nube viaja por `.env` y ADB. Una app de familia podría
generar un enlace/QR de un solo uso para que el móvil se configure sin PC:

- **QR con token de un solo uso.** El QR contiene una URL HTTPS o un token
  opaco, nunca la anon key ni la contraseña. El móvil abre la app, canjea el
  token contra una Edge Function, recibe la configuración de su familia y la
  guarda cifrada. El token caduca (por ejemplo, 10-15 minutos), es de un solo
  uso y está ligado a un `elder_id` y a un dispositivo.
- **Deep link desde la app Familia.** La app de familia abre
  `https://…/vincular?token=…` o un scheme propio; el móvil valida el enlace,
  canjea el token y sincroniza. Debe usar App Links verificados, no un scheme
  secuestrable, y comprobar la firma de la app.
- **Admin extras en el QR de provisioning.** El QR de Device Owner puede
  llevar `PROVISIONING_ADMIN_EXTRAS_BUNDLE` con un token; el DPC lo lee y
  configura la nube después de aprovisionar. Hoy la app **no lee extras** y no
  tiene DPC de provisioning, así que esto es **DISEÑO**.

| Aspecto | Propuesta QR/deep link |
|---|---|
| Requisitos | Edge Function de canje, token aleatorio, rate limit, revocación, registro de auditoría, RLS por familia, almacenamiento cifrado en el móvil y pruebas de enlace |
| Pasos | La familia genera el enlace/QR → el móvil lo abre → canjea el token → guarda la configuración → sincroniza |
| OEM/Android | Android 9+ con la app instalada y red; el deep link necesita App Links verificados o un scheme controlado; el QR de provisioning necesita además un DPC |
| Seguridad | Token de un solo uso y corta caducidad; nada de anon key ni contraseñas en el QR; TLS; validar firma y origen; revocar y auditar |
| Actualizaciones | El token no actualiza la app; sigue haciendo falta el canal de APK/Play/EMM |
| Límites | **DISEÑO**: no implementado; depende de Edge Function, app Familia, app del móvil y pruebas; el móvil necesita red en el momento de canjear |

Ventajas: no hay secretos en el QR, no hace falta PC y se puede revocar.
Riesgos: phishing del enlace, secuestro del deep link, token reutilizado, y que
el móvil no tenga red en el momento de la configuración.

**No está implementado.** El `.env` + ADB sigue siendo el único camino real
hoy. La comparación completa está en la sección 5.

## 5. Matriz de decisión

| Situación | Camino recomendado | Qué se puede prometer | Qué no |
|---|---|---|---|
| Familia con PC, móvil nuevo, quiere kiosco | ADB + `provision_phone.sh` | Kiosco y roles, si el móvil y el OEM lo aceptan | Que funcione en cualquier OEM sin probarlo |
| Familia sin PC, solo quiere pantalla grande | Sideload + launcher por defecto | App local, llamadas, fotos, radio | Kiosco, nube, panel/PIN, actualizaciones automáticas |
| Familia sin PC y necesita kiosco | Esperar al DPC QR o usar EMM/zero-touch | Nada cerrado hoy | Que el QR actual ya funcione |
| Prueba cerrada con testers | Play internal testing | Distribución y actualizaciones de una app normal | Device Owner o kiosco |
| Colegio/residencia/empresa | EMM o zero-touch | Gestión centralizada, si hay DPC/EMM | Que LazarilloOS ya sea ese DPC |
| Fabricante | ROM/precarga | Integración profunda | Que esté hecho o probado |

## 6. Bloqueos y pruebas que faltan

### 6.1 Móvil y OEM

- Probar al menos un Pixel/AOSP, un Samsung, un Xiaomi y un Motorola; uno con
  GMS y uno sin GMS.
- Probar Android 9, 12 y 16 (mínimo, objetivo actual).
- Verificar que el OEM permite saltar la cuenta Google, activar ADB, aceptar
  `dpm set-device-owner` y mantener el launcher tras reiniciar.
- Medir batería, Doze, reinicios y comportamiento del kiosco con pantalla
  apagada.
- Verificar llamadas de emergencia y el dialer por defecto; el kiosco no
  convierte la app en servicio de emergencia
  [LEÍDO: `EMERGENCIAS-112.md`].

### 6.2 DPC y QR

- Implementar `ACTION_GET_PROVISIONING_MODE` y
  `ACTION_ADMIN_POLICY_COMPLIANCE` para Android 12+.
- Implementar el flujo de `ACTION_PROVISION_MANAGED_DEVICE` en Android 9-11.
- Leer y validar `PROVISIONING_ADMIN_EXTRAS_BUNDLE`; no meter secretos en el
  QR.
- Publicar un APK firmado en HTTPS con checksum; decidir paquete vs firma.
- Probar el QR en dispositivos restablecidos, con y sin Wi-Fi en el payload.
- Definir actualización y recuperación (reset, reintento, token caducado).

### 6.3 Play y EMM

- Cuenta de Play Console, ficha, política de privacidad, data safety y
  clasificación.
- Decidir si la app se publica como app normal o como DPC de EMM; no son lo
  mismo.
- Para zero-touch: reseller, cuenta, EMM, dispositivo compatible y coste.
- Para ROM: acuerdo OEM, GMS, OTA y mantenimiento.

### 6.4 Seguridad y privacidad

- Revisar el QR como dato sensible (Wi-Fi, extras, token).
- Verificar HTTPS, caducidad y revocación del token de configuración.
- Revisar permisos del DPC, RLS de Supabase y borrado de datos.
- No afirmar que el aviso al 112 o la teleasistencia están resueltos: la app
  normal solo puede abrir el marcador, y el 112 automático es Fase 6
  [LEÍDO: `INTEGRACION.md`, `EMERGENCIAS-112.md`].

## 7. Verificación local reproducible

```bash
python scripts/check_branding.py .
python Indoor-UWB/security/secretos.py .
python apps/lazarilloos/tools/test_qr_provisioning.py
```

Los tests Android necesitan SDK y no se ejecutaron aquí:

```bash
export ANDROID_SDK_ROOT=/ruta/al/android-sdk
bash apps/lazarilloos/tests/run.sh
bash apps/familia-android/tests/run.sh
```

El generador de payload y sus tests no prueban el aprovisionamiento: solo
comprueban que el JSON tiene la forma y los checksums esperados.

## 8. Referencias internas

- [`apps/lazarilloos/scripts/provision_phone.sh`](../apps/lazarilloos/scripts/provision_phone.sh)
- [`apps/lazarilloos/scripts/connect_cloud.sh`](../apps/lazarilloos/scripts/connect_cloud.sh)
- [`apps/lazarilloos/scripts/add_google_account.sh`](../apps/lazarilloos/scripts/add_google_account.sh)
- [`apps/lazarilloos/AndroidManifest.xml`](../apps/lazarilloos/AndroidManifest.xml)
- [`apps/lazarilloos/src/org/lazarillo/os/LazarilloDeviceAdminReceiver.java`](../apps/lazarilloos/src/org/lazarillo/os/LazarilloDeviceAdminReceiver.java)
- [`apps/lazarilloos/src/org/lazarillo/os/KioskPackages.java`](../apps/lazarilloos/src/org/lazarillo/os/KioskPackages.java)
- [`apps/lazarilloos/tools/qr_provisioning.py`](../apps/lazarilloos/tools/qr_provisioning.py)
- [`INTEGRACION.md`](../INTEGRACION.md) y [`docs/ESTADO-2026-12.md`](ESTADO-2026-12.md)
- [`docs/QR-PROVISIONING.md`](QR-PROVISIONING.md)
- `docs/MIGRACION-ANDROID.md` y `scripts/reprovision_android.*` existen en la
  rama `audit/android-build-migration` (commit `9c135c43`), no en `main`; cubren
  el reprovisionado y la pérdida de datos al cambiar de paquete.
