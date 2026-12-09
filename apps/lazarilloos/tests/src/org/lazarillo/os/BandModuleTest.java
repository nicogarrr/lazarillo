package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import org.lazarillo.os.band.BandBridge;
import org.lazarillo.os.band.BandEvent;
import org.lazarillo.os.band.BleFrames;
import org.lazarillo.os.band.SimulatedBandBridge;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Mejora 4: puente pulsera→móvil. Sin hardware: el parser de tramas BLE y el
 * simulador se ensayan en el host; BleBandBridge queda NO PROBADO por diseño.
 */
@RunWith(RobolectricTestRunner.class)  // org.json real (los stubs de android.jar lanzan RuntimeException)
@Config(sdk = 34)
public class BandModuleTest {

    private static BandEvent sample() {
        return new BandEvent(BandEvent.ZONE_CHANGE, 7, "cocina", BandEvent.ZONE_OK,
                64, BandEvent.NOT_INFERRED, 42L, 1_760_000_000L, BandEvent.SOURCE_BLE);
    }

    @Test
    public void frameRoundTripKeepsEveryField() throws Exception {
        BandEvent e = sample();
        BandEvent back = BleFrames.parse(BleFrames.build(e));
        assertEquals(e.kind, back.kind);
        assertEquals(e.tagId, back.tagId);
        assertEquals(e.room, back.room);
        assertEquals(e.zoneState, back.zoneState);
        assertEquals(e.bandBattery, back.bandBattery);
        assertEquals(e.fallCertainty, back.fallCertainty);
        assertEquals(e.seq, back.seq);
        assertEquals(e.occurredAtUtcS, back.occurredAtUtcS);
    }

    @Test
    public void absentValuesStayNullNeverZero() throws Exception {
        BandEvent e = new BandEvent(BandEvent.BUTTON, null, null, null,
                null, BandEvent.NOT_INFERRED, null, 1_760_000_000L, BandEvent.SOURCE_BLE);
        BandEvent back = BleFrames.parse(BleFrames.build(e));
        assertNull("batería ausente no es 0", back.bandBattery);
        assertNull(back.tagId);
        assertNull(back.room);
        assertNull(back.zoneState);
        assertNull(back.seq);
        JSONObject json = back.toJson();
        assertTrue(json.isNull("band_battery"));
        assertTrue(json.isNull("tag_id"));
        assertTrue(json.isNull("room"));
        assertTrue(json.isNull("seq"));
    }

    @Test
    public void jsonRowMatchesElderBandEventsShape() {
        JSONObject json = sample().toJson();
        assertEquals("zone_change", json.optString("kind"));
        assertEquals(7, json.optInt("tag_id"));
        assertEquals("cocina", json.optString("room"));
        assertEquals("ok", json.optString("zone_state"));
        assertEquals(64, json.optInt("band_battery"));
        assertEquals("NOT_INFERRED", json.optString("fall_certainty"));
        assertEquals(42L, json.optLong("seq"));
        assertEquals("bridge", json.optString("source"));
        assertTrue(json.optString("occurred_at").endsWith("Z"));
    }

    @Test
    public void malformedFramesFailLoudly() {
        assertParseFails(null);
        assertParseFails(new byte[3]);                       // corta
        assertParseFails(with(0, 9));                        // versión desconocida
        assertParseFails(with(1, 99));                       // kind desconocido
        assertParseFails(with(2, 7));                        // certeza desconocida
        assertParseFails(with(3, 150));                      // batería fuera de rango
        assertParseFails(with(6, 40));                       // habitación desconocida
        assertParseFails(with(7, 40));                       // estado de zona desconocido
    }

    private static byte[] with(int offset, int value) {
        byte[] f = BleFrames.build(sample());
        f[offset] = (byte) value;
        return f;
    }

    private static void assertParseFails(byte[] frame) {
        try {
            BleFrames.parse(frame);
            fail("debía lanzar ParseException");
        } catch (BleFrames.ParseException expected) {
        }
    }

    @Test
    public void fallCertaintyComesOnlyFromTheSource() throws Exception {
        BandEvent fall = new BandEvent(BandEvent.FALL, 7, "salon", BandEvent.ZONE_OK,
                null, BandEvent.OBSERVADO, 43L, 1_760_000_100L, BandEvent.SOURCE_BLE);
        BandEvent back = BleFrames.parse(BleFrames.build(fall));
        assertEquals(BandEvent.OBSERVADO, back.fallCertainty);
        // Un evento sin certeza declarada queda NOT_INFERRED, nunca inferida por el móvil.
        assertEquals(BandEvent.NOT_INFERRED, sample().fallCertainty);
    }

    @Test
    public void simulatorEmitsTheScriptInOrderAndStops() {
        final List<BandEvent> got = new ArrayList<>();
        final List<String> errors = new ArrayList<>();
        SimulatedBandBridge bridge = new SimulatedBandBridge(SimulatedBandBridge.demoMorning(1_760_000_000L));
        bridge.start(new BandBridge.Listener() {
            @Override public void onBandEvent(BandEvent event) { got.add(event); }
            @Override public void onBridgeError(String reason) { errors.add(reason); }
        });
        assertEquals(5, got.size());
        assertTrue(errors.isEmpty());
        assertEquals(BandEvent.STATE, got.get(0).kind);
        assertEquals(BandEvent.BUTTON, got.get(3).kind);
        assertEquals(BandEvent.UNKNOWN_ZONE, got.get(4).room);
        assertEquals(0, bridge.pending());
        for (BandEvent e : got) assertEquals(BandEvent.SOURCE_SIM, e.source);
        bridge.stop();
        assertFalse(bridge.isRunning());
    }

    @Test
    public void emptyScriptFailsLoudly() {
        final List<String> errors = new ArrayList<>();
        SimulatedBandBridge bridge = new SimulatedBandBridge(Collections.emptyList());
        bridge.start(new BandBridge.Listener() {
            @Override public void onBandEvent(BandEvent event) { fail("sin guion no hay eventos"); }
            @Override public void onBridgeError(String reason) { errors.add(reason); }
        });
        assertEquals(1, errors.size());
    }

    @Test
    public void outOfRangeBatteryIsRejectedAtConstruction() {
        try {
            new BandEvent(BandEvent.BATTERY, 7, null, null, 250,
                    BandEvent.NOT_INFERRED, 1L, 1_760_000_000L, BandEvent.SOURCE_SIM);
            fail("debía rechazar batería > 100");
        } catch (IllegalArgumentException expected) {
        }
    }
}
