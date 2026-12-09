package org.abueloos.os;

import static org.junit.Assert.assertEquals;

import android.content.Context;
import android.content.Intent;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import org.abueloos.os.alerts.AlertCenter;

/**
 * A2 (9 dic): el provisionado USB guarda id + NOMBRE del mayor (antes solo el
 * id: el móvil decía "Abuelo" hasta la primera sincronización). El receptor
 * exige elder_name y conserva la palabra secreta familiar, que no viaja en el
 * provisionado. Los 4 perfiles de demo (Carmen/Paco/Manolo/Pilar) se han
 * eliminado del panel técnico: la identidad solo entra por aquí.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CloudConfigReceiverTest {

    private static final String URL = "https://demo.supabase.co";
    private static final String KEY = "eyJhbGciOiJIUzI1NiJ9.demo";

    private Context ctx;
    private CloudConfigReceiver receiver;

    @Before
    public void setUp() {
        ctx = RuntimeEnvironment.getApplication();
        AlertCenter.resetForTests();
        ctx.getSharedPreferences("abuelo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        receiver = new CloudConfigReceiver();
    }

    /**
     * Entrega el intent al receptor. Fuera de un broadcast real no hay
     * "result pending" y Robolectric lanza en setResultCode: en producción
     * el receptor SIEMPRE corre dentro de un broadcast (ADB), así que el
     * test envuelve la llamada y verifica el EFECTO (lo persistido o no),
     * que es lo que importa.
     */
    private void deliver(Intent i) {
        try {
            receiver.onReceive(ctx, i);
        } catch (IllegalStateException e) {
            if (e.getMessage() == null || !e.getMessage().contains("result is not pending")) {
                throw e;
            }
        }
    }

    private static Intent setIntent(String id, String name) {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("url", URL);
        i.putExtra("key", KEY);
        i.putExtra("elder_id", id);
        if (name != null) i.putExtra("elder_name", name);
        return i;
    }

    @Test
    public void guardaIdYNombreConAcentosYEspacios() {
        deliver(setIntent("carmen-a1b2c3", "María José"));
        assertEquals("carmen-a1b2c3", AbueloStore.elderId(ctx));
        assertEquals("María José", AbueloStore.elderName(ctx));
    }

    @Test
    public void conservaLaPalabraSecretaFamiliar() {
        AbueloStore.setElderProfile(ctx, "carmen-a1b2c3", "Carmen", "girasol");
        deliver(setIntent("carmen-a1b2c3", "Carmen María"));
        assertEquals("Carmen María", AbueloStore.elderName(ctx));
        assertEquals("girasol", AbueloStore.secretFamilyWord(ctx));
    }

    @Test
    public void guardaElPinDelPanelSiViaja() {
        Intent i = setIntent("carmen-a1b2c3", "Carmen");
        i.putExtra("family_pin", "1234");
        deliver(i);
        assertEquals("1234", AbueloStore.familyPin(ctx));
    }

    @Test
    public void rechazaPinInvalidoSinGuardarNada() {
        Intent i = setIntent("carmen-a1b2c3", "Carmen");
        i.putExtra("family_pin", "12a4");
        deliver(i);
        assertEquals("", AbueloStore.elderId(ctx));
        assertEquals("", AbueloStore.familyPin(ctx));
    }

    @Test
    public void rechazaSinNombre() {
        deliver(setIntent("carmen-a1b2c3", null));
        assertEquals("", AbueloStore.elderId(ctx));   // no se guarda nada a medias
        assertEquals("Mayor", AbueloStore.elderName(ctx));   // sigue el placeholder (M2 v2: neutro)
    }

    @Test
    public void rechazaNombreCorto() {
        deliver(setIntent("carmen-a1b2c3", "X"));
        assertEquals("", AbueloStore.elderId(ctx));
    }
}
