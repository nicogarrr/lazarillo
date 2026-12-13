/**
 * @file csi_auth.h
 * @brief Node authentication for the CSI edge-vitals UDP packet.
 *
 * Byte-for-byte mirror of the host service verifier
 * (Indoor-UWB/modules/fusion/csi_wire.py, sign/verify_edge_vitals):
 * the signed envelope is the 32-byte edge_vitals_pkt_t followed by the
 * first 16 bytes of HMAC-SHA256(key, domain || packet), where domain is
 * "lazarillo/csi-edge-vitals/auth/1" plus a NUL byte. The key is the
 * per-node secret the service loads outside the repo (udp.auth
 * node_secrets); the same text must be provisioned on the node
 * (provision.py --csi-auth-key-file) into NVS security/csi_auth_key.
 *
 * Posture, decided once at load:
 *   ABSENT  - no key provisioned: legacy unsigned 32-byte packet, as
 *             before (simulation/dev, service without udp.auth).
 *   READY   - valid key: only the signed 48-byte envelope is sent.
 *   INVALID - a key IS provisioned but unusable (too short/long or
 *             non-printable): vitals are NOT sent at all. A broken
 *             provision must never silently downgrade to unsigned,
 *             which the service would either reject or, worse, accept
 *             in legacy mode while the operator believes auth is on.
 *
 * This module is pure C with no ESP-IDF dependency in the signing path
 * so the host test compiles the exact code the firmware runs; only
 * csi_auth_load_from_nvs() touches NVS/esp_log and is compiled out
 * under CSI_AUTH_HOST_TEST.
 */
#ifndef CSI_AUTH_H
#define CSI_AUTH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define CSI_AUTH_PACKET_SIZE   32  /* edge_vitals_pkt_t, csi_wire.SIZE */
#define CSI_AUTH_TAG_SIZE      16  /* truncated HMAC, csi_wire.AUTH_TAG_SIZE */
#define CSI_AUTH_ENVELOPE_SIZE (CSI_AUTH_PACKET_SIZE + CSI_AUTH_TAG_SIZE)
/* Service minimum is 32 characters (csi_wire.MIN_NODE_KEY_LEN). The
 * firmware cap bounds the NVS string buffer; provision.py enforces the
 * same window, so generate the node secret inside it (e.g. 64 hex). */
#define CSI_AUTH_KEY_MIN_LEN   32
#define CSI_AUTH_KEY_MAX_LEN   128

typedef enum {
    CSI_AUTH_ABSENT = 0,
    CSI_AUTH_READY,
    CSI_AUTH_INVALID,
} csi_auth_state_t;

/** Current posture; ABSENT until a key is set/loaded. */
csi_auth_state_t csi_auth_state(void);

/**
 * Validate a candidate key without storing it: 32..128 bytes of
 * printable ASCII without whitespace. The service secret is text
 * (secretos.load_secret); restricting the node copy to printable
 * ASCII keeps the NVS/CSV round-trip byte-exact.
 */
bool csi_auth_key_valid(const char *key, size_t len);

/**
 * Store the node key (copied; caller may wipe its buffer). A NULL or
 * empty key means "not provisioned" -> ABSENT. A present but invalid
 * key -> INVALID and the stored copy is zeroed. Returns the state.
 */
csi_auth_state_t csi_auth_set_key(const char *key, size_t len);

/**
 * Sign one 32-byte vitals packet into out[48] with the stored key.
 * Returns false unless state is READY (and args are non-NULL); on
 * false nothing is written beyond what the caller already had.
 */
bool csi_auth_sign_vitals(const uint8_t packet[CSI_AUTH_PACKET_SIZE],
                          uint8_t out[CSI_AUTH_ENVELOPE_SIZE]);

/**
 * Stateless signing with an explicit key, for tests and tooling.
 * Same validation and envelope as csi_auth_sign_vitals().
 */
bool csi_auth_sign_with_key(const char *key, size_t key_len,
                            const uint8_t packet[CSI_AUTH_PACKET_SIZE],
                            uint8_t out[CSI_AUTH_ENVELOPE_SIZE]);

#ifndef CSI_AUTH_HOST_TEST
/**
 * Load security/csi_auth_key from NVS and log the resulting posture
 * (never the key). Call once at boot, after nvs_flash_init().
 * Returns the state; ABSENT is a normal legacy boot, INVALID is an
 * operator error that suppresses vitals until reprovisioned.
 */
csi_auth_state_t csi_auth_load_from_nvs(void);
#endif

#endif /* CSI_AUTH_H */
