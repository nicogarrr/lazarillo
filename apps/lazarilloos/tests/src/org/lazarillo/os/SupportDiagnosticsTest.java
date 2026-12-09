package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class SupportDiagnosticsTest {

    private static SupportDiagnostics.Fields cleanFields() {
        return new SupportDiagnostics.Fields(
                false, true, SetupFlow.MODE_SIMPLE, "esencial", "no concedido",
                "no configurada", "Canal real de avisos: no configurado.", 0,
                "Moto G", "14", "2.0", true, true);
    }

    @Test
    public void reportIncludesUsefulStateWithoutPrivateData() {
        String report = SupportDiagnostics.build(cleanFields(), 1765000000000L);
        assertTrue(report.contains("Device Owner: no"));
        assertTrue(report.contains("Kiosco disponible: no"));
        assertTrue(report.contains("setup_completed: sí"));
        assertTrue(report.contains("setup_mode: simple"));
        assertTrue(report.contains("Perfil: esencial"));
        assertTrue(report.contains("Nube configurada: sí"));
        assertTrue(report.contains("PIN familiar configurado: sí"));
        assertTrue(report.contains("no permite controlar el móvil"));
        assertFalse(report.contains("@"));
        assertFalse(report.contains("https://"));
    }

    @Test
    public void freeTextIsRedacted() {
        SupportDiagnostics.Fields fields = new SupportDiagnostics.Fields(
                true, false, SetupFlow.MODE_KIOSK, "texto <carmen@example.com>",
                "SMS https://casa.supabase.co", "teléfono 600123456",
                "token eyJhbGciOiJub25lIn0", 2, "Pixel", "15", "2.1", false, false);
        String report = SupportDiagnostics.build(fields, 1765000000000L);
        assertFalse(report.contains("carmen@example.com"));
        assertFalse(report.contains("casa.supabase.co"));
        assertFalse(report.contains("600123456"));
        assertFalse(report.contains("eyJhbGciOiJub25lIn0"));
        assertTrue(report.contains("[email omitido]"));
        assertTrue(report.contains("[url omitida]"));
        assertTrue(report.contains("[número omitido]"));
        assertTrue(report.contains("[credencial omitida]"));
    }
}
