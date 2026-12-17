"""Low-angle marker sheet generator. Writes sheet PDF + JSON layout spec.
Frame: mm, origin top-left of page, x right, y down, z=0 on paper. Corners TL,TR,BR,BL (OpenCV order).
Usage: python gen_sheet.py [A4|A3]
"""
import json, sys
import numpy as np, cv2
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm

DICT_NAME = "DICT_4X4_50"
DICT = cv2.aruco.DICT_4X4_50

def layout(page="A4"):
    W, H = (210.0, 297.0) if page == "A4" else (297.0, 420.0)
    k = W / 210.0
    s, pitch, m = 22.0 * k, 26.0 * k, 8.0 * k      # tag size, pitch, margin
    tags = []
    def add(x, y):
        tags.append((x, y))
    nx = int((W - 2 * m + (pitch - s)) // pitch)       # across top/bottom
    x0 = (W - (nx * pitch - (pitch - s))) / 2
    ytop, ybot = m, H - m - s
    for i in range(nx):
        add(x0 + i * pitch, ytop)
    ny = int((ybot - ytop - s) // pitch)               # side columns, between top and bottom rows
    y0 = ytop + s + (pitch - s)
    nside = int(((ybot - (pitch - s)) - y0 + (pitch - s)) // pitch)
    for j in range(nside):
        add(m, y0 + j * pitch); add(W - m - s, y0 + j * pitch)
    for i in range(nx):
        add(x0 + i * pitch, ybot)
    out = []
    for i, (x, y) in enumerate(tags):
        out.append({"id": i, "size_mm": s, "corners_mm": [[x, y, 0], [x + s, y, 0], [x + s, y + s, 0], [x, y + s, 0]]})
    free = [x0 + 0.0 + 0, ytop + s + 4 * k, 0, 0]
    xl = m + s + 4 * k; xr = W - m - s - 4 * k
    yt = ytop + s + 4 * k; yb = ybot - 4 * k
    return {"page": page, "page_mm": [W, H], "dictionary": DICT_NAME, "tag_size_mm": s,
            "object_area_mm": [xl, yt, xr, yb], "tags": out,
            "scale_bar_mm": 100.0 * k}

def tag_bits(i):
    return cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(DICT), i, 6, borderBits=1)

def render(spec, ppm=12):
    """Raster of the sheet, ppm pixels/mm, white page, black tags (for synthetic tests)."""
    W, H = spec["page_mm"]; img = np.full((int(H * ppm), int(W * ppm)), 255, np.uint8)
    for t in spec["tags"]:
        x, y, _ = t["corners_mm"][0]; s = t["size_mm"]
        b = cv2.resize(tag_bits(t["id"]), (int(round(s * ppm)),) * 2, interpolation=cv2.INTER_NEAREST)
        img[int(round(y * ppm)):int(round(y * ppm)) + b.shape[0], int(round(x * ppm)):int(round(x * ppm)) + b.shape[1]] = b
    return img

def pdf(spec, path):
    W, H = spec["page_mm"]; c = canvas.Canvas(path, pagesize=(W * mm, H * mm)); c.setFillColorRGB(0, 0, 0)
    for t in spec["tags"]:
        x, y, _ = t["corners_mm"][0]; s = t["size_mm"]; cell = s / 6; b = tag_bits(t["id"])
        for r in range(6):
            for q in range(6):
                if b[r, q] == 0:
                    c.rect((x + q * cell) * mm, (H - y - (r + 1) * cell) * mm, cell * mm + .02, cell * mm + .02, stroke=0, fill=1)
    xl, yt, xr, yb = spec["object_area_mm"]; sb = spec["scale_bar_mm"]; cy = (yt + yb) / 2
    c.setLineWidth(.4 * mm); c.setStrokeColorRGB(0, 0, 0)
    c.setDash(2 * mm, 2 * mm); c.rect(xl * mm, (H - yb) * mm, (xr - xl) * mm, (yb - yt) * mm, stroke=1, fill=0); c.setDash()
    bx = (xl + xr) / 2 - sb / 2; by = yb - 8
    c.setLineWidth(.6 * mm); c.line(bx * mm, (H - by) * mm, (bx + sb) * mm, (H - by) * mm)
    for xx in (bx, bx + sb): c.line(xx * mm, (H - by - 2.5) * mm, xx * mm, (H - by + 2.5) * mm)
    c.setFont("Helvetica", 8); c.drawCentredString((xl + xr) / 2 * mm, (H - by + 5) * mm, f"{sb:.0f} mm  -  print at 100% (no 'fit to page')")
    c.drawCentredString((xl + xr) / 2 * mm, (H - yt - 5) * mm, "Put the object here. Tags ring the object so some are always visible at low angles.")
    c.save()

if __name__ == "__main__":
    page = sys.argv[1] if len(sys.argv) > 1 else "A4"
    sp = layout(page); n = page.lower()
    json.dump(sp, open(f"sheet_{n}.json", "w"), indent=1); pdf(sp, f"sheet_{n}.pdf")
    print(page, len(sp["tags"]), "tags", sp["tag_size_mm"], "mm", sp["object_area_mm"])
