# The full guide: from a recording to a finished video

Run every command from the repo root. `projects/my-demo` stands for your project folder.

```
pitch.md ──narrate──▶ narration/*.wav + timings.json ─┐
project.json ──cards──▶ cards/*.png ──────────────────┼──build──▶ video.mp4
shots/*.jpg + cues.json ──────────────────────────────┘
```

The whole cycle, in order:

1. [Setup](#1-setup-once)
2. [Make a voice](#2-make-a-voice-once-per-voice)
3. [Start a project](#3-start-a-project)
4. [Write the pitch](#4-write-the-pitch-pitchmd)
5. [Narrate](#5-narrate)
6. [Capture screenshots](#6-capture-the-screenshots)
7. [Cues and highlight boxes](#7-cues-and-highlight-boxes-cuesjson)
8. [Cards, process maps and insets](#8-cards-process-maps-and-insets)
9. [Build and iterate](#9-build-and-iterate)

At the end are a [project.json reference](#projectjson-reference), [troubleshooting](#troubleshooting) and the [repo layout](#layout).

`projects/_template` (Bangla) and `projects/_template-en` (English) are complete three-scene examples: add two screenshots and a logo and they build.

**Language.** Set `"language": "bn"` (the default) or `"en"` in project.json:
- **Bangla** uses IndicF5, which needs a reference clip **and** its exact transcript.
- **English** uses Chatterbox Turbo, which needs only a clip longer than 5 s, or the voice name `builtin` for the model's own voice.

Any voice can speak either language. Where the rules differ, this guide says so.

## 1. Setup (once)

Follow **Install** in the [README](../README.md#install). It lists the system tools for macOS and Linux, everything `setup.sh` downloads, and the optional manual downloads.

Install only the languages you need: `./setup.sh` (Bangla and English), `LANGUAGES=bn ./setup.sh` (Bangla only) or `LANGUAGES=en ./setup.sh` (English only). To add a language later, run setup again with it; what's installed is kept. The commands below assume the matching language is installed. Model sources and licences are in [MODELS.md](MODELS.md).

The device is picked automatically: `mps` on Apple Silicon, `cuda` with an NVIDIA GPU, otherwise `cpu`. `.venv/bin/python -m studio.device` shows which one, and why an NVIDIA GPU isn't being used. Check that everything works:

```bash
.venv/bin/python -m studio.speak voices/speaker-00737 "আসসালামু আলাইকুম।" test-bn.wav
.venv/bin/python -m studio.speak builtin "Welcome to the demo." test-en.wav --language en
```

## 2. Make a voice (once per voice)

A voice is just a folder under `voices/`. Nothing is trained; every line imitates the reference clip.

```
voices/<name>/reference.wav   8-12 s of clean speech, 24 kHz mono
voices/<name>/reference.txt   exactly what that clip says (Bangla only; English ignores it)
voices/<name>/README.txt      who it is, where it came from, consent / licence
```

**Get consent first.** Clone a real person's voice only with their explicit agreement, and record it in `README.txt`: who, when they agreed, and for what use. Never use a clone to make someone appear to say things they would not stand behind.

### From a recording

A voice message is fine. Record in a quiet room with no music, one speaker, at a natural pace. Any format ffmpeg reads works (m4a, mp3, wav, ogg, …).

```bash
.venv/bin/python -m studio.make_voice ~/Downloads/voice.m4a voices/alice
#   step 1: lists speech segments (start-end, length) with draft transcripts
.venv/bin/python -m studio.make_voice ~/Downloads/voice.m4a voices/alice --start 3.9 --end 14.1
#   step 2: cuts that span to reference.wav and writes a DRAFT reference.txt
```

To choose the span:
- Pick 8-12 s made of whole sentences.
- Start and end in a pause.
- Choose the calmest, most evenly paced part. The clone copies the clip's pace and mood.

The draft transcripts come from Bengali Whisper, or from English Whisper if you add `--language en` to both commands. `setup.sh` downloads both unless you set `WITH_ASR=0`. Without them, step 1 still lists the segments; you just type the text yourself.

**For Bangla, fix `reference.txt` by hand** so it matches the audio word for word. English skips this step, because Chatterbox doesn't use the transcript.
- Write English words in Bangla script as they are spoken (ম্যানেজমেন্ট).
- Write numbers in words.

A wrong transcript is the most common cause of a bad Bangla clone: you get mumbles, skipped words or the wrong accent.

Test it:

```bash
.venv/bin/python -m studio.speak voices/alice "আসসালামু আলাইকুম। আজ আমরা নতুন ফিচারটি দেখব।" test.wav
.venv/bin/python -m studio.speak voices/alice "আসসালামু আলাইকুম।" test.wav --speed 0.85 --seconds 1.8
```

For English, add `--language en`:

```bash
.venv/bin/python -m studio.speak voices/alice "Welcome to the demo." test.wav --language en
```

If it sounds off, try a different span. `--speed` below 1 is slower. `--seconds` forces the clip length, which helps short phrases the model rushes.

### No real person's voice?

For English, use `"voice": "builtin"`, the Chatterbox model's own voice (MIT). For Bangla, use `voices/speaker-00737`, which ships with the repo. Or pick another speaker from the open SLR37 corpus (Bangladeshi Bangla, CC BY-SA 4.0):

```bash
curl -LO https://www.openslr.org/resources/37/bn_bd.zip          # 560 MB
unzip -q bn_bd.zip -d data/slr37-bn-bd
.venv/bin/python tools/pick_stock_speaker.py data/slr37-bn-bd    # pitch / calmness / pace per speaker
grep ban_00737 data/slr37-bn-bd/line_index.tsv | head            # a speaker's clips and their text
mkdir -p voices/speaker-00737b
ffmpeg -i data/slr37-bn-bd/wavs/<clip1>.wav -i data/slr37-bn-bd/wavs/<clip2>.wav \
  -filter_complex "[0][1]concat=n=2:v=0:a=1" -ac 1 -ar 24000 voices/speaker-00737b/reference.wav
# reference.txt = the two clips' lines from line_index.tsv, joined with a space
```

How to read the profile:
- A pitch above about 165 Hz is usually a female voice.
- A lower spread means a calmer, steadier delivery.

Aim for 8-12 s in total. A corpus voice needs its credit line: set `"credit"` in project.json and it is printed on the closing card.

## 3. Start a project

```bash
cp -r projects/_template    projects/my-demo     # Bangla
cp -r projects/_template-en projects/my-demo     # English
```

| File | What it is |
|------|------------|
| `project.json` | voice, speed, pronunciation and pacing fixes, cards, output path ([reference](#projectjson-reference)) |
| `pitch.md` | the script: `### Scene N: ...` blocks, each with a `**Narration:**` paragraph |
| `shots/` | screenshots, named `scene-02a.jpg`, `scene-02b.jpg`, ... (jpg or png, any size; 16:9-ish fits best) |
| `assets/` | logo and inset images for the cards |
| `cues.json` | per scene: which shot to show, and what to highlight on which words |

These are generated, so you can delete them at any time: `narration/`, `cards/` and `work/`.

## 4. Write the pitch (`pitch.md`)

Each scene looks like this:

```markdown
### Scene 2: The list page
**On screen:** the course list; highlight the add button, then the new row.
**Narration:**
কোর্স তালিকায় সব কোর্স একসাথে দেখা যায়। উপরের নতুন কোর্স বাটনে ক্লিক করলে ফর্ম খোলে।
```

Only the paragraph right after `**Narration:**` is spoken. It ends at the first blank line. Everything else in the file is notes for you and any reviewer.

Writing rules:

- **One scene, one screen.** Show the process: what the user does, step by step, and where the result appears. If a result lands on another page, show it as an [inset](#insets) rather than cutting away.
- **Numbers in words (Bangla).** Write চার হাজার টাকা, not ৪,০০০ টাকা. In a Bangla project the narrator refuses digits, so the mistake shows up before any audio is generated. English reads digits, but words are still safer for prices and dates ("four thousand taka").
- **Abbreviations.** Write them normally (সিএসভি). Add `"voice_spellings": {"সিএসভি": "সি-এস-ভি"}` so the voice spells them out, while captions keep the normal spelling. The same trick fixes any word the voice gets wrong: map it to a spelling that sounds right.
- **Sentences** end with `।` `?` `!` in Bangla, or `.` `?` `!` in English; a `:` also splits. Each one is spoken separately, which is what keeps captions and highlights in sync. Keep sentences short. In English, avoid abbreviations with a dot inside a sentence ("e.g.", "Dr."), because the dot splits it.

Pacing controls, all in project.json:

| Problem | Fix |
|---------|-----|
| a short phrase is rushed | `"fixed_seconds": {"আসসালামু আলাইকুম।": 1.8}` |
| a list is read too fast | add the scene number to `"comma_scenes"`: it pauses after each comma, and before এবং / আর (Bangla) or "and" / "or" (English) |
| a dense scene | add it to `"slow_scenes"` for longer pauses between sentences |
| a dramatic pause | `"pause_before": {"1": "অনেকটাই স্বয়ংক্রিয়"}`: in scene 1, pause before those words |
| everything too fast or slow | `"speed"` (0.85 is calmer, 1.0 is the model's natural pace) |

Get the pitch reviewed before narrating. Text changes are cheap now; later they cost re-narration and re-timing.

### Characters and emotions

A scene can have more than one speaker, each in their own voice and mood. A tag in the narration switches who speaks until the next tag; every scene starts with the narrator in a neutral voice:

```markdown
**Narration:**
The door creaked open. {rina: afraid} Who is there? {narrator} Nobody answered. {rina} Oh, it is only you!
```

- `{rina}` is Rina in her normal voice; `{rina: afraid}` is Rina, afraid; `{narrator}` switches back. Names and emotions are case-insensitive.
- List the speakers in project.json. The narrator is `voice` as usual:
  ```json
  "cast": {"rina": "voices/rina", "tom": "voices/tom"}
  ```
- **An emotion is just another clip of that person.** The models have no emotion setting: they copy the mood of the clip they imitate. So for each emotion, add a subfolder with a clip of the same person speaking in that mood (same rules as any [voice](#2-make-a-voice-once-per-voice), and `make_voice` works for it):
  ```
  voices/rina/reference.wav (+ reference.txt)          her normal voice
  voices/rina/afraid/reference.wav (+ reference.txt)   her, sounding afraid
  ```
  The emotion name is simply the folder name, so any word works (`angry`, `whisper`, `excited`). A missing clip stops narration before any audio is made, and says which file to add.
- **English sound tags:** Chatterbox Turbo also performs `[laugh]`, `[chuckle]` and `[cough]` written into the text (`Oh [laugh] really?`). They are left out of the captions. Bangla doesn't support them.
- When the speaker changes, the pause is `speaker_gap` (0.5 s) instead of the usual sentence gap.
- Tags never appear in the captions, and cue phrases in cues.json are matched against the text without them.
- A tag mid-sentence also splits the phrase there.

Good emotional clips matter more than anything else: a clearly sad 10-second clip gives a clearly sad clone. If you don't have a real person's emotional recordings, open datasets with acted emotions exist, such as [AI4Bharat Rasa](https://github.com/AI4Bharat/Rasa) (Bengali, Assamese and Tamil). Check a dataset's licence before using its voices.

## 5. Narrate

```bash
.venv/bin/python -m studio.narrate projects/my-demo              # all scenes
.venv/bin/python -m studio.narrate projects/my-demo --only 4,7   # only these scenes
.venv/bin/python -m studio.narrate projects/my-demo --only 4 --fresh   # a new take of every phrase in scene 4
.venv/bin/python -m studio.narrate projects/my-demo --voice voices/alice --speed 0.85   # one-off override
```

This writes:
- `narration/scene-NN.wav`
- `narration/timings.json`: start and end of every phrase, used to sync highlights and captions
- `narration/captions.json`: the caption text

Timing: about 10-20 s per scene on Apple Silicon or a GPU. On a CPU it's several times slower.

**Only changed phrases are spoken again.** Every take is kept in `narration/takes/`, keyed by the phrase as spoken, the voice clip, the engine, `speed`, `fixed_seconds` and `retakes`. Running `narrate` again reuses every take whose key is unchanged, and doesn't load the model at all if nothing changed. So after fixing one word in the script, a re-run speaks one phrase, not the whole video. A full run (without `--only`) deletes takes that no phrase uses any more.

Listen to every clip. Any phrase can come out odd: a garbled word, a strange stress or a cut-off ending. Because takes are reused, ask for a new one with `--fresh`: `narrate --only N --fresh` speaks scene N again. If one word keeps failing, change its spelling in `voice_spellings`.

**Automatic retakes.** Set `"retakes": 2` in project.json. Whisper then transcribes every phrase as it's generated. If more than 1 word in 10 differs from the script, the phrase is regenerated, up to 2 more times, and the closest take is kept. A phrase that is still off gets a "(best take still differs: …)" line in the output, so you know what to listen to. Digits in the transcript are ignored, so "10" for "ten" doesn't count as an error. This roughly doubles narration time, and it needs the Whisper models (`WITH_ASR=1`, the default). The English template has it on.

## 6. Capture the screenshots

Set the app up in the exact state each scene describes, with clean demo data seeded first. Never use real customer data. Then save one screenshot per screen state into `shots/`, named after the scene (`scene-04.jpg`, or `scene-04a.jpg` and `scene-04b.jpg` when a scene changes screens).

Ways to capture:

- **Claude Code + [Claude in Chrome](https://claude.ai/chrome):** ask Claude to open each page, get it into the right state and save a screenshot to disk. Keep the browser window the same size for the whole session; a size change mid-way moves every box.
- **macOS:** Cmd-Shift-4 then Space, then click the window. Or `screencapture -o -l <windowid> shots/scene-04.png`.
- **Linux:** `gnome-screenshot -w` (GNOME), Spectacle (KDE), or `import -window root shots/scene-04.png` (ImageMagick).
- **Headless, for public pages:** `google-chrome --headless=new --window-size=1920,936 --screenshot=shots/scene-02a.png <url>`. Use `chromium` on Linux, or the full path on macOS: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`.

The video area is 1920×936 above the caption bar. Shots are scaled to its width, then cropped or padded in height. The best fit is a wide browser window with no dev tools open.

## 7. Cues and highlight boxes (`cues.json`)

```json
"2": [
  { "at": null, "shot": "scene-02a" },
  { "at": "কোর্স তালিকায়", "box": [40, 120, 1480, 520] },
  { "at": "নতুন কোর্স বাটনে", "box": [1340, 60, 190, 44] },
  { "at": "সেভ করার পর", "shot": "scene-02b", "box": [40, 160, 1480, 60] },
  { "at": "রসিদ", "clear": true },
  { "at": "ওয়ালেটে", "inset": true }
]
```

Every scene needs an entry. The first event is always `"at": null` with the shot the scene opens on.

| Event | Effect |
|-------|--------|
| `"shot": "scene-02b"` | switch to `shots/scene-02b.jpg` (0.3 s before the word) |
| `"box": [x, y, w, h]` | highlight that area: the rest dims and an orange frame glows. It replaces the previous box. |
| `"clear": true` | remove the highlight |
| `"inset": true` | fade in this scene's inset strip (see [insets](#insets)) |
| `"shot": "card/title"` | show a generated card (`card/closing`, `card/map-03`, `card/<extra name>`) |

- `at` is a piece of the scene's narration text, copied exactly. The event fires when that word is spoken; highlights appear 0.1 s early. Anchors are searched in order, so a repeated word matches its next occurrence after the previous anchor.
- `box` is in **that screenshot's own pixels**: x and y of the top-left corner, then width and height. Ways to measure:
  - **Preview (macOS):** drag a selection; Tools ▸ Show Inspector shows its position and size.
  - **GIMP (Linux):** the rectangle-select tool shows position and size.
  - **In the browser:** `el.getBoundingClientRect()` × (screenshot width ÷ `innerWidth`).
  - **Claude:** ask it to read the coordinates off the screenshot.
- Keys starting with `_` (such as `"_help"`) are ignored, so use them for notes.

Check every anchor without rendering anything:

```bash
.venv/bin/python -m studio.build projects/my-demo --check     # "all N scenes ok", or each phrase not found
```

## 8. Cards, process maps and insets

```bash
.venv/bin/python -m studio.cards projects/my-demo
```

This renders everything under `cards` and `insets` in project.json to `cards/*.png` with headless Chrome, so Bangla conjuncts shape correctly. Re-run it after any card change.

### Title, closing and extra cards

```json
"cards": {
  "logo": "assets/logo.png",
  "font": "Kalpurush",
  "colors": { "bg1": "#1f4a73", "bg2": "#12304f", "bg3": "#0b2038", "accent": "#e2483d", "muted": "#cfe0f1" },
  "title":   { "heading": "সিজদাহ একাডেমি", "subtitle": "অ্যাডমিন প্যানেল" },
  "closing": { "heading": "আপনার প্রতিষ্ঠান, আপনার নিয়ন্ত্রণে", "subtitle": "ধন্যবাদ" },
  "extra":   { "part2": { "heading": "দ্বিতীয় অংশ", "subtitle": "লাইভ পরিবর্তন" } }
}
```

Use them in cues as `card/title`, `card/closing` and `card/part2`. Colours are optional:
- `bg1`, `bg2` and `bg3` make the background gradient.
- `accent` is the rule under the heading and the current step on a process map.

`"credit"` (top level) prints a small line at the top of the closing card.

### Process map

A diagram whose steps light up one by one as the narration names them:

```json
"cards": {
  "process_map": { "title": "পুরো প্রক্রিয়া এক নজরে",
                   "steps": ["শিক্ষার্থীর পেমেন্ট", "আয়", "ওয়ালেট", "খরচ", "মুনাফা", "ফান্ড"] }
}
```

This makes frames `map-00` (nothing lit) to `map-06` (all lit; the newest step is in the accent colour). Steps run in two rows. Up to 10 steps fit. Cue them on the words that name each step:

```json
"2": [
  { "at": null, "shot": "card/map-00" },
  { "at": "শিক্ষার্থী পেমেন্ট করলে", "shot": "card/map-01" },
  { "at": "আয় নিজে থেকেই", "shot": "card/map-02" }
]
```

### Insets

A picture-in-picture strip faded into the bottom of a scene. Use it to show where a result lands (for example, a log on another page) without leaving the current screen:

```json
"insets": { "9": { "image": "shots/scene-09-inset.png", "label": "ওয়ালেট অ্যাক্টিভিটি লগ" } }
```

The image should be a wide, short crop (about 1500×120). Trigger it in scene 9's cues with `{ "at": "...", "inset": true }`.

## 9. Build and iterate

**One command** runs every step and skips what hasn't changed:

```bash
.venv/bin/python -m studio.make projects/my-demo              # narrate, cards, check cues, build
.venv/bin/python -m studio.make projects/my-demo --styled     # build with the Remotion render (docs/STYLED.md)
.venv/bin/python -m studio.make projects/my-demo --force      # redo cards and the video anyway
.venv/bin/python -m studio.make projects/my-demo --fresh      # also speak every phrase again
```

`narrate` always runs but reuses unchanged takes. `cards` runs when `project.json`, `assets/` or `shots/` changed. The cue check stops the run with every anchor that isn't in the narration. The video is rebuilt when anything it's made from changed, or when it's missing. What each step last saw is in `work/make-state.json`.

The steps on their own, for previews:

```bash
.venv/bin/python -m studio.build projects/my-demo --only 2,3   # preview -> projects/my-demo/work/preview.mp4
.venv/bin/python -m studio.build projects/my-demo              # full video -> project.json "output"
.venv/bin/python -m studio.build projects/my-demo --out ~/Desktop/v2.mp4
```

The output is 1080p H.264 at 30 fps, with AAC audio loudness-normalised to -16 LUFS. Captions are burned in and split into short lines (`caption_max` characters). The video fades in at the start and out at the end.

Check before you share:
- Pull frames from the preview and look at them: is every box on the right element, and is nothing cut off at the edges?
  ```bash
  ffmpeg -ss 12 -i projects/my-demo/work/preview.mp4 -frames:v 1 frame.jpg
  ```
- Watch the whole video once with sound.

When you change something, `studio.make` works out what to redo. By hand, redo only the step that depends on it:

| You changed | Re-run |
|-------------|--------|
| narration text of a scene | `narrate --only N`, `build --check`, then `build` |
| nothing, but a phrase sounds wrong | `narrate --only N --fresh`, then `build` |
| a screenshot or a box | `build --only N` to preview, then `build` |
| card text, colours, map steps or an inset | `cards`, then `build` |
| the voice or speed | `narrate` (all scenes), then `build` |
| a cue anchor (`at`) | `build --check`, then `build` |

## project.json reference

All keys are optional except where noted.

| Key | Default | Meaning |
|-----|---------|---------|
| `name` | | label for you |
| `language` | `bn` | `bn` (Bangla, IndicF5) or `en` (English, Chatterbox); also picks the default font, sentence ends and list words |
| `engine` | `indicf5` for bn, `chatterbox` for en | the TTS engine; another engine is named as `"package.module:Class"` ([voice engines](#voice-engines)) |
| `voice` | `voices/speaker-00737` | voice folder (relative to the repo root, or absolute); `builtin` = the English model's own voice |
| `cast` | `{}` | `{"rina": "voices/rina"}`: the other speakers' voice folders ([characters and emotions](#characters-and-emotions)) |
| `speaker_gap` | `0.5` | silence when the speaker changes |
| `speed` | `0.9` | below 1 is slower |
| `voice_spellings` | `{}` | `{"as written": "as spoken"}`: the voice reads the right side, captions keep the left |
| `fixed_seconds` | `{}` | `{"exact phrase।": 1.8}`: force a phrase's length |
| `pause_before` / `pause_seconds` | `{}` / `0.5` | `{"scene": "words"}`: pause before those words |
| `sentence_gap` / `colon_gap` | `0.32` / `0.18` | silence after a sentence / after a `:` |
| `comma_scenes` / `comma_gap` | `[]` / `0.8` | scenes read item by item, and the pause after each item |
| `slow_scenes` / `slow_gap` | `[]` / `1.0` | scenes with longer pauses between sentences |
| `require_word_numbers` | `true` for bn, `false` for en | refuse digits in the narration |
| `retakes` | `0` | extra takes per phrase when Whisper hears different words ([narrate](#5-narrate)) |
| `cards` | | `logo`, `font`, `colors`, `title`, `closing`, `extra`, `process_map` ([cards](#8-cards-process-maps-and-insets)) |
| `insets` | `{}` | `{"scene": {"image": ..., "label": ...}}` ([insets](#insets)) |
| `credit` | | small line at the top of the closing card |
| `video` | | `fps` 30; `lead` 0.5 / `tail` 0.9 (silence before/after each scene); `last_hold` 1.5; `caption_font` "Kalpurush" (bn) / "Arial" (en); `caption_size` 50; `caption_max` 68 (characters per line); `bar` "0x0b2038" (caption bar colour); `highlight` "255,106,48" (box colour, RGB) |
| `output` | `<project>/video.mp4` | where the full build goes; `~` and absolute paths work, and a relative path is inside the project folder |
| `pitch` / `cues` | `pitch.md` / `cues.json` | other file names, e.g. to keep two cuts in one project |

## Voice engines

The voice comes from an engine: IndicF5 for Bangla and Chatterbox Turbo for English unless `"engine"` names another. An engine is a small Python class, so you can plug in another model (Indic Parler-TTS, svara-TTS, a model running in its own virtual environment or on a server) without changing this repo:

```json
{ "language": "bn", "engine": "my_engines.parler:ParlerEngine", "voice": "voices/aditi" }
```

The module must be importable (put it in the repo or install it into `.venv`). The class says which languages it speaks, which files a voice folder needs and whether it has a voice of its own, and implements `prepare()` and `speak()`. The full contract is at the top of [`studio/tts.py`](../studio/tts.py), and [`tests/fake_engine.py`](../tests/fake_engine.py) is a minimal working example. Try an engine on one line with `studio.speak <voice> "text" out.wav --language bn --engine my_engines.parler:ParlerEngine`.

### Google voice (optional, cloud)

`studio/google_tts.py` speaks through Google's Gemini text-to-speech with **your own API key**. It needs no model download and covers Bangla, English and [many other languages](https://ai.google.dev/gemini-api/docs/speech-generation#languages). It is off unless a project asks for it.

**Know before you use it:**
- The narration text is sent to Google. On the free tier Google may use it to improve its products, so keep confidential scripts on the local engines or a paid key.
- The free tier allows few requests per day ([your limits](https://aistudio.google.com/rate-limit)). A key from a project with billing turned on costs money ([prices](https://ai.google.dev/gemini-api/docs/pricing)); the studio can't tell which kind yours is.

1. Create a key at https://aistudio.google.com/apikey and save it outside the repo. Run this, paste the key and press Enter; it isn't shown and stays out of your shell history:

   ```bash
   mkdir -p ~/.config/voiceover-studio && (umask 077; read -rs KEY; printf %s "$KEY" > ~/.config/voiceover-studio/google-key)
   ```

   Or set `GEMINI_API_KEY` (or `GOOGLE_API_KEY`, which wins if both are set).
2. Choose the engine in `project.json`. `speed` 1.0 keeps Google's own pace:

   ```json
   { "language": "bn", "engine": "studio.google_tts:GoogleEngine", "voice": "builtin", "speed": 1.0 }
   ```

3. For another voice or a speaking style, make a voice folder with a `reference.json` and set `"voice": "voices/presenter"`. Names are in [Google's list](https://ai.google.dev/gemini-api/docs/speech-generation#voices). Emotions work as usual, as subfolders (`voices/presenter/excited/reference.json`):

   ```json
   { "voice": "Sulafat", "style": "warm, clear and unhurried" }
   ```

Each scene is one request per speaker and mood, cut into phrases at the pauses, so captions and highlights stay in sync. If the cuts can't be found, that scene is spoken phrase by phrase, which takes more requests; so do `retakes` and `fixed_seconds`. Finished phrases are cached: when the daily limit stops a run, start the same command again later and it carries on.

## Troubleshooting

| Message or symptom | Cause and fix |
|--------------------|---------------|
| `digits in narration (write numbers in words)` | a digit in `pitch.md`; write it as words (or map it in `voice_spellings`) |
| `cue phrase not found in narration: …` | the `at` text isn't in that scene's narration exactly, or it comes before the previous anchor; copy it from `pitch.md` |
| `scene N: no cues` | add an entry for scene N to `cues.json` |
| `shot not found: …` | no `shots/<name>.jpg|.png`, or for `card/…` run `studio.cards` first |
| `KeyError` for a scene number in `narrate` | `--only` names a scene that isn't in `pitch.md` (check the `### Scene N:` heading) |
| Missing `timings.json` / scene wav in `build` | run `studio.narrate` (for the scenes you are building) |
| Captions show boxes or the wrong font | Kalpurush isn't installed; re-run `./setup.sh` or set `video.caption_font` / `cards.font` |
| `No such filter: 'ass'` | your ffmpeg lacks libass; install Homebrew's or your distro's ffmpeg |
| `Google Chrome is needed to render the cards` | install Chrome or Chromium (`setup.sh` prints the command) |
| Mumbling, skipped words, wrong accent (Bangla) | `reference.txt` doesn't match `reference.wav`; fix it word for word, or choose a cleaner span |
| `… must be longer than 5 s for the English engine` | the voice's `reference.wav` is too short for Chatterbox; cut a longer span with `make_voice` |
| `The English engine is not installed` / `The Bangla engine is not installed` | that language wasn't chosen at setup; run the command in the message (`LANGUAGES=en ./setup.sh` or `LANGUAGES=bn ./setup.sh`). It adds the language and keeps the rest |
| `.venv was made with another Python version` | `rm -rf .venv` and run `./setup.sh` again (the project needs Python 3.12) |
| English garbles a word or skips one | set `"retakes": 2`; respell names in `voice_spellings` (e.g. `"bKash": "bee-cash"`) |
| One word always wrong | respell it in `voice_spellings` (hyphenate, or write it how it sounds) |
| Voice too fast or flat | lower `speed`; use a calmer reference clip; add `slow_scenes` or `comma_scenes` |
| A highlight is offset | the box was measured on a different-size screenshot; re-measure on the shot you're using |
| Slow on Linux | no GPU means CPU inference; use `--only` while iterating, and do the full narration once at the end |
| Linux has an NVIDIA GPU but it's still slow | run `.venv/bin/python -m studio.device`: it says whether PyTorch sees the GPU and, if not, why (CPU-only build, or a driver older than 580: use `TORCH_CUDA=cu126`) |

## Layout

```
studio/         the pipeline
  tts.py          the two engines (IndicF5 for bn, Chatterbox for en) + a voice; Voice.speak()
  narrate.py      pitch.md -> narration/ (wavs, timings, captions)
  cards.py        project.json -> cards/ (title, closing, extra, process map, insets)
  build.py        narration + shots + cards + cues -> video
  speak.py        one line, for testing a voice or a word
  device.py       which device (mps / cuda / cpu) the models run on, and why not the GPU
  make_voice.py   recording -> voices/<name>/
  config.py       project folder + project.json loader
tools/          pick_stock_speaker.py
voices/         one folder per voice (audio git-ignored, except the bundled speaker-00737)
projects/       one folder per video; _template/ (bn) and _template-en/ (en) to copy (others git-ignored)
docs/           this guide and MODELS.md (models, links, licences)
.claude/skills/ the Claude Code skill (loaded automatically inside the repo)
models/ .venv/  created by setup.sh (git-ignored)
```

## Using Claude Code

The skill in `.claude/skills/narrated-demo-video/` loads automatically when you run Claude Code inside the repo; to use it from other folders, copy it with `cp -r .claude/skills/narrated-demo-video ~/.claude/skills/`. Then ask Claude for "a narrated demo video of …". It works through this guide:

1. agrees the story, audience, length and language with you
2. picks or makes a voice ([section 2](#2-make-a-voice-once-per-voice))
3. drafts the pitch for your review ([section 4](#4-write-the-pitch-pitchmd))
4. narrates, with `"retakes"` on ([section 5](#5-narrate))
5. takes the screenshots through Claude in Chrome, or asks you for them ([section 6](#6-capture-the-screenshots))
6. writes `cues.json`, measuring boxes from the screenshots ([section 7](#7-cues-and-highlight-boxes-cuesjson))
7. renders the cards and a preview, and checks the preview frames ([sections 8-9](#8-cards-process-maps-and-insets))
8. builds the full video and tells you what to listen for

It can't hear the audio, so the voice, accent and pacing are yours to judge.

You choose how involved to be:
- **Guided** (the default): it stops for you at steps 1, 3 and 7.
- **One-shot:** say "in one go" or "don't ask me", and it decides everything itself, recording each choice in `projects/<name>/DECISIONS.md` so you can change it and rebuild.
- **Custom:** name the checkpoints you want, e.g. "just show me the script".

In every mode it still asks before cloning a real person's voice, large downloads, logins, or when it needs screenshots it can't take.
