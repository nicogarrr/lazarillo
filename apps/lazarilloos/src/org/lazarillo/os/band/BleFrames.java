package org.lazarillo.os.band;

/**
 * Parser of the bracelet's BLE notification frames (mejora 4). Pure Java, no
 * Android BLE types, so the host tests cover it without hardware.
 *
 * Frame format v1 (DISEÑO, 20 bytes, little-endian; fixed while there is no
 * real bracelet to match):
 *   [0]    version, must be 1
 *   [1]    kind: 0=state 1=zone_change 2=battery 3=fall 4=button 5=offline
 *   [2]    fall certainty: 0=NOT_INFERRED 1=CANDIDATO 2=OBSERVADO
 *   [3]    battery 0-100, or 0xFF = absent (never a guessed 0)
 *   [4-5]  tag id uint16, or 0xFFFF = absent
 *   [6]    room: 0=UNKNOWN 1=dormitorio 2=cama 3=salon 4=sofa 5=bano 6=cocina,
 *          or 0xFF = the event does not report a zone
 *   [7]    zone state: 0=unknown 1=ok 2=no_fix 3=offline, or 0xFF = absent
 *   [8-11] seq uint32, or 0xFFFFFFFF = absent
 *   [12-19] occurred_at, epoch seconds int64 (utc_s contract)
 *
 * Any out-of-range value is a ParseException (fail loud): the bridge reports
 * it through onBridgeError and the frame is dropped, never repaired.
 */
public final class BleFrames {
    private BleFrames() {}

    public static final int FRAME_LEN = 20;

    public static final class ParseException extends Exception {
        ParseException(String reason) { super(reason); }
    }

    private static final String[] KINDS = {
            BandEvent.STATE, BandEvent.ZONE_CHANGE, BandEvent.BATTERY,
            BandEvent.FALL, BandEvent.BUTTON, BandEvent.OFFLINE};
    private static final String[] CERTAINTIES = {
            BandEvent.NOT_INFERRED, BandEvent.CANDIDATO, BandEvent.OBSERVADO};
    private static final String[] ROOMS = {
            BandEvent.UNKNOWN_ZONE, "dormitorio", "cama", "salon", "sofa", "bano", "cocina"};
    private static final String[] ZONE_STATES = {
            BandEvent.ZONE_UNKNOWN, BandEvent.ZONE_OK, BandEvent.ZONE_NO_FIX, BandEvent.ZONE_OFFLINE};

    /** Parses one frame; throws ParseException on anything malformed. */
    public static BandEvent parse(byte[] f) throws ParseException {
        if (f == null) throw new ParseException("trama nula");
        if (f.length != FRAME_LEN) throw new ParseException("trama de " + f.length + " bytes, esperaba " + FRAME_LEN);
        int version = f[0] & 0xFF;
        if (version != 1) throw new ParseException("versión de trama " + version + ", solo se entiende la 1");

        int kind = f[1] & 0xFF;
        if (kind >= KINDS.length) throw new ParseException("kind desconocido: " + kind);
        int certainty = f[2] & 0xFF;
        if (certainty >= CERTAINTIES.length) throw new ParseException("certeza de caída desconocida: " + certainty);

        int batt = f[3] & 0xFF;
        if (batt != 0xFF && batt > 100) throw new ParseException("batería fuera de rango: " + batt);
        int tag = u16(f, 4);
        int room = f[6] & 0xFF;
        if (room != 0xFF && room >= ROOMS.length) throw new ParseException("habitación desconocida: " + room);
        int zoneState = f[7] & 0xFF;
        if (zoneState != 0xFF && zoneState >= ZONE_STATES.length)
            throw new ParseException("estado de zona desconocido: " + zoneState);
        long seq = u32(f, 8);
        long at = i64(f, 12);
        if (at < 0) throw new ParseException("occurred_at negativo");

        return new BandEvent(
                KINDS[kind],
                tag == 0xFFFF ? null : tag,
                room == 0xFF ? null : ROOMS[room],
                zoneState == 0xFF ? null : ZONE_STATES[zoneState],
                batt == 0xFF ? null : batt,
                CERTAINTIES[certainty],
                seq == 0xFFFFFFFFL ? null : seq,
                at,
                BandEvent.SOURCE_BLE);
    }

    /** Builds a frame; the simulator's mirror, for tests and for the future bracelet firmware. */
    public static byte[] build(BandEvent e) {
        byte[] f = new byte[FRAME_LEN];
        f[0] = 1;
        f[1] = (byte) indexOf(KINDS, e.kind);
        f[2] = (byte) indexOf(CERTAINTIES, e.fallCertainty);
        f[3] = (byte) (e.bandBattery == null ? 0xFF : e.bandBattery);
        put16(f, 4, e.tagId == null ? 0xFFFF : e.tagId);
        f[6] = (byte) (e.room == null ? 0xFF : indexOf(ROOMS, e.room));
        f[7] = (byte) (e.zoneState == null ? 0xFF : indexOf(ZONE_STATES, e.zoneState));
        put32(f, 8, e.seq == null ? 0xFFFFFFFFL : e.seq);
        put64(f, 12, e.occurredAtUtcS);
        return f;
    }

    private static int indexOf(String[] table, String v) {
        for (int i = 0; i < table.length; i++) if (table[i].equals(v)) return i;
        throw new IllegalArgumentException("valor fuera de tabla: " + v);
    }

    private static int u16(byte[] f, int off) {
        return (f[off] & 0xFF) | ((f[off + 1] & 0xFF) << 8);
    }

    private static long u32(byte[] f, int off) {
        return ((long) u16(f, off)) | (((long) u16(f, off + 2)) << 16);
    }

    private static long i64(byte[] f, int off) {
        long v = 0;
        for (int i = 7; i >= 0; i--) v = (v << 8) | (f[off + i] & 0xFF);
        return v;
    }

    private static void put16(byte[] f, int off, int v) {
        f[off] = (byte) v;
        f[off + 1] = (byte) (v >> 8);
    }

    private static void put32(byte[] f, int off, long v) {
        put16(f, off, (int) v);
        put16(f, off + 2, (int) (v >> 16));
    }

    private static void put64(byte[] f, int off, long v) {
        for (int i = 0; i < 8; i++) f[off + i] = (byte) (v >> (8 * i));
    }
}
