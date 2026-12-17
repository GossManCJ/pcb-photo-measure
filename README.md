# PCB photo measure

A single-page web app for measuring a printed circuit board from a phone photo.

1. Print `marker-sheet.pdf` on A4 at 100% and check both 100 mm bars with a ruler.
2. Lay the board between the marker columns (raise the sheet to the board's top face for top-side features).
3. Open `index.html` on your phone, tap **Camera** (live guidance, auto-capture) or **Photo**.
4. The page finds the six 15 mm tags, corrects perspective and grades the photo (tags, fit, sharpness, light, level, framing, detail).
5. Tap to measure: distance, hole row, hole size (circle fit), board outline. Units mm / inch / mil. Export DXF.

## Hosting

Everything is in `index.html`; no build step. The live camera needs a normal HTTPS page
(GitHub Pages works; the claude.ai artifact viewer blocks camera access, so there only **Photo** works).

## Marker sheet geometry (mm, page coordinates, origin top-left of A4)

Tags are 6×6 cells of 2.5 mm (15 mm), outer top-left corners at
x = 20 / 175 and y = 55 / 130 / 205. Bars: 100 mm horizontal at y = 250 (x 55–155), vertical at x = 15 (y 90–190).
