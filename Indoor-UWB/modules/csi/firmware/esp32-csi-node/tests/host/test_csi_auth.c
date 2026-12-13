/**
 * Host tests for the CSI vitals signer (main/csi_auth.c).
 *
 * The envelope must match the host service byte for byte
 * (modules/fusion/csi_wire.py sign/verify_edge_vitals). The golden
 * envelope below was produced by that Python signer for the same key
 * and packet; modules/fusion/test_csi_auth.py pins the same bytes on
 * the service side, so neither side can drift alone.
 */
#include <stdio.h>
#include <string.h>

#include "csi_auth.h"

static int failures;
#define CHECK(cond, msg) do { \
    if (!(cond)) { printf("FAIL: %s (%s:%d)\n", msg, __FILE__, __LINE__); failures++; } \
} while (0)

static const char kKey[] = "clave-nodo-uno-de-prueba-0123456789abcdef";
static const char kOtherKey[] = "clave-nodo-dos-de-prueba-0123456789abcdef";

/* edge_vitals_pkt_t: magic 0xC5110002, node 1, flags presence,
 * br 1200, hr 700000, rssi -50, count 1, motion 0.1f, presence 3.0f,
 * ts_ms 1000, reserved 0 (little-endian, csi_wire.STRUCT_FORMAT). */
static const uint8_t kPacket[32] = {
    0x02, 0x00, 0x11, 0xc5, 0x01, 0x01, 0xb0, 0x04,
    0x60, 0xae, 0x0a, 0x00, 0xce, 0x01, 0x00, 0x00,
    0xcd, 0xcc, 0xcc, 0x3d, 0x00, 0x00, 0x40, 0x40,
    0xe8, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};
/* csi_wire.sign_edge_vitals(kKey, kPacket) */
static const uint8_t kGoldenTag[16] = {
    0xe2, 0x19, 0xba, 0x7f, 0xc3, 0x93, 0xd1, 0x51,
    0x47, 0x30, 0xee, 0x1e, 0x91, 0xc4, 0xe4, 0x09,
};

static void test_golden_envelope_matches_service(void)
{
    uint8_t out[CSI_AUTH_ENVELOPE_SIZE];
    memset(out, 0xa5, sizeof(out));
    CHECK(csi_auth_sign_with_key(kKey, strlen(kKey), kPacket, out),
          "sign with service key");
    CHECK(memcmp(out, kPacket, sizeof(kPacket)) == 0, "packet verbatim");
    CHECK(memcmp(out + 32, kGoldenTag, sizeof(kGoldenTag)) == 0,
          "tag matches csi_wire.sign_edge_vitals golden");

    uint8_t other[CSI_AUTH_ENVELOPE_SIZE];
    CHECK(csi_auth_sign_with_key(kOtherKey, strlen(kOtherKey), kPacket, other),
          "sign with other node key");
    CHECK(memcmp(other + 32, kGoldenTag, sizeof(kGoldenTag)) != 0,
          "other node key gives a different tag");

    uint8_t tampered[32];
    memcpy(tampered, kPacket, sizeof(tampered));
    tampered[5] ^= 0x01; /* flags */
    CHECK(csi_auth_sign_with_key(kKey, strlen(kKey), tampered, other),
          "sign tampered packet");
    CHECK(memcmp(other + 32, kGoldenTag, sizeof(kGoldenTag)) != 0,
          "tampering changes the tag");
}

static void test_key_validation_mirrors_service_window(void)
{
    char key[CSI_AUTH_KEY_MAX_LEN + 2];
    memset(key, 'a', sizeof(key));

    CHECK(!csi_auth_key_valid(key, CSI_AUTH_KEY_MIN_LEN - 1), "31 rejected");
    CHECK(csi_auth_key_valid(key, CSI_AUTH_KEY_MIN_LEN), "32 accepted");
    CHECK(csi_auth_key_valid(key, CSI_AUTH_KEY_MAX_LEN), "128 accepted");
    CHECK(!csi_auth_key_valid(key, CSI_AUTH_KEY_MAX_LEN + 1), "129 rejected");
    CHECK(!csi_auth_key_valid(NULL, 64), "NULL rejected");
    CHECK(!csi_auth_key_valid("", 0), "empty rejected");

    memcpy(key, kKey, strlen(kKey));
    key[10] = ' ';
    CHECK(!csi_auth_key_valid(key, strlen(kKey)), "space rejected");
    key[10] = '\n';
    CHECK(!csi_auth_key_valid(key, strlen(kKey)), "newline rejected");
    key[10] = (char)0x7f;
    CHECK(!csi_auth_key_valid(key, strlen(kKey)), "DEL rejected");

    uint8_t out[CSI_AUTH_ENVELOPE_SIZE];
    CHECK(!csi_auth_sign_with_key("corta", 5, kPacket, out),
          "short key does not sign");
    CHECK(!csi_auth_sign_with_key(kKey, strlen(kKey), NULL, out),
          "NULL packet does not sign");
    CHECK(!csi_auth_sign_with_key(kKey, strlen(kKey), kPacket, NULL),
          "NULL out does not sign");
}

static void test_long_key_hmac_path(void)
{
    /* Keys over the 64-byte HMAC block are hashed first (RFC 2104);
     * a 128-char key must sign deterministically and differ from its
     * 64-char prefix. */
    char long_key[CSI_AUTH_KEY_MAX_LEN + 1];
    memset(long_key, 'k', CSI_AUTH_KEY_MAX_LEN);
    long_key[CSI_AUTH_KEY_MAX_LEN] = '\0';
    uint8_t a[CSI_AUTH_ENVELOPE_SIZE], b[CSI_AUTH_ENVELOPE_SIZE];
    CHECK(csi_auth_sign_with_key(long_key, CSI_AUTH_KEY_MAX_LEN, kPacket, a),
          "128-char key signs");
    CHECK(csi_auth_sign_with_key(long_key, CSI_AUTH_KEY_MAX_LEN, kPacket, b),
          "128-char key signs again");
    CHECK(memcmp(a, b, sizeof(a)) == 0, "deterministic");
    CHECK(csi_auth_sign_with_key(long_key, 64, kPacket, b), "64-char prefix signs");
    CHECK(memcmp(a + 32, b + 32, 16) != 0, "long key is not its prefix");
}

static void test_state_machine_fail_closed(void)
{
    uint8_t out[CSI_AUTH_ENVELOPE_SIZE];

    CHECK(csi_auth_set_key(NULL, 0) == CSI_AUTH_ABSENT, "no key -> ABSENT");
    CHECK(csi_auth_state() == CSI_AUTH_ABSENT, "state ABSENT");
    CHECK(!csi_auth_sign_vitals(kPacket, out), "ABSENT does not sign");

    CHECK(csi_auth_set_key("", 0) == CSI_AUTH_ABSENT, "empty -> ABSENT");

    CHECK(csi_auth_set_key(kKey, strlen(kKey)) == CSI_AUTH_READY,
          "valid key -> READY");
    CHECK(csi_auth_sign_vitals(kPacket, out), "READY signs");
    CHECK(memcmp(out + 32, kGoldenTag, sizeof(kGoldenTag)) == 0,
          "stored-key tag matches golden");

    /* Present but invalid: INVALID, and signing stays off. The caller
     * suppresses vitals in this state instead of downgrading. */
    CHECK(csi_auth_set_key("corta", 5) == CSI_AUTH_INVALID,
          "short provisioned key -> INVALID");
    CHECK(!csi_auth_sign_vitals(kPacket, out), "INVALID does not sign");

    /* Recovery: a later valid provision signs again. */
    CHECK(csi_auth_set_key(kKey, strlen(kKey)) == CSI_AUTH_READY,
          "reprovision -> READY");
    CHECK(csi_auth_sign_vitals(kPacket, out), "READY signs after recovery");

    CHECK(csi_auth_set_key(NULL, 0) == CSI_AUTH_ABSENT, "clear -> ABSENT");
    CHECK(!csi_auth_sign_vitals(kPacket, out), "cleared key does not sign");
}

int main(void)
{
    test_golden_envelope_matches_service();
    test_key_validation_mirrors_service_window();
    test_long_key_hmac_path();
    test_state_machine_fail_closed();
    if (failures) {
        printf("test_csi_auth: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_csi_auth: all checks passed\n");
    return 0;
}
