package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.lazarillo.os.alerts.AlertEngine;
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
    }

    @Test
    public void rechazaNumerosDeEmergencia() {
        // Reserva de auditoría 9 dic: 112 OFF y SIMULADO siempre — el campo
        // de teleasistencia NUNCA acepta un número de emergencias, ni con
        // prefijo internacional.
        assertNull(TeleasistenciaCore.normalizaNumero("112"));
        assertNull(TeleasistenciaCore.normalizaNumero("061"));
        assertNull(TeleasistenciaCore.normalizaNumero("091"));
        assertNull(TeleasistenciaCore.normalizaNumero("092"));
        assertNull(TeleasistenciaCore.normalizaNumero("062"));
        assertNull(TeleasistenciaCore.normalizaNumero("080"));
        assertNull(TeleasistenciaCore.normalizaNumero("085"));
        assertNull(TeleasistenciaCore.normalizaNumero("+34112"));
        assertNull(TeleasistenciaCore.normalizaNumero("34112"));
        assertNull(TeleasistenciaCore.normalizaNumero("0034061"));
        assertNull(TeleasistenciaCore.normalizaNumero(" +34 091 "));
    }

    @Test
    public void teleasistenciaNuncaEs112YNingunEscaladoUsa112PorDefecto() {
        // Reserva de auditoría 9 dic: ata el rol contra renombrados y el
        // escalado por defecto contra un 112 colado (mutante superviviente).
        assertFalse(AlertEngine.ROL_TELEASISTENCIA.equals(AlertEngine.ROL_112));
        for (List<AlertEngine.Step> pasos : AlertEngine.Config.defaultEscalation().values()) {
            for (AlertEngine.Step s : pasos) {
                assertFalse(s.roles.contains(AlertEngine.ROL_112));
            }
        }
        for (AlertEngine.Step s : TeleasistenciaCore.pasosCritico(true)) {
            assertFalse(s.roles.contains(AlertEngine.ROL_112));
        }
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
