# Driver audit, 2026-10-30

Only antenna-delay byte width, low-byte read8bit, and SPI transfer length are
changed here. Tests extract actual library functions, emulate registers/SPI,
and verify mutations are detected. No hardware test or RF claim.

Primary Qorvo-authored Linux implementation setrxantennadelay and
settxantennadelay write16. No source implementation copied into this library.
The local read() returns uint32_t little-endian, therefore read8bit uses bits7:0.
The local payload array has header_size+payload_bytes entries, so clocking
2+payload_bytes when header_size=1 reads past the array.

RSSI changes remain DEFERRED. Qorvo core reads CIR32 and PAC16 but defines
IP_DIAG12_MASK=0xFFF (12 meaningful bits); reading16 is not evidence of16
meaningful bits. Qorvo chip_c0 uses2^21 scaling, chip_d0/e0 uses2^17.
A generic 32-bit power fix retaining hardcoded2^21 cannot establish correct
absolute RSSI on unknown chip revision. Need live DEVID/revision and manual
match before changing diagnostic scale/NLOS decisions. Historical CSVs
cannot establish chip register behavior.

Sources read (Qorvo copyright, GPLv2/commercial; used for verification only):
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_core.c
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_c0.c
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_c0.h
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_d0.c
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_d0.h
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_e0.c
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_chip_e0.h
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_core_reg.h

Forum recipe (community, older revision): https://forum.qorvo.com/t/about-dw3000-rx-power/10994

## Host-checked hardening (2026-10-30)

- OTP crystal trim is masked to six bits. Qorvo-authored Linux driver reads
  `otp->xtal_trim = val & DW3000_XTAL_TRIM_BIT_MASK`; register header defines
  mask `0x3F`. This prevents an arbitrary upper OTP value widening the write.
  No actual OTP value with high bits has been observed on these boards.
- TX_FCTRL length RMW writes four bytes explicitly. The old size-by-value
  overload could retain length bits8-9 after a long frame followed by a short
  one. Current application frames are3/4/7/12bytes; this is latent hardening,
  not a fix to an observed ranging failure.
- PAC=0 returns the existing tag sentinel -120dBm instead of dividing by zero.
  This is unavailable signal data, not a calibrated weak-power measurement.
  Six historical CSV rows contain inf; PAC=0 as their cause remains a hypothesis.
  Chip-revision-dependent absolute RSSI scaling remains deferred.

Tests extract the actual functions and use byte-addressed simulated registers.
Six mutations are detected. They do not validate electrical SPI or hardware.
Sources already used in this audit:
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_core.c
https://android.googlesource.com/kernel/google-modules/uwb/+/refs/heads/android-gs-bluejay-5.10-android13-qpr3-beta1/kernel/drivers/net/ieee802154/dw3000_core_reg.h
