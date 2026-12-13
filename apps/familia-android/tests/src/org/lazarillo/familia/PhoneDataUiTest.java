package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.util.ReflectionHelpers.setField;
import static org.robolectric.util.ReflectionHelpers.setStaticField;

import android.content.Context;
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

/** Abre la app desde la copia local, sin credenciales, sockets ni sondeo de avisos. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class PhoneDataUiTest {
    private static MainActivity open(int cloud, JSONObject... profiles) throws Exception {
        Context app = RuntimeEnvironment.getApplication();
        JSONObject snapshot = new JSONObject().put("version", 1)
                .put("elders", new JSONArray(profiles));
        app.getSharedPreferences("familia", Context.MODE_PRIVATE).edit()
                .putString("snapshot", snapshot.toString()).commit();
        setStaticField(FamilyStore.class, "instance", null);
        setField(FamilyStore.get(app), "cloudState", cloud);
        return Robolectric.buildActivity(MainActivity.class).create().get();
    }

    @After public void resetStore() {
        setStaticField(FamilyStore.class, "instance", null);
    }

    private static JSONObject profile() throws Exception {
        return new JSONObject().put("id", "luz").put("name", "Luz").put("age", 80);
    }

    private static JSONObject report(long timestamp) throws Exception {
        return profile().put("telemetry_is_sample", false).put("battery_percent", 43)
                .put("telemetry_updated_at", timestamp).put("morning_checkin_date", Models.todayString());
    }

    // Incluye el texto que recibe el lector, no solo el visible.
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

    @Test public void realWithoutReportNeverShowsDefaultReadings() throws Exception {
        MainActivity a = open(FamilyStore.CLOUD_NOT_CONFIGURED, profile());
        String text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Luz, sin datos"));
        assertFalse(text.contains("Modo prueba"));
        assertFalse(text.contains("datos de ejemplo") || text.contains("Datos de ejemplo"));
        assertFalse(a.store().currentElder().morningCheckinDone());
        assertFalse(text.contains("100 %") || text.contains("100 por ciento"));
        assertFalse(text.contains("Despierto") || text.contains("Suena"));
        a.selectTab(MainActivity.TAB_PHONE);
        assertFalse(ui(a.getWindow().getDecorView()).contains("Batería 100 %"));
    }

    @Test public void offlineCopyIsNeitherLiveNorAnExample() throws Exception {
        MainActivity a = open(FamilyStore.CLOUD_FAILED, report(System.currentTimeMillis() - 3_600_000));
        String text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Fallo de la nube"));
        assertTrue(text.contains("Luz, copia guardada"));
        assertTrue(text.contains("hace 1 hora"));
        assertTrue(text.contains("43 %"));
        assertFalse(text.contains("Modo prueba") || text.contains("Datos de ejemplo"));
        assertFalse(text.contains("Despierto") || text.contains("Suena"));
    }

    @Test public void connectedCloudIsNotProofOfFreshData() throws Exception {
        long now = System.currentTimeMillis();
        for (long time : new long[]{now - 3_600_000, now + 3_600_000, 0}) {
            MainActivity a = open(FamilyStore.CLOUD_OK, report(time));
            String text = ui(a.getWindow().getDecorView());
            assertTrue(text.contains("Nube conectada"));
            assertTrue(text.contains("Luz, copia guardada"));
            assertFalse(text.contains("Despierto") || text.contains("ahora mismo"));
            if (time == 0 || time > now) assertTrue(text.contains("sin fecha fiable"));
        }
    }

    @Test public void chipAndReaderFollowProfileNotConnectivity() throws Exception {
        JSONObject demo = profile().put("id", "demo").put("name", "Demo").put("is_sample", true);
        MainActivity a = open(FamilyStore.CLOUD_OK, report(System.currentTimeMillis()), demo);
        String text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Luz, batería 43 por ciento, seleccionado"));
        assertTrue(text.contains("Demo, ejemplo"));
        assertTrue(text.contains("Despierto"));
        a.store().selectElder("demo");
        a.onStoreChanged();
        text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Demo, ejemplo, seleccionado"));
        assertTrue(text.contains("Modo prueba"));
    }

    @Test public void savedLocationIsNotPresentedAsCurrent() throws Exception {
        JSONObject row = report(System.currentTimeMillis() - 3_600_000)
                .put("has_live_location", true).put("latitude", 12).put("longitude", 34);
        MainActivity a = open(FamilyStore.CLOUD_OK, row);
        String text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Última posición guardada de Luz"));
        assertFalse(text.contains("Ubicación de ejemplo"));
    }

    @Test public void batteryLimitsSurviveSavingAndInvalidValuesAreUnknown() throws Exception {
        Models.Elder e = new Models.Elder();
        for (int pct : new int[]{0, 100}) {
            e.readPhoneValues(new JSONObject().put("battery_percent", pct));
            assertEquals(Integer.valueOf(pct), Models.Elder.fromJson(e.toJson()).batteryPercent);
        }
        for (double bad : new double[]{-1, 101, 1.5}) {
            e.readPhoneValues(new JSONObject().put("battery_percent", bad));
            assertNull(Models.Elder.fromJson(e.toJson()).batteryPercent);
        }
    }

    @Test public void incompleteReportDoesNotInventBattery() throws Exception {
        JSONObject row = report(System.currentTimeMillis()).put("battery_percent", JSONObject.NULL);
        MainActivity a = open(FamilyStore.CLOUD_OK, row);
        String text = ui(a.getWindow().getDecorView());
        assertTrue(text.contains("Luz, batería sin dato"));
        assertFalse(text.contains("Suena"));
        assertFalse(text.contains("100 %") || text.contains("100 por ciento"));
        assertFalse(text.contains("0 %") || text.contains("0 por ciento"));
    }
}
