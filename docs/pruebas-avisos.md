# Pruebas manuales: centro de avisos mejorado (caducidad, historial y voz de llegada)

Probar en un móvil con LazarilloOS, la **migración 019** y usuarios autenticados:
el dispositivo asignado al mayor y un familiar con rol admin o viewer.

## Caducidad (D13)

1. Llama al móvil de la mayor desde un **contacto** suyo y cuelga sin que coja. La tarjeta de
   llamada perdida sale al instante; debe seguir ahí 24 h y desaparecer después.
2. Manda un SMS desde un contacto: caduca a las 48 h.
3. Manda un SMS desde un número que **no** está en sus contactos (sin enlaces): caduca a las 12 h.
4. Abre un aviso en la pantalla de Aviso: a las 2 h de haberlo visto desaparece solo.
5. Un SMS con enlace de un desconocido no llega nunca (escudo anti-estafa) y queda registrado
   para la familia por AlertEngine.

## Llegada: chime, pantalla y voz

6. Con el móvil en reposo (pantalla apagada), provoca una llamada perdida: la pantalla se
   enciende unos segundos, suena un aviso suave y la voz dice «… te ha llamado. Toca la tarjeta
   de arriba.»
7. Durante una llamada en curso, manda un SMS: no suena el chime; la voz espera a que cuelgue
   (máximo 2 min) y entonces anuncia el mensaje.
8. Con el teléfono silenciado no se oye ni el chime ni la voz; la tarjeta sí aparece.
9. Un número oculto se muestra y se dice como «NÚMERO OCULTO», nunca con datos de más.

## Historial de 7 días para la familia (migración 019)

10. Deja caducar un aviso (o ábrelo y espera 2 h) con la nube conectada: en la siguiente
    sincronización aparece una fila en `elder_expired_notices` con quién (solo si es contacto),
    cuándo pasó, cuándo lo vio y cuándo caducó. El texto del SMS no se guarda nunca.
11. Un aviso de un desconocido sube como «número desconocido». No se sube ningún número.
12. Cada aviso caducado se sube una sola vez aunque se sincronice muchas veces.
13. En SQL: las filas de más de 7 días no se devuelven (política) y se borran en cada subida
    (disparador); nunca hay más de 60 por mayor.

14. En Familia Android y iOS, abre **Estado > Avisos que ya no ve** y actualiza. Comprueba
    el tipo y la hora del aviso, y «Lo abrió» o «No lo abrió» según el dato del móvil.
15. Cambia de mayor: no se mezclan avisos. Antes de aplicar 019, el historial se muestra como
    no disponible y las demás tarjetas siguen funcionando.

`supabase/tests/test_019_expired_notices.sql` cubre aislamiento por familia y mayor,
privacidad, marcas de visto y exclusión de filas viejas. Las pruebas de cliente viven en
`ExpiredNoticeTest` (Android, Robolectric) y `ExpiredNoticeTests` (iOS, XCTest).
