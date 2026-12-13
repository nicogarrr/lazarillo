package org.lazarillo.familia;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.util.ArrayList;
import java.util.List;

/**
 * Pestaña Agenda y tarjeta de volumen pintadas (Robolectric, sin dispositivo):
 * con datos de ejemplo la agenda explica que hace falta la nube (no inventa
 * citas) y la tarjeta de volumen se pinta con suelos y guardar deshabilitado
 * sin cambios, aunque el flag siga apagado en la pestaña Estado.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class AgendaUiTest {

    private static List<String> texts(View v) {
        List<String> out = new ArrayList<>();
        collect(v, out);
        return out;
    }

    private static void collect(View v, List<String> out) {
        if (v instanceof TextView) {
            CharSequence t = ((TextView) v).getText();
            if (t != null && t.length() > 0) out.add(t.toString());
        }
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) collect(g.getChildAt(i), out);
        }
    }

    private static boolean shows(View v, String s) {
        for (String t : texts(v)) if (t.contains(s)) return true;
        return false;
    }

    @Test
    public void agendaTabExistsAndExplainsSampleData() {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        assertTrue("pestaña Agenda en la barra", shows(a.getWindow().getDecorView(), "Agenda"));
        View agenda = AgendaScreen.build(a);
        assertTrue(shows(agenda, "Su agenda"));
        assertTrue("sin nube no se inventan citas",
                shows(agenda, "Conecta la nube") || shows(agenda, "Datos de ejemplo"));
        assertFalse(shows(agenda, "Añadir cita"));
    }

    @Test
    public void pendingCardSaysNotYetInCloud() {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        AgendaCore.Event e = new AgendaCore.Event();
        e.id = AgendaCore.bindId("demo", "6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b");
        e.elderId = "demo";
        e.title = "Médico";
        e.dateIso = "2026-12-20";
        e.timeHm = "10:00";
        List<AgendaQueue.Op> queue = new ArrayList<>();
        AgendaQueue.enqueueSave(queue, e, true, 1_000L, 0L,
                java.util.Collections.emptyList(), "op1");
        View card = AgendaScreen.pendingCard(a, queue, () -> {}, op -> {}, op -> {});
        assertTrue(shows(card, "pendiente de enviar"));
        assertTrue("no finge guardado", shows(card, "aún no está en la nube"));
        assertTrue(shows(card, "su móvil no los ve"));
        assertTrue(shows(card, "Enviar ahora"));
        assertTrue(shows(card, "Descartar"));
        assertFalse(shows(card, "Cita apuntada"));
    }

    @Test
    public void volumeCardPaintsGroupsFloorsAndDisabledSave() {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        View card = StatusScreen.volumeCard(a, store, e);
        assertTrue(shows(card, "Volumen mínimo"));
        assertTrue(shows(card, "Timbre y avisos"));
        assertTrue(shows(card, "Llamadas"));
        assertTrue(shows(card, "Radio y voz"));
        assertTrue(shows(card, "mínimo 100 %"));
        assertTrue("suelo explicado", shows(card, "no puede bajar del 50 %"));
        assertTrue(shows(card, "Guardar volumen mínimo"));
        // Con el flag apagado, la pestaña Estado no la enseña.
        assertFalse(RemoteVolumeCard.ENABLED);
        assertFalse(shows(StatusScreen.build(a), "Guardar volumen mínimo"));
    }
}
