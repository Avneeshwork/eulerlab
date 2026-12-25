# ADR-255 — Scripts become 3D videos on this computer

**Context.** Operator, 2026-12-25: a tool that makes 3D animated videos with the content agent; characters and objects in 3D, some things flat, and their own voice if needed. The Mac is an 8 GB M1 with about 3 GB of disk free.
**Options.** (a) Blender: best pictures, over 1 GB to install, slow on this Mac; (b) a paid video model: costs per clip, invents what it shows, and the script leaves the computer; (c) draw with three.js, which the office already uses, in the Chrome already here, straight into ffmpeg.
**Choice.** (c). Code cuts the script into shots, so the spoken words are the draft's own. The model only picks each shot's scene, gesture, title and labels from fixed lists; `content_rules` checks every word shown, and a direction that fails is replaced by a fixed one. The operator records each line on the page and the shot takes that take's length. The preview and the saved video come from the same `draw(frame)`.
**Why.** Free, nothing new to install, and no frame is stored. Measured on the Mac: a 65-second film at 1080 by 1920 took 69 seconds and 24 MB.
**Cost if wrong.** The films look like simple cartoons, and there are twelve scenes, not any scene. A new scene is one function in `web/components/studio/props.ts`.

The check reads words, not sound: what the operator says into the microphone is theirs to watch. A script that breaks a rule makes no film, and there is no "approve anyway" here. Nothing uploads a film: finished ones go to the `videos` folder in `config/agents/content.yaml`, outside the repository. A run stops before the disk has under 3 GB free. Chrome runs with its own empty profile and a mock keychain, so it never touches the operator's sign-ins.

**Shorts and long videos** (operator, 2026-12-25: "for both shorts and long form video"). One tool, two layouts, chosen by the draft: a `script` is vertical, a `long` is widescreen with chapters. Both use the same scenes, voice takes and checks.
