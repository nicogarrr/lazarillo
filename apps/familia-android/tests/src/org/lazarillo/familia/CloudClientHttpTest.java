package org.lazarillo.familia;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import com.sun.net.httpserver.HttpServer;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;

/**
 * HTTP falso local: demuestra a qué endpoint llama la app y que un fallo del
 * servidor se queda en una Response con status/error, sin excepción. No toca
 * EMTUSA, Storage ni ninguna nube real (hacen falta credenciales).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CloudClientHttpTest {
    private HttpServer server;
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

    @Before
    public void start() throws Exception {
        status = 200;
        responseBody = "{}";
        method.set(null);
        path.set(null);
        authorization.set(null);
        apiKey.set(null);
        contentType.set(null);
        requestBody.set(null);
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            method.set(exchange.getRequestMethod());
            path.set(exchange.getRequestURI().getPath());
            authorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            apiKey.set(exchange.getRequestHeaders().getFirst("apikey"));
            contentType.set(exchange.getRequestHeaders().getFirst("Content-Type"));
            requestBody.set(exchange.getRequestBody().readAllBytes());
            byte[] out = responseBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, out.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(out);
            }
        });
        server.start();
        base = "http://127.0.0.1:" + server.getAddress().getPort();
        previousBearer = CloudClient.bearerProvider;
        CloudClient.bearerProvider = () -> "test-bearer";
    }

    @After
    public void stop() {
        CloudClient.bearerProvider = previousBearer;
        if (server != null) server.stop(0);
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
