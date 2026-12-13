package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * Registro de token push (028) tras flag apagado: validacion espejo de la
 * RPC y decision de registrar sin repetir. Puro, sin Robolectric ni red.
 */
public class PushTokenCoreTest {

    private static final String TOKEN =
            "fcmToken_123:APA91bExample-Token_0123456789abcdef";

    @Test
    public void flagApagadoPorDefecto() {
        assertFalse("registrar exige Firebase + piloto: flag apagado",
                PushTokenCore.REGISTRATION_ENABLED);
        assertFalse(PushTokenCore.shouldRegister(
                PushTokenCore.REGISTRATION_ENABLED, true, true, TOKEN, ""));
    }

    @Test
    public void validaFormaFcmComoLaRpc() {
        assertTrue(PushTokenCore.isValidFcmToken(TOKEN));
        assertTrue(PushTokenCore.isValidFcmToken("  " + TOKEN + "  "));
        assertFalse(PushTokenCore.isValidFcmToken(null));
        assertFalse(PushTokenCore.isValidFcmToken(""));
        assertFalse(PushTokenCore.isValidFcmToken("corto"));
        assertFalse(PushTokenCore.isValidFcmToken(TOKEN + " con espacios"));
        assertFalse(PushTokenCore.isValidFcmToken(TOKEN + "/barra"));
        assertFalse(PushTokenCore.isValidFcmToken(TOKEN + "\"comilla"));
        StringBuilder largo = new StringBuilder();
        for (int i = 0; i < 1025; i++) largo.append('a');
        assertFalse(PushTokenCore.isValidFcmToken(largo.toString()));
    }

    @Test
    public void soloRegistraConFlagNubeSesionYTokenNuevo() {
        assertTrue(PushTokenCore.shouldRegister(true, true, true, TOKEN, ""));
        assertTrue(PushTokenCore.shouldRegister(true, true, true, TOKEN, null));
        assertFalse("sin nube no",
                PushTokenCore.shouldRegister(true, false, true, TOKEN, ""));
        assertFalse("sin sesion la RPC no sabe de quien es",
                PushTokenCore.shouldRegister(true, true, false, TOKEN, ""));
        assertFalse("token invalido no sube",
                PushTokenCore.shouldRegister(true, true, true, "malo", ""));
        assertFalse("mismo token ya registrado no se repite",
                PushTokenCore.shouldRegister(true, true, true, TOKEN,
                        PushTokenCore.tokenHash(TOKEN)));
        assertTrue("token rotado si se registra",
                PushTokenCore.shouldRegister(true, true, true, TOKEN + "x",
                        PushTokenCore.tokenHash(TOKEN)));
    }

    @Test
    public void hashEstableSinGuardarElToken() {
        String hash = PushTokenCore.tokenHash(TOKEN);
        assertEquals(64, hash.length());
        assertEquals(hash, PushTokenCore.tokenHash(TOKEN));
        assertFalse(hash.contains(TOKEN));
    }

    @Test
    public void cuerposRpc() {
        assertEquals("{\"p_provider\":\"fcm\",\"p_token\":\"" + TOKEN
                        + "\",\"p_platform\":\"android\"}",
                PushTokenCore.registerBody(TOKEN));
        assertEquals("{\"p_provider\":\"fcm\",\"p_token\":\"" + TOKEN + "\"}",
                PushTokenCore.unregisterBody(TOKEN));
    }

    @Test
    public void sinFirebaseNoHayToken() {
        // La fuente por defecto (sin SDK) devuelve null: no-op honesto.
        assertEquals(null, PushTokenRegistrar.currentToken());
    }
}
