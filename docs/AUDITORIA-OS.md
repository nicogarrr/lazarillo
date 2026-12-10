# Auditoría de producto: LazarilloOS y LazarilloOS Familia

- **Base:** `37de5937` (`main`, 10 dic 2026).
- **Rama de esta auditoría:** `audit/app-os-ux`.
- **Alcance:** `apps/lazarilloos`, `apps/familia-android`, `apps/familia-ios`,
  `docs/PERFILES-SIMPLIFICACION.md` y los scripts de aprovisionamiento.
- **Método:** lectura de código y recorrido de los flujos reales. No hay móvil
  real, Supabase real, hardware ni toolchain iOS en este entorno. Las suites
  Android no se han podido ejecutar aquí (no hay `ANDROID_SDK_ROOT`, JDK 17 ni
  Bash utilizable); ver §8. Las etiquetas son **LEÍDO** (código),
  **MEDIDO** (test o ejecución local del repo) y **NO PROBADO**.

Las referencias de evidencia sin ruta completa son relativas a
`apps/lazarilloos/src/org/lazarillo/os/` o
`apps/familia-android/src/org/lazarillo/familia/`, según el contexto.

## 1. Veredicto en una frase

LazarilloOS ya tiene una base de producto coherente para el mayor (botones
grandes, cero scroll, SOS con cancelación, alarmas locales y kiosco), pero un
familiar **no puede instalarlo, enlazarlo ni confiar en los avisos sin un
técnico**: el alta depende de ADB, de un `.env`, de un proyecto Supabase propio
y de un PIN que no se puede recuperar, y el canal de aviso a personas sigue
siendo una cola simulada.

## 2. Lo que ya está bien y no se debe romper

- **Cero scroll y botones físicos**: la pantalla del mayor no depende de
  gestos finos y AYUDA nunca desaparece (`HomeActivity.java:266-331`,
  `Tile.java:74-80`).
- **Freno de seguridad en SOS**: 30 s de confirmación, botón de cancelar tras
  pedir ayuda, doble toque para cancelar y llamada real siempre visible
  (`SosActivity.java:140-213`, `SosActivity.java:470-515`).
- **El perfil no toca el núcleo de seguridad**: AYUDA, motor de alertas,
  pulsera, marca de simulado y 112 opt-in son iguales en los tres perfiles
  (`ProfileDefaults.java:9-38`, `ProfileDefaultsTest.java:40-60`).
- **Kiosco con lista dinámica y puertas de escape denegadas**: Play Store,
  Ajustes, instaladores y launchers OEM quedan fuera aunque la familia los
  añada (`KioskPackages.java:30-72`, `KioskPackages.java:106-121`).
- **Persistencia local-first**: contactos, medicinas, fotos y lugares se
  guardan sin nube; un refresh fallido no borra lo local
  (`FamilyStore.java:1334-1408`, `FamilySyncClient.java:54-77`).
- **La app Familia no finge una conexión**: distingue nube conectada, fallo,
  sin comprobar y sin nube (`MainActivity.java:489-514`,
  `CloudSettingsDialog.java:276-309`).
- **Mensajes honestos en los flujos críticos**: el SOS dice que es una prueba,
  el 112 abre el marcador y ya no promete una llamada automática
  (`SosActivity.java:385-415`, `TelecomHelper.java:18-31`).

## 3. Recorrido de los flujos reales

| Flujo | Cómo está hoy | Qué siente la familia | Evidencia | Veredicto |
|---|---|---|---|---|
| Primer arranque del mayor | Splash y Home fija con tres contactos de ejemplo sin teléfono. No hay bienvenida ni aviso de “modo prueba” en el inicio. | El móvil parece funcionar, pero AYUDA todavía no avisa a nadie. | `HomeActivity.java:144-146`, `LazarilloStore.java:614-618`, `SosActivity.java:389-391` | P0/P1: confianza excesiva |
| Permisos | Con Device Owner se conceden solos; sin él no hay petición de cámara, ubicación, notificaciones ni registro de llamadas. | Cámara negra, mapa vacío o sin avisos sin explicación. | `LazarilloDeviceAdminReceiver.java:144-150`, `SimpleCameraActivity.java:212-267`, `LazarilloCoreService.java:258-262` | P1: dependencia del aprovisionado |
| PIN del panel | Sin PIN el panel no abre. El primero lo genera el script USB y se muestra una sola vez; la app Familia no puede ponerlo ni recuperarlo. | Si se pierde el PIN, no hay manera de entrar desde el móvil. | `HomeActivity.java:539-545`, `FamilyActivity.java:175-198`, `provision_phone.sh:150-167` | P0: bloqueo sin recuperación |
| Alta de familia | Hay que crear una cuenta Supabase Auth, crear familia o unirse con código. No hay “he olvidado la contraseña” ni verificación guiada. | Registro técnico, en inglés de fondo (`admin`/`viewer`) y sin recuperación. | `FamilyLinkDialog.java:57-165`, `FamilyLinkDialog.java:297-323` | P0/P1 |
| Vincular mayor | El admin genera un código de un solo uso; hay que copiarlo a `LAZARILLO_DEVICE_CLAIM_CODE` del `.env` y ejecutar el script por USB. | Sin ordenador, cable y ADB no se enlaza. | `FamilyLinkDialog.java:339-389`, `connect_cloud.sh:78-86`, `connect_cloud.sh:179-220` | P0: no es autoservicio |
| Selección de perfil | Asistente de cuatro preguntas en “Su móvil”; la edad ya es opcional (corregido en esta rama) y después solo la familia cambia el perfil. | Razonable, pero solo hay interruptores para Radio, Banco y WhatsApp. | `ProfileSection.java:52-108`, `PhoneScreen.java:87-103` | P1: control incompleto |
| Llamada | Teclas rápidas con llamada directa; pantalla XXL solo si la app tiene el rol de teléfono. | Las llamadas salen, pero la pantalla grande depende del rol. | `HomeActivity.java:272-362`, `DialerActivity.java:87-96`, `FamilyActivity.java:105-112` | P1: rol DIALER |
| SOS / AYUDA | 30 s, “NECESITO AYUDA” grande, cancelación con doble toque, 112 abre marcador. Todo aviso a personas sigue simulado. | La pantalla es clara; el inicio no lo es tanto. | `SosActivity.java:140-213`, `SosActivity.java:385-415` | P0: sin canal real |
| Medicina | Alarma a pantalla completa, confirmación y snooze; la familia ve tomas confirmadas cuando hay nube. | Flujo bueno; depende de que el móvil tenga datos. | `ReminderActivity.java:101-142`, `RemindersScreen.java:66-115` | OK, con límites de sync |
| Fotos / WhatsApp | Galería local de fotos de familia, WhatsApp y cámara; fotos de contacto se suben a bucket privado y se descargan en el móvil. | Útil, pero depende de permisos de almacenamiento y de una carpeta externa. | `PhotosActivity.java:136-160`, `FamilyStore.java:640-703`, `FamilySyncClient.java:579-624` | P1: permisos |
| Ajustes | Panel técnico oculto tras PIN; liberar Device Owner, roles, teleasistencia y PIN. | Mucha responsabilidad en una pantalla pequeña y sin confirmaciones en acciones destructivas. | `FamilyActivity.java:61-235` | P1; una acción ya corregida |
| Recuperación de errores | Cámara y fotos ahora explican fallos (corregido); quedan errores que solo van al log y datos viejos que parecen actuales. | La familia no sabe si el móvil sigue vivo. | `SimpleCameraActivity.java:264-267`, `StatusScreen.java:204-208` | P1 |
| Actualización | No hay OTA ni pantalla de versión; actualizar el APK con Device Owner exige USB y ADB, que el aprovisionado desactiva. | Un cambio de app es una visita técnica. | `build.sh:1-10`, `provision_phone.sh:220-235`, `SystemEventReceiver.java:21-28` | P1/P0 para soporte |
| Pérdida de red | El mayor sigue con llamadas, alarmas y fotos locales; la familia ve la última telemetría sin umbral de antigüedad. | “Batería 80 %” puede ser de hace horas. | `StatusScreen.java:204-208`, `StatusScreen.java:283-285`, `FamilyStore.java:1681-1699` | P1 |

### 3.1 Carga cognitiva y número de pasos

| Tarea | Pasos actuales (LEÍDO) | Dónde duele |
|---|---|---|
| Instalar el móvil del mayor | Compilar APK, firmar, instalar por USB, activar Device Owner, pedir roles, configurar .env y ejecutar dos scripts. | Más de 10 pasos con ordenador y SDK; no es una tarea de familia. |
| Crear familia y enlazar mayor | Crear cuenta, confirmar email, crear familia, dar de alta, generar código, copiarlo a `.env`, conectar USB, canjear. | Dos mundos (app y ordenador) y vocabulario técnico. |
| Elegir perfil | 4 preguntas + confirmación; la edad ya es opcional. | Aceptable; el problema es que luego no se pueden personalizar todas las fichas. |
| Pedir ayuda | Tocar AYUDA, esperar o pulsar NECESITO AYUDA; después llamar. | La intención es clara, pero el inicio no avisa de que es una prueba. |
| Poner una medicina | Abrir Medicinas, añadir, hora, título, guardar. | Correcto; depende de que la nube llegue al móvil. |
| Actualizar | Conseguir el APK nuevo, USB, reactivar ADB si se desactivó, instalar y comprobar. | Es una visita técnica, no una actualización de app. |

**Contraste y letra.** El móvil del mayor usa una paleta de alto contraste
(`ink` casi negro sobre blanco, blanco sobre verdes/rojos oscuros) y bloquea
el forzado oscuro del sistema (`colors.xml`, `styles.xml:8-10`). No hay
medición automática de contraste en el repo. La app Familia usa `SP` y respeta
la escala del sistema; el móvil del mayor no (P1-2), y sus pies de 13 sp son
pequeños para un cuidador mayor (P2-3).

## 4. Hallazgos priorizados

### P0 — impiden un piloto familiar real o pueden generar una falsa sensación de seguridad

| ID | Hallazgo | Evidencia | Propuesta concreta | Criterio de aceptación |
|---|---|---|---|---|
| P0-1 | **La instalación no es de familia.** Se compila a mano y se instala por USB con `adb`, Android SDK/JDK en un ordenador y `dpm set-device-owner` en un móvil recién sacado de la caja, sin cuentas. | `apps/lazarilloos/scripts/provision_phone.sh:1-13`, `provision_phone.sh:96-102`, `apps/lazarilloos/build.sh:1-10`, `docs/MARCA.md:37-44` | Publicar un instalador asistido (APK firmado + guía de una página) o un modo “app normal” sin Device Owner; mientras no exista, venderlo como prototipo que requiere técnico. | Una persona sin ADB ni Android SDK instala y abre la app en menos de 15 minutos, o la documentación de producto dice claramente “requiere técnico” y no se entrega como autoservicio. |
| P0-2 | **Enlazar el móvil del mayor no se hace desde el teléfono.** El código de 12 hex hay que llevarlo a un `.env` y ejecutar `connect_cloud.sh` por USB. | `apps/familia-android/src/org/lazarillo/familia/FamilyLinkDialog.java:339-389`, `apps/lazarilloos/scripts/connect_cloud.sh:78-86`, `connect_cloud.sh:179-220` | Añadir un alta por QR/enlace profundo o por código tecleado en el móvil, con el mismo canje de un solo uso y la misma RLS. | Un admin genera el código y el móvil lo canjea sin ordenador; el intento caducado se rechaza y se puede generar otro. |
| P0-3 | **La nube es un proyecto Supabase que la familia tiene que montar.** URL, clave anon, cuenta Auth, migraciones 001-016 y confirmación de email del usuario device. | `apps/familia-android/src/org/lazarillo/familia/CloudSettingsDialog.java:34-82`, `FamilyLinkDialog.java:36-43`, `connect_cloud.sh:129-148` | Ofrecer una nube gestionada o un asistente que cree/verifique el proyecto, aplique migraciones y compruebe RLS sin pedir SQL ni claves al usuario. | Un familiar crea su espacio y ve “conectado” sin tocar Supabase Studio, `.env` ni SQL; si algo falla, el error dice qué paso falta. |
| P0-4 | **Ningún aviso llega a una persona en tiempo real.** El móvil encola y sube a `elder_alert_messages`; la familia solo lo ve al abrir la app o con un sondeo inexacto de 5 min. No hay FCM/APNs. | `apps/lazarilloos/src/org/lazarillo/os/SosActivity.java:22-46`, `SosActivity.java:385-415`, `apps/familia-android/src/org/lazarillo/familia/AlertsPollScheduler.java:24-35`, `apps/familia-android/src/org/lazarillo/familia/MainActivity.java:142-151`, `apps/familia-ios/Sources/AlertsTab.swift:50-65` | Antes de cualquier piloto: mantener la marca de prueba en todos los avisos y añadir un aviso persistente en el inicio; después, push real con acuse y resolución. | La familia recibe un SOS en menos de 30 s con acuse; mientras no exista, el inicio del mayor y la app Familia dicen “modo prueba, no avisa a nadie” sin abrir el SOS. |
| P0-5 | **El PIN no tiene recuperación.** Sin PIN el panel no abre y la app Familia no puede escribirlo; el aprovisionado lo muestra una sola vez. | `HomeActivity.java:539-545`, `FamilyActivity.java:175-198`, `provision_phone.sh:150-167`, `LazarilloStore.java:462-469` | Reset autenticado desde la app Familia (admin) o un procedimiento USB documentado y probado; no dejar el panel en un callejón sin salida. | Un admin puede recuperar el acceso al panel sin fábrica, con registro de quién lo hizo y sin abrir el kiosco a cualquiera. |

### P1 — fricción seria antes de que una familia pueda vivir con ello

| ID | Hallazgo | Evidencia | Propuesta | Criterio de aceptación |
|---|---|---|---|---|
| P1-1 | **El perfil se puede elegir, pero no personalizar del todo.** La app solo ofrece interruptores de Radio, Banco y WhatsApp; Cámara, Mensajes, Mapas y “Más apps” no se pueden tocar, y no hay UI para `extra_apps`. | `PhoneScreen.java:87-103`, `FamilyActivity.java:119-130`, `ProfileDefaults.java:44-52`, `KioskPackages.java:111-121` | Añadir interruptores para todas las fichas `TOGGLEABLE` y un gestor de `extra_apps` con validación de paquete; el kiosco ya sabe aplicarlo. | La familia enciende/apaga cualquier ficha permitida y añade una app instalada; el móvil la muestra y el kiosco la abre, o explica por qué no. |
| P1-2 | **La letra del mayor no sigue la escala del sistema.** `Ui.text` usa `DIP`, no `SP`, y las fichas usan tamaños del perfil; una persona con baja visión depende del perfil, no de Ajustes. | `apps/lazarilloos/src/org/lazarillo/os/Ui.java:51-57`, `TileView.java:47`, `TileView.java:90-94` | Usar `SP`/autosize con validación de recorte o exponer un tamaño de letra en la app Familia; probar 1,3× y 2×. | Los textos crecen con la escala del sistema o con un control de la familia sin solaparse ni romper el cero scroll en los tres perfiles. |
| P1-3 | **Sin Device Owner, los permisos fallan en silencio.** Cámara, ubicación, notificaciones, registro de llamadas y almacenamiento no se piden; el servicio simplemente no arranca la ubicación y la cámara queda negra. | `LazarilloDeviceAdminReceiver.java:144-150`, `SimpleCameraActivity.java:212-267`, `LazarilloCoreService.java:258-262`, `PhotosActivity.java:136-160`, `SmsRoleStatus.java:31-44` | En modo no-owner, pedir permisos con pantalla propia y explicar el límite; en owner, comprobar el estado y mostrarlo en el panel. | Una instalación sin Device Owner muestra “sin permiso de cámara/ubicación” y un botón para concederlo, nunca una pantalla negra o un mapa vacío sin explicación. |
| P1-4 | **Datos viejos que parecen actuales.** La familia sigue viendo batería/posición de la última sincronización; `isLive` no caduca y la ubicación no comprueba `telemetryUpdatedAt`. | `apps/familia-android/src/org/lazarillo/familia/StatusScreen.java:175-208`, `StatusScreen.java:243-285`, `FamilyStore.java:1681-1699` | Umbral de frescura (p. ej. 15-30 min): chip “sin datos desde hace X”, mapa atenuado y acción “Actualizar”. | Si el móvil lleva más de 30 min sin subir, la app lo dice de forma visible y no presenta la posición como actual. |
| P1-5 | **La app Familia arranca con una familia de ejemplo que parece real.** Carmen, Paco, Manolo y Pilar, con contactos y medicinas, se cargan si no hay snapshot; solo la pestaña Estado avisa de “Modo prueba”. | `FamilyStore.java:160-161`, `Models.java:603-615`, `StatusScreen.java:71`, `MainActivity.java:45-46` | Primer arranque vacío o “modo demo” explícito con banner en todas las pestañas; cargar ejemplos solo si la persona los pide. | Una instalación nueva no muestra nombres, teléfonos ni medicinas inventadas como si fueran de la familia, o lleva “DEMO” visible en cada pestaña. |
| P1-6 | **No hay multi-familia en la app.** El estado de enlace devuelve una sola familia y el alta usa siempre `st.familyId`; la migración 016 admite `p_family_id`, pero la UI no deja elegir. | `FamilyLinkCore.java:42-64`, `FamilyLinkDialog.java:422-435`, `FamilySyncClient.java:109-157` | Selector de familia para quien pertenece a varias, o declarar explícitamente “una cuenta = una familia” y validarlo en el servidor. | Un admin de dos familias puede elegir a cuál da de alta al mayor; el mayor y sus datos quedan aislados por familia. |
| P1-7 | **Los roles HOME/SMS/DIALER no se piden desde la app.** El script los añade por ADB, algunos “best effort”; el panel solo pide DIALER y el estado SMS se muestra, pero no se puede corregir. | `provision_phone.sh:107-120`, `FamilyActivity.java:105-112`, `SmsRoleStatus.java:31-44` | En el panel: estado de cada rol y botón para solicitarlo; si Android no lo concede, explicar el límite sin prometer el filtro total. | La familia ve “SMS no concedido: el escudo solo verá algunos mensajes” y puede pedir el rol; tras el flujo, el estado cambia o se explica por qué no. |
| P1-8 | **Actualizar es una visita técnica.** No hay OTA, versión visible ni rollback; el APK con Device Owner se instala por USB y el propio aprovisionado desactiva ADB. | `build.sh:1-10`, `provision_phone.sh:220-235`, `SystemEventReceiver.java:21-28`, `docs/MARCA.md:37-44` | Documentar el procedimiento de actualización y exponer versión/salud en el panel; a medio plazo, un canal de actualización firmado. | Un técnico puede actualizar y volver atrás con una guía de una página; la familia ve la versión y “actualizado por última vez”. |
| P1-9 | **iOS no está compilado y no tiene notificaciones.** La UI de perfiles existe, pero no hay build verificado ni registro de push; los avisos solo se ven al refrescar. | `apps/familia-ios/Sources/AlertsTab.swift:50-65`, `apps/familia-ios/Sources/Models.swift:990-994`, `docs/PRODUCTO_ESTADO.md:48-52` | Compilar en macOS, ejecutar XCTest y añadir APNs antes de ofrecer iOS como app de familia. | Un iPhone recibe un aviso con la app cerrada y el build pasa en CI (cuando CI vuelva). |
| P1-10 | **Contraseña a la vista.** En iOS, `CloudSettingsView` precarga la contraseña guardada en el formulario; en Android se ha dejado en blanco en esta rama. | `apps/familia-ios/Sources/CloudSettingsView.swift:124-129`; `FamilyLinkDialog.java:76-101` | No precargar contraseñas; usar la guardada solo si el campo se deja vacío y avisar de que se hará. | La contraseña nunca se ve al abrir la pantalla; dejar el campo vacío mantiene la sesión y cambiarla pide escribirla. |
| P1-11 | **No hay recuperación de cuenta.** El alta no tiene “he olvidado mi contraseña”, no explica la confirmación por email más allá de un texto y no valida el correo antes de seguir. | `FamilyLinkDialog.java:57-165`, `FamilyLinkDialog.java:142-161` | Flujo de reset de Supabase Auth dentro de la app, con mensaje de “revisa tu correo” y estado de verificación. | Un familiar que olvida la contraseña puede recuperarla desde la app sin soporte técnico. |

### P2 — calidad, accesibilidad y soporte

| ID | Hallazgo | Evidencia | Propuesta | Criterio de aceptación |
|---|---|---|---|---|
| P2-1 | Los mensajes de error del mayor desaparecen a los 4,5 s; un “PIN incorrecto” o “app no disponible” puede perderse. | `HomeActivity.java:48`, `HomeActivity.java:570-575` | Errores críticos persistentes hasta que se toquen, o con botón “ENTENDIDO”. | Un “PIN incorrecto” sigue visible hasta que la persona lo cierra o vuelve a intentar. |
| P2-2 | El álbum del mayor depende de carpetas externas de WhatsApp/DCIM; en Android moderno sin permiso o con scoped storage puede quedar vacío. | `PhotosActivity.java:136-160` | Estado “sin fotos” con explicación y una vía para que la familia suba fotos al espacio de la app. | Si no hay fotos accesibles, la pantalla lo explica y ofrece una alternativa, sin quedarse en un álbum vacío. |
| P2-3 | La app Familia usa 12-15 sp en pies y chips; para cuidadores mayores puede ser pequeño, aunque respeta la escala del sistema. | `apps/familia-android/src/org/lazarillo/familia/Ui.java:156-175` | Subir el mínimo de texto y ofrecer “texto grande” en la app Familia. | Un cuidador de 70 años lee los pies sin acercarse o activa un modo de texto grande. |
| P2-4 | La lista de Avisos se corta en 50 y no pagina ni permite filtrar por tipo. | `FamilyStore.java:1507-1508`, `AlertsScreen.java:45-58` | Paginación o “ver más” y filtro por SOS/escudo/pulsera. | Se pueden consultar avisos antiguos y filtrar por tipo sin perder los 50 más recientes. |
| P2-5 | Las capturas de perfil de Familia muestran siempre 2 columnas, también en Esencial, por limitación cosmética. | `docs/PERFILES-SIMPLIFICACION.md:74-75` | Reflejar las columnas reales del perfil en la miniatura. | La vista previa de Esencial muestra 1 columna, Medio 2 y Avanzado 3. |
| P2-6 | El panel técnico se descubre con una pulsación larga de 4 s en la franja de la hora; no hay pista visible. | `HomeActivity.java:100-102`, `HomeActivity.java:537-568` | Mantenerlo oculto al mayor, pero documentarlo en la guía de familia y en la app (fuera del inicio). | La guía de familia explica cómo entrar y qué hacer si no hay PIN. |
| P2-7 | La lista “Todas las aplicaciones” del panel incluye Play Store y Ajustes para el técnico; con el PIN compartido se abre una puerta de escape. | `FamilyActivity.java:229-232` | Advertir en el panel y exigir confirmación al abrir apps de sistema, sin cambiar el kiosco. | Abrir Play Store o Ajustes desde el panel pide confirmación explícita. |

## 5. Los 10 huecos que más impiden que un familiar lo instale y use sin ayuda técnica

1. **No hay instalación de consumo.** Es un APK compilado y firmado a mano,
   instalado con `adb`, Android SDK/JDK y `dpm set-device-owner`
   (`provision_phone.sh:1-13`, `provision_phone.sh:96-102`, `build.sh:1-10`).
   *Aceptación:* instalador de una página o “requiere técnico” explícito.
2. **La nube exige montar Supabase.** URL, clave anon, Auth, migraciones
   001-016 y confirmación de email (`CloudSettingsDialog.java:34-82`,
   `connect_cloud.sh:129-148`). *Aceptación:* nube gestionada o asistente que
   valide todo sin SQL ni claves.
3. **La cuenta no tiene recuperación.** Sin “olvidé mi contraseña” ni
   verificación guiada (`FamilyLinkDialog.java:57-165`). *Aceptación:* reset
   desde la app.
4. **Enlazar el mayor exige `.env`, cable y USB.** El código de 12 hex se
   copia a `LAZARILLO_DEVICE_CLAIM_CODE` y se canjea con un script
   (`FamilyLinkDialog.java:339-389`, `connect_cloud.sh:179-220`).
   *Aceptación:* QR o código tecleado en el móvil.
5. **El PIN no se puede recuperar.** Sin PIN el panel no abre y solo el
   aprovisionado lo muestra una vez (`HomeActivity.java:539-545`,
   `provision_phone.sh:150-167`). *Aceptación:* reset autenticado o
   procedimiento USB probado.
6. **No hay aviso real a la familia.** El SOS es local/simulado y la app
   Familia sondea cada 5 min; no hay FCM/APNs (`SosActivity.java:385-415`,
   `AlertsPollScheduler.java:24-35`). *Aceptación:* push con acuse o aviso
   permanente de “modo prueba”.
7. **Los roles no están garantizados.** HOME/SMS/DIALER se piden por ADB y el
   SMS es best effort (`provision_phone.sh:107-120`, `SmsRoleStatus.java:31-44`).
   *Aceptación:* estado y solicitud desde el panel, con límites honestos.
8. **Actualizar y dar soporte exige USB.** No hay OTA, versión ni rollback
   (`build.sh:1-10`, `provision_phone.sh:220-235`). *Aceptación:* guía de
   actualización de una página + versión visible.
9. **El primer arranque confunde.** Familia de ejemplo (Carmen/Paco/Manolo/
   Pilar), términos `admin`/`viewer` y datos técnicos de Supabase
   (`FamilyStore.java:160-161`, `Models.java:603-615`,
   `FamilyLinkDialog.java:297-323`). *Aceptación:* bienvenida en español llano
   y ejemplos solo en modo demo explícito.
10. **Los perfiles no se gestionan del todo.** Solo Radio, Banco y WhatsApp
    tienen interruptor; no hay UI para Cámara, Mensajes, Mapas, “Más apps” ni
    `extra_apps` (`PhoneScreen.java:87-103`, `ProfileDefaults.java:44-52`).
    *Aceptación:* todas las fichas y apps permitidas se pueden activar/desactivar
    con el kiosco actual.

## 6. Correcciones pequeñas aplicadas en esta rama

| Cambio | Archivo | Por qué | Criterio de aceptación |
|---|---|---|---|
| Mensaje honesto si no hay PIN: ya no dice “configúralo desde la app Familia”, que no puede. | `HomeActivity.java:539-545` | Evitaba un callejón sin salida y una instrucción falsa. | Sin PIN se explica que se pone en el aprovisionado USB. |
| Etiqueta y diálogo del PIN del panel: “necesario para abrirlo”, no “ahora entra cualquiera”. | `FamilyActivity.java:175-198` | La etiqueta anterior contradecía el bloqueo real del inicio. | Un técnico entiende que sin PIN no hay panel. |
| Confirmación antes de liberar Device Owner. | `FamilyActivity.java:157-170` | Era una acción destructiva de un solo toque. | “Liberar” pide confirmación y explica que habrá que reprovisionar. |
| Edad opcional en el asistente de perfil. | `ProfileSection.java:58-96`, `ProfileSuggestTest.java:43-50` | El diseño dice “solo orienta”, pero sin edad no aparecía sugerencia y el alta se quedaba sin salida. | Se responde a las tres preguntas y hay sugerencia aunque la edad esté vacía. |
| Validación de edad antes de darla de alta. | `FamilyLinkCore.java:80-90`, `FamilyLinkDialog.java:426-438`, `FamilyLinkCoreTest.java:50-64` | Un texto no numérico hacía que el botón pareciera muerto. | Una edad inválida muestra un aviso claro y no envía nada. |
| Campo de contraseña en blanco en el alta de Android, con pista «en blanco: usa la guardada». | `FamilyLinkDialog.java:76-101` | Deja explícito el comportamiento y no depende de volcar el secreto guardado en un campo visible. | El campo nace vacío; si hay una guardada, entrar sin teclearla funciona y el texto lo explica. |
| “Más apps”: si la app no está instalada, se dice en pantalla y en voz alta. | `MoreAppsActivity.java:128-138` | Antes el toque no hacía nada (error silencioso). | Tocar una fila gris explica que falta y no lleva a ninguna tienda. |
| Cámara: sin cámara/permiso y al fallar el guardado se avisa. | `SimpleCameraActivity.java:170-180`, `SimpleCameraActivity.java:212-267` | La pantalla negra o el fallo mudo no decían qué pasó. | Hay mensaje visible y hablado en ambos casos. |
| El 112 se etiqueta “MARCAR EL 112”. | `SosActivity.java:199-207` | `ACTION_DIAL` no inicia la llamada; el texto anterior prometía de más. | El mayor entiende que tiene que confirmar en el marcador. |
| Nota de foto de contacto actualizada. | `ContactsScreen.java:432-438` | Decía “todavía no se envía” mientras el código ya la sube y el móvil la descarga. | La familia sabe que la foto viaja por la nube y qué pasa si falla. |

## 7. Lo que no se ha tocado (a propósito)

- No se ha cambiado el núcleo de seguridad: SOS, motor de alertas, PIN,
  kiosco, RLS, 112 y perfiles siguen igual.
- No se han añadido canales de aviso, FCM, OTA, multi-familia ni gestores de
  `extra_apps`: son propuestas de producto, no parches de esta auditoría.
- No se ha tocado `LICENSE.apps` ni se ha reintroducido el nombre anterior.
- No se han añadido claims de seguridad, salud o teleasistencia.

## 8. Verificación ejecutada en este entorno

| Comprobación | Resultado | Alcance |
|---|---|---|
| `python scripts/check_branding.py .` | Pendiente de ejecutar al cerrar la rama; se espera verde. | Nombre anterior fuera de `LICENSE.apps`. |
| Escáner de secretos (`Indoor-UWB/security/secretos.py`) | Pendiente de ejecutar. | Heurístico; no prueba ausencia total. |
| `git diff --check` | Pendiente al cerrar la rama. | Espacios y errores de diff. |
| Enlaces relativos de este documento | Comprobados a mano contra los archivos del repo. | No hay comprobador de enlaces en el repo. |
| Tests Android (`apps/lazarilloos/tests/run.sh`, `apps/familia-android/tests/run.sh`) | **NO EJECUTADOS**: no hay `ANDROID_SDK_ROOT`, JDK 17 ni Bash utilizable. | Los `@Test` citados son estáticos (LEÍDO), no una ejecución. |
| iOS XCTest | **NO EJECUTADOS**: sin macOS/Xcode. | 6 XCTest escritos. |
| Supabase local | **NO EJECUTADO** en esta pasada. | No se afirma que RLS esté verde. |
| Móvil real / hardware | **NO PROBADO**. | Todo el recorrido es lectura de código. |

## 9. Prueba de aceptación mínima con una familia real (antes de decir “listo”)

1. Un familiar sin conocimientos técnicos instala la app del mayor y la app
   Familia siguiendo solo la guía, sin ADB ni `.env`.
2. Crea su cuenta, recupera la contraseña y enlaza el móvil del mayor por
   código/QR, sin ordenador.
3. Elige perfil y enciende/apaga Cámara, Mensajes, Mapas, WhatsApp y “Más
   apps”; el móvil lo refleja en menos de 3 min.
4. Llama desde la ficha del mayor y comprueba la pantalla XXL; el rol se ve y
   se puede corregir desde el panel.
5. Pulsa AYUDA, cancela, vuelve a pulsar y comprueba que la familia recibe el
   aviso en menos de 30 s (o que el móvil dice claramente que es una prueba).
6. Apaga la red del móvil 30 min: la familia ve “sin datos desde hace X”, no
   una batería vieja como actual.
7. Pierde el PIN: lo recupera sin fábrica.
8. Actualiza el APK siguiendo la guía y comprueba que el kiosco, los datos y
   el PIN siguen ahí.

Si 1, 2, 4, 5 y 7 no pasan, LazarilloOS sigue siendo un prototipo técnico, no
un producto que una familia pueda instalar y usar sin ayuda.

## 10. Archivos tocados por esta auditoría

- `docs/AUDITORIA-OS.md`
- `apps/lazarilloos/src/org/lazarillo/os/HomeActivity.java`
- `apps/lazarilloos/src/org/lazarillo/os/FamilyActivity.java`
- `apps/lazarilloos/src/org/lazarillo/os/MoreAppsActivity.java`
- `apps/lazarilloos/src/org/lazarillo/os/SimpleCameraActivity.java`
- `apps/lazarilloos/src/org/lazarillo/os/SosActivity.java`
- `apps/familia-android/src/org/lazarillo/familia/ContactsScreen.java`
- `apps/familia-android/src/org/lazarillo/familia/FamilyLinkCore.java`
- `apps/familia-android/src/org/lazarillo/familia/FamilyLinkDialog.java`
- `apps/familia-android/src/org/lazarillo/familia/ProfileSection.java`
- `apps/familia-android/tests/src/org/lazarillo/familia/FamilyLinkCoreTest.java`
- `apps/familia-android/tests/src/org/lazarillo/familia/ProfileSuggestTest.java`
