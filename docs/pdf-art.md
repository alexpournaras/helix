# Report PDF helix images

The report PDF (`backend/app/research/report_pdf.py`) uses the dashboard's `DnaHelix` component, still, as two
images in `backend/app/research/assets/`:

- `helix-cover.png`: diagonal, from the top edge out through the right edge, on the cover band colour `#08080b` (first page, top right).
- `helix-end.png`: horizontal, four loops (`turns` 2.25, `density` 2, perspective 400rem on that page only), on the page colour `#0e0e13` (last page, edge to edge above the footer).

The A/T/C/G letters around them are drawn by the PDF itself (`draw_bases`), not part of the images.

To make them again (for example after changing `DnaHelix` or its colours):

1. `npm run dev`, then open `http://127.0.0.1:5173/pdf-art.html?mode=cover` and `?mode=end` (a dev-only page:
   `pdf-art.html`, `src/pdfArt.jsx`, `src/styles/pdf-art.css`; the props `turns` and `bases` are only used here).
2. Take a full-size screenshot of each, with the mouse pointer outside the helix.
3. Crop symmetrically at strand crossings (1568 × 698 viewport): end from the first to the fifth strand crossing
   (x 118–1373, y 247–452); cover (`turns` 1.85, `density` 2, perspective 400rem) x 331–1100, full height, so the
   helix runs off the top and out of the right edge. Set the pixels near the
   background to the exact background colour, so no rectangle shows on the page. Save as PNG under the names above.
4. If the image sizes change, update the aspect ratios in `Hero.draw` (`769 / 698`) and `EndHelix.draw`
   (`205 / 1255`).
