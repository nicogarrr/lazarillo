# Host fusion consumer (local prototype)

Reads actual UWB firmware MQTT status JSON (metres, fix_valid, fix_age_ms,
z_clamped, seq, boot_id) and normalized CSI edge-vitals. A `z_clamped=true`
fix is ACCEPTED for x/y (firmware `fix_valid` is kept) but marked
`z_valid=false`; that z is never used for height rules or 3D refinement. Rejects invalid,
stale or reordered status. The real CSI path is the firmware's 32-byte UDP
edge-vitals packet (`ingest_udp`); the MQTT topic
`lazarillo/csi/<node>/activity` is LEGACY/TEST-ONLY because no firmware
publishes it. CSI never becomes a person-position prior and never suppresses
alarms.

Offline default: JSONL stdin records with topic/payload. Opt-in broker mode
`python3 consumer.py --config experiment.json --solver PATH --broker localhost`
subscribes only, writes result stdout, never publishes. Do not run it on an
account/network without owner approval. No broker auto-discovery, no cloud.

Config keys: anchors_m (map numeric anchor-ID strings to surveyed xyz metres),
zone_nodes (CSI node ID to zone string). Config is operator-supplied; no scan
coordinate is installed automatically. Missing CSI remains unknown.

Current live UWB status lacks per-range age/uncertainty and surveyed frame ID.
It therefore stays UWB_ONLY_CSI_ADVISORY, not falsely refined. Synthetic host
experiments can explicitly add evidence=SIMULATED and experiment_ranges
(anchor_id, range_m, uncertainty_m, quality). Those invoke the actual Rust
solver through a separate executable/IPC and output a simulated label.
Separate binaries preserve UWB GPL-driver boundary. No clinical validation.

Safety on the solver boundary: the frame key comes from the payload
`frame_id` or the product config, validated as u32 or a deterministic FNV-1a
string namespace (never hardcoded 1). There is no device capture timestamp in
the current status, so the solver `at_ns` is labelled RECEIVE time
(`range_time_basis=RECEIVE_TIME`), not an invented device clock. The result
carries `rms_residual_sigma` and `rejected_anchors`. If the solver exits
non-zero, is missing, times out (`solver_timeout_s`, 2 s default) or returns
non-finite output, the consumer does NOT kill the pipeline: it returns the
validated UWB-only fix with
`mode=UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED`, `refined=false` and an `error`.
CSI freshness uses `csi_max_age_ms` (2000 ms default), independent from
the UWB `max_age_ms`; a ~1 Hz CSI stream no longer expires between packets.
CSI never suppresses alarms on any path.

`bash scripts/test_lazarillo.sh quick` builds the Rust consumer and exercises
firmware-shaped UWB JSON, CSI advisory/expiry, Rust IPC and invalid inputs.
Transport tests are not hardware evidence. IMU remains absent/design-only.

UDP bridge now parses the actual32-byte little-endian edge_vitals_pkt_t
magic0xC5110002 from retained firmware header. Opt-in --udp-port, bound localhost
by default, with config udp_sources {node_string:source_ip} allowlist. UDP is
unauthenticated even with IP allowlist, so activity is advisory/untrusted. Strict
length/magic/numeric/source and increasing device uptime; reset/reorder/wrap
requires operator restart. No boot ID exists on wire, so device_boot UNKNOWN.
Freshness is receive age only, not proven device capture age. Retained MQTT is
rejected to avoid treating historical values as current. No sockets used in tests.

Refined z is gated by `z_observability.assess_z` before it can be used
downstream: a finite solver number is not proof the height was measured.
The gate uses only the anchors the solver actually used (rejected anchors
excluded) and the declared per-range `uncertainty_m`: it rejects when the
CRLB sigma_z exceeds 0.25 m (the proposed z RMSE threshold in
`docs/PROTOCOLO_Z.md`, still pending real capture) or when near-coplanar
anchors admit a mirror position inside the plausible tag-height band,
even if sigma_z is small. A rejected z becomes `null` with
`z_valid=false` and `z_observability` explaining why, while refined x/y is
kept, exactly like `z_clamped`. Without experiment ranges there is no
geometry to judge: `z_observability.status=UNKNOWN` and the firmware z is
left as-is. `test_z_fusion_dataset.py` checks with a seeded Monte Carlo
dataset that the classification predicts real estimator z error (mirror
attraction included); simulation only, not hardware evidence.

BLE bracelet host contract (`ble_band.py`, iter9): a Python mirror of the
kiosk's 20-byte v1 frame (`BleFrames.java`/`BandEvent.java`) — same
kind/certainty/room/zone-state tables, absent fields stay `null` (never a
guessed 0), malformed frames fail closed, and a shared golden vector pins
both sides. Observations (`lazarillo/ble-band/observation/1`) travel on
`lazarillo/band/<tag>/event` and are advisory only: `tag_id` is not a
person (`ble_person_association=UNKNOWN`), fall certainty is only what the
source asserted, and BLE never touches position, mode or alarms
(`alarm_control=NONE`). There is still NO real bracelet or firmware
producer: the only producer is `SimulatedBleBandProducer`, scripted and
explicit, and everything it emits is labelled `source=bridge-sim`,
`evidence=SIMULATED`, `simulated=true` — validation rejects any attempt
to dress simulated data as real (or vice versa). The whole path is behind
the `ble_band_enabled` flag, **off by default** (config key of the same
name; `ble_max_age_ms`, 120 s default, bounds advisory freshness by
receive age only). With the flag off the consumer rejects the band topic
loudly instead of swallowing it; turning it on in a real house still
requires a real bracelet that speaks the v1 frame and hardware
validation that does not exist yet.
