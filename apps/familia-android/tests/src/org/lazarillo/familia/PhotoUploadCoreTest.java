package org.lazarillo.familia;

import static org.junit.Assert.*;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.List;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class PhotoUploadCoreTest {
    @Test
    public void rutaNuevaPorCadaCambioYCarpetaDelMayor() {
        String a = PhotoUploadCore.rutaObjeto("carmen", "c-1", 1000);
        assertEquals("carmen/c-1-1000.jpg", a);
        assertNotEquals(a, PhotoUploadCore.rutaObjeto("carmen", "c-1", 1001));
        assertEquals("storage/v1/object/contact-photos/carmen/c-1-1000.jpg", PhotoUploadCore.pathSubida(a));
    }

    @Test
    public void rutaSaneaYRechazaCarpetasInseguras() {
        assertEquals("carmen/a_b_c-5.jpg", PhotoUploadCore.rutaObjeto("carmen", "a/b.c", 5));
        assertNull(PhotoUploadCore.rutaObjeto("a/b", "c", 5));
        assertNull(PhotoUploadCore.rutaObjeto("..", "c", 5));
        assertNull(PhotoUploadCore.rutaObjeto("", "c", 5));
        assertNull(PhotoUploadCore.rutaObjeto(null, "c", 5));
        assertNull(PhotoUploadCore.rutaObjeto("carmen", "", 5));
        String larga = PhotoUploadCore.rutaObjeto("carmen", "x".repeat(200), 5);
        assertTrue(larga.length() <= "carmen/".length() + 60 + 1 + 13 + 4);
        // el nombre cabe en el patrón del kiosk (<=80 caracteres)
        assertTrue(larga.substring("carmen/".length()).length() <= 80);
    }

    @Test
    public void ajustaAlPrimerEscalonQueCabe() {
        final List<String> intentos = new ArrayList<>();
        byte[] r = PhotoUploadCore.ajustar((side, q) -> {
            intentos.add(side + "/" + q);
            return new byte[side == 560 ? 100_000 : PhotoUploadCore.MAX_BYTES + 1];
        });
        assertEquals(100_000, r.length);
        assertEquals(List.of("720/85", "720/70", "560/70"), intentos);
    }

    @Test
    public void sinEscalonQueCabaDevuelveNull() {
        assertNull(PhotoUploadCore.ajustar((s, q) -> new byte[PhotoUploadCore.MAX_BYTES + 1]));
        assertNull(PhotoUploadCore.ajustar((s, q) -> null));
        assertNull(PhotoUploadCore.ajustar((s, q) -> new byte[0]));
        assertNotNull(PhotoUploadCore.ajustar((s, q) -> new byte[PhotoUploadCore.MAX_BYTES]));
    }

    @Test
    public void topeFijadoIgualAlDelBucket() {
        assertEquals(524288, PhotoUploadCore.MAX_BYTES); // migración 013 y PhotoCore del kiosk
    }

    @Test
    public void photoUrlSoloViajaSiHayRuta() throws Exception {
        Models.Contact c = new Models.Contact();
        c.elderId = "carmen";
        assertFalse(c.payload().has("photo_url")); // sin clave: el upsert no borra la de la nube
        c.photoUrl = "carmen/x-1.jpg";
        assertEquals("carmen/x-1.jpg", c.payload().getString("photo_url"));
        Models.Contact d = Models.Contact.fromJson(c.toJson());
        assertEquals("carmen/x-1.jpg", d.photoUrl);
        assertEquals("carmen/x-1.jpg", c.copy().photoUrl);
        JSONObject nulo = c.toJson(); nulo.put("photo_url", JSONObject.NULL);
        assertEquals("", Models.Contact.fromJson(nulo).photoUrl);
    }
}
