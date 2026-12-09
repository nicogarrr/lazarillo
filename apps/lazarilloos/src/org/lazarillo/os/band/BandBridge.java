package org.lazarillo.os.band;

/**
 * Bridge between the elder's bracelet and the phone (mejora 4).
 *
 * Implementations:
 *  - SimulatedBandBridge: deterministic, scripted; for tests and demos (no hardware).
 *  - BleBandBridge: real BLE link. NO PROBADO: there is no bracelet yet, so it is
 *    compile-checked only and nothing in the app starts it by default.
 *
 * A bridge never invents data: what the bracelet did not send stays null in the
 * BandEvent, and a malformed frame is reported through onBridgeError, never
 * silently dropped or "fixed".
 */
public interface BandBridge {

    interface Listener {
        /** One event exactly as the bracelet stated it. Called on a background thread. */
        void onBandEvent(BandEvent event);
        /** The link or a frame failed, in plain words (never swallowed). */
        void onBridgeError(String reason);
    }

    /** Starts listening; events go to the listener until stop(). Idempotent. */
    void start(Listener listener);

    /** Stops listening and frees the link. Idempotent. */
    void stop();

    /** True while started. */
    boolean isRunning();
}
