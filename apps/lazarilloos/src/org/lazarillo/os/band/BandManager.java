package org.lazarillo.os.band;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;

import org.lazarillo.os.LazarilloStore;

/**
 * Arranque controlado del puente BLE (9 dic 2026). Antes BleBandBridge no
 * lo iniciaba nadie: la pulsera estaba "muerta". Ahora:
 *  - sin band_mac configurada queda inactivo (no se busca nada);
 *  - con MAC pero sin permisos BLE queda inactivo y lo dice;
 *  - con MAC y permisos arranca BleBandBridge.
 *
 * Sin hardware real NO se inventa estado: "conectada" solo aparece cuando
 * llega un evento de la pulsera; los fallos del puente se muestran como
 * error con su motivo. Sigue siendo NO PROBADO en hardware.
 */
public final class BandManager {
    public static final String ESTADO_NO_CONFIGURADA = "no configurada";
    public static final String ESTADO_SIN_PERMISO = "sin permiso Bluetooth";
    public static final String ESTADO_INACTIVA = "inactiva";
    public static final String ESTADO_BUSCANDO = "buscando conexión";
    public static final String ESTADO_CONECTADA = "conectada";
    public static final String ESTADO_ERROR = "error";

    /** Fábrica inyectable por tests (en producción usa BleBandBridge). */
    interface BridgeFactory {
        BandBridge create(Context c, String mac);
    }

    private static final BridgeFactory DEFAULT_FACTORY = BleBandBridge::new;

    private static BandBridge bridge;
    private static String startedMac = "";
    private static String status = ESTADO_INACTIVA;
    private static String lastError = "";

    private BandManager() {}

    /** Permisos BLE necesarios en Android 12+; antes basta BLUETOOTH. */
    public static boolean hasBlePermissions(Context c) {
        if (Build.VERSION.SDK_INT < 31) return true;
        return c.checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN)
                == PackageManager.PERMISSION_GRANTED
                && c.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)
                == PackageManager.PERMISSION_GRANTED;
    }

    /** Decisión pura (testeable): solo se arranca con MAC y permisos. */
    static boolean debeArrancar(String mac, boolean permisos) {
        return mac != null && !mac.trim().isEmpty() && permisos;
    }

    public static synchronized void ensureStarted(Context c) {
        ensureStarted(c, DEFAULT_FACTORY);
    }

    static synchronized void ensureStarted(Context c, BridgeFactory factory) {
        String mac = LazarilloStore.bandMac(c).trim();
        if (mac.isEmpty()) {
            stopLocked();
            status = ESTADO_NO_CONFIGURADA;
            return;
        }
        if (!debeArrancar(mac, hasBlePermissions(c))) {
            stopLocked();
            status = ESTADO_SIN_PERMISO;
            return;
        }
        if (bridge != null && bridge.isRunning() && mac.equalsIgnoreCase(startedMac)) return;
        stopLocked();
        lastError = "";
        startedMac = mac;
        status = ESTADO_BUSCANDO;
        bridge = factory.create(c, mac);
        bridge.start(new BandBridge.Listener() {
            @Override public void onBandEvent(BandEvent event) {
                synchronized (BandManager.class) {
                    if (bridge != null && bridge.isRunning()) status = ESTADO_CONECTADA;
                }
            }

            @Override public void onBridgeError(String reason) {
                synchronized (BandManager.class) {
                    if (bridge == null) return;
                    status = ESTADO_ERROR;
                    lastError = reason == null ? "" : reason;
                }
            }
        });
    }

    public static synchronized void stop(Context c) {
        stopLocked();
        status = LazarilloStore.bandMac(c).trim().isEmpty()
                ? ESTADO_NO_CONFIGURADA : ESTADO_INACTIVA;
    }

    private static void stopLocked() {
        if (bridge != null) {
            try { bridge.stop(); } catch (RuntimeException ignored) {}
            bridge = null;
        }
        startedMac = "";
    }

    /** Estado para el panel: no configurada / buscando / conectada / error. */
    public static synchronized String estado(Context c) {
        if (LazarilloStore.bandMac(c).trim().isEmpty()) return ESTADO_NO_CONFIGURADA;
        return status;
    }

    /** Estado con el motivo del error si lo hay (sin secretos). */
    public static synchronized String estadoDetallado(Context c) {
        String e = estado(c);
        if (ESTADO_ERROR.equals(e) && !lastError.isEmpty()) return e + " (" + lastError + ")";
        if (ESTADO_SIN_PERMISO.equals(e)) {
            return e + " (concede Bluetooth al aprovisionar o desde Ajustes)";
        }
        return e;
    }

    /** Solo tests: detiene el puente y vuelve al estado inicial. */
    public static synchronized void resetForTests() {
        stopLocked();
        status = ESTADO_INACTIVA;
        lastError = "";
    }
}
