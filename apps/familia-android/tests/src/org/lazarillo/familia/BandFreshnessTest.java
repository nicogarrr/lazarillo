package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.util.ReflectionHelpers.getField;
import static org.robolectric.util.ReflectionHelpers.setField;
import static org.robolectric.util.ReflectionHelpers.setStaticField;

import android.content.Context;
import android.text.Layout;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.util.ReflectionHelpers;

import java.util.List;

/** Estado → Pulsera. El updated_at de la fila también cambia por batería (migración 005). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w320dp-h640dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class BandFreshnessTest {
    private static JSONObject profile() throws Exception {
        return new JSONObject().put("id", "luz").put("name", "Luz").put("age", 80);
    }

    private static JSONObject band(String room, String state, String time) throws Exception {
        return new JSONObject().put("elder_id", "luz").put("room", room).put("zone_state", state)
                .put("band_battery", 57).put("updated_at", time);
    }

    private static MainActivity open(int cloud, JSONObject elder, JSONObject row) throws Exception {
        Context app = RuntimeEnvironment.getApplication();
        JSONObject snapshot = new JSONObject().put("version", 1)
                .put("elders", new JSONArray().put(elder))
                .put("band_states", new JSONArray().put(row));
        app.getSharedPreferences("familia", Context.MODE_PRIVATE).edit()
                .putString("snapshot", snapshot.toString()).commit();
        setStaticField(FamilyStore.class, "instance", null);
        setField(FamilyStore.get(app), "cloudState", cloud);
        return Robolectric.buildActivity(MainActivity.class).create().get();
    }

    @After public void resetStore() {
        setStaticField(FamilyStore.class, "instance", null);
    }

    private static String ui(View v) {
        StringBuilder text = new StringBuilder();
        if (v instanceof TextView) text.append(((TextView) v).getText()).append('\n');
        if (v.getContentDescription() != null) text.append(v.getContentDescription()).append('\n');
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) v;
            for (int i = 0; i < group.getChildCount(); i++) text.append(ui(group.getChildAt(i)));
        }
        return text.toString();
    }

    // Respuesta del sondeo ya leída: sin red, sin credenciales ni datos de personas.
    private static <T> String refresh(MainActivity a, Class<T> type, int status, JSONObject row)
            throws Exception {
        T result = ReflectionHelpers.callConstructor(type);
        List<String> ids = getField(result, "ids");
        ids.add("luz");
        setField(result, "elders", new CloudClient.Response(200, new JSONArray().put(profile()).toString(), null));
        setField(result, "band", new CloudClient.Response(status, new JSONArray().put(row).toString(), null));
        ReflectionHelpers.callInstanceMethod(a.store(), "applyRefresh",
                ReflectionHelpers.ClassParameter.from(type, result));
        a.rebuild();
        return ui(a.getWindow().getDecorView());
    }

    @Test public void batteryOnlyThenLossAndRecoveryNeverPromoteRetainedRoom() throws Exception {
        long now = System.currentTimeMillis();
        String recent = Models.isoUtc(now);
        Class<?> type = Class.forName(FamilyStore.class.getName() + "$RefreshResult");
        MainActivity a = open(FamilyStore.CLOUD_OK, profile(),
                band("cocina", "ok", Models.isoUtc(now - 3_600_000)));
        String old = ui(a.getWindow().getDecorView());
        assertTrue(old.contains("Última zona registrada: Cocina"));
        assertTrue(old.contains("Copia guardada"));
        assertFalse(old.contains("con señal"));

        String battery = refresh(a, type, 200, band("cocina", "ok", recent).put("band_battery", 18));
        assertTrue(battery.contains("18 %"));
        assertTrue(battery.contains("Última zona registrada: Cocina"));
        assertTrue(battery.contains("No confirma la ubicación actual"));
        assertFalse(battery.contains("con señal"));
        String missing = refresh(a, type, 404, null);
        assertTrue(missing.contains("Última zona registrada: Cocina"));
        assertFalse(missing.contains("con señal"));

        for (String state : new String[]{"no_fix", "offline", "unknown"}) {
            String lost = refresh(a, type, 200, band("cocina", state, recent));
            assertFalse(state, lost.contains("Cocina") || lost.contains("con señal"));
            assertTrue(state, lost.contains("57 %"));
            if ("no_fix".equals(state)) assertTrue(lost.contains("sin posición"));
            if ("offline".equals(state)) assertTrue(lost.contains("sin conexión"));
        }
        String recovered = refresh(a, type, 200, band("salon", "ok", recent));
        assertTrue(recovered.contains("Última zona registrada: Salón"));
        assertFalse(recovered.contains("Cocina") || recovered.contains("con señal"));
    }

    @Test public void untrustworthyClockAndMissingRoomDoNotAnnouncePresence() throws Exception {
        String future = Models.isoUtc(System.currentTimeMillis() + 3_600_000);
        for (String stamp : new String[]{future, "no es una fecha", null}) {
            MainActivity a = open(FamilyStore.CLOUD_OK, profile(), band("cocina", "ok", stamp));
            String text = ui(a.getWindow().getDecorView());
            assertTrue(text.contains("sin fecha fiable"));
            assertFalse(text.contains("Cocina") || text.contains("con señal"));
        }
        MainActivity a = open(FamilyStore.CLOUD_OK, profile(),
                band("UNKNOWN", "ok", Models.isoUtc(System.currentTimeMillis())));
        assertTrue(ui(a.getWindow().getDecorView()).contains("Zona sin confirmar"));
    }

    @Test public void onlyRecentPhoneDataCanOverrideTheBand() throws Exception {
        long now = System.currentTimeMillis();
        JSONObject phone = profile().put("position_mode", "exterior_gps")
                .put("has_live_location", true).put("telemetry_is_sample", false)
                .put("telemetry_updated_at", now);
        JSONObject row = band("cocina", "ok", Models.isoUtc(now));
        MainActivity a = open(FamilyStore.CLOUD_OK, phone, row);
        String outside = ui(a.getWindow().getDecorView());
        assertTrue(outside.contains("Fuera de casa"));
        assertFalse(outside.contains("Cocina"));
        a = open(FamilyStore.CLOUD_FAILED, phone, row);
        String saved = ui(a.getWindow().getDecorView());
        assertFalse(saved.contains("Fuera de casa"));
        assertTrue(saved.contains("Última zona registrada: Cocina"));
    }

    private static TextView find(View v, String needle) {
        if (v instanceof TextView && ((TextView) v).getText().toString().contains(needle))
            return (TextView) v;
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) v;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView match = find(group.getChildAt(i), needle);
                if (match != null) return match;
            }
        }
        return null;
    }

    @Test public void smallPhoneAndLargeFontKeepWholeCaveatAndRoom() throws Exception {
        RuntimeEnvironment.setFontScale(1.3f);
        MainActivity a = open(FamilyStore.CLOUD_OK, profile(),
                band("Pasillo del dormitorio principal", "ok", Models.isoUtc(System.currentTimeMillis())));
        View root = a.getWindow().getDecorView();
        root.measure(View.MeasureSpec.makeMeasureSpec(320, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(640, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 320, 640);
        for (String needle : new String[]{"Pasillo del dormitorio principal",
                "No confirma la ubicación actual", "Último evento", "57 %"}) {
            TextView control = find(root, needle);
            assertNotNull(needle, control);
            Layout layout = control.getLayout();
            assertNotNull(needle, layout);
            int last = layout.getLineCount() - 1;
            assertEquals(needle, 0, layout.getEllipsisCount(last));
            assertEquals(needle, control.getText().length(), layout.getLineEnd(last));
            assertTrue(needle, layout.getLineBottom(last) <= control.getHeight());
        }
    }
}
