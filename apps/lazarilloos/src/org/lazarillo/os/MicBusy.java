/*
 * Importado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Adaptado a LazarilloOs.
 */
package org.lazarillo.os;

import android.os.SystemClock;

import java.util.IdentityHashMap;
import java.util.Map;

/**
 * Whether a microphone turn is open right now (a voice listener, or any other screen that
 * records her voice), so that nothing else talks over it: ambient voice waits while the mic is
 * open (VoiceSpeaker.speakAmbient). A turn left open by mistake stops counting after
 * MAX_TURN_MS. Owners are compared by identity: two equal-but-distinct owners are two turns.
 */
final class MicBusy {
    /** No listening turn lasts this long; an older mark is a turn whose end was missed. */
    static final long MAX_TURN_MS = 2 * 60_000L;
    private static final Map<Object, Long> OPEN = new IdentityHashMap<>();

    private MicBusy() {}

    static synchronized void on(Object owner) {
        on(owner, SystemClock.elapsedRealtime());
    }

    static synchronized void off(Object owner) {
        OPEN.remove(owner);
    }

    static synchronized boolean now() {
        return now(SystemClock.elapsedRealtime());
    }

    // Time-taking forms, package-private so the host tests can drive the clock without Android.

    static synchronized void on(Object owner, long elapsedMs) {
        OPEN.put(owner, elapsedMs);
    }

    static synchronized boolean now(long elapsedMs) {
        OPEN.values().removeIf(since -> elapsedMs - since > MAX_TURN_MS);
        return !OPEN.isEmpty();
    }
}
