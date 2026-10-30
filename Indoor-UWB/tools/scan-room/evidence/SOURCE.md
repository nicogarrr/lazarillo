# Real public interior validation

NOT Nico's scan. NOT iPhone data. Real FARO Focus3DX330 scan, Redwood
Apartment, Park/ Zhou/ Koltun, Colored Point Cloud Registration Revisited,
ICCV2017. Original license explicitly public domain, with proper attribution:
http://redwood-data.org/indoor_lidar_rgbd/license.html
Capture and download description:
http://redwood-data.org/indoor_lidar_rgbd/download.html

Smaller public derivative provenance:
https://github.com/Amsterdam-AI-Team/Indoor-PointCloud-to-CityJSON
Repository README explicitly identifies its apt_subsampled as Redwood Apartment.
No code from that GPL repository used. Data retain original dataset license.
Observed file URL:
https://raw.githubusercontent.com/Amsterdam-AI-Team/Indoor-PointCloud-to-CityJSON/main/ipcp/datasets/apt_subsampled.ply
24,074,068 bytes;1,604,918vertices, little-endian floats XYZ + RGB uint8.
Original SHA256:76202054c8f45257189432cd34d29a0f248329d3391922f6b77af2e730ff15d0

Local derivative retains every8th vertex, no coordinate changes:200,615vertices.
Not committed or uploaded to the prototype. Browser local import passed.
Zup inferred from3.35height vs8.92×9.80horizontal span;1m/unit is assumed,
NOT verified with independent surveyed distance. Candidate floor-25.95source
units is manual; height clip1.5m helps inspect interiors. This caught need for
floor-offset control missing from synthetic prototype.

validate_real_scan.py fits a2D candidate to a horizontal slice, records support
and exports same wall schema.1crossing/0same-side tests pass. This proves JSON
and crossing pipeline, NOT semantic walls, door widths, RF occlusion or accuracy.
Furniture can also yield a plane. Manual confirmation is required before use.
No geometry inserted into firmware, house model or NLOS defaults.
