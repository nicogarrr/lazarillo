# Host fusion consumer (local prototype)

Reads actual UWB firmware MQTT status JSON (metres, fix_valid, fix_age_ms,
z_clamped, seq, boot_id) and normalized CSI activity advisory. Rejects invalid,
stale or reordered status. CSI topic is a NEW internal contract, not a claim
that ESP32 CSI publishes MQTT: native CSI firmware outputs ADR-018 UDP, and its
normalization bridge is opt-in and advisory only. CSI activity never becomes a
person-position prior and never suppresses alarms.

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
