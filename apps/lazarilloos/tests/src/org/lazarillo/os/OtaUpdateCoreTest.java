package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * OTA del kiosco: flag apagado, firma, versionCode y rollback forward-fix
 * según docs/PILOTO-ACTUALIZACION-ROLLBACK.md. Lógica pura de OtaUpdateCore;
 * la descarga/PackageInstaller de OtaUpdater exige móvil real.
 */
public class OtaUpdateCoreTest {

    private static final String PKG = "org.lazarillo.os";
    private static final String SIGNER =
            "aa11bb22cc33dd44ee55ff6600112233445566778899aabbccddeeff00112233";
    private static final String OTHER_SIGNER =
            "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";
    private static final String APK_SHA =
            "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef";
    private static final String ROLLBACK_SHA =
            "fedcba0987654321fedcba0987654321fedcba0987654321fedcba0987654321";

    /** Candidata válida: instalada 2, candidata 3, rollback forward-fix 4. */
    private static OtaUpdateCore.Offer candidate() {
        return new OtaUpdateCore.Offer(OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/lazarilloos-3.apk", 20_000_000, APK_SHA, SIGNER,
                4, ROLLBACK_SHA, SIGNER);
    }

    private static OtaUpdateCore.Decision decide(boolean enabled, OtaUpdateCore.Offer offer) {
        return OtaUpdateCore.decide(enabled, PKG, 2, SIGNER, 0, offer);
    }

    @Test
    public void candidataValidaConFlagEncendidoSeInstala() {
        OtaUpdateCore.Decision d = decide(true, candidate());
        assertTrue(d.reason, d.install);
    }

    @Test
    public void flagApagadoNoInstalaAunqueTodoSeaValido() {
        OtaUpdateCore.Decision d = decide(false, candidate());
        assertFalse(d.install);
        assertTrue(d.reason.contains("desactivada"));
    }

    @Test
    public void bajarORepetirVersionCodeSeRechaza() {
        OtaUpdateCore.Offer igual = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 2, "2.0",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 4, ROLLBACK_SHA, SIGNER);
        assertFalse(decide(true, igual).install);
        OtaUpdateCore.Offer menor = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_FORWARD_FIX, PKG, 1, "1.0",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 0, "", "");
        OtaUpdateCore.Decision d = decide(true, menor);
        assertFalse(d.install);
        assertTrue(d.reason.contains("forward-fix"));
    }

    @Test
    public void firmaDistintaSeRechazaYFormatoApksignerSeAcepta() {
        OtaUpdateCore.Offer otraClave = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, OTHER_SIGNER, 4, ROLLBACK_SHA, SIGNER);
        OtaUpdateCore.Decision d = decide(true, otraClave);
        assertFalse(d.install);
        assertTrue(d.reason.contains("firma"));

        // apksigner imprime la huella con ':' y mayúsculas: debe comparar igual.
        String conColones = "AA:11:BB:22:CC:33:DD:44:EE:55:FF:66:00:11:22:33:"
                + "44:55:66:77:88:99:AA:BB:CC:DD:EE:FF:00:11:22:33";
        OtaUpdateCore.Decision ok = OtaUpdateCore.decide(true, PKG, 2, conColones, 0, candidate());
        assertTrue(ok.reason, ok.install);
    }

    @Test
    public void candidataSinRollbackForwardFixSeRechaza() {
        OtaUpdateCore.Offer sinRollback = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 0, "", "");
        assertFalse(decide(true, sinRollback).install);
        // Rollback con versionCode no mayor que la candidata = bajar de
        // versión disfrazado: también fuera.
        OtaUpdateCore.Offer rollbackMenor = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 3, ROLLBACK_SHA, SIGNER);
        OtaUpdateCore.Decision d = decide(true, rollbackMenor);
        assertFalse(d.install);
        assertTrue(d.reason.contains("rollback"));
        // Rollback firmado con otra clave: fuera.
        OtaUpdateCore.Offer rollbackOtraClave = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 4, ROLLBACK_SHA, OTHER_SIGNER);
        assertFalse(decide(true, rollbackOtraClave).install);
    }

    @Test
    public void forwardFixNoExigeOtroRollback() {
        OtaUpdateCore.Offer fix = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_FORWARD_FIX, PKG, 4, "2.1.1",
                "https://ejemplo.es/fix.apk", 0, ROLLBACK_SHA, SIGNER, 0, "", "");
        // Instalada la candidata 3 que salió mal: el fix 4 entra.
        OtaUpdateCore.Decision d = OtaUpdateCore.decide(true, PKG, 3, SIGNER, 0, fix);
        assertTrue(d.reason, d.install);
    }

    @Test
    public void versionQueYaFalloNoSeReintenta() {
        // La 3 falló al instalar: ni ella ni nada <= 3 vuelve a intentarse.
        OtaUpdateCore.Decision d = OtaUpdateCore.decide(true, PKG, 2, SIGNER, 3, candidate());
        assertFalse(d.install);
        assertTrue(d.reason.contains("ya falló"));
        // Un forward-fix mayor sí puede entrar.
        OtaUpdateCore.Offer fix = new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_FORWARD_FIX, PKG, 4, "2.1.1",
                "https://ejemplo.es/fix.apk", 0, ROLLBACK_SHA, SIGNER, 0, "", "");
        assertTrue(OtaUpdateCore.decide(true, PKG, 2, SIGNER, 3, fix).install);
    }

    @Test
    public void ofertaIncompletaOInseguraSeRechaza() {
        // HTTP plano.
        assertFalse(decide(true, new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "http://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 4, ROLLBACK_SHA, SIGNER)).install);
        // Sin SHA-256 del APK.
        assertFalse(decide(true, new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, "", SIGNER, 4, ROLLBACK_SHA, SIGNER)).install);
        // Otro paquete.
        assertFalse(decide(true, new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, "com.otro", 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 4, ROLLBACK_SHA, SIGNER)).install);
        // Tipo desconocido y oferta nula.
        assertFalse(decide(true, new OtaUpdateCore.Offer(
                "downgrade", PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", 0, APK_SHA, SIGNER, 4, ROLLBACK_SHA, SIGNER)).install);
        assertFalse(decide(true, null).install);
        // Tamaño imposible.
        assertFalse(decide(true, new OtaUpdateCore.Offer(
                OtaUpdateCore.KIND_CANDIDATE, PKG, 3, "2.1",
                "https://ejemplo.es/a.apk", OtaUpdateCore.MAX_APK_BYTES + 1,
                APK_SHA, SIGNER, 4, ROLLBACK_SHA, SIGNER)).install);
    }

    @Test
    public void sinFirmaInstaladaLegibleNoSeInstala() {
        OtaUpdateCore.Decision d = OtaUpdateCore.decide(true, PKG, 2, "", 0, candidate());
        assertFalse(d.install);
        assertTrue(d.reason.contains("firma"));
    }

    @Test
    public void hashDescargadoDebeCoincidirConElDeclarado() {
        assertTrue(OtaUpdateCore.downloadedMatches(APK_SHA, APK_SHA.toUpperCase()));
        assertFalse(OtaUpdateCore.downloadedMatches(APK_SHA, ROLLBACK_SHA));
        assertFalse(OtaUpdateCore.downloadedMatches("", APK_SHA));
        assertEquals(SIGNER, OtaUpdateCore.normalizeHash("AA11 BB22".replace(" ", ":")
                + ":CC33:DD44:EE55:FF66:0011:2233:4455:6677:8899:AABB:CCDD:EEFF:0011:2233"));
    }
}
