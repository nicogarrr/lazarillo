package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * P1 (9 dic 2026): comprobación estática del aprovisionamiento, sin Android.
 * El PIN debe aceptar la MISMA longitud que FamilyPinCore (4-8) y ADB debe
 * quedar desactivado al final (con opt-out explícito LAZARILLO_KEEP_ADB=1).
 */
public class ProvisionScriptTest {

    private static String script() throws Exception {
        return readScript("provision_phone.sh");
    }

    private static String connectScript() throws Exception {
        return readScript("connect_cloud.sh");
    }

    private static String readScript(String name) throws Exception {
        Path direct = Paths.get("../scripts/" + name);
        if (!Files.exists(direct)) {
            direct = Paths.get("apps/lazarilloos/scripts/" + name);
        }
        return new String(Files.readAllBytes(direct), StandardCharsets.UTF_8);
    }

    @Test
    public void pinDelScriptUsaLaMismaLongitudQueLaApp() throws Exception {
        String s = script();
        assertTrue(s.contains("^[0-9]{4,8}$"));
        assertFalse(s.contains("^[0-9]{4,12}$"));
    }

    @Test
    public void claimUsaLaEdgeFunctionConRateLimit() throws Exception {
        String s = connectScript();
        assertTrue("el claim debe pasar por la Edge Function",
                s.contains("/functions/v1/device-claim"));
        assertFalse("el claim NO debe llamar a la RPC directamente",
                s.contains("/rest/v1/rpc/lazarillo_claim_device"));
        assertTrue("el script debe explicar el límite de 10/h",
                s.contains("10/h"));
    }

    @Test
    public void adbSeDesactivaAlFinalConOptOut() throws Exception {
        String s = script();
        assertTrue(s.contains("adb_enabled 0"));
        assertTrue(s.contains("LAZARILLO_KEEP_ADB"));
        int disableAt = s.indexOf("adb_enabled 0");
        int lastAdb = s.lastIndexOf("adb shell");
        assertTrue("la desactivación es el último comando adb shell",
                disableAt >= 0 && disableAt >= lastAdb);
        assertTrue("avisa de que sin ADB no hay reprovisionado por cable",
                s.contains("SIN ADB no se puede reprovisionar por cable"));
    }
}
