package org.lazarillo.familia;

import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.text.InputType;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

/**
 * «Familia y LazarilloOS»: enlaza esta cuenta con la familia y da de alta a los mayores,
 * sin tocar SQL (migración 008). Tres situaciones:
 *
 *   1. Sin cuenta: crear cuenta (signup de Supabase Auth) o entrar con email y contraseña.
 *   2. Con cuenta pero sin familia: «Crear mi familia» (quedas admin) o «Unirme con un
 *      código» (quedas viewer; el código lo ve quien ya está dentro, en Android o iPhone).
 *   3. En familia: código de invitación para compartir, lista de mayores y, si eres admin,
 *      «Dar de alta un mayor»: crea la ficha y devuelve el id que va en
 *      LAZARILLO_ELDER_ID del .env al provisionar el móvil por USB.
 *
 * Toda la lógica comprobable vive en FamilyLinkCore (tests de host). Espejo de
 * FamilyLinkView.swift en el iPhone. Nunca registra contraseñas, claves ni host.
 */
final class FamilyLinkDialog {
    private FamilyLinkDialog() {}

    /** Opens the full-screen sheet. */
    static void show(MainActivity a) {
        FamilyStore store = a.store();
        Ui.Sheet s = new Ui.Sheet(a, "Familia y LazarilloOS", null);
        s.setCancelLabel("Hecho");
        LinearLayout body = s.body();
        final boolean[] busy = {false};

        if (store.supabaseUrl().isEmpty() || store.supabaseKey().isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.body(a, "Primero conecta la nube: pulsa el botón de la nube (arriba) "
                    + "y guarda la dirección y la clave pública de Supabase."));
            body.addView(card);
            s.show();
            return;
        }

        if (store.authEmail().isEmpty() || store.authPassword().isEmpty()) {
            renderAccount(a, s, busy);
        } else {
            renderLoading(a, body);
            loadState(a, s, busy);
        }
        s.show();
    }

    // ======================================================================================
    // 1. Cuenta (signup / login)

    private static void renderAccount(MainActivity a, Ui.Sheet s, boolean[] busy) {
        FamilyStore store = a.store();
        LinearLayout body = s.body();
        body.removeAllViews();

        LinearLayout card = Ui.card(a);
        card.addView(Ui.body(a, "Para enlazar el móvil de un mayor necesitas tu cuenta: es la que "
                + "te deja ver solo a tu familia. Si ya la tienes, entra; si no, créala aquí."));
        body.addView(card);

        LinearLayout form = Ui.card(a, 0);
        EditText email = Ui.textField(a, "Tu email", store.authEmail(),
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
                        | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        email.setSingleLine(true);
        email.setImeOptions(EditorInfo.IME_ACTION_NEXT);
        email.setContentDescription("Email de la cuenta");
        form.addView(email);
        form.addView(Ui.divider(a, 16));
        EditText password = Ui.textField(a, "Contraseña (mínimo 6 caracteres)", store.authPassword(),
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setSingleLine(true);
        password.setImeOptions(EditorInfo.IME_ACTION_DONE);
        password.setContentDescription("Contraseña de la cuenta");
        form.addView(password);
        form.addView(Ui.divider(a, 0));
        LinearLayout buttons = Ui.vertical(a);
        buttons.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView enter = Ui.primaryButton(a, "Entrar", Ui.ACCENT, null);
        buttons.addView(enter, Ui.matchWrap());
        TextView create = Ui.primaryButton(a, "Crear cuenta", Ui.TEXT_SECONDARY, null);
        buttons.addView(create, Ui.matchWrap());
        form.addView(buttons);
        body.addView(form);
        body.addView(Ui.footer(a, "La cuenta se guarda en «Conexión con los móviles» y sirve para "
                + "todo lo demás (contactos, medicinas y ajustes)."));

        enter.setOnClickListener(v -> {
            if (busy[0]) return;
            String e = trimmed(email);
            String p = trimmed(password);
            if (e.isEmpty() || p.isEmpty()) {
                store.showToast("Escribe tu email y tu contraseña.", FamilyStore.TOAST_INFO);
                return;
            }
            busy[0] = true;
            store.saveCloudCredentials(store.supabaseUrl(), store.supabaseKey(), e, p,
                    () -> a.runOnUiThread(() -> {
                        busy[0] = false;
                        if (!s.dialog.isShowing()) return;
                        renderLoading(a, s.body());
                        loadState(a, s, busy);
                    }));
        });

        create.setOnClickListener(v -> {
            if (busy[0]) return;
            String e = trimmed(email);
            String p = trimmed(password);
            if (e.isEmpty() || p.length() < 6) {
                store.showToast("Escribe tu email y una contraseña de al menos 6 caracteres.",
                        FamilyStore.TOAST_INFO);
                return;
            }
            busy[0] = true;
            String base = store.supabaseUrl();
            String key = store.supabaseKey();
            new Thread(() -> {
                String resp = null;
                String error = null;
                try {
                    JSONObject signup = new JSONObject();
                    signup.put("email", e);
                    signup.put("password", p);
                    resp = SupabaseAuth.HTTP_TRANSPORT.post(base + "/auth/v1/signup", key, signup.toString());
                } catch (SupabaseAuth.AuthException ex) {
                    error = ex.getMessage();
                } catch (Exception ex) {
                    error = ex.getClass().getSimpleName();
                }
                final String fResp = resp;
                final String fError = error;
                a.runOnUiThread(() -> {
                    busy[0] = false;
                    if (!s.dialog.isShowing()) return;
                    if (fResp == null) {
                        store.showToast("No se pudo crear la cuenta (" + fError + "). "
                                + "¿Ya tienes una? Prueba «Entrar».", FamilyStore.TOAST_WARNING);
                        return;
                    }
                    if (FamilyLinkCore.signupHasSession(fResp)) {
                        // Confirmación por email desactivada: la cuenta ya entra sola.
                        store.saveCloudCredentials(base, key, e, p, () -> a.runOnUiThread(() -> {
                            if (!s.dialog.isShowing()) return;
                            renderLoading(a, s.body());
                            loadState(a, s, busy);
                        }));
                    } else {
                        LinearLayout b = s.body();
                        b.removeAllViews();
                        LinearLayout done = Ui.card(a);
                        done.addView(Ui.body(a, "Cuenta creada. Revisa tu correo para confirmarla "
                                + "y después vuelve aquí y entra con tu email y contraseña."));
                        b.addView(done);
                    }
                });
            }, "family-link-signup").start();
        });
    }

    // ======================================================================================
    // 2 y 3. Estado de enlace

    private static void renderLoading(MainActivity a, LinearLayout body) {
        body.removeAllViews();
        LinearLayout card = Ui.card(a);
        card.addView(Ui.body(a, "Cargando…"));
        body.addView(card);
    }

    private static void loadState(MainActivity a, Ui.Sheet s, boolean[] busy) {
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        busy[0] = true;
        new Thread(() -> {
            CloudClient.Response r = CloudClient.request(base, key, "POST",
                    "rpc/lazarillo_family_state", "{}", null);
            a.runOnUiThread(() -> {
                busy[0] = false;
                if (!s.dialog.isShowing()) return;
                if (r.error != null || !r.ok()) {
                    renderError(a, s, r.error != null ? r.error
                            : FamilyLinkCore.describeError(r.status, r.body));
                    return;
                }
                FamilyLinkCore.State st = FamilyLinkCore.parseState(r.body);
                if (st == null) {
                    renderNoFamily(a, s, busy);
                } else {
                    renderFamily(a, s, busy, st);
                }
            });
        }, "family-link-state").start();
    }

    private static void renderError(MainActivity a, Ui.Sheet s, String why) {
        LinearLayout body = s.body();
        body.removeAllViews();
        LinearLayout card = Ui.card(a);
        card.addView(Ui.body(a, why));
        body.addView(card);
        LinearLayout box = Ui.card(a, 0);
        LinearLayout pad = Ui.vertical(a);
        pad.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView retry = Ui.primaryButton(a, "Reintentar", Ui.ACCENT, null);
        pad.addView(retry, Ui.matchWrap());
        box.addView(pad);
        body.addView(box);
        retry.setOnClickListener(v -> {
            renderLoading(a, body);
            loadState(a, s, new boolean[]{false});
        });
    }

    // ---- Sin familia: crear o unirse -------------------------------------------------------

    private static void renderNoFamily(MainActivity a, Ui.Sheet s, boolean[] busy) {
        FamilyStore store = a.store();
        LinearLayout body = s.body();
        body.removeAllViews();

        LinearLayout card = Ui.card(a);
        card.addView(Ui.body(a, "Tu cuenta aún no está en ninguna familia. Crea la tuya o entra "
                + "en la de tu familia con su código."));
        body.addView(card);

        // Crear familia
        body.addView(Ui.sectionHeader(a, "Crear mi familia"));
        LinearLayout createForm = Ui.card(a, 0);
        EditText name = Ui.textField(a, "Nombre (p. ej. Familia García)", "",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        name.setSingleLine(true);
        name.setContentDescription("Nombre de la familia");
        createForm.addView(name);
        createForm.addView(Ui.divider(a, 0));
        LinearLayout createBox = Ui.vertical(a);
        createBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView createBtn = Ui.primaryButton(a, "Crear familia", Ui.ACCENT, null);
        createBox.addView(createBtn, Ui.matchWrap());
        createForm.addView(createBox);
        body.addView(createForm);
        body.addView(Ui.footer(a, "Quedas como admin: puedes dar de alta mayores y compartir el "
                + "código de invitación."));

        // Unirse con código
        body.addView(Ui.sectionHeader(a, "Unirme con un código"));
        LinearLayout joinForm = Ui.card(a, 0);
        EditText code = Ui.textField(a, "Código de invitación", "",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        code.setSingleLine(true);
        code.setContentDescription("Código de invitación");
        joinForm.addView(code);
        joinForm.addView(Ui.divider(a, 0));
        LinearLayout joinBox = Ui.vertical(a);
        joinBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        TextView joinBtn = Ui.primaryButton(a, "Unirme", Ui.ACCENT, null);
        joinBox.addView(joinBtn, Ui.matchWrap());
        joinForm.addView(joinBox);
        body.addView(joinForm);
        body.addView(Ui.footer(a, "El código lo ves en esta misma pantalla en el móvil de quien "
                + "ya está en la familia (Android o iPhone). Al unirte quedas como viewer: ves "
                + "todo, pero solo un admin da de alta mayores."));

        createBtn.setOnClickListener(v -> {
            String n = trimmed(name);
            if (n.isEmpty()) {
                store.showToast("Escribe un nombre para la familia.", FamilyStore.TOAST_INFO);
                return;
            }
            JSONObject args = new JSONObject();
            try { args.put("p_name", n); } catch (Exception ignored) { return; }
            runRpc(a, busy, "lazarillo_create_family", args.toString(), ok ->
                    finishAction(a, s, busy, "Familia creada. Ya eres admin.", false));
        });

        joinBtn.setOnClickListener(v -> {
            String c = trimmed(code);
            if (!FamilyLinkCore.validInviteCode(c)) {
                store.showToast("Ese código no tiene buena pinta: 4-32 letras o números.",
                        FamilyStore.TOAST_INFO);
                return;
            }
            runJoin(a, busy, c, ok ->
                    finishAction(a, s, busy, "Ya estás dentro de la familia.", true));
        });
    }

    // ---- En familia: estado + alta de lazarillo ------------------------------------------------

    private static void renderFamily(MainActivity a, Ui.Sheet s, boolean[] busy,
                                     FamilyLinkCore.State st) {
        FamilyStore store = a.store();
        LinearLayout body = s.body();
        body.removeAllViews();

        // Familia y rol
        LinearLayout card = Ui.card(a);
        card.addView(Ui.title(a, st.familyName.isEmpty() ? "Tu familia" : st.familyName));
        String role = st.isAdmin() ? "admin" : ("viewer".equals(st.role) ? "viewer" : st.role);
        card.addView(Ui.body(a, "Tu rol: " + role + " · " + st.members
                + (st.members == 1 ? " miembro" : " miembros")));
        body.addView(card);

        // Código de invitación
        if (!st.inviteCode.isEmpty()) {
            body.addView(Ui.sectionHeader(a, "Código de invitación"));
            LinearLayout codeCard = Ui.card(a);
            TextView codeView = Ui.text(a, st.inviteCode, 24, Ui.TEXT, true);
            codeView.setTextIsSelectable(true);
            codeView.setContentDescription("Código de invitación de la familia");
            codeCard.addView(codeView);
            body.addView(codeCard);
            body.addView(Ui.footer(a, "Compártelo con tu familia: en su app (Android o iPhone) "
                    + "entran en «Familia y LazarilloOS» › «Unirme con un código», cada uno con "
                    + "su propia cuenta."));
        }

        // Lazarillos enlazados (con su móvil y, para el admin, el código de vinculación)
        body.addView(Ui.sectionHeader(a, "Mayores enlazados"));
        LinearLayout eldersCard = Ui.card(a);
        if (st.elders.isEmpty()) {
            eldersCard.addView(Ui.body(a, "Aún no hay ningún mayor enlazado."));
        } else {
            for (int i = 0; i < st.elders.size(); i++) {
                FamilyLinkCore.ElderInfo e = st.elders.get(i);
                String line = e.name + (e.age >= 0 ? ", " + e.age + " años" : "") + " · id «" + e.id + "»";
                eldersCard.addView(Ui.body(a, line));
                eldersCard.addView(Ui.body(a, e.deviceLinked
                        ? "Móvil del mayor enlazado."
                        : "Sin móvil enlazado todavía."));
                if (st.isAdmin()) {
                    // C4b (migración 010): el admin ve aquí el código pendiente y genera o rota
                    // uno con el botón; va en LAZARILLO_DEVICE_CLAIM_CODE del .env al provisionar.
                    if (!e.deviceCode.isEmpty() && !e.deviceLinked) {
                        TextView codeView = Ui.text(a, e.deviceCode, 24, Ui.TEXT, true);
                        codeView.setTextIsSelectable(true);
                        codeView.setContentDescription("Código de vinculación de " + e.name);
                        eldersCard.addView(codeView);
                        eldersCard.addView(Ui.body(a, "Código de vinculación pendiente: caduca "
                                + "24 h después de generarse y vale un solo uso."));
                    }
                    final String elderId = e.id;
                    final String elderName = e.name;
                    LinearLayout btnBox = Ui.vertical(a);
                    btnBox.setPadding(0, Ui.dp(a, 8), 0, 0);
                    TextView linkBtn = Ui.primaryButton(a,
                            e.deviceLinked ? "Cambiar de móvil" : "Vincular su móvil",
                            Ui.ACCENT, null);
                    btnBox.addView(linkBtn, Ui.matchWrap());
                    eldersCard.addView(btnBox);
                    linkBtn.setOnClickListener(v -> {
                        JSONObject args = new JSONObject();
                        try {
                            args.put("p_elder_id", elderId);
                        } catch (Exception ignored) {
                            return;
                        }
                        runRpc(a, busy, "lazarillo_device_invite", args.toString(), respBody -> {
                            String code = FamilyLinkCore.parseDeviceCode(respBody);
                            store.showToast(code.isEmpty()
                                            ? "Código generado: aparece en la ficha de " + elderName + "."
                                            : "Código de " + elderName + ": " + code
                                            + " (24 h, un solo uso). Apúntalo para el .env.",
                                    FamilyStore.TOAST_SUCCESS);
                            finishAction(a, s, busy, null, false);
                        });
                    });
                }
                Models.Elder profileElder = store.elder(e.id);
                String payload = null;
                try {
                    payload = FamilyLinkPayload.build(st.familyId, st.familyName, st.inviteCode,
                            e.id, e.name,
                            profileElder == null ? "esencial" : profileElder.profile,
                            store.supabaseUrl(), store.supabaseKey(),
                            st.isAdmin() ? e.deviceCode : "", System.currentTimeMillis());
                } catch (IllegalArgumentException ex) {
                    store.showToast("No se pudo preparar la vinculación: " + ex.getMessage(),
                            FamilyStore.TOAST_WARNING);
                }
                if (payload != null) {
                    final String readyPayload = payload;
                    LinearLayout shareBox = Ui.vertical(a);
                    shareBox.setPadding(0, Ui.dp(a, 8), 0, 0);
                    TextView copyBtn = Ui.secondaryButton(a, "Copiar datos de vinculación",
                            Ui.ACCENT, v -> {
                                ClipboardManager cm = (ClipboardManager)
                                        a.getSystemService(Context.CLIPBOARD_SERVICE);
                                if (cm == null) return;
                                cm.setPrimaryClip(ClipData.newPlainText("LazarilloOS",
                                        FamilyLinkPayload.shareText(readyPayload)));
                                store.showToast("Datos copiados: enlace y JSON, sin claves privadas.",
                                        FamilyStore.TOAST_SUCCESS);
                            });
                    shareBox.addView(copyBtn, Ui.matchWrap());
                    TextView shareBtn = Ui.secondaryButton(a, "Compartir datos de vinculación",
                            Ui.ACCENT, v -> {
                                Intent send = new Intent(Intent.ACTION_SEND)
                                        .setType("text/plain")
                                        .putExtra(Intent.EXTRA_SUBJECT,
                                                "LazarilloOS · vinculación de " + e.name)
                                        .putExtra(Intent.EXTRA_TEXT,
                                                FamilyLinkPayload.shareText(readyPayload));
                                try {
                                    a.startActivity(Intent.createChooser(send,
                                            "Compartir datos de vinculación"));
                                } catch (ActivityNotFoundException ex) {
                                    store.showToast("Este móvil no tiene una app para compartir.",
                                            FamilyStore.TOAST_WARNING);
                                }
                            });
                    LinearLayout.LayoutParams shareLp = Ui.matchWrap();
                    shareLp.topMargin = Ui.dp(a, 6);
                    shareBox.addView(shareBtn, shareLp);
                    eldersCard.addView(shareBox);
                }
                if (i + 1 < st.elders.size()) eldersCard.addView(Ui.divider(a, 16));
            }
        }
        body.addView(eldersCard);
        body.addView(Ui.footer(a, "Los datos de vinculación llevan la dirección, la clave anon "
                + "pública de Supabase, la familia, el mayor, su perfil y el código de un solo uso. "
                + "Nunca llevan service_role, contraseñas, .env ni claves de firma. Esta app copia "
                + "y comparte el payload; el QR se genera aparte (ver docs/QR-PROVISIONING.md)."));
        if (st.isAdmin() && !st.elders.isEmpty()) {
            body.addView(Ui.footer(a, "«Vincular su móvil» genera un código de un solo uso (24 h): "
                    + "ponlo como LAZARILLO_DEVICE_CLAIM_CODE en el .env al provisionar el "
                    + "LazarilloOS por USB (scripts/connect_cloud.sh). Generar otro sustituye "
                    + "al anterior; «Cambiar de móvil» vale para un móvil nuevo."));
        }

        // Alta (solo admin)
        if (st.isAdmin()) {
            body.addView(Ui.sectionHeader(a, "Dar de alta un mayor"));
            LinearLayout form = Ui.card(a, 0);
            EditText name = Ui.textField(a, "Nombre del mayor (p. ej. Carmen)", "",
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
            name.setSingleLine(true);
            name.setContentDescription("Nombre del mayor");
            form.addView(name);
            form.addView(Ui.divider(a, 16));
            EditText age = Ui.textField(a, "Edad (opcional)", "",
                    InputType.TYPE_CLASS_NUMBER);
            age.setSingleLine(true);
            age.setContentDescription("Edad del mayor");
            form.addView(age);
            form.addView(Ui.divider(a, 0));
            LinearLayout box = Ui.vertical(a);
            box.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
            TextView add = Ui.primaryButton(a, "Dar de alta", Ui.ACCENT, null);
            box.addView(add, Ui.matchWrap());
            form.addView(box);
            body.addView(form);
            body.addView(Ui.footer(a, "Crea la ficha del mayor y el servidor genera su id: ese id va en "
                    + "LAZARILLO_ELDER_ID del .env al provisionar su LazarilloOS por USB "
                    + "(scripts/provision_phone.sh y scripts/connect_cloud.sh). En cuanto el "
                    + "móvil se conecte, su batería y ubicación aparecen en la app."));

            add.setOnClickListener(v -> {
                String n = trimmed(name);
                if (!FamilyLinkCore.validElderName(n)) {
                    store.showToast("Escribe el nombre del mayor (al menos 2 letras).",
                            FamilyStore.TOAST_INFO);
                    return;
                }
                JSONObject args = new JSONObject();
                try {
                    args.put("p_name", n);
                    if (!st.familyId.isEmpty()) args.put("p_family_id", st.familyId);
                    String a2 = trimmed(age);
                    if (!a2.isEmpty()) args.put("p_age", Integer.parseInt(a2));
                } catch (Exception ignored) {
                    return;
                }
                runRpc(a, busy, "lazarillo_add_elder_in_family", args.toString(), respBody -> {
                    // El id lo genera el servidor (nombre normalizado + sufijo): sin oráculo de ids.
                    String id = FamilyLinkCore.parseElderId(respBody);
                    store.showToast(id.isEmpty()
                                    ? "Alta lista. El id para el .env aparece en la ficha del mayor."
                                    : "Alta lista: id «" + id + "». Apúntalo para el .env del "
                                    + "provisionado USB.",
                            FamilyStore.TOAST_SUCCESS);
                    finishAction(a, s, busy, null, true);
                });
            });
        } else {
            body.addView(Ui.footer(a, "Solo un admin puede dar de alta a un mayor. Si lo "
                    + "necesitas, pídeselo a quien creó la familia."));
        }
    }

    // ======================================================================================
    // Utilidades

    private interface OnOk {
        void onOk(String responseBody);
    }

    /**
     * Unirse con functions/v1/family-join (rate limit en el servidor) manteniendo el bearer.
     * Errores genéricos y 429 se traducen en FamilyLinkCore.describeError.
     */
    private static void runJoin(MainActivity a, boolean[] busy, String inviteCode, OnOk onOk) {
        if (busy[0]) return;
        busy[0] = true;
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        String body = FamilyLinkCore.joinBody(inviteCode);
        new Thread(() -> {
            CloudClient.Response r = CloudClient.request(base, key, "POST",
                    "functions/v1/family-join", body, null);
            a.runOnUiThread(() -> {
                busy[0] = false;
                if (r.error != null) {
                    store.showToast(r.error, FamilyStore.TOAST_WARNING);
                    return;
                }
                if (!r.ok()) {
                    store.showToast(FamilyLinkCore.describeError(r.status, r.body),
                            FamilyStore.TOAST_WARNING);
                    return;
                }
                onOk.onOk(r.body);
            });
        }, "family-link-join").start();
    }

    /** Una llamada RPC en segundo plano con el token de sesión; los errores salen en toast. */
    private static void runRpc(MainActivity a, boolean[] busy, String fn, String argsJson, OnOk onOk) {
        if (busy[0]) return;
        busy[0] = true;
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        new Thread(() -> {
            CloudClient.Response r = CloudClient.request(base, key, "POST", "rpc/" + fn, argsJson, null);
            a.runOnUiThread(() -> {
                busy[0] = false;
                if (r.error != null) {
                    store.showToast(r.error, FamilyStore.TOAST_WARNING);
                    return;
                }
                if (!r.ok()) {
                    store.showToast(FamilyLinkCore.describeError(r.status, r.body),
                            FamilyStore.TOAST_WARNING);
                    return;
                }
                onOk.onOk(r.body);
            });
        }, "family-link-rpc").start();
    }

    /** Tras una acción con éxito: toast (si hay texto), refresco de datos y recarga del estado. */
    private static void finishAction(MainActivity a, Ui.Sheet s, boolean[] busy, String toast,
                                     boolean refreshStore) {
        FamilyStore store = a.store();
        if (toast != null) store.showToast(toast, FamilyStore.TOAST_SUCCESS);
        if (refreshStore) store.refresh();
        if (!s.dialog.isShowing()) return;
        renderLoading(a, s.body());
        loadState(a, s, busy);
    }

    private static String trimmed(EditText e) {
        return e.getText() == null ? "" : e.getText().toString().trim();
    }
}
