package org.lazarillo.familia;

import static org.junit.Assert.*;

import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;
import androidx.test.core.app.ApplicationProvider;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.time.Instant;
import java.util.Arrays;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ExpiredNoticeTest {
    private JSONObject row(boolean known, boolean seen) throws Exception {
        return new JSONObject().put("id", "sms_1").put("elder_id", "carmen")
                .put("kind", "sms").put("sender", "Pilar").put("known", known)
                .put("phone", "600000000").put("body", "Texto privado")
                .put("happened_at", "2026-12-08T12:00:00.123456+00:00")
                .put("expired_at", "2026-12-10T12:00:00+00:00")
                .put("seen_at", seen ? "2026-12-09T12:00:00+00:00" : JSONObject.NULL);
    }

    @Test public void statusMakesSeenExplicitAndDoesNotShowPrivateData() throws Exception {
        ExpiredNotice known = ExpiredNotice.fromRow(row(true, true));
        ExpiredNotice unknown = ExpiredNotice.fromRow(row(false, false));
        assertNotNull(known);
        assertNotNull(unknown);
        View card = StatusScreen.expiredNoticesCard(ApplicationProvider.getApplicationContext(),
                Arrays.asList(known, unknown), "loaded");
        String text = textOf(card);
        assertTrue(text.contains("Mensaje de Pilar"));
        assertTrue(text.contains("Lo abrió"));
        assertTrue(text.contains("No lo abrió"));
        assertTrue(text.contains("número desconocido"));
        assertFalse(text.contains("600000000"));
        assertFalse(text.contains("Texto privado"));
    }

    @Test public void retentionUsesExpirationNotOriginalArrival() throws Exception {
        ExpiredNotice n = ExpiredNotice.fromRow(row(false, false));
        assertNotNull(n);
        assertTrue(n.recent(Instant.parse("2026-12-17T12:00:00Z").toEpochMilli()));
        assertFalse(n.recent(Instant.parse("2026-12-17T12:00:01Z").toEpochMilli()));
    }

    private static String textOf(View v) {
        if (v instanceof TextView) return ((TextView) v).getText().toString();
        if (!(v instanceof ViewGroup)) return "";
        ViewGroup g = (ViewGroup) v;
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < g.getChildCount(); i++) text.append(textOf(g.getChildAt(i))).append('\n');
        return text.toString();
    }
}
