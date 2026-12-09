package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * P1 (auditoría 9-dic): cifrado en reposo de secretos con fallback a texto
 * plano. En el host el AndroidKeyStore puede no existir: el round-trip debe
 * funcionar igual (cifrado real o fallback), y los valores planos heredados
 * deben leerse sin romper.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SecretCryptoTest {

    @Test
    public void roundTripDevuelveElMismoSecreto() {
        String secreto = "Contraseña-del-móvil-123";
        String guardado = SecretCrypto.encrypt(secreto);
        assertEquals(secreto, SecretCrypto.decrypt(guardado));
        // Si el Keystore está disponible se guarda cifrado; si no, fallback plano.
        if (SecretCrypto.isEncrypted(guardado)) {
            assertFalse(guardado.contains(secreto));
        } else {
            assertEquals(secreto, guardado);
        }
    }

    @Test
    public void mismoTextoDosCifradosDistintosPorElIv() {
        String once = SecretCrypto.encrypt("secreto");
        String twice = SecretCrypto.encrypt("secreto");
        if (SecretCrypto.isEncrypted(once)) {
            assertFalse("GCM usa IV aleatorio", once.equals(twice));
        }
        assertEquals("secreto", SecretCrypto.decrypt(once));
        assertEquals("secreto", SecretCrypto.decrypt(twice));
    }

    @Test
    public void unValorPlanoHeredadoSeDevuelveTalCual() {
        assertFalse(SecretCrypto.isEncrypted("clave-antigua"));
        assertEquals("clave-antigua", SecretCrypto.decrypt("clave-antigua"));
    }

    @Test
    public void vaciosYNulosNoRompen() {
        assertEquals("", SecretCrypto.encrypt(null));
        assertEquals("", SecretCrypto.encrypt(""));
        assertEquals("", SecretCrypto.decrypt(null));
        assertEquals("", SecretCrypto.decrypt(""));
    }

    @Test
    public void unCifradoCorruptoNoSeExponeComoSecreto() {
        assertEquals("", SecretCrypto.decrypt(SecretCrypto.PREFIX + "esto-no-es-base64"));
        assertTrue(SecretCrypto.isEncrypted(SecretCrypto.PREFIX + "x"));
    }
}
