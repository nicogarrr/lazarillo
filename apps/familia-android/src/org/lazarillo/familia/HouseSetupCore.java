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
 *  - POST /config/install (contrato FINAL del firmware, v6): la firma cubre
 *    la ACCIÓN concreta: "install_arm" para armar (enable:true) e
 *    "install_disarm" para desarmar (enable:false). Una firma de armar no
 *    autoriza desarmar. Una firma inválida no consume el challenge.
 *  - Persistencia del tag: solo un fallo de staging garantiza "config previa
 *    intacta". Si el índice o la ACTIVACIÓN no se confirman (500), el estado
 *    tras reiniciar es DESCONOCIDO (puede arrancar la versión nueva): NO es
 *    una cancelación segura y la app lo dice así, ofreciendo releer
 *    GET /config para ver qué versión quedó.
 *  - Paseo de enseñanza: >=30 muestras por habitación, envolvente >=1 m² y
 *    cobertura interior real (no vale rellenar solo el contorno); si no, la
 *    zona queda "no comprobada" y se dice así, nunca se inventa.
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

    /**
     * Firma de ARMAR el modo instalación (contrato final del tag): el
     * propósito "install_arm" queda dentro del HMAC, así que una firma de
     * armar no puede reutilizarse para desarmar ni para otra acción.
     */
    static String firmaInstallArm(String claveHex, String nonce) {
        return firmaEscritura(claveHex, "install_arm", nonce, null);
    }

    /** Firma de DESARMAR: propósito "install_disarm", distinto del de armar. */
    static String firmaInstallDisarm(String claveHex, String nonce) {
        return firmaEscritura(claveHex, "install_disarm", nonce, null);
    }

    /** Cuerpo de POST /config/install para armar el modo instalación. */
    static String installArmBody(String nonce, String hmac) throws org.json.JSONException {
        return new JSONObject()
                .put("enable", true)
                .put("nonce", nonce)
                .put("hmac", hmac)
                .toString();
    }

    /** Cuerpo de POST /config/install para desarmar (misma autorización). */
    static String installDisarmBody(String nonce, String hmac) throws org.json.JSONException {
        return new JSONObject()
                .put("enable", false)
                .put("nonce", nonce)
                .put("hmac", hmac)
                .toString();
    }

    // ---- Resultado de una escritura en el tag (persistencia honesta) ----

    /**
     * Qué pasó de verdad con un POST /config/anchors. El contrato del tag
     * (v6) distingue: solo el fallo de STAGING garantiza que la config
     * previa quedó intacta; si el índice o la activación no se confirman,
     * el estado tras reiniciar es DESCONOCIDO y puede arrancar la versión
     * nueva. Nunca tratar un 500 genérico como cancelación segura.
     */
    enum ResultadoEscritura {
        ENCOLADA,            // 202: aceptada y encolada; se aplica en el siguiente ciclo
        RECHAZADA,           // 4xx: entrada o autorización inválida; nada persistido
        PREVIA_CONSERVADA,   // 500 staging no verificado: la config previa quedó intacta
        ESTADO_DESCONOCIDO   // 500 índice/activación no confirmados, o 2xx que NO es el
                             // acuse 202 esperado: no consta aplicada; tras reiniciar puede
                             // arrancar la versión NUEVA; NO es una cancelación segura
    }

    /** Clasifica la respuesta del tag a una escritura de configuración. */
    static ResultadoEscritura clasificarRespuestaEscritura(int httpStatus, String errorBody) {
        // Solo el acuse EXACTO 202 del contrato cuenta como aceptada; cualquier
        // otro 2xx no confirma nada y cae en ESTADO_DESCONOCIDO (auditoría v5).
        if (httpStatus == 202) return ResultadoEscritura.ENCOLADA;
        if (httpStatus >= 400 && httpStatus < 500) return ResultadoEscritura.RECHAZADA;
        // El diagnóstico por cuerpo solo vale en el estado de error DOCUMENTADO
        // (500). Un 2xx con cuerpo contradictorio NO puede declarar conservada
        // la configuración anterior (auditoría v6).
        if (httpStatus == 500) {
            String e = errorBody == null ? "" : errorBody;
            if (e.contains("slot write not verified"))
                return ResultadoEscritura.PREVIA_CONSERVADA;
        }
        // "index flip unconfirmed" y "activation not confirmed": no se puede
        // saber qué versión arrancará tras reiniciar.
        return ResultadoEscritura.ESTADO_DESCONOCIDO;
    }

    /** Mensaje honesto (voz de la app) para cada resultado de escritura. */
    static String mensajeResultadoEscritura(ResultadoEscritura r) {
        switch (r) {
            case ENCOLADA:
                // 202 = encolada, no aplicada: el solver la aplica en su ciclo.
                return "Configuración aceptada: queda encolada y se aplica en el "
                        + "siguiente ciclo del solver";
            case RECHAZADA:
                return "El tag rechazó la configuración: no se guardó nada";
            case PREVIA_CONSERVADA:
                return "No se pudo guardar: la configuración anterior sigue intacta";
            case ESTADO_DESCONOCIDO:
            default:
                return "No se pudo confirmar el guardado: al reiniciar el tag podría "
                        + "arrancar la configuración NUEVA o la anterior. No repitas el "
                        + "alta sin comprobar antes el estado en la pantalla del tag";
        }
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
    /** Celda de la rejilla de cobertura interior (m). */
    static final float COVERAGE_CELL_M = 0.5f;
    /** Fracción mínima de celdas interiores pisadas: sin ella, el paseo solo
     *  rellenó el contorno y la habitación NO queda comprobada (auditoría). */
    static final float MIN_COVERAGE_FRAC = 0.5f;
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
     * Cobertura interior real del paseo: rejilla de COVERAGE_CELL_M sobre la
     * envolvente; una celda es interior si su centro cae dentro de la
     * envolvente, y está pisada si contiene alguna muestra. Devuelve la
     * fracción pisada (0 si no hay celdas interiores). Un paseo que solo
     * recorre el perímetro deja el interior vacío y aquí se nota.
     *
     * OJO: es un indicador de COBERTURA DEL PASEO (qué superficie pisó la
     * persona), NO una medida de precisión física de la habitación. Una
     * cobertura alta no dice nada sobre el error de posición en metros.
     */
    static float coberturaInterior(List<float[]> muestras) {
        List<float[]> hull = convexHull(muestras);
        if (hull.size() < 3) return 0.0f;
        float minX = hull.get(0)[0], maxX = minX, minY = hull.get(0)[1], maxY = minY;
        for (float[] p : hull) {
            if (p[0] < minX) minX = p[0];
            if (p[0] > maxX) maxX = p[0];
            if (p[1] < minY) minY = p[1];
            if (p[1] > maxY) maxY = p[1];
        }
        int nx = (int) Math.floor((maxX - minX) / COVERAGE_CELL_M) + 1;
        int ny = (int) Math.floor((maxY - minY) / COVERAGE_CELL_M) + 1;
        if (nx <= 0 || ny <= 0) return 0.0f;
        boolean[][] interior = new boolean[nx][ny];
        boolean[][] pisada = new boolean[nx][ny];
        int nInterior = 0;
        for (int ix = 0; ix < nx; ix++)
            for (int iy = 0; iy < ny; iy++) {
                float cx = minX + (ix + 0.5f) * COVERAGE_CELL_M;
                float cy = minY + (iy + 0.5f) * COVERAGE_CELL_M;
                if (puntoEnConvexo(hull, cx, cy)) { interior[ix][iy] = true; nInterior++; }
            }
        if (nInterior == 0) return 0.0f;
        int nPisada = 0;
        for (float[] p : muestras) {
            int ix = (int) Math.floor((p[0] - minX) / COVERAGE_CELL_M);
            int iy = (int) Math.floor((p[1] - minY) / COVERAGE_CELL_M);
            if (ix < 0 || iy < 0 || ix >= nx || iy >= ny) continue;
            if (interior[ix][iy] && !pisada[ix][iy]) { pisada[ix][iy] = true; nPisada++; }
        }
        return (float) nPisada / nInterior;
    }

    /**
     * ¿El paseo basta para dar la habitación por comprobada? Muestras,
     * superficie Y cobertura interior (no basta el contorno). Si no, la zona
     * queda "no comprobada" y la app lo dice así (nunca se inventa cobertura).
     */
    static boolean paseoSuficiente(List<float[]> muestras) {
        if (muestras.size() < MIN_WALK_PTS) return false;
        if (polygonArea(convexHull(muestras)) < MIN_HULL_AREA) return false;
        return coberturaInterior(muestras) >= MIN_COVERAGE_FRAC;
    }

    /** Motivo honesto cuando el paseo no basta (para "zona no comprobada"). */
    static String paseoMotivo(List<float[]> muestras) {
        if (muestras.size() < MIN_WALK_PTS)
            return "pocas muestras del paseo (" + muestras.size() + "/" + MIN_WALK_PTS + ")";
        float area = polygonArea(convexHull(muestras));
        if (area < MIN_HULL_AREA)
            return "zona no comprobada: el paseo cubrió muy poca superficie";
        if (coberturaInterior(muestras) < MIN_COVERAGE_FRAC)
            return "zona no comprobada: el paseo dejó el interior sin pisar, "
                    + "camina también por el centro de la habitación";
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
