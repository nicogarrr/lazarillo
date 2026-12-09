package org.lazarillo.os;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Bus EMTUSA (mejora F): próximos buses de las paradas que la familia guardó
 * para el mayor. Letra grande, una tarjeta por parada, refresco cada 60 s solo
 * con la pantalla visible (la Edge Function cachea 30 s; la API es municipal y
 * gratuita, así que el ritmo es amable con ella).
 *
 * Honestidad (regla C1: ninguna pantalla promete lo que no hay):
 *   - Datos SIMULADOS (sin cuenta EMTUSA todavía): banda SIMULADO visible.
 *   - Sin conexión: enseña los últimos datos buenos con su hora, nunca como
 *     si fueran de ahora; si no hay ninguno, lo dice y ofrece reintentar.
 *   - La tarjeta no avisa de nada: es información a la vista, no alertas.
 */
public final class BusActivity extends Activity {
    private static final long REFRESH_MS = 60_000L;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private LinearLayout lista;
    private TextView estado;
    /** Último dato bueno: lo que se enseña cuando falla la red. */
    private BusCore.BusSnapshot ultimoBueno;
    private final Runnable refresco = new Runnable() {
        @Override public void run() {
            cargar();
            handler.postDelayed(this, REFRESH_MS);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 14, 10, 12);

        LinearLayout cabecera = new LinearLayout(this);
        cabecera.setOrientation(LinearLayout.HORIZONTAL);
        cabecera.setGravity(Gravity.CENTER_VERTICAL);
        cabecera.setBackground(Ui.rounded(this, R.color.bus_amber, 18));
        int bp = Ui.dp(this, 12);
        cabecera.setPadding(bp, bp, bp, bp);
        TextView titulo = Ui.text(this, "🚌  BUS", 24, R.color.on_green, Ui.WEIGHT_HEAVY);
        cabecera.addView(titulo, new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        estado = Ui.text(this, "", 16, R.color.on_green, Ui.WEIGHT_SEMIBOLD);
        cabecera.addView(estado);
        root.addView(cabecera, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        lista = new LinearLayout(this);
        lista.setOrientation(LinearLayout.VERTICAL);
        root.addView(lista, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView home = Ui.buildHomeButton(this);
        root.addView(home, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);
        Ui.darkSystemBarIcons(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.removeCallbacks(refresco);
        refresco.run(); // carga ya y programa la siguiente a los 60 s
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(refresco);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        io.shutdownNow();
    }

    private void cargar() {
        if (!isFinishing()) estado.setText("actualizando…");
        io.execute(() -> {
            String raw = FamilySyncClient.fetchBusArrivals(this);
            BusCore.BusSnapshot nuevo = null;
            if (raw != null) {
                try {
                    nuevo = BusCore.parse(raw, System.currentTimeMillis());
                } catch (Exception ignored) {
                    // JSON que no es de la función: cuenta como fallo de red
                }
            }
            final BusCore.BusSnapshot snap = nuevo;
            runOnUiThread(() -> {
                if (isFinishing()) return;
                if (snap != null) {
                    ultimoBueno = snap;
                    pintar(snap, true);
                } else if (ultimoBueno != null
                        && !BusCore.caducado(ultimoBueno, System.currentTimeMillis())) {
                    pintar(ultimoBueno, false);
                } else {
                    pintarSinDatos();
                }
            });
        });
    }

    private void pintar(BusCore.BusSnapshot snap, boolean fresco) {
        lista.removeAllViews();
        if (snap.simulado) {
            TextView sim = Ui.text(this, "SIMULADO — datos de prueba, aún sin cuenta de bus",
                    16, R.color.warn_ink, Ui.WEIGHT_BOLD);
            sim.setBackground(Ui.rounded(this, R.color.warn_bg, 12));
            int sp = Ui.dp(this, 10);
            sim.setPadding(sp, sp, sp, sp);
            LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            slp.topMargin = Ui.dp(this, 8);
            lista.addView(sim, slp);
        }
        if (BusCore.sinParadas(snap)) {
            TextView sp0 = Ui.text(this,
                    "No se han podido leer tus paradas.\nToca para reintentar.",
                    20, R.color.ink, Ui.WEIGHT_SEMIBOLD);
            sp0.setGravity(Gravity.CENTER);
            sp0.setOnClickListener(v -> cargar());
            lista.addView(sp0, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
            estado.setText("sin datos");
            return;
        }
        if (snap.vacio()) {
            TextView vacio = Ui.text(this, "No hay buses previstos ahora mismo en tus paradas",
                    20, R.color.ink, Ui.WEIGHT_SEMIBOLD);
            vacio.setGravity(Gravity.CENTER);
            lista.addView(vacio, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        }
        for (BusCore.BusStopArrivals parada : snap.paradas) {
            lista.addView(tarjetaParada(parada));
        }
        java.text.SimpleDateFormat hm = new java.text.SimpleDateFormat("HH:mm", java.util.Locale.US);
        String hora = hm.format(new java.util.Date(snap.fetchedAtMs));
        if (BusCore.todasSinDatos(snap)) { // la hora sobre tarjetas "Sin datos" engañaría
            estado.setText("sin datos");
            return;
        }
        estado.setText(fresco ? ("actualizado " + hora) : ("sin conexión — datos de las " + hora));
    }

    private View tarjetaParada(BusCore.BusStopArrivals parada) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int cp = Ui.dp(this, 14);
        card.setPadding(cp, cp, cp, Ui.dp(this, 10));

        TextView nombre = Ui.text(this, parada.descripcion.toUpperCase(java.util.Locale.ROOT),
                18, R.color.ink_muted, Ui.WEIGHT_BOLD);
        card.addView(nombre);

        int max = Math.min(parada.llegadas.size(), 2); // las 2 próximas, letra grande
        for (int i = 0; i < max; i++) {
            BusCore.BusArrivalRow r = parada.llegadas.get(i);
            LinearLayout fila = new LinearLayout(this);
            fila.setOrientation(LinearLayout.HORIZONTAL);
            fila.setGravity(Gravity.CENTER_VERTICAL);
            TextView linea = Ui.text(this, BusCore.tituloFila(r), 24, R.color.ink, Ui.WEIGHT_HEAVY);
            linea.setMaxLines(1);
            fila.addView(linea, new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
            TextView min = Ui.text(this, BusCore.formatMinutos(r.minutos), 24,
                    R.color.bus_amber, Ui.WEIGHT_HEAVY);
            fila.addView(min);
            LinearLayout.LayoutParams flp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            flp.topMargin = Ui.dp(this, 4);
            card.addView(fila, flp);
        }
        if (parada.sinDatos) {
            TextView sd = Ui.text(this, "Sin datos de esta parada ahora", 18, R.color.ink_muted,
                    Ui.WEIGHT_SEMIBOLD);
            card.addView(sd);
        } else if (parada.llegadas.isEmpty()) {
            TextView sin = Ui.text(this, "Sin buses previstos ahora", 18, R.color.ink_muted,
                    Ui.WEIGHT_SEMIBOLD);
            card.addView(sin);
        }

        Ui.styleCard(v -> cargar(), card, 18f); // tocar una tarjeta también actualiza
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 10);
        card.setLayoutParams(lp);
        return card;
    }

    private void pintarSinDatos() {
        lista.removeAllViews();
        TextView fallo = Ui.text(this, "Ahora no hay conexión con el bus.\nToca para reintentar.",
                22, R.color.ink, Ui.WEIGHT_SEMIBOLD);
        fallo.setGravity(Gravity.CENTER);
        fallo.setOnClickListener(v -> cargar());
        lista.addView(fallo, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT));
        estado.setText("sin conexión");
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
