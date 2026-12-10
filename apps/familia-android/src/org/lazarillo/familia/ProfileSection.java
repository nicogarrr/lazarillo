package org.lazarillo.familia;

import android.app.AlertDialog;
import android.text.InputType;
import android.view.Gravity;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.HashMap;
import java.util.Map;

/**
 * "Perfil del móvil" (diseño v2.5, §3 y §5): el perfil se elige UNA VEZ en el
 * alta (asistente de 4 preguntas que sugiere, la persona confirma o cambia, con
 * consentimiento del titular) y después solo se cambia desde aquí, con
 * confirmación. El mayor no puede cambiarlo desde su móvil y la app no vuelve
 * a preguntar una vez elegido (profile_chosen_at no nulo).
 */
final class ProfileSection {
    private ProfileSection() {}

    /** Respuestas del asistente en curso, por mayor. Se pierden al cerrar la app; no pasa nada. */
    private static final class Assistant {
        int vision = -1;
        int tech = -1;
        int lists = -1;
        int age;
    }

    private static final Map<String, Assistant> assistants = new HashMap<>();

    static void addTo(MainActivity a, LinearLayout page, Models.Elder e, String elderId) {
        LinearLayout card = Ui.card(a, 0);
        if (e.profileChosenAt == 0) {
            buildAssistant(a, card, e, elderId);
            section(a, page, "Perfil de su móvil (se elige una vez)", card,
                    "El perfil solo cambia lo que " + e.name + " ve y toca: el botón AYUDA, los"
                            + " avisos a la familia y la marca de simulado funcionan igual en los tres.");
        } else {
            buildChosen(a, card, e, elderId);
            section(a, page, "Perfil de su móvil", card,
                    "Solo la familia puede cambiarlo. El cambio llega a su móvil en la próxima"
                            + " sincronización, sin que los botones salten bajo su dedo.");
        }
    }

    // ------------------------------------------------------------------------------------------
    // Alta: asistente de 4 preguntas + sugerencia + confirmación con consentimiento
    // ------------------------------------------------------------------------------------------

    private static void buildAssistant(MainActivity a, LinearLayout card, Models.Elder e, String elderId) {
        Assistant st = assistants.get(elderId);
        if (st == null) {
            st = new Assistant();
            assistants.put(elderId, st);
        }
        final Assistant state = st;

        card.addView(Ui.body(a, "Cuatro preguntas sobre " + e.name + " para sugerir el perfil"
                + " más sencillo que le sirva. La edad es opcional; después puedes elegir otro."));

        card.addView(question(a, "¿Ve bien la pantalla sin gafas?", ProfileSuggest.VISION,
                state.vision, i -> { state.vision = i; a.rebuild(); }));
        card.addView(question(a, "¿Ha usado WhatsApp o la cámara del móvil?", ProfileSuggest.TECH,
                state.tech, i -> { state.tech = i; a.rebuild(); }));
        card.addView(question(a, "¿Se maneja con listas y deslizar el dedo?", ProfileSuggest.LISTS,
                state.lists, i -> { state.lists = i; a.rebuild(); }));

        // Se actualiza en el sitio al teclear la edad: no se reconstruye la
        // pantalla (el foco y el botón no se pierden a mitad del toque).
        final Runnable[] updateSuggestion = new Runnable[1];
        EditText age = Ui.textField(a, "Edad (opcional)", state.age > 0 ? String.valueOf(state.age) : "",
                InputType.TYPE_CLASS_NUMBER);
        age.addTextChangedListener(PhoneScreen.watcher(text -> {
            try {
                state.age = Integer.parseInt(text.trim());
            } catch (RuntimeException ignored) {
                state.age = 0;
            }
            if (updateSuggestion[0] != null) updateSuggestion[0].run();
        }));
        card.addView(Ui.labeledField(a, "Su edad (opcional; solo orienta, no decide)", age));

        // La edad NO es requisito para terminar el alta: el diseño dice que solo
        // orienta. Antes, sin edad no aparecía ninguna sugerencia y el asistente
        // se quedaba sin salida si la familia no la sabía.
        if (state.vision >= 0 && state.tech >= 0 && state.lists >= 0) {
            card.addView(Ui.vspace(a, 12));
            TextView sug = Ui.title(a, "");
            sug.setGravity(Gravity.CENTER_HORIZONTAL);
            card.addView(sug);
            TextView why = Ui.caption(a, "");
            why.setGravity(Gravity.CENTER_HORIZONTAL);
            card.addView(why);
            card.addView(Ui.vspace(a, 8));
            TextView use = Ui.primaryButton(a, "", Ui.ACCENT, v -> {
                // Se recalcula al pulsar: si la edad cambió, manda la actual.
                String profile = ProfileSuggest.suggest(state.vision, state.tech, state.lists,
                        Math.max(0, state.age));
                confirmFirstChoice(a, e, elderId, profile);
            });
            card.addView(use);
            card.addView(Ui.secondaryButton(a, "Elegir otro perfil", Ui.ACCENT,
                    v -> pickOther(a, e, elderId, true)));
            updateSuggestion[0] = () -> {
                String profile = ProfileSuggest.suggest(state.vision, state.tech, state.lists,
                        Math.max(0, state.age));
                sug.setText("Sugerimos: " + ProfileSuggest.displayName(profile));
                why.setText(ProfileSuggest.description(profile));
                use.setText("Usar " + ProfileSuggest.displayName(profile));
            };
            updateSuggestion[0].run();
        }
    }

    private interface Pick {
        void pick(int i);
    }

    /** Una pregunta con sus 2-3 botones grandes; el elegido queda marcado. */
    private static LinearLayout question(MainActivity a, String text, String[] options,
                                         int selected, Pick pick) {
        LinearLayout box = Ui.vertical(a);
        box.addView(Ui.vspace(a, 10));
        box.addView(Ui.body(a, text));
        LinearLayout row = Ui.row(a);
        for (int i = 0; i < options.length; i++) {
            final int idx = i;
            TextView b = i == selected
                    ? Ui.primaryButton(a, options[i], Ui.ACCENT, v -> pick.pick(idx))
                    : Ui.secondaryButton(a, options[i], Ui.ACCENT, v -> pick.pick(idx));
            LinearLayout.LayoutParams lp = Ui.weight1();
            lp.rightMargin = Ui.dp(a, 6);
            row.addView(b, lp);
        }
        box.addView(row, Ui.matchWrap());
        return box;
    }

    /** Primera elección (alta): confirma con el consentimiento del titular (diseño v2.5 §6). */
    private static void confirmFirstChoice(MainActivity a, Models.Elder e, String elderId, String profile) {
        new AlertDialog.Builder(a)
                .setTitle("Perfil " + ProfileSuggest.displayName(profile))
                .setMessage(ProfileSuggest.description(profile)
                        + "\n\nConfirmas que " + e.name + " (el titular) está de acuerdo: la familia"
                        + " verá su bienestar, su batería y su último contacto, y que eliges este"
                        + " perfil por él. No se volverá a preguntar; después solo lo cambia la"
                        + " familia desde esta app.")
                .setPositiveButton("Confirmar", (d, w) -> {
                    assistants.remove(elderId);
                    a.store().chooseProfile(elderId, profile, true);
                })
                .setNegativeButton("Atrás", null)
                .show();
    }

    private static void pickOther(MainActivity a, Models.Elder e, String elderId, boolean firstChoice) {
        String[] names = {"Esencial", "Medio", "Avanzado"};
        String[] keys = {ProfileSuggest.ESENCIAL, ProfileSuggest.MEDIO, ProfileSuggest.AVANZADO};
        new AlertDialog.Builder(a)
                .setTitle("Elegir perfil")
                .setItems(names, (d, which) -> {
                    if (firstChoice) {
                        confirmFirstChoice(a, e, elderId, keys[which]);
                    } else {
                        confirmChange(a, e, elderId, keys[which]);
                    }
                })
                .setNegativeButton("Atrás", null)
                .show();
    }

    // ------------------------------------------------------------------------------------------
    // Ya elegido: estado + cambio con confirmación
    // ------------------------------------------------------------------------------------------

    private static void buildChosen(MainActivity a, LinearLayout card, Models.Elder e, String elderId) {
        TextView current = Ui.title(a, "Perfil actual: " + ProfileSuggest.displayName(e.profile));
        card.addView(current);
        card.addView(Ui.caption(a, ProfileSuggest.description(e.profile)));
        card.addView(Ui.vspace(a, 8));
        card.addView(Ui.secondaryButton(a, "Cambiar de perfil", Ui.ACCENT,
                v -> pickOther(a, e, elderId, false)));
    }

    private static void confirmChange(MainActivity a, Models.Elder e, String elderId, String profile) {
        if (profile.equals(e.profile)) return;
        new AlertDialog.Builder(a)
                .setTitle("Cambiar a " + ProfileSuggest.displayName(profile))
                .setMessage(ProfileSuggest.description(profile)
                        + "\n\nEl cambio llega al móvil de " + e.name + " en la próxima"
                        + " sincronización. " + e.name + " no puede cambiarlo desde su móvil.")
                .setPositiveButton("Cambiar", (d, w) -> a.store().chooseProfile(elderId, profile, false))
                .setNegativeButton("Atrás", null)
                .show();
    }

    /** Header, card y pie gris, igual que PhoneScreen.section (privado allí). */
    private static void section(MainActivity a, LinearLayout page, String header,
                                LinearLayout card, String footer) {
        page.addView(Ui.sectionHeader(a, header));
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) card.getLayoutParams();
        lp.bottomMargin = 0;
        page.addView(card, lp);
        TextView f = Ui.footer(a, footer);
        LinearLayout.LayoutParams flp = Ui.matchWrap();
        flp.bottomMargin = Ui.dp(a, 20);
        page.addView(f, flp);
    }
}
