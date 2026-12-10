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

    @Test
    public void installDisarmBody() throws Exception {
        JSONObject o = new JSONObject(HouseSetupCore.installDisarmBody("aa11", "ff00"));
        assertFalse(o.getBoolean("enable"));
        assertEquals("aa11", o.getString("nonce"));
        assertEquals("ff00", o.getString("hmac"));
    }

    @Test
    public void firmaCubreLaAccionConcreta() {
        // Contrato final del tag (v6): armar y desarmar firman propositos
        // distintos; una firma de armar NO vale para desarmar.
        String clave = "0011223344556677889900aabbccddee0011223344556677889900aabbccddee";
        String arm = HouseSetupCore.firmaInstallArm(clave, "aa11");
        String dis = HouseSetupCore.firmaInstallDisarm(clave, "aa11");
        assertEquals(64, arm.length());
        assertEquals(64, dis.length());
        assertNotEquals(arm, dis);
        // y coinciden con la forma canonica "<accion>:nonce:" del firmware
        assertEquals(arm, HouseSetupCore.firmaEscritura(clave, "install_arm", "aa11", null));
        assertEquals(dis, HouseSetupCore.firmaEscritura(clave, "install_disarm", "aa11", null));
    }

    // ---- Resultado de la escritura: solo el fallo de staging es seguro ----

    @Test
    public void clasificaLaRespuestaDelTag() {
        // Solo el acuse EXACTO 202 cuenta: aceptada y ENCOLADA (no aplicada).
        assertEquals(HouseSetupCore.ResultadoEscritura.ENCOLADA,
                HouseSetupCore.clasificarRespuestaEscritura(202, ""));
        // Otro 2xx NO es éxito (auditoría v5): no confirma nada.
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(200, "{}"));
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(204, ""));
        assertEquals(HouseSetupCore.ResultadoEscritura.RECHAZADA,
                HouseSetupCore.clasificarRespuestaEscritura(403,
                        "{\"error\":\"install authorization failed\"}"));
        assertEquals(HouseSetupCore.ResultadoEscritura.RECHAZADA,
                HouseSetupCore.clasificarRespuestaEscritura(400, "{\"error\":\"bad json\"}"));
        // Unico 500 que SI es cancelacion segura: el staging no escribio y
        // el indice no se toco.
        assertEquals(HouseSetupCore.ResultadoEscritura.PREVIA_CONSERVADA,
                HouseSetupCore.clasificarRespuestaEscritura(500,
                        "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}"));
        // El diagnostico por cuerpo SOLO vale en el 500 documentado (auditoría
        // v6): un 2xx u otro 5xx con el mismo cuerpo NO declara nada.
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(200,
                        "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}"));
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(502,
                        "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}"));
    }

    @Test
    public void activacionNoConfirmadaNoEsCancelacionSegura() {
        // El 500 de activacion/indice no confirmados significa "al reiniciar
        // puede arrancar la NUEVA version": nunca se presenta como seguro.
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(500,
                        "{\"error\":\"activation not confirmed; boot state unknown, runtime not updated\"}"));
        assertEquals(HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO,
                HouseSetupCore.clasificarRespuestaEscritura(500,
                        "{\"error\":\"nvs index flip unconfirmed; boot config unknown, runtime not updated\"}"));
        String m = HouseSetupCore.mensajeResultadoEscritura(
                HouseSetupCore.ResultadoEscritura.ESTADO_DESCONOCIDO);
        assertTrue(m.contains("NUEVA"));
        assertFalse(m.contains("sigue intacta"));  // no promete la anterior
        assertTrue(HouseSetupCore.mensajeResultadoEscritura(
                HouseSetupCore.ResultadoEscritura.ENCOLADA).contains("encolada"));
        assertTrue(HouseSetupCore.mensajeResultadoEscritura(
                HouseSetupCore.ResultadoEscritura.PREVIA_CONSERVADA).contains("sigue intacta"));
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

    /** Paseo en serpentina que SI pisa el interior (filas cada 0,5 m). */
    private static List<float[]> paseoSerpentina(float lado) {
        List<float[]> pts = new ArrayList<>();
        int n = (int) (lado / 0.5f);
        for (int iy = 0; iy < n; iy++) {
            for (int k = 0; k < n; k++) {
                int ix = (iy % 2 == 0) ? k : (n - 1 - k);
                pts.add(new float[]{0.25f + 0.5f * ix, 0.25f + 0.5f * iy});
            }
        }
        return pts;
    }

    /** Paseo solo por el perimetro: rellena el contorno sin pisar el centro. */
    private static List<float[]> paseoPerimetral(float lado, int porLado) {
        List<float[]> pts = new ArrayList<>();
        for (int i = 0; i < porLado; i++) {
            float t = lado * i / (porLado - 1);
            pts.add(new float[]{t, 0});
            pts.add(new float[]{t, lado});
            pts.add(new float[]{0, t});
            pts.add(new float[]{lado, t});
        }
        return pts;
    }

    @Test
    public void paseoNecesitaMuestrasYSuperficie() {
        List<float[]> pocas = paseoSerpentina(4.0f).subList(0, 29);
        assertFalse(HouseSetupCore.paseoSuficiente(pocas));
        assertTrue(HouseSetupCore.paseoMotivo(pocas).contains("29/30"));
        assertTrue(HouseSetupCore.paseoSuficiente(paseoSerpentina(4.0f)));
        assertEquals("", HouseSetupCore.paseoMotivo(paseoSerpentina(4.0f)));
        // >=30 muestras pero en una superficie minuscula (< 1 m2)
        List<float[]> peque = new ArrayList<>();
        for (int i = 0; i < 40; i++) {
            double t = 2 * Math.PI * i / 40;
            peque.add(new float[]{(float) (0.25 + 0.24 * Math.cos(t)),
                    (float) (0.25 + 0.24 * Math.sin(t))});
        }
        assertFalse(HouseSetupCore.paseoSuficiente(peque));
        assertTrue(HouseSetupCore.paseoMotivo(peque).contains("muy poca superficie"));
    }

    @Test
    public void paseoPerimetralNoBasta() {
        // Auditoria: 60 muestras por el contorno de 4x4 m dan envolvente
        // >=1 m2 pero el interior queda virgen -> zona NO comprobada.
        List<float[]> per = paseoPerimetral(4.0f, 15);
        assertTrue(HouseSetupCore.polygonArea(HouseSetupCore.convexHull(per)) >= 1.0f);
        assertTrue(HouseSetupCore.coberturaInterior(per) < HouseSetupCore.MIN_COVERAGE_FRAC);
        assertFalse(HouseSetupCore.paseoSuficiente(per));
        assertTrue(HouseSetupCore.paseoMotivo(per).contains("interior sin pisar"));
    }

    @Test
    public void coberturaInteriorDeLaSerpentina() {
        assertTrue(HouseSetupCore.coberturaInterior(paseoSerpentina(4.0f))
                >= HouseSetupCore.MIN_COVERAGE_FRAC);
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
