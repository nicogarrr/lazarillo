# Third-party source and data

CSI selection: ruvnet/RuView import3686bc770f77eb6161d5379861dcd09d7d9a1e4b,
MIT copyright preserved in LICENSE/NOTICE. Path changed from ruview-lite to
Indoor-UWB/modules/csi, retaining git rename history.

vendor/vitals: wifi-densepose-vitals0.3.2 from same imported source. Upstream
Cargo metadata explicitly licenses MIT OR Apache-2.0, preserved here. Edition,
repository and dependency versions expanded from parent workspace declarations;
no claimed new measurement or clinical use. README/upstream attribution retained.
Not integrated into live alarm or linked to DW3000 firmware.

Measurement scripts refer to Zenodo20359063, CC-BY-4.0, not bundled recordings.
See scripts/medicion/RESULTADOS.md for original data description. Data attribution
completion pending source verification. Do not redistribute data without it.

DW3000 GPLv3 driver stays in UWB firmware. CSI remains a separate binary/host
process, communicating data via explicit IPC. This is not a license change.
