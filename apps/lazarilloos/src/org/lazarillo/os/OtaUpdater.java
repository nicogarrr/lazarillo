package org.lazarillo.os;

import android.app.PendingIntent;
import android.app.admin.DevicePolicyManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * OTA del kiosco con PackageInstaller, tras flag APAGADO por defecto.
 *
 * Nada de esto corre hasta que el provisionado lo enciende por ADB
 * (OtaConfigReceiver, protegido con DUMP como CloudConfigReceiver) con la
 * URL HTTPS del manifiesto. La decisión de instalar es de OtaUpdateCore
 * (firma, versionCode y rollback forward-fix según el piloto); aquí solo se
 * descarga, se verifica y se entrega a PackageInstaller:
 *
 * 1. Manifiesto JSON por HTTPS (tope 64 KiB, sin redirecciones).
 * 2. OtaUpdateCore.decide contra la firma/versionCode REALES instalados.
 * 3. Descarga del APK calculando su SHA-256; si no es el declarado, se
 *    borra y no se instala. Tamaño exacto si el manifiesto lo declara.
 * 4. El archivo descargado se re-verifica como paquete (nombre, versionCode
 *    y firmante) antes de abrir la sesión: el manifiesto no basta.
 * 5. Sesión PackageInstaller; sin acción de usuario solo si somos
 *    device-owner en Android 12+ (si no, Android pedirá confirmación y
 *    OtaInstallReceiver la lanzará). El resultado se registra: una
 *    versionCode fallida no se reintenta (ver OtaUpdateCore).
 *
 * No probado en hardware real: hasta probarlo en un móvil de prueba con la
 * checklist del piloto firmada, la vía del piloto sigue siendo la
 * instalación asistida (docs/PILOTO-ACTUALIZACION-ROLLBACK.md).
 */
final class OtaUpdater {
    private OtaUpdater() {}

    private static final String TAG = "LazarilloOta";
    private static final String PREFS = "lazarillo_ota";
    private static final String KEY_ENABLED = "enabled";
    private static final String KEY_MANIFEST_URL = "manifest_url";
    private static final String KEY_LAST_FAILED = "last_failed_version_code";
    private static final String KEY_LAST_RESULT = "last_result";
    private static final int MAX_MANIFEST_BYTES = 64 * 1024;
    private static final ExecutorService EXEC = Executors.newSingleThreadExecutor();
    private static final AtomicBoolean IN_FLIGHT = new AtomicBoolean(false);

    private static SharedPreferences prefs(Context c) {
        Context storage = c.isDeviceProtectedStorage() ? c : c.createDeviceProtectedStorageContext();
        return storage.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean enabled(Context c) {
        return prefs(c).getBoolean(KEY_ENABLED, false);
    }

    static String manifestUrl(Context c) {
        return prefs(c).getString(KEY_MANIFEST_URL, "");
    }

    static String lastResult(Context c) {
        return prefs(c).getString(KEY_LAST_RESULT, "");
    }

    /**
     * Enciende/apaga la OTA (solo provisionado por ADB). Fail-closed: encender
     * exige URL HTTPS; apagar conserva la URL pero bloquea toda comprobación.
     * Devuelve null si se guardó, o el motivo del rechazo.
     */
    static String configure(Context c, boolean enable, String url) {
        String clean = url == null ? "" : url.trim();
        if (enable && !clean.startsWith("https://")) {
            return "manifest_url must start with https://";
        }
        SharedPreferences.Editor e = prefs(c).edit().putBoolean(KEY_ENABLED, enable);
        if (!clean.isEmpty()) e.putString(KEY_MANIFEST_URL, clean);
        if (enable && manifestUrl(c).isEmpty() && clean.isEmpty()) {
            return "manifest_url required to enable OTA";
        }
        e.apply();
        Log.i(TAG, "OTA " + (enable ? "activada" : "desactivada") + " por provisionado");
        return null;
    }

    /** Comprobación en segundo plano; no-op si el flag está apagado. */
    static void checkAsync(Context context) {
        final Context app = context.getApplicationContext();
        if (!enabled(app)) {
            Log.i(TAG, "comprobación ignorada: OTA desactivada");
            return;
        }
        if (!IN_FLIGHT.compareAndSet(false, true)) {
            Log.i(TAG, "comprobación ignorada: ya hay una en curso");
            return;
        }
        EXEC.execute(() -> {
            try {
                checkNow(app);
            } catch (Exception e) {
                record(app, "error: " + e.getClass().getSimpleName() + ": " + e.getMessage());
                Log.w(TAG, "comprobación OTA falló", e);
            } finally {
                IN_FLIGHT.set(false);
            }
        });
    }

    private static void checkNow(Context c) throws Exception {
        String url = manifestUrl(c);
        if (!url.startsWith("https://")) {
            record(c, "sin manifest_url HTTPS; no se comprueba nada");
            return;
        }
        OtaUpdateCore.Offer offer = parseOffer(fetchManifest(url));
        PackageManager pm = c.getPackageManager();
        PackageInfo installed = pm.getPackageInfo(c.getPackageName(),
                PackageManager.GET_SIGNING_CERTIFICATES);
        long installedCode = installed.getLongVersionCode();
        String installedSigner = signerSha256(installed);
        long lastFailed = prefs(c).getLong(KEY_LAST_FAILED, 0);
        OtaUpdateCore.Decision decision = OtaUpdateCore.decide(
                enabled(c), c.getPackageName(), installedCode, installedSigner,
                lastFailed, offer);
        Log.i(TAG, "decisión OTA: " + decision.reason);
        if (!decision.install) {
            record(c, "no se instala: " + decision.reason);
            return;
        }
        File apk = downloadVerified(c, offer);
        if (apk == null) return; // motivo ya registrado
        try {
            verifyArchive(pm, apk, offer, installedSigner);
        } catch (Exception e) {
            //noinspection ResultOfMethodCallIgnored
            apk.delete();
            record(c, "APK descargado rechazado al verificar el paquete: " + e.getMessage());
            Log.w(TAG, "verificación del APK descargado falló", e);
            return;
        }
        install(c, apk, offer);
    }

    // ---- Manifiesto ----

    private static JSONObject fetchManifest(String url) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setConnectTimeout(15_000);
        conn.setReadTimeout(15_000);
        conn.setInstanceFollowRedirects(false); // una redirección no degrada a HTTP ni cambia de origen
        try {
            int code = conn.getResponseCode();
            if (code != 200) throw new IOException("manifiesto HTTP " + code);
            try (InputStream in = conn.getInputStream()) {
                byte[] buf = new byte[MAX_MANIFEST_BYTES + 1];
                int total = 0;
                int n;
                while ((n = in.read(buf, total, buf.length - total)) > 0) {
                    total += n;
                    if (total > MAX_MANIFEST_BYTES) throw new IOException("manifiesto demasiado grande");
                }
                return new JSONObject(new String(buf, 0, total, "UTF-8"));
            }
        } finally {
            conn.disconnect();
        }
    }

    /**
     * Formato del manifiesto (mismos nombres que docs/piloto-release.example.json
     * más las URL): {"kind":"candidate","package":"org.lazarillo.os",
     * "versionCode":3,"versionName":"2.1","apkUrl":"https://…/lazarilloos.apk",
     * "apkBytes":123,"sha256":"…","signerSha256":"…",
     * "rollback":{"versionCode":4,"sha256":"…","signerSha256":"…"}}
     * Campos ausentes quedan vacíos y OtaUpdateCore rechaza la oferta.
     */
    static OtaUpdateCore.Offer parseOffer(JSONObject json) {
        JSONObject rollback = json.optJSONObject("rollback");
        return new OtaUpdateCore.Offer(
                json.optString("kind", OtaUpdateCore.KIND_CANDIDATE),
                json.optString("package", ""),
                json.optLong("versionCode", 0),
                json.optString("versionName", ""),
                json.optString("apkUrl", ""),
                json.optLong("apkBytes", 0),
                json.optString("sha256", ""),
                json.optString("signerSha256", ""),
                rollback == null ? 0 : rollback.optLong("versionCode", 0),
                rollback == null ? "" : rollback.optString("sha256", ""),
                rollback == null ? "" : rollback.optString("signerSha256", ""));
    }

    // ---- Descarga verificada ----

    /** Descarga a cacheDir/ota calculando SHA-256; null (y borrado) si no cuadra. */
    private static File downloadVerified(Context c, OtaUpdateCore.Offer offer) throws Exception {
        File dir = new File(c.getCacheDir(), "ota");
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("sin directorio OTA");
        File apk = new File(dir, "update-" + offer.versionCode + ".apk");
        HttpURLConnection conn = (HttpURLConnection) new URL(offer.apkUrl).openConnection();
        conn.setConnectTimeout(15_000);
        conn.setReadTimeout(60_000);
        conn.setInstanceFollowRedirects(false);
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long total = 0;
        try {
            int code = conn.getResponseCode();
            if (code != 200) {
                record(c, "descarga del APK: HTTP " + code);
                return null;
            }
            try (InputStream in = conn.getInputStream();
                 OutputStream out = new FileOutputStream(apk)) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) {
                    total += n;
                    if (total > OtaUpdateCore.MAX_APK_BYTES) {
                        throw new IOException("APK mayor que el tope permitido");
                    }
                    digest.update(buf, 0, n);
                    out.write(buf, 0, n);
                }
            }
        } catch (Exception e) {
            //noinspection ResultOfMethodCallIgnored
            apk.delete();
            throw e;
        } finally {
            conn.disconnect();
        }
        String computed = toHex(digest.digest());
        if (offer.apkBytes > 0 && total != offer.apkBytes) {
            //noinspection ResultOfMethodCallIgnored
            apk.delete();
            record(c, "tamaño del APK " + total + " != declarado " + offer.apkBytes);
            return null;
        }
        if (!OtaUpdateCore.downloadedMatches(offer.sha256, computed)) {
            //noinspection ResultOfMethodCallIgnored
            apk.delete();
            record(c, "SHA-256 del APK descargado no coincide con el manifiesto");
            Log.w(TAG, "SHA-256 OTA no coincide; APK borrado sin instalar");
            return null;
        }
        return apk;
    }

    /**
     * Segunda capa: el archivo debe ser de verdad nuestro paquete, con la
     * versionCode ofertada y firmado por la misma clave que lo instalado.
     * Android lo exigiría igualmente; comprobarlo aquí da un motivo claro y
     * evita abrir sesiones condenadas a fallar en el móvil del mayor.
     */
    private static void verifyArchive(PackageManager pm, File apk,
                                      OtaUpdateCore.Offer offer,
                                      String installedSigner) throws Exception {
        PackageInfo archive = pm.getPackageArchiveInfo(apk.getAbsolutePath(),
                PackageManager.GET_SIGNING_CERTIFICATES);
        if (archive == null) throw new IOException("no es un APK legible");
        if (!offer.packageName.equals(archive.packageName)) {
            throw new IOException("paquete del archivo: " + archive.packageName);
        }
        if (archive.getLongVersionCode() != offer.versionCode) {
            throw new IOException("versionCode del archivo " + archive.getLongVersionCode()
                    + " != ofertada " + offer.versionCode);
        }
        if (!OtaUpdateCore.normalizeHash(installedSigner).equals(signerSha256(archive))) {
            throw new IOException("firmante del archivo distinto del instalado");
        }
    }

    // ---- Instalación ----

    private static void install(Context c, File apk, OtaUpdateCore.Offer offer) throws Exception {
        PackageInstaller installer = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(offer.packageName);
        params.setSize(apk.length());
        // Silenciosa solo siendo device-owner (el kiosco lo es tras el
        // provisionado) y en Android 12+; en cualquier otro caso Android
        // pedirá confirmación y OtaInstallReceiver la mostrará.
        DevicePolicyManager dpm = (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
        boolean deviceOwner = dpm != null && dpm.isDeviceOwnerApp(c.getPackageName());
        if (deviceOwner && Build.VERSION.SDK_INT >= 31) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        }
        int sessionId = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(sessionId);
             InputStream in = new java.io.FileInputStream(apk);
             OutputStream out = session.openWrite("lazarilloos.apk", 0, apk.length())) {
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            session.fsync(out);
            Intent result = new Intent(c, OtaInstallReceiver.class)
                    .setAction(OtaInstallReceiver.ACTION_RESULT)
                    .putExtra(OtaInstallReceiver.EXTRA_VERSION_CODE, offer.versionCode);
            PendingIntent pending = PendingIntent.getBroadcast(c, sessionId, result,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
            session.commit(pending.getIntentSender());
        } catch (Exception e) {
            try {
                installer.abandonSession(sessionId);
            } catch (RuntimeException ignored) {
                // La sesión ya no existe; el motivo real es e.
            }
            throw e;
        } finally {
            //noinspection ResultOfMethodCallIgnored
            apk.delete();
        }
        record(c, "sesión de instalación enviada para versionCode " + offer.versionCode
                + (deviceOwner ? " (device-owner)" : " (pedirá confirmación)"));
    }

    /** Resultado de PackageInstaller (lo llama OtaInstallReceiver). */
    static void onInstallResult(Context c, long versionCode, int status, String message) {
        if (status == PackageInstaller.STATUS_SUCCESS) {
            prefs(c).edit().remove(KEY_LAST_FAILED).apply();
            record(c, "instalada versionCode " + versionCode);
            Log.i(TAG, "OTA instalada: versionCode " + versionCode);
        } else {
            // Sin reintentos de la misma versionCode: el siguiente paso es un
            // forward-fix mayor o la instalación asistida, nunca un bucle.
            if (versionCode > 0) {
                prefs(c).edit().putLong(KEY_LAST_FAILED, versionCode).apply();
            }
            record(c, "instalación de versionCode " + versionCode + " falló ("
                    + status + "): " + message);
            Log.w(TAG, "OTA falló: status=" + status + " " + message);
        }
    }

    private static void record(Context c, String result) {
        prefs(c).edit().putString(KEY_LAST_RESULT, result).apply();
    }

    /** Huella SHA-256 (hex minúscula) del primer firmante, o "" si no se sabe. */
    static String signerSha256(PackageInfo info) {
        try {
            if (info == null || info.signingInfo == null) return "";
            Signature[] signers = info.signingInfo.getApkContentsSigners();
            if (signers == null || signers.length == 0) return "";
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return toHex(digest.digest(signers[0].toByteArray()));
        } catch (Exception e) {
            return "";
        }
    }

    private static String toHex(byte[] bytes) {
        StringBuilder sb = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) sb.append(String.format("%02x", b));
        return sb.toString();
    }
}
