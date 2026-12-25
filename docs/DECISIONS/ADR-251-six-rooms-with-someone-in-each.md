# ADR-251: six rooms, with someone at a desk in each

**Date:** 2026-12-25 · **Status:** accepted

- **Context:** the operator asked for every screen to be like the office: 2D, interactive, "like it seem i am interactive with someone on each page", simpler, faster, and without the AI page's Agents view. The nine tabs each opened on tables.
- **Options:** restyle the nine tabs; draw every page as a 3D room; a few rooms, each with a small 2D desk and a host.
- **Choice:** six rooms (Today, Ideas, Strategies, Trade, Portfolio, Office), keys 1 to 6. Each page has a host drawn in SVG who says what the page's own numbers show and takes questions. Things that sort are objects you press: filing drawers, a book shelf, server racks, deposit boxes. Views that repeated another were removed. Old addresses still open.
- **Why:** the host's words come from data already on the page, by code, so they cost no model request and cannot invent a figure. A question goes to the assistant with those same facts. Flat SVG loads with the page; a 3D scene on each page would have to load the office's 3D library.
- **Cost if wrong:** the desk takes 172 px at the top of a page. It folds to one line and remembers.
