package org.lazarillo.os;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.Set;

/**
 * Navegador INTERNET mínimo (importación AbueloOS v0.3.0, mejora LazarilloOs):
 * APAGADO por defecto; solo lo enciende la familia en el panel con PIN
 * (LazarilloStore.internetEnabled). Con el flag apagado no se crea ningún
 * WebView. No es el navegador por defecto: no se exporta ni declara VIEW
 * http/https, para que un enlace de otra app no escape del quiosco; solo se
 * entra desde la baldosa INTERNET del inicio, visible solo con el flag activo.
 *
 * Toda dirección pasa por WebShield/WebRules (antibanco, antirrastreo,
 * banco cerrado en llamada y 2 min después, lista blanca familiar opcional).
 * Los bloqueos se registran en local sin contenido (WebBlockLog).
 * Sin búsqueda por voz: dependía de Ask*, que Lazarillo no tiene.
 */
public class InternetActivity extends Activity implements WebShield.Host {
    private WebShield shield;
    private WebView web;
    private FrameLayout body;
    private LinearLayout startCard;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!LazarilloStore.internetEnabled(this)) {
            showOffCard();
            return;
        }
        WebShield.loadResources(this);
        WebShield.guardServiceWorkers();
        WebShield.startSafeBrowsing(this);
        shield = new WebShield(this);
        render();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Apagar desde el panel con el navegador abierto lo cierra y limpia.
        if (shield != null && !LazarilloStore.internetEnabled(this)) {
            clearWebData();
            goHome();
        }
    }

    @Override
    protected void onDestroy() {
        destroyWeb();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.getVisibility() == View.VISIBLE && web.canGoBack()) {
            web.goBack();
        } else {
            goHome();
        }
    }

    // ---- WebShield.Host ----

    @Override
    public WebRules.Call callState() {
        return WebCalls.state(this);
    }

    @Override
    public boolean devBuild() {
        return false; // fail-closed: sin http ni hosts de desarrollo
    }

    @Override
    public Set<String> allowlist() {
        return LazarilloStore.webAllowlistMode(this)
                ? LazarilloStore.webAllowlist(this) : null;
    }

    @Override
    public void onRefused(WebRules.Verdict verdict, String url) {
        recordBlock(verdict, WebBlockLog.Origin.REDIRECCION);
        showRefusalCard(verdict);
    }

    @Override
    public void onFrameRefused(WebRules.Verdict verdict, String url) {
        recordBlock(verdict, WebBlockLog.Origin.FRAME);
        showRefusalCard(verdict);
    }

    @Override
    public void onWhatsApp(String url, boolean herTap) {
        // Sin entrega a WhatsApp desde el navegador: la baldosa WHATSAPP ya existe.
        recordBlock(WebRules.Verdict.WHATSAPP, WebBlockLog.Origin.REDIRECCION);
        showRefusalCard(WebRules.Verdict.OTHER_APP);
    }

    @Override
    public void onDangerous() {
        recordBlock(WebRules.Verdict.LOOKALIKE_OTHER, WebBlockLog.Origin.REDIRECCION);
        showRefusalCard(WebRules.Verdict.LOOKALIKE_OTHER);
    }

    @Override
    public void onLoading(String url) {}

    @Override
    public void onLoaded(String url) {}

    @Override
    public void onOffline() {
        showCard("SIN INTERNET", "No hay conexión ahora. Prueba dentro de un rato.");
    }

    @Override
    public void onRendererGone(WebView dead) {
        destroyWeb();
        render();
        showCard("SE HA CERRADO LA PÁGINA", "No pasa nada. Puedes buscar otra vez.");
    }

    // ---- Pantallas ----

    private void showOffCard() {
        LinearLayout col = column();
        col.addView(bigTitle("INTERNET está apagado"));
        col.addView(bodyText("Pide a tu familia que lo encienda en el panel familiar."));
        col.addView(homeButton());
        setContentView(scroll(col));
        Ui.darkSystemBarIcons(this);
    }

    private void render() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        int pad = Ui.dp(this, 10);
        bar.setPadding(pad, pad, pad, pad);
        bar.addView(barButton("🏠 INICIO", this::goHome));
        bar.addView(barButton("⬅ ATRÁS", this::onBackPressed));
        bar.addView(barButton("🔎 BUSCAR", this::showStart));
        root.addView(bar);

        body = new FrameLayout(this);
        root.addView(body, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);
        Ui.darkSystemBarIcons(this);
        showStart();
    }

    /** Tarjeta de arranque: buscador (modo protegido) o accesos de la lista blanca. */
    private void showStart() {
        if (body == null) return;
        if (web != null) web.setVisibility(View.GONE);
        body.removeAllViews();
        startCard = column();
        startCard.addView(bigTitle("INTERNET"));
        if (LazarilloStore.webAllowlistMode(this)) {
            Set<String> list = LazarilloStore.webAllowlist(this);
            if (list.isEmpty()) {
                startCard.addView(bodyText(
                        "Tu familia aún no ha puesto ninguna página en tu lista."));
            }
            for (String domain : list) {
                startCard.addView(bigButton(domain.toUpperCase(java.util.Locale.ROOT),
                        () -> open("https://" + domain + "/")));
            }
        } else {
            EditText query = new EditText(this);
            query.setHint("Escribe qué quieres buscar");
            query.setTextSize(24);
            query.setMinHeight(Ui.dp(this, 72));
            query.setContentDescription("Qué quieres buscar en internet");
            startCard.addView(query);
            startCard.addView(bigButton("🔎 BUSCAR", () -> {
                String text = query.getText().toString().trim();
                if (text.isEmpty()) return;
                String address = WebRules.addressFor(text);
                open(address != null ? address : WebRules.searchUrl(text));
            }));
        }
        body.addView(scroll(startCard));
    }

    private void open(String url) {
        if (!LazarilloStore.internetEnabled(this)) {
            showOffCard();
            return;
        }
        ensureWeb();
        body.removeAllViews();
        body.addView(web);
        web.setVisibility(View.VISIBLE);
        shield.open(web, url);
    }

    private void ensureWeb() {
        if (web == null) web = shield.build(this);
    }

    private void showRefusalCard(WebRules.Verdict verdict) {
        switch (verdict) {
            case LOOKALIKE_BANK:
                showCard("⚠️ PARECE UN BANCO FALSO",
                        "Esta página imita a un banco y no lo es. No pongas ninguna clave. "
                                + "Si te han llamado pidiéndote entrar, cuelga y avisa a tu familia.");
                break;
            case LOOKALIKE_OTHER:
                showCard("⚠️ PÁGINA SOSPECHOSA",
                        "Esta página imita a un organismo oficial y no lo es. No pongas tus datos.");
                break;
            case IN_CALL:
                showCard("📞 ESTÁS EN UNA LLAMADA",
                        "El banco no se abre durante una llamada. Nadie del banco te pedirá "
                                + "entrar aquí por teléfono.");
                break;
            case AFTER_CALL:
                showCard("📞 ACABAS DE COLGAR",
                        "Espera dos minutos para entrar en el banco. Si la llamada era del "
                                + "banco pidiéndote claves, avisa a tu familia.");
                break;
            case NOT_ALLOWLISTED:
                showCard("ESTA PÁGINA NO ESTÁ EN TU LISTA",
                        "Pide a tu familia que la añada si la necesitas.");
                break;
            case DOWNLOAD:
                showCard("ESTO NO SE ABRE",
                        "Era una aplicación para instalar. Solo tu familia instala aplicaciones.");
                break;
            case NOT_SECURE:
                showCard("PÁGINA NO SEGURA", "Esta página no es segura y no se ha abierto.");
                break;
            default:
                showCard("ESTE ENLACE NO SE ABRE",
                        "Solo se abren páginas de internet desde aquí.");
        }
    }

    private void showCard(String title, String text) {
        if (body == null) return;
        if (web != null) {
            web.stopLoading();
            web.setVisibility(View.GONE);
        }
        body.removeAllViews();
        LinearLayout col = column();
        col.addView(bigTitle(title));
        col.addView(bodyText(text));
        col.addView(bigButton("ENTENDIDO", this::showStart));
        col.addView(homeButton());
        body.addView(scroll(col));
    }

    private void recordBlock(WebRules.Verdict verdict, WebBlockLog.Origin origin) {
        WebBlockLog.Category category = WebBlockLog.categoryOf(verdict);
        if (category == null) return;
        String updated = WebBlockLog.append(LazarilloStore.webBlockLog(this),
                System.currentTimeMillis(), category, origin,
                LazarilloStore.webAllowlistMode(this), callStateQuiet());
        LazarilloStore.setWebBlockLog(this, updated);
    }

    private WebRules.Call callStateQuiet() {
        try {
            return WebCalls.state(this);
        } catch (RuntimeException e) {
            return WebRules.Call.NONE;
        }
    }

    private void destroyWeb() {
        if (web == null) return;
        if (shield != null) shield.retire(web);
        web.stopLoading();
        web.destroy();
        web = null;
    }

    static void clearWebData() {
        try {
            CookieManager.getInstance().removeAllCookies(null);
            CookieManager.getInstance().flush();
            WebStorage.getInstance().deleteAllData();
        } catch (RuntimeException ignored) {
            // Sin WebView creado no hay nada que limpiar.
        }
    }

    private void goHome() {
        Intent home = new Intent(this, HomeActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        startActivity(home);
        finish();
    }

    // ---- Piezas grandes ----

    private LinearLayout column() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 20);
        col.setPadding(pad, pad, pad, pad);
        return col;
    }

    private ScrollView scroll(LinearLayout col) {
        ScrollView s = new ScrollView(this);
        s.setBackgroundColor(getColor(R.color.page));
        s.addView(col);
        return s;
    }

    private TextView bigTitle(String text) {
        TextView t = Ui.text(this, text, 32, R.color.ink, Ui.WEIGHT_HEAVY);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, Ui.dp(this, 12), 0, Ui.dp(this, 16));
        return t;
    }

    private TextView bodyText(String text) {
        TextView t = Ui.text(this, text, 24, R.color.ink, Ui.WEIGHT_SEMIBOLD);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, 0, 0, Ui.dp(this, 20));
        return t;
    }

    private TextView bigButton(String label, Runnable action) {
        TextView b = Ui.text(this, label, 26, R.color.on_green, Ui.WEIGHT_HEAVY);
        int pad = Ui.dp(this, 18);
        b.setPadding(pad, pad, pad, pad);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(Ui.dp(this, 76));
        Ui.styleColoredCard(b, R.color.call_green, R.color.call_green_dark, 20f, action);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = Ui.dp(this, 14);
        b.setLayoutParams(lp);
        return b;
    }

    private TextView barButton(String label, Runnable action) {
        TextView b = Ui.text(this, label, 20, R.color.on_band, Ui.WEIGHT_HEAVY);
        int pad = Ui.dp(this, 12);
        b.setPadding(pad, pad, pad, pad);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(Ui.dp(this, 60));
        Ui.styleColoredCard(b, R.color.band, R.color.ink, 16f, action);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.setMargins(Ui.dp(this, 4), 0, Ui.dp(this, 4), 0);
        b.setLayoutParams(lp);
        return b;
    }

    private TextView homeButton() {
        TextView b = Ui.buildHomeButton(this);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 8);
        b.setLayoutParams(lp);
        return b;
    }
}
