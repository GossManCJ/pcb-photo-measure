# Scan3D: photos on the marker sheet -> metric 3D model (Windows, free, no cloud)
1. Phone: open `.../pcb-photo-measure/scan3d/`, walk round the object, tap Finish, save the zip.
2. PC: double-click `Scan3D.exe` (Releases, tag `scan3d-latest`), drop the zip on the page.
3. Get width x length x height in mm and `model.stl/.obj/.ply` (millimetres, vertex colours). Detail: Fast / Balanced / Best / quick only. From a phone on the same Wi-Fi the page shows an address to upload the zip.

Method: ArUco tags -> joint lens calibration + camera poses -> object/paper segmentation -> voxel carving (2 mm then 0.5 mm) -> marching cubes. Synthetic test (`python tests/synth_test.py`): 60 x 100 x 18 mm dome gives 59.98 x 99.81 x 20.5 mm (height is a hull upper bound).
Limits: visual hull (fills hollows); white/light object on white paper is cut away; fixed colour thresholds are guesses; the exe is built by CI and untested on Windows.
