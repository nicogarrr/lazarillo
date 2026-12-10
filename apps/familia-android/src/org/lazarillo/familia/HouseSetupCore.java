package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Alta de la casa (registro ARCore + paseo de enseñanza): lógica pura de la
 * pantalla «Configurar casa». Sin Android: se ensaya en JVM.
 *
 * Contratos que esta clase fija (verificado contra el firmware y el pipeline):
 *  - Registro del marco casa: >=4 correspondencias NO coplanares (3 puntos
 *    son siempre coplanares y no fijan la quiralidad; auditoría del pipeline,
 *    Indoor-UWB/tests/sim/house_setup.py kabsch_frame). La UX pide "una
 *    etiqueta más en otra altura" hasta que haya separación vertical.
 *  - POST /config/anchors del tag (PR firmware): cuerpo
 *    {"version":N>=1,"source":str,"anchors":[[x,y,z]...]} con las ternas en el
 *    ORDEN del perfil ID_PONG del tag, y autorización por escritura:
 *    cabeceras X-Cfg-Nonce / X-Cfg-Hmac con HMAC-SHA256 de la clave única del
 *    tag sobre "anchors:" nonce ":" cuerpo exacto (la clave se copió del
 *    Serial del tag en la instalación; el nonce sale de
 *    GET /config/install/challenge, un solo uso, TTL 60 s).
 *  - Paseo de enseñanza: >=30 muestras por habitación y envolvente >=1 m²;
 *    si no, la zona queda "no comprobada" y se dice así, nunca se inventa.
 *  - Clasificación: un punto dentro de varias habitaciones es
 *    "ubicación no confirmada" (el pipeline hace lo mismo).
 */
final class HouseSetupCore {
    private HouseSetupCore() {}

    // ---- Registro ARCore (marco casa) ----

    static final int MIN_REGISTROS = 4;
    /** Separación vertical mínima entre registros: sin ella son coplanares. */
    static final float MIN_Z_SPAN_M = 0.4f;
    /** Volumen mínimo del tetraedro (m^3): coplanaridad numérica. */
    static final float MIN_TETRA_VOL_M3 = 0.005f;

    static final class Registro {
        final int anchorId;
        final float x, y, z;  // pose ARCore (alineada a gravedad)

        Registro(int anchorId, float x, float y, float z) {
            this.anchorId = anchorId;
            this.x = x;
            this.y = y;
            this.z = z;
        }
    }

    /** Coplanaridad de 4 puntos: volumen del tetraedro ~0 -> no fijan el marco. */
    static float tetraVolume(Registro a, Registro b, Registro c, Registro d) {
        float ux = b.x - a.x, uy = b.y - a.y, uz = b.z - a.z;
        float vx = c.x - a.x, vy = c.y - a.y, vz = c.z - a.z;
        float wx = d.x - a.x, wy = d.y - a.y, wz = d.z - a.z;
        float cx = uy * vz - uz * vy, cy = uz * vx - ux * vz, cz = ux * vy - uy * vx;
        return Math.abs(cx * wx + cy * wy + cz * wz) / 6.0f;
    }

    /**
     * ¿El conjunto de registros fija el marco casa? >=4 y algún cuarteto no
     * coplanar (volumen y separación vertical por encima del ruido ARCore).
     */
    static boolean registroSuficiente(List<Registro> regs) {
        return mejorVolumen(regs) >= MIN_TETRA_VOL_M3 && zSpan(regs) >= MIN_Z_SPAN_M;
    }

    static float mejorVolumen(List<Registro> regs) {
        float best = 0.0f;
        int n = regs.size();
        for (int i = 0; i < n; i++)
            for (int j = i + 1; j < n; j++)
                for (int k = j + 1; k < n; k++)
                    for (int l = k + 1; l < n; l++) {
                        float v = tetraVolume(regs.get(i), regs.get(j), regs.get(k), regs.get(l));
                        if (v > best) best = v;
                    }
        return best;
    }

    static float zSpan(List<Registro> regs) {
        if (regs.isEmpty()) return 0.0f;
        float mn = regs.get(0).z, mx = regs.get(0).z;
        for (Registro r : regs) {
            if (r.z < mn) mn = r.z;
            if (r.z > mx) mx = r.z;
        }
        return mx - mn;
    }

    /** IDs duplicados no aportan geometría: un registro por ancla. */
    static boolean idRepetido(List<Registro> regs, int anchorId) {
        for (Registro r : regs) if (r.anchorId == anchorId) return true;
        return false;
    }

    /**
     * Mensaje de UX para el estado del registro (es-ES, voz de la app):
     * qué falta para poder fijar el marco casa.
     */
    static String registroPrompt(List<Registro> regs) {
        int n = regs.size();
        if (n < MIN_REGISTROS - 1)
            return "Registra " + (MIN_REGISTROS - n) + " etiquetas más junto a otras tantas anclas";
        if (n == MIN_REGISTROS - 1)
            return "Registra una etiqueta más en otra altura (sube el tag a una ancla alta o baja)";
        if (zSpan(regs) < MIN_Z_SPAN_M)
            return "Las etiquetas están todas a la misma altura: registra una más en otra altura";
        if (!registroSuficiente(regs))
            return "Las etiquetas casi forman un plano: registra una más en otra esquina o altura";
        return "Marco listo: " + n + " etiquetas registradas";
    }

    // ---- Autorización de escritura (contrato del tag) ----

    /** HMAC-SHA256 hex; javax.crypto es primitiva de plataforma (JVM y Android). */
    static String hmacSha256Hex(byte[] key, byte[] msg) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key, "HmacSHA256"));
            byte[] d = mac.doFinal(msg);
            StringBuilder sb = new StringBuilder(64);
            for (byte b : d) sb.append(Character.forDigit((b >> 4) & 15, 16))
                               .append(Character.forDigit(b & 15, 16));
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException("HmacSHA256 no disponible", e);
        }
    }

    /**
     * Cabecera X-Cfg-Hmac para una escritura: HMAC(clave, purpose ":" nonce
     * ":" cuerpo). El nonce es el de /config/install/challenge (un solo uso).
     */
    static String firmaEscritura(String claveHex, String purpose, String nonce, String cuerpo) {
        byte[] key = hexToBytes(claveHex);
        String msg = purpose + ":" + nonce + ":" + (cuerpo == null ? "" : cuerpo);
        return hmacSha256Hex(key, msg.getBytes(StandardCharsets.UTF_8));
    }

    static byte[] hexToBytes(String hex) {
        if (hex == null || (hex.length() & 1) != 0)
            throw new IllegalArgumentException("clave hex mal formada");
        byte[] out = new byte[hex.length() / 2];
        for (int i = 0; i < out.length; i++) {
            int hi = Character.digit(hex.charAt(2 * i), 16);
            int lo = Character.digit(hex.charAt(2 * i + 1), 16);
            if (hi < 0 || lo < 0) throw new IllegalArgumentException("clave hex mal formada");
            out[i] = (byte) ((hi << 4) | lo);
        }
        return out;
    }

    /** Cuerpo de POST /config/install para armar el modo instalación. */
    static String installArmBody(String nonce, String hmac) throws org.json.JSONException {
        return new JSONObject()
                .put("enable", true)
                .put("nonce", nonce)
                .put("hmac", hmac)
                .toString();
    }

    /**
     * Cuerpo EXACTO de POST /config/anchors: las ternas van en el ORDEN del
     * perfil del tag (ID_PONG); el índice i del array es la ancla perfil[i].
     * ids.length debe ser igual a perfil.length y cubrir exactamente esos IDs.
     */
    static String configPostBody(int[] perfil, int[] ids, float[][] pos,
                                 int version, String source) {
        if (ids.length != perfil.length || pos.length != ids.length)
            throw new IllegalArgumentException("anclas fuera del perfil del tag");
        for (int p : perfil) {
            boolean found = false;
            for (int id : ids) if (id == p) { found = true; break; }
            if (!found) throw new IllegalArgumentException("falta la ancla " + p + " del perfil");
        }
        try {
            JSONArray anchors = new JSONArray();
            for (int p : perfil) {
                int idx = -1;
                for (int i = 0; i < ids.length; i++) if (ids[i] == p) idx = i;
                JSONArray t = new JSONArray();
                for (int k = 0; k < 3; k++) {
                    float v = pos[idx][k];
                    if (Float.isNaN(v) || Float.isInfinite(v))
                        throw new IllegalArgumentException("coordenada no finita");
                    t.put((double) v);
                }
                anchors.put(t);
            }
            return new JSONObject()
                    .put("version", version)
                    .put("source", source == null ? "familia-android" : source)
                    .put("anchors", anchors)
                    .toString();
        } catch (org.json.JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    // ---- Paseo de enseñanza ----

    static final int MIN_WALK_PTS = 30;
    static final float MIN_HULL_AREA = 1.0f;
    static final String NO_CONFIRMADA = "ubicación no confirmada";

    /** Envolvente convexa (Andrew monotone chain) de las muestras del paseo. */
    static List<float[]> convexHull(List<float[]> pts) {
        List<float[]> p = new ArrayList<>(pts);
        p.sort((a, b) -> a[0] != b[0] ? Float.compare(a[0], b[0]) : Float.compare(a[1], b[1]));
        int n = p.size();
        if (n < 3) return new ArrayList<>(p);
        List<float[]> h = new ArrayList<>(2 * n);
        for (int i = 0; i < n; i++) {
            while (h.size() >= 2 && cross(h.get(h.size() - 2), h.get(h.size() - 1), p.get(i)) <= 0)
                h.remove(h.size() - 1);
            h.add(p.get(i));
        }
        int lower = h.size();
        for (int i = n - 2; i >= 0; i--) {
            while (h.size() > lower && cross(h.get(h.size() - 2), h.get(h.size() - 1), p.get(i)) <= 0)
                h.remove(h.size() - 1);
            h.add(p.get(i));
        }
        if (!h.isEmpty()) h.remove(h.size() - 1);
        return h;
    }

    private static float cross(float[] o, float[] a, float[] b) {
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    }

    static float polygonArea(List<float[]> poly) {
        float a = 0.0f;
        for (int i = 0; i < poly.size(); i++) {
            float[] p = poly.get(i), q = poly.get((i + 1) % poly.size());
            a += p[0] * q[1] - q[0] * p[1];
        }
        return Math.abs(a) / 2.0f;
    }

    /**
     * ¿El paseo basta para dar la habitación por comprobada? Si no, la zona
     * queda "no comprobada" y la app lo dice así (nunca se inventa cobertura).
     */
    static boolean paseoSuficiente(List<float[]> muestras) {
        if (muestras.size() < MIN_WALK_PTS) return false;
        return polygonArea(convexHull(muestras)) >= MIN_HULL_AREA;
    }

    /** Motivo honesto cuando el paseo no basta (para "zona no comprobada"). */
    static String paseoMotivo(List<float[]> muestras) {
        if (muestras.size() < MIN_WALK_PTS)
            return "pocas muestras del paseo (" + muestras.size() + "/" + MIN_WALK_PTS + ")";
        float area = polygonArea(convexHull(muestras));
        if (area < MIN_HULL_AREA)
            return "zona no comprobada: el paseo cubrió muy poca superficie";
        return "";
    }

    // ---- Clasificación de la posición en habitaciones ----

    static final class Habitacion {
        final String nombre;
        final List<float[]> hull;  // polígono convexo (x,y)

        Habitacion(String nombre, List<float[]> hull) {
            this.nombre = nombre;
            this.hull = hull;
        }
    }

    static boolean puntoEnConvexo(List<float[]> poly, float x, float y) {
        if (poly.size() < 3) return false;
        int sign = 0;
        for (int i = 0; i < poly.size(); i++) {
            float[] a = poly.get(i), b = poly.get((i + 1) % poly.size());
            float c = (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]);
            if (c > 1e-6f) { if (sign < 0) return false; sign = 1; }
            else if (c < -1e-6f) { if (sign > 0) return false; sign = -1; }
        }
        return true;
    }

    /**
     * Habitación de un punto. Si cae en VARIAS (paseos solapados) o en
     * ninguna: "ubicación no confirmada" — nunca una habitación inventada.
     */
    static String clasificar(List<Habitacion> habitaciones, float x, float y) {
        String hit = null;
        for (Habitacion h : habitaciones) {
            if (puntoEnConvexo(h.hull, x, y)) {
                if (hit != null) return NO_CONFIRMADA;  // solape: no se sabe
                hit = h.nombre;
            }
        }
        return hit == null ? NO_CONFIRMADA : hit;
    }
}
