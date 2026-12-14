package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;
import static org.robolectric.util.ReflectionHelpers.getField;
import static org.robolectric.util.ReflectionHelpers.setField;
import static org.robolectric.util.ReflectionHelpers.setStaticField;

import android.app.Application;
import android.app.Notification;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.util.ReflectionHelpers;

import java.util.Arrays;
import java.util.List;

/** Notificación local → Avisos con dos personas ficticias. Sin red, sondeo ni acuses. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w320dp-h640dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class AlertsJourneyTest {
    private Application app;
    private FamilyStore store;
    private final AlertsCore.AlertMsg info = message(3, "luz", "INFO", "Actividad de Luz");
    private final AlertsCore.AlertMsg recent = message(2, "paz", "AVISO", "Otro aviso de Paz");
    private final AlertsCore.AlertMsg urgent = message(1, "paz", "CRITICO", "[Lazarillo SIMULADO] AYUDA");

    private static AlertsCore.AlertMsg message(long id, String elder, String level, String text) {
        return new AlertsCore.AlertMsg(elder, "A-" + id, level, "", text,
                "2026-12-09T12:30:00Z", id, "", "", "", "");
    }

    @Before public void setUp() throws Exception {
        RuntimeEnvironment.setFontScale(1.3f);
        app = RuntimeEnvironment.getApplication();
        shadowOf(app).grantPermissions(android.Manifest.permission.POST_NOTIFICATIONS);
        JSONArray people = new JSONArray()
                .put(new JSONObject().put("id", "luz").put("name", "Luz"))
                .put(new JSONObject().put("id", "paz").put("name", "Paz"));
        JSONObject snapshot = new JSONObject().put("version", 1).put("elders", people)
                .put("selected_elder_id", "luz");
        app.getSharedPreferences("familia", Context.MODE_PRIVATE).edit()
                .putString("snapshot", snapshot.toString()).commit();
        setStaticField(FamilyStore.class, "instance", null);
        store = FamilyStore.get(app);
        setField(store, "cloudState", FamilyStore.CLOUD_FAILED);
        List<AlertsCore.AlertMsg> messages = getField(store, "alertMessages");
        messages.addAll(Arrays.asList(info, recent, urgent));
    }

    @After public void tearDown() {
        setStaticField(FamilyStore.class, "instance", null);
    }

    private Notification post(AlertsCore.AlertMsg... messages) {
        AlertsNotifier.notifyNewAlerts(app, Arrays.asList(messages));
        NotificationManager manager = app.getSystemService(NotificationManager.class);
        return shadowOf(manager).getAllNotifications().get(0);
    }

    private static Intent tap(Notification notification) {
        return shadowOf(notification.contentIntent).getSavedIntent();
    }

    private static MainActivity open(Intent intent) {
        return Robolectric.buildActivity(MainActivity.class, intent).create().get();
    }

    private static String text(View view) {
        StringBuilder all = new StringBuilder();
        if (view instanceof TextView) all.append(((TextView) view).getText()).append('\n');
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) all.append(text(group.getChildAt(i)));
        }
        return all.toString();
    }

    private static String visible(MainActivity activity) {
        return text(activity.getWindow().getDecorView());
    }

    @Test public void mixedSummaryShowsCriticalFirstWithoutCopyingTextIntoIntent() {
        Notification notification = post(info, recent, urgent);
        assertEquals(AlertsNotifier.EMERGENCY_CHANNEL_ID, notification.getChannelId());
        assertEquals(urgent.texto, notification.extras.getCharSequence(Notification.EXTRA_TEXT).toString());
        String expanded = notification.extras.getCharSequence(Notification.EXTRA_BIG_TEXT).toString();
        assertTrue(expanded.startsWith(urgent.texto));
        assertTrue(expanded.contains(info.texto) && expanded.contains(recent.texto));
        assertEquals(expanded.indexOf(urgent.texto), expanded.lastIndexOf(urgent.texto));
        assertFalse(tap(notification).getExtras().toString().contains(urgent.texto));
    }

    @Test public void coldStartOpensCriticalProfileAndMessageNotPreviouslySelectedProfile() {
        MainActivity activity = open(tap(post(info, recent, urgent)));
        assertEquals(MainActivity.TAB_ALERTS, activity.currentTab());
        assertEquals("paz", store.selectedElderId());
        String shown = visible(activity);
        assertTrue(shown.contains("Avisos de Paz"));
        assertTrue(shown.contains(urgent.texto));
        assertTrue(shown.indexOf(urgent.texto) < shown.indexOf(recent.texto));
        assertFalse(shown.contains(info.texto));
    }

    @Test public void warmTapSwitchesProfileEvenWhenAlreadyReadingAlerts() {
        MainActivity activity = open(tap(post(info)));
        assertTrue(visible(activity).contains(info.texto));
        activity.onNewIntent(tap(post(urgent)));
        assertEquals("paz", store.selectedElderId());
        assertTrue(visible(activity).contains(urgent.texto));
        assertFalse(visible(activity).contains(info.texto));
        activity.onNewIntent(tap(post(info)));
        assertTrue(visible(activity).contains(info.texto));
        assertFalse(visible(activity).contains(urgent.texto));
    }

    @Test public void unavailableProfileNeverFallsBackToAnotherPersonsAlerts() {
        MainActivity activity = open(tap(post(message(6, "gone", "AVISO", "Antiguo"))));
        assertEquals("luz", store.selectedElderId());
        assertFalse(visible(activity).contains(info.texto));
        assertFalse(visible(activity).contains("Antiguo"));
        assertTrue(visible(activity).contains("Perfil no disponible"));
    }

    @Test public void delayedProfileCanArriveAfterTheNotificationTap() {
        List<Models.Elder> elders = getField(store, "elders");
        Models.Elder paz = elders.remove(1);
        MainActivity activity = open(tap(post(urgent)));
        assertTrue(visible(activity).contains("Perfil no disponible"));
        assertFalse(visible(activity).contains(info.texto));
        elders.add(paz);
        activity.onStoreChanged();
        assertTrue(visible(activity).contains("Avisos de Paz"));
        assertTrue(visible(activity).contains(urgent.texto));
    }

    @Test public void noLocalMessagesIsNotProofThatThereAreNoAlerts() {
        List<AlertsCore.AlertMsg> messages = getField(store, "alertMessages");
        messages.clear();
        MainActivity activity = open(tap(post(urgent)));
        String shown = visible(activity);
        assertTrue(shown.contains("Sin datos de avisos"));
        assertFalse(shown.contains("Sin avisos todavía") || shown.contains("Voy yo"));
        assertFalse(shown.contains(urgent.texto));
    }

    @Test public void savedMessagesAreIdentifiedAsSuchWithoutRemovingSimulatedMarker() {
        store.selectElder("paz");
        MainActivity activity = open(new Intent(app, MainActivity.class).putExtra("tab", MainActivity.TAB_ALERTS));
        String shown = visible(activity);
        assertTrue(shown.contains("Copia guardada"));
        assertTrue(shown.contains(urgent.texto));
        assertTrue(shown.indexOf(recent.texto) < shown.indexOf(urgent.texto));
    }

    @Test public void oneProfileTwoTapsThenManualNavigationAndRecreation() {
        Intent launch = tap(post(urgent));
        MainActivity activity = open(launch);
        String shown = visible(activity);
        assertTrue(shown.contains("CRÍTICO"));
        View body = find(activity.getWindow().getDecorView(), urgent.texto);
        assertNotNull(body);
        String reader = ((View) body.getParent()).getContentDescription().toString();
        assertTrue(reader.contains("CRÍTICO") && reader.contains(urgent.texto));
        assertTrue(shown.indexOf(urgent.texto) < shown.indexOf(recent.texto));
        activity.onNewIntent(tap(post(recent)));
        shown = visible(activity);
        assertTrue(shown.indexOf(recent.texto) < shown.indexOf(urgent.texto));

        // Un cambio de perfil explícito no debe deshacerse al recibir más datos.
        View chip = find(activity.getWindow().getDecorView(), "Luz");
        assertNotNull(chip);
        while (!chip.isClickable() && chip.getParent() instanceof View) chip = (View) chip.getParent();
        assertTrue(chip.performClick());
        activity.onStoreChanged();
        assertTrue(visible(activity).contains(info.texto));
        Bundle state = new Bundle();
        activity.onSaveInstanceState(state);
        MainActivity restored = Robolectric.buildActivity(MainActivity.class, launch).create(state).get();
        assertEquals("luz", store.selectedElderId());
        assertTrue(visible(restored).contains(info.texto));
    }

    @Test public void resolvedNotificationDoesNotAskForAnotherConfirmation() {
        AlertsCore.AlertMsg resolved = new AlertsCore.AlertMsg("paz", "A-7", "CRITICO", "",
                "Atendido", "2026-12-09T12:30:00Z", 7, "", "", "2026-12-09T12:31:00Z", "familiar");
        Notification notification = post(resolved);
        assertFalse(notification.extras.getCharSequence(Notification.EXTRA_TITLE).toString().contains("confirma"));
        MainActivity activity = open(tap(notification));
        assertTrue(visible(activity).contains("El aviso de la notificación no está en esta lista"));
        assertEquals(urgent.texto, post(resolved, urgent).extras.getCharSequence(Notification.EXTRA_TEXT).toString());
    }

    // Ejercita la misma transición que usa el sondeo. No hay transporte real
    // ni se crea una conexión: se inyecta la respuesta ya leída.
    private <T> void refresh(Class<T> type, int status, String body) {
        T result = ReflectionHelpers.callConstructor(type);
        List<String> ids = getField(result, "ids");
        ids.add("paz");
        setField(result, "elders", new CloudClient.Response(200, "[{\"id\":\"paz\",\"name\":\"Paz\"}]", null));
        setField(result, "alerts", new CloudClient.Response(status, body, null));
        ReflectionHelpers.callInstanceMethod(store, "applyRefresh",
                ReflectionHelpers.ClassParameter.from(type, result));
    }

    @Test public void firstReadThenCriticalThenMissingTableAndRecovery() throws Exception {
        Class<?> type = Class.forName(FamilyStore.class.getName() + "$RefreshResult");
        refresh(type, 200, "[]");
        NotificationManager manager = app.getSystemService(NotificationManager.class);
        assertTrue(shadowOf(manager).getAllNotifications().isEmpty());
        refresh(type, 200, new JSONArray().put(new JSONObject()
                .put("id", urgent.messageId).put("elder_id", urgent.elderId)
                .put("nivel", urgent.nivel).put("texto", urgent.texto)).toString());
        Notification posted = shadowOf(manager).getAllNotifications().get(0);
        MainActivity activity = open(tap(posted));
        assertEquals("paz", store.selectedElderId());
        assertTrue(visible(activity).contains(urgent.texto));
        assertFalse(visible(activity).contains("Copia guardada"));

        refresh(type, 404, "");
        activity.rebuild();
        assertTrue(store.hasLiveData()); // buena conexión general, pero no se leyó la tabla
        assertTrue(visible(activity).contains("Copia guardada"));
        assertTrue(visible(activity).contains(urgent.texto));
        refresh(type, 200, "[]");
        activity.rebuild();
        assertTrue(visible(activity).contains("última lista recibida"));
        assertFalse(visible(activity).contains(urgent.texto));
        // Luz sigue en el selector local, pero no figuraba en esa consulta.
        activity.selectTab(MainActivity.TAB_ALERTS);
        store.selectElder("luz");
        activity.onStoreChanged();
        assertTrue(visible(activity).contains("Sin datos de avisos"));
    }

    @Test public void allDecisionsFitNarrowScreenAndEnlargedText() {
        MainActivity activity = open(tap(post(info)));
        View root = activity.getWindow().getDecorView().findViewById(android.R.id.content);
        root.measure(View.MeasureSpec.makeMeasureSpec(320, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(640, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 320, 640);
        for (String action : new String[]{"Me encargo", "Resolver", "Voy yo", "Llamo yo", "No puedo"}) {
            TextView control = find(root, action);
            assertNotNull(action, control);
            assertTrue(action, control.isClickable() && control.isFocusable());
            assertTrue(action + " ancho " + control.getWidth(), control.getWidth() >= 48);
            assertTrue(action + " alto " + control.getHeight(), control.getHeight() >= 48);
            assertTrue(action, control.getRight() <= ((View) control.getParent()).getWidth());
            assertEquals(action, 1, control.getLineCount());
            assertEquals(action, 0, control.getLayout().getEllipsisCount(0));
        }
    }

    private static TextView find(View view, String title) {
        if (view instanceof TextView && title.contentEquals(((TextView) view).getText())) return (TextView) view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView child = find(group.getChildAt(i), title);
                if (child != null) return child;
            }
        }
        return null;
    }
}
