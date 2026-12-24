# ADR-246 — The office in real 3D, with three.js

**Context.** Operator, 2026-12-24, on the drawn office of ADR-245: "something like this just improve 3d interactive and view". That picture was flat SVG at one fixed angle: you could not turn it, come closer or go in.
**Options.** (a) More SVG angles; (b) three.js, used directly; (c) three.js through react-three-fiber; (d) a finished 3D scene from a design tool.
**Choice.** (b). `web/components/terminal/office3d/` builds the rooms, furniture and people from the numbers in `web/lib/floorPlan.ts`. You can turn, zoom, look from above, fly to a desk and walk around inside. An agent gets up and carries a folder when the records say work changed hands, on a path `web/lib/walk.ts` finds round walls and desks. Names and buttons stay ordinary HTML over the picture, so the keyboard and a screen reader still work.
**Why.** three.js is free (MIT), needs no service, and is loaded only when the Office tab opens. (c) adds a second dependency for a scene that has one owner. (d) would need a new file for every new agent; here a line in `config/org.yaml` adds a desk.
**Cost if wrong.** One more library to keep up to date. It needs a graphics chip: a browser without WebGL shows the list of staff instead, and a slow one gets a softer picture while things move. To undo it, take out `office3d/` and the list remains.

**Changes ADR-245.** `OfficeScene.tsx` no longer draws SVG, and `web/lib/iso.ts` is gone. What moves is still always real; breathing, blinking and glancing round mean nothing.
