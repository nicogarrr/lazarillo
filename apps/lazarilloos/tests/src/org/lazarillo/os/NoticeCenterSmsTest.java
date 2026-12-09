package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;

import java.util.Collections;

/**
 * P1 (auditoría 9-dic): el filtro de SMS dice honestamente si bloqueó.
 * SmsNoticeReceiver aborta la difusión solo cuando onIncomingSms devuelve
 * true (remitente desconocido + enlace). Un contacto conocido nunca bloquea.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class NoticeCenterSmsTest {

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests(c);
        LazarilloStore.setElderProfile(c, "carmen", "Carmen", "");
    }

    @Test
    public void desconocidoConEnlaceSeBloqueaYNoSeGuarda() {
        assertTrue(NoticeCenter.onIncomingSms(c, "600111222",
                "Su paquete está retenido: https://pagos-falso.example/x",
                System.currentTimeMillis()));
        assertTrue(NoticeCenter.pendingNotices(c).isEmpty());
    }

    @Test
    public void unContactoConocidoNuncaSeBloquea() {
        LazarilloStore.saveContacts(c, Collections.singletonList(
                new LazarilloStore.ContactItem("1", "Hija Ana", "Hija", "600111222",
                        "", 0xFF1D4ED8, true, false)));
        assertFalse(NoticeCenter.onIncomingSms(c, "600111222",
                "Cita el jueves: https://hospital.example/cita",
                System.currentTimeMillis()));
        assertFalse("el SMS legítimo se muestra", NoticeCenter.pendingNotices(c).isEmpty());
    }

    @Test
    public void unDesconocidoSinEnlaceNoSeBloquea() {
        assertFalse(NoticeCenter.onIncomingSms(c, "Centro Salud",
                "Recordatorio de cita mañana a las 10:30.", System.currentTimeMillis()));
        assertFalse(NoticeCenter.pendingNotices(c).isEmpty());
    }
}
