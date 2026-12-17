# Scan3D: photos on the marker sheet -> metric 3D model (Windows, free, no cloud)
1. Phone: open `.../pcb-photo-measure/scan3d/`, walk round the object, tap Finish, save the zip.
2. PC: double-click `Scan3D.exe` (Releases, tag `scan3d-latest`), drop the zip on the page.
3. Get width x length x height in mm and `model.stl/.obj/.ply` (millimetres, vertex colours). Detail: Fast / Balanced / Best / quick only. From a phone on the same Wi-Fi the page shows an address to upload the zip.

Method: ArUco tags -> joint lens calibration + camera poses -> object/paper segmentation -> voxel carving (2 mm then 0.5 mm) -> marching cubes. Synthetic test (`python tests/synth_test.py`): 60 x 100 x 18 mm dome gives 59.98 x 99.81 x 20.5 mm (height is a hull upper bound).
Limits: visual hull (fills hollows); white/light object on white paper is cut away; fixed colour thresholds are guesses; the exe is built by CI and untested on Windows.

## Holes and thickness
After the quick model, the page shows a straight-down picture of the object (mm). Holes the carving already found are pre-listed; click the picture to add missing ones (diameter, through or blind), optionally enter the real thickness of a flat board, then "Cut into model" writes `model_holes.stl/.obj/.ply` (applied to the quick model, not the COLMAP mesh). Tests: `tests/holes_test.py`.

## Live mode (PC does the thinking)
Scan3D.exe also serves `https://<pc-ip>:8767/live`; the page on the PC shows a QR code for it. The phone only runs the camera and streams preview frames over Wi-Fi; the PC finds the tags (tuned for low, grazing angles), works out the camera pose, tracks the coverage dome, tells the phone when to shoot, keeps the full-size photos, and rebuilds the quick model every 6 photos while you walk. Finish hands everything to the normal detailed job. First visit: the phone warns about the PC's own certificate (Advanced, Proceed). If the PC is unreachable the page offers the on-phone mode. Tests: `tests/live_test.py` (pose accuracy by elevation), `tests/live_http_test.py` (end to end over https).
