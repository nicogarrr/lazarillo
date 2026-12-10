package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.IOException;
import java.net.SocketTimeoutException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * TagClient contra un SERVIDOR SIMULADO (sin dispositivos): verifica el
 * contrato final del tag — un challenge por operación, firma por acción
 * (install_arm / install_disarm / anchors), tiempo límite en cada llamada,
 * desarme siempre, recuperación explícita cuando el guardado no se confirma
 * y credenciales fuera de cualquier mensaje.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class TagClientTest {

    private static final String CLAVE =
            "0011223344556677889900aabbccddee0011223344556677889900aabbccddee";
    private static final int[] PERFIL = {1, 2, 3, 4, 5, 6};
    private static final int[] IDS = {1, 2, 3, 4, 5, 6};
    private static final float[][] POS = {
            {0, 0, 1.8f}, {4, 0, 1.8f}, {4, 3, 1.8f},
            {0, 3, 0.4f}, {2, 1.5f, 1.2f}, {1, 2.5f, 2.4f}};

    /** Tag simulado: valida firmas de verdad y guarda las peticiones. */
    private static final class FakeTag implements TagClient.Transport {
        final List<String> peticiones = new ArrayList<>();
        int nonceN = 0;
        int versionVigente = 7;          // la casa ya tenía una v7
        boolean escribeOk = true;
        boolean activacionNoConfirmada = false;
        boolean escribeAterriza = true;  // si la escritura llegó de verdad
        boolean respuesta2xxContradictoria = false;  // 2xx != 202 con cuerpo de error
        int timeoutEnPeticion = -1;      // 1-based: esa petición no responde

        @Override
        public TagClient.Respuesta request(String metodo, String url, String cuerpo,
                                           Map<String, String> cab, int timeoutMs) throws IOException {
            peticiones.add(metodo + " " + url);
            assertEquals(TagClient.TIMEOUT_MS, timeoutMs);  // siempre con tiempo límite
            if (peticiones.size() == timeoutEnPeticion) throw new SocketTimeoutException("timeout");
            if (url.endsWith("/config/install/challenge")) {
                return new TagClient.Respuesta(200,
                        "{\"nonce\":\"" + String.format("%032x", ++nonceN) + "\",\"ttl_s\":60}");
            }
            if (url.endsWith("/config/install") && "POST".equals(metodo)) {
                try {
                    JSONObject o = new JSONObject(cuerpo);
                    String nonce = o.getString("nonce");
                    String hmac = o.getString("hmac");
                    String esperada = o.getBoolean("enable")
                            ? HouseSetupCore.firmaInstallArm(CLAVE, nonce)
                            : HouseSetupCore.firmaInstallDisarm(CLAVE, nonce);
                    if (!esperada.equals(hmac))
                        return new TagClient.Respuesta(403, "{\"error\":\"install authorization failed\"}");
                    return new TagClient.Respuesta(200,
                            o.getBoolean("enable")
                                    ? "{\"install_mode\":\"armed\",\"ttl_s\":600}"
                                    : "{\"install_mode\":\"disarmed\"}");
                } catch (Exception e) {
                    return new TagClient.Respuesta(400, "{\"error\":\"bad json\"}");
                }
            }
            if (url.endsWith("/config/anchors")) {
                String nonce = cab.get("X-Cfg-Nonce");
                String hmac = cab.get("X-Cfg-Hmac");
                String esperada = HouseSetupCore.firmaEscritura(CLAVE, "anchors", nonce, cuerpo);
                if (!esperada.equals(hmac))
                    return new TagClient.Respuesta(403, "{\"error\":\"write authorization failed\"}");
                if (!escribeOk)
                    return new TagClient.Respuesta(500,
                            "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}");
                if (respuesta2xxContradictoria) {
                    // 2xx que NO es el acuse 202, con un cuerpo que contradice:
                    // no puede declarar nada (auditoría v6). La escritura SÍ
                    // llegó (runtime la declara), la persistencia es incierta.
                    versionVigente = 8;
                    return new TagClient.Respuesta(200,
                            "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}");
                }
                if (activacionNoConfirmada) {
                    if (escribeAterriza) versionVigente = 8;  // la escritura SÍ llegó
                    return new TagClient.Respuesta(500,
                            "{\"error\":\"activation not confirmed; boot state unknown, runtime not updated\"}");
                }
                versionVigente = 8;
                return new TagClient.Respuesta(202, "{\"applied\":\"next_cycle\"}");
            }
            if (url.endsWith("/config")) {
                return new TagClient.Respuesta(200,
                        "{\"cfg\":{\"v\":" + versionVigente + ",\"src\":\"familia-android\","
                                + "\"slot\":\"B\",\"backup\":false}}");
            }
            return new TagClient.Respuesta(404, "{}");
        }

        long cuenta(String fragmento) {
            return peticiones.stream().filter(p -> p.contains(fragmento)).count();
        }
    }

    @Test
    public void caminoFelizConTresChallengesYDesarme() {
        FakeTag tag = new FakeTag();
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ENCOLADA, r.estado);
        // 202 = ENCOLADA, no aplicada: no declaramos versión vigente nueva.
        assertTrue(r.mensaje, r.mensaje.contains("encolada"));
        assertFalse(r.mensaje, r.mensaje.contains("guardada y aplicada"));
        assertNull(r.versionVigente);
        // Un challenge NUEVO por operación: armar, escribir y desarmar.
        assertEquals(3, tag.cuenta("/config/install/challenge"));
        assertEquals(2, tag.cuenta("POST http://tag.local/config/install"));
        assertEquals(1, tag.cuenta("/config/anchors"));
    }

    @Test
    public void activacionNoConfirmadaRecuperaEstadoExplicitamente() {
        FakeTag tag = new FakeTag();
        tag.activacionNoConfirmada = true;
        tag.escribeAterriza = true;  // llegó: el tag declara la NUEVA versión
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ESTADO_DESCONOCIDO, r.estado);
        assertEquals(Integer.valueOf(8), r.versionVigente);  // releído de GET /config
        assertTrue(r.mensaje, r.mensaje.contains("NUEVA"));
        // distingue runtime de persistencia y no recomienda repetir a ciegas
        assertTrue(r.mensaje, r.mensaje.contains("runtime"));
        assertTrue(r.mensaje, r.mensaje.contains("REINICIAR"));
        assertTrue(r.mensaje, r.mensaje.contains("No repitas el alta sin comprobar"));
        assertFalse(r.mensaje, r.mensaje.contains("sigue intacta"));
        assertTrue(tag.peticiones.contains("GET http://tag.local/config"));  // hubo relectura
        assertEquals(2, tag.cuenta("POST http://tag.local/config/install"));  // y desarme
    }

    @Test
    public void activacionNoConfirmadaSinAterrizarDiceVersionAnterior() {
        FakeTag tag = new FakeTag();
        tag.activacionNoConfirmada = true;
        tag.escribeAterriza = false;  // no llegó: el tag sigue en v7
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ESTADO_DESCONOCIDO, r.estado);
        assertEquals(Integer.valueOf(7), r.versionVigente);
        assertTrue(r.mensaje.contains("podría ser la versión NUEVA"));  // sin prometer nada
    }

    @Test
    public void falloDeStagingEsLaUnicaCancelacionSegura() {
        FakeTag tag = new FakeTag();
        tag.escribeOk = false;
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.PREVIA_CONSERVADA, r.estado);
        assertEquals(Integer.valueOf(7), r.versionVigente);
        assertTrue(r.mensaje.contains("sigue intacta"));
    }

    @Test
    public void timeoutAntesDeEscribirEsErrorRed() {
        FakeTag tag = new FakeTag();
        tag.timeoutEnPeticion = 1;  // ni el primer challenge responde
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ERROR_RED, r.estado);
        assertTrue(r.mensaje.contains("Sin respuesta del tag"));
        assertEquals(0, tag.cuenta("/config/anchors"));  // nunca se envió escritura
    }

    @Test
    public void timeoutTrasEnviarEscrituraNoEsGarantiaDeNoAplicada() {
        // El POST /config/anchors no responde: la escritura PUDO aplicarse.
        // El cliente relee el estado y lo dice, nunca lo trata como fallida.
        FakeTag tag = new FakeTag();
        tag.timeoutEnPeticion = 4;   // el POST /config/anchors no responde
        tag.versionVigente = 8;      // y la escritura sí había llegado
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ESTADO_DESCONOCIDO, r.estado);
        assertEquals(Integer.valueOf(8), r.versionVigente);  // releído tras el timeout
        assertTrue(r.mensaje, r.mensaje.contains("no respondió tras enviar"));
        assertTrue(r.mensaje, r.mensaje.contains("NUEVA"));
        assertFalse(r.mensaje, r.mensaje.contains("no se guardó"));
        assertTrue(tag.peticiones.contains("GET http://tag.local/config"));  // relectura
        // desarme intentado pese al fallo (mejor esfuerzo)
        assertTrue(tag.cuenta("POST http://tag.local/config/install") >= 1);
    }

    @Test
    public void respuesta2xxContradictoriaEsEstadoDesconocido() {
        // Un 2xx distinto de 202 con cuerpo de error DOCUMENTADO de 500:
        // el diagnóstico por cuerpo no aplica fuera del 500 (auditoría v6).
        FakeTag tag = new FakeTag();
        tag.respuesta2xxContradictoria = true;
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ESTADO_DESCONOCIDO, r.estado);
        // NUNCA se declara conservada la anterior a partir de ese cuerpo
        assertFalse(r.mensaje, r.mensaje.contains("sigue intacta"));
        // hubo relectura y el manejo de la incertidumbre es explícito
        assertTrue(tag.peticiones.contains("GET http://tag.local/config"));
        assertEquals(Integer.valueOf(8), r.versionVigente);  // la escritura SÍ llegó
        assertTrue(r.mensaje, r.mensaje.contains("podría ser la versión NUEVA"));
        // y no se recomienda reintentar sin verificar
        assertTrue(r.mensaje, r.mensaje.contains("No repitas el alta sin comprobar"));
        assertEquals(2, tag.cuenta("POST http://tag.local/config/install"));  // y desarme
    }

    @Test
    public void timeoutEnArmadoAdvierteVentanaAbierta() {
        FakeTag tag = new FakeTag();
        tag.timeoutEnPeticion = 2;  // el POST de armado no responde
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.ERROR_RED, r.estado);
        // la ventana PODRÍA haber quedado abierta hasta caducar: se dice
        assertTrue(r.mensaje, r.mensaje.contains("PODRÍA haber quedado abierta"));
        assertTrue(r.mensaje, r.mensaje.contains("caducará"));
        assertFalse(r.mensaje, r.mensaje.contains("repite el alta y listo"));
        assertEquals(0, tag.cuenta("/config/anchors"));  // nunca se escribió
        // y se intentó el desarme por si la ventana quedó abierta
        assertTrue(tag.cuenta("POST http://tag.local/config/install") >= 2
                || tag.cuenta("/config/install/challenge") >= 2);
    }

    @Test
    public void sinArmadoNoSeEscribe() {
        // La firma de armar no valida (clave distinta de la del tag): 403.
        FakeTag tag = new FakeTag();
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local",
                "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
                PERFIL, IDS, POS, 8);
        assertEquals(TagClient.EstadoSubida.NO_ARMADO, r.estado);
        assertEquals(0, tag.cuenta("/config/anchors"));  // nunca escribe sin armar
        assertNull(r.versionVigente);
    }

    @Test
    public void credencialesFueraDeLosMensajes() {
        FakeTag tag = new FakeTag();
        tag.activacionNoConfirmada = true;
        TagClient.Resultado r = TagClient.subirConfiguracion(
                tag, "http://tag.local", CLAVE, PERFIL, IDS, POS, 8);
        assertFalse(r.mensaje.contains(CLAVE));
        for (String p : tag.peticiones) {
            // las peticiones registradas nunca llevan firma en el log del flujo
            assertFalse(p.contains("hmac="));
        }
    }
}
