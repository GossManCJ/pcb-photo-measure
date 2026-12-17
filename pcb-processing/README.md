# pcbscan: photo -> PCB dimensions + 3D model (first version)

Runs on a Windows PC, Mac, Linux or a cheap cloud VM. No GPU, no paid service needed.

    pip install -r requirements.txt
    python -m pcbscan calibrate calib_photos/*.jpg --out calib.json   # optional, once per phone (>=6 photos of the sheet, different tilts)
    python -m pcbscan measure photos/*.jpg --calib calib.json --thickness 1.6 --out result/

Output in `result/`: `result.json` (fused dimensions + spread), `board.obj/.stl` (extruded outline with holes, textured top),
`orthophoto.png` (metric top-down, 20 px/mm), `overlay.png` (detected outline in red, holes in blue), one JSON per photo with a quality score and plain-language hints.

## Sheet (verified by decoding target.pdf)
6 ArUco markers, dictionary `DICT_4X4_50`, ids 0-5, 15 mm squares, page positions in `pcbscan/target.py`.
Print at 100% and check the 100 mm bars with a ruler.

## What is accurate and what is not
- Dimensions are measured from a homography of the sheet plane. On synthetic photos: error <= 0.05 mm (ideal, no lens distortion, board flat on the sheet).
- **Height matters.** The board's top face must be at the same height as the markers. The target says "raise this frame to the measured face". A board 1.6 mm thick lying under the paper plane appears larger by roughly (height / camera distance) ~ 0.5%. Put the markers on a frame/spacer level with the face, or tell me the thickness and I add a correction.
- Thickness is NOT measured; `--thickness` defaults to 1.6 mm (guess). Components are not modelled (flat extrusion). Real component heights need a side-on photo pass or full photogrammetry (COLMAP), which I'd add only if wanted.
- Quality thresholds (blur, tilt, glare) are guesses tuned on synthetic images; tune with real phone photos.

## For the app thread
`capture.assess()` returns {markers, marker_px, fit_rms_px, tilt_deg, sharpness, score, usable, hints}. Same logic can run live on the phone (ArUco detect is cheap) or the app can upload photos and call this. Suggested upload: JPEG originals (not screenshots) + EXIF kept; I'll accept a folder of images.

## Zero-setup use (no commands)
Double-click `PcbScan.exe` (built by the GitHub Action in `.github/workflows/build-exe.yml`; needs a repo). A page opens in your browser; drop photos on it. Results: dimensions, outline picture, zip with 3D files. Same algorithm as the CLI, so no accuracy loss. Without the exe: `python PcbScan.py`.
