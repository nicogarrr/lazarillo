package org.lazarillo.os;

import static org.junit.Assert.*;

import android.content.Context;
import android.content.Intent;
import android.graphics.Rect;
import android.media.AudioManager;
import android.speech.tts.TextToSpeech;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.ScrollView;
import android.widget.TextView;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowLooper;
import org.robolectric.shadows.ShadowTextToSpeech;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.TimeUnit;

/** Pantalla real con citas sintéticas, voz simulada y sin cuenta. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w320dp-h568dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class AgendaActivityUiTest {
    private final List<AgendaRules.Event> events = new ArrayList<>();
    private Context app;
    private AgendaActivity screen;
    private View root;

    @Before public void setup() {
        RuntimeEnvironment.setFontScale(1.3f);
        app = RuntimeEnvironment.getApplication();
        LazarilloStore.setElderProfile(app, "demo", "Demo", "");
        LazarilloStore.setTemporaryQuietMinutes(app, 60);
        AgendaStore.disableAndClear(app);
        AgendaStore.setEnabled(app, true);
        AgendaStore.bindElder(app, "demo");
        LocalDateTime now = LocalDateTime.now();
        for (int n = 1; n <= 4; n++) {
            AgendaRules.Event event = new AgendaRules.Event();
            String seed = String.format(Locale.ROOT, "6f1d2c3b-4a5e-4f60-8a7b-%012d", n);
            event.id = AgendaRules.bindId("demo", seed);
            event.title = "Taller de lectura para el vecindario " + n;
            event.place = "Centro Municipal del Barrio del Carmen";
            event.dateIso = now.toLocalDate().toString();
            event.timeHm = now.format(DateTimeFormatter.ofPattern("HH:mm", Locale.ROOT));
            event.remindDayBefore = false;
            event.versionAt = n;
            events.add(event);
        }
    }

    private void open() {
        AgendaStore.saveEvents(app, events);
        screen = Robolectric.buildActivity(AgendaActivity.class).setup().get();
        root = screen.getWindow().getDecorView();
        layout();
    }

    private void layout() {
        ShadowLooper.shadowMainLooper().idle();
        root.measure(View.MeasureSpec.makeMeasureSpec(app.getResources().getDisplayMetrics().widthPixels,
                        View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(app.getResources().getDisplayMetrics().heightPixels,
                        View.MeasureSpec.EXACTLY));
        root.layout(0, 0, root.getMeasuredWidth(), root.getMeasuredHeight());
    }

    private TextView text(String part) {
        ArrayList<View> views = new ArrayList<>();
        root.findViewsWithText(views, part, View.FIND_VIEWS_WITH_TEXT);
        assertEquals(part, 1, views.size());
        return (TextView) views.get(0);
    }

    private static void visible(TextView t) {
        Rect bounds = new Rect();
        assertTrue("No está a la vista: " + t.getText(), t.getGlobalVisibleRect(bounds)
                && bounds.height() == t.getHeight() && bounds.width() == t.getWidth());
        complete(t);
    }

    private static void complete(TextView t) {
        int last = t.getLineCount() - 1;
        assertTrue(t.getText().toString(), last >= 0);
        assertEquals(t.getText().toString(), t.length(), t.getLayout().getLineEnd(last));
        assertEquals(0, t.getLayout().getEllipsisCount(last));
        assertTrue("Texto cortado: " + t.getText(), t.getLayout().getHeight()
                + t.getCompoundPaddingTop() + t.getCompoundPaddingBottom() <= t.getHeight());
    }

    private void tap(String part) {
        TextView t = text(part);
        visible(t);
        assertTrue(t.isFocusable());
        AccessibilityNodeInfo node = t.createAccessibilityNodeInfo();
        assertTrue(node.isClickable());
        assertEquals("android.widget.Button", node.getClassName());
        assertTrue(t.performAccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, null));
        layout();
    }

    private AgendaStore.AckState state(int i) {
        AgendaRules.Event e = events.get(i);
        return AgendaStore.ackState(app, e.id + "|" + e.dateIso);
    }

    @Test public void abrirNoMarcaComoVistasLasDemasCitas() {
        open();
        assertTrue(state(0).seen());
        for (int i = 1; i < events.size(); i++) {
            assertFalse("No se abrió la cita " + (i + 1), state(i).seen());
            assertFalse(state(i).confirmed());
        }
    }

    @Test public void unToqueNuncaConfirmaLaCuartaCitaOculta() {
        open();
        assertTrue(text("ENTENDIDO").performClick());
        assertTrue(state(0).confirmed());
        assertFalse("No confirmó la cuarta cita", state(3).confirmed());
        assertFalse(state(1).confirmed());
        assertFalse(state(2).confirmed());
    }

    @Test public void ultimaCitaCompletaConTextoGrandeYAccionesAlcanzables() {
        open();
        visible(text(events.get(0).title));
        visible(text("ENTENDIDO"));
        assertFalse(text("ANTERIOR").isClickable());
        for (int i = 1; i <= 3; i++) tap("SIGUIENTE");
        visible(text("4 DE 4"));
        TextView title = text(events.get(3).title);
        complete(title);
        visible(text(events.get(3).place));
        assertFalse(text("SIGUIENTE").isClickable());
        visible(text("VOLVER"));
        visible(text("REPÍTELO"));
        tap("ENTENDIDO");
        assertTrue(state(3).confirmed());
        assertFalse(state(0).confirmed());
        assertFalse(state(1).confirmed());
        assertFalse(state(2).confirmed());
    }

    @Test @Config(qualifiers = "w360dp-h800dp-xxhdpi")
    public void anteriorRepiteYVolverNoConfirman() {
        open();
        tap("SIGUIENTE");
        tap("ANTERIOR");
        visible(text("1 DE 4"));
        visible(text(events.get(0).title));
        tap("REPÍTELO");
        tap("VOLVER");
        assertTrue(screen.isFinishing());
        for (int i = 0; i < events.size(); i++) assertFalse(state(i).confirmed());
    }

    @Test @Config(qualifiers = "w320dp-h480dp-mdpi")
    public void enPantallaMuyCortaSeDesplazaElDetalleSinPerderLosBotones() {
        open();
        TextView title = text(events.get(0).title);
        View reader = title;
        while (!(reader instanceof ScrollView) && reader.getParent() instanceof View) {
            reader = (View) reader.getParent();
        }
        assertTrue(reader instanceof ScrollView);
        assertTrue(reader.canScrollVertically(1));
        visible(text("ENTENDIDO"));
        for (int n = 0; n < 8 && reader.canScrollVertically(1); n++) {
            assertTrue(reader.performAccessibilityAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD, null));
            ShadowLooper.shadowMainLooper().idleFor(1, TimeUnit.SECONDS);
            reader.computeScroll();
        }
        visible(text("VOLVER"));
        assertFalse(reader.canScrollVertically(1));
        visible(text(events.get(0).place));
        visible(text("ENTENDIDO"));
        tap("SIGUIENTE");
        visible(text("2 DE 4"));
        visible(text(events.get(1).title));
    }

    @Test public void unaEdicionMientrasSeLeeExigeOtroToque() {
        open();
        events.get(0).title = "Nuevo título";
        events.get(0).versionAt++;
        AgendaStore.saveEvents(app, events);
        assertTrue(text("ENTENDIDO").performClick());
        layout();
        assertFalse(state(0).confirmed());
        complete(text("Nuevo título"));
    }

    @Test public void alCambiarDePerfilNoSeConfirmaUnaPantallaAntigua() {
        open();
        LazarilloStore.setElderId(app, "otro");
        assertTrue(text("ENTENDIDO").performClick());
        assertFalse(state(0).confirmed());
        assertTrue(screen.isFinishing());
    }

    @Test public void dosCopiasIdenticasCompartenTarjetaPeroOtroLugarNo() {
        events.get(1).title = events.get(0).title;
        events.get(2).title = events.get(0).title;
        events.get(2).place = "Centro de la Plaza";
        open();
        visible(text("1 DE 3"));
        assertTrue(state(0).seen());
        assertTrue(state(1).seen());
        assertFalse(state(2).seen());
        tap("ENTENDIDO");
        assertTrue(state(0).confirmed());
        assertTrue(state(1).confirmed());
        assertFalse(state(2).confirmed());
        visible(text("Centro de la Plaza"));
        visible(text("1 DE 2"));
    }

    @Test public void hastaLaUltimaSinQueUnBotonAntiguoConfirmeLaSiguiente() {
        open();
        TextView previous = text("ENTENDIDO");
        tap("ENTENDIDO");
        assertTrue(previous.performClick());
        assertFalse(state(1).confirmed());
        for (int i = 1; i < events.size(); i++) {
            visible(text(events.get(i).title));
            tap("ENTENDIDO");
            assertTrue(state(i).confirmed());
        }
        assertTrue(screen.isFinishing());
    }

    private void sync() {
        AgendaStore.saveEvents(app, events);
        app.sendBroadcast(new Intent(FamilySyncClient.ACTION_SYNCED).setPackage(app.getPackageName()));
        layout();
    }

    @Test public void sincronizarConservaElFocoSiNadaCambiaYSustituyeLaCitaBorrada() {
        open();
        tap("SIGUIENTE");
        TextView button = text("ENTENDIDO");
        sync();
        assertSame(button, text("ENTENDIDO"));
        AgendaRules.Event removed = events.remove(1);
        sync();
        visible(text(events.get(1).title));
        assertTrue(button.performClick());
        assertFalse(AgendaStore.ackState(app, removed.id + "|" + removed.dateIso).confirmed());
        assertFalse(state(1).confirmed());
        AgendaStore.disableAndClear(app);
        app.sendBroadcast(new Intent(FamilySyncClient.ACTION_SYNCED).setPackage(app.getPackageName()));
        layout();
        assertTrue(screen.isFinishing());
    }

    @Test public void soloLaCitaEnPantallaSuenaYRepetirNoGastaOtroIntento() {
        events.get(0).title = "Concierto";
        events.get(1).title = "Reunión";
        events.get(2).title = "Partido";
        LazarilloStore.setTemporaryQuietMinutes(app, 0);
        app.getSystemService(AudioManager.class).setRingerMode(AudioManager.RINGER_MODE_NORMAL);
        ShadowTextToSpeech.addLanguageAvailability(new Locale("es", "ES"));
        open();
        TextToSpeech engine = ShadowTextToSpeech.getLastTextToSpeechInstance();
        assertNotNull(engine);
        ShadowTextToSpeech speech = org.robolectric.Shadows.shadowOf(engine);
        try {
            speech.getOnInitListener().onInit(TextToSpeech.SUCCESS);
            layout();
            assertTrue(speech.getLastSpokenText().contains("Concierto"));
            assertFalse(speech.getLastSpokenText().contains("Reunión"));
            assertEquals(1, state(0).attempts);
            assertEquals(0, state(1).attempts);
            tap("REPÍTELO");
            assertEquals(1, state(0).attempts);
            tap("SIGUIENTE");
            assertTrue(speech.getLastSpokenText().contains("Reunión"));
            assertEquals(1, state(1).attempts);
            assertEquals(0, state(2).attempts);

            // El texto de la tercera tarjeta llega al TTS, pero el perfil
            // cambia antes de procesar el callback de fin de la locución.
            assertTrue(text("SIGUIENTE").performClick());
            assertTrue(speech.getLastSpokenText().contains("Partido"));
            LazarilloStore.setElderId(app, "otro");
            layout();
            assertEquals(0, state(2).attempts);
            assertTrue(state(2).spokenAt.isEmpty());
        } finally {
            VoiceSpeaker.stop();
            // Suelta el motor simulado: otras clases usan el mismo VoiceSpeaker.
            speech.getOnInitListener().onInit(TextToSpeech.ERROR);
        }
    }

    @Test public void losAvisosNoOcultanElRestoDeLaAgendaNiPermitenConfirmarConsultas() {
        events.get(2).remindSameDay = false;
        events.get(3).remindSameDay = false;
        open();
        visible(text("1 DE 4"));
        tap("SIGUIENTE");
        tap("SIGUIENTE");
        visible(text(events.get(2).title));
        ArrayList<View> buttons = new ArrayList<>();
        root.findViewsWithText(buttons, "ENTENDIDO", View.FIND_VIEWS_WITH_TEXT);
        assertTrue(buttons.isEmpty());
        tap("ANTERIOR");
        tap("ENTENDIDO");
        visible(text(events.get(0).title));
        assertTrue(state(1).confirmed());
        assertFalse(state(0).confirmed());
        assertFalse(state(2).seen());
        assertFalse(state(2).confirmed());
        assertEquals(2, AgendaStore.ackQueue(app).length());
    }

    @Test public void consultarUnaCitaSinAvisoNoEsConfirmarla() {
        for (AgendaRules.Event event : events) event.remindSameDay = false;
        open();
        tap("SIGUIENTE");
        ArrayList<View> buttons = new ArrayList<>();
        root.findViewsWithText(buttons, "ENTENDIDO", View.FIND_VIEWS_WITH_TEXT);
        assertTrue(buttons.isEmpty());
        assertEquals(0, AgendaStore.ackQueue(app).length());
    }
}
