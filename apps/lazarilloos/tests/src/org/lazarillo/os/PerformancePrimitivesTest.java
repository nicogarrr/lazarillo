package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import android.Manifest;

import java.util.ArrayDeque;
import java.util.Deque;

import org.junit.Test;

/**
 * Primitivas de rendimiento importadas de AbueloOS v0.3.0 (CoalescedRunner, StreamLimitCache,
 * MicBusy) y la regla de permisos por nivel de API que las acompaña. Java puro, sin Robolectric:
 * el reloj de MicBusy se inyecta y el Poster de CoalescedRunner es una cola manual, así que los
 * conteos de ejecuciones/lecturas son exactos, no estimados.
 */
public class PerformancePrimitivesTest {

    // ---- CoalescedRunner ---------------------------------------------------------------------

    /** Poster manual: encola y el test decide cuándo «corre» el hilo de fondo. */
    private static final class QueuePoster implements CoalescedRunner.Poster {
        final Deque<Runnable> queue = new ArrayDeque<>();
        boolean accept = true;
        boolean throwOnPost = false;
        int posts = 0;

        @Override public boolean post(Runnable run) {
            posts++;
            if (throwOnPost) throw new IllegalStateException("thread quitting");
            if (!accept) return false;
            queue.add(run);
            return true;
        }

        void drainOne() {
            Runnable r = queue.poll();
            if (r != null) r.run();
        }
    }

    @Test
    public void burstOfRequestsFoldsIntoOneRun() {
        QueuePoster poster = new QueuePoster();
        int[] runs = {0};
        CoalescedRunner runner = new CoalescedRunner(poster, () -> runs[0]++);
        for (int i = 0; i < 50; i++) runner.request();
        assertEquals(1, poster.posts);
        poster.drainOne();
        assertEquals(1, runs[0]);
        // Y una petición posterior a la ejecución vuelve a programar.
        runner.request();
        poster.drainOne();
        assertEquals(2, runs[0]);
    }

    @Test
    public void requestDuringRunGetsExactlyOneMoreRun() {
        QueuePoster poster = new QueuePoster();
        int[] runs = {0};
        CoalescedRunner[] self = new CoalescedRunner[1];
        self[0] = new CoalescedRunner(poster, () -> {
            runs[0]++;
            if (runs[0] == 1) {
                // Ráfaga mientras corre: no se pierde, pero tampoco se multiplica.
                self[0].request();
                self[0].request();
                self[0].request();
            }
        });
        self[0].request();
        poster.drainOne();
        assertEquals(1, runs[0]);
        assertEquals(1, poster.queue.size());
        poster.drainOne();
        assertEquals(2, runs[0]);
        assertTrue(poster.queue.isEmpty());
    }

    @Test
    public void rejectedOrThrowingPostDoesNotStrandTheRunner() {
        QueuePoster poster = new QueuePoster();
        int[] runs = {0};
        CoalescedRunner runner = new CoalescedRunner(poster, () -> runs[0]++);
        poster.accept = false;
        runner.request();
        poster.throwOnPost = true;
        runner.request();
        poster.throwOnPost = false;
        poster.accept = true;
        runner.request();
        poster.drainOne();
        assertEquals(1, runs[0]);
    }

    @Test
    public void shutdownDropsQueuedRunAndLaterRequests() {
        QueuePoster poster = new QueuePoster();
        int[] runs = {0};
        CoalescedRunner runner = new CoalescedRunner(poster, () -> runs[0]++);
        runner.request();
        runner.shutdown();
        poster.drainOne();
        assertEquals(0, runs[0]);
        runner.request();
        assertTrue(poster.queue.isEmpty());
        assertEquals(0, runs[0]);
    }

    // ---- StreamLimitCache --------------------------------------------------------------------

    private static final class FakeStreams implements VolumeLevels.Streams {
        int minReads = 0;
        int maxReads = 0;
        int minValue = 0;
        int maxValue = 15;
        boolean minThrows = false;
        boolean maxThrows = false;
        int current = 3;
        int setStream = -1;
        int setIndex = -1;
        int failedStream = -1;

        @Override public int min(int stream) {
            minReads++;
            if (minThrows) throw new IllegalStateException("no min");
            return minValue;
        }

        @Override public int max(int stream) {
            maxReads++;
            if (maxThrows) throw new IllegalStateException("no max");
            return maxValue;
        }

        @Override public int get(int stream) {
            return current;
        }

        @Override public void set(int stream, int index) {
            setStream = stream;
            setIndex = index;
            current = index;
        }

        @Override public void failed(int stream, RuntimeException e) {
            failedStream = stream;
        }
    }

    @Test
    public void goodLimitsAreReadOncePerStream() {
        FakeStreams raw = new FakeStreams();
        VolumeLevels.Streams cached = new StreamLimitCache().over(raw);
        for (int i = 0; i < 20; i++) {
            assertEquals(0, cached.min(2));
            assertEquals(15, cached.max(2));
        }
        assertEquals(1, raw.minReads);
        assertEquals(1, raw.maxReads);
        // Otro stream sí se lee (la caché es por stream, no global a ciegas).
        assertEquals(15, cached.max(3));
        assertEquals(2, raw.maxReads);
    }

    @Test
    public void liveMinStreamReadsMinFreshButKeepsMax() {
        FakeStreams raw = new FakeStreams();
        int call = 0; // STREAM_VOICE_CALL en el uso real
        VolumeLevels.Streams cached = new StreamLimitCache(call).over(raw);
        cached.min(call);
        raw.minValue = 1;
        assertEquals(1, cached.min(call));
        assertEquals(2, raw.minReads);
        cached.max(call);
        cached.max(call);
        assertEquals(1, raw.maxReads);
    }

    @Test
    public void badReadsAreNotKept() {
        FakeStreams raw = new FakeStreams();
        VolumeLevels.Streams cached = new StreamLimitCache().over(raw);
        // max 0: se devuelve pero no se guarda; la siguiente vez se pregunta otra vez.
        raw.maxValue = 0;
        assertEquals(0, cached.max(2));
        raw.maxValue = 15;
        assertEquals(15, cached.max(2));
        assertEquals(2, raw.maxReads);
        // min que lanza: cuenta 0 en esta comprobación y se reintenta en la siguiente.
        raw.minThrows = true;
        assertEquals(0, cached.min(2));
        raw.minThrows = false;
        raw.minValue = 1;
        assertEquals(1, cached.min(2));
        assertEquals(2, raw.minReads);
        // min negativo: tampoco se guarda.
        raw.minValue = -1;
        assertEquals(-1, cached.min(4));
        raw.minValue = 0;
        assertEquals(0, cached.min(4));
    }

    @Test
    public void maxThrowPropagatesAndCurrentIndexIsNeverCached() {
        FakeStreams raw = new FakeStreams();
        VolumeLevels.Streams cached = new StreamLimitCache().over(raw);
        raw.maxThrows = true;
        try {
            cached.max(2);
            fail("el fallo de max debe llegar al llamante");
        } catch (IllegalStateException expected) {
            // esperado: el llamante salta ese stream
        }
        raw.maxThrows = false;
        assertEquals(15, cached.max(2));
        raw.current = 7;
        assertEquals(7, cached.get(2));
        cached.set(2, 9);
        assertEquals(2, raw.setStream);
        assertEquals(9, raw.setIndex);
        assertEquals(9, cached.get(2));
        cached.failed(2, new RuntimeException("x"));
        assertEquals(2, raw.failedStream);
    }

    // ---- MicBusy -----------------------------------------------------------------------------

    @Test
    public void micBusyTracksOwnersAndExpiresStaleTurns() {
        Object a = new Object();
        Object b = new Object();
        try {
            assertFalse(MicBusy.now(1_000L));
            MicBusy.on(a, 1_000L);
            assertTrue(MicBusy.now(1_000L));
            MicBusy.on(b, 2_000L);
            MicBusy.off(a);
            assertTrue(MicBusy.now(2_000L));
            // El turno de b caduca pasado MAX_TURN_MS: una marca olvidada no bloquea la voz.
            assertFalse(MicBusy.now(2_000L + MicBusy.MAX_TURN_MS + 1L));
        } finally {
            MicBusy.off(a);
            MicBusy.off(b);
        }
    }

    @Test
    public void micBusyRefreshAndIdentityOwners() {
        // Dos dueños iguales por equals pero distintos por identidad son dos turnos.
        String a = new String("mic");
        String b = new String("mic");
        try {
            MicBusy.on(a, 0L);
            MicBusy.on(b, 0L);
            MicBusy.off(a);
            assertTrue(MicBusy.now(0L));
            // Re-marcar el mismo dueño refresca su turno.
            MicBusy.on(b, MicBusy.MAX_TURN_MS);
            assertTrue(MicBusy.now(MicBusy.MAX_TURN_MS + MicBusy.MAX_TURN_MS - 1L));
            assertFalse(MicBusy.now(MicBusy.MAX_TURN_MS + MicBusy.MAX_TURN_MS + 1L));
        } finally {
            MicBusy.off(a);
            MicBusy.off(b);
        }
    }

    // ---- Permisos por nivel de API (DeviceAdmin) ---------------------------------------------

    @Test
    public void android13PermissionsAreSkippedBelowApi33() {
        assertFalse(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.POST_NOTIFICATIONS, 28));
        assertFalse(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.POST_NOTIFICATIONS, 32));
        assertTrue(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.POST_NOTIFICATIONS, 33));
        assertFalse(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.READ_MEDIA_IMAGES, 29));
        assertTrue(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.READ_MEDIA_IMAGES, 33));
    }

    @Test
    public void bluetoothPermissionsAreSkippedBelowApi31AndOthersAlwaysApply() {
        assertFalse(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.BLUETOOTH_SCAN, 30));
        assertTrue(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.BLUETOOTH_SCAN, 31));
        assertFalse(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.BLUETOOTH_CONNECT, 28));
        assertTrue(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.CALL_PHONE, 28));
        assertTrue(LazarilloDeviceAdminReceiver.autoGrantApplies(
                Manifest.permission.READ_EXTERNAL_STORAGE, 28));
    }
}
