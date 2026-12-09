package org.lazarillo.os;

/**
 * A1 (9 dic): PIN del panel técnico. Lo pone la familia (provisionado USB o
 * dentro del propio panel) y lo pide la entrada al panel desde el inicio.
 * Java puro, sin Android: los tests de host lo cubren entero.
 */
final class FamilyPinCore {
    private FamilyPinCore() {}

    /** PIN aceptable: 4-8 dígitos. */
    static boolean validPin(String pin) {
        return pin != null && pin.matches("[0-9]{4,8}");
    }

    /** ¿El tecleado coincide con el guardado? Un PIN vacío nunca abre. */
    static boolean matches(String saved, String typed) {
        return validPin(saved) && saved.equals(typed == null ? "" : typed.trim());
    }
}
