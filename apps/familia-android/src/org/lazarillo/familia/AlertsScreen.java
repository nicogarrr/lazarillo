package org.lazarillo.familia;

import android.graphics.Typeface;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/**
 * Pestaña "Avisos": lo que el AlertEngine del móvil del mayor sube a
 * elder_alert_messages (migración 006): escudo anti-estafa, SOS, pulsera y
 * bienestar. Los textos llegan ya con la marca [Lazarillo SIMULADO]
 * mientras el canal real no esté autorizado, y se pintan tal cual: la
 * familia debe ver esa marca. Sin red aquí: los datos los trae
 * FamilyStore.refresh() y esta pantalla se reconstruye en cada cambio.
 */
final class AlertsScreen {
    private AlertsScreen() {}

    private static final int CRIT_RED = 0xFFB91C1C;

    static View build(MainActivity a) {
        FamilyStore store = a.store();
        LinearLayout page = Ui.page(a);

        if (store.elders().isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_bell, "Sin mayores",
                    "Cuando des de alta a un mayor y enlaces su móvil, aquí verás sus avisos.",
                    OnboardingCore.actionLabel(a.onboardingStep()),
                    v -> a.openOnboardingNext()));
            page.addView(card);
            return Ui.scroll(a, page);
        }

        Models.Elder e = store.currentElder();
        List<AlertsCore.AlertMsg> msgs = store.alertMessagesFor(e.id);

        LinearLayout card = Ui.card(a);
        card.addView(Ui.cardHeader(a, "Avisos de " + e.name,
                "Escudo anti-estafa, botón AYUDA, pulsera y bienestar. Lo más nuevo primero.",
                R.drawable.ic_bell, Ui.PHOTOS_BLUE));

        if (msgs.isEmpty()) {
            TextView empty = Ui.caption(a,
                    "Sin avisos todavía. Cuando su móvil bloquee algo sospechoso o pida ayuda,"
                            + " aparecerá aquí.");
            empty.setPadding(0, Ui.dp(a, 8), 0, 0);
            card.addView(empty);
        } else {
            String currentUserId = store.authUserId();
            for (int i = 0; i < msgs.size(); i++) {
                if (i > 0) card.addView(Ui.divider(a, 0));
                card.addView(row(a, msgs.get(i), currentUserId));
            }
        }
        page.addView(card);

        TextView foot = Ui.footer(a,
                "Los textos llevan la marca [Lazarillo SIMULADO] mientras el canal de aviso"
                        + " real no esté autorizado: el aviso lo genera su móvil y llega por la nube.");
        page.addView(foot, Ui.matchWrap());
        return Ui.scroll(a, page);
    }

    private static View row(MainActivity a, AlertsCore.AlertMsg m, String currentUserId) {
        LinearLayout col = Ui.vertical(a);
        col.setPadding(0, Ui.dp(a, 10), 0, Ui.dp(a, 10));

        LinearLayout head = Ui.row(a);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView badge = Ui.text(a, m.nivel, 11, 0xFFFFFFFF, true);
        badge.setTypeface(Typeface.DEFAULT_BOLD);
        badge.setPadding(Ui.dp(a, 8), Ui.dp(a, 2), Ui.dp(a, 8), Ui.dp(a, 2));
        badge.setBackground(Ui.rounded(nivelColor(m.nivel), Ui.dp(a, 10)));
        head.addView(badge);
        TextView when = Ui.caption(a, AlertsCore.fechaCorta(m.occurredAt));
        when.setPadding(Ui.dp(a, 10), 0, 0, 0);
        head.addView(when);
        col.addView(head);

        TextView body = Ui.text(a, m.texto, 15, Ui.TEXT, false);
        body.setPadding(0, Ui.dp(a, 6), 0, 0);
        col.addView(body);

        String estado = AlertsCore.estadoTexto(m, currentUserId);
        if (!estado.isEmpty()) {
            TextView status = Ui.caption(a, estado);
            status.setPadding(0, Ui.dp(a, 6), 0, 0);
            col.addView(status);
        }

        if (m.pendingAck()) {
            LinearLayout actions = Ui.row(a);
            actions.setPadding(0, Ui.dp(a, 8), 0, 0);
            TextView ack = Ui.secondaryButton(a, "Me encargo", Ui.ACCENT,
                    v -> a.store().acknowledgeAlert(m, false));
            actions.addView(ack);
            TextView resolve = Ui.secondaryButton(a, "Resolver", Ui.CALL_GREEN,
                    v -> a.store().acknowledgeAlert(m, true));
            LinearLayout.LayoutParams rlp = Ui.wrap();
            rlp.leftMargin = Ui.dp(a, 8);
            actions.addView(resolve, rlp);
            col.addView(actions);

            // Confirmaciones con significado (022): detienen o aceleran el
            // escalado. Texto llano: qué se espera de ti, sin siglas.
            LinearLayout confirm = Ui.row(a);
            confirm.setPadding(0, Ui.dp(a, 8), 0, 0);
            TextView voy = Ui.secondaryButton(a, "Voy yo", Ui.CALL_GREEN,
                    v -> a.store().confirmAlert(m, "voy"));
            confirm.addView(voy);
            TextView llamo = Ui.secondaryButton(a, "Llamo yo", Ui.ACCENT,
                    v -> a.store().confirmAlert(m, "llamo"));
            LinearLayout.LayoutParams llp = Ui.wrap();
            llp.leftMargin = Ui.dp(a, 8);
            confirm.addView(llamo, llp);
            TextView noPuedo = Ui.secondaryButton(a, "No puedo", Ui.MORE_APPS_GRAY,
                    v -> a.store().confirmAlert(m, "no_puedo"));
            LinearLayout.LayoutParams nlp = Ui.wrap();
            nlp.leftMargin = Ui.dp(a, 8);
            confirm.addView(noPuedo, nlp);
            col.addView(confirm);
        }
        // TalkBack: el aviso entero se lee de una vez, nivel en texto (nunca
        // solo color) y estado de confirmación incluido.
        String descripcion = "Aviso " + m.nivel + ". " + m.texto
                + (estado.isEmpty() ? ". Sin confirmar. Confirma si vas tú."
                                    : ". " + estado + ".");
        col.setContentDescription(descripcion);
        return col;
    }

    private static int nivelColor(String nivel) {
        switch (AlertsCore.nivelRank(nivel)) {
            case 3: return CRIT_RED;
            case 2: return Ui.RADIO_WARM;
            case 1: return Ui.PHOTOS_BLUE;
            default: return Ui.MORE_APPS_GRAY;
        }
    }
}
