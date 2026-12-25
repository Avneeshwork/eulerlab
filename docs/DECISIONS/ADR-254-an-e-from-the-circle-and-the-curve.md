# ADR-254: the logo is an e, made of the unit circle and the curve e^x

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator asked for a logo that is mathematical, fits what the platform does, and is professional and simple. The app had a blue tile with a typed "E" and no browser-tab icon.
- **Options:** an e built from the circle and the exponential curve, on a dark tile or on the app's blue; the Euler spiral; the seven bridges of Königsberg.
- **Choice:** the e on a dark tile, picked by the operator. The ring is an open unit circle. The bar is y = e^(1.8x), scaled to meet the ring at both ends, in blue. `web/app/icon.svg` is the only drawing; `apple-icon.png` is the same mark at 180 px with square corners, because phones round them.
- **Why:** it reads as a letter at 16 px, which the spiral and the bridges do not. Both halves are Euler's, and the curve is how money compounds. The dark tile and two colours keep it apart from the old browsers' blue e.
- **Cost if wrong:** replace two files.
