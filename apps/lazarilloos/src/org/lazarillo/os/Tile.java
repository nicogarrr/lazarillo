package org.lazarillo.os;

import android.content.Context;
import android.content.Intent;

import java.util.ArrayList;
import java.util.List;

/**
 * Modular zero-scroll home screen tiles with bespoke Nano Banana 3D illustrations
 * and distinct color-coded physical button bezels + bottom action pills.
 *
 * Qué fichas aparecen depende del PERFIL de simplificación (Esencial/Medio/Avanzado,
 * diseño v2.5) más los overrides de la familia, resueltos por ProfileDefaults.
 * Regla fija: el perfil nunca toca la seguridad — AYUDA/SOS va siempre la última
 * y la marca SIMULADO sigue en todo aviso, en los tres perfiles.
 */
final class Tile {
    final String key;
    final int labelRes;
    final int iconRes;          // 0 = icono de la app instalada (externalPackages)
    final int pillColorRes;
    final int lipColorRes;
    final Class<?> internalActivity;
    final String[] externalPackages;
    /** Letras del distintivo cuando no hay icono (app no instalada o ficha sin imagen). */
    final String fallbackText;
    /** Drawable de reserva con marca propia (WhatsApp), 0 = distintivo de letras. */
    final int fallbackRes;

    // Package-private (no private) para que los tests host construyan fichas por clave.
    Tile(String key, int labelRes, int iconRes, int pillColorRes, int lipColorRes,
                 Class<?> internalActivity, String fallbackText, int fallbackRes,
                 String... externalPackages) {
        this.key = key;
        this.labelRes = labelRes;
        this.iconRes = iconRes;
        this.pillColorRes = pillColorRes;
        this.lipColorRes = lipColorRes;
        this.internalActivity = internalActivity;
        this.fallbackText = fallbackText;
        this.fallbackRes = fallbackRes;
        this.externalPackages = externalPackages;
    }

    static final String WHATSAPP = "com.whatsapp";
    static final String YOUTUBE = "com.google.android.youtube";

    static boolean isInstalled(Context c, String pkg) {
        try {
            c.getPackageManager().getPackageInfo(pkg, 0);
            return true;
        } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    static List<Tile> homeTiles(Context c) {
        List<Tile> list = new ArrayList<>();
        for (String key : LazarilloStore.profileConfig(c).tiles) {
            Tile t = byKey(key);
            if (t != null) list.add(t);
        }
        // Teleasistencia (E): acceso directo si la familia guardó el número
        // en el panel. Nunca desplaza a AYUDA, que sigue yendo la última.
        if (!LazarilloStore.teleasistenciaNumero(c).isEmpty()) {
            list.add(new Tile("teleasistencia", R.string.tile_teleasistencia, 0,
                    R.color.call_green, R.color.call_green_dark, null, "\u260E", 0));
        }
        // Bus EMTUSA (F): acceso si la familia guardó paradas en la app Familia
        // (migración 012). Misma regla: delante de AYUDA sin desplazarla.
        if (!LazarilloStore.busStops(c).isEmpty()) {
            list.add(new Tile("bus", R.string.tile_bus, R.drawable.nb_tile_bus,
                    R.color.bus_amber, R.color.bus_amber_dark, BusActivity.class, "BUS", 0));
        }
        // Sus alarmas de despertar: la familia puede ocultar la ficha (las
        // alarmas ya puestas siguen sonando). Delante de AYUDA, sin desplazarla.
        if (LazarilloStore.allowElderAlarms(c)) {
            list.add(new Tile("alarm", R.string.tile_alarm, R.drawable.nb_tile_alarm,
                    R.color.alarm_amber, R.color.alarm_amber_dark, AlarmSetupActivity.class, null, 0));
        }
        // INTERNET (AbueloOS v0.3.0): apagado por defecto; la baldosa solo
        // existe si la familia lo encendió en el panel con PIN. Delante de
        // AYUDA, sin desplazarla, y ningún perfil puede encenderlo.
        if (LazarilloStore.internetEnabled(c)) {
            list.add(new Tile("internet", R.string.tile_internet, 0,
                    R.color.photos_blue, R.color.photos_blue_dark,
                    InternetActivity.class, "WEB", 0));
        }
        // YOUTUBE (AbueloOS 3.4): acceso opcional, APAGADO por defecto y
        // solo si la familia lo encendió en el panel con PIN y la app está
        // instalada. Sin app no hay ficha ni atajo web: el navegador
        // INTERNET de LazarilloOs sigue apagado salvo que la familia lo
        // encienda aparte, y este acceso no lo salta. Delante de AYUDA.
        if (LazarilloStore.youtubeEnabled(c) && isInstalled(c, YOUTUBE)) {
            list.add(new Tile("youtube", R.string.tile_youtube, 0,
                    R.color.danger, R.color.danger_dark, null, null,
                    R.drawable.simple_play, YOUTUBE));
        }
        // AYUDA is never conditional on the profile or the number of tiles: the elder must
        // always see it. It is one more tile, the same size as the rest (Nico, mejora 1b):
        // siempre visible pero sin dominar la pantalla. Ningún perfil puede quitarla.
        list.add(new Tile("sos", R.string.btn_sos, R.drawable.nb_tile_sos,
                R.color.danger, R.color.danger_dark, null, null, 0));
        return list;
    }

    private static Tile byKey(String key) {
        switch (key) {
            case "phone":
                return new Tile("phone", R.string.tile_phone, R.drawable.nb_tile_phone,
                        R.color.call_green, R.color.call_green_dark, DialerActivity.class, null, 0);
            case "photos":
                return new Tile("photos", R.string.tile_photos, R.drawable.nb_tile_photos,
                        R.color.photos_blue, R.color.photos_blue_dark, PhotosActivity.class, null, 0);
            case "camera":
                return new Tile("camera", R.string.tile_camera, R.drawable.nb_tile_camera,
                        R.color.camera_slate, R.color.camera_slate_dark, SimpleCameraActivity.class, null, 0);
            case "radio":
                return new Tile("radio", R.string.tile_radio, R.drawable.nb_tile_radio,
                        R.color.radio_warm, R.color.radio_warm_dark, RadioActivity.class, null, 0);
            case "whatsapp":
                // WhatsApp is a normal tile, on by default from Medio up (diseño v2.5: en
                // Esencial no aparece salvo que la familia lo active como override).
                // If the app is not installed the tile shows a fallback bubble and tapping it
                // explains the app is missing; the family can hide it.
                // iconRes 0: TileView shows the icon of the installed app, so it never looks like LLAMAR.
                return new Tile("whatsapp", R.string.tile_whatsapp, 0,
                        R.color.whatsapp_green, R.color.whatsapp_green_dark, null,
                        null, R.drawable.nb_tile_whatsapp_fallback, WHATSAPP);
            case "messages":
                // Dibujo propio (make_assets.py, sin copyright): el sobre verde se ve igual
                // que el resto de fichas y no depende de qué app de SMS haya instalada.
                return new Tile("messages", R.string.tile_messages, R.drawable.nb_tile_messages,
                        R.color.messages_teal, R.color.messages_teal_dark, null, "SMS", 0,
                        "com.google.android.apps.messaging",
                        "com.android.messaging",
                        "com.samsung.android.messaging");
            case "bank":
                return new Tile("bank", R.string.tile_bank, R.drawable.nb_tile_bank,
                        R.color.bank_navy, R.color.bank_navy_dark, null, null, 0,
                        "es.lacaixa.mobile.android.newwapicon",
                        "com.bbva.bbvacontigo",
                        "es.bancosantander.apps");
            case "maps":
                // Dibujo propio: mapa plegado con chincheta, consistente con el resto de fichas.
                return new Tile("maps", R.string.tile_maps, R.drawable.nb_tile_maps,
                        R.color.maps_leaf, R.color.maps_leaf_dark, null, "MAPA", 0,
                        "com.google.android.apps.maps");
            case "more_apps":
                // Lista blanca de la familia (diseño v2.5: "Más apps" solo en Avanzado salvo
                // override; nunca una tienda de apps).
                return new Tile("more_apps", R.string.tile_more_apps, R.drawable.nb_tile_more_apps,
                        R.color.more_apps_gray, R.color.more_apps_gray_dark,
                        MoreAppsActivity.class, "+", 0);
            default:
                return null;
        }
    }

    /** Ficha de navegación a la página siguiente de accesos (no abre app). */
    static Tile morePageTile() {
        return new Tile("more_page", R.string.tile_more_page, R.drawable.simple_grid,
                R.color.more_apps_gray, R.color.more_apps_gray_dark, null, "+", 0);
    }

    /** Ficha de vuelta a la primera página de accesos (no abre app). */
    static Tile backPageTile() {
        return new Tile("back_page", R.string.tile_back_page, R.drawable.simple_grid,
                R.color.more_apps_gray, R.color.more_apps_gray_dark, null, "+", 0);
    }

    /**
     * Más páginas de accesos (AbueloOS 3.4: su rejilla pasa de 2 páginas a
     * las que hagan falta), adaptado a LazarilloOs: aquí Inicio es cero
     * scroll y AYUDA/SOS va SIEMPRE visible, así que si las fichas no caben
     * en una página (columns x 4 celdas según el perfil) se reparten en
     * páginas con MÁS COSAS para avanzar, VOLVER en la última y AYUDA
     * fijada como última celda de CADA página. Si caben, una sola página
     * idéntica a la de siempre: ningún dispositivo desplegado cambia.
     */
    static List<List<Tile>> pages(List<Tile> tiles, int columns) {
        List<List<Tile>> out = new ArrayList<>();
        int maxCells = Math.max(4, columns * 4);
        if (tiles.size() <= maxCells) {
            out.add(new ArrayList<>(tiles));
            return out;
        }
        Tile sos = null;
        List<Tile> content = new ArrayList<>();
        for (Tile t : tiles) {
            if ("sos".equals(t.key)) sos = t; else content.add(t);
        }
        // Cada página reserva 1 celda para navegar (MÁS COSAS o VOLVER) y,
        // si existe, 1 para AYUDA fijada.
        int perPage = maxCells - 1 - (sos != null ? 1 : 0);
        int start = 0;
        while (content.size() - start > perPage) {
            List<Tile> page = new ArrayList<>(content.subList(start, start + perPage));
            page.add(morePageTile());
            if (sos != null) page.add(sos);
            out.add(page);
            start += perPage;
        }
        List<Tile> last = new ArrayList<>(content.subList(start, content.size()));
        last.add(backPageTile());
        if (sos != null) last.add(sos);
        out.add(last);
        return out;
    }

    Intent launchIntent(Context c) {
        if (internalActivity != null) {
            return new Intent(c, internalActivity);
        }
        for (String pkg : externalPackages) {
            Intent i = c.getPackageManager().getLaunchIntentForPackage(pkg);
            if (i != null) return i;
        }
        return null;
    }
}

