package org.lazarillo.os;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.role.RoleManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.WindowInsets;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

public class SetupActivity extends Activity {
    private static final int REQ_HOME = 201;
    private static final int REQ_DIALER = 202;
    private static final int REQ_SMS = 203;
    private static final int REQ_PERMISSIONS = 204;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
    }

    @Override
    protected void onResume() {
        super.onResume();
        render();
    }

    private void render() {
        boolean owner = LazarilloDeviceAdminReceiver.isDeviceOwner(this);
        String mode = SetupFlow.modeFor(owner);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(getColor(R.color.page));
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 18);
        col.setPadding(pad, Ui.dp(this, 30), pad, Ui.dp(this, 28));
        scroll.addView(col);

        col.addView(Ui.text(this, "Preparar " + getString(R.string.brand_name),
                26, R.color.ink, Ui.WEIGHT_HEAVY));

        TextView badge = Ui.text(this,
                owner ? "KIOSCO (DEVICE OWNER) DETECTADO" : "MODO SIMPLE (SIN DEVICE OWNER)",
                17, owner ? R.color.call_green_dark : R.color.warn_ink, Ui.WEIGHT_HEAVY);
        badge.setPadding(0, Ui.dp(this, 8), 0, Ui.dp(this, 6));
        col.addView(badge);

        addNote(col, SetupFlow.limitsExplanation());

        col.addView(section("1. Elige cómo se va a usar"));
        addNote(col, "Modo simple: sin cable y sin bloquear nada. El mayor puede salir a otras apps, "
                + "Ajustes y la tienda. Es el modo por defecto al instalar el APK a mano.");
        addNote(col, "Modo kiosco: solo si el móvil se prepara como Device Owner por USB o QR. "
                + "Bloquea apps, Ajustes y la Play Store. Requiere un móvil nuevo o reseteado.");
        if (!owner) {
            addNote(col, "Este móvil no tiene Device Owner: ahora mismo LazarilloOS no puede "
                    + "activar el kiosco desde aquí. El modo simple funciona igual como pantalla "
                    + "de inicio y teléfono.");
        }

        col.addView(section("2. Pantalla de inicio"));
        addNote(col, isDefaultHome()
                ? "LazarilloOS es ahora la pantalla de inicio."
                : "LazarilloOS todavía no es la pantalla de inicio. Puedes elegirla sin Device Owner.");
        addButton(col, "Elegir LazarilloOS como pantalla de inicio", this::requestHome);

        col.addView(section("3. Permisos esenciales"));
        addNote(col, "Sin estos permisos no se pueden hacer llamadas, ver contactos, usar la cámara, "
                + "la ubicación familiar ni leer SMS. Se conceden a mano; el kiosco los da solos.");
        addButton(col, grantedPermissionsText() + " · Conceder los que faltan", this::requestMissingPermissions);

        col.addView(section("4. Teléfono, SMS y avisos"));
        addNote(col, TelecomHelper.buildDefaultDialerRequestIntent(this) == null
                ? "LazarilloOS ya es el teléfono principal o este Android no deja pedirlo aquí."
                : "Haz que las llamadas se abran en la pantalla XXL de LazarilloOS.");
        addButton(col, "Hacer LazarilloOS el teléfono principal", this::requestDialer);
        addNote(col, SmsRoleStatus.textoHonesto(this));
        addButton(col, "Pedir el rol de SMS (si el Android lo permite)", this::requestSms);

        col.addView(section("5. Familia"));
        addNote(col, "La familia crea la cuenta, da de alta al mayor y comparte los datos de "
                + "vinculación desde la app LazarilloOS Familia. En el móvil solo se abre el panel "
                + "con el PIN familiar.");
        if (LazarilloStore.familyPin(this).isEmpty()) {
            addNote(col, "Todavía no hay PIN familiar. La familia lo puede poner desde el panel "
                    + "técnico o al aprovisionar por USB; hasta entonces el panel no se abre.");
        } else {
            addButton(col, "Abrir el panel familiar", this::openFamilyPanel);
        }

        col.addView(section("6. Terminar"));
        addNote(col, "Se guardará setup_completed y el modo elegido. Podrás volver a esta pantalla "
                + "tocando el aviso MODO SIMPLE del inicio o desde el panel familiar.");
        addButton(col, "Terminar configuración", () -> finishSetup(mode));
        addButton(col, owner ? "Ahora no" : "Ahora no (seguir en modo simple)",
                () -> finishSetup(mode));

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            scroll.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets b = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout());
                col.setPadding(pad + b.left, Ui.dp(this, 30) + b.top, pad + b.right,
                        Ui.dp(this, 28) + b.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(scroll);
        Ui.darkSystemBarIcons(this);
    }

    private TextView section(String title) {
        TextView t = Ui.text(this, title, 20, R.color.ink, Ui.WEIGHT_HEAVY);
        t.setPadding(0, Ui.dp(this, 18), 0, Ui.dp(this, 4));
        return t;
    }

    private void addNote(LinearLayout col, String text) {
        TextView t = Ui.text(this, text, 17, R.color.ink, Ui.WEIGHT_SEMIBOLD);
        int pad = Ui.dp(this, 12);
        t.setPadding(pad, pad, pad, pad);
        t.setBackground(Ui.rounded(this, R.color.card, 12f));
        t.setMinHeight(Ui.dp(this, 48));
        t.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 8);
        col.addView(t, lp);
    }

    private void addButton(LinearLayout col, String label, Runnable action) {
        TextView b = Ui.text(this, label, 18, R.color.ink, Ui.WEIGHT_BOLD);
        int pad = Ui.dp(this, 14);
        b.setPadding(pad, pad, pad, pad);
        b.setMinHeight(Ui.dp(this, 56));
        b.setGravity(Gravity.CENTER_VERTICAL);
        Ui.styleCard(v -> action.run(), b, 14f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 8);
        col.addView(b, lp);
    }

    private String grantedPermissionsText() {
        List<String> permissions = SetupFlow.essentialPermissions(Build.VERSION.SDK_INT);
        int granted = 0;
        for (String permission : permissions) {
            if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) granted++;
        }
        return granted + " de " + permissions.size() + " permisos concedidos";
    }

    private boolean isDefaultHome() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            try {
                RoleManager rm = getSystemService(RoleManager.class);
                if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_HOME)) {
                    return rm.isRoleHeld(RoleManager.ROLE_HOME);
                }
            } catch (RuntimeException ignored) {
            }
        }
        Intent home = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
        ResolveInfo resolved = getPackageManager().resolveActivity(home, PackageManager.MATCH_DEFAULT_ONLY);
        return resolved != null && getPackageName().equals(resolved.activityInfo.packageName);
    }

    private void requestHome() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            try {
                RoleManager rm = getSystemService(RoleManager.class);
                if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_HOME)
                        && !rm.isRoleHeld(RoleManager.ROLE_HOME)) {
                    startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_HOME), REQ_HOME);
                    return;
                }
            } catch (RuntimeException ignored) {
            }
        }
        try {
            startActivityForResult(new Intent(Settings.ACTION_HOME_SETTINGS), REQ_HOME);
        } catch (ActivityNotFoundException e) {
            try {
                startActivityForResult(Intent.makeMainSelectorActivity(
                        Intent.ACTION_MAIN, Intent.CATEGORY_HOME), REQ_HOME);
            } catch (ActivityNotFoundException ignored) {
                toast("Este Android no tiene una pantalla para elegir el inicio.");
            }
        }
    }

    private void requestMissingPermissions() {
        List<String> missing = new ArrayList<>();
        for (String permission : SetupFlow.essentialPermissions(Build.VERSION.SDK_INT)) {
            if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
                missing.add(permission);
            }
        }
        if (missing.isEmpty()) {
            toast("Todos los permisos esenciales están concedidos.");
            return;
        }
        requestPermissions(missing.toArray(new String[0]), REQ_PERMISSIONS);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == REQ_PERMISSIONS) render();
    }

    private void requestDialer() {
        Intent request = TelecomHelper.buildDefaultDialerRequestIntent(this);
        if (request == null) {
            toast("LazarilloOS ya es el teléfono principal o no se puede pedir aquí.");
            return;
        }
        startActivityForResult(request, REQ_DIALER);
    }

    private void requestSms() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            toast("Este Android no permite pedir el rol de SMS desde una app.");
            return;
        }
        try {
            RoleManager rm = getSystemService(RoleManager.class);
            if (rm == null || !rm.isRoleAvailable(RoleManager.ROLE_SMS)) {
                toast("Este Android no ofrece el rol de SMS a LazarilloOS.");
                return;
            }
            if (rm.isRoleHeld(RoleManager.ROLE_SMS)) {
                toast("LazarilloOS ya tiene el rol de SMS.");
                return;
            }
            startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_SMS), REQ_SMS);
        } catch (RuntimeException e) {
            toast("Este Android no deja pedir el rol de SMS desde aquí.");
        }
    }

    private void openFamilyPanel() {
        String pin = LazarilloStore.familyPin(this);
        if (pin.isEmpty()) {
            toast("Configura el PIN familiar desde la app Familia o el aprovisionamiento.");
            return;
        }
        final EditText field = new EditText(this);
        field.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        field.setContentDescription("PIN del panel familiar");
        new AlertDialog.Builder(this)
                .setTitle("Panel familiar")
                .setMessage("Escribe el PIN de la familia.")
                .setView(field)
                .setPositiveButton("Entrar", (d, w) -> {
                    if (FamilyPinCore.matches(pin, field.getText().toString())) {
                        startActivity(new Intent(this, FamilyActivity.class));
                    } else {
                        toast("PIN incorrecto.");
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void finishSetup(String mode) {
        LazarilloStore.completeSetup(this, mode);
        startActivity(new Intent(this, HomeActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        finish();
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
