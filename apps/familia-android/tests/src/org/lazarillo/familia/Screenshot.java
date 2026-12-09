package org.lazarillo.familia;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;

/**
 * Renders a view hierarchy to a real PNG (Robolectric native graphics mode),
 * so every visual change lands in an image a human can review.
 */
final class Screenshot {
    static final int WIDTH = 1080;
    static final int HEIGHT = 2400;

    static File capture(View view, String name) throws IOException {
        int wspec = View.MeasureSpec.makeMeasureSpec(WIDTH, View.MeasureSpec.EXACTLY);
        int hspec = View.MeasureSpec.makeMeasureSpec(HEIGHT, View.MeasureSpec.EXACTLY);
        view.measure(wspec, hspec);
        view.layout(0, 0, view.getMeasuredWidth(), view.getMeasuredHeight());
        Bitmap bmp = Bitmap.createBitmap(view.getMeasuredWidth(), view.getMeasuredHeight(),
                Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        view.draw(canvas);
        File dir = new File("out");
        if (!dir.isDirectory() && !dir.mkdirs()) {
            throw new IOException("cannot create out/");
        }
        File f = new File(dir, name + ".png");
        try (FileOutputStream fos = new FileOutputStream(f)) {
            if (!bmp.compress(Bitmap.CompressFormat.PNG, 100, fos)) {
                throw new IOException("PNG compress failed for " + name);
            }
        }
        System.out.println("SCREENSHOT " + f.getAbsolutePath());
        return f;
    }
}
