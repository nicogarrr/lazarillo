package org.lazarillo.familia;

import android.text.InputType;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * «Paradas de bus»: la familia elige hasta 4 paradas de EMTUSA para el mayor
 * seleccionado y su LazarilloOS muestra los próximos buses (mejora F). Busca por
 * nombre vía la Edge Function emtusa-bus y guarda en elder_bus_stops (solo un
 * admin puede escribir: la RLS lo decide, aquí solo se muestra el error).
 *
 * Honestidad: no promete avisos ni horarios; si la función responde con datos
 * de prueba (aún sin cuenta EMTUSA) lo dice en pantalla. Toda la lógica
 * comprobable vive en BusStopsCore.
 */
final class BusStopsDialog {
    private BusStopsDialog() {}

    static void show(MainActivity a) {
        FamilyStore store = a.store();
        String elderId = store.selectedElderId();
        Ui.Sheet s = new Ui.Sheet(a, "Paradas de bus", null);
        s.setCancelLabel("Hecho");
        LinearLayout body = s.body();
        if (store.supabaseUrl().isEmpty() || store.supabaseKey().isEmpty() || elderId.isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.body(a, "Primero conecta la nube y elige a la persona mayor."));
            body.addView(card);
            s.show();
            return;
        }
        render(a, s, elderId, new ArrayList<>(), "");
        s.show();
        cargar(a, s, elderId);
    }

    private static void cargar(MainActivity a, Ui.Sheet s, String elderId) {
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        new Thread(() -> {
            CloudClient.Response r = CloudClient.request(base, key, "GET",
                    "elder_bus_stops?elder_id=eq." + CloudClient.enc(elderId)
                            + "&select=idparada,descripcion,position&order=position.asc", null, null);
            a.runOnUiThread(() -> {
                if (!s.dialog.isShowing()) return;
                if (r.error != null || !r.ok()) {
                    render(a, s, elderId, new ArrayList<>(),
                            "No se pudo leer la lista (¿está aplicada la migración 012?).");
                    return;
                }
                render(a, s, elderId, BusStopsCore.parseSaved(r.body), "");
            });
        }, "bus-stops-load").start();
    }

    private static void render(MainActivity a, Ui.Sheet s, String elderId,
                               List<BusStopsCore.Stop> saved, String aviso) {
        LinearLayout body = s.body();
        body.removeAllViews();

        if (!aviso.isEmpty()) {
            LinearLayout w = Ui.card(a);
            w.addView(Ui.body(a, aviso));
            body.addView(w);
        }

        body.addView(Ui.sectionHeader(a, "Paradas guardadas (" + saved.size() + " de " + BusStopsCore.MAX + ")"));
        LinearLayout lista = Ui.card(a, 0);
        if (saved.isEmpty()) {
            lista.addView(Ui.body(a, "Aún no hay paradas. Busca una abajo."));
        }
        for (BusStopsCore.Stop st : saved) {
            LinearLayout box = Ui.vertical(a);
            box.setPadding(Ui.dp(a, 16), Ui.dp(a, 10), Ui.dp(a, 16), Ui.dp(a, 10));
            box.addView(Ui.body(a, BusStopsCore.limpio(st.descripcion) + "  (parada " + st.idparada + ")"));
            TextView quitar = Ui.secondaryButton(a, "Quitar", Ui.TEXT_SECONDARY, null);
            quitar.setOnClickListener(v -> quitar(a, s, elderId, st));
            box.addView(quitar, Ui.matchWrap());
            lista.addView(box);
        }
        body.addView(lista);

        body.addView(Ui.sectionHeader(a, "Añadir una parada"));
        LinearLayout form = Ui.card(a, 0);
        EditText q = Ui.textField(a, "Nombre de la parada (ej. Humedal)", "",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        q.setSingleLine(true);
        q.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        q.setContentDescription("Buscar parada por nombre");
        form.addView(q);
        LinearLayout resultados = Ui.vertical(a);
        TextView buscar = Ui.primaryButton(a, "Buscar", Ui.ACCENT, null);
        LinearLayout bb = Ui.vertical(a);
        bb.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 14));
        bb.addView(buscar, Ui.matchWrap());
        form.addView(bb);
        form.addView(resultados);
        body.addView(form);
        body.addView(Ui.footer(a, "El teléfono del mayor mostrará los próximos buses de estas paradas "
                + "en una ficha «BUS». No avisa de nada: solo informa. Solo un administrador de la "
                + "familia puede cambiar la lista."));

        buscar.setOnClickListener(v -> buscar(a, s, elderId, saved, q.getText().toString(), resultados));
    }

    private static void buscar(MainActivity a, Ui.Sheet s, String elderId, List<BusStopsCore.Stop> saved,
                               String texto, LinearLayout resultados) {
        if (texto.trim().length() < 2) {
            a.store().showToast("Escribe al menos 2 letras.", FamilyStore.TOAST_INFO);
            return;
        }
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        resultados.removeAllViews();
        resultados.addView(Ui.body(a, "Buscando…"));
        new Thread(() -> {
            String reqBody;
            try {
                reqBody = BusStopsCore.searchBody(texto);
            } catch (org.json.JSONException e) {
                return;
            }
            CloudClient.Response r = CloudClient.request(base, key, "POST",
                    "functions/v1/emtusa-bus", reqBody, null);
            a.runOnUiThread(() -> {
                if (!s.dialog.isShowing()) return;
                resultados.removeAllViews();
                if (r.error != null || !r.ok()) {
                    resultados.addView(Ui.body(a, "No se pudo buscar ahora. Inténtalo de nuevo en un rato."));
                    return;
                }
                if (BusStopsCore.searchIsSimulated(r.body)) {
                    resultados.addView(Ui.body(a, "SIMULADO: resultados de prueba, aún sin cuenta de bus."));
                }
                List<BusStopsCore.Stop> res = BusStopsCore.parseSearch(r.body);
                if (res.isEmpty()) {
                    resultados.addView(Ui.body(a, "No hay paradas con ese nombre."));
                }
                for (BusStopsCore.Stop st : res) {
                    TextView b = Ui.secondaryButton(a,
                            "Añadir: " + BusStopsCore.limpio(st.descripcion) + " (" + st.idparada + ")",
                            Ui.ACCENT, null);
                    b.setOnClickListener(v -> anadir(a, s, elderId, saved, st));
                    resultados.addView(b, Ui.matchWrap());
                }
            });
        }, "bus-stops-search").start();
    }

    private static void anadir(MainActivity a, Ui.Sheet s, String elderId,
                               List<BusStopsCore.Stop> saved, BusStopsCore.Stop st) {
        String motivo = BusStopsCore.whyNotAdd(saved, st.idparada);
        if (motivo != null) {
            a.store().showToast(motivo, FamilyStore.TOAST_INFO);
            return;
        }
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        new Thread(() -> {
            String json;
            try {
                json = BusStopsCore.upsertBody(elderId, new BusStopsCore.Stop(st.idparada,
                        BusStopsCore.limpio(st.descripcion)), saved.size());
            } catch (org.json.JSONException e) {
                return;
            }
            CloudClient.Response r = CloudClient.request(base, key, "POST",
                    "elder_bus_stops?on_conflict=elder_id,idparada", json,
                    "resolution=merge-duplicates,return=minimal");
            a.runOnUiThread(() -> {
                if (!s.dialog.isShowing()) return;
                if (r.error != null || !r.ok()) {
                    store.showToast("No se pudo guardar (solo un administrador puede hacerlo).",
                            FamilyStore.TOAST_WARNING);
                    return;
                }
                cargar(a, s, elderId);
            });
        }, "bus-stops-add").start();
    }

    private static void quitar(MainActivity a, Ui.Sheet s, String elderId, BusStopsCore.Stop st) {
        FamilyStore store = a.store();
        String base = store.supabaseUrl();
        String key = store.supabaseKey();
        new Thread(() -> {
            CloudClient.Response r = CloudClient.request(base, key, "DELETE",
                    "elder_bus_stops?elder_id=eq." + CloudClient.enc(elderId)
                            + "&idparada=eq." + st.idparada, null, "return=representation");
            a.runOnUiThread(() -> {
                if (!s.dialog.isShowing()) return;
                // Con RLS, un no-admin borra 0 filas SIN error: se detecta por la
                // respuesta vacía para no decir "quitada" cuando no lo está.
                if (r.error != null || !r.ok() || r.rows().length() == 0) {
                    store.showToast("No se pudo quitar (solo un administrador puede hacerlo).",
                            FamilyStore.TOAST_WARNING);
                    return;
                }
                cargar(a, s, elderId);
            });
        }, "bus-stops-del").start();
    }
}
