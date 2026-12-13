package org.lazarillo.os;

/**
 * OTA del kiosco: decisión pura, sin Android, para poder probarla en JVM
 * (OtaUpdateCoreTest). Quien descarga e instala es OtaUpdater; el flag y el
 * estado persistido viven también allí. Contrato: docs/PILOTO-ACTUALIZACION-ROLLBACK.md.
 *
 * Reglas (las del piloto, aplicadas en código y fail-closed):
 * - Flag apagado = no se instala nada, aunque la oferta sea perfecta.
 * - Solo el propio paquete, solo por HTTPS y solo con SHA-256 del APK.
 * - versionCode estrictamente mayor que el instalado: bajar de versión no
 *   existe (Android lo rechaza y desinstalar pierde device-owner y datos).
 * - Misma huella de firmante que la instalada: una clave distinta hace que
 *   Android rechace la actualización y rompería el kiosco.
 * - Una candidata exige declarar su rollback forward-fix ANTES de instalar:
 *   versionCode mayor que la candidata, misma firma y SHA-256 registrados.
 *   Un forward-fix (el propio rollback) no exige otro rollback encima.
 * - Una versionCode que ya falló al instalar no se reintenta: se espera un
 *   forward-fix con versionCode mayor, nunca un bucle de reinstalación.
 */
final class OtaUpdateCore {
    private OtaUpdateCore() {}

    static final String KIND_CANDIDATE = "candidate";
    static final String KIND_FORWARD_FIX = "forward_fix";

    /** Tope de cordura del APK: el kiosco ronda decenas de MB. */
    static final long MAX_APK_BYTES = 256L * 1024 * 1024;

    /** Oferta de actualización tal como llega en el manifiesto OTA (JSON). */
    static final class Offer {
        final String kind;            // KIND_CANDIDATE | KIND_FORWARD_FIX
        final String packageName;
        final long versionCode;
        final String versionName;
        final String apkUrl;          // https://...
        final long apkBytes;          // 0 = no declarado
        final String sha256;          // SHA-256 del APK
        final String signerSha256;    // huella del certificado firmante
        final long rollbackVersionCode;   // solo candidata: > versionCode
        final String rollbackSha256;      // solo candidata
        final String rollbackSignerSha256;// solo candidata

        Offer(String kind, String packageName, long versionCode, String versionName,
              String apkUrl, long apkBytes, String sha256, String signerSha256,
              long rollbackVersionCode, String rollbackSha256, String rollbackSignerSha256) {
            this.kind = kind;
            this.packageName = packageName;
            this.versionCode = versionCode;
            this.versionName = versionName;
            this.apkUrl = apkUrl;
            this.apkBytes = apkBytes;
            this.sha256 = sha256;
            this.signerSha256 = signerSha256;
            this.rollbackVersionCode = rollbackVersionCode;
            this.rollbackSha256 = rollbackSha256;
            this.rollbackSignerSha256 = rollbackSignerSha256;
        }
    }

    /** Veredicto: instalar o no, siempre con motivo en lenguaje llano. */
    static final class Decision {
        final boolean install;
        final String reason;

        private Decision(boolean install, String reason) {
            this.install = install;
            this.reason = reason;
        }
    }

    private static Decision no(String reason) { return new Decision(false, reason); }

    /**
     * Decide sobre una oferta. installedSignerSha256 es la huella real del
     * APK instalado (la lee OtaUpdater de PackageManager, no del manifiesto);
     * lastFailedVersionCode es la última versionCode cuya instalación falló
     * (0 si ninguna).
     */
    static Decision decide(boolean enabled, String installedPackage,
                           long installedVersionCode, String installedSignerSha256,
                           long lastFailedVersionCode, Offer offer) {
        if (!enabled) return no("OTA desactivada (flag apagado)");
        if (offer == null) return no("sin oferta de actualización");
        if (!KIND_CANDIDATE.equals(offer.kind) && !KIND_FORWARD_FIX.equals(offer.kind)) {
            return no("tipo de oferta desconocido: " + offer.kind);
        }
        if (installedPackage == null || !installedPackage.equals(offer.packageName)) {
            return no("paquete distinto del instalado: " + offer.packageName);
        }
        if (offer.apkUrl == null || !offer.apkUrl.startsWith("https://")) {
            return no("la URL del APK no es HTTPS");
        }
        if (!isSha256(offer.sha256)) return no("falta el SHA-256 del APK o no es válido");
        if (offer.apkBytes < 0 || offer.apkBytes > MAX_APK_BYTES) {
            return no("tamaño de APK fuera de rango: " + offer.apkBytes);
        }
        if (offer.versionCode <= installedVersionCode) {
            return no("versionCode " + offer.versionCode + " no supera al instalado "
                    + installedVersionCode + " (bajar de versión no existe; "
                    + "el rollback es un forward-fix con versionCode mayor)");
        }
        if (lastFailedVersionCode > 0 && offer.versionCode <= lastFailedVersionCode) {
            return no("la versionCode " + lastFailedVersionCode
                    + " ya falló al instalar; se espera un forward-fix mayor");
        }
        String installedSigner = normalizeHash(installedSignerSha256);
        if (!isSha256(installedSigner)) {
            return no("no se pudo leer la firma del APK instalado");
        }
        if (!installedSigner.equals(normalizeHash(offer.signerSha256))) {
            return no("la firma de la oferta no coincide con la instalada");
        }
        if (KIND_CANDIDATE.equals(offer.kind)) {
            // El piloto exige el rollback probado ANTES de tocar la candidata:
            // sin forward-fix declarado (mayor, misma firma, hash) no se instala.
            if (offer.rollbackVersionCode <= offer.versionCode) {
                return no("la candidata no declara un rollback forward-fix con "
                        + "versionCode mayor que " + offer.versionCode);
            }
            if (!isSha256(offer.rollbackSha256)) {
                return no("falta el SHA-256 del rollback forward-fix");
            }
            if (!installedSigner.equals(normalizeHash(offer.rollbackSignerSha256))) {
                return no("la firma del rollback no coincide con la instalada");
            }
        }
        return new Decision(true, "instalar " + offer.kind + " versionCode "
                + offer.versionCode + " sobre " + installedVersionCode);
    }

    /** Huella comparable: minúsculas, sin ':' ni espacios (formato apksigner). */
    static String normalizeHash(String hash) {
        if (hash == null) return "";
        return hash.replace(":", "").replace(" ", "").trim().toLowerCase(java.util.Locale.ROOT);
    }

    static boolean isSha256(String hash) {
        String h = normalizeHash(hash);
        if (h.length() != 64) return false;
        for (int i = 0; i < h.length(); i++) {
            char c = h.charAt(i);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
        }
        return true;
    }

    /** ¿El SHA-256 calculado de lo descargado es el declarado en la oferta? */
    static boolean downloadedMatches(String declaredSha256, String computedSha256) {
        return isSha256(declaredSha256)
                && normalizeHash(declaredSha256).equals(normalizeHash(computedSha256));
    }
}
