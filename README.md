# Bantu Editor — AI Video Editor for Shorts, Reels & Automated Video Editing

**A general-purpose professional AI video editing engine that knows what
kind of video it is editing** — an automated video editor for YouTube
Shorts, Instagram Reels and TikTok, with auto captions (80 caption styles), a caption
generator, video effects, transitions and colour LUTs, built on FFmpeg
video editing.

Most editors give you tools. Bantu Editor gives you *judgment*: it carries
**37 video-type profiles** — music/lyrical, gaming, sports, tech review,
tutorial, vlog, podcast, news, comedy, fitness, cooking, travel,
education, business, wedding, documentary, kids, dance, fashion,
automotive, finance, short film, ASMR, livestream clips, compilations and
more. Each profile knows how that type of video should be edited: which
captions (style, placement, timing — or none), how the hook works, which
transitions fit, pacing, colour grade stance, SFX policy, audio targets,
export shape, a QA checklist, and which steps are **forbidden** for that
type.

## Showcase — what this video editor actually makes

Real Bantu Editor renders across video types (not mockups) — podcast,
cooking, travel, fitness, product and coffee edits, each with the hook,
word-timed auto captions and colour grade its type profile calls for:

![AI video editor showcase podcast cooking travel fitness product coffee Shorts Reels edits](assets/showcase-grid.svg)

*One editor, many video types: hook overlay in the top safe area,
word-timed captions, vertical 9:16 reframe for Shorts/Reels/TikTok, and
LUT grades (warm, teal-orange, film, vintage — 8 included) only where
the type earns one.*

### Moving demos

Word-by-word caption motion (podcast / talking-head profile):

![Auto captions word by word caption motion demo](assets/showcase-caption-motion.svg)

Before / after: raw travel footage wipes into the finished edit
(hook + captions + teal-orange grade):

![Before and after automated video editing travel demo](assets/showcase-before-after.svg)

Lyrical / music video profile — big word-synced captions behind the
characters, hero word highlighted:

![Lyrical music video editor anime emotions style captions demo](assets/showcase-lyrical.svg)

MP4 versions of the demos are in `assets/` in the download zip
(`demo-caption-motion.mp4`, `demo-before-after.mp4`).

37 video-type profiles in total — from music, sports and tech review to
wedding, documentary and ASMR. Showcase photos: Wikimedia Commons
(CC BY / CC BY-SA / public domain), edited with Bantu Editor.

## The philosophy: restraint, not tool-stuffing

Professional editing is the right tool, at the right moment, at the right
intensity — or not using it at all. So Bantu Editor's defaults are
**restraint defaults**:

- **No automatic LUT, beat-flash, hook, SFX or captions — ever.** Each is
  opt-in, and each opt-in carries a written `--reason` ("step = timestamp
  + why this moment earns it") that lands in the report.
- A step **forbidden by the type profile is skipped with a reason** even
  if you pass its flag (news/documentary forbid hook pills and added SFX;
  ASMR forbids loudnorm so quiet dynamics survive; kids' video forbids
  beat-flash; gaming clips keep true game colours).
- Every run writes a **report**: type + detection evidence, every tool
  **used** with its reason, every tool **skipped** with its reason, plus QA
  frames. Silent skipping is not allowed; a failed step exits non-zero.
- If the video type can't be detected with confidence, the tool **refuses
  to guess** and asks you to pass `--type`.

## The closed loop: analyze → plan → validate → render → report

Never edit blind. Every edit runs the same five steps, with a real
command for each — this is the workflow an AI agent (or you) follows:

```bash
# 1. ANALYZE — probe, scene cuts, silences, volume, keyframes, transcript
python3 analyze.py in.mp4 --frames frames/ --transcribe --out analysis.json
#    LOOK at the frames. Read the transcript. Note low-confidence words.

# 2. PLAN — write EDIT-PLAN.md: the moment, and every tool justified by
#    a timestamp in THIS video (or deliberately not used, with reason).

# 3. VALIDATE — dry-run the plan against the type profile first
python3 pro_edit.py in.mp4 --out out.mp4 --type tutorial --dry-run \
    --hook "The step everyone skips" \
    --reason "hook=0-3s: the skipped step is the whole point"
#    Profile-forbidden steps come back skipped-with-reason. Fix the plan,
#    not the profile. engine.py timelines: python3 engine.py --validate t.json

# 4. RENDER — only the justified opt-ins, each with its --reason
python3 pro_edit.py in.mp4 --out out.mp4 --type tutorial \
    --hook "The step everyone skips" \
    --reason "hook=0-3s: the skipped step is the whole point"

# 5. REPORT — read <out>.pro-report.md (used vs skipped, with reasons),
#    frame-check the QA frames against the plan, remove anything that
#    covers the subject or does not visibly improve the video.
```

Captions follow the same rule: only from real word timings
(`--words` or explicit `--transcribe`), verified on frames — a caption
style is chosen from the type profile and the moment, never stuffed in
because it looks fun. The 80 styles are there when the moment earns one.

## Install & quickstart (FFmpeg video editing CLI)

Requirements: **Python 3.10+** and **ffmpeg** on your PATH. This is a
command-line engine, not a double-click app. Optional features use extra
packages (see `requirements.txt`) and optional external tools; the core
pipeline degrades honestly and tells you what is missing.

```bash
git clone https://github.com/aalianbutt12-lab/bantu-editor.git
cd bantu-editor
python3 pro_edit.py --list-types          # all 37 type profiles + recipes
python3 pro_edit.py in.mp4 --out out.mp4 --type general --dry-run
python3 pro_edit.py in.mp4 --out out.mp4 --type tutorial \
    --hook "The step everyone skips" \
    --reason "hook=0-3s: the skipped step is the whole point of the video"
```

More examples:

```bash
# Gaming clip: true colours, hook from the actual moment, no decoration
python3 pro_edit.py clip.mp4 --out clip-pro.mp4 --type gaming \
    --hook "He had no parachute" --reason "hook=0-3s: the fall starts here"

# Talking video with real word timings for karaoke captions
python3 pro_edit.py talk.mp4 --out talk-pro.mp4 --type talking \
    --words words.json --reason "captions: verified transcript timings"

# Music / lyrical (locked emotions style profile)
python3 pro_edit.py reel.mp4 --out reel-pro.mp4 --type lyrical
```

Input is never modified; output is written atomically, with
`<out>.pro-report.md/.json` and QA frames in `<out>-frames/` next to it.

## What's inside

| File | What it does |
|---|---|
| `pro_edit.py` | The professional pass: 37 type profiles, detection, restraint defaults, used/skipped report |
| `engine.py` | Timeline-JSON renderer (templates, scenes, captions, SFX cues) |
| `analyze.py` | Step 1 of the closed loop: probe, scene cuts, silences, volume, keyframes, optional word-timed transcript |
| `captions.py` | Animated captions — **80 styles** from word timings (see below) |
| `effects.py` | Hooks, keyframe text, freeze-zoom, beat effects, LUTs |
| `transitions.py` | FFmpeg xfade transition presets |
| `toolbox.py` | Optional helpers: stem separation, silence cut, scene cuts |
| `openverse_sfx.py` | CC0 sound effects from Openverse (cache-first) |
| `music.py` | Optional music generation hooks + local fallback |
| `templates.json` | 1120 caption/scene templates (280 per layout) |
| `luts/` | 8 colour LUTs (.cube) |
| `assets/` | Showcase images from real renders (used in this README) |
| `example.timeline.json` | Generic example timeline for `engine.py` |
| `PRO-EDITING-AGENT.md` | The editing workflow: analyze → plan → validate → render → report |

## Caption styles (80)

`python3 captions.py --list-styles` prints all 80. Families:

- **Core motion** — karaoke-bold/sweep, word-pop, bounce-in, typewriter,
  neon-glow, boxed-pill, outline-stroke, gradient, shake-keywords,
  fade-slide, star-accent, boxed, minimal, neon, pop
- **Preset looks** (`cc-`) — black/white pill, white/black outline,
  purple bg, yellow marker, blue outline, mint pill, pink/green outline,
  sunset gradient, yellow outline, sky glow
- **Animation families** (`cc-`) — word highlight, dynamic highlight,
  box highlight, karaoke fill, pop, pop-zoom, bounce, reveal,
  word-reveal, typewriter, glow, flicker, focus-zoom, dynamic, color-pop
- **Fun pack** (`fun-`) — graffiti bubble, crown, neon tube, neon
  green/red, glow serif, neon stack, gothic, gold Nastaliq, handwritten,
  marker yellow/swipe, retro poster, meme impact, pixel block, slime,
  gradient fire, glitch, pop bubble, 3D extrude, horror, brush gold,
  cinematic gold, pixel arcade, elegant gold
- **Mixed Roman + Urdu** (`fun-roman-urdu`) — Roman words bold white and
  Urdu words gold Nastaliq glow **in the same caption line**, word by
  word; common Roman-Urdu words (mohabbat, dil, ishq, zindagi…) convert
  to Nastaliq automatically
- **Template looks** (`tpl-`) — Nastaliq minimal line-by-line, Nastaliq
  verse stack with moving phrase highlight, Roman stacked caps with key
  words enlarged, glow-bloom multicolor pop
- **Classic aliases** — karaoke, bold, reveal, tiktok, classic

Styles reference fonts by name (Anton, Montserrat ExtraBold, Inter Bold,
Luckiest Guy, Playfair Display, Bebas Neue, DejaVu Sans Mono,
Noto Nastaliq Urdu). Install them or drop `.ttf` files in `./fonts`
(or set `BANTU_FONTS`); missing fonts fall back to a system sans and the
look changes — the Nastaliq styles need Noto Nastaliq Urdu.

## Configuration

No machine-specific paths are baked in. Optional locations are set by
environment variables, with relative fallbacks:

- `BANTU_FONTS` — font directory (else `./fonts`, `../fonts`, system fonts)
- `BANTU_EDITOR_PYTHON` — Python for optional tool venvs (else `../venv`)
- `BANTU_SFX_LIBRARY`, `EARSHOT_BIN` — SFX cache / optional earshot CLI
- `BANTU_EDITOR_TOOLS`, `BANTU_MUSIC_TOOLS`, `BANTU_MODELS_DIR` — optional
  external tools and models

## Template layouts (`engine.py`)

Every template in `templates.json` carries a `layout`, and all four are
implemented. A timeline can also set a top-level `"layout"` to override its
template's. No layout anywhere = `band-center`, the locked lyrical style,
unchanged.

| Layout | What it renders (720×1280 canvas) |
|---|---|
| `band-center` (default) | Scene band centred between black bars, header above the band, hook in the top bar, big captions behind the character in the band |
| `band-top` | Scene band flush with the top edge; header + hook in the black area below the band; captions stay in the band |
| `full-frame` | Scene fills the whole frame (cover crop, no black bars); header/hook over a dark top scrim, big captions upper-middle behind the character cutout, note centred lower, sub above the bottom safe area |
| `split` | Scene panel on the top half, caption panel below: header + big/note/sub captions in the lower black panel, hook pill over the scene. No rembg cutout — the words are not under the scene, so behind-character does not apply (and rembg is not required) |

Unknown layout names warn on stderr and fall back to `band-center`.
`engine.py --validate <timeline.json>` prints the resolved layout.

## Honest limitations

- It is a **CLI engine**, not a GUI or double-click app (yet).
- Layouts are fixed geometry on the 720×1280 canvas — there is no
  per-layout position/size tuning in the timeline yet, and `full-frame`
  cover-crops the scene to 9:16, so wide scenes lose their sides.
  `split` has no behind-character caption effect by design (see above).
- Type detection uses input/filename evidence, not content recognition —
  pass `--type` when in doubt; the tool refuses low-confidence guesses.
- Some features need optional packages/tools (background removal,
  transcription, stem separation, music generation); missing pieces are
  reported, never faked.
- Profiles are recipes and guardrails. A human (or agent) still watches
  the video and writes the edit plan — see `PRO-EDITING-AGENT.md`.

## FAQ — AI video editor, auto captions & Shorts/Reels editing

**What is Bantu Editor?**
An open, command-line AI video editor for automated video editing: it
edits Shorts, Reels and TikTok-style vertical video (and other shapes)
with hooks, captions, effects, transitions and LUTs — guided by 37
video-type profiles instead of one generic preset.

**Can it generate auto captions for my video?**
Yes. `captions.py` is a word-timed caption generator with **80 styles**
(karaoke, word highlight, pop, bounce, glow, glitch, graffiti, neon,
Nastaliq, mixed Roman+Urdu in one line, and more), from a words
JSON or optional transcription. Captions are only added when real
timings exist — never invented.

**Is this a video editor for YouTube Shorts and Instagram Reels?**
Yes — vertical 1080×1920 Shorts/Reels editing is a first-class shape,
including hook overlays in the top safe area and blur-fill reframes.
Other types (tutorial, podcast, wedding, documentary…) keep their own
aspect and pacing rules.

**What video effects and transitions are included?**
Hook pills, keyframe text, freeze-zoom, beat effects, tracking/stabilize
helpers, FFmpeg xfade transition presets, and 8 colour LUTs — each
opt-in with a written reason, and forbidden where the type profile says
so (for example, no hook pills on news, no loudnorm crushing ASMR).

**How is this different from a normal FFmpeg script?**
FFmpeg is the engine; Bantu Editor is the judgment layer on top: type
detection, per-type editing recipes, restraint defaults, forbidden
steps, and a used/skipped report for every run.

**Can my AI agent use this repo to edit videos for me?**
Yes — point your agent at this repo and `PRO-EDITING-AGENT.md`. It
documents the analyze → plan → validate → render → report closed loop so an
agent edits like a professional instead of stuffing tools in.

## License

No open-source license is granted at this time — all rights reserved by
the author. You may view the code; reuse requires permission. (A license
choice may be announced in a future release.)
