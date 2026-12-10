package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Contraseña del login sin precargar (auditoría H6/P1): si el campo se deja vacío se
 * conserva la guardada, salvo que cambien el email o la dirección de la nube.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CredentialsHelperTest {

    @Test
    public void conservaLaGuardadaSiNoCambiaNada() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "", "secreta", "  Ana@Ejemplo.com ", "ana@ejemplo.com",
                "https://casa.supabase.co/", "https://casa.supabase.co");
        assertTrue(d.ok);
        assertFalse(d.needsNew);
        assertEquals("secreta", d.password);
    }

    @Test
    public void exigeNuevaSiCambiaElEmail() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "", "secreta", "otra@ejemplo.com", "ana@ejemplo.com",
                "https://casa.supabase.co", "https://casa.supabase.co");
        assertFalse(d.ok);
        assertTrue(d.needsNew);
        assertEquals("", d.password);
    }

    @Test
    public void exigeNuevaSiCambiaLaDireccion() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "", "secreta", "ana@ejemplo.com", "ana@ejemplo.com",
                "otra.supabase.co", "https://casa.supabase.co");
        assertFalse(d.ok);
        assertTrue(d.needsNew);
    }

    @Test
    public void usaLaEscritaSiLaHay() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "  nueva  ", "vieja", "otra@ejemplo.com", "ana@ejemplo.com",
                "https://otra.supabase.co", "https://casa.supabase.co");
        assertTrue(d.ok);
        assertEquals("nueva", d.password);
    }

    @Test
    public void sinEmailEsModoLegadoAunqueCambieLaDireccion() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "", "vieja", "", "", "otra.supabase.co", "https://casa.supabase.co");
        assertTrue(d.ok);
        assertEquals("", d.password);
    }

    @Test
    public void sinGuardadaNiEscritaPideNueva() {
        CredentialsHelper.PasswordDecision d = CredentialsHelper.resolvePassword(
                "   ", "", "ana@ejemplo.com", "ana@ejemplo.com",
                "https://casa.supabase.co", "https://casa.supabase.co");
        assertFalse(d.ok);
        assertTrue(d.needsNew);
    }

    @Test
    public void normalizaLaDireccionComoElStore() {
        assertEquals("https://casa.supabase.co",
                CredentialsHelper.normalizeUrl("  casa.supabase.co  "));
        assertEquals("https://casa.supabase.co",
                CredentialsHelper.normalizeUrl("https://casa.supabase.co/rest/v1/"));
        assertEquals("", CredentialsHelper.normalizeUrl(null));
    }
}
