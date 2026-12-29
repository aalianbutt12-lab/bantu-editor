#!/usr/bin/env python3
"""Bantu Editor — professional editing pass.

Problem this fixes: editor tools existed but videos were made without
using them. This pipeline runs the fitting Bantu Editor tools on a video
in ONE command and writes a report listing every tool USED and every
tool SKIPPED with its reason. Silent skipping is not allowed.

JUDGMENT FIRST: professional editing is
not stuffing tools in. The agent FIRST watches/analyzes the actual video
(frames + transcript/lyrics + beats + scene cuts), writes a timestamped
edit plan justifying every tool by a concrete moment in THIS video, and
applies only those. Defaults are therefore RESTRAINT defaults: no
automatic LUT, beat flash/shake, hook, SFX, or captions for any type —
each is opt-in by flag, and every opt-in should carry a --reason
"step=timestamp + why this moment earns it", which lands in the report.
A clean video with 2 right tools beats 9 stuffed tools. See the
decision layer in PRO-EDITING-AGENT.md.

Usage:
  venv/bin/python pro_edit.py in.mp4 --out out.mp4 --type general
  venv/bin/python pro_edit.py clip.mp4 --out clip-pro.mp4 --type gta \
      --hook "<line from the actual moment>" \
      --reason "hook=0-3s: <what happens on screen that earns it>"
  venv/bin/python pro_edit.py reel.mp4 --out reel-pro.mp4 --type lyrical
  venv/bin/python pro_edit.py in.mp4 --out out.mp4 --dry-run   # plan only

Types: 37 profiles (music/lyrical, gaming, sports, tech, tutorial,
  vlog, podcast, news, comedy, fitness, cooking, travel, education,
  business, wedding, documentary, kids, dance, fashion, automotive,
  finance, motivational, film, asmr, livestream, compilation, etc. —
  see --list-types). Defaults = normalize + loudnorm (profile
  permitting) + scene analysis + QA frames:
  general  captions ONLY from a real --words file or explicit
           --transcribe (never auto-guessed); LUT/hook/SFX/beat opt-in.
  gta      game colours are NOT recoloured and nothing shakes/flashes
           by default; captions only from --words. Adds NO external
           music (5% YouTube-library rule) and does not touch the
           circle-face edit — those are content rules for the agent.
  lyrical  LOCKED style protected: no caption replacement, no LUT, no
           loudnorm, no beat by default (voice 100% / music 20% and
           behind-character captions stay exactly as engine.py made
           them). Pass explicit flags to override, the report shows it.
           With --timeline/--vocals/--instrumental it first renders via
           engine.py, then does the (light) pro pass + QA.

Every run writes <out>.pro-report.json + <out>.pro-report.md and QA
frames in <out>-frames/. Input is never modified; output is written
atomically. A failed optional step is recorded as FAILED, the pipeline
continues with the last good file, and the exit code is 2 so the agent
must look at the report instead of delivering blind.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
# Optional tools venv next to this folder (../venv), or $BANTU_EDITOR_PYTHON
_venv_py = os.environ.get("BANTU_EDITOR_PYTHON") or os.path.join(
    os.path.dirname(HERE), "venv", "bin", "python")
PY = _venv_py if os.path.exists(_venv_py) else sys.executable

# ---------------------------------------------------------------------------
# TYPE PROFILES — the tool itself knows how each kind of video is edited
# The tool itself knows how each kind of video is edited: which captions,
# where they sit, how it is cut. Profile drives caption style/placement/timing,
# hook style, transitions, pacing, grade stance, SFX stance, audio,
# aspect/export, QA checks, and FORBIDDEN steps. A forbidden step is
# skipped-with-reason even if its flag is passed, unless --force <step>
# with a --reason. Restraint still applies inside every profile: profile
# says HOW a tool is used IF the moment earns it, never "always stuff it".
PROFILES = {
    "lyrical": {
        "label": "Music / lyrical — locked emotions style",
        "captions": "engine.py behind-character big Anton words, one red "
                    "hero word per line, word-synced NEVER before sung; "
                    "notebook-note + small subtitle accents. captions.py "
                    "bottom karaoke is FORBIDDEN in this locked style",
        "caption_style": None,  # captions.py not used
        "hook": "engine template hook, first ~3s, strongest lyric line",
        "transitions": "smooth crossfade / slow zoom-pan between scenes",
        "transition_preset": "crossfade",
        "pacing": "strong-part of song only, scene per lyric line, "
                  "emotional arc to chorus peak; same boy/girl characters",
        "grade": "locked look, NO LUT recolour",
        "sfx": "planned cues only, low (<= -14dB), never over vocals",
        "audio": "voice 100% / music 20% exactly; loudnorm only if "
                 "clearly quiet and ratio preserved",
        "loudnorm_default": False,
        "aspect": "1080x1920 locked layout (engine 720x1280 kept, no "
                  "pointless upscale unless --size given)",
        "forbidden": ["captions", "lut", "beat"],
        "qa": ["hero word behind character, red, biggest",
               "no caption word appears before it is sung",
               "captions inside frame, characters unchanged",
               "voice100/music20 audible, music under voice"],
    },
    "music-generic": {
        "label": "Music video (generic)",
        "captions": "lyric captions word-synced to the vocal, karaoke "
                    "lower-third safe area; never before the word is sung",
        "caption_style": "karaoke",
        "hook": "strongest lyric/chorus line in first 3s",
        "transitions": "beat-aware cuts, crossfade on phrase changes",
        "transition_preset": "crossfade",
        "pacing": "cuts on beats/phrases, energy follows the song",
        "grade": "mood-matched grade only if footage is flat, low intensity",
        "sfx": "rare, on drops/transitions only, low under music",
        "audio": "song mix preserved; loudnorm only explicit if quiet",
        "loudnorm_default": False,
        "aspect": "1080x1920",
        "forbidden": [],
        "qa": ["lyrics synced, never early", "captions not over face",
               "cuts land on beat/phrase"],
    },
    "gta": {
        "label": "GTA / gaming clip",
        "captions": "bold lower-third ONLY from real streamer-speech "
                    "transcript (--words); game dialogue is not guessed; "
                    "keep clear of game subtitles and circle-face corner",
        "caption_style": "bold",
        "hook": "line taken from the actual moment on screen, first 3s, "
                "top safe area, never covering gameplay centre/facecam",
        "transitions": "hard cuts; crossfade only for intro join",
        "transition_preset": "crossfade",
        "pacing": "best moment first, >=30s Short, dead air trimmed",
        "grade": "NO recolour by default — game colours stay true",
        "sfx": "only on a real impact/emphasis moment, low; no random "
               "whoosh/pop",
        "audio": "loudnorm -14 LUFS; NO external music in pipeline "
                 "(YouTube Audio Library 5% at upload only)",
        "loudnorm_default": True,
        "aspect": "1080x1920, gameplay full frame, streamer face small "
                  "circle in one corner (agent edit, pipeline checks)",
        "forbidden": ["lut", "beat"],
        "qa": ["circle-face corner intact, face not covered by hook/captions",
               "hook/captions inside safe margins, gameplay visible",
               "profanity double-screen done (whisper + subtitle scan)",
               "no external music added"],
    },
    "talking": {
        "label": "Talking / podcast / face-to-camera",
        "captions": "karaoke word-timed from real transcript, lower safe "
                    "area (margin ~420px), never over the face",
        "caption_style": "karaoke",
        "hook": "strongest claim/question of the talk, first 3s",
        "transitions": "jump cuts at sentence breaks; no fancy transitions",
        "transition_preset": "crossfade",
        "pacing": "silence/filler cut BEFORE caption timings are made",
        "grade": "only if footage is dull/flat, low intensity, skin first",
        "sfx": "minimal; none by default",
        "audio": "loudnorm -14 LUFS, voice clear above everything",
        "loudnorm_default": True,
        "aspect": "1080x1920 (or --preserve-size landscape)",
        "forbidden": ["beat"],
        "qa": ["captions match speech, not over face",
               "jump cuts at sentence breaks, no clipped words",
               "hook is the strongest claim, not generic"],
    },
    "product": {
        "label": "Product / ad / demo",
        "captions": "boxed clean captions, benefit words, lower safe area, "
                    "never covering the product",
        "caption_style": "boxed",
        "hook": "benefit or problem in first 3s, from the actual product",
        "transitions": "smooth glide between shots; reveal on hero moment",
        "transition_preset": "smooth",
        "pacing": "problem -> demo -> hero moment -> CTA space at end",
        "grade": "bright clean grade ONLY if footage is dull, low intensity",
        "sfx": "on reveals only, low",
        "audio": "loudnorm -14 LUFS, voiceover clear",
        "loudnorm_default": True,
        "aspect": "1080x1920, product centred, end-card/CTA space kept",
        "forbidden": ["beat"],
        "qa": ["product never covered by hook/captions",
               "hook states benefit/problem in 3s",
               "CTA/end space present"],
    },
    "story": {
        "label": "Story / drama / narration",
        "captions": "classic subtitle-style lines, lower safe area, line "
                    "timing (not karaoke word spam)",
        "caption_style": "classic",
        "hook": "opening scene tension, no shouty title unless earned",
        "transitions": "mood-matched dissolve/crossfade at scene changes",
        "transition_preset": "dissolve",
        "pacing": "by scene emotion, let moments breathe",
        "grade": "mood grade only if scenes mismatch, low intensity",
        "sfx": "scene-matched ambience/emphasis only, low under narration",
        "audio": "narration clear, music bed low under it, loudnorm -14",
        "loudnorm_default": True,
        "aspect": "1080x1920 for Shorts; --preserve-size for landscape story",
        "forbidden": ["beat"],
        "qa": ["subtitles readable, line-timed, not karaoke spam",
               "visual matches narration/scene",
               "music bed under narration, not over it"],
    },
    "general": {
        "label": "General (restraint defaults)",
        "captions": "karaoke ONLY with real --words/--transcribe, lower "
                    "safe area, never over face/subject",
        "caption_style": "karaoke",
        "hook": "only if opening moment earns one, line from this video",
        "transitions": "only at real scene changes, mood-matched",
        "transition_preset": "crossfade",
        "pacing": "scene analysis first, trim dead air only if talking",
        "grade": "none by default; flat/mismatched footage only, low",
        "sfx": "transition/emphasis moments only, low, never random",
        "audio": "loudnorm -14 LUFS",
        "loudnorm_default": True,
        "aspect": "1080x1920 (or --preserve-size)",
        "forbidden": [],
        "qa": ["subject not covered", "nothing stuffed in without a moment"],
    },
}

# --- Broad type coverage (tool must not stay stuck
# editing only 2-3 types). Same profile shape as above, compactly built.
# Restraint defaults still govern every profile: a recipe says HOW a tool
# is used IF the moment earns it; forbidden steps are enforced by the
# pipeline (captions/lut/beat/hook/sfx/loudnorm) unless --force+--reason.
def _p(label, captions, style, hook, transitions, preset, pacing, grade,
       sfx, audio, loud, aspect, forbidden, qa):
    return {"label": label, "captions": captions, "caption_style": style,
            "hook": hook, "transitions": transitions,
            "transition_preset": preset, "pacing": pacing, "grade": grade,
            "sfx": sfx, "audio": audio, "loudnorm_default": loud,
            "aspect": aspect, "forbidden": forbidden, "qa": qa}


PROFILES.update({
    "gaming": _p(
        "Gaming clip (any game, general)",
        "bold lower-third ONLY from real player/streamer speech; clear of "
        "game HUD, subtitles and facecam corner", "bold",
        "line from the actual play/moment, first 3s, top safe area, never "
        "covering HUD or centre action",
        "hard cuts; crossfade only for intro join", "crossfade",
        "best moment first, dead time trimmed, result/payoff kept",
        "NO recolour by default — game colours/HUD stay true",
        "only on a real impact/emphasis moment, low; no random whoosh/pop",
        "loudnorm -14 LUFS; game audio + voice balanced, no external "
        "music added by pipeline", True,
        "1080x1920 Shorts or --preserve-size landscape; facecam small in "
        "one corner, gameplay dominant",
        ["lut", "beat"],
        ["HUD/score/subtitles readable, not covered",
         "hook from real moment, gameplay visible",
         "voice audible over game audio"]),
    "sports": _p(
        "Sports / match highlights",
        "bold captions for commentary only from real transcript; score/"
        "clock graphics never covered", "bold",
        "the decisive play or scoreline tension, first 3s",
        "hard cuts on play changes; slow-mo replay only if source has it",
        "crossfade",
        "build-up short, peak play full, reaction/result kept; no dead "
        "build-up dragging",
        "true colours; only fix flat/mismatched broadcast footage, low",
        "crowd/whistle natural sound first; added SFX almost never",
        "loudnorm -14 LUFS; crowd energy kept, commentary clear", True,
        "1080x1920 with play centred, or --preserve-size landscape",
        ["beat"],
        ["score/clock/player action not covered",
         "peak play complete, not cut mid-action",
         "commentary captions match speech"]),
    "tech-review": _p(
        "Tech review / unboxing",
        "boxed clean captions, specs/benefit words; never covering the "
        "device, screen or ports being shown", "boxed",
        "verdict, price shock or key feature in first 3s, from the actual "
        "device", "smooth glide between angles; reveal on unbox/hero shot",
        "smooth",
        "unbox -> key features -> real test -> verdict; cut handling dead "
        "time", "bright clean only if footage dull; screen colours true",
        "on reveals only, low; natural clicks kept",
        "loudnorm -14 LUFS, voice clear over handling noise", True,
        "1080x1920, device centred, screen readable",
        ["beat"],
        ["device/screen/ports never covered",
         "specs in captions match spoken words",
         "verdict present, not only hype"]),
    "tutorial": _p(
        "Tutorial / how-to",
        "classic or boxed step captions, lower safe area; NEVER covering "
        "the hands, tools, ingredients or on-screen text being taught",
        "boxed",
        "the end result or the problem solved, first 3s",
        "clean cuts between steps; dissolve only on time skips",
        "crossfade",
        "result first, then steps in order, each step complete; trim "
        "waiting, never trim a needed step",
        "true colours so materials/ingredients read correctly; fix only "
        "flat footage, low",
        "minimal; natural sounds first, no pop on every step",
        "loudnorm -14 LUFS, instruction voice clearest", True,
        "1080x1920 or --preserve-size; step area fully visible",
        ["beat", "lut"],
        ["no step skipped or half-shown",
         "captions never cover hands/tools/screen text",
         "result shown at start and end"]),
    "screen-demo": _p(
        "Screen demo / software walkthrough",
        "minimal captions in empty margin only; NEVER over UI text, "
        "buttons, code or cursor target", "minimal",
        "the outcome the software achieves, first 3s, in margin space",
        "hard cuts between screens; no decorative transitions over UI",
        "crossfade",
        "one action per segment, cursor path readable, loading waits "
        "trimmed honestly (no fake instant results)",
        "NO grade — UI colours/text must stay exact and readable",
        "none added; real UI sounds only if already present",
        "loudnorm -14 LUFS, narration clear; keyboard/mouse noise low",
        True,
        "--preserve-size preferred; 1080x1920 only if UI stays readable",
        ["beat", "lut", "sfx"],
        ["UI text readable at final size",
         "captions/hook cover no UI element or cursor",
         "no step faked by trimming"]),
    "vlog": _p(
        "Vlog / day-in-life",
        "karaoke word-timed from real speech, lower safe area, never over "
        "faces", "karaoke",
        "the day's most interesting moment teased honestly, first 3s",
        "jump cuts at sentence/scene breaks; whip/flash only if shot "
        "already moves that way", "crossfade",
        "chronological or story arc; dead walking/driving trimmed, "
        "personality moments kept",
        "only if footage dull, skin first, low",
        "minimal; natural ambience carries it",
        "loudnorm -14 LUFS; ambience under voice, wind noise checked",
        True, "1080x1920 (or --preserve-size landscape)",
        ["beat"],
        ["captions match speech, faces clear",
         "no long dead stretches",
         "hook tease actually happens in video"]),
    "podcast": _p(
        "Podcast / interview clip",
        "karaoke word-timed from real transcript, lower safe area; speaker "
        "changes clear, never over faces", "karaoke",
        "strongest claim/answer of the exchange, first 3s",
        "jump cuts at sentence breaks; cutaway only to real reaction",
        "crossfade",
        "silence/filler cut BEFORE caption timings; question kept with "
        "answer so clip makes sense alone",
        "only if dull, skin first, low",
        "none by default; no meme SFX on serious answers",
        "loudnorm -14 LUFS, both voices level-matched", True,
        "1080x1920, speaker(s) framed, mic not covering captions",
        ["beat"],
        ["question+answer both present or claim stands alone",
         "captions attributed to right speaker by timing",
         "no clipped words at jump cuts"]),
    "news": _p(
        "News / current affairs",
        "classic subtitle lines from real speech; names/places spelled "
        "from source, never guessed; lower-third area kept clean",
        "classic",
        "factual headline in caption/description, NO shouty hook pill "
        "over footage", "hard cuts; dissolve only between locations",
        "crossfade",
        "facts first, context after; no suspense stretching, no "
        "reordering that changes meaning",
        "true colours; no mood grade on real events",
        "NO added SFX/music stings — natural sound only",
        "loudnorm -14 LUFS, reporter/voice clear, natural sound honest",
        True, "1080x1920 or --preserve-size; source visuals unobstructed",
        ["beat", "lut", "sfx", "hook"],
        ["names/numbers match source exactly",
         "no added SFX/grade/hook dramatising facts",
         "context not cut away misleadingly"]),
    "comedy": _p(
        "Comedy / meme / funny clip",
        "pop or bold captions timed to punchline; setup readable, "
        "punchline word lands WITH the joke, never early", "pop",
        "setup tension in first 3s; never spoil punchline in hook",
        "hard cuts for timing; freeze/zoom only on the reaction beat",
        "crossfade",
        "setup tight, pause before punchline protected, reaction held; "
        "dead air after joke trimmed",
        "true colours; grade only if footage broken/flat",
        "one earned emphasis SFX max, low; silence often funnier",
        "loudnorm -14 LUFS; laugh/reaction audio kept natural", True,
        "1080x1920, faces/reaction fully visible",
        ["lut"],
        ["punchline not spoiled early by hook/captions",
         "comic pause intact",
         "reaction shot held long enough"]),
    "reaction": _p(
        "Reaction video",
        "bold captions for reactor's real speech only; original content "
        "audio/subtitles not duplicated or covered", "bold",
        "the moment being reacted to teased without spoiling reaction",
        "hard cuts between source and reaction; picture-in-picture kept "
        "stable", "crossfade",
        "source moment -> reaction -> comment; long source stretches "
        "without reaction trimmed",
        "true colours both layers; no recolour",
        "minimal; reaction audio is the content",
        "loudnorm -14 LUFS; reactor voice above source audio", True,
        "1080x1920 split/PiP with both layers readable",
        ["beat", "lut"],
        ["source content readable, reactor face clear",
         "captions only reactor speech",
         "reaction syncs with source moment"]),
    "fitness": _p(
        "Fitness / workout",
        "boxed captions for exercise name/reps/form cues, never covering "
        "body position being demonstrated", "boxed",
        "the movement/result or challenge in first 3s",
        "cuts on rep/set changes; speed-ramp only on planned effort curve",
        "crossfade",
        "form shown full range, reps counted honestly, rest trimmed; "
        "warm-up/safety note not cut if present",
        "bright clean only if dull; skin/sweat natural",
        "on set completion only, low; breathing/effort natural",
        "loudnorm -14 LUFS; instruction voice over music", True,
        "1080x1920, full body in frame for form checks",
        [],
        ["full body/form visible, captions off the body",
         "rep counts honest",
         "no unsafe form presented as correct"]),
    "cooking": _p(
        "Cooking / food",
        "boxed captions for ingredients/quantities/steps; NEVER covering "
        "food, pan or hands; quantities exact from source", "boxed",
        "finished dish first 3s, then how it is made",
        "clean cuts between steps; dissolve on cooking time skips",
        "dissolve",
        "dish -> ingredients -> steps -> final serve; waiting trimmed, "
        "temperatures/times never cut",
        "true food colours; only fix dull footage, low — food must look "
        "like itself", "natural sizzle/chop first; added SFX rare, low",
        "loudnorm -14 LUFS; voice over kitchen noise", True,
        "1080x1920, dish centred, steam/texture visible",
        ["beat"],
        ["quantities/times exact and readable",
         "food never covered by text",
         "final dish shown clearly"]),
    "travel": _p(
        "Travel / places",
        "classic captions for narration/place names, lower safe area; "
        "landmark/view never covered at reveal", "classic",
        "best view/moment first 3s, place named honestly",
        "smooth glide/dissolve between locations; hard cut on transport "
        "jumps", "dissolve",
        "arrival -> highlights -> practical detail; long transit trimmed",
        "only if footage flat, low; sky/skin protected",
        "natural ambience first; added SFX almost never",
        "loudnorm -14 LUFS; narration over ambience, wind checked", True,
        "1080x1920 for Shorts, --preserve-size for cinematic landscape",
        ["beat"],
        ["place names correct",
         "hero view unobstructed at reveal",
         "no misleading location claims"]),
    "education": _p(
        "Education / lecture / explainer",
        "classic or boxed captions from real speech; NEVER covering "
        "board, slides, diagrams or worked examples", "classic",
        "the question/concept the lesson answers, first 3s",
        "clean cuts between concepts; dissolve only on topic change",
        "crossfade",
        "concept -> example -> recap; pauses for thinking kept where "
        "needed, filler trimmed",
        "true colours for board/slides; fix only flat footage",
        "none added; no pop per bullet point",
        "loudnorm -14 LUFS, teacher voice clearest", True,
        "--preserve-size if board/slides need width; else 1080x1920",
        ["beat", "lut", "sfx"],
        ["board/slide/diagram fully readable",
         "captions cover no teaching content",
         "example and recap complete"]),
    "business": _p(
        "Business / ad / promo",
        "boxed captions, offer/benefit words exact; price/terms never "
        "hidden or altered by captions", "boxed",
        "offer, problem or result in first 3s, truthful to product",
        "smooth glide between shots; reveal on hero/offer moment",
        "smooth",
        "problem -> solution -> proof -> CTA space; no claim without "
        "shown support", "bright clean only if dull, low; brand colours "
        "true", "on reveals only, low",
        "loudnorm -14 LUFS, voiceover clear, music under voice", True,
        "1080x1920, product/brand centred, CTA/end space kept",
        ["beat"],
        ["claims/prices match source exactly",
         "CTA readable with end space",
         "product/brand never covered"]),
    "testimonial": _p(
        "Testimonial / review by customer",
        "classic captions from real speech, lower safe area, never over "
        "face; words never edited to change meaning", "classic",
        "the result in customer's own words, first 3s",
        "jump cuts at sentence breaks only; no fancy transitions",
        "crossfade",
        "problem -> experience -> result in speaker's order; hesitations "
        "trimmed only if meaning untouched",
        "true skin/room colours; fix only flat footage, low",
        "none added — trust is the content",
        "loudnorm -14 LUFS, voice natural and clear", True,
        "1080x1920, speaker framed naturally",
        ["beat", "lut", "sfx"],
        ["meaning unchanged by cuts",
         "captions exact to speech",
         "no added hype effects"]),
    "real-estate": _p(
        "Real estate / property tour",
        "boxed captions for room/feature/price facts exact from source; "
        "never covering the space being shown", "boxed",
        "best room/view or price/location fact, first 3s",
        "smooth glide between rooms; dissolve on floor/area change",
        "smooth",
        "exterior -> living -> kitchen -> rooms -> view; walking dead "
        "time trimmed, room sizes not distorted by crop",
        "bright natural only if dull; walls/light honest, no fake "
        "brightening", "natural ambience; added SFX none",
        "loudnorm -14 LUFS, narration over room tone", True,
        "1080x1920 tour or --preserve-size wide rooms",
        ["beat"],
        ["price/area facts exact",
         "rooms not distorted or misrepresented",
         "captions off the feature shown"]),
    "wedding": _p(
        "Wedding / event film",
        "classic elegant captions only for vows/speeches from real audio; "
        "faces and ceremony moments never covered", "classic",
        "emotional peak moment or couple reveal, gentle, first 3s",
        "soft dissolve/crossfade; slow motion only if source supports it",
        "dissolve",
        "preparation -> ceremony -> celebration arc; vows/speeches "
        "complete, moments allowed to breathe",
        "soft warm only if footage mismatched, low; skin/dress true",
        "natural ambience/music bed low; no pop/whoosh",
        "loudnorm -14 LUFS; vows/speeches above music", True,
        "1080x1920 highlight or --preserve-size film",
        ["beat"],
        ["vows/speeches audible and complete",
         "faces never covered by text",
         "no flash/shake on emotional moments"]),
    "documentary": _p(
        "Documentary / factual film",
        "classic subtitle lines from real narration/interviews; archive "
        "footage labels/dates kept visible", "classic",
        "central question/tension stated honestly, no shouty hook pill",
        "dissolve at chapter/location change; hard cuts within evidence",
        "dissolve",
        "question -> evidence -> human story -> resolution; chronology "
        "and context protected",
        "match mismatched archive only, low; no mood recolour of facts",
        "NO added dramatic SFX; natural/archive sound honest",
        "loudnorm -14 LUFS; narration clear, ambience truthful", True,
        "--preserve-size preferred; 1080x1920 only for Shorts cut",
        ["beat", "sfx", "hook"],
        ["dates/labels/context intact",
         "no added drama effects on facts",
         "chronology not misleading"]),
    "kids": _p(
        "Kids / family",
        "boxed large friendly captions for spoken words/song lines, "
        "simple words, never covering characters/faces", "boxed",
        "bright friendly opening moment; no scary/surprise hook",
        "gentle crossfade; no flash cuts",
        "crossfade",
        "simple clear segments, repetition kept where educational, no "
        "sudden loud/scary beats",
        "bright true colours; only fix dull footage, low",
        "NO scary/startling SFX; gentle sounds only, low",
        "loudnorm -14 LUFS with peaks checked — no sudden loud jumps",
        True, "1080x1920, characters fully visible",
        ["beat", "sfx"],
        ["no flash/shake/startling sound",
         "volume peaks gentle",
         "captions large, simple, off faces"]),
    "dance": _p(
        "Dance / performance",
        "minimal captions only for song title/lyric line if needed; "
        "dancer's full body never covered", "minimal",
        "signature move/formation in first 3s",
        "cuts on musical phrases; beat-aware only where choreography "
        "already hits", "crossfade",
        "full phrases kept, feet/floor work visible, ending pose held",
        "stage colours true; only fix flat footage, low",
        "none added over music",
        "song mix preserved; loudnorm only if clearly quiet", False,
        "1080x1920 with full body in frame or --preserve-size stage wide",
        ["sfx"],
        ["full body/feet visible",
         "cuts land on phrase, not mid-move",
         "music sync untouched"]),
    "fashion": _p(
        "Fashion / beauty",
        "boxed captions for product/shade/step names exact; never "
        "covering face, makeup application or outfit detail", "boxed",
        "final look first 3s, then process/products",
        "smooth glide between looks/steps; reveal on final look",
        "smooth",
        "before -> steps/products -> final look; application steps "
        "complete", "true skin/shade colours critical; fix only flat "
        "footage, very low", "on reveals only, low",
        "loudnorm -14 LUFS, voice over music bed", True,
        "1080x1920, face/outfit centred and unobstructed",
        ["beat"],
        ["shades/colours look true",
         "face/application never covered",
         "final look shown clearly"]),
    "automotive": _p(
        "Automotive / car video",
        "boxed captions for specs/features exact; never covering car, "
        "badge, plate area or detail being shown", "boxed",
        "hero angle, engine start or key spec, first 3s",
        "smooth glide around car; hard cut on drive/action change",
        "smooth",
        "exterior -> interior -> drive -> verdict; spec claims shown or "
        "sourced", "true paint colour; only fix dull footage, low",
        "engine/exhaust natural sound first; added SFX rare",
        "loudnorm -14 LUFS; engine sound kept, voice clear", True,
        "1080x1920 hero framing or --preserve-size driving wide",
        ["beat"],
        ["paint colour true",
         "specs exact, car detail unobstructed",
         "engine audio natural, not clipped"]),
    "finance": _p(
        "Finance / money explainer",
        "boxed captions for numbers/terms exact from source; charts/"
        "figures never covered; no invented returns", "boxed",
        "the money question/result with honest context, first 3s",
        "clean cuts between points; no hype transitions",
        "crossfade",
        "claim -> evidence/numbers -> risk/caveat -> takeaway; caveats "
        "never trimmed away",
        "true colours for charts/screens; no mood grade",
        "none added — no cash-register hype SFX",
        "loudnorm -14 LUFS, voice clear", True,
        "1080x1920 or --preserve-size for charts",
        ["beat", "lut", "sfx"],
        ["every number exact to source",
         "risk/caveat present",
         "charts fully readable"]),
    "motivational": _p(
        "Motivational / inspirational",
        "bold captions word-timed to the strongest lines, lower safe "
        "area, never over face at emotional peak", "bold",
        "strongest line first 3s, from the actual speech",
        "slow crossfade between scenes; cuts on sentence emphasis",
        "dissolve",
        "struggle -> turning point -> resolve; pauses before key lines "
        "protected", "warm mood only if footage flat, low, skin first",
        "rare, low, under voice; music bed carries emotion",
        "loudnorm -14 LUFS; voice above music bed", True,
        "1080x1920, speaker/subject dominant",
        ["beat"],
        ["key lines captioned exactly",
         "emotional pause intact",
         "music never drowns voice"]),
    "short-film": _p(
        "Short film / scripted drama",
        "classic subtitle lines only where dialogue needs them; "
        "cinematic frame never covered by hook pill", "classic",
        "opening image/tension speaks; no shouty title overlay",
        "dissolve/crossfade at scene changes, mood-matched",
        "dissolve",
        "scene emotion pacing; dialogue beats and silence protected",
        "consistent scene grade only if shots mismatch, low",
        "scene-matched ambience only, low under dialogue",
        "loudnorm -14 LUFS; dialogue clear, score under it", True,
        "--preserve-size cinematic; 1080x1920 only for Shorts version",
        ["beat", "hook"],
        ["frame composition unobstructed",
         "dialogue sync and silence beats intact",
         "grade consistent across scene"]),
    "asmr": _p(
        "ASMR / relaxing sounds",
        "NO captions by default — text distracts from sound; title in "
        "description only", None,
        "NO hook pill; opening sound itself is the hook",
        "slow dissolve only; no sudden cuts",
        "dissolve",
        "long calm segments, natural rhythm, no sudden changes",
        "soft natural; only fix broken exposure, very low",
        "NO added SFX — the recorded sound IS the content",
        "NO loudnorm crushing: preserve quiet dynamics/peaks exactly; "
        "only fix clipping if present", False,
        "1080x1920 or --preserve-size; calm framing",
        ["captions", "beat", "hook", "sfx", "loudnorm"],
        ["quiet dynamics preserved, not normalised loud",
         "no sudden cut/flash/sound",
         "no text over the scene"]),
    "livestream-clip": _p(
        "Livestream clip (any platform)",
        "bold captions ONLY from real streamer speech; chat/alerts/HUD "
        "never covered or duplicated", "bold",
        "line from the actual live moment, first 3s, top safe area",
        "hard cuts; crossfade only for intro join",
        "crossfade",
        "context minimal but sufficient, peak moment full, reaction "
        "kept; dead chat-reading trimmed",
        "NO recolour — stream colours/HUD true",
        "only on real emphasis, low; alert sounds natural",
        "loudnorm -14 LUFS; streamer voice above game/alerts", True,
        "1080x1920, facecam small corner, main content dominant",
        ["lut", "beat"],
        ["chat/alerts/HUD readable, not covered",
         "moment context makes sense alone",
         "voice audible over stream audio"]),
    "compilation": _p(
        "Compilation / highlights montage",
        "bold captions per segment only where speech matters; segment "
        "source/context not hidden", "bold",
        "strongest highlight first 3s, then escalate",
        "hard cuts between highlights; crossfade only on theme change",
        "crossfade",
        "best first or escalating order, each highlight complete, no "
        "filler segments", "match mismatched segments only, low",
        "transition SFX only where cut earns it, low; no pop per clip",
        "loudnorm -14 LUFS across segments; levels matched", True,
        "1080x1920 consistent framing across segments",
        [],
        ["each highlight complete, no filler",
         "levels matched across segments",
         "order escalates or best-first"]),
    "before-after": _p(
        "Before / after transformation",
        "boxed captions labelling BEFORE/AFTER and timeframe exact; "
        "subject never covered at reveal", "boxed",
        "after result teased or before state with promise, first 3s — "
        "honest, same subject/angle",
        "matched cut/dissolve between before and after at same framing",
        "dissolve",
        "before -> process (short) -> after held; same angle/lighting "
        "comparison protected",
        "matched grade both sides — never grade after better than before",
        "one reveal emphasis max, low",
        "loudnorm -14 LUFS, narration clear", True,
        "1080x1920, subject same position both sides",
        ["beat"],
        ["same angle/framing comparison",
         "grade/lighting honest both sides",
         "timeframe label exact"]),
})
# Keep general last in --list-types (restraint fallback, not a niche).
PROFILES["general"] = PROFILES.pop("general")


TYPE_ALIASES = {"music": "lyrical", "game": "gaming", "ad": "product",
                "drama": "story", "promo": "business",
                "unboxing": "tech-review", "howto": "tutorial",
                "interview": "podcast", "meme": "comedy",
                "workout": "fitness", "food": "cooking",
                "lecture": "education", "property": "real-estate",
                "event": "wedding", "beauty": "fashion", "car": "automotive",
                "money": "finance", "motivation": "motivational",
                "film": "short-film", "stream": "livestream-clip",
                "highlights": "compilation", "transformation": "before-after",
                "review": "tech-review", "demo": "screen-demo"}



def detect_type(a):
    """Infer video type from inputs. Returns (type, confidence, evidence).
    Explicit --type always wins (handled by caller)."""
    ev = []
    if a.timeline and a.vocals and a.instrumental:
        return "lyrical", "high", ["timeline + vocals/instrumental stems "
                                   "= music/lyrical render"]
    names = " ".join(str(x or "") for x in
                     (a.input, a.vocals, a.instrumental, a.timeline)).lower()
    if a.vocals and a.instrumental:
        return "lyrical", "high", ["vocals + instrumental stems given"]
    if "gta6-clips" in names or "gta" in names:
        return "gta", "high", [f"path/filename hint: {a.input}"]
    for hint, typ in (("asmr", "asmr"), ("wedding", "wedding"),
                      ("real-estate", "real-estate"), ("realestate", "real-estate"),
                      ("property-tour", "real-estate"),
                      ("before-after", "before-after"), ("transformation", "before-after"),
                      ("livestream", "livestream-clip"), ("stream-clip", "livestream-clip"),
                      ("short-film", "short-film"), ("shortfilm", "short-film"),
                      ("documentary", "documentary"), ("compilation", "compilation"),
                      ("highlights", "compilation"), ("testimonial", "testimonial"),
                      ("screen-demo", "screen-demo"), ("software-demo", "screen-demo"),
                      ("app-demo", "screen-demo"), ("tutorial", "tutorial"),
                      ("how-to", "tutorial"), ("howto", "tutorial"),
                      ("unbox", "tech-review"), ("tech-review", "tech-review"),
                      ("podcast", "podcast"), ("interview", "podcast"),
                      ("cooking", "cooking"), ("recipe", "cooking"),
                      ("fitness", "fitness"), ("workout", "fitness"),
                      ("gym", "fitness"), ("travel", "travel"),
                      ("vlog", "vlog"), ("news", "news"),
                      ("comedy", "comedy"), ("meme", "comedy"),
                      ("reaction", "reaction"), ("sports", "sports"),
                      ("cricket", "sports"), ("football", "sports"),
                      ("match", "sports"), ("education", "education"),
                      ("lecture", "education"), ("lesson", "education"),
                      ("business", "business"), ("promo", "business"),
                      ("kids", "kids"), ("dance", "dance"),
                      ("fashion", "fashion"), ("makeup", "fashion"),
                      ("beauty", "fashion"), ("automotive", "automotive"),
                      ("car-review", "automotive"), ("finance", "finance"),
                      ("motivational", "motivational"), ("motivation", "motivational"),
                      ("product", "product"), ("story", "story"),
                      ("drama", "story"), ("gaming", "gaming"),
                      ("gameplay", "gaming"),
                      ("lyrical", "lyrical"), ("song", "lyrical")):
        if hint in names:
            return typ, "medium", [f"filename hint '{hint}'"]
    if a.words:
        return "talking", "medium", ["--words speech transcript given "
                                     "(talking-head recipe; use --type "
                                     "to override for product/story/gta)"]
    return "general", "low", ["no type evidence in inputs"]


def probe(path):
    if not path or not os.path.exists(path):
        return None
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate"
             ":format=duration,size", "-of", "json", path],
            stderr=subprocess.STDOUT)
    except Exception:
        return None
    d = json.loads(out)
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video"), {})
    rate = str(v.get("r_frame_rate") or "0")
    try:
        num, _, den = rate.partition("/")
        fps = float(num) / float(den) if den and float(den) else float(num)
    except ValueError:
        fps = 0.0
    return {"path": os.path.abspath(path),
            "duration_s": round(float(d.get("format", {}).get("duration", 0)), 3),
            "size_bytes": int(d.get("format", {}).get("size", 0)),
            "width": v.get("width"), "height": v.get("height"),
            "fps": round(fps, 2), "video_codec": v.get("codec_name"),
            "has_audio": any(s["codec_type"] == "audio" for s in d.get("streams", []))}


# Steps that are safe finishing defaults (no taste decision needed).
# Every OTHER used step is an opt-in taste decision and must carry an
# agent-supplied --reason justification, or the report flags it.
SAFE_DEFAULT_STEPS = {"scene-cuts", "normalize", "loudnorm", "output",
                      "qa-frames", "engine-render"}


class Pipeline:
    def __init__(self, a):
        self.a = a
        self.steps = []
        self.failed = 0
        self.reasons = {}
        for r in (getattr(a, "reason", None) or []):
            step, sep, why = r.partition("=")
            if sep and step.strip() and why.strip():
                self.reasons[step.strip()] = why.strip()

    def record(self, step, tool, status, detail=""):
        reason = self.reasons.get(step, "")
        if status in ("used", "planned") and step not in SAFE_DEFAULT_STEPS \
                and not reason:
            reason = ("NO JUSTIFICATION GIVEN — agent must re-run with "
                      f"--reason \"{step}=<timestamp + why this moment "
                      "earns it>\" (see PRO-EDITING-AGENT.md)")
        self.steps.append({"step": step, "tool": tool, "status": status,
                           "detail": detail, "reason": reason})
        print(f"[{status:7s}] {step:16s} {tool:28s} {detail}", flush=True)
        if status == "failed":
            self.failed += 1

    def skip(self, step, tool, reason):
        self.record(step, tool, "skipped", reason)

    def run_cmd(self, step, tool, cmd, detail=""):
        """Run a step command; return True on success. Failure is recorded,
        never swallowed, and the caller keeps the last good file."""
        if self.a.dry_run:
            self.record(step, tool, "planned", detail or " ".join(cmd[:4]) + " ...")
            return True
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            self.record(step, tool, "failed",
                        f"exit {r.returncode}: " + " | ".join(tail)[:300])
            return False
        self.record(step, tool, "used",
                    f"{detail} ({time.time()-t0:.1f}s)".strip())
        return True


def ffmpeg_step(pipe, step, tool, src, dst, vf=None, af=None, detail=""):
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", src]
    if vf:
        cmd += ["-vf", vf]
    if af:
        cmd += ["-af", af]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", dst]
    return pipe.run_cmd(step, tool, cmd, detail)


def resolve_sfx_cues(cues):
    """Return [(t, gain_db, file)] resolving file/openverse_query/earshot."""
    sys.path.insert(0, HERE)
    resolved = []
    for cue in cues:
        if cue.get("file"):
            f = os.path.expanduser(cue["file"])
            if not os.path.exists(f):
                raise FileNotFoundError(f"sfx file not found: {f}")
        elif cue.get("openverse_query"):
            from openverse_sfx import get_sfx
            f = get_sfx(cue["openverse_query"], cue.get("index", 0))
        elif cue.get("earshot"):
            name = cue["earshot"].replace("/", "-")
            f = os.path.expanduser(
                os.path.join(os.environ.get("BANTU_SFX_LIBRARY") or
                             os.path.join(os.path.dirname(HERE), "sfx-library"),
                             f"earshot-{name}.wav"))
            if not os.path.exists(f):
                exe = os.path.expanduser(
                    os.environ.get("EARSHOT_BIN") or os.path.join(
                        os.path.dirname(HERE), "earshot-venv", "bin", "earshot"))
                if not os.path.exists(exe):
                    raise FileNotFoundError(f"earshot venv missing: {exe}")
                os.makedirs(os.path.dirname(f), exist_ok=True)
                subprocess.run([exe, "sfx", "render", cue["earshot"], "-o", f,
                                "--dur", str(cue.get("dur", 0.8))], check=True)
        else:
            raise ValueError(f"sfx cue needs file/openverse_query/earshot: {cue}")
        resolved.append((float(cue.get("t", 0)), float(cue.get("gain_db", -14)), f))
    return resolved


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Bantu Editor professional editing pass. "
                    "See PRO-EDITING-AGENT.md — mandatory for every video.")
    ap.add_argument("input", nargs="?", help="input video (not needed with --timeline)")
    ap.add_argument("--out", help="output mp4 (input is never modified)")
    ap.add_argument("--type", default=None,
                    choices=sorted(PROFILES) + sorted(TYPE_ALIASES),
                    help="video type profile (caption recipe, hook, grade, "
                         "SFX, audio, forbidden tools all come from it). "
                         "music=lyrical locked profile; 37 profiles total, " 
                         "see --list-types. "
                         "Omit to auto-detect from inputs (report shows "
                         "detected type + evidence + confidence; low "
                         "confidence asks you to specify)")
    ap.add_argument("--generic-music", action="store_true",
                    help="music video WITHOUT the locked lyrical style "
                         "(lyric karaoke, beat-aware cuts)")
    ap.add_argument("--force", default="",
                    help="comma list of profile-forbidden steps to allow "
                         "anyway (needs --reason per step), e.g. --force lut")
    ap.add_argument("--list-types", action="store_true",
                    help="print type profiles (recipe + forbidden) and exit")
    ap.add_argument("--dry-run", "--plan", action="store_true",
                    help="plan + report only, no render")
    ap.add_argument("--report", help="report base path (default: <out>.pro-report)")
    # lyrical engine render
    ap.add_argument("--timeline", help="lyrical: timeline JSON, render via engine.py first")
    ap.add_argument("--vocals"); ap.add_argument("--instrumental")
    ap.add_argument("--template", help="engine template id override (lyrical)")
    # captions / hook
    ap.add_argument("--words", help="words.json [{word,start,end}] for captions")
    ap.add_argument("--caption-style",
                    help="captions.py style (default: general=karaoke, gaming=bold); "
                         "captions run ONLY with --words or --transcribe")
    ap.add_argument("--transcribe", action="store_true",
                    help="opt-in: transcribe audio for captions (faster-whisper, "
                         "venv); agent must verify words on QA frames")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--force-captions", action="store_true",
                    help="lyrical only: apply captions.py anyway (breaks locked style)")
    ap.add_argument("--hook",
                    help="opt-in: opening hook text, first ~3s, derived from the "
                         "actual moment (never generic); pair with --reason")
    ap.add_argument("--reason", action="append", default=[],
                    metavar="STEP=JUSTIFICATION",
                    help="repeatable: why a taste step earns its place, e.g. "
                         "--reason \"hook=0-3s: bike theft starts on screen\". "
                         "Recorded per USED tool in the report; opt-in steps "
                         "without one are flagged NO JUSTIFICATION GIVEN")
    # look / effects — all opt-in, no automatic grade/effect (2026-12-27)
    ap.add_argument("--lut",
                    help="opt-in: effects.py LUT preset; OFF by default for every "
                         "type (only flat/mismatched footage earns a grade)")
    ap.add_argument("--lut-intensity", type=float, default=None,
                    help="LUT intensity (default 0.35 when --lut given; "
                         "protect skin/game colours, stay low)")
    ap.add_argument("--no-lut", action="store_true")
    ap.add_argument("--beat", action="store_true",
                    help="opt-in: beat flash/shake (effects.py); OFF by default "
                         "for every type, music-driven moments only")
    ap.add_argument("--no-beat", action="store_true")
    ap.add_argument("--freeze-at", type=float, help="freeze-zoom at this second")
    ap.add_argument("--stabilize", action="store_true")
    ap.add_argument("--speed-points", help='speed-ramp points, e.g. "0:1,0.5:0.3,1:1.5"')
    ap.add_argument("--reframe", action="store_true",
                    help="motion-tracking 9:16 crop instead of pad-normalize")
    # transitions / sfx / audio
    ap.add_argument("--intro-clip", help="clip joined before input via transitions.py")
    ap.add_argument("--transition", default=None,
                    help="transitions.py preset for --intro-clip joins only "
                         "(default from type profile; flash/zoom only on a "
                         "real impact cut, never spam)")
    ap.add_argument("--sfx-cues", help='JSON file: [{"t":1.0,"openverse_query":"whoosh"}]')
    ap.add_argument("--loudnorm", action="store_true", help="force loudnorm -14 LUFS")
    ap.add_argument("--no-loudnorm", action="store_true")
    ap.add_argument("--silence-cut", action="store_true",
                    help="toolbox.py auto-editor silence cut (WARNING: word timings shift)")
    ap.add_argument("--no-cuts", action="store_true", help="skip scene-cut analysis")
    ap.add_argument("--size", default=None,
                    help="target WxH (default 1080x1920; lyrical keeps engine "
                         "720x1280 unless --size given — no pointless upscale)")
    ap.add_argument("--preserve-size", action="store_true", help="keep input resolution")
    ap.add_argument("--skip", default="",
                    help="comma list of steps to skip: cuts,silence,transition,normalize,"
                         "lut,beat,freeze,stabilize,speed,hook,captions,sfx,loudnorm,frames")
    a = ap.parse_args(argv)
    if a.list_types:
        for name, p in PROFILES.items():
            print(f"\n== {name}: {p['label']}")
            for k in ("captions", "hook", "transitions", "pacing", "grade",
                      "sfx", "audio", "aspect"):
                print(f"   {k}: {p[k]}")
            print(f"   forbidden: {', '.join(p['forbidden']) or 'none'}")
        return 0
    skip = {s.strip() for s in a.skip.split(",") if s.strip()}
    force = {s.strip() for s in a.force.split(",") if s.strip()}
    if a.force_captions:
        force.add("captions")
    # --- type: explicit wins, else detect with evidence ---------------
    if a.type:
        typ = TYPE_ALIASES.get(a.type, a.type)
        detection = {"type": typ, "confidence": "explicit",
                     "evidence": [f"--type {a.type} given by agent"]}
    else:
        typ, conf, ev = detect_type(a)
        detection = {"type": typ, "confidence": conf, "evidence": ev}
        if conf == "low" and not a.dry_run:
            ap.error("could not detect video type from inputs "
                     f"({'; '.join(ev)}). Specify --type "
                     f"{'|'.join(sorted(PROFILES))} so the "
                     "right caption/edit recipe is used — the tool will "
                     "not guess silently. (--dry-run shows the general "
                     "restraint plan as an assumption.)")
    if a.generic_music and typ == "lyrical":
        typ = "music-generic"
        detection["evidence"].append("--generic-music: not locked lyrical")
        detection["type"] = typ
    profile = PROFILES[typ]
    a.transition = a.transition or profile["transition_preset"]

    def forbidden(step):
        return step in profile["forbidden"] and step not in force

    if not a.out:
        ap.error("--out is required (except with --list-types)")
    if a.timeline and not (a.vocals and a.instrumental):
        ap.error("--timeline needs --vocals and --instrumental")
    if not a.input and not a.timeline:
        ap.error("give an input video, or --timeline/--vocals/--instrumental (lyrical)")
    if a.input and not os.path.exists(a.input):
        ap.error(f"input not found: {a.input}")
    if a.input and os.path.abspath(a.input) == os.path.abspath(a.out):
        ap.error("--out must differ from input (input is never modified)")
    if a.words and not os.path.exists(a.words):
        ap.error(f"--words file not found: {a.words}")
    if a.sfx_cues and not os.path.exists(a.sfx_cues):
        ap.error(f"--sfx-cues file not found: {a.sfx_cues}")
    size_given = a.size is not None
    try:
        tw, th = (int(x) for x in (a.size or "1080x1920").lower().split("x"))
        assert tw > 0 and th > 0
    except (ValueError, AssertionError):
        ap.error(f"--size must look like 1080x1920, got {a.size!r}")
    if typ == "lyrical" and not size_given:
        a.preserve_size = True  # locked engine render size, avoid upscale re-encode

    out_dir = os.path.dirname(os.path.abspath(a.out))
    os.makedirs(out_dir, exist_ok=True)
    report_base = a.report or (a.out + ".pro-report")
    pipe = Pipeline(a)
    in_probe = probe(a.input) if a.input else None
    print(f"pro_edit type={typ} ({detection['confidence']}: "
          f"{'; '.join(detection['evidence'])}) dry_run={a.dry_run} "
          f"input={a.input} out={a.out}")

    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".pro-edit-") as td:
        cur = a.input
        n = [0]

        def nxt(ext=".mp4"):
            n[0] += 1
            return os.path.join(td, f"step{n[0]:02d}{ext}")

        # 0. lyrical engine render -------------------------------------
        if a.timeline:
            dst = nxt()
            cmd = [PY, os.path.join(HERE, "engine.py"), a.timeline,
                   a.vocals, a.instrumental, dst]
            if a.template:
                cmd += ["--template", a.template]
            if pipe.run_cmd("engine-render", "engine.py", cmd,
                            "timeline -> locked emotions render"):
                cur = dst
                in_probe = in_probe or probe(cur) or {"duration_s": 0, "has_audio": True}
        else:
            pipe.skip("engine-render", "engine.py",
                      "no --timeline given; pro pass on existing video"
                      if typ == "lyrical" else
                      "engine.py is the lyrical timeline renderer, not used for "
                      f"{typ} input video")
        dur = (in_probe or {}).get("duration_s") or 0
        has_audio = bool((in_probe or {}).get("has_audio", True))

        # 1. scene-cut analysis (toolbox.py / PySceneDetect) -----------
        if "cuts" in skip or a.no_cuts:
            pipe.skip("scene-cuts", "toolbox.py cuts", "disabled by flag")
        elif typ == "lyrical":
            pipe.skip("scene-cuts", "toolbox.py cuts",
                      "lyrical scenes are known from the timeline")
        elif a.dry_run:
            pipe.record("scene-cuts", "toolbox.py cuts", "planned",
                        "PySceneDetect pacing analysis")
        else:
            r = subprocess.run([PY, os.path.join(HERE, "toolbox.py"), "cuts", cur],
                               capture_output=True, text=True)
            if r.returncode == 0:
                scenes = [ln for ln in r.stdout.splitlines() if "Scene" in ln]
                pipe.record("scene-cuts", "toolbox.py cuts", "used",
                            f"analysis only, {len(scenes)} scene rows reported")
            else:
                pipe.record("scene-cuts", "toolbox.py cuts", "failed",
                            (r.stderr or r.stdout).strip().splitlines()[-1][:200]
                            if (r.stderr or r.stdout).strip() else "no output")

        # 2. silence cut (toolbox.py / auto-editor) ---------------------
        if a.silence_cut and "silence" not in skip:
            dst = nxt()
            if pipe.run_cmd("silence-cut", "toolbox.py silence",
                            [PY, os.path.join(HERE, "toolbox.py"), "silence", cur, dst],
                            "auto-editor; NOTE word timings after this may shift"):
                cur = dst
        else:
            pipe.skip("silence-cut", "toolbox.py silence",
                      "off by default: cutting silence shifts caption/word sync; "
                      "enable with --silence-cut for talking videos")

        # 3. intro transition (transitions.py) --------------------------
        if a.intro_clip and "transition" not in skip:
            if not os.path.exists(a.intro_clip):
                pipe.record("transition", "transitions.py", "failed",
                            f"intro clip not found: {a.intro_clip}")
            else:
                dst = nxt()
                if pipe.run_cmd("transition", "transitions.py",
                                [PY, os.path.join(HERE, "transitions.py"),
                                 "--preset", a.transition, "--a", a.intro_clip,
                                 "--b", cur, "--out", dst],
                                f"preset={a.transition} intro join"):
                    cur = dst
        else:
            pipe.skip("transition", "transitions.py",
                      "single clip, no --intro-clip; scene transitions inside a "
                      "lyrical video are engine.py's job")

        # 4. normalize size/fps or reframe ------------------------------
        if "normalize" in skip:
            pipe.skip("normalize", "ffmpeg scale/pad", "disabled by --skip")
        elif a.reframe:
            dst = nxt()
            if pipe.run_cmd("normalize", "effects.py reframe",
                            [PY, os.path.join(HERE, "effects.py"), "reframe",
                             cur, dst, "--width", str(tw)],
                            f"motion 9:16 crop to {tw}x{th}"):
                cur = dst
        elif a.preserve_size:
            if in_probe and in_probe.get("width"):
                tw, th = in_probe["width"], in_probe["height"]  # captions PlayRes
            pipe.skip("normalize", "ffmpeg scale/pad",
                      "keeping input resolution"
                      + (" (lyrical locked engine size; --size 1080x1920 to upscale)"
                         if typ == "lyrical" and not size_given else " (--preserve-size)"))
        elif in_probe and in_probe.get("width") == tw and in_probe.get("height") == th \
                and abs((in_probe.get("fps") or 30) - 30) < 0.6 and not a.timeline:
            pipe.skip("normalize", "ffmpeg scale/pad",
                      f"already {tw}x{th} @30fps")
        else:
            dst = nxt()
            vf = (f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
                  f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:black,fps=30,format=yuv420p")
            if ffmpeg_step(pipe, "normalize", "ffmpeg scale/pad", cur, dst, vf=vf,
                           detail=f"fit+pad to {tw}x{th} @30fps, safe margins kept"):
                cur = dst

        # 5. LUT grade (effects.py) — opt-in only, never automatic ------
        lut = a.lut
        intensity = a.lut_intensity if a.lut_intensity is not None else 0.35
        if "lut" in skip or a.no_lut:
            pipe.skip("lut", "effects.py lut", "disabled by flag")
        elif forbidden("lut"):
            pipe.skip("lut", "effects.py lut",
                      f"FORBIDDEN by {typ} profile ({profile['grade']}); "
                      "--force lut + --reason to override")
        elif not lut:
            pipe.skip("lut", "effects.py lut",
                      "no grade by default (restraint rule 2026-12-27): only "
                      "flat/mismatched footage earns --lut, at low intensity, "
                      "protecting skin/game colours"
                      + ("; lyrical locked look" if typ == "lyrical" else ""))
        else:
            dst = nxt()
            if pipe.run_cmd("lut", "effects.py lut",
                            [PY, os.path.join(HERE, "effects.py"), "lut", cur, dst,
                             "--preset", lut, "--intensity", str(intensity)],
                            f"preset={lut} intensity={intensity}"):
                cur = dst

        # 6. stabilize / freeze-zoom / speed-ramp (effects.py, opt-in) --
        if a.stabilize and "stabilize" not in skip:
            dst = nxt()
            if pipe.run_cmd("stabilize", "effects.py stabilize",
                            [PY, os.path.join(HERE, "effects.py"), "stabilize", cur, dst],
                            "vid.stab two-pass"):
                cur = dst
        else:
            pipe.skip("stabilize", "effects.py stabilize",
                      "only for shaky footage (--stabilize)")
        if a.freeze_at is not None and "freeze" not in skip:
            dst = nxt()
            if pipe.run_cmd("freeze-zoom", "effects.py freeze-zoom",
                            [PY, os.path.join(HERE, "effects.py"), "freeze-zoom",
                             cur, dst, "--at", str(a.freeze_at)],
                            f"freeze+zoom at {a.freeze_at}s"):
                cur = dst
        else:
            pipe.skip("freeze-zoom", "effects.py freeze-zoom",
                      "only on a chosen hero moment (--freeze-at SECONDS)")
        if a.speed_points and "speed" not in skip:
            dst = nxt()
            if pipe.run_cmd("speed-ramp", "effects.py speed-ramp",
                            [PY, os.path.join(HERE, "effects.py"), "speed-ramp",
                             cur, dst, "--points", a.speed_points],
                            f"points={a.speed_points}"):
                cur = dst
        else:
            pipe.skip("speed-ramp", "effects.py speed-ramp",
                      "only with a planned speed curve (--speed-points)")

        # 7. beat flash/shake (effects.py) — opt-in only ----------------
        if "beat" in skip or a.no_beat:
            pipe.skip("beat", "effects.py beat", "disabled by flag")
        elif forbidden("beat"):
            pipe.skip("beat", "effects.py beat",
                      f"FORBIDDEN by {typ} profile: flash/shake would "
                      "fight this type's look; --force beat + --reason "
                      "to override")
        elif not a.beat:
            pipe.skip("beat", "effects.py beat",
                      "off by default for every type (restraint rule "
                      "2026-12-27): flash/shake only on a genuinely "
                      "music-driven moment, never as decoration; "
                      "--beat + --reason to enable")
        elif not has_audio:
            pipe.skip("beat", "effects.py beat", "no audio track to detect beats from")
        else:
            dst = nxt()
            if pipe.run_cmd("beat", "effects.py beat",
                            [PY, os.path.join(HERE, "effects.py"), "beat", cur, dst,
                             "--flash", "0.25", "--shake", "4"],
                            "mild flash/shake on beats"):
                cur = dst

        # 8. hook title (effects.py keyframe) ---------------------------
        if "hook" in skip:
            pipe.skip("hook", "effects.py keyframe", "disabled by --skip")
        elif forbidden("hook"):
            pipe.skip("hook", "effects.py keyframe",
                      f"FORBIDDEN by {typ} profile ({profile['hook']}); "
                      "--force hook + --reason to override")
        elif not a.hook:
            pipe.skip("hook", "effects.py keyframe",
                      "no hook by default: only when the opening moment earns "
                      "one and the line comes from THIS video's content "
                      "(never generic 'wait for...'); --hook + --reason")
        else:
            dst = nxt()
            # scale ~1.85 => pill ~83% of frame width: readable at a
            # glance (0.85 rendered a tiny unreadable pill — caught on
            # before/after frames of the real GTA sample, 2026-12-27)
            keys = json.dumps([
                {"t": 0, "x": .5, "y": .12, "scale": 1.7, "opacity": 0, "rotate": 0},
                {"t": .3, "x": .5, "y": .12, "scale": 1.85, "opacity": 1, "rotate": 0},
                {"t": 2.6, "x": .5, "y": .12, "scale": 1.85, "opacity": 1, "rotate": 0},
                {"t": 3.0, "x": .5, "y": .12, "scale": 1.7, "opacity": 0, "rotate": 0}])
            if pipe.run_cmd("hook", "effects.py keyframe",
                            [PY, os.path.join(HERE, "effects.py"), "keyframe", cur, dst,
                             "--text", a.hook, "--keys", keys],
                            f"hook title first 3s: {a.hook!r}"):
                cur = dst

        # 9. captions (captions.py) — style/placement from profile -----
        style = a.caption_style or profile["caption_style"] or "karaoke"
        if "captions" in skip or a.no_captions:
            pipe.skip("captions", "captions.py", "disabled by flag")
        elif forbidden("captions"):
            pipe.skip("captions", "captions.py",
                      f"FORBIDDEN by {typ} profile: {profile['captions']} "
                      "— --force captions + --reason only on explicit "
                      "instruction")
        elif a.words:
            dst = nxt()
            if pipe.run_cmd("captions", "captions.py",
                            [PY, os.path.join(HERE, "captions.py"), "--words", a.words,
                             "--style", style, "--width", str(tw), "--height", str(th),
                             "--ass", os.path.join(td, "captions.ass"),
                             "--render", cur, "--out", dst],
                            f"style={style} from words.json; profile: "
                            f"{profile['captions']}"):
                cur = dst
        elif a.transcribe and has_audio:
            dst = nxt()
            if pipe.run_cmd("captions", "captions.py --transcribe",
                            [PY, os.path.join(HERE, "captions.py"),
                             "--transcribe", cur, "--style", style,
                             "--width", str(tw), "--height", str(th),
                             "--ass", os.path.join(td, "captions.ass"),
                             "--render", cur, "--out", dst],
                            f"style={style} auto-transcribed (check Roman Urdu words!)"):
                cur = dst
        else:
            pipe.skip("captions", "captions.py",
                      "no captions by default: only with a real --words "
                      "transcript or explicit --transcribe (verified on QA "
                      "frames); never guessed, never over face/subject")

        # 10. SFX cues (openverse_sfx.py / earshot / files) --------------
        if "sfx" in skip:
            pipe.skip("sfx", "openverse_sfx.py/earshot", "disabled by --skip")
        elif forbidden("sfx"):
            pipe.skip("sfx", "openverse_sfx.py/earshot",
                      f"FORBIDDEN by {typ} profile ({profile['sfx']}); "
                      "--force sfx + --reason to override")
        elif not a.sfx_cues:
            pipe.skip("sfx", "openverse_sfx.py/earshot",
                      "no SFX by default: cues only on a real transition/"
                      "emphasis moment in the edit plan, low (<= -14dB), "
                      "never random pop/whoosh")
        elif not has_audio:
            pipe.skip("sfx", "openverse_sfx.py/earshot", "no audio track to mix into")
        else:
            try:
                cues = resolve_sfx_cues(json.load(open(a.sfx_cues)))
            except Exception as e:
                pipe.record("sfx", "openverse_sfx.py/earshot", "failed", str(e)[:300])
                cues = None
            if cues:
                dst = nxt()
                inputs = ["-i", cur]
                for _, _, f in cues:
                    inputs += ["-i", f]
                fc = "[0:a]aresample=48000[base]"
                labels = "[base]"
                for i, (t, g, _) in enumerate(cues):
                    ms = int(round(t * 1000))
                    fc += f";[{i+1}:a]aresample=48000,volume={g}dB,adelay={ms}|{ms}[s{i}]"
                    labels += f"[s{i}]"
                fc += f";{labels}amix=inputs={1+len(cues)}:duration=first:normalize=0[a]"
                cmd = (["ffmpeg", "-y", "-v", "error"] + inputs +
                       ["-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", dst])
                if pipe.run_cmd("sfx", "openverse_sfx.py/earshot", cmd,
                                f"{len(cues)} cue(s) mixed low under voice"):
                    cur = dst

        # 11. loudnorm ----------------------------------------------------
        loud_default = profile["loudnorm_default"]
        if "loudnorm" in skip or a.no_loudnorm:
            pipe.skip("loudnorm", "ffmpeg loudnorm", "disabled by flag")
        elif forbidden("loudnorm"):
            pipe.skip("loudnorm", "ffmpeg loudnorm",
                      f"FORBIDDEN by {typ} profile ({profile['audio']}); "
                      "--force loudnorm + --reason to override")
        elif not has_audio:
            pipe.skip("loudnorm", "ffmpeg loudnorm", "no audio track")
        elif not (a.loudnorm or loud_default):
            pipe.skip("loudnorm", "ffmpeg loudnorm",
                      f"{typ} profile audio: {profile['audio']} "
                      "(--loudnorm only if clearly quiet, ratio preserved)")
        else:
            dst = nxt()
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", cur,
                   "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", dst]
            if pipe.run_cmd("loudnorm", "ffmpeg loudnorm", cmd,
                            "-14 LUFS integrated, TP -1.5"):
                cur = dst

        # tools that never auto-run: recorded, not silently ignored -----
        pipe.skip("stems", "toolbox.py demucs",
                  "only when separating a song into vocals/instrumental before "
                  "engine.py; not a finishing step")
        pipe.skip("music-gen", "music.py",
                  "never auto-adds music: GTA = YouTube library 5% only, "
                  "lyrical = song itself, general = agent's explicit choice")
        pipe.skip("track/mask/chroma", "effects.py track/mask/chroma",
                  "subject-specific effects; agent enables per video via "
                  "effects.py directly and notes it in the delivery report")
        if typ == "gta":
            pipe.record("gta-rules", "agent check", "skipped",
                        "MANUAL: circle-face corner + 5% YouTube-library music "
                        "verified by agent on QA frames; pipeline adds neither")

        # 12. atomic output + QA frames ----------------------------------
        out_probe = None
        frames = []
        if a.dry_run:
            pipe.record("output", "pro_edit.py", "planned",
                        f"would write {a.out} atomically + QA frames")
        else:
            tmp_out = os.path.join(td, "final.mp4")
            shutil.copyfile(cur, tmp_out)
            os.replace(tmp_out, a.out)  # atomic, same filesystem
            out_probe = probe(a.out)
            pipe.record("output", "pro_edit.py", "used",
                        f"{a.out} {out_probe['width']}x{out_probe['height']} "
                        f"{out_probe['duration_s']}s" if out_probe else a.out)
            if "frames" not in skip and out_probe:
                fdir = a.out + "-frames"
                os.makedirs(fdir, exist_ok=True)
                d = out_probe["duration_s"]
                for label, t in (("start", min(0.5, d / 4)), ("mid", d / 2),
                                 ("end", max(0, d - 0.5))):
                    fp = os.path.join(fdir, f"{label}.jpg")
                    r = subprocess.run(
                        ["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", a.out,
                         "-frames:v", "1", "-q:v", "3", fp],
                        capture_output=True, text=True)
                    if r.returncode == 0 and os.path.exists(fp):
                        frames.append(fp)
                pipe.record("qa-frames", "ffmpeg", "used" if frames else "failed",
                            f"{len(frames)} frames in {fdir} — agent MUST view them")
            else:
                pipe.skip("qa-frames", "ffmpeg", "disabled by --skip")

    report = {"tool": "pro_edit.py", "type": typ, "dry_run": a.dry_run,
              "detection": detection, "profile": profile,
              "input": in_probe, "output": out_probe,
              "steps": pipe.steps, "qa_frames": frames,
              "failed_steps": pipe.failed}
    with open(report_base + ".json", "w") as f:
        json.dump(report, f, indent=1)
    used = [s for s in pipe.steps if s["status"] in ("used", "planned")]
    skipped = [s for s in pipe.steps if s["status"] == "skipped"]
    failed = [s for s in pipe.steps if s["status"] == "failed"]
    md = [f"# Pro-edit report — {os.path.basename(a.out)} ({typ})", "",
          f"- Type: {typ} ({profile['label']}) — detection: "
          f"{detection['confidence']}; evidence: "
          f"{'; '.join(detection['evidence'])}",
          f"- Caption recipe: {profile['captions']}",
          f"- Hook recipe: {profile['hook']}",
          f"- Grade/SFX/audio: {profile['grade']} | {profile['sfx']} | "
          f"{profile['audio']}",
          f"- Forbidden for this type: "
          f"{', '.join(profile['forbidden']) or 'none'}",
          f"- Input: {in_probe}", f"- Output: {out_probe}",
          f"- Dry run: {a.dry_run}  Failed steps: {pipe.failed}",
          "- Restraint defaults: no auto LUT/beat/hook/SFX/captions; "
          "every taste step needs a moment justification (--reason). "
          "Tool count is NOT a quality metric.", "",
          "## Tools USED", ""]
    md += [f"- **{s['step']}** ({s['tool']}): {s['detail']}"
           + (f"\n  - Why (moment justification): {s['reason']}"
              if s.get("reason") else "")
           for s in used] or ["- none"]
    md += ["", "## Tools SKIPPED (with reason)", ""]
    md += [f"- **{s['step']}** ({s['tool']}): {s['detail']}" for s in skipped] or ["- none"]
    if failed:
        md += ["", "## FAILED — fix before delivering", ""]
        md += [f"- **{s['step']}** ({s['tool']}): {s['detail']}" for s in failed]
    md += ["", f"## QA checklist ({typ} profile)", ""] + \
          [f"- [ ] {q}" for q in profile["qa"]] + \
          ["- [ ] before/after frames compared; anything not visibly "
           "improving the video removed"]
    md += ["", "## QA frames (agent must view)", ""] + \
          ([f"- {f}" for f in frames] or ["- none (dry run or disabled)"]) + [""]
    with open(report_base + ".md", "w") as f:
        f.write("\n".join(md))
    print(f"report: {report_base}.md / .json")
    print(f"used={len(used)} skipped={len(skipped)} failed={len(failed)}")
    return 2 if pipe.failed else 0


if __name__ == "__main__":
    sys.exit(main())
