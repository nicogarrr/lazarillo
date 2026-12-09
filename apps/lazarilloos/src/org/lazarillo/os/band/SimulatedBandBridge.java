package org.lazarillo.os.band;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Queue;

/**
 * Simulated bracelet (mejora 4): emits a scripted list of events, in order,
 * when started. Deterministic and offline: it is what the host tests and the
 * demos use, and what feeds elder_band_events with source='bridge-sim' until
 * a real bracelet exists.
 *
 * The script is explicit: the simulator never invents telemetry on its own.
 * If the script is empty it reports one loud error instead of pretending
 * silence is data.
 */
public final class SimulatedBandBridge implements BandBridge {

    private final Queue<BandEvent> script;
    private volatile Listener listener;
    private volatile boolean running;

    public SimulatedBandBridge(List<BandEvent> script) {
        this.script = new ArrayDeque<>(script == null ? new ArrayList<>() : script);
    }

    @Override public synchronized void start(Listener l) {
        if (running) return;
        running = true;
        listener = l;
        if (script.isEmpty()) {
            l.onBridgeError("simulador sin guion: no hay eventos que emitir");
            return;
        }
        while (running && !script.isEmpty()) {
            BandEvent e = script.poll();
            Listener cur = listener;
            if (cur != null) cur.onBandEvent(e);
        }
    }

    @Override public synchronized void stop() {
        running = false;
        listener = null;
    }

    @Override public boolean isRunning() {
        return running;
    }

    /** Events still not emitted (for tests). */
    public int pending() {
        return script.size();
    }

    /**
     * Demo script: a plausible morning for one bracelet (tag 7), with the
     * zones of the Lazarillo plan and one button press. Everything here is
     * explicitly simulated (source='bridge-sim'); battery 78 is chosen, and
     * the last event has NO battery (null) to show absent data staying null.
     */
    public static List<BandEvent> demoMorning(long baseUtcS) {
        List<BandEvent> ev = new ArrayList<>();
        long seq = 41;
        ev.add(new BandEvent(BandEvent.STATE, 7, "dormitorio", BandEvent.ZONE_OK,
                78, BandEvent.NOT_INFERRED, seq++, baseUtcS, BandEvent.SOURCE_SIM));
        ev.add(new BandEvent(BandEvent.ZONE_CHANGE, 7, "bano", BandEvent.ZONE_OK,
                null, BandEvent.NOT_INFERRED, seq++, baseUtcS + 900, BandEvent.SOURCE_SIM));
        ev.add(new BandEvent(BandEvent.ZONE_CHANGE, 7, "cocina", BandEvent.ZONE_OK,
                null, BandEvent.NOT_INFERRED, seq++, baseUtcS + 1800, BandEvent.SOURCE_SIM));
        ev.add(new BandEvent(BandEvent.BUTTON, 7, null, null,
                null, BandEvent.NOT_INFERRED, seq++, baseUtcS + 3600, BandEvent.SOURCE_SIM));
        ev.add(new BandEvent(BandEvent.ZONE_CHANGE, 7, BandEvent.UNKNOWN_ZONE, BandEvent.ZONE_NO_FIX,
                null, BandEvent.NOT_INFERRED, seq, baseUtcS + 5400, BandEvent.SOURCE_SIM));
        return ev;
    }
}
