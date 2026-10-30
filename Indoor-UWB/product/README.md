# One integration entry, one configuration (OFFLINE)

From repository root:

```
python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --input Indoor-UWB/product/examples/demo.jsonl
```

This is an executable integration of actual modules, not a second algorithm:
strict UWB status consumer → shared frame/positions → zones/HA simulated broker
+ eldercare state → independent UWB baseline with IMU disabled. CSI advisory
shares the consumer, not identity or alarm authority. A single configuration
contains plan, anchor coordinates, node-zone mapping, frame, solver, age limit
and OFFLINE mode. PLY/scan import still needs manual geometry/anchor registration
review; no automatic scan→installed configuration claim.

Output JSONL includes offline evidence, mode, advisory, rules and simulated HA
messages. No sockets, cloud, real MQTT publication, messages to caregivers or
clinical claims. The alternative ESPHome firmware is not the primary runtime.
Optional GTSAM/Open3D are offline tools, not automatic steps in this entry.

5tests verify actual module imports, simulated publication, disabled IMU,
stale/frame/retained rejection and per-boot state isolation. Common test runner
includes them. The demo is synthetic, not Nico's house or measured anchors.

Remaining: live MQTT/UDP merged service, secure broker/auth, source freshness,
node/tag association, installer workflow, survey/config approval, wall/zone UI,
real HA end-to-end, clinical/safety validation and release packaging. Missing
or invalid fixes are rejected, not zero-motion evidence; this offline prototype
still needs a scheduler for prolonged no-data alerts without incoming messages.
