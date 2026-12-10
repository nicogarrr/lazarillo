package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.security.GeneralSecurityException;
import java.security.KeyStoreException;

import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/**
 * Cifrado de secretos (contraseña y tokens): AES/GCM con prefijo enc:v1:, texto plano
 * aceptado al leer (migración) y degradación a plano si el Keystore no está (Robolectric).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SecretCryptoTest {

    private SecretCrypto.KeySource original;

    @Before
    public void rememberKeySource() {
        original = SecretCrypto.keySource;
    }

    @After
    public void restoreKeySource() {
        SecretCrypto.keySource = original;
    }

    private static SecretKey aesKey() throws Exception {
        KeyGenerator generator = KeyGenerator.getInstance("AES");
        generator.init(128);  // 128 evita el límite de política de JCE en JDKs antiguos
        return generator.generateKey();
    }

    @Test
    public void roundTripAesGcmConPrefijoYIvAleatorio() throws Exception {
        SecretKey key = aesKey();
        String first = SecretCrypto.encryptWith(key, "contraseña con acentos y ñ");
        String second = SecretCrypto.encryptWith(key, "contraseña con acentos y ñ");
        assertTrue(first.startsWith(SecretCrypto.PREFIX));
        assertFalse("cada cifrado usa un IV nuevo", first.equals(second));
        assertEquals("contraseña con acentos y ñ", SecretCrypto.decryptWith(key, first));
    }

    @Test
    public void textoPlanoSeAceptaAlLeer() {
        assertFalse(SecretCrypto.isEncrypted("sin-cifrar"));
        assertEquals("sin-cifrar", SecretCrypto.decrypt("sin-cifrar"));
        assertEquals("", SecretCrypto.decrypt(null));
        assertEquals("", SecretCrypto.decrypt(""));
    }

    @Test
    public void fallbackATextoPlanoSinKeystore() {
        SecretCrypto.keySource = () -> {
            throw new KeyStoreException("sin AndroidKeyStore (Robolectric)");
        };
        assertEquals("secreto", SecretCrypto.encrypt("secreto"));
        assertFalse(SecretCrypto.isEncrypted("secreto"));
        assertEquals("secreto", SecretCrypto.decrypt("secreto"));
    }

    @Test
    public void cifradoManipuladoNoDevuelveBasura() throws Exception {
        SecretKey key = aesKey();
        SecretCrypto.keySource = () -> key;
        String encrypted = SecretCrypto.encrypt("secreto");
        assertTrue(SecretCrypto.isEncrypted(encrypted));
        int pos = encrypted.length() - 10;
        char at = encrypted.charAt(pos);
        String tampered = encrypted.substring(0, pos)
                + (at == 'A' ? 'B' : 'A')
                + encrypted.substring(pos + 1);
        try {
            SecretCrypto.decryptWith(key, tampered);
            fail("GCM debe rechazar el dato manipulado");
        } catch (GeneralSecurityException expected) {
            // etiqueta de autenticación incorrecta
        }
        assertEquals("", SecretCrypto.decrypt(tampered));
    }
}
