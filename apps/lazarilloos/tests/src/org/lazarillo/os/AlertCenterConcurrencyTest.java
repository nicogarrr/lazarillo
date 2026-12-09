package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;

import androidx.test.core.app.ApplicationProvider;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * P1 (9 dic 2026): AlertCenter.procesar/tick y la copia de la cola se usan
 * desde SOS, el servicio, el escudo y el sync. Antes cada llamante sacaba
 * engine() (synchronized) y luego procesaba FUERA del lock: dos hilos podían
 * mutar el estado/ArrayList a la vez. Este test martillea las cuatro
 * operaciones y exige que no haya excepciones ni se pierda ningún aviso.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class AlertCenterConcurrencyTest {

    private static final int THREADS = 4;
    private static final int LOOPS = 20;

    private Context c;

    @Before
    public void setUp() {
        c = ApplicationProvider.getApplicationContext();
        AlertCenter.resetForTests();
        c.getSharedPreferences("lazarillo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        LazarilloStore.setElderProfile(c, "carmen-a1b2c3", "Carmen", "");
        LazarilloStore.setAlertWebhook(c, "", "", "");
    }

    @After
    public void tearDown() {
        AlertCenter.resetForTests();
    }

    @Test
    public void procesarTickYCopiaDeColaEnParaleloNoPierdenEstado() throws Exception {
        final AtomicReference<Throwable> fallo = new AtomicReference<>();
        final CountDownLatch start = new CountDownLatch(1);
        final CountDownLatch done = new CountDownLatch(THREADS);
        ExecutorService pool = Executors.newFixedThreadPool(THREADS);

        for (int h = 0; h < THREADS; h++) {
            final int hilo = h;
            pool.execute(() -> {
                try {
                    start.await();
                    for (int i = 0; i < LOOPS; i++) {
                        long t = System.currentTimeMillis() / 1000L;
                        long mono = android.os.SystemClock.elapsedRealtime() / 1000L;
                        AlertEngine.Event e = new AlertEngine.Event();
                        e.source = "sos";
                        e.type = "pulsado";
                        e.tag = "t" + hilo + "-" + i;
                        e.evidenceT = t;
                        e.confirmadoPorMayor = true;
                        AlertCenter.procesar(c, e, t, mono, AlertCenter.bootCount(c));
                        AlertCenter.tick(c, t, mono);
                        List<AlertEngine.Message> copia = AlertCenter.snapshotMessages(c);
                        // La copia nunca puede ser null; su tamaño no puede
                        // retroceder por debajo de lo ya encolado (solo crece
                        // en este test, nadie drena).
                        if (copia == null) throw new AssertionError("copia null");
                    }
                } catch (Throwable t) {
                    fallo.compareAndSet(null, t);
                } finally {
                    done.countDown();
                }
            });
        }
        start.countDown();
        assertTrue("los hilos terminaron", done.await(30, TimeUnit.SECONDS));
        pool.shutdownNow();
        assertNull("ningún hilo lanzó: " + fallo.get(), fallo.get());

        int esperados = THREADS * LOOPS;
        assertEquals("no se pierde ninguna alerta abierta",
                esperados, AlertCenter.engine(c).abiertas().size());
        List<AlertEngine.Message> cola = AlertCenter.snapshotMessages(c);
        List<AlertEngine.Message> viva = new ArrayList<>(AlertCenter.outbox(c).messages);
        assertEquals(esperados, cola.size());
        assertEquals("la copia coincide con la cola viva tras el join",
                viva.size(), cola.size());
        assertTrue(LazarilloStore.alertEngineState(c).length() > 0);
        assertTrue(LazarilloStore.alertOutboxState(c).length() > 0);
    }
}
