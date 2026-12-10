package org.lazarillo.familia;

import org.json.JSONObject;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/**
 * Cliente del tag para el alta guiada: challenge -> arm -> anchors -> disarm,
 * con el contrato FINAL del firmware (#224 v6). Lógica pura: el transporte
 * HTTP se inyecta (en producción, HttpURLConnection; en tests, un servidor
 * simulado), así que esta clase se ensaya entera en JVM.
 *
 * Reglas del contrato (firmware):
 *  - Cada nonce es de UN solo uso (TTL 60 s): armar, escribir y desarmar usan
 *    un challenge NUEVO cada uno.
 *  - La firma cubre la acción concreta: "install_arm" / "install_disarm"
 *    (cuerpo) y "anchors" (cabeceras X-Cfg-Nonce / X-Cfg-Hmac sobre el cuerpo
 *    exacto).
 *  - Si el tag no confirma el guardado (500 de índice/activación), NO es una
 *    cancelación segura: el cliente relee GET /config y dice qué versión
 *    declara el tag, dejando claro que al reiniciar podría cambiar.
 *  - Credenciales fuera de logs: esta clase no registra nada y ningún
 *    mensaje de error lleva clave, firma ni nonce.
 */
final class TagClient {
    private TagClient() {}

    /** Tiempo límite por petición (ms): el tag es local y responde rápido. */
    static final int TIMEOUT_MS = 5000;

    /** Transporte HTTP inyectable (producción: HttpURLConnection). */
    interface Transport {
        Respuesta request(String metodo, String url, String cuerpo,
                          Map<String, String> cabeceras, int timeoutMs) throws IOException;
    }

    static final class Respuesta {
        final int status;
        final String cuerpo;

        Respuesta(int status, String cuerpo) {
            this.status = status;
            this.cuerpo = cuerpo;
        }
    }

    enum EstadoSubida {
        APLICADA,            // 202: guardada y aplicada en el siguiente ciclo del solver
        RECHAZADA,           // 4xx: entrada o autorización inválida; nada persistido
        PREVIA_CONSERVADA,   // 500 staging: la config previa quedó intacta (cancelación segura)
        ESTADO_DESCONOCIDO,  // 500 índice/activación: al reiniciar puede arrancar la NUEVA
        NO_ARMADO,           // el tag no aceptó armar el modo instalación
        ERROR_RED            // red/tiempo límite; el estado puede ser cualquiera
    }

    static final class Resultado {
        final EstadoSubida estado;
        final String mensaje;          // honesto, sin credenciales
        final Integer versionVigente;  // versión que declara el tag si se pudo releer

        Resultado(EstadoSubida estado, String mensaje, Integer versionVigente) {
            this.estado = estado;
            this.mensaje = mensaje;
            this.versionVigente = versionVigente;
        }
    }

    /**
     * Sube la configuración de anclas al tag y la deja desarmado. Nunca lanza
     * por errores del tag o de red: devuelve un Resultado honesto.
     */
    static Resultado subirConfiguracion(Transport t, String baseUrl, String claveHex,
                                        int[] perfil, int[] ids, float[][] pos, int version) {
        boolean armado = false;
        try {
            // 1. Armar el modo instalación (challenge + firma install_arm).
            String nonce = challenge(t, baseUrl);
            Respuesta arm = t.request("POST", baseUrl + "/config/install",
                    HouseSetupCore.installArmBody(nonce, HouseSetupCore.firmaInstallArm(claveHex, nonce)),
                    null, TIMEOUT_MS);
            if (arm.status != 200)
                return new Resultado(EstadoSubida.NO_ARMADO,
                        "El tag no aceptó abrir el modo instalación (HTTP " + arm.status
                                + "). Acércate al tag y repite el alta", null);
            armado = true;

            // 2. Escribir la configuración (challenge NUEVO + firma anchors).
            String cuerpo = HouseSetupCore.configPostBody(perfil, ids, pos, version, null);
            String nonce2 = challenge(t, baseUrl);
            Map<String, String> cab = new HashMap<>();
            cab.put("X-Cfg-Nonce", nonce2);
            cab.put("X-Cfg-Hmac", HouseSetupCore.firmaEscritura(claveHex, "anchors", nonce2, cuerpo));
            Respuesta w = t.request("POST", baseUrl + "/config/anchors", cuerpo, cab, TIMEOUT_MS);

            HouseSetupCore.ResultadoEscritura rw =
                    HouseSetupCore.clasificarRespuestaEscritura(w.status, w.cuerpo);
            switch (rw) {
                case APLICADA:
                    return new Resultado(EstadoSubida.APLICADA,
                            "Configuración de anclas guardada y aplicada (versión " + version + ")",
                            version);
                case RECHAZADA:
                    return new Resultado(EstadoSubida.RECHAZADA,
                            "El tag rechazó la configuración: no se guardó nada (HTTP "
                                    + w.status + ")", null);
                case PREVIA_CONSERVADA:
                    return new Resultado(EstadoSubida.PREVIA_CONSERVADA,
                            "No se pudo guardar: la configuración anterior sigue intacta",
                            releerVersion(t, baseUrl));
                case ESTADO_DESCONOCIDO:
                default:
                    // Recuperación explícita: releer qué versión declara el tag.
                    Integer vigente = releerVersion(t, baseUrl);
                    String detalle = vigente == null
                            ? "no se pudo releer qué versión declara el tag"
                            : "el tag declara ahora la versión " + vigente + " en uso";
                    return new Resultado(EstadoSubida.ESTADO_DESCONOCIDO,
                            "No se pudo confirmar el guardado: " + detalle
                                    + ", pero al reiniciar podría arrancar la versión NUEVA o la anterior. "
                                    + "Comprueba el estado en la pantalla del tag antes de repetir el alta",
                            vigente);
            }
        } catch (IOException e) {
            // Tiempo límite o red: NO se sabe hasta dónde llegó la operación.
            return new Resultado(EstadoSubida.ERROR_RED,
                    "Sin respuesta del tag (" + e.getClass().getSimpleName()
                            + "): comprueba que el móvil está en la wifi de casa y repite el alta",
                    null);
        } catch (org.json.JSONException e) {
            // Inalcanzable en la práctica (cuerpos construidos por el Core):
            // es un fallo de programación, no del tag ni de la red.
            throw new IllegalStateException("cuerpo JSON mal construido", e);
        } finally {
            if (armado) desarmar(t, baseUrl, claveHex);  // mejor esfuerzo, sin ocultar el resultado
        }
    }

    /** Pide un nonce nuevo al tag (un solo uso, TTL 60 s). */
    private static String challenge(Transport t, String baseUrl) throws IOException {
        Respuesta r = t.request("GET", baseUrl + "/config/install/challenge", null, null, TIMEOUT_MS);
        if (r.status != 200)
            throw new IOException("challenge HTTP " + r.status);
        try {
            return new JSONObject(r.cuerpo).getString("nonce");
        } catch (org.json.JSONException e) {
            throw new IOException("challenge mal formado");
        }
    }

    /** Desarma el modo instalación con su propio challenge y firma install_disarm. */
    private static void desarmar(Transport t, String baseUrl, String claveHex) {
        try {
            String nonce = challenge(t, baseUrl);
            t.request("POST", baseUrl + "/config/install",
                    HouseSetupCore.installDisarmBody(nonce, HouseSetupCore.firmaInstallDisarm(claveHex, nonce)),
                    null, TIMEOUT_MS);
        } catch (IOException | org.json.JSONException e) {
            // Mejor esfuerzo: la ventana caduca sola (TTL del firmware).
        }
    }

    /** Versión que declara el tag en GET /config (campo cfg.v), o null. */
    private static Integer releerVersion(Transport t, String baseUrl) {
        try {
            Respuesta r = t.request("GET", baseUrl + "/config", null, null, TIMEOUT_MS);
            if (r.status != 200) return null;
            return new JSONObject(r.cuerpo).getJSONObject("cfg").getInt("v");
        } catch (IOException | org.json.JSONException e) {
            return null;
        }
    }
}
