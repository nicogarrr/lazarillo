package org.lazarillo.familia;

import android.content.Context;
import android.content.Intent;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * "Conexión con los móviles": the Supabase address and public key (iPhone CloudSettingsView).
 * Status card, URL + key fields, "Guardar y comprobar", "Desconectar" and "Volver a los datos de
 * ejemplo". The key is only ever shown masked and is never logged or put in a toast.
 */
final class CloudSettingsDialog {
    private CloudSettingsDialog() {}

    /** Opens the full-screen settings sheet. */
    static void show(MainActivity a) {
        FamilyStore store = a.store();
        Ui.Sheet s = new Ui.Sheet(a, "Conexión con los móviles", null);
        s.setCancelLabel("Hecho");
        LinearLayout body = s.body();
        final boolean[] busy = {false};

        // ---- Status ------------------------------------------------------------------------
        LinearLayout statusCard = Ui.card(a);
        body.addView(statusCard);
        body.addView(Ui.footer(a, "La nube es el buzón entre esta app y los móviles de los mayores: aquí "
                + "dejas contactos, medicinas y ajustes, y su móvil los recoge cada "
                + FamilyStore.PHONE_SYNC_MINUTES + " minutos y deja su batería y ubicación."));

        // ---- Supabase ----------------------------------------------------------------------
        body.addView(Ui.sectionHeader(a, "Supabase"));
        LinearLayout form = Ui.card(a, 0);
        EditText url = Ui.textField(a, "https://xxxx.supabase.co", store.supabaseUrl(),
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        url.setSingleLine(true);
        url.setImeOptions(EditorInfo.IME_ACTION_NEXT);
        url.setContentDescription("Dirección de Supabase");
        form.addView(url);
        form.addView(Ui.divider(a, 16));
        EditText key = Ui.textField(a, "Clave pública (anon)", store.supabaseKey(),
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        key.setSingleLine(true);
        key.setImeOptions(EditorInfo.IME_ACTION_DONE);
        key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        key.setContentDescription("Clave pública de Supabase");
        form.addView(key);
        form.addView(Ui.divider(a, 16));
        EditText email = Ui.textField(a, "Tu email (login Supabase Auth)", store.authEmail(),
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        email.setSingleLine(true);
        email.setImeOptions(EditorInfo.IME_ACTION_NEXT);
        email.setContentDescription("Email de Supabase Auth");
        form.addView(email);
        form.addView(Ui.divider(a, 16));
        EditText password = Ui.textField(a, "Tu contraseña (en blanco: usa la guardada)", "",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        password.setSingleLine(true);
        password.setImeOptions(EditorInfo.IME_ACTION_DONE);
        password.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        password.setContentDescription("Contraseña de Supabase Auth");
        form.addView(password);
        form.addView(Ui.divider(a, 0));
        LinearLayout buttonBox = Ui.vertical(a);
        buttonBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView save = Ui.primaryButton(a, "Guardar y comprobar", Ui.ACCENT, null);
        buttonBox.addView(save, Ui.matchWrap());
        form.addView(buttonBox);
        body.addView(form);
        body.addView(Ui.footer(a, "La dirección y la clave están en Supabase, en Project Settings › API "
                + "(usa la clave pública, anon o publishable, nunca la secreta). El email y la contraseña "
                + "son tu usuario de Supabase Auth: desde la migración 004 la clave sola ya no lee ni "
                + "escribe nada. Déjalos vacíos solo con una nube antigua sin RLS. La contraseña no se "
                + "precarga: si la dejas en blanco se usa la guardada, salvo que cambies el email o la "
                + "dirección, que exigen escribirla de nuevo."));

        Runnable updateSave = () -> {
            CredentialsHelper.PasswordDecision decision = CredentialsHelper.resolvePassword(
                    trimmed(password), store.authPassword(),
                    trimmed(email), store.authEmail(),
                    trimmed(url), store.supabaseUrl());
            boolean passwordWithoutEmail = trimmed(email).isEmpty() && !trimmed(password).isEmpty();
            boolean ok = !busy[0] && !trimmed(url).isEmpty() && !trimmed(key).isEmpty()
                    && !passwordWithoutEmail && decision.ok;
            save.setText(busy[0] ? "Comprobando…" : "Guardar y comprobar");
            Ui.setEnabled(save, ok);
        };
        TextWatcher watcher = new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence t, int st, int c, int af) {}
            @Override public void onTextChanged(CharSequence t, int st, int b, int c) {}
            @Override public void afterTextChanged(Editable e) { updateSave.run(); }
        };
        url.addTextChangedListener(watcher);
        key.addTextChangedListener(watcher);
        email.addTextChangedListener(watcher);
        password.addTextChangedListener(watcher);

        Runnable doSave = () -> {
            if (busy[0] || trimmed(url).isEmpty() || trimmed(key).isEmpty()) return;
            CredentialsHelper.PasswordDecision decision = CredentialsHelper.resolvePassword(
                    trimmed(password), store.authPassword(),
                    trimmed(email), store.authEmail(),
                    trimmed(url), store.supabaseUrl());
            if (!decision.ok) {
                store.showToast("Escribe la contraseña: cambiaste el email o la dirección "
                        + "de la nube.", FamilyStore.TOAST_INFO);
                return;
            }
            if (trimmed(email).isEmpty() && !trimmed(password).isEmpty()) {
                store.showToast("Escribe también tu email.", FamilyStore.TOAST_INFO);
                return;
            }
            hideKeyboard(a, key);
            url.clearFocus();
            key.clearFocus();
            busy[0] = true;
            updateSave.run();
            store.saveCloudCredentials(trimmed(url), trimmed(key), trimmed(email), decision.password, () -> {
                busy[0] = false;
                if (!s.dialog.isShowing()) return;
                fillStatus(a, statusCard, store, false);
                // The store may have normalised the address (https://, no /rest/v1).
                String saved = store.supabaseUrl();
                if (saved != null && !saved.isEmpty() && !saved.equals(url.getText().toString())) url.setText(saved);
                updateSave.run();
            });
        };
        save.setOnClickListener(v -> doSave.run());
        key.setOnEditorActionListener((v, actionId, ev) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                doSave.run();
                return true;
            }
            return false;
        });

        // ---- Disconnect (only when configured) ---------------------------------------------
        View disconnect = Ui.destructiveRow(a, "Desconectar", v -> {
            store.disconnectCloud();
            url.setText("");
            key.setText("");
            email.setText("");
            password.setText("");
        });
        body.addView(disconnect);

        // ---- Back to the sample family -----------------------------------------------------
        body.addView(Ui.destructiveRow(a, "Volver a los datos de ejemplo", v ->
                Ui.confirm(a, "¿Borrar lo añadido en las pruebas?", null, "Borrar y volver al ejemplo",
                        store::resetToSample)));
        body.addView(Ui.footer(a, "Borra de esta app los contactos, medicinas, fotos y lugares que hayas "
                + "añadido en las pruebas."));

        // ---- Familia y LazarilloOS ---------------------------------------------------------
        body.addView(Ui.sectionHeader(a, "Familia y LazarilloOS"));
        LinearLayout linkCard = Ui.card(a, 0);
        LinearLayout linkBox = Ui.vertical(a);
        linkBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView openLink = Ui.primaryButton(a, "Crear familia, unirse con código o dar de alta a un mayor",
                Ui.ACCENT, null);
        linkBox.addView(openLink, Ui.matchWrap());
        linkCard.addView(linkBox);
        body.addView(linkCard);
        body.addView(Ui.footer(a, "Aquí se enlaza la familia con el LazarilloOS: crear la familia, "
                + "sumar a alguien con el código de invitación y dar de alta al mayor (su id va "
                + "en el .env del provisionado USB)."));
        openLink.setOnClickListener(v -> {
            s.dismiss();
            FamilyLinkDialog.show(a);
        });

        // ---- Paradas de bus (mejora F) -----------------------------------------------------
        body.addView(Ui.sectionHeader(a, "Paradas de bus"));
        LinearLayout busCard = Ui.card(a, 0);
        LinearLayout busBox = Ui.vertical(a);
        busBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView openBus = Ui.primaryButton(a, "Elegir las paradas de bus de la persona mayor",
                Ui.ACCENT, null);
        busBox.addView(openBus, Ui.matchWrap());
        busCard.addView(busBox);
        body.addView(busCard);
        body.addView(Ui.footer(a, "Hasta 4 paradas de EMTUSA (Gijón). Su LazarilloOS mostrará los "
                + "próximos buses en una ficha «BUS». Solo informa: no avisa de nada."));
        openBus.setOnClickListener(v -> {
            s.dismiss();
            BusStopsDialog.show(a);
        });

        // ---- Mis datos (GDPR) ---------------------------------------------------------------
        body.addView(Ui.sectionHeader(a, "Mis datos"));
        final boolean[] dataBusy = {false};
        LinearLayout dataCard = Ui.card(a, 0);
        LinearLayout dataBox = Ui.vertical(a);
        dataBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView export = Ui.secondaryButton(a, "Exportar mis datos", Ui.ACCENT, null);
        dataBox.addView(export, Ui.matchWrap());
        dataBox.addView(Ui.vspace(a, 8));
        TextView delete = Ui.secondaryButton(a, "Borrar mis datos", Ui.DANGER, null);
        dataBox.addView(delete, Ui.matchWrap());
        dataCard.addView(dataBox);
        body.addView(dataCard);
        body.addView(Ui.footer(a, "Exportar genera una copia JSON de tus datos y abre el menú para "
                + "guardarla o compartirla. Borrar elimina tus datos y tu pertenencia a la familia "
                + "en la nube; si la función account-delete está desplegada, también la cuenta de "
                + "acceso. Si no lo está, la cuenta Auth requiere soporte."));

        Runnable updateData = () -> {
            boolean ready = !busy[0] && !dataBusy[0] && store.isCloudConfigured();
            export.setText(dataBusy[0] ? "Preparando…" : "Exportar mis datos");
            Ui.setEnabled(export, ready);
            Ui.setEnabled(delete, ready);
        };
        export.setOnClickListener(v -> {
            if (!export.isEnabled()) return;
            dataBusy[0] = true;
            updateData.run();
            store.exportMyData((ok, result, error) -> {
                dataBusy[0] = false;
                updateData.run();
                if (!ok) {
                    store.showToast("No se pudieron exportar tus datos: " + error, FamilyStore.TOAST_WARNING);
                    return;
                }
                shareJson(a, DataPrivacyCore.prettyJson(result));
            });
        });
        delete.setOnClickListener(v -> {
            if (!delete.isEnabled()) return;
            Ui.confirm(a, "¿Borrar todos tus datos?",
                    "Se borrarán tus datos y tu pertenencia a la familia en la nube. "
                            + "Esto no se puede deshacer. En esta app se restaurará la familia de ejemplo.",
                    "Borrar mis datos", () -> {
                        if (dataBusy[0]) return;
                        dataBusy[0] = true;
                        updateData.run();
                        store.deleteMyData((dataDeleted, accountDeleted, accountUnavailable, error) -> {
                            dataBusy[0] = false;
                            updateData.run();
                            if (!dataDeleted) {
                                store.showToast("No se borró nada: " + error, FamilyStore.TOAST_WARNING);
                                return;
                            }
                            String msg = error == null
                                    ? DataPrivacyCore.deletionMessage(accountDeleted, accountUnavailable)
                                    : "Tus datos se han borrado, pero la cuenta no se pudo borrar: " + error;
                            store.showToast(msg, accountDeleted || accountUnavailable
                                    ? FamilyStore.TOAST_SUCCESS : FamilyStore.TOAST_WARNING);
                            s.dismiss();
                        });
                    });
        });
        updateData.run();

        // ---- Live updates while shown ------------------------------------------------------
        Runnable refreshState = () -> {
            fillStatus(a, statusCard, store, busy[0]);
            disconnect.setVisibility(store.isCloudConfigured() ? View.VISIBLE : View.GONE);
            updateSave.run();
            updateData.run();
        };
        FamilyStore.Listener listener = refreshState::run;
        refreshState.run();
        store.addListener(listener);
        s.dialog.setOnDismissListener(d -> store.removeListener(listener));
        s.show();
    }

    /** Fills the status card for the current cloud state (iPhone statusRow). */
    private static void fillStatus(Context c, LinearLayout card, FamilyStore store, boolean checking) {
        card.removeAllViews();
        String title, subtitle;
        int icon, tint;
        switch (store.cloudState()) {
            case FamilyStore.CLOUD_OK:
                title = "Conectada";
                long at = store.cloudCheckedAt();
                subtitle = at > 0 ? "Comprobado " + FamilyStore.relative(at) : null;
                icon = R.drawable.ic_cloud;
                tint = Ui.CALL_GREEN;
                break;
            case FamilyStore.CLOUD_FAILED:
                title = "No funciona";
                String why = store.cloudError();
                subtitle = why == null || why.isEmpty() ? "No se pudo comprobar la conexión." : capitalize(why);
                icon = R.drawable.ic_warning;
                tint = Ui.DANGER;
                break;
            case FamilyStore.CLOUD_UNTESTED:
                title = "Guardada, sin comprobar";
                subtitle = checking || store.isRefreshing() ? "Comprobando…" : null;
                icon = R.drawable.ic_cloud;
                tint = Ui.TEXT_SECONDARY;
                break;
            default:
                title = "Sin conectar";
                subtitle = "Todo lo que hagas se guarda solo en esta app.";
                icon = R.drawable.ic_cloud_off;
                tint = Ui.ORANGE;
                break;
        }
        card.addView(Ui.cardHeader(c, title, subtitle, icon, tint));
    }

    private static String trimmed(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }

    /** cloudError() is written to follow "No ...: "; as a line of its own it starts in capitals. */
    private static String capitalize(String s) {
        if (s.isEmpty()) return s;
        return s.substring(0, 1).toUpperCase(java.util.Locale.ROOT) + s.substring(1);
    }

    private static void hideKeyboard(Context c, View v) {
        InputMethodManager imm = (InputMethodManager) c.getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(v.getWindowToken(), 0);
    }

    /** Abre el menú de compartir/guardar con el JSON exportado como texto. */
    private static void shareJson(MainActivity a, String json) {
        if (json == null || json.trim().isEmpty()) {
            a.store().showToast("La nube no devolvió tus datos.", FamilyStore.TOAST_WARNING);
            return;
        }
        String name = DataPrivacyCore.exportFileName(
                System.currentTimeMillis(), java.util.TimeZone.getDefault());
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType("text/plain");
        send.putExtra(Intent.EXTRA_SUBJECT, name);
        send.putExtra(Intent.EXTRA_TITLE, name);
        send.putExtra(Intent.EXTRA_TEXT, json);
        a.startExternal(Intent.createChooser(send, "Compartir o guardar mis datos"),
                "No hay ninguna app para guardar o compartir el archivo.");
    }
}
