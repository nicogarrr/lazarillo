package org.lazarillo.os;

import static org.junit.Assert.assertNotNull;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class HomeSmokeTest {
    @Test
    public void homeRenders() throws Exception {
        HomeActivity activity = Robolectric.buildActivity(HomeActivity.class).setup().get();
        assertNotNull(activity);
        Screenshot.capture(activity.getWindow().getDecorView(), "smoke-home");
    }
}
