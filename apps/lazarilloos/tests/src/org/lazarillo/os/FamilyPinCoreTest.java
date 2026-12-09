package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * A1 (9 dic): el PIN del panel técnico. 4-8 dígitos; un PIN vacío guardado
 * nunca abre (el panel solo pide PIN cuando hay uno puesto).
 */
public class FamilyPinCoreTest {

    @Test
    public void validacionDelPin() {
        assertTrue(FamilyPinCore.validPin("1234"));
        assertTrue(FamilyPinCore.validPin("12345678"));
        assertFalse(FamilyPinCore.validPin(null));
        assertFalse(FamilyPinCore.validPin(""));
        assertFalse(FamilyPinCore.validPin("123"));          // corto
        assertFalse(FamilyPinCore.validPin("123456789"));    // largo
        assertFalse(FamilyPinCore.validPin("12a4"));
        assertFalse(FamilyPinCore.validPin(" 1234 "));       // sin espacios
    }

    @Test
    public void longitudAlineadaConElAprovisionamiento() {
        // provision_phone.sh/connect_cloud.sh aceptan exactamente 4-8.
        assertTrue(FamilyPinCore.validPin("0000"));
        assertTrue(FamilyPinCore.validPin("99999999"));
        assertFalse(FamilyPinCore.validPin("000"));
        assertFalse(FamilyPinCore.validPin("000000000"));
    }

    @Test
    public void coincidencia() {
        assertTrue(FamilyPinCore.matches("1234", "1234"));
        assertTrue(FamilyPinCore.matches("1234", " 1234 "));  // se recorta lo tecleado
        assertFalse(FamilyPinCore.matches("1234", "1235"));
        assertFalse(FamilyPinCore.matches("1234", null));
        assertFalse(FamilyPinCore.matches("1234", ""));
        assertFalse(FamilyPinCore.matches("", "1234"));       // sin PIN guardado no abre nadie
        assertFalse(FamilyPinCore.matches("", ""));
    }
}
