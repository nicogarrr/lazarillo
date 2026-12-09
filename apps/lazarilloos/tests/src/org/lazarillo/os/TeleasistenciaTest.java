package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.List;

/**
 * Teleasistencia (E, 9 dic 2026): el número se guarda normalizado en las
 * prefs locales (sin migración) y el motor vivo entra y sale del último
 * escalón en caliente. Etiqueta simbólica, nunca el número; SIMULADO.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class TeleasistenciaTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        LazarilloStore.setTeleasistenciaNumero(c, "");
    }

    @Test
    public void guardaElNumeroNormalizado() {
        LazarilloStore.setTeleasistenciaNumero(c, "900 505 000");
        assertEquals("900505000", LazarilloStore.teleasistenciaNumero(c));
    }

    @Test
    public void numeroInvalidoLanzaYNoGuarda() {
        try {
            LazarilloStore.setTeleasistenciaNumero(c, "abc");
            fail("número inválido debe lanzar");
        } catch (IllegalArgumentException esperada) {
            // no guarda
        }
        assertEquals("", LazarilloStore.teleasistenciaNumero(c));
    }

    @Test
    public void vacioLimpiaElNumero() {
        LazarilloStore.setTeleasistenciaNumero(c, "900505000");
        LazarilloStore.setTeleasistenciaNumero(c, "");
        assertEquals("", LazarilloStore.teleasistenciaNumero(c));
    }

    @Test
    public void motorVivoEntraYSaleDelUltimoEscalonEnCaliente() {
        LazarilloStore.setTeleasistenciaNumero(c, "900505000");
        AlertEngine eng = AlertCenter.engine(c);
        AlertEngine.Event ev = new AlertEngine.Event();
        ev.source = "band";
        ev.type = "fall_confirmed";
        ev.tag = "t1";
        ev.evidenceT = 1000;
        eng.procesar(ev, 1000, 1000);
        eng.tick(1120, 1120);           // familia 1
        eng.tick(1420, 1420);           // familia 1+2+3
        List<AlertEngine.Message> m3 = eng.tick(2020, 2020);  // entra teleasistencia
        assertEquals(1, m3.size());
        assertTrue(m3.get(0).destinatarios.contains("teleasistencia"));

        // La familia quita el número: el siguiente aviso ya no la incluye.
        LazarilloStore.setTeleasistenciaNumero(c, "");
        AlertCenter.aplicarTeleasistencia(c);
        List<AlertEngine.Message> m4 = eng.tick(2620, 2620);
        assertEquals(1, m4.size());
        assertFalse(m4.get(0).destinatarios.contains("teleasistencia"));
        assertTrue(m4.get(0).destinatarios.contains("familia-1"));
    }
}
