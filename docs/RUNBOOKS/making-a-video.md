# Runbook: making a video

How a script becomes a Short or a widescreen video on this Mac. Why it works this way
is in ADR-257; how it is built is in `docs/ARCHITECTURE.md` ("Five styles").

## What is on GitHub and what is not

| Kept on GitHub | Kept on this Mac only |
|---|---|
| The tool: `src/eulerlab/film/`, `src/eulerlab/api/film_routes.py`, `web/components/terminal/FilmDesk.tsx` | Finished videos: `~/Movies/EulerLab-videos/` |
| The design set: `web/components/studio/` | Your voice takes and shot lists: `data/agents/content/films/` |
| This guide | The scripts the agent drafts: `data/agents/content/` |

`.gitignore` refuses video and sound files, so one saved in the repository by mistake
is not committed. The videos have no other copy: back up the Movies folder yourself.

## You need

- Google Chrome, and ffmpeg (`brew install ffmpeg`).
- The workbench running: `make workbench`.
- A microphone, if you want your own voice in it.

## Make one

1. Open Office ► Content and pick a video script. A `script` draft becomes a Short
   (1080 by 1920), a `long` draft a widescreen video (1920 by 1080) with chapters.
2. Save any edit to the script, then press **Make a video**. The agent picks a scene
   for each line.
3. Choose the style, and subtitles or none. You can change both at any time and lose
   nothing. Headings and labels stay without subtitles.
4. Go through the shots. Change the scene, the words on screen or what the
   host does where you want to.
5. Press **Record this line** on each shot and read it out. Lines you skip are read
   by the Mac's voice, as a guide.
6. Press **Save the video**. A Short at 60 fps takes roughly twice as long as the video; a wide film at 30 fps takes about as long. It lands in
   `~/Movies/EulerLab-videos/<title>/`. An older version is never overwritten.
7. Watch it all the way through with sound, then upload it yourself. Nothing here
   uploads anything.

**Do not publish a file that ends in `-draft.mp4`.** It has the Mac's voice in it, and
Apple does not allow that voice to be published (A-236). Record the missing lines and
save again.

## Your own voice: where the words and cuts come from

The words are yours. Never type, paraphrase or rebuild a script from memory or a summary
(2026-12-27: v3 of the intro was made that way and was wrong from the first scene).

- Record each line as its own take on the page, which cleans both ends. Or cut one long
  recording on the pauses between lines. Never split it by word count: the cuts land inside
  words, and `render` stops with "the take starts or stops in the middle of a sound".
- Ask which audio file is the right one. Plans and takes live in
  `data/agents/content/films/<draft>/`; a copy in a scratch folder gets lost.
- If anything is unclear, ask, and keep asking.

## Before you call it ready

Each finished video leaves `data/agents/content/films/<draft>/checks/<video>.jpg`, one
picture from the middle of every shot, and a `.json` beside it. The job also reports it as
`check`, with any `problems`.

1. Open the sheet. Does each picture show what that line says?
2. Compare the length with the last version. A big gap means different audio or different
   cuts: find out why before anything else.
3. Watch it with sound, stopping at every cut.

## The five styles

| Style | Who | Where | How screens change |
|---|---|---|---|
| Flat drawing | a round blue figure | plain paper | a soft fade |
| Stickman trader | a trader in a shirt, tie, ID card and headset | trading floor, classroom, financial district | rising green and red candles |
| Professor storybook | a professor in a tweed jacket and glasses | lecture hall, library, office at night | a sliding lecture board |
| 3D | people and objects in 3D | a simple stage | a cut to a new camera angle |
| 3D creator in the studio | your character: beard, navy hoodie, white T-shirt | his studio: standing, at the desk, by the whiteboard, leaning | a moving camera, and a cut to and from the desk |

The 3D creator has eleven more scenes to pick from: a name tag, a college campus, a city
office, a farm, AI robots, steps, topic cards, his desk with code, every second day, a hall
full of people, and a Subscribe button. In the other styles these turn into the nearest
plain scene.

## Change the design

All of it is in `web/components/studio/`:

| To change | Open |
|---|---|
| Colours, and which place each scene plays in | `skins.ts` |
| A character's shape, clothes, hands or face | `hero.ts` |
| A background | `places.ts` |
| What happens in a scene, the camera, the change between screens | `flat.ts` |
| The banner, title and captions | `over.ts` |
| The 3D people and objects | `film.ts`, `actor.ts`, `props.ts` |
| The 3D creator: face and hair, body and clothes, poses, studio | `creator/head.ts`, `creator/body.ts`, `creator/poses.ts`, `creator/den.ts` |
| Music and effects | `src/eulerlab/film/sound.py` |

A picture depends only on its frame number, so the preview on the page is exactly
what gets saved. Check a change there first.

## If it fails

- **"Another video is being made."** Only one is made at a time. Wait for it.
- **"This cannot become a video."** The message says why: fix that in the script.
- **"the take starts or stops in the middle of a sound."** That recording was cut inside a word. Record the line again, or cut on the pause. Raise `EDGE_DB` in `film/checks.py` only if good takes are refused.
- **The first picture fails with "Cannot access ... before initialization".** Two screens' files import each other in a circle. `npm test` in `web/` names the files (`lib/studioCycles.test.ts`); move what they share into a file that imports neither.
- **Chrome or ffmpeg is missing.** Install it, then save again.
- **No room on the disk.** Move old videos out of the Movies folder.
