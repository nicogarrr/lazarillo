package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Navegador tras flag apagado, lista blanca y antibanco (PR5). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class BrowserPolicyTest {

    private static final Set<String> BANKS = new HashSet<>(
            Collections.singletonList("bancosantander.es"));
    private static final long NO_CALL = Long.MAX_VALUE;

    @Test
    public void offByDefaultBlocksEverything() {
        assertFalse(BrowserPolicy.ENABLED_BY_DEFAULT);
        assertEquals(BrowserPolicy.Decision.BLOCK_DISABLED, BrowserPolicy.decide(
                false, "example.com", Collections.emptySet(), BANKS, NO_CALL));
    }

    @Test
    public void allowlistWhenFamilySetsOne() {
        Set<String> white = new HashSet<>(Collections.singletonList("elpais.com"));
        assertEquals(BrowserPolicy.Decision.ALLOW, BrowserPolicy.decide(
                true, "elpais.com", white, BANKS, NO_CALL));
        assertEquals(BrowserPolicy.Decision.BLOCK_NOT_ALLOWLISTED, BrowserPolicy.decide(
                true, "otro.com", white, BANKS, NO_CALL));
        // Sin lista blanca, una web normal pasa.
        assertEquals(BrowserPolicy.Decision.ALLOW, BrowserPolicy.decide(
                true, "otro.com", Collections.emptySet(), BANKS, NO_CALL));
    }

    @Test
    public void fakeBankLookalikesBlocked() {
        assertEquals(BrowserPolicy.Decision.BLOCK_BANK_LOOKALIKE, BrowserPolicy.decide(
                true, "bancosantander-seguro.com", Collections.emptySet(), BANKS, NO_CALL));
        assertEquals(BrowserPolicy.Decision.BLOCK_BANK_LOOKALIKE, BrowserPolicy.decide(
                true, "bancosantanderr.es", Collections.emptySet(), BANKS, NO_CALL));
    }

    @Test
    public void realBankBlockedDuringAndAfterCall() {
        assertEquals(BrowserPolicy.Decision.BLOCK_BANK_DURING_CALL, BrowserPolicy.decide(
                true, "bancosantander.es", Collections.emptySet(), BANKS, -1L));
        assertEquals(BrowserPolicy.Decision.BLOCK_BANK_DURING_CALL, BrowserPolicy.decide(
                true, "bancosantander.es", Collections.emptySet(), BANKS, 60_000L));
        assertEquals(BrowserPolicy.Decision.ALLOW, BrowserPolicy.decide(
                true, "bancosantander.es", Collections.emptySet(), BANKS, 3 * 60_000L));
    }
}
