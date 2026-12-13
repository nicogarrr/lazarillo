/**
 * @file csi_auth.c
 * @brief HMAC-SHA256 signing of the CSI edge-vitals packet. See csi_auth.h.
 *
 * SHA-256/HMAC are implemented here in plain C (FIPS 180-4 / RFC 2104)
 * instead of calling mbedTLS so that the host test exercises the exact
 * bytes the firmware emits, with no second implementation to diverge.
 * Correctness is pinned by RFC 4231 vectors and by a golden envelope
 * produced by the service signer (csi_wire.sign_edge_vitals) in
 * tests/host/test_csi_auth.c; the Python side pins the same envelope
 * in modules/fusion/test_csi_auth.py.
 */

#include "csi_auth.h"

#include <string.h>

#ifndef CSI_AUTH_HOST_TEST
#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG __attribute__((unused)) = "csi_auth";
#define CSI_AUTH_NVS_NAMESPACE "security"     /* same namespace as ota_psk */
#define CSI_AUTH_NVS_KEY       "csi_auth_key"
#endif

/* Domain separation, identical to csi_wire._AUTH_DOMAIN (NUL included). */
static const uint8_t kDomain[] = "lazarillo/csi-edge-vitals/auth/1";
#define CSI_AUTH_DOMAIN_LEN (sizeof(kDomain)) /* includes the NUL byte */

static char s_key[CSI_AUTH_KEY_MAX_LEN + 1];
static size_t s_key_len;
static csi_auth_state_t s_state = CSI_AUTH_ABSENT;

static void wipe(void *p, size_t n)
{
    volatile uint8_t *v = (volatile uint8_t *)p;
    while (n--) *v++ = 0;
}

/* ------------------------------------------------------------ SHA-256 --- */

typedef struct {
    uint32_t h[8];
    uint64_t total_len;
    uint8_t block[64];
    size_t block_len;
} sha256_ctx_t;

static const uint32_t kSha256K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u,
    0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu,
    0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u,
    0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u,
    0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
};

#define ROTR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha256_compress(sha256_ctx_t *ctx, const uint8_t block[64])
{
    uint32_t w[64];
    for (int i = 0; i < 16; i++) {
        w[i] = ((uint32_t)block[i * 4] << 24) | ((uint32_t)block[i * 4 + 1] << 16) |
               ((uint32_t)block[i * 4 + 2] << 8) | (uint32_t)block[i * 4 + 3];
    }
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = ROTR(w[i - 15], 7) ^ ROTR(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = ROTR(w[i - 2], 17) ^ ROTR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = ctx->h[0], b = ctx->h[1], c = ctx->h[2], d = ctx->h[3];
    uint32_t e = ctx->h[4], f = ctx->h[5], g = ctx->h[6], h = ctx->h[7];
    for (int i = 0; i < 64; i++) {
        uint32_t s1 = ROTR(e, 6) ^ ROTR(e, 11) ^ ROTR(e, 25);
        uint32_t ch = (e & f) ^ (~e & g);
        uint32_t t1 = h + s1 + ch + kSha256K[i] + w[i];
        uint32_t s0 = ROTR(a, 2) ^ ROTR(a, 13) ^ ROTR(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = s0 + maj;
        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    ctx->h[0] += a; ctx->h[1] += b; ctx->h[2] += c; ctx->h[3] += d;
    ctx->h[4] += e; ctx->h[5] += f; ctx->h[6] += g; ctx->h[7] += h;
    wipe(w, sizeof(w));
}

static void sha256_init(sha256_ctx_t *ctx)
{
    static const uint32_t kInit[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u,
    };
    memcpy(ctx->h, kInit, sizeof(kInit));
    ctx->total_len = 0;
    ctx->block_len = 0;
}

static void sha256_update(sha256_ctx_t *ctx, const uint8_t *data, size_t len)
{
    ctx->total_len += len;
    while (len > 0) {
        size_t take = 64 - ctx->block_len;
        if (take > len) take = len;
        memcpy(ctx->block + ctx->block_len, data, take);
        ctx->block_len += take;
        data += take;
        len -= take;
        if (ctx->block_len == 64) {
            sha256_compress(ctx, ctx->block);
            ctx->block_len = 0;
        }
    }
}

static void sha256_final(sha256_ctx_t *ctx, uint8_t out[32])
{
    uint64_t bit_len = ctx->total_len * 8;
    uint8_t pad = 0x80;
    sha256_update(ctx, &pad, 1);
    pad = 0x00;
    while (ctx->block_len != 56) sha256_update(ctx, &pad, 1);
    uint8_t len_be[8];
    for (int i = 0; i < 8; i++) len_be[i] = (uint8_t)(bit_len >> (56 - 8 * i));
    /* Feed the length without counting it in total_len (already saved). */
    for (int i = 0; i < 8; i++) {
        ctx->block[ctx->block_len++] = len_be[i];
        if (ctx->block_len == 64) {
            sha256_compress(ctx, ctx->block);
            ctx->block_len = 0;
        }
    }
    for (int i = 0; i < 8; i++) {
        out[i * 4] = (uint8_t)(ctx->h[i] >> 24);
        out[i * 4 + 1] = (uint8_t)(ctx->h[i] >> 16);
        out[i * 4 + 2] = (uint8_t)(ctx->h[i] >> 8);
        out[i * 4 + 3] = (uint8_t)ctx->h[i];
    }
    wipe(ctx, sizeof(*ctx));
}

/* HMAC-SHA256 over domain || packet, truncated tag written to out_tag. */
static void hmac_tag(const char *key, size_t key_len,
                     const uint8_t packet[CSI_AUTH_PACKET_SIZE],
                     uint8_t out_tag[CSI_AUTH_TAG_SIZE])
{
    uint8_t key_block[64];
    memset(key_block, 0, sizeof(key_block));
    if (key_len > sizeof(key_block)) {
        /* Keys up to CSI_AUTH_KEY_MAX_LEN take this path (RFC 2104). */
        sha256_ctx_t ctx;
        sha256_init(&ctx);
        sha256_update(&ctx, (const uint8_t *)key, key_len);
        sha256_final(&ctx, key_block); /* 32 bytes, rest stays zero */
    } else {
        memcpy(key_block, key, key_len);
    }

    uint8_t pad[64];
    uint8_t inner_digest[32];
    sha256_ctx_t ctx;

    for (int i = 0; i < 64; i++) pad[i] = (uint8_t)(key_block[i] ^ 0x36);
    sha256_init(&ctx);
    sha256_update(&ctx, pad, sizeof(pad));
    sha256_update(&ctx, kDomain, CSI_AUTH_DOMAIN_LEN);
    sha256_update(&ctx, packet, CSI_AUTH_PACKET_SIZE);
    sha256_final(&ctx, inner_digest);

    for (int i = 0; i < 64; i++) pad[i] = (uint8_t)(key_block[i] ^ 0x5c);
    sha256_init(&ctx);
    sha256_update(&ctx, pad, sizeof(pad));
    sha256_update(&ctx, inner_digest, sizeof(inner_digest));
    uint8_t full_tag[32];
    sha256_final(&ctx, full_tag);
    memcpy(out_tag, full_tag, CSI_AUTH_TAG_SIZE);

    wipe(key_block, sizeof(key_block));
    wipe(pad, sizeof(pad));
    wipe(inner_digest, sizeof(inner_digest));
    wipe(full_tag, sizeof(full_tag));
}

/* -------------------------------------------------------------- public --- */

csi_auth_state_t csi_auth_state(void)
{
    return s_state;
}

bool csi_auth_key_valid(const char *key, size_t len)
{
    if (key == NULL || len < CSI_AUTH_KEY_MIN_LEN || len > CSI_AUTH_KEY_MAX_LEN) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        uint8_t c = (uint8_t)key[i];
        if (c < 0x21 || c > 0x7e) return false; /* printable, no whitespace */
    }
    return true;
}

csi_auth_state_t csi_auth_set_key(const char *key, size_t len)
{
    wipe(s_key, sizeof(s_key));
    s_key_len = 0;
    if (key == NULL || len == 0) {
        s_state = CSI_AUTH_ABSENT;
        return s_state;
    }
    if (!csi_auth_key_valid(key, len)) {
        s_state = CSI_AUTH_INVALID;
        return s_state;
    }
    memcpy(s_key, key, len);
    s_key[len] = '\0';
    s_key_len = len;
    s_state = CSI_AUTH_READY;
    return s_state;
}

bool csi_auth_sign_with_key(const char *key, size_t key_len,
                            const uint8_t packet[CSI_AUTH_PACKET_SIZE],
                            uint8_t out[CSI_AUTH_ENVELOPE_SIZE])
{
    if (packet == NULL || out == NULL || !csi_auth_key_valid(key, key_len)) {
        return false;
    }
    memcpy(out, packet, CSI_AUTH_PACKET_SIZE);
    hmac_tag(key, key_len, packet, out + CSI_AUTH_PACKET_SIZE);
    return true;
}

bool csi_auth_sign_vitals(const uint8_t packet[CSI_AUTH_PACKET_SIZE],
                          uint8_t out[CSI_AUTH_ENVELOPE_SIZE])
{
    if (s_state != CSI_AUTH_READY) return false;
    return csi_auth_sign_with_key(s_key, s_key_len, packet, out);
}

#ifndef CSI_AUTH_HOST_TEST
csi_auth_state_t csi_auth_load_from_nvs(void)
{
    char buf[CSI_AUTH_KEY_MAX_LEN + 2]; /* +1 detects an over-long value */
    size_t len = sizeof(buf);
    nvs_handle_t handle;
    esp_err_t err = nvs_open(CSI_AUTH_NVS_NAMESPACE, NVS_READONLY, &handle);
    if (err != ESP_OK) {
        /* No security namespace at all: never provisioned, legacy mode. */
        ESP_LOGI(TAG, "no CSI auth key provisioned: vitals sent unsigned "
                      "(legacy 32B; service must not require udp.auth)");
        return csi_auth_set_key(NULL, 0);
    }
    err = nvs_get_str(handle, CSI_AUTH_NVS_KEY, buf, &len);
    nvs_close(handle);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        ESP_LOGI(TAG, "no CSI auth key provisioned: vitals sent unsigned "
                      "(legacy 32B; service must not require udp.auth)");
        return csi_auth_set_key(NULL, 0);
    }
    if (err != ESP_OK) {
        /* Present but unreadable/over-long: fail closed, do not downgrade. */
        ESP_LOGE(TAG, "CSI auth key present but unreadable (%s): vitals "
                      "suppressed until reprovisioned with "
                      "provision.py --csi-auth-key-file",
                 esp_err_to_name(err));
        wipe(buf, sizeof(buf));
        return csi_auth_set_key("x", 1); /* present but invalid */
    }
    /* len includes the NUL terminator. */
    csi_auth_state_t state = csi_auth_set_key(buf, len > 0 ? len - 1 : 0);
    wipe(buf, sizeof(buf));
    if (state == CSI_AUTH_READY) {
        ESP_LOGI(TAG, "CSI auth key loaded (%u chars): vitals signed "
                      "(48B envelope, service udp.auth)",
                 (unsigned)s_key_len);
    } else if (state == CSI_AUTH_INVALID) {
        ESP_LOGE(TAG, "CSI auth key invalid (need %d-%d printable chars): "
                      "vitals suppressed, NOT downgraded to unsigned; "
                      "reprovision with provision.py --csi-auth-key-file",
                 CSI_AUTH_KEY_MIN_LEN, CSI_AUTH_KEY_MAX_LEN);
    } else {
        ESP_LOGI(TAG, "CSI auth key empty: vitals sent unsigned (legacy 32B)");
    }
    return state;
}
#endif /* CSI_AUTH_HOST_TEST */
