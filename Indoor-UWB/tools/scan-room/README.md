# Scan room lab (isolated prototype)

SIMULADO. Local room visualization and manually confirmed2D walls. No RF
calibration, hardware test, automatic reliable wall extraction or firmware change.

Run `python3 -m http.server 8765` here, open http://localhost:8765.
No backend or upload: PLY is read in the browser. Three.js0.180.0 is vendored
under its MIT license. No CDN or account. Max30MB/500kpoints.

1. Export a conventional mesh/point cloud PLY, NOT a Gaussian splat PLY.
2. Choose Y/Z up and meters per input unit. Confirm a known distance externally.
   Defaults are assumptions, never measurements. Applying a transform resets walls.
3. Mark wall segments on floor plane. Leave door gaps. Export room-walls.json.
4. `python3 geometry.py room-walls.json --ray 0 1 2 1` counts strict crossings.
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
maps a valid fresh position to one polygon; boundary/outside/overlap/stale
becomes UNKNOWN. It produces an MQTT PREVIEW but never connects or sends.
Estancia dwell and immobility are experimental indicators; sample gaps reset
history. No fall inference, clinical guarantee or safety alert. Sport position
uses explicit synthetic court coordinates, not verified regulations or accuracy.
No Home Assistant integration is installed and no real scan is registered to
these synthetic zones. Raw coordinates must be transformed/registered first.
See evidence/three-use-preview.json for replay output. Polygons currently must
be simple (no self intersections), manually checked; no automatic room inference.
