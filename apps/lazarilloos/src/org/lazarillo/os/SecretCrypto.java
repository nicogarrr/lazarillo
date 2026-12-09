package org.lazarillo.os;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Log;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Base64;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Cifrado en reposo de los secretos locales (contraseña del usuario device,
 * palabra secreta, PIN del panel familiar y tokens de sesión) con una clave
 * AES/GCM del AndroidKeyStore. El formato guardado es "enc:v1:" + Base64(iv||ciphertext).
 *
 * Si el Keystore no está disponible (tests de host sin proveedor, dispositivo
 * roto), se cae a texto plano en vez de romper el arranque: el dato sigue
 * funcionando y la app no pierde la sesión. Un valor sin el prefijo se
 * devuelve tal cual, lo que permite migrar los valores planos heredados.
 */
public final class SecretCrypto {
    private static final String TAG = "LazarilloSecrets";
    public static final String PREFIX = "enc:v1:";
    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String ALIAS = "lazarilloos_secret_v1";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int GCM_TAG_BITS = 128;
    private static final int IV_BYTES = 12;

    private SecretCrypto() {}

    public static boolean isEncrypted(String value) {
        return value != null && value.startsWith(PREFIX);
    }

    /** Cifra un secreto; si el Keystore falla devuelve el texto plano (fallback). */
    public static String encrypt(String plain) {
        if (plain == null) return "";
        if (plain.isEmpty()) return "";
        try {
            Cipher cipher = Cipher.getInstance(TRANSFORMATION);
            cipher.init(Cipher.ENCRYPT_MODE, key());
            byte[] iv = cipher.getIV();
            byte[] enc = cipher.doFinal(plain.getBytes(StandardCharsets.UTF_8));
            byte[] out = new byte[iv.length + enc.length];
            System.arraycopy(iv, 0, out, 0, iv.length);
            System.arraycopy(enc, 0, out, iv.length, enc.length);
            return PREFIX + Base64.getEncoder().encodeToString(out);
        } catch (Exception e) {
            Log.w(TAG, "cifrado no disponible; se usa texto plano", e);
            return plain;
        }
    }

    /**
     * Descifra un valor guardado. Los valores sin prefijo son texto plano
     * heredado y se devuelven tal cual. Si el cifrado está roto (clave
     * perdida) se devuelve "" en vez de exponer el Base64 como contraseña.
     */
    public static String decrypt(String stored) {
        if (stored == null || stored.isEmpty()) return "";
        if (!isEncrypted(stored)) return stored;
        try {
            byte[] all = Base64.getDecoder().decode(stored.substring(PREFIX.length()));
            if (all.length <= IV_BYTES) return "";
            Cipher cipher = Cipher.getInstance(TRANSFORMATION);
            cipher.init(Cipher.DECRYPT_MODE, key(),
                    new GCMParameterSpec(GCM_TAG_BITS, all, 0, IV_BYTES));
            byte[] plain = cipher.doFinal(all, IV_BYTES, all.length - IV_BYTES);
            return new String(plain, StandardCharsets.UTF_8);
        } catch (Exception e) {
            Log.w(TAG, "no se pudo descifrar un secreto guardado", e);
            return "";
        }
    }

    private static SecretKey key() throws Exception {
        KeyStore ks = KeyStore.getInstance(KEYSTORE);
        ks.load(null);
        if (!ks.containsAlias(ALIAS)) {
            KeyGenerator kg = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
            kg.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build());
            kg.generateKey();
        }
        KeyStore.Entry entry = ks.getEntry(ALIAS, null);
        return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
    }
}
