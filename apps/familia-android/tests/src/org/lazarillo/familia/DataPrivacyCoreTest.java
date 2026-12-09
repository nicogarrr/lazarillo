package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.TimeZone;

/** GDPR de la app Familia: nombre del fichero, JSON legible y mensajes del borrado. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class DataPrivacyCoreTest {

    @Test
    public void nombreDelFicheroConFechaLocal() {
        long t = 1_796_817_600_000L;
        assertEquals("lazarilloos-mis-datos-2026-12-09.json",
                DataPrivacyCore.exportFileName(t, TimeZone.getTimeZone("UTC")));
        assertEquals("lazarilloos-mis-datos-2026-12-09.json",
                DataPrivacyCore.exportFileName(t, TimeZone.getTimeZone("Europe/Madrid")));
    }

    @Test
    public void prettyJsonIndentaYNoRompeLoQueNoEsJson() {
        String out = DataPrivacyCore.prettyJson("{\"a\":1,\"b\":[2]}");
        assertTrue(out.contains("\n"));
        assertTrue(out.contains("\"a\": 1"));
        assertEquals("no es json", DataPrivacyCore.prettyJson("  no es json  "));
        assertEquals("", DataPrivacyCore.prettyJson(null));
        assertTrue(DataPrivacyCore.prettyJson("[1,2]").contains("\n"));
    }

    @Test
    public void cuentaAuthDesplegadaONo() {
        assertTrue(DataPrivacyCore.accountDeleteUnavailable(404));
        assertTrue(DataPrivacyCore.accountDeleteUnavailable(405));
        assertTrue(DataPrivacyCore.accountDeleteUnavailable(501));
        assertFalse(DataPrivacyCore.accountDeleteUnavailable(500));
        assertFalse(DataPrivacyCore.accountDeleteUnavailable(403));
    }

    @Test
    public void mensajesDelBorrado() {
        assertEquals("Tus datos y tu cuenta se han borrado.",
                DataPrivacyCore.deletionMessage(true, false));
        String sinCuenta = DataPrivacyCore.deletionMessage(false, true);
        assertTrue(sinCuenta.contains("Tus datos se han borrado"));
        assertTrue(sinCuenta.contains("soporte"));
        String parcial = DataPrivacyCore.deletionMessage(false, false);
        assertTrue(parcial.contains("no se pudo borrar"));
    }
}
