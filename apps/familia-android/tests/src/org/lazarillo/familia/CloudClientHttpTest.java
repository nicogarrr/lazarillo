package org.lazarillo.familia;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Transporte HTTP fake en proceso (CloudClient.transport): demuestra a qué
 * endpoint llama la app y que un fallo del servidor se queda en una Response
 * con status/error, sin excepción y sin socket. Antes era un HttpServer en
 * loopback, bloqueado por el sentinel de la VM del banco local (5 rojos
 * ajenos al código); el fake captura método/ruta/cabeceras/cuerpo igual.
 * No prueba red real ni TLS, ni toca EMTUSA, Storage ni ninguna nube real
 * (hacen falta credenciales).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CloudClientHttpTest {
    private String base;
    private volatile int status;
    private volatile String responseBody;
    private final AtomicReference<String> method = new AtomicReference<>();
    private final AtomicReference<String> path = new AtomicReference<>();
    private final AtomicReference<String> authorization = new AtomicReference<>();
    private final AtomicReference<String> apiKey = new AtomicReference<>();
    private final AtomicReference<String> contentType = new AtomicReference<>();
    private final AtomicReference<byte[]> requestBody = new AtomicReference<>();
    private CloudClient.BearerProvider previousBearer;
    private CloudClient.Transport previousTransport;

    /** Conexión fake: captura la petición y devuelve status/cuerpo fijados. */
    private final class FakeConnection extends HttpURLConnection {
        private final ByteArrayOutputStream sent = new ByteArrayOutputStream();

        FakeConnection(URL url) {
            super(url);
        }

        @Override public void connect() {}
        @Override public void disconnect() {}
        @Override public boolean usingProxy() { return false; }

        @Override
        public OutputStream getOutputStream() {
            return sent;
        }

        @Override
        public int getResponseCode() {
            CloudClientHttpTest.this.method.set(getRequestMethod());
            path.set(getURL().getPath());
            authorization.set(getRequestProperty("Authorization"));
            apiKey.set(getRequestProperty("apikey"));
            contentType.set(getRequestProperty("Content-Type"));
            requestBody.set(sent.toByteArray());
            return status;
        }

        @Override
        public InputStream getInputStream() throws IOException {
            return new ByteArrayInputStream(responseBody.getBytes(StandardCharsets.UTF_8));
        }

        @Override
        public InputStream getErrorStream() {
            return new ByteArrayInputStream(responseBody.getBytes(StandardCharsets.UTF_8));
        }
    }

    @Before
    public void start() {
        status = 200;
        responseBody = "{}";
        method.set(null);
        path.set(null);
        authorization.set(null);
        apiKey.set(null);
        contentType.set(null);
        requestBody.set(null);
        base = "http://fake.invalid";
        previousTransport = CloudClient.transport;
        CloudClient.transport = FakeConnection::new;
        previousBearer = CloudClient.bearerProvider;
        CloudClient.bearerProvider = () -> "test-bearer";
    }

    @After
    public void stop() {
        CloudClient.bearerProvider = previousBearer;
        CloudClient.transport = previousTransport;
    }

    @Test
    public void fotoSubeAlBucketConBearerYBytes() {
        byte[] jpeg = {1, 2, 3, 4};
        String ruta = PhotoUploadCore.rutaObjeto("carmen", "c-1", 1000);
        CloudClient.Response r = CloudClient.uploadBinary(base, "anon-key",
                PhotoUploadCore.pathSubida(ruta), jpeg, "image/jpeg");
        assertTrue(r.ok());
        assertEquals("POST", method.get());
        assertEquals("/storage/v1/object/contact-photos/carmen/c-1-1000.jpg", path.get());
        assertEquals("Bearer test-bearer", authorization.get());
        assertEquals("anon-key", apiKey.get());
        assertEquals("image/jpeg", contentType.get());
        assertArrayEquals(jpeg, requestBody.get());
    }

    @Test
    public void fotoConFalloDevuelveRespuestaNoOkSinExcepcion() {
        status = 500;
        responseBody = "{\"message\":\"storage caído\"}";
        CloudClient.Response r = CloudClient.uploadBinary(base, "anon-key",
                PhotoUploadCore.pathSubida(PhotoUploadCore.rutaObjeto("carmen", "c-1", 1)),
                new byte[]{9}, "image/jpeg");
        assertFalse(r.ok());
        assertEquals(500, r.status);
        assertNull(r.error);
        assertTrue(r.body.contains("storage caído"));
    }

    @Test
    public void busLlamaAFunctionsYUnFalloDaListaVacia() throws Exception {
        responseBody = "{\"paradas\":[{\"idparada\":76,\"descripcion\":\"L HUMEDAL\"}],"
                + "\"simulado\":true}";
        CloudClient.Response ok = CloudClient.request(base, "anon-key", "POST",
                "functions/v1/emtusa-bus", BusStopsCore.searchBody("hum"), null);
        assertTrue(ok.ok());
        assertEquals("POST", method.get());
        assertEquals("/functions/v1/emtusa-bus", path.get());
        assertEquals("Bearer test-bearer", authorization.get());
        assertEquals(76, BusStopsCore.parseSearch(ok.body).get(0).idparada);
        assertTrue(BusStopsCore.searchIsSimulated(ok.body));

        status = 500;
        responseBody = "no disponible";
        CloudClient.Response fail = CloudClient.request(base, "anon-key", "POST",
                "functions/v1/emtusa-bus", BusStopsCore.searchBody("hum"), null);
        assertFalse(fail.ok());
        assertEquals(500, fail.status);
        assertTrue(BusStopsCore.parseSearch(fail.body).isEmpty());
    }

    @Test
    public void familyJoinLlamaAFunctionsConElCodigoYBearer() throws Exception {
        responseBody = "{\"family_id\":\"f1\"}";
        CloudClient.Response r = CloudClient.request(base, "anon-key", "POST",
                "functions/v1/family-join", FamilyLinkCore.joinBody("a1b2c3d4"), null);
        assertTrue(r.ok());
        assertEquals("/functions/v1/family-join", path.get());
        assertEquals("Bearer test-bearer", authorization.get());
        JSONObject sent = new JSONObject(new String(requestBody.get(), StandardCharsets.UTF_8));
        assertEquals("a1b2c3d4", sent.getString("invite_code"));
        assertFalse(sent.has("p_invite_code"));

        status = 429;
        responseBody = "{\"error\":\"rate limit exceeded\"}";
        CloudClient.Response limited = CloudClient.request(base, "anon-key", "POST",
                "functions/v1/family-join", FamilyLinkCore.joinBody("a1b2c3d4"), null);
        assertFalse(limited.ok());
        assertTrue(FamilyLinkCore.describeError(limited.status, limited.body)
                .contains("demasiados intentos"));
    }

    @Test
    public void acuseLlamaALaRpcConIdYResolve() throws Exception {
        responseBody = "null";
        CloudClient.Response r = CloudClient.request(base, "anon-key", "POST",
                "rpc/lazarillo_ack_alert", AlertsCore.ackBody(42, true), null);
        assertTrue(r.ok());
        assertEquals("/rest/v1/rpc/lazarillo_ack_alert", path.get());
        assertTrue(requestBody.get().length > 0);
        JSONObject sent = new JSONObject(new String(requestBody.get(), StandardCharsets.UTF_8));
        assertEquals(42, sent.getLong("p_message_id"));
        assertTrue(sent.getBoolean("p_resolve"));
    }
}
