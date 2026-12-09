package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Enlace familia ⇄ LazarilloOS (migración 008): validaciones de códigos e ids,
 * sugerencia de id a partir del nombre, parseo del estado de enlace y mensajes
 * de error en español. Lógica pura, sin red ni Android.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class FamilyLinkCoreTest {

    // ---- Códigos de invitación -------------------------------------------------------------

    @Test
    public void inviteCode_validacion() {
        assertTrue(FamilyLinkCore.validInviteCode("a1b2c3d4"));
        assertTrue(FamilyLinkCore.validInviteCode("  A1B2C3D4  "));   // mayúsculas y espacios valen
        assertTrue(FamilyLinkCore.validInviteCode("abcd"));
        assertFalse(FamilyLinkCore.validInviteCode(null));
        assertFalse(FamilyLinkCore.validInviteCode(""));
        assertFalse(FamilyLinkCore.validInviteCode("ab1"));            // demasiado corto
        assertFalse(FamilyLinkCore.validInviteCode("con espacios"));
        assertFalse(FamilyLinkCore.validInviteCode("codigo_con_barra_baja"));
        assertFalse(FamilyLinkCore.validInviteCode("a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4x")); // 33
    }

    // ---- Alta de elder: nombre e id generado por el servidor --------------------------------

    @Test
    public void elderName_validacion() {
        assertTrue(FamilyLinkCore.validElderName("Carmen"));
        assertTrue(FamilyLinkCore.validElderName("  María José  "));
        assertTrue(FamilyLinkCore.validElderName("Ab"));
        assertFalse(FamilyLinkCore.validElderName(null));
        assertFalse(FamilyLinkCore.validElderName(""));
        assertFalse(FamilyLinkCore.validElderName(" "));
        assertFalse(FamilyLinkCore.validElderName("X"));
    }

    @Test
    public void age_esOpcionalYSeValidaAntesDeEnviar() {
        assertTrue(FamilyLinkCore.validAge(""));
        assertTrue(FamilyLinkCore.validAge("  "));
        assertTrue(FamilyLinkCore.validAge(null));
        assertTrue(FamilyLinkCore.validAge("0"));
        assertTrue(FamilyLinkCore.validAge("87"));
        assertTrue(FamilyLinkCore.validAge("130"));
        assertFalse(FamilyLinkCore.validAge("131"));
        assertFalse(FamilyLinkCore.validAge("-1"));
        assertFalse(FamilyLinkCore.validAge("ochenta"));
        assertFalse(FamilyLinkCore.validAge("8 años"));
        assertFalse(FamilyLinkCore.validAge("999999999999"));
    }

    @Test
    public void parseElderId_escalarJsonDeLaRpc() {
        // PostgREST sirve el text de la RPC como escalar JSON entre comillas.
        assertEquals("carmen-a1b2c3", FamilyLinkCore.parseElderId("\"carmen-a1b2c3\""));
        assertEquals("maria-jose-nono-00ff11", FamilyLinkCore.parseElderId("\"maria-jose-nono-00ff11\""));
        assertEquals("lazarillo-abcdef", FamilyLinkCore.parseElderId("  \"lazarillo-abcdef\"  "));
        // Por si algún proxy lo devolviera sin comillas.
        assertEquals("carmen-a1b2c3", FamilyLinkCore.parseElderId("carmen-a1b2c3"));
        assertEquals("", FamilyLinkCore.parseElderId(null));
        assertEquals("", FamilyLinkCore.parseElderId(""));
        assertEquals("", FamilyLinkCore.parseElderId("null"));
        assertEquals("", FamilyLinkCore.parseElderId("{\"message\":\"error\"}"));
        assertEquals("", FamilyLinkCore.parseElderId("\"sin-sufijo\""));
        assertEquals("", FamilyLinkCore.parseElderId("\"CON MAYUS-A1B2C3\""));
    }

    // ---- Estado de enlace -------------------------------------------------------------------

    @Test
    public void parseState_nullYVacios() {
        assertNull(FamilyLinkCore.parseState(null));
        assertNull(FamilyLinkCore.parseState(""));
        assertNull(FamilyLinkCore.parseState("null"));
        assertNull(FamilyLinkCore.parseState("  null  "));
        assertNull(FamilyLinkCore.parseState("esto no es json"));
    }

    @Test
    public void parseState_estadoCompleto() {
        String body = "{\"family_id\":\"f1\",\"family_name\":\"Familia de ejemplo\","
                + "\"invite_code\":\"a1b2c3d4\",\"role\":\"admin\",\"members\":3,"
                + "\"elders\":[{\"id\":\"carmen\",\"name\":\"Carmen\",\"age\":78},"
                + "{\"id\":\"paco\",\"name\":\"Paco\",\"age\":null}]}";
        FamilyLinkCore.State st = FamilyLinkCore.parseState(body);
        assertEquals("f1", st.familyId);
        assertEquals("Familia de ejemplo", st.familyName);
        assertEquals("a1b2c3d4", st.inviteCode);
        assertTrue(st.isAdmin());
        assertEquals(3, st.members);
        assertEquals(2, st.elders.size());
        assertEquals("carmen", st.elders.get(0).id);
        assertEquals(78, st.elders.get(0).age);
        assertEquals(-1, st.elders.get(1).age);   // sin edad → -1
    }

    @Test
    public void parseState_camposDeMovil() {
        // Migración 010: device_linked para todos; device_code solo al admin (null si no hay).
        String body = "{\"family_id\":\"f1\",\"family_name\":\"F\",\"invite_code\":\"x\","
                + "\"role\":\"admin\",\"members\":2,"
                + "\"elders\":[{\"id\":\"carmen\",\"name\":\"Carmen\",\"age\":null,"
                + "\"device_linked\":true,\"device_code\":null},"
                + "{\"id\":\"paco\",\"name\":\"Paco\",\"device_linked\":false,"
                + "\"device_code\":\"a1b2c3d4e5f6\"}]}";
        FamilyLinkCore.State st = FamilyLinkCore.parseState(body);
        assertTrue(st.elders.get(0).deviceLinked);
        assertEquals("", st.elders.get(0).deviceCode);      // null en JSON → ""
        assertFalse(st.elders.get(1).deviceLinked);
        assertEquals("a1b2c3d4e5f6", st.elders.get(1).deviceCode);
    }

    @Test
    public void parseState_sinCamposDeMovil_servidorAntiguo() {
        // Un servidor sin la migración 010 no manda estos campos: la app no se rompe.
        FamilyLinkCore.State st = FamilyLinkCore.parseState(
                "{\"family_id\":\"f\",\"family_name\":\"F\",\"invite_code\":\"x\","
                        + "\"role\":\"viewer\",\"members\":1,"
                        + "\"elders\":[{\"id\":\"a\",\"name\":\"A\",\"age\":80}]}");
        assertFalse(st.elders.get(0).deviceLinked);
        assertEquals("", st.elders.get(0).deviceCode);
    }

    @Test
    public void parseDeviceCode_escalarJsonDeLaRpc() {
        assertEquals("a1b2c3d4e5f6", FamilyLinkCore.parseDeviceCode("\"a1b2c3d4e5f6\""));
        assertEquals("a1b2c3d4e5f6", FamilyLinkCore.parseDeviceCode("a1b2c3d4e5f6"));
        assertEquals("a1b2c3d4e5f6", FamilyLinkCore.parseDeviceCode("\"A1B2C3D4E5F6\""));
        assertEquals("", FamilyLinkCore.parseDeviceCode(null));
        assertEquals("", FamilyLinkCore.parseDeviceCode(""));
        assertEquals("", FamilyLinkCore.parseDeviceCode("null"));
        assertEquals("", FamilyLinkCore.parseDeviceCode("\"corto\""));
        assertEquals("", FamilyLinkCore.parseDeviceCode("{\"message\":\"error\"}"));
    }

    @Test
    public void parseState_viewerSinElders() {
        FamilyLinkCore.State st = FamilyLinkCore.parseState(
                "{\"family_id\":\"f2\",\"family_name\":\"F\",\"invite_code\":\"x1x2x3x4\","
                        + "\"role\":\"viewer\",\"members\":2,\"elders\":[]}");
        assertFalse(st.isAdmin());
        assertEquals(0, st.elders.size());
    }

    // ---- Edge Function family-join ----------------------------------------------------------

    @Test
    public void joinBodyLlevaElCodigoDeLaFuncion() throws Exception {
        org.json.JSONObject o = new org.json.JSONObject(FamilyLinkCore.joinBody("  A1B2C3D4 "));
        assertEquals("A1B2C3D4", o.getString("invite_code"));
        assertFalse(o.has("p_invite_code"));
        assertEquals("", new org.json.JSONObject(FamilyLinkCore.joinBody(null)).getString("invite_code"));
    }

    // ---- Errores en español -----------------------------------------------------------------

    @Test
    public void describeError_mensajesDeLaRpc() {
        assertEquals("código de invitación no válido.",
                FamilyLinkCore.describeError(400, "{\"message\":\"código de invitación no válido\"}"));
        assertEquals("solo un admin de la familia puede dar de alta a un mayor.",
                FamilyLinkCore.describeError(400,
                        "{\"message\":\"solo un admin de la familia puede dar de alta a un mayor\"}"));
        assertEquals("solo un admin de su familia puede vincular el móvil de un mayor.",
                FamilyLinkCore.describeError(400,
                        "{\"message\":\"solo un admin de su familia puede vincular el móvil de un mayor\"}"));
        assertTrue(FamilyLinkCore.describeError(409,
                "{\"message\":\"duplicate key value violates unique constraint\"}").contains("ya está en uso"));
    }

    @Test
    public void describeError_genericos() {
        assertTrue(FamilyLinkCore.describeError(401, "").contains("sin permiso"));
        assertTrue(FamilyLinkCore.describeError(403, "{}").contains("sin permiso"));
        assertEquals("no se pudo completar (HTTP 500).", FamilyLinkCore.describeError(500, "html feo"));
        assertEquals("no se pudo completar.", FamilyLinkCore.describeError(0, null));
        assertEquals("ya existe una cuenta con ese email: entra con tu contraseña.",
                FamilyLinkCore.describeError(400, "{\"message\":\"User already registered\"}"));
    }

    @Test
    public void describeError_rateLimit() {
        assertTrue(FamilyLinkCore.describeError(429, "").contains("demasiados intentos"));
        assertTrue(FamilyLinkCore.describeError(400, "{\"error\":\"rate limit exceeded\"}")
                .contains("demasiados intentos"));
        assertTrue(FamilyLinkCore.describeError(400, "{\"message\":\"Too many attempts\"}")
                .contains("demasiados intentos"));
    }

    @Test
    public void describeError_mensajesDeBorrado() {
        assertEquals("no se pudo borrar la familia.",
                FamilyLinkCore.describeError(400, "{\"message\":\"no se pudo borrar la familia\"}"));
        assertEquals("auth requerida.",
                FamilyLinkCore.describeError(401, "{\"message\":\"auth requerida\"}"));
    }

    // ---- Signup ------------------------------------------------------------------------------

    @Test
    public void signupHasSession_segúnConfirmation() {
        assertTrue(FamilyLinkCore.signupHasSession("{\"access_token\":\"abc\",\"user\":{}}"));
        assertFalse(FamilyLinkCore.signupHasSession("{\"user\":{}}"));   // confirmación por email activa
        assertFalse(FamilyLinkCore.signupHasSession(null));
        assertFalse(FamilyLinkCore.signupHasSession("no json"));
    }
}
