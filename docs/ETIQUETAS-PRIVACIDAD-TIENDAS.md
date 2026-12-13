# Etiquetas de privacidad de tienda (preparadas, sin publicar)

Estado: 2026-12-13, versión 2.1. No hay cuentas de Google Play ni de
Apple Developer y nada está publicado: esto es lo que habrá que declarar
tal cual cuando existan, derivado del código, para que la ficha no mienta.
La guarda `scripts/check_distribution.py` exige que cada categoría de
`apps/familia-ios/PrivacyInfo.xcprivacy` aparezca aquí; si una categoría
deja de recogerse, se retira del manifiesto, de esta tabla y de la ficha
a la vez. Revisar contra el binario final antes de enviar: una etiqueta
preparada sobre el código no sustituye la revisión de la build enviada.

Hechos comunes a Familia Android e iOS:

- Sin publicidad, sin analítica de terceros, sin rastreo entre apps y
  sin venta de datos. Nada se usa para marketing ni para perfilar.
- Los datos van al Supabase de la propia familia (cuenta del familiar),
  cifrados en tránsito (HTTPS; `usesCleartextTraffic=false` en Android).
  Supabase actúa como encargado del tratamiento, no como destinatario
  comercial: en Play se declara recogida, no compartida con terceros
  para sus propios fines.
- Todo lo recogido está ligado a la cuenta y solo sirve para que la app
  funcione (avisos, medicinas, agenda, contactos, ubicación del mayor).

## Familia iOS — App Store (etiqueta de privacidad)

Debe cuadrar 1:1 con `PrivacyInfo.xcprivacy` (sin tracking, todo
`Linked=true`, propósito único App Functionality):

| Categoría Apple | Qué es aquí |
|---|---|
| EmailAddress | Email de la cuenta del familiar |
| Name | Nombre del familiar y de los contactos del mayor |
| PhoneNumber | Teléfonos de los contactos |
| PhotosorVideos | Fotos de caras, marco familiar y cajas de medicinas |
| Health | Medicinas, horarios y confirmaciones de toma |
| PreciseLocation | Ubicación del mayor que la familia consulta |
| OtherUserContent | Agenda, citas y textos de avisos |
| AudioData | Voz grabada por el familiar para el aviso de la medicina (se sube y suena en el móvil del mayor) |
| UserID | ID de la cuenta Supabase al que va ligado todo lo demás |

Condicional, NO declarar hasta que exista en la build enviada: si se
enciende el push (hoy tras flag, sin entitlement `aps-environment` ni
registro de token activo), el token APNs es `DeviceID` ligado a la
cuenta para App Functionality, y entra en el manifiesto, aquí y en la
ficha en el mismo cambio que lo encienda.

## Familia Android — Google Play (Data Safety)

Solo `INTERNET`, notificaciones y arranque tras reinicio en el
manifiesto; sin micrófono (`RECORD_AUDIO` ausente: Android no graba la
voz, eso hoy es de iOS). Declarar recogido, no compartido, cifrado en
tránsito, necesario para funcionar (no opcional salvo fotos):

| Categoría Play | Qué es aquí |
|---|---|
| Personal info → Email address | Cuenta del familiar |
| Personal info → Name | Familiar y contactos |
| Personal info → Phone number | Contactos |
| Personal info → User IDs | ID de cuenta Supabase |
| Photos and videos → Photos | Caras, marco y cajas de medicinas |
| Health and fitness → Health info | Medicinas y confirmaciones |
| Location → Precise location | Ubicación del mayor consultada por la familia |
| Messages / Other user-generated content | Agenda, citas y avisos |
| Audio → Voice or sound recordings | Solo si la build enviada sube audios; hoy Android no graba: verificar antes de declarar |

Condicional igual que en iOS: token FCM = «Device or other IDs» solo
cuando el push real esté encendido en la build enviada.

Play además exige, y hoy NO existe (bloqueo de Nico, no se inventa):
política de privacidad en URL pública, y borrado de cuenta dentro de la
app más URL web de solicitud de borrado (la app crea cuentas). Sin eso
la ficha se rechaza aunque la tabla sea correcta.

## LazarilloOS (kiosco del mayor) — no va a tienda

Vía realista: instalación directa/MDM, no Play pública (Device Owner,
`QUERY_ALL_PACKAGES`, SMS/registro de llamadas, ubicación en segundo
plano, alarma exacta y full-screen intent son permisos restringidos con
declaración y revisión). Si algún día se intentara Play, habría que
declarar además contactos, SMS, registro de llamadas, ubicación precisa
en segundo plano, fotos, audio del micrófono de confirmación («TOCA Y
DI QUE SÍ», un turno tras toque, sin escucha continua) y la lista de
apps instaladas, con las declaraciones de permisos restringidos
correspondientes. No preparar esa ficha hasta decidirlo: declararla mal
es peor que no tenerla.
