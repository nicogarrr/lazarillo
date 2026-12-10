package org.lazarillo.familia;

import android.graphics.Color;
import android.widget.LinearLayout;

import java.util.ArrayList;
import java.util.List;

/**
 * «Configurar casa»: guía del alta (registro del marco + paseo de enseñanza +
 * envío de la configuración de anclas al tag). MODO SIMULADO: no usa ARCore,
 * no habla con ningún tag real y no guarda claves; todo lo que muestra viene
 * de datos sintéticos y de un transporte en memoria. La marca SIMULADO está
 * siempre visible mientras el modo real no exista.
 *
 * Toda la lógica comprobable vive fuera: HouseSetupCore (registro, paseo,
 * firma, resultado de la escritura), KabschSolver (alineación) y TagClient
 * (flujo con el tag). Esta pantalla solo los presenta.
 *
 * Para abrirla cuando se decida: CasaSetupScreen.show(activity). No está
 * cableada a ninguna pestaña todavía (PR sin integrar).
 */
final class CasaSetupScreen {
    private CasaSetupScreen() {}

    private static final int TINT_SIMULADO = 0xFFB45309;  // ámbar: aviso visible

    /** Poses sintéticas junto a las 6 anclas del piso de pruebas (marco casa). */
    private static final float[][] POSES_SIMULADAS = {
            {0.3f, 0.3f, 1.8f}, {3.7f, 0.3f, 1.8f}, {3.7f, 2.7f, 1.8f},
            {0.3f, 2.7f, 0.5f}, {1.9f, 1.5f, 1.2f}, {0.9f, 2.2f, 2.5f}};

    private static final class Estado {
        final List<HouseSetupCore.Registro> registros = new ArrayList<>();
        String alineacion = "";
        String paseo = "";
        String envio = "";
    }

    static void show(MainActivity a) {
        Ui.Sheet s = new Ui.Sheet(a, "Configurar casa", null);
        s.setCancelLabel("Cerrar");
        Estado st = new Estado();
        render(a, s, st);
        s.show();
    }

    private static void render(MainActivity a, Ui.Sheet s, Estado st) {
        LinearLayout body = s.body();
        body.removeAllViews();

        // Marca SIMULADO: siempre visible, primera tarjeta.
        LinearLayout banner = Ui.tintedCard(a, TINT_SIMULADO);
        banner.addView(Ui.body(a, "MODO SIMULADO: no usa ARCore, no habla con el tag "
                + "real y no guarda claves. Los datos son sintéticos."));
        body.addView(banner);

        // 1. Registro del marco casa.
        LinearLayout reg = Ui.card(a);
        reg.addView(Ui.sectionHeader(a, "1 · Registro de las anclas"));
        reg.addView(Ui.body(a, HouseSetupCore.registroPrompt(st.registros)));
        reg.addView(Ui.caption(a, st.registros.size() + " etiquetas registradas (simuladas)"));
        if (st.registros.size() < POSES_SIMULADAS.length) {
            reg.addView(Ui.primaryButton(a, "Registrar etiqueta (simulado)", Ui.ACCENT, v -> {
                int i = st.registros.size();
                st.registros.add(new HouseSetupCore.Registro(
                        i + 1, POSES_SIMULADAS[i][0], POSES_SIMULADAS[i][1], POSES_SIMULADAS[i][2]));
                st.alineacion = "";
                render(a, s, st);
            }));
        }
        body.addView(reg);

        // 2. Alineación con el marco de autocal (Kabsch), simulada.
        if (HouseSetupCore.registroSuficiente(st.registros)) {
            LinearLayout al = Ui.card(a);
            al.addView(Ui.sectionHeader(a, "2 · Alineación con la autolocalización"));
            if (st.alineacion.isEmpty()) {
                al.addView(Ui.primaryButton(a, "Calcular alineación (simulado)", Ui.ACCENT, v -> {
                    st.alineacion = alinearSimulado(st.registros);
                    render(a, s, st);
                }));
            } else {
                al.addView(Ui.body(a, st.alineacion));
            }
            body.addView(al);
        }

        // 3. Paseo de enseñanza.
        LinearLayout pa = Ui.card(a);
        pa.addView(Ui.sectionHeader(a, "3 · Paseo de enseñanza"));
        if (!st.paseo.isEmpty()) pa.addView(Ui.body(a, st.paseo));
        pa.addView(Ui.primaryButton(a, "Simular paseo completo", Ui.ACCENT, v -> {
            st.paseo = paseoSimulado(true);
            render(a, s, st);
        }));
        pa.addView(Ui.secondaryButton(a, "Simular paseo solo por el borde", Ui.ACCENT, v -> {
            st.paseo = paseoSimulado(false);
            render(a, s, st);
        }));
        body.addView(pa);

        // 4. Envío al tag (transporte en memoria, sin red).
        LinearLayout en = Ui.card(a);
        en.addView(Ui.sectionHeader(a, "4 · Envío de la configuración (simulado)"));
        if (!st.envio.isEmpty()) en.addView(Ui.body(a, st.envio));
        en.addView(Ui.primaryButton(a, "Simular envío al tag", Ui.ACCENT, v -> {
            st.envio = envioSimulado();
            render(a, s, st);
        }));
        body.addView(en);
    }

    /** Alinea un marco "autocal" sintético (girado 90° y desplazado) con las poses. */
    private static String alinearSimulado(List<HouseSetupCore.Registro> regs) {
        float[][] autocal = new float[regs.size()][3];
        float[][] arcore = new float[regs.size()][3];
        for (int i = 0; i < regs.size(); i++) {
            HouseSetupCore.Registro r = regs.get(i);
            arcore[i] = new float[]{r.x, r.y, r.z};
            autocal[i] = new float[]{-r.y + 1.0f, r.x - 2.0f, r.z + 0.5f};  // marco girado
        }
        try {
            KabschSolver.Transform tr = KabschSolver.alinear(autocal, arcore);
            return "Alineación correcta (SIMULADO): " + tr.n + " correspondencias, "
                    + "residual RMS " + String.format(java.util.Locale.US, "%.3f", tr.rms)
                    + " m. El residual compara los dos juegos de puntos entre sí; "
                    + "no es la precisión física de la instalación.";
        } catch (IllegalArgumentException e) {
            return "No se pudo alinear (SIMULADO): " + e.getMessage();
        }
    }

    private static String paseoSimulado(boolean completo) {
        List<float[]> pts = new ArrayList<>();
        if (completo) {
            for (int iy = 0; iy < 8; iy++)
                for (int k = 0; k < 8; k++) {
                    int ix = (iy % 2 == 0) ? k : (7 - k);
                    pts.add(new float[]{0.25f + 0.5f * ix, 0.25f + 0.5f * iy});
                }
        } else {
            for (int i = 0; i < 15; i++) {
                float t = 4.0f * i / 14;
                pts.add(new float[]{t, 0});
                pts.add(new float[]{t, 4});
                pts.add(new float[]{0, t});
                pts.add(new float[]{4, t});
            }
        }
        boolean ok = HouseSetupCore.paseoSuficiente(pts);
        int pct = Math.round(100 * HouseSetupCore.coberturaInterior(pts));
        String txt = ok
                ? "Paseo comprobado (SIMULADO): " + pts.size() + " muestras, "
                + "cobertura interior pisada " + pct + "%."
                : "Zona no comprobada (SIMULADO): " + HouseSetupCore.paseoMotivo(pts)
                + " (cobertura interior pisada " + pct + "%).";
        return txt + " La cobertura mide qué superficie pisó el paseo, "
                + "no la precisión física en metros.";
    }

    /** Envío con el contrato real del tag pero contra un transporte en memoria. */
    private static String envioSimulado() {
        int[] perfil = {1, 2, 3, 4, 5, 6};
        String claveSimulada = "0000000000000000000000000000000000000000000000000000000000000000";
        TagClient.Resultado r = TagClient.subirConfiguracion(
                new SimuladoTransport(claveSimulada), "http://tag.simulado",
                claveSimulada, perfil, perfil, POSES_SIMULADAS, 1);
        String v = r.versionVigente == null ? "" : " Versión declarada por el tag: " + r.versionVigente + ".";
        return "(SIMULADO) " + r.mensaje + v;
    }

    /**
     * SIMULADO: transporte en memoria que valida las firmas de verdad y
     * responde como el tag, sin red ni dispositivo.
     */
    private static final class SimuladoTransport implements TagClient.Transport {
        private final String clave;
        private int nonceN = 0;
        private int version = 0;

        SimuladoTransport(String clave) {
            this.clave = clave;
        }

        @Override
        public TagClient.Respuesta request(String metodo, String url, String cuerpo,
                                           java.util.Map<String, String> cab, int timeoutMs) {
            if (url.endsWith("/config/install/challenge")) {
                return new TagClient.Respuesta(200,
                        "{\"nonce\":\"" + String.format("%032x", ++nonceN) + "\",\"ttl_s\":60}");
            }
            if (url.endsWith("/config/install")) {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(cuerpo);
                    String esperada = o.getBoolean("enable")
                            ? HouseSetupCore.firmaInstallArm(clave, o.getString("nonce"))
                            : HouseSetupCore.firmaInstallDisarm(clave, o.getString("nonce"));
                    if (!esperada.equals(o.getString("hmac")))
                        return new TagClient.Respuesta(403, "{\"error\":\"install authorization failed\"}");
                    return new TagClient.Respuesta(200, "{\"install_mode\":\"ok\"}");
                } catch (org.json.JSONException e) {
                    return new TagClient.Respuesta(400, "{\"error\":\"bad json\"}");
                }
            }
            if (url.endsWith("/config/anchors")) {
                String esperada = HouseSetupCore.firmaEscritura(
                        clave, "anchors", cab.get("X-Cfg-Nonce"), cuerpo);
                if (!esperada.equals(cab.get("X-Cfg-Hmac")))
                    return new TagClient.Respuesta(403, "{\"error\":\"write authorization failed\"}");
                version = 1;
                return new TagClient.Respuesta(202, "{\"applied\":\"next_cycle\"}");
            }
            if (url.endsWith("/config")) {
                return new TagClient.Respuesta(200,
                        "{\"cfg\":{\"v\":" + version + ",\"src\":\"simulado\",\"slot\":\"B\",\"backup\":false}}");
            }
            return new TagClient.Respuesta(404, "{}");
        }
    }
}
