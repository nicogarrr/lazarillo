# Scan room lab (isolated prototype)

SIMULADO. Local room visualization and manually confirmed2D walls. No RF
calibration, hardware test, automatic reliable wall extraction or firmware change.

Run `python3 -m http.server 8765` here, open http://localhost:8765.
No backend or upload: PLY is read in the browser. Three.js0.180.0 is vendored
under its MIT license. No CDN or account. Max30MB/500kpoints.

1. Export a conventional mesh/point cloud PLY, NOT a Gaussian splat PLY.
   The header is sniffed before parsing (ply_header.mjs): non-PLY files,
   big-endian binaries, splats (f_dc/opacity/scale/rot properties) and
   >500k vertices are rejected with an explicit reason. Header checks say
   nothing about scan quality, units or drift.
2. Choose Y/Z up and meters per input unit. Confirm a known distance externally.
   Defaults are assumptions, never measurements. Applying a transform resets walls.
   Very small (<0.5 m) or large (>60 m) resulting spans only trigger a soft
   scale warning; they prove nothing by themselves.
3. Mark wall segments on floor plane. Leave door gaps. Export room-walls.json.
4. `python3 geometry.py room-walls.json --ray 0 1 2 1` counts strict crossings.

## Casa tipo ES 88 m² (CC0)

The "Casa tipo ES 88 m²" button renders the wind tunnel's Spanish typology
(`tests/sim/houses/layouts/es_t3_88.json`, CC0-1.0) as a point scene: 24 walls
with door openings, 7 zone floors, simple furniture and the tunnel's 6 DESIGN
anchors (2,4 m ceiling + 0,35 m low). It is a synthetic typology, NOT a real
dwelling or cadastral plan; no real measurements stand behind it. The module
`casa_tipo.mjs` is generated from the layout with `make_casa_tipo_mjs.py`
(reproducible); edit the layout JSON and regenerate, never the .mjs by hand.
   Tangency, endpoints and collinearity are ambiguous and not counted.

The adapter matches anchor_house.py's strict2D crossing convention, but does
NOT replace its WALLS or set net.h Link.nlos. Future explicit experiment could
pass the resulting function into the Python simulator. Material, thickness,
glass, multipath, signal loss and NLOS bias cannot be learned from geometry alone.
An actual scan is still needed to validate axis, scale, scan holes and drift.
Anchors/tag in viewer are fixed DEMO assumptions, not registered positions.
Walls are hand-marked, not inferred automatically. USDZ/E57/LAS unsupported here.

Official format references (checked2026-10-30):
- https://threejs.org/docs/pages/PLYLoader.html
- https://learn.poly.cam/hc/en-us/articles/27756102599572-What-File-Types-Can-Polycam-Export
- https://scaniverse.com/support
- https://www.nianticspatial.com/faq/scaniverse
- https://developer.apple.com/documentation/roomplan

Polycam currently restricts pointcloud exports to Business/Enterprise. Legacy
Scaniverse support describes PLY/LAS export and free on-device features, while
new Niantic cloud plans use credits. Check the local app's export menu before
scanning. No subscription or cloud processing authorized. No iPhone model
capability verified by this prototype.

Real data validation (not iPhone): see evidence/SOURCE.md and
validate_real_scan.py. Requires numpy for that optional offline validation.
The public derivative loaded200,615binaryPLY points. Axis/floor assumptions
and lack of independently verified metric scale are preserved in evidence.
Candidate plane extraction is NOT full wall segmentation: it can span gaps,
include furniture and miss doors. It is not used automatically as an obstruction.

## Shared zone layer (simulation only)
`python3 test_zones.py` checks synthetic home and court fixtures. zones.py
delegates validation/lookup to the single source `mqtt/zones_core.py` (same as
product/HA and eldercare): boundary/outside/equal-priority overlap/stale is
UNKNOWN, `priority` breaks nested-zone ties, and optional `z_min`/`z_max` only
filter when a finite z is passed (pass None when UWB z is clamped). It produces an MQTT PREVIEW but never connects or sends.
Estancia dwell and immobility are experimental indicators; sample gaps reset
history. No fall inference, clinical guarantee or safety alert. Sport position
uses explicit synthetic court coordinates, not verified regulations or accuracy.
No Home Assistant integration is installed and no real scan is registered to
these synthetic zones. Raw coordinates must be transformed/registered first.
See evidence/three-use-preview.json for replay output. Polygons currently must
be simple (no self intersections), manually checked; no automatic room inference.

## Registration flow (manual prototype)
1. Load PLY, explicitly select vertical axis and floor coordinate.
2. Click two ground-plane points and enter their KNOWN HORIZONTAL distance.
   This rescales coordinates and clears previous walls/anchors. It does NOT
   fix scan drift, tilt or nonuniform distortion. Check a second measured span.
3. For each of6anchors: select ID, enter measured antenna-center height above
   floor, click its ground projection. Perspective picking is not a survey.
4. Export6anchors. JSON sorted byID contains review-only anchorsPos. Nothing is
   flashed, sent or saved into actual firmware. Orange marks are manual inputs;
   blue/yellow objects remain demo and are NOT registered UWB data.
5. Validate pairwise distances and an independent control point before any use.

Court: few walls and long scan paths make wall-based registration weak. Use
surveyed line intersections/corners and stable ground control, multiple measured
baselines, and separate anchor heights. A single baseline cannot correct drift
across a large court. iPhone scan accuracy/coverage remains untested. Do not infer
anchor coordinates from appearance alone. Anchor IDs/antenna centers require
physical identification or markers and independent measurements.

## Tanda: top view, quality, court
Top view is an interactive perspective camera looking down, not a surveyed
orthophoto. Floor picking remains explicit. Quality checks use heuristic
minimum pair separation0.1m, XY triangle area0.05m² and height diversity0.2m.
They flag coincident/collinear/weak-height arrangements; absence of warnings
is NOT good GDOP, precision or coverage proof. Needs solver-based evaluation
and independent physical measurements. Export includes quality warnings.

Court button creates a rectangle with user-declared dimensions, defaults20x10
are synthetic, not regulatory. It clears anchor registration. Perimeter is
COURT_BOUNDARY_NOT_RF_WALL in JSON and must NEVER be treated as an RF wall.
Scan registration to this court still needs ground control and checks; button
does not align the real scan, identify court corners or erase scan distortion.


## Input robustness, mobile and review export (batch 2026-10-31)

- Marking uses short tap/click only: a drag (>10px or >800ms) moves the view
  and does NOT mark. Zoom and pan stay active while marking (only rotation is
  disabled). Prototype thresholds, not measured with real users.
- Mobile (<700px): viewer first, collapsible sections, full-width controls with
  44px tap targets. Verified with headless screenshots at 390x844 and
  1280x900, NOT on a physical phone or with real touch gestures.
- "Exportar revision" writes scan-review-<date>.json: one local JSON with
  walls, registered anchors, transform, quality check (when 6 anchors exist)
  and the pending-verification list. HUMAN REVIEW ONLY; nothing leaves the
  browser or feeds firmware, simulator or MQTT.
- Tests: test_registration.mjs, test_ply_header.mjs (12 assertions on synthetic
  headers), test_geometry.py, test_zones.py, test_casa_tipo.mjs (spatial
  regression: no duplicate collinear wall fills a door opening, in the point
  cloud or the plan) and test_browser.mjs (real headless
  Chrome, synthetic PLYs) run in CI (ci.yml). No automated touch-gesture
  tests and no large real-PLY regression yet.
