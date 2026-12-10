// Mock host de la cabecera mbedTLS usada por el sketch: la API md (HMAC
// one-shot) sobre la implementacion de REFERENCIA compartida (hmac_ref.h,
// validada con RFC 4231 caso 1 en test_tag.cpp). En produccion NO se usa:
// el dispositivo compila contra el mbedTLS real del core ESP32 (primitiva
// de plataforma, jamas sustituida). Firma int y codigo 0 = exito, como la
// API real, para que el fail-closed del sketch se ejercite de verdad.
#pragma once
#include <cstddef>
#include <cstdint>
#include "../hmac_ref.h"

typedef int mbedtls_md_type_t;
#define MBEDTLS_MD_SHA256 4

typedef void mbedtls_md_info_t;

static inline const mbedtls_md_info_t* mbedtls_md_info_from_type(mbedtls_md_type_t t) {
    (void)t;
    return reinterpret_cast<const mbedtls_md_info_t*>(0x1);  // no nulo, como la real
}

static inline int mbedtls_md_hmac(const mbedtls_md_info_t* info,
                                  const uint8_t* key, size_t klen,
                                  const uint8_t* data, size_t dlen, uint8_t* out) {
    if (info == nullptr) return -1;  // la API real falla con info nula
    hmac_sha256_ref(key, klen, data, dlen, out);
    return 0;
}
