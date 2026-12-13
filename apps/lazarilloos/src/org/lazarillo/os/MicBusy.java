/*
 * Adaptado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Reloj inyectable para tests
 * (upstream usaba SystemClock directamente).
 */
package org.lazarillo.os;

import java.util.IdentityHashMap;
import java.util.Map;
import java.util.function.LongSupplier;

/**
 * Si hay un turno de micrófono abierto ahora (una pantalla escuchando su
 * voz), para que nada hable por encima. Un turno olvidado deja de contar
 * pasados MAX_TURN_MS.
 */
final class MicBusy {
    static final long MAX_TURN_MS = 2 * 60_000L;
    private static final Map<Object, Long> OPEN = new IdentityHashMap<>();
    private static LongSupplier clock = System::currentTimeMillis;

    private MicBusy() {}

    static synchronized void setClockForTest(LongSupplier c) {
        clock = c;
        OPEN.clear();
    }

    static synchronized void on(Object owner) {
        OPEN.put(owner, clock.getAsLong());
    }

    static synchronized void off(Object owner) {
        OPEN.remove(owner);
    }

    static synchronized boolean now() {
        long t = clock.getAsLong();
        OPEN.values().removeIf(since -> t - since > MAX_TURN_MS);
        return !OPEN.isEmpty();
    }
}
