#!/usr/bin/env python3
"""FFmpeg xfade transition presets for Bantu Editor.

All 58 built-in ffmpeg 9.1 xfade transitions plus named viral presets
(flash/zoom/dissolve/etc). No external code; uses system ffmpeg.

Usage:
  transitions.py --list
  transitions.py --preset flash --a clip1.mp4 --b clip2.mp4 --out out.mp4 [--dur 0.5]
Clips must share resolution/fps; they are normalised to the first clip's
size at 30fps, yuv420p. Audio: acrossfade if both have audio.
"""
import argparse, json, os, subprocess, sys

ALL = """fade wipeleft wiperight wipeup wipedown slideleft slideright slideup
slidedown circlecrop rectcrop distance fadeblack fadewhite radial smoothleft
smoothright smoothup smoothdown circleopen circleclose vertopen vertclose
horzopen horzclose dissolve pixelize diagtl diagtr diagbl diagbr hlslice
hrslice vuslice vdslice hblur fadegrays wipetl wipetr wipebl wipebr
squeezeh squeezev zoomin fadefast fadeslow hlwind hrwind vuwind vdwind
coverleft coverright coverup coverdown revealleft revealright revealup
revealdown""".split()

# Named presets: (xfade transition, default duration s, use)
PRESETS = {
    "flash":     ("fadewhite", 0.25, "white flash cut, TikTok trending"),
    "zoom":      ("zoomin",    0.40, "impact zoom-in"),
    "dissolve":  ("dissolve",  0.60, "dream dissolve / flashback"),
    "pixel":     ("pixelize",  0.50, "pixel mosaic"),
    "blur":      ("hblur",     0.35, "whip blur"),
    "radial":    ("radial",    0.50, "camera-iris reveal"),
    "circle":    ("circleopen",0.50, "iris circle open"),
    "black":     ("fadeblack", 0.50, "fade to black, beat drop"),
    "smooth":    ("smoothleft",0.50, "smooth glide, premium"),
    "diag":      ("diagbl",    0.45, "diagonal slice"),
    "squeeze":   ("squeezev",  0.40, "elastic squeeze"),
    "wind":      ("hlwind",    0.40, "glitch wind"),
    "gray":      ("fadegrays", 0.60, "bleach/gray fade, emotional"),
    "wipe":      ("wipeleft",  0.45, "graphic wipe"),
    "crossfade": ("fade",      0.60, "cinematic crossfade"),
    "slide":     ("slideleft", 0.45, "motion slide"),
    "cover":     ("coverleft", 0.45, "cover reveal"),
    "slice":     ("hlslice",   0.40, "slice glitch"),
}

def probe(path):
    if not path or not os.path.exists(path):
        sys.exit(f"ERROR: clip not found: {path}")
    try:
        out = subprocess.check_output(["ffprobe","-v","error","-show_entries",
            "stream=codec_type,width,height:format=duration","-of","json",path],
            stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError:
        sys.exit(f"ERROR: ffprobe could not read {path} (not a video file?)")
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"]=="video"), None)
    if v is None:
        sys.exit(f"ERROR: no video stream in {path}")
    return v["width"], v["height"], float(d["format"]["duration"]), \
        any(s["codec_type"]=="audio" for s in d["streams"])

def render(a, b, out, transition, dur):
    if transition not in ALL:
        sys.exit(f"ERROR: unknown transition {transition!r} (see --list)")
    if dur is None or dur <= 0:
        sys.exit(f"ERROR: --dur must be > 0 seconds, got {dur}")
    w,h,da,aa = probe(a); _,_,db,ab = probe(b)
    if dur >= min(da, db):
        sys.exit(f"ERROR: --dur {dur}s must be shorter than both clips "
                 f"(a={da:.2f}s, b={db:.2f}s)")
    offset = max(0.0, da-dur)
    norm = f"scale={w}:{h},fps=30,setsar=1,format=yuv420p"
    fc = (f"[0:v]{norm}[v0];[1:v]{norm}[v1];"
          f"[v0][v1]xfade=transition={transition}:duration={dur}:offset={offset}[v]")
    if aa and ab:
        fc += (";[0:a]aresample=48000[a0];[1:a]aresample=48000[a1];"
               f"[a0][a1]acrossfade=d={dur}[a]")
    cmd = ["ffmpeg","-y","-v","error","-i",a,"-i",b,"-filter_complex",fc,
           "-map","[v]"]
    if aa and ab:
        cmd += ["-map","[a]","-c:a","aac"]
    cmd += ["-c:v","libx264","-crf","18","-preset","medium",out]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit("ERROR: ffmpeg transition render failed (see messages above)")
    return out

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--list", action="store_true")
    p.add_argument("--preset"); p.add_argument("--transition")
    p.add_argument("--a"); p.add_argument("--b"); p.add_argument("--out")
    p.add_argument("--dur", type=float)
    x = p.parse_args()
    if x.list:
        print("Named presets:")
        for k,(t,d,u) in PRESETS.items(): print(f"  {k:10s} xfade={t:12s} {d}s  {u}")
        print(f"\nAll {len(ALL)} ffmpeg xfade transitions:\n  " + " ".join(ALL))
        sys.exit(0)
    if x.preset:
        if x.preset not in PRESETS:
            p.error(f"unknown preset {x.preset!r}, choose from: {', '.join(PRESETS)}")
        t, d, _ = PRESETS[x.preset]
    elif x.transition:
        t, d = x.transition, 0.5
    else:
        p.error("give --preset NAME or --transition NAME (see --list)")
    if not (x.a and x.b and x.out):
        p.error("render needs --a clip1.mp4 --b clip2.mp4 --out out.mp4")
    print(render(x.a, x.b, x.out, t, x.dur if x.dur is not None else d))
