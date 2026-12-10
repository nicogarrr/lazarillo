package org.lazarillo.familia;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Base64;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Secretos de la app (contraseña del login y tokens de sesión) cifrados con una clave
 * AES/GCM que vive en el AndroidKeyStore y no sale del dispositivo.
 *
 * Formato guardado: "enc:v1:" + base64(IV || texto cifrado). Los valores sin ese prefijo
 * se aceptan tal cual (datos de versiones anteriores) y se vuelven a cifrar al guardarlos.
 * Si el AndroidKeyStore no está disponible (Robolectric, dispositivos sin keystore) se
 * degrada a texto plano en vez de romper el arranque: el dato sigue funcionando, solo no
 * queda cifrado. Nunca se registra el valor ni la clave.
 */
final class SecretCrypto {
    static final String PREFIX = "enc:v1:";

    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String ALIAS = "familia_secrets_v1";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    /** Fuente de la clave; inyectable en los tests para simular un keystore ausente. */
    interface KeySource {
        SecretKey key() throws Exception;
    }

    static KeySource keySource = SecretCrypto::androidKey;

    private SecretCrypto() {}

    static boolean isEncrypted(String value) {
        return value != null && value.startsWith(PREFIX);
    }

    /** Cifra un secreto; devuelve el valor tal cual si está vacío o si no hay keystore. */
    static String encrypt(String plain) {
        if (plain == null || plain.isEmpty()) return plain == null ? "" : plain;
        if (isEncrypted(plain)) return plain;
        try {
            return encryptWith(keySource.key(), plain);
        } catch (Throwable t) {
            return plain;
        }
    }

    /** Descifra un secreto guardado; texto plano se devuelve igual (migración al leer). */
    static String decrypt(String stored) {
        if (stored == null || stored.isEmpty()) return "";
        if (!isEncrypted(stored)) return stored;
        try {
            return decryptWith(keySource.key(), stored);
        } catch (Throwable t) {
            // Clave perdida o dato corrupto: mejor vacío que enseñar el cifrado como contraseña.
            return "";
        }
    }

    static String encryptWith(SecretKey key, String plain) throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, key);
        byte[] iv = cipher.getIV();
        byte[] cipherText = cipher.doFinal(plain.getBytes(StandardCharsets.UTF_8));
        byte[] all = new byte[iv.length + cipherText.length];
        System.arraycopy(iv, 0, all, 0, iv.length);
        System.arraycopy(cipherText, 0, all, iv.length, cipherText.length);
        return PREFIX + Base64.getEncoder().encodeToString(all);
    }

    static String decryptWith(SecretKey key, String stored) throws GeneralSecurityException {
        if (!isEncrypted(stored)) return stored == null ? "" : stored;
        byte[] all = Base64.getDecoder().decode(stored.substring(PREFIX.length()));
        if (all.length <= IV_BYTES) throw new GeneralSecurityException("dato cifrado demasiado corto");
        byte[] iv = java.util.Arrays.copyOfRange(all, 0, IV_BYTES);
        byte[] cipherText = java.util.Arrays.copyOfRange(all, IV_BYTES, all.length);
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, iv));
        return new String(cipher.doFinal(cipherText), StandardCharsets.UTF_8);
    }

    private static SecretKey androidKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
        keyStore.load(null);
        if (!keyStore.containsAlias(ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .setRandomizedEncryptionRequired(true)
                    .build());
            generator.generateKey();
        }
        return (SecretKey) keyStore.getKey(ALIAS, null);
    }
}
