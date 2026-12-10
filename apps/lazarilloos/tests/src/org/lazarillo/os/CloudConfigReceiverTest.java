package org.lazarillo.os;

import static org.junit.Assert.assertEquals;

import android.content.Context;
import android.content.Intent;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import org.lazarillo.os.alerts.AlertCenter;

/**
 * A2 (9 dic): el provisionado USB guarda id + NOMBRE del mayor (antes solo el
 * id: el móvil decía "Lazarillo" hasta la primera sincronización). El receptor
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
        ctx.getSharedPreferences("lazarillo_os_v2", Context.MODE_PRIVATE).edit().clear().commit();
        LazarilloStore.setBandMac(ctx, "");
        LazarilloStore.setAlertWebhook(ctx, "", "", "");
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
        assertEquals("carmen-a1b2c3", LazarilloStore.elderId(ctx));
        assertEquals("María José", LazarilloStore.elderName(ctx));
    }

    @Test
    public void conservaLaPalabraSecretaFamiliar() {
        LazarilloStore.setElderProfile(ctx, "carmen-a1b2c3", "Carmen", "girasol");
        deliver(setIntent("carmen-a1b2c3", "Carmen María"));
        assertEquals("Carmen María", LazarilloStore.elderName(ctx));
        assertEquals("girasol", LazarilloStore.secretFamilyWord(ctx));
    }

    @Test
    public void guardaElPinDelPanelSiViaja() {
        Intent i = setIntent("carmen-a1b2c3", "Carmen");
        i.putExtra("family_pin", "1234");
        deliver(i);
        assertEquals("1234", LazarilloStore.familyPin(ctx));
    }

    @Test
    public void rechazaPinInvalidoSinGuardarNada() {
        Intent i = setIntent("carmen-a1b2c3", "Carmen");
        i.putExtra("family_pin", "12a4");
        deliver(i);
        assertEquals("", LazarilloStore.elderId(ctx));
        assertEquals("", LazarilloStore.familyPin(ctx));
    }

    @Test
    public void rechazaSinNombre() {
        deliver(setIntent("carmen-a1b2c3", null));
        assertEquals("", LazarilloStore.elderId(ctx));   // no se guarda nada a medias
        assertEquals("Mayor", LazarilloStore.elderName(ctx));   // sigue el placeholder (M2 v2: neutro)
    }

    @Test
    public void rechazaNombreCorto() {
        deliver(setIntent("carmen-a1b2c3", "X"));
        assertEquals("", LazarilloStore.elderId(ctx));
    }

    // ---- P0 (9 dic 2026): broadcast SOLO-PIN de provision_phone.sh ----

    @Test
    public void pinSoloSinNubeGuardaElPinYNoExigeCamposDeNube() {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("family_pin", "5678");
        deliver(i);
        assertEquals("5678", LazarilloStore.familyPin(ctx));
        assertEquals("", LazarilloStore.elderId(ctx));
        assertEquals("", LazarilloStore.supabaseUrl(ctx));
    }

    @Test
    public void pinSoloNoBorraLaNubeYaConfigurada() {
        deliver(setIntent("carmen-a1b2c3", "Carmen"));
        assertEquals(URL, LazarilloStore.supabaseUrl(ctx));
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("family_pin", "9999");
        deliver(i);
        assertEquals("9999", LazarilloStore.familyPin(ctx));
        assertEquals(URL, LazarilloStore.supabaseUrl(ctx));
        assertEquals("carmen-a1b2c3", LazarilloStore.elderId(ctx));
    }

    @Test
    public void pinDeNueveDigitosSeRechaza() {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("family_pin", "123456789");
        deliver(i);
        assertEquals("", LazarilloStore.familyPin(ctx));
    }

    @Test
    public void extrasDePulseraYCanalSinNubeSeGuardan() {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("band_mac", "AA:BB:CC:DD:EE:FF");
        i.putExtra("alert_webhook_url", "https://hooks.example.com/lazarillo");
        i.putExtra("alert_webhook_token", "token-secreto");
        i.putExtra("alert_ntfy_topic", "lazarillo-carmen");
        deliver(i);
        assertEquals("AA:BB:CC:DD:EE:FF", LazarilloStore.bandMac(ctx));
        assertEquals("https://hooks.example.com/lazarillo", LazarilloStore.alertWebhookUrl(ctx));
        assertEquals("token-secreto", LazarilloStore.alertWebhookToken(ctx));
        assertEquals("lazarillo-carmen", LazarilloStore.alertNtfyTopic(ctx));
        assertEquals("", LazarilloStore.elderId(ctx));
    }

    @Test
    public void rechazaCanalWebhookSinHttps() {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("alert_webhook_url", "http://inseguro.example.com");
        deliver(i);
        assertEquals("", LazarilloStore.alertWebhookUrl(ctx));
    }

    @Test
    public void rechazaMacDePulseraInvalida() {
        Intent i = new Intent(CloudConfigReceiver.ACTION_SET);
        i.putExtra("band_mac", "no-es-una-mac");
        deliver(i);
        assertEquals("", LazarilloStore.bandMac(ctx));
    }
}
