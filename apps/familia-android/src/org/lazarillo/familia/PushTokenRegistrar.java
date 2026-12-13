package org.lazarillo.familia;

/**
 * Fuente del token FCM de este móvil.
 *
 * Sin SDK de Firebase en la app (cuenta/proyecto pendientes) la fuente
 * por defecto no tiene token y devuelve null: el registro queda en
 * no-op aunque se encendiera el flag, y el canal sigue siendo el sondeo
 * (AlertsPollScheduler). Cuando se añada Firebase, su
 * FirebaseMessagingService instala aquí la fuente real y llama a
 * FamilyStore.registerPushToken(token) en onNewToken; nada más cambia.
 */
final class PushTokenRegistrar {
    private PushTokenRegistrar() {}

    interface TokenSource {
        /** Token FCM actual, o null si aún no hay (sin Firebase, sin red…). */
        String currentToken();
    }

    private static volatile TokenSource source = () -> null;

    static void installSource(TokenSource s) {
        if (s != null) source = s;
    }

    static String currentToken() {
        try {
            return source.currentToken();
        } catch (Exception e) {
            return null;
        }
    }
}
