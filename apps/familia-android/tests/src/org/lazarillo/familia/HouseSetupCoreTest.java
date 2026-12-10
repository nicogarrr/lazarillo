package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotEquals;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * HouseSetupCore: registro >=4 no coplanar, firma HMAC de la escritura,
 * cuerpo del POST en el orden del perfil, paseo de enseñanza y
 * clasificación honesta ("ubicación no confirmada").
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class HouseSetupCoreTest {

    private static List<HouseSetupCore.Registro> regs(float[][] v) {
        List<HouseSetupCore.Registro> out = new ArrayList<>();
        for (int i = 0; i < v.length; i++)
            out.add(new HouseSetupCore.Registro(i + 1, v[i][0], v[i][1], v[i][2]));
        return out;
    }

    // ---- Registro ARCore ----

    @Test
    public void tresPuntosNuncaBastan() {
        // 3 puntos son siempre coplanares: no fijan la quiralidad (auditoría).
        List<HouseSetupCore.Registro> r = regs(new float[][]{
                {0, 0, 1.8f}, {4, 0, 1.8f}, {0, 3, 2.4f}});
        assertFalse(HouseSetupCore.registroSuficiente(r));
        assertTrue(HouseSetupCore.registroPrompt(r).contains("una etiqueta más en otra altura"));
    }

    @Test
    public void cuatroCoplanaresRechazados() {
        // 4 puntos en el mismo plano horizontal: volumen ~0, z-span 0.
        List<HouseSetupCore.Registro> r = regs(new float[][]{
                {0, 0, 1.8f}, {4, 0, 1.8f}, {4, 3, 1.8f}, {0, 3, 1.8f}});
        assertFalse(HouseSetupCore.registroSuficiente(r));
        assertEquals("Las etiquetas están todas a la misma altura: registra una más en otra altura",
                HouseSetupCore.registroPrompt(r));
    }

    @Test
    public void cuatroNoCoplanaresAceptados() {
        List<HouseSetupCore.Registro> r = regs(new float[][]{
                {0, 0, 1.8f}, {4, 0, 1.8f}, {4, 3, 1.8f}, {0, 3, 0.4f}});
        assertTrue(HouseSetupCore.registroSuficiente(r));
        assertTrue(HouseSetupCore.registroPrompt(r).startsWith("Marco listo"));
    }

    @Test
    public void progresoDeLaUx() {
        assertTrue(HouseSetupCore.registroPrompt(regs(new float[][]{{0, 0, 1}}))
                .contains("3 etiquetas más"));
        assertTrue(HouseSetupCore.registroPrompt(regs(new float[][]{{0, 0, 1}, {1, 0, 1}}))
                .contains("2 etiquetas más"));
        assertTrue(HouseSetupCore.registroPrompt(regs(new float[][]{{0, 0, 1}, {1, 0, 1}, {0, 1, 1}}))
                .contains("una etiqueta más en otra altura"));
    }

    @Test
    public void idRepetidoDetectado() {
        List<HouseSetupCore.Registro> r = regs(new float[][]{{0, 0, 1}});
        assertTrue(HouseSetupCore.idRepetido(r, 1));
        assertFalse(HouseSetupCore.idRepetido(r, 2));
    }

    // ---- Firma HMAC (contrato del tag) ----

    @Test
    public void hmacCumpleRfc4231caso1() {
        byte[] key = new byte[20];
        Arrays.fill(key, (byte) 0x0b);
        assertEquals("b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
                HouseSetupCore.hmacSha256Hex(key, "Hi There".getBytes()));
    }

    @Test
    public void firmaCubreElCuerpoExacto() {
        String clave = "0011223344556677889900aabbccddee0011223344556677889900aabbccddee";
        String f1 = HouseSetupCore.firmaEscritura(clave, "anchors", "aa11", "{\"version\":9}");
        String f2 = HouseSetupCore.firmaEscritura(clave, "anchors", "aa11", "{\"version\":8}");
        assertEquals(64, f1.length());
        assertNotEquals(f1, f2);  // cuerpo manipulado -> firma distinta
        String f3 = HouseSetupCore.firmaEscritura(clave, "anchors", "bb22", "{\"version\":9}");
        assertNotEquals(f1, f3);  // otro nonce -> firma distinta
        String f4 = HouseSetupCore.firmaEscritura(clave, "install", "aa11", null);
        assertNotEquals(f1, f4);  // otro propósito -> firma distinta
    }

    @Test
    public void installArmBody() throws Exception {
        JSONObject o = new JSONObject(HouseSetupCore.installArmBody("aa11", "ff00"));
        assertTrue(o.getBoolean("enable"));
        assertEquals("aa11", o.getString("nonce"));
        assertEquals("ff00", o.getString("hmac"));
    }

    // ---- POST /config/anchors en el orden del perfil ----

    @Test
    public void postBodyRespetaElOrdenDelPerfil() throws Exception {
        int[] perfil = {1, 2, 3, 4, 5, 6};
        int[] ids = {3, 1, 2, 6, 4, 5};  // desordenados de propósito
        float[][] pos = {
                {3, 0, 1}, {1, 0, 1}, {2, 0, 1}, {6, 0, 1}, {4, 0, 1}, {5, 0, 1}};
        JSONObject body = new JSONObject(
                HouseSetupCore.configPostBody(perfil, ids, pos, 9, "test"));
        assertEquals(9, body.getInt("version"));
        assertEquals("test", body.getString("source"));
        JSONArray a = body.getJSONArray("anchors");
        assertEquals(6, a.length());
        for (int i = 0; i < 6; i++) {
            // la terna i corresponde a la ancla perfil[i] = i+1
            assertEquals((double) (i + 1), a.getJSONArray(i).getDouble(0), 1e-9);
        }
    }

    @Test(expected = IllegalArgumentException.class)
    public void postBodyRechazaPerfilIncompleto() {
        int[] perfil = {1, 2, 3, 4, 5, 6};
        int[] ids = {1, 2, 3, 4, 6, 7};  // falta la 5: caso de auditoría
        float[][] pos = new float[6][3];
        HouseSetupCore.configPostBody(perfil, ids, pos, 1, "t");
    }

    @Test(expected = IllegalArgumentException.class)
    public void postBodyRechazaNoFinitos() {
        int[] perfil = {1, 2};
        int[] ids = {1, 2};
        float[][] pos = {{0, 0, Float.NaN}, {1, 1, 1}};
        HouseSetupCore.configPostBody(perfil, ids, pos, 1, "t");
    }

    // ---- Paseo de enseñanza ----

    private static List<float[]> paseoCuadrado(int n, float lado) {
        List<float[]> pts = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            double t = 2 * Math.PI * i / n;
            pts.add(new float[]{(float) (lado / 2 + lado / 2 * Math.cos(t)),
                    (float) (lado / 2 + lado / 2 * Math.sin(t))});
        }
        return pts;
    }

    @Test
    public void paseoNecesitaMuestrasYSuperficie() {
        assertFalse(HouseSetupCore.paseoSuficiente(paseoCuadrado(29, 4.0f)));
        assertTrue(HouseSetupCore.paseoMotivo(paseoCuadrado(29, 4.0f)).contains("29/30"));
        assertTrue(HouseSetupCore.paseoSuficiente(paseoCuadrado(30, 4.0f)));
        assertFalse(HouseSetupCore.paseoSuficiente(paseoCuadrado(40, 0.5f)));
        assertTrue(HouseSetupCore.paseoMotivo(paseoCuadrado(40, 0.5f)).contains("no comprobada"));
        assertEquals("", HouseSetupCore.paseoMotivo(paseoCuadrado(30, 4.0f)));
    }

    @Test
    public void envolventeYArea() {
        List<float[]> cuadrado = new ArrayList<>();
        cuadrado.add(new float[]{0, 0});
        cuadrado.add(new float[]{2, 0});
        cuadrado.add(new float[]{2, 2});
        cuadrado.add(new float[]{0, 2});
        cuadrado.add(new float[]{1, 1});  // interior: no aporta a la envolvente
        List<float[]> hull = HouseSetupCore.convexHull(cuadrado);
        assertEquals(4, hull.size());
        assertEquals(4.0f, HouseSetupCore.polygonArea(hull), 1e-5f);
    }

    // ---- Clasificación honesta ----

    private static HouseSetupCore.Habitacion hab(String nombre, float[][] hull) {
        return new HouseSetupCore.Habitacion(nombre, new ArrayList<>(Arrays.asList(hull)));
    }

    @Test
    public void clasificaSinInventar() {
        List<HouseSetupCore.Habitacion> hs = new ArrayList<>();
        hs.add(hab("salón", new float[][]{{0, 0}, {4, 0}, {4, 4}, {0, 4}}));
        hs.add(hab("cocina", new float[][]{{4, 0}, {8, 0}, {8, 4}, {4, 4}}));
        assertEquals("salón", HouseSetupCore.clasificar(hs, 1, 1));
        assertEquals("cocina", HouseSetupCore.clasificar(hs, 6, 2));
        assertEquals(HouseSetupCore.NO_CONFIRMADA, HouseSetupCore.clasificar(hs, 20, 20));
    }

    @Test
    public void solapeEsNoConfirmada() {
        // Dos paseos solapados: un punto en ambas habitaciones NO se adivina.
        List<HouseSetupCore.Habitacion> hs = new ArrayList<>();
        hs.add(hab("a", new float[][]{{0, 0}, {5, 0}, {5, 4}, {0, 4}}));
        hs.add(hab("b", new float[][]{{3, 0}, {8, 0}, {8, 4}, {3, 4}}));
        assertEquals(HouseSetupCore.NO_CONFIRMADA, HouseSetupCore.clasificar(hs, 4, 2));
        assertEquals("a", HouseSetupCore.clasificar(hs, 1, 2));
    }
}
