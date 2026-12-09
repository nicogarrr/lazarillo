package org.lazarillo.familia;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.SparseArray;

import java.util.Locale;

/**
 * Illustrations copied from the grandparent's phone (res/drawable-nodpi/art_*.jpg, made by
 * tools/make_res.py) so the previews show exactly what the grandparent sees. Decoded once, cached.
 */
final class ArtImages {
    private ArtImages() {}

    private static final SparseArray<Bitmap> CACHE = new SparseArray<>();

    /** The decoded art for an R.drawable id, or null if resId is 0 or cannot be decoded. */
    static Bitmap get(Context c, int resId) {
        if (resId == 0) return null;
        Bitmap b = CACHE.get(resId);
        if (b != null) return b;
        try {
            b = BitmapFactory.decodeResource(c.getResources(), resId);
        } catch (RuntimeException e) {
            b = null;
        }
        if (b != null) CACHE.put(resId, b);
        return b;
    }

    /**
     * Same rule as the phone (Ui.avatarDrawableForName): contacts without a photo whose name
     * mentions hijos / nietos / casa get the matching illustration. 0 = the phone shows initials.
     */
    static int avatarResFor(String name) {
        String lower = name == null ? "" : name.toLowerCase(Locale.ROOT);
        if (lower.contains("hij")) return R.drawable.art_avatar_hijos;
        if (lower.contains("niet")) return R.drawable.art_avatar_nietos;
        if (lower.contains("casa") || lower.contains("hogar")) return R.drawable.art_avatar_casa;
        return 0;
    }

    /** The picture to show for a contact: its own photo (this device), else the phone's art, else null. */
    static Bitmap contactImage(Context c, Models.Contact contact) {
        Bitmap own = FamilyStore.get(c).contactPhoto(contact);
        if (own != null) return own;
        return get(c, avatarResFor(contact.name));
    }
}
