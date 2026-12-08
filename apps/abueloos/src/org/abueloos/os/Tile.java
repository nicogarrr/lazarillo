package org.abueloos.os;

import android.content.Context;
import android.content.Intent;

import java.util.ArrayList;
import java.util.List;

/**
 * Modular zero-scroll home screen tiles with bespoke Nano Banana 3D illustrations
 * and distinct color-coded physical button bezels + bottom action pills.
 */
final class Tile {
    final String key;
    final int labelRes;
    final int iconRes;
    final int pillColorRes;
    final int lipColorRes;
    final Class<?> internalActivity;
    final String[] externalPackages;

    private Tile(String key, int labelRes, int iconRes, int pillColorRes, int lipColorRes,
                 Class<?> internalActivity, String... externalPackages) {
        this.key = key;
        this.labelRes = labelRes;
        this.iconRes = iconRes;
        this.pillColorRes = pillColorRes;
        this.lipColorRes = lipColorRes;
        this.internalActivity = internalActivity;
        this.externalPackages = externalPackages;
    }

    static final String WHATSAPP = "com.whatsapp";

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
        list.add(new Tile("phone", R.string.tile_phone, R.drawable.nb_tile_phone,
                R.color.call_green, R.color.call_green_dark, DialerActivity.class));
        list.add(new Tile("photos", R.string.tile_photos, R.drawable.nb_tile_photos,
                R.color.photos_blue, R.color.photos_blue_dark, PhotosActivity.class));
        list.add(new Tile("camera", R.string.tile_camera, R.drawable.nb_tile_camera,
                R.color.camera_slate, R.color.camera_slate_dark, SimpleCameraActivity.class));

        if (AbueloStore.isTileEnabled(c, "radio", true)) {
            list.add(new Tile("radio", R.string.tile_radio, R.drawable.nb_tile_radio,
                    R.color.radio_warm, R.color.radio_warm_dark, RadioActivity.class));
        }
        if (AbueloStore.isTileEnabled(c, "bank", false)) {
            list.add(new Tile("bank", R.string.tile_bank, R.drawable.nb_tile_bank,
                    R.color.bank_navy, R.color.bank_navy_dark, null,
                    "es.lacaixa.mobile.android.newwapicon",
                    "com.bbva.bbvacontigo",
                    "es.bancosantander.apps"));
        }
        // WhatsApp is a normal tile, always on by default (Nico: everyone knows "wass").
        // If the app is not installed the tile shows a fallback bubble and tapping it
        // explains the app is missing; the family can hide it.
        // iconRes 0: TileView shows the icon of the installed app, so it never looks like LLAMAR.
        if (AbueloStore.isTileEnabled(c, "whatsapp", true)) {
            list.add(new Tile("whatsapp", R.string.tile_whatsapp, 0,
                    R.color.whatsapp_green, R.color.whatsapp_green_dark, null, WHATSAPP));
        }
        // AYUDA is never conditional on the number of tiles: the elder must always
        // see it. It is one more tile, the same size as the rest (Nico, mejora 1b):
        // siempre visible pero sin dominar la pantalla.
        list.add(new Tile("sos", R.string.btn_sos, R.drawable.nb_tile_sos,
                R.color.danger, R.color.danger_dark, null));
        return list;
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
