package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.Manifest;
import android.app.Application;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.Bundle;
import android.os.Looper;
import android.speech.SpeechRecognizer;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowSpeechRecognizer;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.Locale;

/** Flujo real del botón y resultado final; solo perfiles y reconocedor de prueba. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w360dp-h800dp-mdpi")
public class ReminderVoiceTest {
    private Application app;
    private ActivityController<ReminderActivity> screen;
    private final LazarilloStore.ReminderItem first = item("a", "09:00", "Primera");
    private final LazarilloStore.ReminderItem second = item("b", "13:00", "Segunda");

    private static LazarilloStore.ReminderItem item(String id, String time, String text) {
        return new LazarilloStore.ReminderItem(id, time, text, "", "", false, "");
    }

    private static String today() {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
    }

    @Before public void setup() {
        app = RuntimeEnvironment.getApplication();
        shadowOf(app).grantPermissions(Manifest.permission.RECORD_AUDIO);
        shadowOf(app.getSystemService(KeyguardManager.class)).setKeyguardLocked(true);
        ResolveInfo info = new ResolveInfo();
        info.serviceInfo = new ServiceInfo();
        info.serviceInfo.packageName = "org.example.fake";
        info.serviceInfo.name = "org.example.fake.LocalSpeech";
        shadowOf(app.getPackageManager()).addResolveInfoForIntent(
                new Intent("android.speech.RecognitionService"), info);
        LazarilloStore.setElderProfile(app, "profile-1", "Prueba", "");
        LazarilloStore.saveReminders(app, Arrays.asList(first, second));
    }

    private Intent intent(String id) {
        return new Intent(app, ReminderActivity.class)
                .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, id);
    }

    private void show(String id) {
        screen = Robolectric.buildActivity(ReminderActivity.class, intent(id)).setup();
    }

    private static TextView find(View v, String text) {
        if (v instanceof TextView && ((TextView) v).getText().toString().contains(text)) {
            return (TextView) v;
        }
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) v;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView match = find(group.getChildAt(i), text);
                if (match != null) return match;
            }
        }
        return null;
    }

    private TextView button(String text) {
        TextView view = find(screen.get().getWindow().getDecorView(), text);
        assertNotNull(text, view);
        return view;
    }

    private ShadowSpeechRecognizer listen() {
        assertTrue(button("TOCA Y DI").performClick());
        shadowOf(Looper.getMainLooper()).idle();
        SpeechRecognizer recognizer = ShadowSpeechRecognizer.getLatestSpeechRecognizer();
        assertNotNull(recognizer);
        return shadowOf(recognizer);
    }

    private void hear(ShadowSpeechRecognizer recognizer, String... words) {
        Bundle results = new Bundle();
        results.putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION,
                new ArrayList<>(Arrays.asList(words)));
        recognizer.triggerOnResults(results);
        shadowOf(Looper.getMainLooper()).idle();
    }

    private void pending(String id) {
        assertEquals(id, "", LazarilloStore.findReminder(app, id).confirmedDate);
    }

    @Test public void preguntaDudaDespertadorYAlternativasNoRegistranTomas() {
        show("a");
        for (String phrase : new String[]{"Estoy despierta", "creo que sí", "sí",
                "¿Ya me la he tomado?", "dudo si me la he tomado",
                "si me acuerdo mañana me la tomo", "todavía no", "vale, hecho"}) {
            hear(listen(), phrase);
            assertFalse(phrase, screen.get().isFinishing());
            pending("a");
        }
        hear(listen(), "cuál era la pastilla", "sí");
        hear(listen(), "ya me la tomé", "no me la tomé");
        hear(listen(), "ya me la tomé", "creo que sí");
        pending("a");
        pending("b");
        assertFalse(screen.get().isFinishing());
        assertTrue(button("SÍ, YA ME LA TOMÉ").performClick());
        assertEquals(today(), LazarilloStore.findReminder(app, "a").confirmedDate);
        pending("b");
    }

    @Test public void afirmacionCompletaConfirmaSoloLaTomaMostrada() {
        show("b");
        assertTrue(button("TOCA Y DI").getContentDescription().toString().contains("ya me la tomé"));
        hear(listen(), "¡Sí, ya me la tomé!", "ya me la he tomado");
        assertTrue(screen.get().isFinishing());
        assertEquals(today(), LazarilloStore.findReminder(app, "b").confirmedDate);
        pending("a");
    }

    @Test public void unaRespuestaViejaNoConsumeElNuevoTurno() {
        show("a");
        ShadowSpeechRecognizer previous = listen();
        previous.triggerOnError(SpeechRecognizer.ERROR_NO_MATCH);
        ShadowSpeechRecognizer current = listen();
        hear(previous, "ya me la tomé");
        pending("a");
        assertFalse(current.isDestroyed());
        hear(current, "ya me la tomé");
        assertEquals(today(), LazarilloStore.findReminder(app, "a").confirmedDate);
    }

    @Test public void alSalirDePantallaSeDescartaElResultado() {
        show("a");
        ShadowSpeechRecognizer previous = listen();
        screen.pause();
        hear(previous, "ya me la tomé");
        pending("a");
        assertTrue(previous.isDestroyed());
    }

    @Test public void otroAvisoEnSingleTopNecesitaSuPropioToque() {
        show("a");
        ShadowSpeechRecognizer previous = listen();
        screen.newIntent(intent("b"));
        hear(previous, "ya me la tomé");
        pending("a");
        pending("b");
        hear(listen(), "ya me la tomé");
        assertEquals(today(), LazarilloStore.findReminder(app, "b").confirmedDate);
        pending("a");
    }

    @Test public void noConfirmaOtroPerfilAunqueCoincidaLaId() {
        show("a");
        ShadowSpeechRecognizer turn = listen();
        LazarilloStore.setElderId(app, "profile-2");
        hear(turn, "ya me la tomé");
        pending("a");
        pending("b");
    }

    @Test public void noConfirmaLaEdicionQueSustituyeALaVista() {
        show("a");
        ShadowSpeechRecognizer turn = listen();
        LazarilloStore.saveReminders(app, Arrays.asList(item("a", "11:30", "Cambio"), second));
        hear(turn, "ya me la tomé");
        pending("a");
        pending("b");
        assertEquals("Cambio", LazarilloStore.findReminder(app, "a").title);
    }

    @Test public void unIdRetiradoNoEligeOtroAvisoPorProximidad() {
        String now = new SimpleDateFormat("HH:mm", Locale.US).format(new Date());
        LazarilloStore.saveReminders(app, Arrays.asList(item("b", now, "Segunda")));
        show("a");
        assertTrue(screen.get().isFinishing());
        pending("b");
    }

    @Test public void noConfirmaUnaTomaDeOtraFecha() {
        LazarilloStore.ReminderItem old = new LazarilloStore.ReminderItem(
                "a", "09:00", "Primera", "", "", false, "", "2000-01-01");
        LazarilloStore.saveReminders(app, Arrays.asList(old, second));
        show("a");
        if (!screen.get().isFinishing()) hear(listen(), "ya me la tomé");
        pending("a");
    }

    @Test public void eliminarElAvisoDuranteLaEscuchaNoLoResucita() {
        show("a");
        ShadowSpeechRecognizer turn = listen();
        LazarilloStore.saveReminders(app, Arrays.asList(second));
        hear(turn, "ya me la tomé");
        assertNull(LazarilloStore.findReminder(app, "a"));
        pending("b");
    }

    @Test public void mismoIdDosVecesOFechaCaducadaNoSePuedenRegistrar() {
        LazarilloStore.saveReminders(app, Arrays.asList(first, first));
        assertFalse(LazarilloStore.confirmIfCurrent(app, first, "profile-1", today()));
        LazarilloStore.saveReminders(app, Arrays.asList(first, second));
        assertFalse(LazarilloStore.confirmIfCurrent(app, first, "profile-1", "2000-01-01"));
        pending("a");
        assertTrue(LazarilloStore.confirmIfCurrent(app, first, "profile-1", today()));
        assertFalse(LazarilloStore.confirmIfCurrent(app, first, "profile-1", today()));
    }

    @Test public void elEnvioDiferidoSoloPuedeApuntarAlPerfilYAlAvisoOriginales() {
        assertTrue(LazarilloStore.confirmIfCurrent(app, first, "profile-1", today()));
        LazarilloStore.ReminderItem done = LazarilloStore.findReminder(app, "a");
        assertEquals("/rest/v1/elder_reminders?id=eq.a&elder_id=eq.profile-1&time_hm=eq.09%3A00"
                        + "&active=eq.true&kind=eq.medication&created_by=eq.family&is_fasting_alert=eq.false",
                FamilySyncClient.confirmationPath(app, done, "profile-1"));
        LazarilloStore.saveReminders(app, Arrays.asList(item("a", "10:00", "Otra hora"), second));
        assertNull(FamilySyncClient.confirmationPath(app, done, "profile-1"));
        LazarilloStore.saveReminders(app, Arrays.asList(done, second));
        LazarilloStore.setElderId(app, "profile-2");
        assertNull(FamilySyncClient.confirmationPath(app, done, "profile-1"));
    }


    @Test public void tampocoSeAplazaUnaTomaDeOtroPerfil() {
        show("a");
        LazarilloStore.setElderId(app, "profile-2");
        assertTrue(button("AVÍSAME EN 15 MINUTOS").performClick());
        assertEquals(0L, LazarilloStore.snoozedUntil(app, "a"));
        pending("a");
    }

    @Test public void siElDespertadorSeSustituyePorUnMedicamentoNoLoMarca() {
        LazarilloStore.ReminderItem alarm = new LazarilloStore.ReminderItem(
                "a", first.timeHm, first.title, "", "", false, "", "",
                LazarilloStore.KIND_ALARM, "family", "");
        LazarilloStore.saveReminders(app, Arrays.asList(alarm, second));
        show("a");
        ShadowSpeechRecognizer turn = listen();
        LazarilloStore.saveReminders(app, Arrays.asList(first, second));
        hear(turn, "estoy despierta");
        pending("a");
    }

    @Test public void elDespertadorMantieneSuRespuestaSinRegistrarMedicacion() {
        LazarilloStore.ReminderItem alarm = new LazarilloStore.ReminderItem(
                "b", "07:00", "Despertador", "", "", false, "", "",
                LazarilloStore.KIND_ALARM, "elder", "");
        LazarilloStore.saveReminders(app, Arrays.asList(first, alarm));
        show("b");
        hear(listen(), "estoy despierta");
        assertEquals(today(), LazarilloStore.findReminder(app, "b").confirmedDate);
        pending("a");
    }
}
