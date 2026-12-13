package org.lazarillo.os;

import static org.junit.Assert.*;

import android.content.Context;
import android.graphics.Rect;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowLooper;

import java.util.ArrayList;
import java.util.concurrent.TimeUnit;

/** Paquetes ficticios: nunca se pulsa una app ni se inicia una actividad externa. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w360dp-h800dp-xxhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class MoreAppsActivityUiTest {
    private MoreAppsActivity abrir(int cantidad) throws Exception {
        RuntimeEnvironment.setFontScale(1.3f);
        Context app = RuntimeEnvironment.getApplication();
        JSONArray paquetes = new JSONArray();
        for (int i = 1; i <= cantidad; i++) paquetes.put("ejemplo.app" + i);
        LazarilloStore.setProfile(app, cantidad == 0 ? ProfileDefaults.ESENCIAL : ProfileDefaults.AVANZADO);
        LazarilloStore.setProfileOverrides(app, new JSONObject().put("extra_apps", paquetes));
        MoreAppsActivity pantalla = Robolectric.buildActivity(MoreAppsActivity.class).setup().get();
        Screenshot.capture(pantalla.getWindow().getDecorView(), "mas-apps-" + cantidad);
        return pantalla;
    }

    private static TextView texto(MoreAppsActivity pantalla, String parte) {
        ArrayList<View> vistas = new ArrayList<>();
        pantalla.getWindow().getDecorView().findViewsWithText(vistas, parte, View.FIND_VIEWS_WITH_TEXT);
        assertEquals(parte, 1, vistas.size());
        return (TextView) vistas.get(0);
    }

    private static void visible(TextView texto) {
        Rect rect = new Rect();
        assertTrue("No se ve entero: " + texto.getText(), texto.getHeight() >= texto.getLineHeight()
                && texto.getGlobalVisibleRect(rect) && rect.height() == texto.getHeight());
    }

    @Test public void ultimaAppAlcanzableConLetraGrandeYVolverFijo() throws Exception {
        MoreAppsActivity pantalla = abrir(7);
        TextView volver = texto(pantalla, "VOLVER");
        TextView ultima = texto(pantalla, "ejemplo.app7");
        visible(volver);
        View fila = (View) ultima.getParent();
        View lista = fila;
        while (!lista.canScrollVertically(1) && lista.getParent() instanceof View) {
            lista = (View) lista.getParent();
        }
        assertTrue("No se puede recorrer toda la lista", lista.canScrollVertically(1));
        assertTrue(lista.performAccessibilityAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD, null));
        ShadowLooper.shadowMainLooper().idleFor(1, TimeUnit.SECONDS);
        lista.computeScroll();
        visible(ultima);
        Rect rect = new Rect();
        assertTrue(fila.getGlobalVisibleRect(rect) && rect.height() == fila.getHeight());
        Screenshot.capture(pantalla.getWindow().getDecorView(), "mas-apps-ultima");
        visible(volver);
        assertEquals("Volver", volver.getContentDescription());
        assertTrue(volver.performAccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, null));
        assertTrue(pantalla.isFinishing());
    }

    @Test public void lectorTambienInformaSiFaltaLaApp() throws Exception {
        MoreAppsActivity pantalla = abrir(1);
        TextView etiqueta = texto(pantalla, "ejemplo.app1");
        visible(etiqueta);
        assertTrue(etiqueta.getText().toString().contains("no instalada"));
        View fila = (View) etiqueta.getParent();
        AccessibilityNodeInfo nodo = fila.createAccessibilityNodeInfo();
        assertTrue(nodo.isFocusable());
        assertEquals(etiqueta.getText(), nodo.getContentDescription());
        assertFalse(etiqueta.isImportantForAccessibility());
        visible(texto(pantalla, "Facebook"));
    }

    @Test public void sinAppsExplicaElEstadoYConservaVolver() throws Exception {
        MoreAppsActivity pantalla = abrir(0);
        visible(texto(pantalla, "Tu familia aún no ha añadido apps"));
        visible(texto(pantalla, "VOLVER"));
    }
}
