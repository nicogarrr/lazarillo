package org.abueloos.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.abueloos.os.alerts.AlertEngine;
import org.junit.Test;

import java.util.List;

/**
 * Teleasistencia (E, 9 dic 2026): número configurado por la familia (sin
 * migración; prefs locales) y último escalón del motor. 112 OFF siempre.
 */
public class TeleasistenciaCoreTest {

    @Test
    public void normalizaNumerosValidos() {
        assertEquals("900505000", TeleasistenciaCore.normalizaNumero("900 505 000"));
        assertEquals("+34900505000", TeleasistenciaCore.normalizaNumero("+34 900-505-000"));
        assertEquals("900505000", TeleasistenciaCore.normalizaNumero("(900) 505.000"));
        assertEquals("112", TeleasistenciaCore.normalizaNumero("112"));
    }

    @Test
    public void rechazaInvalidos() {
        assertNull(TeleasistenciaCore.normalizaNumero(null));
        assertNull(TeleasistenciaCore.normalizaNumero(""));
        assertNull(TeleasistenciaCore.normalizaNumero("   "));
        assertNull(TeleasistenciaCore.normalizaNumero("12"));
        assertNull(TeleasistenciaCore.normalizaNumero("abc"));
        assertNull(TeleasistenciaCore.normalizaNumero("+34+900505000"));
        assertNull(TeleasistenciaCore.normalizaNumero("1234567890123456"));
    }

    @Test
    public void sinNumeroLaCadenaEsLaDeSiempre() {
        List<AlertEngine.Step> pasos = TeleasistenciaCore.pasosCritico(false);
        List<AlertEngine.Step> base = AlertEngine.Config.defaultEscalation().get(AlertEngine.CRITICO);
        assertEquals(base.size(), pasos.size());
        for (int i = 0; i < base.size(); i++) {
            assertEquals(base.get(i).trasS, pasos.get(i).trasS);
            assertEquals(base.get(i).roles, pasos.get(i).roles);
            assertEquals(base.get(i).repiteCadaS, pasos.get(i).repiteCadaS);
        }
    }

    @Test
    public void conNumeroAnadeUltimoEscalonSinTocarLosDemas() {
        List<AlertEngine.Step> pasos = TeleasistenciaCore.pasosCritico(true);
        List<AlertEngine.Step> base = AlertEngine.Config.defaultEscalation().get(AlertEngine.CRITICO);
        assertEquals(base.size() + 1, pasos.size());
        for (int i = 0; i < base.size(); i++) {
            assertEquals(base.get(i).trasS, pasos.get(i).trasS);
            assertEquals(base.get(i).roles, pasos.get(i).roles);
        }
        AlertEngine.Step ultimo = pasos.get(pasos.size() - 1);
        assertEquals(600, ultimo.trasS);
        assertTrue(ultimo.roles.contains(AlertEngine.ROL_TELEASISTENCIA));
        assertTrue(ultimo.roles.contains(AlertEngine.ROL_FAMILIA_1));
        assertTrue(ultimo.roles.contains(AlertEngine.ROL_FAMILIA_2));
        assertTrue(ultimo.roles.contains(AlertEngine.ROL_FAMILIA_3));
        assertEquals(Long.valueOf(600L), ultimo.repiteCadaS);
    }
}
