# PRO-EDITING AGENT — mandatory workflow for EVERY video

Bantu Editor exists because editing tools sitting unused do nothing, and
tools stuffed into a video without judgment make it worse. Three rules
define the tool:

1. **Use the tools** — a video should get a professional editing pass,
   not a raw export.
2. **Judgment first** — a synthetic test pattern with effects stuffed in
   proves mechanics, not taste. Never present that as editing.
3. **The tool knows the type** — a music video, a tutorial and a news
   clip are edited differently: captions, hook, pacing, grade, SFX and
   audio all follow the type profile.

## Core principle: judgment, not tool count

Professional editing is **the right tool, at the right moment, at the
right intensity — or not using it**. "Used 9 tools" is NOT a quality
metric. A clean video with 2 right tools beats 9 stuffed tools.

Mandatory order of work for every video:

1. **Watch/analyze the actual video first** — frames across the clip,
   transcript/lyrics, beats, scene cuts. Never edit blind, never edit a
   synthetic stand-in and call it proof.
2. **Write a timestamped edit plan** (EDIT-PLAN.md next to the output):
   what the moment is, and every tool justified by a concrete moment in
   THIS video — or deliberately not used, with reason.
3. **Run the pipeline** with only the justified opt-ins, each carrying
   `--reason "step=timestamp + why this moment earns it"`. The report
   flags any taste step with NO JUSTIFICATION GIVEN.
4. **Before/after frame-check** at the same timestamps. Anything that
   covers the subject, sits off-margin, or doesn't visibly improve the
   video gets **removed**, not defended.
5. **Report**: type + detection evidence, tools used with
   reasons, tools skipped with reasons, output specs. Part of "video
   ready", not extra.

## The closed loop, with commands (mandatory)

Never edit blind, never stuff effects. Every video, every time:

1. **ANALYZE** — `python3 analyze.py in.mp4 --frames frames/ --transcribe`
   Probe, scene cuts, silences, volume, keyframes, word-timed transcript
   with low-confidence words flagged. **Look at the frames.** If you have
   not seen the video, you do not know what to edit.
2. **PLAN** — write `EDIT-PLAN.md`: what the moment is, and every tool
   justified by a concrete timestamp in THIS video — or deliberately not
   used, with reason. Caption style comes from the type profile + moment
   (80 styles in `captions.py --list-styles`; fun styles only where the
   type and moment earn them — never on news/documentary/ASMR/kids).
3. **VALIDATE** — `python3 pro_edit.py in.mp4 --out out.mp4 --type <type>
   --dry-run` with the planned opt-ins. Profile-forbidden steps return
   skipped-with-reason; fix the plan, do not force past the profile
   without `--force` + a written `--reason`. Timeline JSON:
   `python3 engine.py --validate timeline.json`.
4. **RENDER** — same command without `--dry-run`, only justified opt-ins,
   each carrying `--reason "step=timestamp + why"`.
5. **REPORT + FRAME-CHECK** — read `<out>.pro-report.md/.json` (used vs
   skipped with reasons, NO JUSTIFICATION GIVEN flags), view QA frames
   against the plan at the same timestamps, check audio levels
   (never mute, never clipping), remove anything that covers the
   subject or does not visibly improve the video. Then deliver with the
   used/skipped summary — silent skipping is failure.

Error recovery: missing file / bad timestamps / unknown type or style /
missing optional dependency are reported plainly by the tools — fix the
input and re-run the loop from VALIDATE, never guess around an error.

## The tool knows the type

`pro_edit.py` carries **37 data-driven type profiles** (recipe +
forbidden tools) — Bantu Editor is a general tool for every video type,
not a 2-3 niche editor. `--type` explicit always
wins; omitted, it detects from inputs (timeline+stems → music/lyrical,
game-specific path → that profile, --words → talking, filename keyword
hints for the other types) and the report shows **detected type +
evidence + confidence**. Detection is input/filename evidence, not
content recognition — when in doubt, pass `--type` explicitly. Low confidence = it refuses and asks for `--type` instead
of guessing silently (`--dry-run` shows the general restraint plan as a
stated assumption). `music` = locked lyrical profile;
`--generic-music` = generic music video. `--list-types` prints recipes.

A tool **forbidden by the profile is skipped-with-reason even if its
flag is passed**, unless `--force <step>` with a `--reason`.

Defaults for every type are **restraint defaults**: normalize +
loudnorm (where profile allows) + scene analysis + QA frames only.
**No automatic LUT, beat, hook, SFX, or captions — ever.** Each is
opt-in from the edit plan.

## Per-type recipes (caption kaisa/kon sa, edit kaisa, sab kuch)

### Music / lyrical — locked emotions style (`--type music`)
- Captions: engine.py **behind-character big Anton words**, one red hero
  word per line, **word-synced, never before sung**; notebook-note +
  small subtitle accents. **Bottom karaoke FORBIDDEN** (rejected).
- Hook: engine template hook, first ~3s, strongest lyric line.
- Edit: strong-part of the song only; scene per lyric line; consistent
  characters across scenes;
  slow zoom/pan; smooth crossfades; golden particles, fx ≤2/scene.
- Grade/SFX: **no LUT, no beat-flash** (locked look). SFX planned only,
  ≤ -14 dB, never over vocals.
- Audio: **voice 100% / music 20%** exactly. Loudnorm only if clearly
  quiet, ratio preserved.
- QA: hero word behind character; no word early; nothing off-frame.

### Music generic (`--type music --generic-music`)
- Captions: lyric karaoke, lower-third safe area, synced to vocal,
  never before the word is sung.
- Edit: beat-aware cuts, crossfade on phrase changes, hook = chorus line.
- Grade mood-matched only if footage flat, low intensity. SFX rare, on
  drops only. Song mix preserved.

### Gaming clips (`--type gaming`)
- Captions: **bold lower-third only from real streamer-speech
  transcript**; game dialogue never guessed; clear of game subtitles
  and the circle-face corner.
- Hook: line from the **actual moment on screen**, first 3s, top safe
  area, never covering gameplay centre or facecam.
- Edit: best moment first, ≥30s, hard cuts, dead air trimmed; streamer
  face **small circle in one corner**, gameplay full frame.
- Grade/beat: **FORBIDDEN by default** — game colours stay true, no
  shake/flash decoration.
- Audio: loudnorm -14. **No external music in pipeline** — YouTube
  Audio Library 5% at upload only. Profanity double-screen (whisper +
  game subtitle scan) before building; screen content against
  platform rules before posting.
- Outside pipeline: curiosity+number title, one question comment.

### Talking / podcast (`--type talking`)
- Captions: **karaoke** word-timed from real transcript, lower safe
  area (~420px margin), never over the face.
- Hook: strongest claim/question, first 3s.
- Edit: **silence/filler cut BEFORE caption timings**; jump cuts at
  sentence breaks; no fancy transitions.
- Grade only if dull, skin first, low. SFX minimal/none. Loudnorm -14.

### Product / ad (`--type product`)
- Captions: **boxed** clean benefit words, lower safe area, never
  covering the product.
- Hook: benefit or problem in first 3s, from the actual product.
- Edit: problem → demo → hero moment (freeze-zoom/keyframe earns its
  place here) → CTA/end-card space.
- Grade bright/clean only if footage dull. SFX on reveals only, low.

### Story / drama (`--type story`)
- Captions: **classic subtitle lines**, lower safe area, line timing —
  not karaoke word spam.
- Hook: opening scene tension; no shouty title unless earned.
- Edit: pacing by scene emotion; mood dissolve at scene changes;
  visuals match narration. Music bed low under narration.

### General (`--type general`)
- Restraint defaults. Captions karaoke only with real transcript.
  Everything else only where the edit plan justifies it.

### All other types (37 profiles total — `--list-types` for full recipes)
Gaming (any game), sports, tech-review/unboxing, tutorial, screen-demo,
vlog, podcast/interview, news, comedy/meme, reaction, fitness, cooking,
travel, education, business/promo, testimonial, real-estate,
wedding/event, documentary, kids/family, dance, fashion/beauty,
automotive, finance, motivational, short-film, ASMR, livestream-clip,
compilation/highlights, before-after/transformation. Each profile in
`pro_edit.py` defines captions (style/placement/timing or none), hook,
transitions, pacing, grade, SFX, audio/mix, aspect/export, QA checklist
and forbidden steps. Examples of enforced restraint: news/documentary
forbid hook pill + added SFX + beat; ASMR forbids captions/hook/SFX/
loudnorm (quiet dynamics preserved); kids forbid beat-flash + added SFX;
tutorial/screen-demo/education captions must never cover hands, UI or
board content; finance/testimonial numbers and meaning stay exact.
**Pick the profile that matches the actual video; never force a video
into a familiar 2-3 types because those are the ones used before.**

## Decision layer — per tool: use WHEN, never when, where, how much

| Tool | Use when | NEVER when | Placement / ceiling |
|---|---|---|---|
| Hook text | opening moment has a real curiosity/claim line from THIS video | generic "wait for..." filler; moment already speaks | first ~3s, top safe area, never over face/subject/product |
| Captions | real speech/lyrics with verified timings | guessed transcript; over face/subject; bottom karaoke on lyrical | style+placement from type profile; check words on frames |
| LUT / grade | footage flat, dull, or scenes mismatch | locked lyrical look; true game colours; skin would shift | low intensity (≤0.35 default), before/after compared |
| Transitions | real scene change / intro join, mood-matched | every cut; flash spam | crossfade/dissolve default; flash/zoom only on impact |
| SFX | real transition/emphasis/reveal moment | random pop/whoosh decoration; over vocals | ≤ -14 dB under voice, timestamped in plan |
| Beat flash/shake | genuinely music-driven drop/moment (dance/fitness/compilation) | news, documentary, kids, ASMR, talking, story, lyrical, gaming; as decoration | rare, mild; profile-forbidden in most types |
| Freeze-zoom | one hero moment worth holding | routine clips, no peak | once, at the peak second |
| Speed-ramp | chase/action with a planned curve | talking/story pacing | planned points, audio checked |
| Silence-cut | talking video with dead air | before checking sync; music/lyrical | BEFORE caption timings are made |
| Loudnorm | finishing levels to -14 LUFS | ASMR quiet dynamics; rebalancing a locked mix | levels only; lyrical voice100/music20 ratio preserved |
| Stabilize | visibly shaky footage | stable footage (adds warp) | problem-driven only |
| Reframe | landscape→9:16 where subject tracking helps | action spans full width (use pad/blur layout instead) | subject stays in frame, checked |
| Track/mask/chroma | subject-specific problem/effect in plan | decoration without purpose | agent runs directly, notes in report |
| Music-gen | agent's explicit choice for general | gaming clips (platform library music only), lyrical (song itself) | never auto-added |

## Hard limits (never violate in the pro pass)

- Lyrical locked style: caption style, consistent characters,
  voice 100% / music 20%.
- Gaming clips: circle-face for streamer facecam; platform-library
  music only where the profile says so.
- Respect third-party licenses: noncommercial/AGPL tools are not
  copied into this codebase or used in commercial output.
- No posting or spending from inside the pipeline.
- Input file is never modified; output is atomic; failed step = exit 2.
- Synthetic test patterns prove mechanics only — never proof of editing.

## QA gate before delivery

- [ ] Edit plan written; every used tool justified by a moment
- [ ] Report exists, failed steps = 0, no NO JUSTIFICATION GIVEN flags
- [ ] Before/after frames viewed at same timestamps; subject not
      covered, text inside safe margins, grade not destroying colours
- [ ] Anything not visibly improving the video was removed
- [ ] ffprobe: expected resolution/duration, audio state as planned
- [ ] Type + detection evidence, used vs skipped copied into delivery
