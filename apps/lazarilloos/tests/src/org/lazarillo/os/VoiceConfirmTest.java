package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.Manifest;
import android.app.Activity;
import android.app.Application;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowSpeechRecognizer;

import java.util.ArrayList;

/**
 * Pegamento Android de «TOCA Y DI QUE SÍ» con el reconocedor de
 * Robolectric: sin toque no se crea reconocedor, sin permiso tampoco,
 * un «sí» confirma una vez y un error cierra el turno sin reintentar.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VoiceConfirmTest {

    private Activity activity;
    private final int[] calls = new int[6]; // listening, yes, no, unclear, denied, unavailable
    private VoiceConfirm voice;

    @Before
    public void setUp() {
        Application app = ApplicationProvider.getApplicationContext();
        // Un servicio de reconocimiento «instalado», como en un móvil real.
        ResolveInfo info = new ResolveInfo();
        info.serviceInfo = new ServiceInfo();
        info.serviceInfo.packageName = "org.example.voz";
        info.serviceInfo.name = "org.example.voz.Reconocedor";
        Shadows.shadowOf(app.getPackageManager()).addResolveInfoForIntent(
                new Intent("android.speech.RecognitionService"), info);
        activity = Robolectric.buildActivity(Activity.class).create().get();
        voice = new VoiceConfirm(activity, VoiceConfirmCore.Prompt.MEDICATION, new VoiceConfirm.Listener() {
            @Override public void onListening() { calls[0]++; }
            @Override public void onYes() { calls[1]++; }
            @Override public void onNo() { calls[2]++; }
            @Override public void onUnclear() { calls[3]++; }
            @Override public void onDenied() { calls[4]++; }
            @Override public void onUnavailable() { calls[5]++; }
        });
    }

    private void grantMic() {
        Application app = ApplicationProvider.getApplicationContext();
        Shadows.shadowOf(app).grantPermissions(Manifest.permission.RECORD_AUDIO);
    }

    private ShadowSpeechRecognizer shadowRecognizer() {
        // setRecognitionListener se encola en el looper principal.
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        SpeechRecognizer r = ShadowSpeechRecognizer.getLatestSpeechRecognizer();
        return r != null ? Shadows.shadowOf(r) : null;
    }

    private static Bundle heard(String... phrases) {
        Bundle b = new Bundle();
        b.putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION,
                new ArrayList<>(java.util.Arrays.asList(phrases)));
        return b;
    }

    @Test
    public void sinToqueNoHayReconocedorNiEscucha() {
        grantMic();
        assertNull(ShadowSpeechRecognizer.getLatestSpeechRecognizer());
        assertFalse(voice.isListening());
        assertEquals(0, calls[0]);
    }

    @Test
    public void toqueSinPermisoPidePermisoYNoEscucha() {
        voice.tap();
        assertFalse(voice.isListening());
        assertNull(ShadowSpeechRecognizer.getLatestSpeechRecognizer());
        assertEquals(0, calls[0]);
        assertNotNull(Shadows.shadowOf(activity).getLastRequestedPermission());
        assertEquals(Manifest.permission.RECORD_AUDIO,
                Shadows.shadowOf(activity).getLastRequestedPermission()
                        .requestedPermissions[0]);
    }

    @Test
    public void permisoDenegadoAvisaYNoEscucha() {
        voice.tap();
        voice.onPermissionResult(false);
        assertEquals(1, calls[4]);
        assertFalse(voice.isListening());
        assertNull(ShadowSpeechRecognizer.getLatestSpeechRecognizer());
    }

    @Test
    public void siTrasToqueYPermisoConfirmaUnaVezYCierra() {
        voice.tap(); // pide permiso
        grantMic();
        voice.onPermissionResult(true); // empieza el turno pedido
        assertTrue(voice.isListening());
        assertTrue(MicBusy.now());
        assertEquals(1, calls[0]);
        ShadowSpeechRecognizer shadow = shadowRecognizer();
        assertNotNull(shadow);
        Intent sent = shadow.getLastRecognizerIntent();
        assertEquals("es-ES", sent.getStringExtra(RecognizerIntent.EXTRA_LANGUAGE));
        assertFalse(sent.getBooleanExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true));

        shadow.triggerOnResults(heard("sí, ya me la tomé"));
        assertEquals(1, calls[1]);
        assertFalse(voice.isListening());
        assertTrue(shadow.isDestroyed());
        // Ni un segundo «sí» ni otro toque confirman otra vez.
        voice.tap();
        assertEquals(1, calls[1]);
        assertFalse(voice.isListening());
    }

    @Test
    public void noYErrorCierranElTurnoSinReintentoAutomatico() {
        grantMic();
        voice.tap();
        shadowRecognizer().triggerOnResults(heard("todavía no"));
        assertEquals(1, calls[2]);
        assertEquals(0, calls[1]);
        assertFalse(voice.isListening());

        voice.tap(); // toque nuevo, turno nuevo
        assertTrue(voice.isListening());
        shadowRecognizer().triggerOnError(SpeechRecognizer.ERROR_NO_MATCH);
        assertEquals(1, calls[3]);
        assertFalse(voice.isListening());
        assertTrue(shadowRecognizer().isDestroyed());
    }

    @Test
    public void cerrarEscuchandoDestruyeElReconocedor() {
        grantMic();
        voice.tap();
        assertTrue(voice.isListening());
        voice.close();
        assertFalse(voice.isListening());
        assertTrue(shadowRecognizer().isDestroyed());
        assertFalse(MicBusy.now());
    }

    @Test
    public void manifiestoDeclaraRecordAudio() throws Exception {
        Application app = ApplicationProvider.getApplicationContext();
        String[] perms = app.getPackageManager()
                .getPackageInfo(app.getPackageName(),
                        android.content.pm.PackageManager.GET_PERMISSIONS)
                .requestedPermissions;
        assertTrue(java.util.Arrays.asList(perms)
                .contains(Manifest.permission.RECORD_AUDIO));
    }
}
