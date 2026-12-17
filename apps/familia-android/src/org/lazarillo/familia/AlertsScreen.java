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

    static View build(MainActivity a, String notifiedElder, long notifiedMessage) {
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
        if (notifiedElder != null && (e.isSample || !e.id.equals(notifiedElder))) {
            // No atribuir el aviso al perfil que por casualidad esté seleccionado.
            LinearLayout missing = Ui.card(a);
            missing.addView(Ui.emptyState(a, R.drawable.ic_bell, "Perfil no disponible",
                    "El perfil de esta notificación no está disponible en este móvil.",
                    "Ver avisos de " + e.name, v -> a.selectTab(MainActivity.TAB_ALERTS)));
            page.addView(missing);
            return Ui.scroll(a, page);
        }
        List<AlertsCore.AlertMsg> msgs = store.alertMessagesFor(e.id);
        // Solo se destaca la fila que originó el toque y que pertenece al perfil.
        // No se reconstruye el contenido de una notificación a partir del Intent.
        AlertsCore.AlertMsg selected = null;
        if (notifiedMessage > 0) {
            for (AlertsCore.AlertMsg msg : msgs) {
                if (msg.messageId == notifiedMessage) {
                    selected = msg;
                    break;
                }
            }
        }

        LinearLayout card = Ui.card(a);
        card.addView(Ui.cardHeader(a, "Avisos de " + e.name,
                selected != null ? "Desde la notificación" : null,
                R.drawable.ic_bell, Ui.PHOTOS_BLUE));

        boolean current = store.hasCurrentAlerts(e.id);
        if (msgs.isEmpty()) {
            TextView empty = Ui.caption(a, current
                    ? "No hay avisos de este perfil en la última lista recibida."
                    : "Sin datos de avisos en este móvil. No se ha podido comprobar si hay novedades.");
            empty.setPadding(0, Ui.dp(a, 8), 0, 0);
            card.addView(empty);
        } else {
            if (!current) {
                card.addView(Ui.caption(a, "Copia guardada. No se han podido comprobar "
                        + "avisos nuevos ni respuestas."));
            }
            if (notifiedMessage > 0 && selected == null) {
                card.addView(Ui.caption(a, "El aviso de la notificación no está en esta lista."));
            }
            String currentUserId = store.authUserId();
            if (selected != null) {
                card.addView(row(a, selected, currentUserId));
                msgs.remove(selected);
                if (!msgs.isEmpty()) card.addView(Ui.title(a, "Otros avisos"));
            }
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
        String level = "CRITICO".equals(m.nivel) ? "CRÍTICO" : m.nivel;
        TextView badge = Ui.text(a, level, 12, 0xFFFFFFFF, true);
        badge.setTypeface(Typeface.DEFAULT_BOLD);
        badge.setPadding(Ui.dp(a, 8), Ui.dp(a, 2), Ui.dp(a, 8), Ui.dp(a, 2));
        badge.setBackground(Ui.rounded(nivelColor(m.nivel), Ui.dp(a, 10)));
        head.addView(badge);
        String date = AlertsCore.fechaCorta(m.occurredAt);
        TextView when = Ui.caption(a, date);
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
            // Dos columnas como máximo: la última respuesta no puede quedar
            // fuera de la tarjeta al ampliar el texto en un móvil estrecho.
            actions(a, col,
                    Ui.secondaryButton(a, "Me encargo", Ui.ACCENT, v -> a.store().acknowledgeAlert(m, false)),
                    Ui.secondaryButton(a, "Resolver", Ui.CALL_GREEN, v -> a.store().acknowledgeAlert(m, true)));
            actions(a, col,
                    Ui.secondaryButton(a, "Voy yo", Ui.CALL_GREEN, v -> a.store().confirmAlert(m, "voy")),
                    Ui.secondaryButton(a, "Llamo yo", Ui.ACCENT, v -> a.store().confirmAlert(m, "llamo")));
            actions(a, col,
                    Ui.secondaryButton(a, "No puedo", Ui.RADIO_WARM, v -> a.store().confirmAlert(m, "no_puedo")));
        }
        // TalkBack: el aviso entero se lee de una vez, nivel en texto (nunca
        // solo color) y estado de confirmación incluido.
        String descripcion = "Aviso " + level + (date.isEmpty() ? "" : ", " + date) + ". " + m.texto;
        if (!estado.isEmpty()) descripcion += ". " + estado + ".";
        else if (m.pendingAck()) descripcion += ". Sin confirmar. Confirma si vas tú.";
        col.setContentDescription(descripcion);
        return col;
    }

    private static void actions(MainActivity a, LinearLayout col, TextView... buttons) {
        LinearLayout group = Ui.row(a);
        group.setPadding(0, Ui.dp(a, 8), 0, 0);
        for (TextView button : buttons) {
            if (group.getChildCount() != 0) group.addView(Ui.hspace(a, 8));
            button.setMinHeight(Ui.dp(a, 48));
            button.setPadding(Ui.dp(a, 6), Ui.dp(a, 8), Ui.dp(a, 6), Ui.dp(a, 8));
            group.addView(button, Ui.weight1());
        }
        col.addView(group, Ui.matchWrap());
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
