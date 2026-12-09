# Onboarding del producto: del APK suelto al móvil del mayor

Estado a 2026-12-10, rama `audit/onboarding-implementation`, base `main`
`37de5937`. Este documento separa lo implementado en esta rama de lo que sigue
siendo diseño o está pendiente de probar. Etiquetas: **IMPLEMENTADO** (código
en el repo; los tests host nuevos se indican aparte), **MEDIDO** (ejecutado con
alcance declarado), **DISEÑO**, **NO PROBADO**, **SIN COMPILAR**.

No hay Play Store falsa, no hay QR de aprovisionamiento probado y no hay
validación OEM. El objetivo de esta rama es que una familia pueda empezar sin
cable en modo simple y que el kiosco siga siendo una opción documentada.

## 1. Decisión de producto

| Modo | Cuándo | Qué hace | Qué no hace |
|---|---|---|---|
| **Simple (por defecto)** | Instalar el APK a mano; sin cable, sin resetear el móvil | Pantalla de inicio a tamaño grande, teléfono, contactos, cámara, radio, SOS y panel familiar; se elige como launcher y se conceden permisos a mano | No bloquea apps, Ajustes ni Play Store; el mayor puede salir; el rol SMS/DIALER es best-effort; no hay autoactualización |
| **Kiosco (opcional)** | Móvil nuevo o reseteado, preparado como Device Owner por USB o QR | Bloqueo de apps, launcher persistente, permisos automáticos, restricciones y lista blanca; el flujo ya existente se conserva | No se activa desde la app; requiere Device Owner; no hay QR probado; no hay DPC/MDM validado |

El modo simple no es un kiosco rebajado: es un producto útil y honesto para
empezar, con el aviso visible de sus límites. El kiosco no se finge.

## 2. Auditoría del flujo actual

### 2.1 App del mayor (`apps/lazarilloos`)

- `HomeActivity` es la pantalla fija; el manifiesto ya la declara `HOME` y
  `LAUNCHER`.
- `LazarilloDeviceAdminReceiver.applyPoliciesIfOwner` aplica Device Owner:
  permisos, launcher persistente, restricciones, ocultación de bloatware y
  `LockTask` con `KioskPackages.resolve(...)`.
- `HomeActivity.syncKioskLockState` solo llama a `startLockTask()` si
  `isDeviceOwner`; sin Device Owner la app se comporta como un launcher normal.
- `provision_phone.sh` instala el APK, activa Device Owner, solicita roles,
  configura permisos especiales, PIN familiar y nube; al final desactiva ADB.
- El panel familiar (`FamilyActivity`) exige PIN y reúne diagnóstico, roles,
  apps, teleasistencia y liberación de Device Owner.

Límites auditados: el camino real exige macOS/ADB y un móvil limpio; no hay
asistente de primera ejecución; no hay aviso de límites del modo simple; el
aprovisionamiento QR no existe; los roles y el kiosco no están probados en
fabricantes concretos.

### 2.2 App Familia Android (`apps/familia-android`)

- Crear/unirse a familia, alta del mayor, código de vinculación de un solo uso,
  contactos, medicinas, fotos, bus y avisos.
- La nube se configura a mano con URL y clave anon pública de Supabase.
- No existía un payload único para compartir familia + mayor + perfil + URL +
  clave anon + código de vinculación; no hay generación de QR en la app.

### 2.3 App Familia iOS (`apps/familia-ios`)

- Espejo funcional de Android; **SIN COMPILAR** en este entorno.
- Tampoco tenía payload compartible ni QR.

## 3. Fases

| Fase | Alcance | Estado en esta rama |
|---|---|---|
| 0 | Auditar el flujo actual y fijar el modo simple como defecto | **IMPLEMENTADO** (este documento) |
| 1 | Primera ejecución segura, `setup_completed`, launcher sin Device Owner y aviso de límites | **IMPLEMENTADO** en código; tests host escritos, no ejecutados aquí por falta de SDK/JDK |
| 2 | Payload familiar y deep link sin secretos privados; compartir/copiar en Android e iOS | **IMPLEMENTADO** en código; QR gráfico **PENDIENTE** (no hay librería en el repo) |
| 3 | Kiosco opcional documentado y generador de payload QR | **IMPLEMENTADO** el generador y la documentación; **NO PROBADO** en móvil, OEM ni QR real |
| 4 | Distribución, versión, manifiesto de release y rollback | **IMPLEMENTADO** el script y la documentación; Play internal testing solo **DISEÑO** |
| 5 | Soporte remoto: exportar diagnóstico con consentimiento | **IMPLEMENTADO** en código; sin control remoto por diseño |
| 6 | Matriz OEM | **DOCUMENTADA**; todo **PENDIENTE DE PROBAR** (no hay dispositivos) |

## 4. Modo simple por defecto

### 4.1 Comportamiento

- Al abrir por primera vez sin Device Owner, `HomeActivity` lanza
  `SetupActivity` una sola vez (después del splash si lo hay).
- `SetupActivity` detecta Device Owner, explica simple frente a kiosco y guía:
  1. elegir LazarilloOS como pantalla de inicio (rol `ROLE_HOME` en Android 10+
     o ajustes de inicio como respaldo);
  2. conceder permisos esenciales (llamadas, contactos, cámara, ubicación, SMS,
     Bluetooth en Android 12+, notificaciones en Android 13+);
  3. pedir el rol de teléfono y, si el Android lo permite, el rol SMS;
  4. explicar la configuración familiar y abrir el panel solo con PIN;
  5. terminar y guardar `setup_completed` + `setup_mode`.
- `HomeActivity` muestra un aviso compacto y permanente:
  `MODO SIMPLE · SIN BLOQUEO DE APPS · TOCA PARA CONFIGURAR`. Al tocarlo se
  vuelve a abrir `SetupActivity`.
- Si ya hay Device Owner, no se lanza el asistente: el flujo kiosco existente no
  cambia. El panel familiar permite reabrir `SetupActivity`.
- "Terminar" guarda `setup_completed=true`; aunque se salga sin tocar todo, el
  aviso sigue visible y el asistente se puede reabrir. No se simula que el
  kiosco esté activo.

### 4.2 Archivos

| Archivo | Papel |
|---|---|
| `apps/lazarilloos/src/org/lazarillo/os/SetupFlow.java` | Lógica pura: modo por defecto, primera ejecución, permisos por API, validación de URL/clave pública y textos del aviso |
| `apps/lazarilloos/src/org/lazarillo/os/SetupActivity.java` | Asistente: Device Owner, launcher, permisos, roles, familia y cierre |
| `apps/lazarilloos/src/org/lazarillo/os/LazarilloStore.java` | `setup_completed`, `setup_mode`, `completeSetup`, `resetSetup` |
| `apps/lazarilloos/src/org/lazarillo/os/HomeActivity.java` | Primera ejecución, aviso de límites y reapertura |
| `apps/lazarilloos/src/org/lazarillo/os/FamilyActivity.java` | Reabrir el asistente y exportar diagnóstico |
| `apps/lazarilloos/AndroidManifest.xml` | Declara `SetupActivity` no exportada |
| `apps/lazarilloos/tests/src/org/lazarillo/os/SetupFlowTest.java` | Tests puros de la lógica |

### 4.3 Evidencia

`SetupFlowTest` y `SupportDiagnosticsTest` están escritos. El código de la app y
los tests nuevos compilan con JDK 17 y `android-35`; la lógica pura de ambos se
ejecutó con un arnés Java mínimo. **NO** se ejecutó JUnit/Robolectric: este
entorno no tiene `testlib` ni el runner. `scripts/tests/` añade una comprobación
estática de que el manifiesto, la primera ejecución y `setup_completed` están
cableados, y esa sí se ejecuta con Python. La prueba en móvil real y en cada OEM
sigue **PENDIENTE**.

## 5. Kiosco opcional

El kiosco sigue siendo el camino de `provision_phone.sh` con Device Owner. En
esta rama se añade:

- [QR-PROVISIONING.md](QR-PROVISIONING.md): contrato de extras de Android,
  APK HTTPS firmado, checksums, component name y lo que falta.
- `scripts/qr_provisioning.py provision`: genera el payload QR estándar de
  Android a partir del APK y del certificado. No hay dependencias obligatorias;
  el PNG solo se genera si `qrcode` está instalado.
- `scripts/qr_provisioning.py family`: genera el mismo payload familiar de la
  app y su deep link.

No se afirma que el QR funcione: falta un móvil reseteado, un APK alojado en
HTTPS, el DPC/actividad de aprovisionamiento que corresponda y probarlo en los
OEM de la matriz. El APK actual es un Device Admin; no es un DPC completo.

## 6. QR familiar: contrato de payload y deep link

### 6.1 Esquema

JSON versionado, sin secretos privados:

| Campo | Tipo | Obligatorio | Contenido |
|---|---|---|---|
| `v` | entero | sí | `1` |
| `type` | texto | sí | `lazarillo.family-link` |
| `family_id` | texto | sí | id de la familia |
| `family_name` | texto | no | nombre visible de la familia |
| `invite_code` | texto | no | código para que otro familiar se una (no es una clave privada) |
| `elder_id` | texto | sí | id del mayor generado por el servidor |
| `elder_name` | texto | no | nombre visible del mayor |
| `profile` | texto | sí | `esencial`, `medio` o `avanzado`; desconocido cae en `esencial` |
| `supabase_url` | texto | sí | solo `https://...` |
| `supabase_anon_key` | texto | sí | clave **anon pública**; nunca `service_role` |
| `device_claim_code` | texto | no | código de vinculación de un solo uso/24 h; vacío si no aplica |
| `created_at` | entero | sí | epoch en milisegundos |

Ejemplo con marcadores, no con credenciales reales:

```json
{
  "v": 1,
  "type": "lazarillo.family-link",
  "family_id": "familia-garcia",
  "family_name": "Familia García",
  "invite_code": "a1b2c3d4",
  "elder_id": "carmen-a1b2c3",
  "elder_name": "Carmen",
  "profile": "medio",
  "supabase_url": "https://PROJECT.supabase.co",
  "supabase_anon_key": "PUBLIC_ANON_KEY",
  "device_claim_code": "0123456789ab",
  "created_at": 1765000000000
}
```

Deep link canónico:

```text
lazarilloos://familia?v=1&data=<BASE64URL_JSON>
```

El JSON va en UTF-8, base64 URL-safe sin relleno (`-` y `_`, sin `=`). El
deep link no se registra en esta rama como receptor: es un contrato para
compartir y para un futuro alta asistida. No se finge que al escanearlo ya se
configure el móvil.

### 6.2 Reglas de seguridad

- Solo la clave anon pública. Se rechaza `service_role`, `private_key`, claves
  de firma, contraseñas, tokens de sesión y cualquier `.env`.
- El código de invitación y el código de vinculación son de un solo uso o
  caducan; aun así, el QR debe tratarse como dato sensible y no publicarse.
- El payload no incluye contactos, teléfonos, mensajes, ubicación, historial ni
  datos de salud.
- Si la app no puede validar la URL o la clave, no genera botones de compartir y
  muestra el motivo; no se inventa un payload parcial.

### 6.3 Apps

- Android: `FamilyLinkPayload` construye el JSON y el deep link; el panel ofrece
  "Copiar datos de vinculación" y "Compartir datos de vinculación" por mayor.
- iOS: espejo `FamilyLinkPayload`; usa `ShareLink` y el portapapeles.
- QR gráfico en la app: **PENDIENTE**. No hay librería QR en el repo. Mientras
  tanto se usa `scripts/qr_provisioning.py ... --png` si el operador instala
  `qrcode`, o cualquier generador externo que reciba el deep link.

## 7. Distribución y actualizaciones

Ver [DISTRIBUCION-ACTUALIZACIONES.md](DISTRIBUCION-ACTUALIZACIONES.md) y
`scripts/android_release.py`:

- `inspect`: lee `versionCode`, `versionName` y calcula SHA-256 del APK.
- `bump`: sube versión en el manifiesto sin tocar claves.
- `write-manifest`: genera un JSON de release con paquete, versión, hash y
  resultado de `apksigner` si está disponible.
- `rollback-plan`: documenta el `adb install -r -d` necesario para bajar de
  versión; no ejecuta ni desinstala nada.

Play internal testing queda documentado como opción para la app Familia o para
el modo simple, no como sustituto del Device Owner. En kiosco la Play Store está
denegada por diseño, así que la actualización es manual/MDM o con una ventana de
mantenimiento.

## 8. Soporte remoto

`SupportDiagnostics` + botón en `FamilyActivity`:

- El familiar ve un diálogo de consentimiento con lo que se incluye y lo que no.
- Solo entonces se abre el menú de compartir del sistema con un texto.
- Incluye: Device Owner sí/no, kiosco disponible, `setup_completed`,
  `setup_mode`, perfil, rol SMS, estado de pulsera, canal de avisos, contador de
  errores del motor, nube configurada sí/no, PIN configurado sí/no, modelo,
  Android y versión de la app.
- No incluye: nombres, teléfonos, contactos, mensajes, ubicación, URL de la
  nube, claves, tokens, contraseñas ni PIN. El texto libre se recorta y se
  redactan URLs, emails, JWT y números largos por si acaso.
- No hay control remoto, ni subida automática, ni lectura de datos sin permiso.
- Pruebas: `SupportDiagnosticsTest` puro, ejecutado con un arnés Java mínimo; el
  runner JUnit/Robolectric no está disponible aquí. En móvil real falta
  comprobar el selector de compartir de cada OEM.

## 9. Matriz OEM

Ver [OEM-TEST-MATRIX.md](OEM-TEST-MATRIX.md). Todas las filas están
**PENDIENTES DE PROBAR**: no hay dispositivos Samsung/Xiaomi/Motorola/etc. en
esta máquina. La matriz cubre launcher sin Device Owner, Device Owner por ADB,
QR, roles HOME/DIALER/SMS, LockTask, arranque, Doze y particularidades de capa.

## 10. Qué está implementado y qué no

| Elemento | Estado |
|---|---|
| Modo simple por defecto, asistente, `setup_completed`, aviso de límites | **IMPLEMENTADO** en código; compila con android-35; lógica pura ejecutada con arnés, JUnit no |
| Primera ejecución sin romper kiosco existente | **IMPLEMENTADO** por condición `!deviceOwner`; no probado en móvil |
| Payload familiar Android/iOS + deep link + compartir/copiar | **IMPLEMENTADO** en código; Android compila; iOS **SIN COMPILAR**; test de contrato Python en verde |
| QR familiar gráfico dentro de la app | **PENDIENTE** (sin librería; se documenta el generador externo) |
| Generador de payload QR de aprovisionamiento | **IMPLEMENTADO**; **NO PROBADO** |
| Documento de QR, distribución, OEM | **IMPLEMENTADO** como documentación |
| Script de release/versión/manifiesto/rollback | **IMPLEMENTADO**; probado con tests Python de host, no contra un APK real |
| Diagnóstico con consentimiento | **IMPLEMENTADO** en código; tests host escritos y no ejecutados |
| Play internal testing | **DISEÑO**; no configurado |
| DPC/MDM, QR real, OEM, push | **PENDIENTE / NO PROBADO** |

## 11. Bloqueos

1. **JUnit/Robolectric**: el entorno no tiene `testlib` ni el runner; no se
   ejecutaron las suites JUnit. Se compiló con JDK 17 y `android-35` y se validó
   con tests Python estáticos y de herramientas.
2. **Dispositivo**: sin móvil Android real no se puede probar modo simple,
   launcher, roles, kiosco ni diagnóstico.
3. **OEM**: sin Samsung/Xiaomi/Motorola/etc. la matriz queda pendiente.
4. **DPC/QR**: falta decidir e implementar la actividad DPC de aprovisionamiento
   (si el receptor actual no basta), alojar el APK en HTTPS y probar en móviles
   reseteados.
5. **Play**: no hay cuenta/console ni se simula una ficha; la Play Store sigue
   denegada dentro del kiosco.
6. **iOS**: no hay Xcode; los XCTest nuevos están escritos y no ejecutados.

## 12. Lo que este trabajo no afirma

- No hay QR de aprovisionamiento probado.
- No hay Device Owner probado en ningún OEM.
- No hay Play Store, ficha, review ni internal testing real.
- No hay control remoto ni soporte que entre en el móvil sin consentimiento.
- No hay autoactualización en kiosco.
- El modo simple no protege de que el mayor salga de LazarilloOS.
