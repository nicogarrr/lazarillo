package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Rendimiento v0.3.0: CoalescedRunner, StreamLimitCache y MicBusy (PR6). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class PerformanceCoreTest {

    @Test
    public void coalescedRunnerFoldsBursts() {
        List<Runnable> queue = new ArrayList<>();
        AtomicInteger runs = new AtomicInteger();
        CoalescedRunner r = new CoalescedRunner(
                run -> { queue.add(run); return true; }, runs::incrementAndGet);
        r.request();
        r.request();
        r.request();
        assertEquals(1, queue.size());
        queue.remove(0).run();
        assertEquals(1, runs.get());
        // Tras correr, una nueva petición vuelve a encolar exactamente una.
        r.request();
        assertEquals(1, queue.size());
        r.shutdown();
        queue.remove(0).run();
        assertEquals(1, runs.get()); // apagado: lo encolado ya no corre
    }

    @Test
    public void streamLimitCacheKeepsOnlyGoodReads() {
        AtomicInteger minReads = new AtomicInteger();
        AtomicInteger maxReads = new AtomicInteger();
        VolumeLevels.Streams raw = new VolumeLevels.Streams() {
            @Override public int min(int stream) { minReads.incrementAndGet(); return 0; }
            @Override public int max(int stream) { maxReads.incrementAndGet(); return 15; }
            @Override public int get(int stream) { return 7; }
            @Override public void set(int stream, int index) {}
            @Override public void failed(int stream, RuntimeException e) {}
        };
        VolumeLevels.Streams cached = new StreamLimitCache().over(raw);
        assertEquals(15, cached.max(3));
        assertEquals(15, cached.max(3));
        assertEquals(1, maxReads.get()); // el máximo se lee una vez por proceso
        assertEquals(0, cached.min(3));
        assertEquals(0, cached.min(3));
        assertEquals(1, minReads.get());
        assertEquals(7, cached.get(3)); // el nivel actual nunca se cachea
    }

    @Test
    public void micBusyExpiresForgottenTurns() {
        AtomicLong now = new AtomicLong(1_000L);
        MicBusy.setClockForTest(now::get);
        Object owner = new Object();
        assertFalse(MicBusy.now());
        MicBusy.on(owner);
        assertTrue(MicBusy.now());
        now.addAndGet(MicBusy.MAX_TURN_MS + 1);
        assertFalse(MicBusy.now()); // turno olvidado: deja de contar
        MicBusy.on(owner);
        MicBusy.off(owner);
        assertFalse(MicBusy.now());
    }
}
