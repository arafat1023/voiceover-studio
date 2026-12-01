# Styled render

`studio.build` composes the demo with ffmpeg: screenshots, highlight boxes and captions, all static. The styled render takes the **same project files** and draws them with [Remotion](https://www.remotion.dev/) instead, so the video moves:

- **Kinetic title and closing cards.** The heading builds in, the subtitle rises word by word, and the closing card shows the link as a glowing pill with the voice credit under it.
- **Floating stage.** Each screenshot sits as a rounded window with a shadow on a slowly moving gradient background.
- **Camera.** It eases in on each highlight and moves smoothly between them, then pulls back when the highlights end.
- **Spotlight highlights.** The rest of the screen dims, and the highlighted element gets a glowing outline with a light sweep.
- **Word-by-word captions.** Chunks of up to six words, with the word being spoken lit up.
- **Chapter chips and a progress bar.** Every screen scene shows a step number and its `### Scene N:` title from `pitch.md`.

Highlights and captions change at the same moments as in `studio.build`, because both use the same timing rules. Bangla uses Hind Siliguri and animates per word, since animating each letter separately would break conjuncts.

## Setup (once)

Needs Node 20+, pnpm and ffmpeg. Remotion downloads its own headless Chrome on the first render.

```bash
cd styled && pnpm install && cd ..
```

## Render

Run `studio.narrate` first (and `studio.cards` if the project uses process-map or other image cards). Title and closing cards are drawn from `project.json`'s `cards`, so they need no PNGs.

```bash
node styled/render.mjs projects/<name>                    # -> projects/<name>/video-styled.mp4
node styled/render.mjs projects/<name> --still 450        # one frame, to check a highlight
node styled/render.mjs projects/<name> --frames 300-420   # a short clip
node styled/render.mjs projects/<name> --out demo.mp4
node styled/render.mjs projects/<name> --prepare-only && (cd styled && pnpm studio)   # live preview
```

`render.mjs` copies the project into `styled/public/project/` (git-ignored), works out each narration clip's length and each image's size with ffprobe, and then renders.

## Options in project.json

All optional, under `"styled"`:

| Key | Default | What it does |
|---|---|---|
| `crop` | none | `[x, y, w, h]` in screenshot pixels. Shows only that part of every screenshot, for example to drop a margin around a mock-up window. Box coordinates stay in the full screenshot's pixels. |
| `kicker` | "Product demo" / "প্রোডাক্ট ডেমো" | The small label above the title. |
| `chapters` | `true` | Set `false` to hide the step chips. |

The `video.lead`, `video.tail` and `video.last_hold` settings are shared with `studio.build`.

## Limits

- Word times are estimated from each word's position in its phrase, because `timings.json` only holds phrase times. They are close but not exact.
- Picture-in-picture insets (`"inset"` cues) are not drawn yet. Use `studio.build` for videos that need them.
- There's no music bed and there are no sound effects yet.
