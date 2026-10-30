# DIAG_RAW: verificacion de bitfields contra fuente (consultada 2026-10-30; sin hardware)

Fuentes consultadas y que dicen cada una. Ninguna es el manual PDF de Qorvo (no se ha podido leer aqui):

| Campo | Lib actual (`DW3000.cpp`) | Fuente | Veredicto |
|---|---|---|---|
| PAC (IP_DIAG_12 0x0C:0x58) | `& 0xFFF` (12 bits) | dw3000-ng `src/ll.rs` @790fdd65, linea 1358-1359: `IP_DIAG_12`, `ip_nacc, 0, 11` (bits 0..11) | VERIFICADO (fuente tercero generada del manual) |
| DGC_DECISION (0x03:0x60) | `(>>28) & 0x7` | dw3000-ng `ll.rs` lineas 955-956: `DGC_DBG`, `dgc_decision, 28, 30`; dw3xxx `src/ll/reg.rs` linea 736: `DGC_DECISION, 28, 3` | VERIFICADO (dos crates independientes) |
| F1/F2/F3 (IP_DIAG_2/3/4 0x0C:0x30/34/38) | `& 0x3FFFFF` (22 bits) y `>> 2` | Foro Qorvo, personal de Qorvo: "F1, F2, F3 - are all 22 bits [21:0] and they all have 2 fractional bits" (https://forum.qorvo.com/t/dw3000-rx-timestamp-quality/10453). dw3000-ng `ll.rs` 1342-1350 lista `ip_fp1m, 0, 21` | VERIFICADO (nota: dw3000-ng habla de 0..21 = 22 bits; el mismo hilo dice que el pico tiene 21 bits por errata) |
| IP_DIAG_1 / CIR power (0x0C:0x2C) | `& 0x1FF` (9 bits) | dw3000-ng `ll.rs` 1339-1340: `ip_carea, 0, 16` (17 bits). Driver Qorvo para Android (copyright Qorvo), `dw3000_compat_reg.h`: `__ip_diag_1_ipchannelarea_bit_len = 17 (C0), 19 (D0), 19 (E0)`, mascara `0x1ffff / 0x7ffff / 0x7ffff`; `dw3000_core.c` `dw3000_rx_store_rssi` lee IP_DIAG1 como u32 completo | **NO COINCIDE**: la lib trunca a 9 bits un campo de 17 (C0) o 19 bits (D0/E0). NO se modifica (decision del piloto: escala RSSI fuera de alcance); por eso el diagnostico guarda la palabra de 32 bits SIN enmascarar |
| Direcciones | 0x0C:0x2C / 0x58 | Android driver `dw3000_core_reg.h`: `DW3000_IP_DIAG1_ID 0xc002c`, `DW3000_IP_DIAG12_ID 0xc0058` | VERIFICADO |

URLs exactas:
- https://raw.githubusercontent.com/ProfFan/dw3000-ng/790fdd65bc18860ced787fb240c373b1869518b1/src/ll.rs
- https://docs.rs/dw3xxx/latest/src/dw3xxx/ll/reg.rs.html (linea 736)
- https://android.googlesource.com/kernel/google-modules/uwb/+/52aa95f98d90d713bfb3046e9b72d5600da66ebb/kernel/drivers/net/ieee802154/dw3000_compat_reg.h (lineas 78-79)
- .../dw3000_core_reg.h (lineas 1543-1549) y .../dw3000_core.c (`dw3000_rx_store_rssi`, ~1493-1530)
- https://forum.qorvo.com/t/dw3000-rx-timestamp-quality/10453

No verificado: el manual de usuario DW3000 de Qorvo en PDF; el comportamiento real del chip (sin hardware); que `0x1FF` sea un error de la lib y no una limitacion deliberada (los valores reales por revision de chip estan por medir).

Operacion: opt-in UWB_DIAG_RAW, apagado por defecto. Se conserva IP_DIAG1
completo sin cambiar el RSSI existente. /diag incluye boot_id y seq para
correlacionar /status; no hay consumidor nuevo. v solo significa PAC!=0,
no calidad de rango ni prueba de chip. Seis lecturas extra por respuesta.
Minimo SPI teorico:36B/ancla a8MHz=36us,216us/6anclas; excluye software,
CS y planificacion. No se ha medido latencia ni margen RF en placa.
Formatter conserva float finito con9cifras significativas, NaN/Inf=null.
