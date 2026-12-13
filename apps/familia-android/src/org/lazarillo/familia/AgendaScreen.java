/*
 * Adaptado de AbueloOS (htsecurity/movil-abuelos) v0.3.0, commit 0f4425b,
 * bajo licencia MIT. Copyright (c) 2026 AbueloOS contributors.
 * Ver NOTICE y LICENSES/AbueloOS-MIT.txt. Adaptado a LazarilloOs: la agenda
 * vive en la nube con RLS (migración 023, docs/AGENDA.md); sin sesión de
 * familia no hay agenda y nada se inventa en local.
 */
package org.lazarillo.familia;

import android.app.DatePickerDialog;
import android.app.TimePickerDialog;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * Pestaña «Agenda»: citas, cumpleaños y visitas que la familia apunta para
 * su mayor. Su móvil le avisa la víspera y el mismo día (contrato
 * docs/AGENDA.md §7, en el móvil); aquí se crean, se cambian y se borran
 * (tombstone) y se ve si lo ha confirmado, sin inferirlo nunca.
 */
final class AgendaScreen {
    private AgendaScreen() {}

    private static Ui.Sheet openSheet;

    static void closeEditor() {
        Ui.Sheet sheet = openSheet;
        openSheet = null;
        if (sheet != null) {
            try {
                sheet.dialog.dismiss();
            } catch (RuntimeException ignored) {
                // the window is already gone
            }
        }
    }

    static View build(MainActivity a) {
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        LinearLayout page = Ui.page(a);
        if (e == null || store.elders().isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_clock, "Sin mayores",
                    "Cuando la nube tenga a alguien dado de alta podrás apuntarle sus citas.",
                    null, null));
            page.addView(card);
            return Ui.scroll(a, page);
        }

        LinearLayout intro = Ui.card(a);
        intro.addView(Ui.cardHeader(a, "Su agenda",
                "Citas, cumpleaños y visitas. Su móvil le avisa la víspera y el mismo día, "
                        + "en pantalla y en voz alta, y le pide que confirme que lo ha entendido.",
                R.drawable.ic_clock, Ui.PHOTOS_BLUE));
        page.addView(intro);

        boolean canWrite = store.isCloudConfigured() && !e.isSample;
        if (!store.isCloudConfigured()) {
            page.addView(noteCard(a, "Conecta la nube para usar la agenda",
                    "Las citas viven en la nube de la familia: sin conexión no se apuntan "
                            + "en este móvil, porque su móvil no las vería."));
            return Ui.scroll(a, page);
        }
        if (e.isSample) {
            page.addView(noteCard(a, "Datos de ejemplo",
                    "Cuando conectes la nube y aparezca tu mayor de verdad, aquí apuntarás sus citas."));
            return Ui.scroll(a, page);
        }

        String status = store.agendaStatus();
        if ("unavailable".equals(status)) {
            page.addView(noteCard(a, "La agenda aún no está en esta nube",
                    "Falta aplicar la migración 023 (elder_events). Hasta entonces no se "
                            + "pueden apuntar citas."));
            return Ui.scroll(a, page);
        }
        if ("error".equals(status)) {
            page.addView(noteCard(a, "No se pudo leer la agenda",
                    "Se enseña lo último que se leyó. Desliza o pulsa Actualizar en Estado "
                            + "para volver a intentarlo."));
        } else if (!"loaded".equals(status)) {
            page.addView(noteCard(a, "Leyendo su agenda…", "Esperando la sincronización."));
        }

        String today = Models.todayString();
        List<AgendaCore.Event> events = store.agendaEventsFor(e.id);
        if (events.isEmpty() && "loaded".equals(status)) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_clock, "Sin citas apuntadas",
                    "Apunta la primera: el médico, un cumpleaños, una visita…",
                    "Añadir cita", v -> openEditor(a, e, null)));
            page.addView(card);
        } else {
            for (AgendaCore.Event event : events) {
                page.addView(eventCard(a, store, e, event, today));
            }
            TextView foot = Ui.footer(a,
                    "Solo un admin de la familia puede cambiar la agenda; si tu cuenta es de "
                            + "solo lectura, la nube rechazará el cambio y te lo diremos.");
            foot.setPadding(Ui.dp(a, 16), Ui.dp(a, 4), Ui.dp(a, 16), Ui.dp(a, 4));
            page.addView(foot);
        }

        View scroll = Ui.scroll(a, page);
        if (canWrite && "loaded".equals(status)) {
            return Ui.withFloatingButton(a, (android.widget.ScrollView) scroll,
                    "Añadir cita", v -> openEditor(a, e, null));
        }
        return scroll;
    }

    private static View noteCard(MainActivity a, String title, String message) {
        LinearLayout card = Ui.tintedCard(a, Ui.ORANGE);
        card.addView(Ui.title(a, title));
        TextView m = Ui.caption(a, message);
        m.setPadding(0, Ui.dp(a, 4), 0, 0);
        card.addView(m);
        return card;
    }

    private static View eventCard(MainActivity a, FamilyStore store, Models.Elder elder,
                                  AgendaCore.Event event, String today) {
        LinearLayout card = Ui.card(a);
        card.addView(Ui.cardHeader(a, event.title,
                AgendaCore.whenLabel(event, today)
                        + (event.place == null || event.place.isEmpty() ? "" : " · " + event.place),
                R.drawable.ic_clock, Ui.PHOTOS_BLUE));
        String next = AgendaCore.nextOccurrenceIso(event, today);
        AgendaCore.Ack ack = next == null ? null : store.agendaAckFor(event.id, next);
        if (ack == null && next != null) {
            // La víspera de mañana ya puede tener ack de hoy.
            ack = store.agendaAckFor(event.id, today);
        }
        String status = AgendaCore.statusLabel(event, ack, store.agendaRefusalFor(event.id), today);
        TextView statusView = Ui.caption(a, status);
        statusView.setPadding(0, Ui.dp(a, 8), 0, 0);
        card.addView(statusView);

        LinearLayout actions = Ui.row(a);
        actions.setPadding(0, Ui.dp(a, 12), 0, 0);
        TextView edit = Ui.secondaryButton(a, "Cambiar", Ui.PHOTOS_BLUE,
                v -> openEditor(a, elder, event));
        actions.addView(edit, Ui.wrap());
        actions.addView(Ui.hspace(a, 10));
        TextView delete = Ui.secondaryButton(a, "Borrar", Ui.DANGER, v -> Ui.confirm(a,
                "Borrar «" + event.title + "»",
                "Dejará de avisarle. La cita borrada se conserva 30 días en la nube "
                        + "para que su móvil vea el borrado.",
                "Borrar", () -> store.deleteAgendaEvent(event)));
        actions.addView(delete, Ui.wrap());
        card.addView(actions, Ui.matchWrap());
        return card;
    }

    // ==========================================================================================
    // Editor

    private static void openEditor(MainActivity a, Models.Elder elder, AgendaCore.Event existing) {
        if (openSheet != null && openSheet.dialog.isShowing()) return;
        boolean isNew = existing == null;
        AgendaCore.Event draft = isNew ? new AgendaCore.Event() : existing.copy();
        if (isNew) {
            draft.elderId = elder.id;
            draft.dateIso = LocalDate.now().plusDays(1).toString();
            draft.timeHm = "10:00";
        }

        Ui.Sheet sheet = new Ui.Sheet(a, isNew ? "Nueva cita" : "Cambiar cita", "Guardar");
        openSheet = sheet;
        sheet.dialog.setOnDismissListener(d -> {
            if (openSheet == sheet) openSheet = null;
        });
        LinearLayout body = sheet.body();

        LinearLayout card = Ui.card(a, 0);
        EditText title = Ui.textField(a, "Qué es (p. ej. Médico de cabecera)", draft.title,
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        card.addView(Ui.labeledField(a, "Cita", title));
        card.addView(Ui.divider(a, 16));
        EditText place = Ui.textField(a, "Dónde (opcional)", draft.place,
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        card.addView(Ui.labeledField(a, "Lugar", place));
        body.addView(card);

        LinearLayout when = Ui.card(a);
        when.addView(Ui.cardHeader(a, "Cuándo", null, R.drawable.ic_clock, Ui.PHOTOS_BLUE));
        TextView dateButton = Ui.secondaryButton(a, dateLabel(draft.dateIso), Ui.PHOTOS_BLUE, null);
        TextView timeButton = Ui.secondaryButton(a,
                draft.timeHm == null ? "Todo el día" : "A las " + draft.timeHm, Ui.PHOTOS_BLUE, null);
        LinearLayout whenRow = Ui.row(a);
        whenRow.setPadding(0, Ui.dp(a, 12), 0, 0);
        whenRow.addView(dateButton, Ui.wrap());
        whenRow.addView(Ui.hspace(a, 10));
        whenRow.addView(timeButton, Ui.wrap());
        when.addView(whenRow, Ui.matchWrap());
        when.addView(Ui.switchRow(a, 0, Ui.PHOTOS_BLUE, "Todo el día", null,
                draft.timeHm == null, (button, checked) -> {
                    draft.timeHm = checked ? null : "10:00";
                    timeButton.setText(checked ? "Todo el día" : "A las " + draft.timeHm);
                    Ui.setEnabled(timeButton, !checked);
                }));
        Ui.setEnabled(timeButton, draft.timeHm != null);

        dateButton.setOnClickListener(v -> {
            LocalDate d = AgendaCore.parseDate(draft.dateIso);
            if (d == null) d = LocalDate.now();
            new DatePickerDialog(a, (picker, year, month, day) -> {
                draft.dateIso = LocalDate.of(year, month + 1, day).toString();
                dateButton.setText(dateLabel(draft.dateIso));
            }, d.getYear(), d.getMonthValue() - 1, d.getDayOfMonth()).show();
        });
        timeButton.setOnClickListener(v -> {
            int hour = 10, minute = 0;
            if (draft.timeHm != null && draft.timeHm.length() == 5) {
                hour = Integer.parseInt(draft.timeHm.substring(0, 2));
                minute = Integer.parseInt(draft.timeHm.substring(3, 5));
            }
            new TimePickerDialog(a, (picker, h, m) -> {
                draft.timeHm = String.format(Locale.ROOT, "%02d:%02d", h, m);
                timeButton.setText("A las " + draft.timeHm);
            }, hour, minute, true).show();
        });

        TextView repeatLabel = Ui.caption(a, "Se repite");
        repeatLabel.setPadding(0, Ui.dp(a, 14), 0, Ui.dp(a, 6));
        when.addView(repeatLabel);
        List<String> repeatLabels = Arrays.asList(AgendaCore.REPEAT_LABELS);
        LinearLayout repeatHost = Ui.vertical(a);
        when.addView(repeatHost);
        Runnable paintRepeat = () -> {
            repeatHost.removeAllViews();
            int selected = Math.max(0, Arrays.asList(AgendaCore.REPEATS).indexOf(draft.repeat));
            repeatHost.addView(Ui.chipRow(a, repeatLabels, repeatLabels.get(selected), picked -> {
                draft.repeat = AgendaCore.REPEATS[repeatLabels.indexOf(picked)];
            }));
        };
        paintRepeat.run();
        body.addView(when);

        LinearLayout notices = Ui.card(a);
        notices.addView(Ui.cardHeader(a, "Avisos en su móvil",
                "En pantalla y en voz alta; le pide confirmar que lo ha entendido.",
                R.drawable.ic_bell, Ui.ORANGE));
        notices.addView(Ui.switchRow(a, 0, Ui.ORANGE, "La víspera (20:00)", null,
                draft.remindDayBefore, (button, checked) -> draft.remindDayBefore = checked));
        notices.addView(Ui.switchRow(a, 0, Ui.ORANGE, "El mismo día", null,
                draft.remindSameDay, (button, checked) -> draft.remindSameDay = checked));
        TextView leadLabel = Ui.caption(a, "El aviso del día, antes de la hora");
        leadLabel.setPadding(0, Ui.dp(a, 14), 0, Ui.dp(a, 6));
        notices.addView(leadLabel);
        List<String> leadLabels = new ArrayList<>();
        for (int lead : AgendaCore.LEAD_CHOICES) {
            leadLabels.add(lead < 60 ? lead + " min" : (lead / 60) + " h");
        }
        LinearLayout leadHost = Ui.vertical(a);
        notices.addView(leadHost);
        Runnable paintLead = () -> {
            leadHost.removeAllViews();
            int selected = 2;
            for (int i = 0; i < AgendaCore.LEAD_CHOICES.length; i++) {
                if (AgendaCore.LEAD_CHOICES[i] == draft.leadMinutes) selected = i;
            }
            leadHost.addView(Ui.chipRow(a, leadLabels, leadLabels.get(selected), picked -> {
                draft.leadMinutes = AgendaCore.LEAD_CHOICES[leadLabels.indexOf(picked)];
            }));
        };
        paintLead.run();
        body.addView(notices);

        TextView problem = Ui.caption(a, "");
        problem.setTextColor(Ui.DANGER);
        problem.setPadding(Ui.dp(a, 16), Ui.dp(a, 4), Ui.dp(a, 16), Ui.dp(a, 4));
        body.addView(problem);
        TextView foot = Ui.footer(a,
                "Sin enlaces ni números de teléfono: su móvil los rechazaría para que un aviso "
                        + "no pueda ser una estafa. Máximo 40 letras en la cita y en el lugar.");
        foot.setPadding(Ui.dp(a, 16), Ui.dp(a, 4), Ui.dp(a, 16), Ui.dp(a, 4));
        body.addView(foot);

        Runnable validate = () -> {
            String why = AgendaCore.textProblem(title.getText().toString(), place.getText().toString());
            problem.setText(why == null ? "" : why);
            problem.setVisibility(why == null ? View.GONE : View.VISIBLE);
            sheet.setConfirmEnabled(why == null);
        };
        TextWatcher watcher = new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) { validate.run(); }
        };
        title.addTextChangedListener(watcher);
        place.addTextChangedListener(watcher);
        validate.run();

        sheet.setOnConfirm(() -> {
            draft.title = title.getText().toString().trim();
            draft.place = place.getText().toString().trim();
            String why = AgendaCore.textProblem(draft.title, draft.place);
            if (why != null) {
                problem.setText(why);
                problem.setVisibility(View.VISIBLE);
                return;
            }
            a.store().saveAgendaEvent(draft, isNew);
            sheet.dismiss();
        });
        sheet.show();
    }

    private static String dateLabel(String dateIso) {
        LocalDate d = AgendaCore.parseDate(dateIso);
        if (d == null) return "Elegir día";
        return d.format(java.time.format.DateTimeFormatter.ofPattern(
                "EEEE d MMM yyyy", new Locale("es", "ES")));
    }
}
