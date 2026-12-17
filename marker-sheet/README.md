# Low-angle marker sheet
`sheet_a4.pdf` / `sheet_a3.pdf` (print at 100%) + `sheet_a4.json` / `sheet_a3.json` layout specs.
30 ArUco DICT_4X4_50 tags (ids 0-29) in a ring: 22 mm on A4 (31.1 mm on A3) with a free object area inside
(spec `object_area_mm` = x0,y0,x1,y1). Tags on the top/bottom rows and both side columns, so several stay visible
from any side, even at 10-15 deg elevation. JSON: `tags[].corners_mm` = TL,TR,BR,BL, mm, origin page top-left, x right, y down, z=0.
Regenerate: `python gen_sheet.py A4|A3`. Test: `DS=3 DIST=380 python sim_grazing.py`.

Synthetic results (box occluder, 12 azimuths, blur+noise), mean tags detected / pose error:
| setup | el 10 old | el 10 new | el 15 old | el 15 new | el 30 old | el 30 new |
|---|---|---|---|---|---|---|
| 4032px, 380 mm | 4.6 / 0.19 mm | 22 / 0.13 | 4.7 / 0.18 | 24 / 0.09 | 4.8 / 0.10 | 27 / 0.08 |
| 1344px live video, 380 mm | 2.5 (min 0) / 0.73 | 19 / 0.30 | 3.8 / 0.46 | 23 / 0.22 | 4.8 / 0.29 | 27 / 0.17 |
| 1008px, 550 mm | 0.1 (fail) | 9 / 2.4 | 1.8 / 11.7 | 17 / 0.57 | 4.0 / 1.3 | 27 / 0.54 |
