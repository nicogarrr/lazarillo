# One Lazarillo repo, explicit component boundaries

The upstream code (3 repositories + 1 vendored library, see `UPSTREAM.md`) is
already in this repository; this document provides a single test entry and
manifest rather than copying it a second time.

- Active UWB: Indoor-UWB.
- Selected CSI and range-constraint fusion: Indoor-UWB/modules/csi (origin MIT/NOTICE kept).
- Scan/terrain/registration lab: Indoor-UWB/tools/scan-room.
- RuView full parallel tree removed (e029756c) after tested selection. Inventory
  and the 10 gitlink IDs are retained in modules/csi/provenance; original history
  remains. There are no submodules and no `.gitmodules` in this repo.

No remote repository is deleted/archived; original git history/licenses remain,
and no unrelated RuView upstream workflow is copied to pretend release completeness.
Original Indoor-UWB origin may still exist remotely. Archiving it is a separate
owner decision, not necessary to build in Lazarillo.

`bash scripts/test_lazarillo.sh quick` runs `contracts/tests/run_contract_tests.sh`,
zone/geometry/registration and Rust constraint tests. `full` additionally runs
the UWB bank, web browser smoke and CSI core with CJSON_DIR pinned to 1.7.19.
Delivery contract remains a separate known
incomplete release check, not hidden as a pass. ESP32 compile is its own existing
script; there is no board or live integration proof.

## Sensor boundaries (design, not live fusion)

Shared frame: meters, x/y plan and z height relative to declared floor; source
and transform must travel with observations. Scan is static geometry. Manual
anchor registration is unverified until checked independently. UWB supplies
position/ranges with timestamp, boot ID, tag ID, age and quality. CSI supplies
room/node activity evidence, not a named person's position or a reason to
suppress an alarm. Unknown person/node association stays unknown.

IMU is OPTIONAL DESIGN ONLY: no new sensor assumed or purchased. A future sample
would need tag_id, boot_id, monotonic timestamp, frame/orientation, acceleration
units and calibration. No IMU sample is synthesized as physical evidence, no
integration-by-acceleration is presented as accurate position. Missing/stale IMU
cannot turn into zero-motion evidence; gravity, bias and drift require checks.

Future explicit fusion experiment should reject wrong frame/identity, stale or
out-of-order inputs, preserve missingness and compare UWB-only against a fused
baseline on labeled datasets. Indoor sport, HA zones and elder-care workflows
share geometry but NOT clinical validity. Falls are not inferred from scan or
immobility. No default changes or broker/account integration in this prototype.

Actual integration: the Rust lazarillo module accepts typed UWB observations and an explicitly associated CSI prior, validates identity/boot/frame/age/numeric values, then invokes the extracted solver. Synthetic tests cover that call. No live transport, CSI person association, anchor geometry certification or IMU driver is claimed.
