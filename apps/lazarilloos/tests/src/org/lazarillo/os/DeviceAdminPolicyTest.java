package org.lazarillo.os;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.os.UserManager;

import java.util.Arrays;
import java.util.List;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Restricciones de blindaje del Device Owner (9 dic 2026): modo avión y datos
 * móviles bloqueados (lo que más "se desconfigura" a los mayores, hilo del
 * autor de LazarilloOS), sin tocar el volumen maestro ni la gestión de cuentas.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class DeviceAdminPolicyTest {

    private static List<String> restrictions() {
        return Arrays.asList(LazarilloDeviceAdminReceiver.SAFE_RESTRICTIONS);
    }

    @Test
    public void airplaneModeIsBlocked() {
        assertTrue(restrictions().contains(UserManager.DISALLOW_AIRPLANE_MODE));
    }

    @Test
    public void mobileNetworkSettingsAreBlocked() {
        // Que el mayor no pueda apagar los datos móviles por accidente.
        assertTrue(restrictions().contains(UserManager.DISALLOW_CONFIG_MOBILE_NETWORKS));
    }

    @Test
    public void volumeRestrictionNeverComesBack() {
        // DISALLOW_ADJUST_VOLUME silencia el audio maestro en AOSP: regresión conocida.
        assertFalse(restrictions().contains(UserManager.DISALLOW_ADJUST_VOLUME));
    }

    @Test
    public void accountManagementStaysOpenForMaintenanceWindow() {
        // El flujo opcional de cuenta Google (Cl@ve, tarjeta sanitaria) necesita
        // poder añadir la cuenta tras el aprovisionamiento. El mayor no llega a
        // Ajustes porque está fuera del kiosk; no hace falta esta restricción.
        assertFalse(restrictions().contains(UserManager.DISALLOW_MODIFY_ACCOUNTS));
    }

    @Test
    public void unknownSourcesStayBlocked() {
        assertTrue(restrictions().contains(UserManager.DISALLOW_INSTALL_UNKNOWN_SOURCES));
        assertTrue(restrictions().contains(UserManager.DISALLOW_INSTALL_UNKNOWN_SOURCES_GLOBALLY));
    }
}
