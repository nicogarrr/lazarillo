package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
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
 * Perfiles de simplificación (diseño v2.5): el asistente del alta sugiere un
 * perfil con 4 preguntas (la edad solo orienta) y la pestaña "Su móvil" muestra
 * el asistente mientras el perfil no se ha elegido (profile_chosen_at vacío).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class ProfileSuggestTest {

    @Test
    public void suggestMatchesDesignTable() {
        // Soltura alta y < 85: Avanzado.
        assertEquals(ProfileSuggest.AVANZADO, ProfileSuggest.suggest(0, 0, 0, 70));
        // Soltura media: Medio.
        assertEquals(ProfileSuggest.MEDIO, ProfileSuggest.suggest(1, 1, 1, 75));
        assertEquals(ProfileSuggest.MEDIO, ProfileSuggest.suggest(1, 1, 0, 60));
        // Poca destreza: Esencial.
        assertEquals(ProfileSuggest.ESENCIAL, ProfileSuggest.suggest(2, 1, 2, 72));
        assertEquals(ProfileSuggest.ESENCIAL, ProfileSuggest.suggest(2, 2, 2, 65));
        // Nunca WhatsApp/cámara Y no se maneja con listas: Esencial aunque vea bien.
        assertEquals(ProfileSuggest.ESENCIAL, ProfileSuggest.suggest(0, 2, 2, 55));
        // La edad orienta: con 85+ no se sugiere Avanzado.
        assertEquals(ProfileSuggest.MEDIO, ProfileSuggest.suggest(0, 0, 0, 90));
        // ...pero no decide sola: mayor de 85 con poca soltura sigue en Esencial.
        assertEquals(ProfileSuggest.ESENCIAL, ProfileSuggest.suggest(2, 2, 1, 90));
        // Sin edad (0) también sugiere: el alta no puede quedarse sin salida porque
        // la familia no sepa o no quiera escribir la edad.
        assertEquals(ProfileSuggest.AVANZADO, ProfileSuggest.suggest(0, 0, 0, 0));
        assertEquals(ProfileSuggest.MEDIO, ProfileSuggest.suggest(1, 1, 1, 0));
        assertEquals(ProfileSuggest.ESENCIAL, ProfileSuggest.suggest(2, 2, 2, 0));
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
        List<String> out = new ArrayList<>();
        collect(v, out);
        for (String t : out) if (t.contains(s)) return true;
        return false;
    }

    @Test
    public void phoneTabShowsAssistantWhileProfileUnchosen() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        // Los mayores de ejemplo aún no han elegido perfil (profile_chosen_at = 0).
        a.selectTab(MainActivity.TAB_PHONE);
        org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        View root = a.getWindow().getDecorView();
        assertTrue("asistente del alta", shows(root, "Cuatro preguntas"));
        assertTrue("primera pregunta", shows(root, "sin gafas"));
        assertTrue("AYUDA sigue en la vista previa", shows(root, "AYUDA"));
        Screenshot.capture(root, "perfiles-familia-asistente-alta");
    }

    @Test
    public void phoneTabShowsChosenProfileWithChangeButton() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        store.chooseProfile(e.id, "medio", true);
        a.selectTab(MainActivity.TAB_PHONE);
        org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        View root = a.getWindow().getDecorView();
        assertTrue("perfil actual visible", shows(root, "Perfil actual: Medio"));
        assertTrue("botón de cambio", shows(root, "Cambiar de perfil"));
        // El asistente ya no aparece una vez elegido.
        org.junit.Assert.assertFalse("sin asistente tras elegir", shows(root, "sin gafas"));
        Screenshot.capture(root, "perfiles-familia-perfil-elegido");
    }

    @Test
    public void tileOverrideMirrorsLegacyColumn() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        store.setProfileTileOverride(e.id, "bank", true);
        Models.Elder now = store.elder(e.id);
        org.junit.Assert.assertNotNull(now);
        assertTrue("override escrito", Models.tileVisible(now, "bank"));
        assertTrue("columna legacy reflejada", now.showBankTile);
        store.setProfileTileOverride(e.id, "bank", false);
        now = store.elder(e.id);
        org.junit.Assert.assertNotNull(now);
        org.junit.Assert.assertFalse(Models.tileVisible(now, "bank"));
        org.junit.Assert.assertFalse(now.showBankTile);
    }
}
