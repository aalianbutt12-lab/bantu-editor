#!/usr/bin/env python3
"""Bantu Editor effects pack.

10 functions that were missing, built on ffmpeg 9.1 + OpenCV + MoviePy-era
stack. Heavy/GUI/GPU tools
(butterflow, slowmoVideo GUI, SAM3, SiamMask, ComfyUI-CorridorKey, RVM web,
Remocn) are reference only; CPU-feasible equivalents are implemented here.
Ultralytics/YOLO not installed (torch ~GBs); OpenCV MIL tracker + motion
centroid cover tracking/reframe on CPU.

Run with the venv python:
  python3 effects.py <cmd> ...

Commands:
  speed-ramp  smooth speed curve, e.g. --points "0:1,0.4:0.25,0.6:0.25,1:2"
              (normalised time:speed) [--smooth = minterpolate slow-mo]
  keyframe    overlay PNG/text animated by keyframes JSON
              [{"t":0,"x":0.1,"y":0.8,"scale":1,"opacity":1,"rotate":0},...]
              x/y normalised centre, easing smoothstep between keys
  track       follow a subject (OpenCV MIL tracker, --box x,y,w,h or
              auto motion centroid) and pin a text label to it
  stabilize   ffmpeg vid.stab two-pass (georgmartius/vid.stab built into
              ffmpeg as vidstabdetect/vidstabtransform)
  lut         film-look LUT pack (generated .cube) + apply via lut3d
              --list | --preset teal-orange [--intensity 0..1]
  freeze-zoom freeze frame at --at seconds, hold + zoom, then resume
  mask        shape mask (circle|heart|rounded|rect|diamond) over bg
  chroma      chromakey + despill + feathered alpha over bg (clean edges)
  reframe     auto 9:16 crop following subject motion centroid (smoothed)
  beat        librosa beat detection + flash/shake on each beat

All commands: input mp4 -> output mp4 (h264/aac, yuv420p). Audio is
carried through where the effect allows; speed-ramp re-times audio with
atempo per slice. No API keys, no servers, CPU only.
"""
import argparse, json, math, os, subprocess, sys, tempfile

cv2 = np = Image = ImageDraw = ImageFilter = ImageFont = None
def _load_deps():
    global cv2, np, Image, ImageDraw, ImageFilter, ImageFont
    if cv2 is not None:
        return
    try:
        import cv2 as _cv2
        import numpy as _np
        from PIL import Image as _Image, ImageDraw as _ImageDraw
        from PIL import ImageFilter as _ImageFilter, ImageFont as _ImageFont
    except ImportError as e:
        sys.exit(f"ERROR: missing dependency ({e}). Run with the venv python:\n"
                 "  python3 effects.py ...")
    cv2, np = _cv2, _np
    Image, ImageDraw, ImageFilter, ImageFont = _Image, _ImageDraw, _ImageFilter, _ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
def _font_file():
    for d in (os.environ.get("BANTU_FONTS",""), os.path.join(HERE,"fonts"),
              os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"fonts"),
              os.path.expanduser("~/.local/share/fonts")):
        p = os.path.join(d, "Montserrat-ExtraBold.ttf") if d else ""
        if p and os.path.exists(p):
            return p
    return None
FONT = _font_file()
TMPROOT = os.environ.get("BANTU_EDITOR_TMP") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tmp")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-3000:] + "\n")
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd[:6])} ...")
    return r


def probe(path):
    if not path or not os.path.exists(path):
        raise SystemExit(f"ERROR: input file not found: {path}")
    try:
        out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height,r_frame_rate:format=duration",
            "-of", "json", path], stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError:
        raise SystemExit(f"ERROR: ffprobe could not read {path} (not a video file?)")
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise SystemExit(f"ERROR: no video stream in {path}")
    rate = str(v.get("r_frame_rate") or "30")
    try:
        num, _, den = rate.partition("/")
        fps = float(num) / float(den) if den and float(den) else float(num)
    except ValueError:
        fps = 30.0
    return {"w": v["width"], "h": v["height"], "fps": fps or 30,
            "dur": float(d["format"]["duration"]),
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def encode_args(out):
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", out]


class FrameWriter:
    """Pipe raw BGR frames to ffmpeg, mux original audio if given."""
    def __init__(self, out, w, h, fps, audio_src=None):
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo",
               "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
        if audio_src:
            cmd += ["-i", audio_src, "-map", "0:v", "-map", "1:a?", "-shortest"]
        cmd += encode_args(out)
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.w, self.h = w, h

    def write(self, frame):
        if frame.shape[1] != self.w or frame.shape[0] != self.h:
            frame = cv2.resize(frame, (self.w, self.h))
        self.p.stdin.write(frame.tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        if self.p.returncode != 0:
            raise SystemExit("frame encode failed")


def read_frames(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    if not frames:
        raise SystemExit(f"ERROR: no frames could be read from {path}")
    return frames, fps


def font(size):
    if FONT:
        try:
            return ImageFont.truetype(FONT, size)
        except Exception:
            pass
    return ImageFont.load_default()


# ---------------------------------------------------------------- 1 speed ramp
def cmd_speed_ramp(a):
    """Slice the clip finely, atempo/setpts each slice by the speed curve,
    concat. Smooth ramp without butterflow/slowmoVideo GUI. --smooth adds
    minterpolate so slow sections get interpolated frames."""
    info = probe(a.input)
    pts = []
    try:
        for tok in a.points.split(","):
            t, s = tok.split(":")
            pts.append((float(t), float(s)))
    except ValueError:
        raise SystemExit('ERROR: --points must look like "0:1,0.4:0.25,1:2"')
    if not pts or any(sp <= 0 for _, sp in pts):
        raise SystemExit("ERROR: --points speeds must all be > 0")
    if a.slices < 1:
        raise SystemExit("ERROR: --slices must be >= 1")
    pts.sort()
    def speed_at(u):
        if u <= pts[0][0]:
            return pts[0][1]
        for (t0, s0), (t1, s1) in zip(pts, pts[1:]):
            if u <= t1:
                return s0 + (s1 - s0) * (u - t0) / max(t1 - t0, 1e-6)
        return pts[-1][1]
    n = a.slices
    with tempfile.TemporaryDirectory(dir=TMPROOT) as td:
        parts = []
        for i in range(n):
            u0, u1 = i / n, (i + 1) / n
            sp = speed_at((u0 + u1) / 2)
            start, seg = u0 * info["dur"], (u1 - u0) * info["dur"]
            part = os.path.join(td, f"p{i:03d}.mp4")
            vf = f"setpts=PTS/{sp}"
            if a.smooth and sp < 0.9:
                vf = (f"minterpolate=fps={info['fps']*2}:mi_mode=mci,"
                      f"setpts=PTS/{sp},fps={info['fps']}")
            cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(start),
                   "-t", str(seg), "-i", a.input, "-vf", vf]
            if info["audio"]:
                # atempo only accepts 0.5..100 per stage; chain if needed
                stages, s = [], sp
                while s < 0.5:
                    stages.append("atempo=0.5"); s /= 0.5
                while s > 100:
                    stages.append("atempo=100"); s /= 100
                stages.append(f"atempo={s}")
                cmd += ["-af", ",".join(stages)]
            else:
                cmd += ["-an"]
            cmd += ["-video_track_timescale", "30000"] + encode_args(part)
            run(cmd)
            parts.append(part)
        lst = os.path.join(td, "list.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", lst, "-c", "copy", a.out])
    print(f"speed-ramp -> {a.out}")


# ---------------------------------------------------------------- 2 keyframes
def cmd_keyframe(a):
    try:
        keys = json.loads(a.keys)
    except json.JSONDecodeError as e:
        raise SystemExit(f"ERROR: --keys is not valid JSON: {e}")
    if not isinstance(keys, list) or not keys or not all(
            isinstance(k, dict) and "t" in k for k in keys):
        raise SystemExit('ERROR: --keys must be a JSON list like [{"t":0,"x":0.5,"y":0.5}]')
    if a.overlay and not os.path.exists(a.overlay):
        raise SystemExit(f"ERROR: --overlay file not found: {a.overlay}")
    keys.sort(key=lambda k: k["t"])
    def at(t):
        if t <= keys[0]["t"]:
            return keys[0]
        for k0, k1 in zip(keys, keys[1:]):
            if t <= k1["t"]:
                u = (t - k0["t"]) / max(k1["t"] - k0["t"], 1e-6)
                u = u * u * (3 - 2 * u)  # smoothstep easing
                return {f: k0.get(f, d) + (k1.get(f, d) - k0.get(f, d)) * u
                        for f, d in [("x", .5), ("y", .5), ("scale", 1),
                                     ("opacity", 1), ("rotate", 0)]}
        return keys[-1]
    if a.overlay:
        ov = Image.open(a.overlay).convert("RGBA")
    else:
        ov = Image.new("RGBA", (720, 180), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        size = 96
        f = font(size)
        while size > 24 and d.textlength(a.text, font=f) > 640:
            size -= 8; f = font(size)  # shrink long text, never overflow pill
        tw = d.textlength(a.text, font=f)
        d.rounded_rectangle([(360 - tw/2 - 30, 30), (360 + tw/2 + 30, 150)],
                            28, fill=(220, 30, 40, 235))
        d.text((360 - tw/2, 48), a.text, font=f, fill=(255, 255, 255, 255))
    frames, fps = read_frames(a.input)
    h, w = frames[0].shape[:2]
    wr = FrameWriter(a.out, w, h, fps, a.input if probe(a.input)["audio"] else None)
    for i, fr in enumerate(frames):
        k = at(i / fps)
        base = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).convert("RGBA")
        ow = max(8, int(w * 0.45 * k.get("scale", 1)))
        o = ov.resize((ow, max(8, int(ov.height * ow / ov.width))))
        if k.get("rotate"):
            o = o.rotate(k["rotate"], expand=True, resample=Image.BICUBIC)
        if k.get("opacity", 1) < 1:
            alpha = o.split()[3].point(lambda v: int(v * k["opacity"]))
            o.putalpha(alpha)
        x = int(k.get("x", .5) * w - o.width / 2)
        y = int(k.get("y", .5) * h - o.height / 2)
        base.alpha_composite(o, (x, y))
        wr.write(cv2.cvtColor(np.array(base.convert("RGB")), cv2.COLOR_RGB2BGR))
    wr.close()
    print(f"keyframe -> {a.out}")


# ---------------------------------------------------------------- 3 tracking
def motion_centroid(prev, cur):
    diff = cv2.absdiff(cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY),
                       cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY))
    _, th = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < 200:
        return None
    return cv2.boundingRect(c)


def cmd_track(a):
    frames, fps = read_frames(a.input)
    h, w = frames[0].shape[:2]
    tracker = cv2.TrackerMIL_create()
    box = None
    if a.box:
        try:
            box = tuple(int(v) for v in a.box.split(","))
            assert len(box) == 4 and box[2] > 0 and box[3] > 0
        except (ValueError, AssertionError):
            raise SystemExit("ERROR: --box must be x,y,w,h with w,h > 0")
        tracker.init(frames[0], box)
    wr = FrameWriter(a.out, w, h, fps, a.input if probe(a.input)["audio"] else None)
    smooth = None
    for i, fr in enumerate(frames):
        if box is None and i > 0:
            box = motion_centroid(frames[i - 1], fr)
            if box:
                tracker.init(fr, box)
        elif box is not None and i > 0:
            ok, nb = tracker.update(fr)
            if ok:
                box = tuple(int(v) for v in nb)
            else:  # lost: re-acquire by motion
                mb = motion_centroid(frames[i - 1], fr)
                if mb:
                    box = mb
                    tracker = cv2.TrackerMIL_create()
                    tracker.init(fr, box)
        out = fr.copy()
        if box:
            x, y, bw, bh = box
            cx, cy = x + bw / 2, y + bh / 2
            smooth = (cx, cy) if smooth is None else (
                smooth[0] * 0.7 + cx * 0.3, smooth[1] * 0.7 + cy * 0.3)
            cv2.rectangle(out, (x, y), (x + bw, y + bh), (0, 220, 255), 3)
            img = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
            d = ImageDraw.Draw(img)
            f = font(max(20, w // 22))
            tw = d.textlength(a.label, font=f)
            lx = min(max(smooth[0] - tw / 2, 4), w - tw - 24)
            ly = max(smooth[1] - bh / 2 - 64, 4)
            d.rounded_rectangle([lx - 10, ly - 6, lx + tw + 10, ly + f.size + 12],
                                12, fill=(0, 0, 0))
            d.text((lx, ly), a.label, font=f, fill=(255, 220, 0))
            out = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        wr.write(out)
    wr.close()
    print(f"track -> {a.out}")


# ---------------------------------------------------------------- 4 stabilize
def cmd_stabilize(a):
    with tempfile.TemporaryDirectory(dir=TMPROOT) as td:
        trf = os.path.join(td, "transforms.trf")
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-vf",
             f"vidstabdetect=shakiness={a.shakiness}:accuracy=15:result={trf}",
             "-f", "null", "-"])
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-vf",
             f"vidstabtransform=input={trf}:smoothing={a.smoothing}:"
             f"crop=black:zoom={a.zoom},unsharp=5:5:0.8:3:3:0.4"]
            + encode_args(a.out))
    print(f"stabilize -> {a.out}")


# ---------------------------------------------------------------- 5 LUTs
LUT_PRESETS = {
    # name: (description, fn(r,g,b in 0..1) -> (r,g,b))
    "teal-orange": ("blockbuster teal shadows, orange skin",
        lambda r, g, b: (min(1, r * 1.12 + .03), g * .98 + .02, b * .82 + .06)),
    "film": ("soft film contrast, lifted blacks",
        lambda r, g, b: tuple(min(1, .08 + .88 * (v ** 1.08)) for v in (r, g, b))),
    "warm": ("golden warm",
        lambda r, g, b: (min(1, r * 1.1), g * 1.0, b * .85)),
    "cold": ("cold blue mood",
        lambda r, g, b: (r * .88, g * .97, min(1, b * 1.12 + .03))),
    "vintage": ("faded vintage",
        lambda r, g, b: (min(1, .12 + .8 * r * 1.05), .1 + .8 * g, .14 + .75 * b)),
    "bw": ("black and white contrast",
        lambda r, g, b: ((lambda v: (v, v, v))(min(1, max(0,
            (.299 * r + .587 * g + .114 * b - .5) * 1.25 + .5))))),
    "neon": ("saturated neon pop",
        lambda r, g, b: tuple(min(1, max(0, (v - .5) * 1.5 + .5)) for v in (r, g, b))),
    "fade": ("matte fade, low contrast",
        lambda r, g, b: tuple(.15 + .72 * v for v in (r, g, b))),
}


def lut_path(name):
    d = os.path.join(HERE, "luts")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"{name}.cube")
    if not os.path.exists(p):
        fn = LUT_PRESETS[name][1]
        n = 33
        with open(p, "w") as f:
            f.write(f'TITLE "{name}"\nLUT_3D_SIZE {n}\n')
            for bi in range(n):
                for gi in range(n):
                    for ri in range(n):
                        r, g, b = fn(ri / (n - 1), gi / (n - 1), bi / (n - 1))
                        f.write(f"{r:.5f} {g:.5f} {b:.5f}\n")
    return p


def cmd_lut(a):
    if a.list:
        for k, (desc, _) in LUT_PRESETS.items():
            print(f"{k:14s} {desc}")
        return
    if not (a.input and a.out):
        raise SystemExit("ERROR: lut needs input and out (or --list)")
    if a.preset not in LUT_PRESETS:
        raise SystemExit(f"ERROR: unknown LUT preset {a.preset!r} (see lut --list)")
    if not 0 <= a.intensity <= 1:
        raise SystemExit(f"ERROR: --intensity must be 0..1, got {a.intensity}")
    probe(a.input)  # clear error if missing/not video
    p = lut_path(a.preset).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    if a.intensity >= 0.999:
        vf = f"lut3d=file={p}"
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-vf", vf]
            + encode_args(a.out))
    else:
        fc = (f"[0:v]split[a][b];[b]lut3d=file={p}[c];"
              f"[a][c]blend=all_mode=normal:all_opacity={a.intensity}[v]")
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-filter_complex", fc,
             "-map", "[v]", "-map", "0:a?"] + encode_args(a.out))
    print(f"lut {a.preset} -> {a.out}")


# ---------------------------------------------------------------- 6 freeze+zoom
def cmd_freeze_zoom(a):
    info = probe(a.input)
    if not 0 <= a.at < info["dur"]:
        raise SystemExit(f"ERROR: --at {a.at}s is outside clip duration {info['dur']:.2f}s")
    if a.hold <= 0 or a.zoom < 1:
        raise SystemExit("ERROR: --hold must be > 0 and --zoom >= 1")
    w, h, fps = info["w"], info["h"], info["fps"]
    frames_n = int(a.hold * fps)
    zoom_end = a.zoom
    with tempfile.TemporaryDirectory(dir=TMPROOT) as td:
        pre, frz, post = [os.path.join(td, x) for x in ("pre.mp4", "frz.mp4", "post.mp4")]
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-t", str(a.at)]
            + encode_args(pre))
        # freeze: grab frame at --at, zoompan in, silent audio to match
        vf = (f"trim=end_frame=1,setpts=PTS-STARTPTS,scale={w*2}:{h*2},"
              f"zoompan=z='1+({zoom_end}-1)*on/{frames_n}':"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames_n}:"
              f"s={w}x{h}:fps={fps}")
        # inputs first, THEN -vf: putting -vf before the lavfi input made
        # ffmpeg apply it to anullsrc and fail (found 2026-12-27 QA)
        cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(a.at), "-i", a.input]
        if info["audio"]:
            cmd += ["-f", "lavfi", "-t", str(a.hold),
                    "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-map", "0:v", "-map", "1:a", "-shortest"]
        cmd += ["-vf", vf]
        cmd += encode_args(frz)
        run(cmd)
        run(["ffmpeg", "-y", "-v", "error", "-ss", str(a.at), "-i", a.input]
            + encode_args(post))
        lst = os.path.join(td, "list.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in (pre, frz, post)))
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", lst, "-c", "copy", a.out])
    print(f"freeze-zoom -> {a.out}")


# ---------------------------------------------------------------- 7 masks
def shape_mask(shape, w, h, feather):
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    mx, my = w * 0.08, h * 0.08
    if shape == "circle":
        r = min(w, h) / 2 - min(mx, my)
        d.ellipse([w/2 - r, h/2 - r, w/2 + r, h/2 + r], fill=255)
    elif shape == "rounded":
        d.rounded_rectangle([mx, my, w - mx, h - my], radius=min(w, h) * 0.12, fill=255)
    elif shape == "rect":
        d.rectangle([mx, my, w - mx, h - my], fill=255)
    elif shape == "diamond":
        d.polygon([(w/2, my), (w - mx, h/2), (w/2, h - my), (mx, h/2)], fill=255)
    elif shape == "heart":
        # two circles + triangle, classic heart
        r = w * 0.21
        cy = h * 0.34
        d.ellipse([w/2 - 2*r, cy - r, w/2, cy + r], fill=255)
        d.ellipse([w/2, cy - r, w/2 + 2*r, cy + r], fill=255)
        d.polygon([(w/2 - 2*r + 4, cy + r * 0.35), (w/2 + 2*r - 4, cy + r * 0.35),
                   (w/2, h * 0.88)], fill=255)
    else:
        raise SystemExit(f"unknown shape {shape}")
    if feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return np.array(m).astype(np.float32) / 255.0


def cmd_mask(a):
    frames, fps = read_frames(a.input)
    h, w = frames[0].shape[:2]
    bg_frames = None
    if a.bg:
        if not os.path.exists(a.bg):
            raise SystemExit(f"ERROR: --bg file not found: {a.bg}")
        bg_frames, _ = read_frames(a.bg)
    try:
        bg_color = tuple(int(a.bg_color[i:i+2], 16) for i in (4, 2, 0))  # BGR
    except ValueError:
        raise SystemExit(f"ERROR: --bg-color must be 6 hex digits, got {a.bg_color!r}")
    m = shape_mask(a.shape, w, h, a.feather)[..., None]
    wr = FrameWriter(a.out, w, h, fps, a.input if probe(a.input)["audio"] else None)
    for i, fr in enumerate(frames):
        bg = (cv2.resize(bg_frames[i % len(bg_frames)], (w, h))
              if bg_frames else np.full_like(fr, bg_color))
        wr.write((fr * m + bg * (1 - m)).astype(np.uint8))
    wr.close()
    print(f"mask {a.shape} -> {a.out}")


# ---------------------------------------------------------------- 8 chroma
def cmd_chroma(a):
    info = probe(a.input)
    w, h = info["w"], info["h"]
    # chromakey -> despill (clean colour fringe) -> feather alpha -> composite
    key = (f"chromakey=color={a.color}:similarity={a.similarity}:blend={a.blend},"
           f"despill=type={'green' if a.color.lower() in ('green','0x00ff00') else 'blue'}:"
           f"mix=0.6:expand=0.2,format=rgba")
    if a.bg:
        if not os.path.exists(a.bg):
            raise SystemExit(f"ERROR: --bg file not found: {a.bg}")
        bg_in = ["-stream_loop", "-1", "-i", a.bg]
        bg_src = f"[1:v]scale={w}:{h},fps={info['fps']}[bg];"
    else:
        bg_in = ["-f", "lavfi", "-i", f"color=c={a.bg_color}:s={w}x{h}:r={info['fps']}"]
        bg_src = "[1:v]null[bg];"
    fc = (f"[0:v]{key},split[fg][fga];"
          f"[fga]alphaextract,boxblur={a.feather}:1[alpha];"
          f"[fg][alpha]alphamerge[fgf];"
          f"{bg_src}[bg][fgf]overlay=0:0:shortest=1[v]")
    run(["ffmpeg", "-y", "-v", "error", "-i", a.input] + bg_in +
        ["-filter_complex", fc, "-map", "[v]", "-map", "0:a?"] + encode_args(a.out))
    print(f"chroma -> {a.out}")


# ---------------------------------------------------------------- 9 reframe
def cmd_reframe(a):
    frames, fps = read_frames(a.input)
    h, w = frames[0].shape[:2]
    crop_w = int(h * 9 / 16)
    if crop_w >= w:
        crop_w = w
    centres, last = [], w / 2
    for i, fr in enumerate(frames):
        if i > 0:
            box = motion_centroid(frames[i - 1], fr)
            if box:
                last = box[0] + box[2] / 2
        centres.append(last)
    # smooth trajectory (moving average, ~1s window)
    win = max(1, int(fps))
    sm = np.convolve(np.pad(centres, win, mode="edge"),
                     np.ones(2 * win + 1) / (2 * win + 1), mode="valid")[:len(centres)]
    ow = max(2, a.width - a.width % 2)  # even dims required by libx264/yuv420p
    oh = int(ow * 16 / 9); oh -= oh % 2
    wr = FrameWriter(a.out, ow, oh, fps, a.input if probe(a.input)["audio"] else None)
    for fr, cx in zip(frames, sm):
        x0 = int(min(max(cx - crop_w / 2, 0), w - crop_w))
        wr.write(cv2.resize(fr[:, x0:x0 + crop_w], (ow, oh)))
    wr.close()
    print(f"reframe 9:16 -> {a.out}")


# ---------------------------------------------------------------- 10 beat
def cmd_beat(a):
    if not probe(a.input)["audio"]:
        raise SystemExit("ERROR: beat needs an audio track (none in input)")
    try:
        import librosa
    except ImportError:
        raise SystemExit("ERROR: librosa not in this python — use venv/bin/python")
    with tempfile.TemporaryDirectory(dir=TMPROOT) as td:
        wav = os.path.join(td, "audio.wav")
        run(["ffmpeg", "-y", "-v", "error", "-i", a.input, "-vn",
             "-ac", "1", "-ar", "22050", wav])
        y, sr = librosa.load(wav, sr=22050, mono=True)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    beats = [float(b) for b in beats]
    print(f"tempo {float(np.atleast_1d(tempo)[0]):.1f} BPM, {len(beats)} beats")
    frames, fps = read_frames(a.input)
    h, w = frames[0].shape[:2]
    wr = FrameWriter(a.out, w, h, fps, a.input if probe(a.input)["audio"] else None)
    rng = np.random.default_rng(7)
    for i, fr in enumerate(frames):
        t = i / fps
        # energy decays after the most recent beat
        past = [b for b in beats if b <= t]
        e = math.exp(-(t - past[-1]) * 9) if past else 0.0
        out = fr
        if e > 0.03:
            if a.shake > 0:
                dx = int(rng.normal(0, a.shake * e))
                dy = int(rng.normal(0, a.shake * e))
                m = np.float32([[1, 0, dx], [0, 1, dy]])
                out = cv2.warpAffine(out, m, (w, h), borderMode=cv2.BORDER_REFLECT)
            if a.flash > 0:
                out = cv2.addWeighted(out, 1 - a.flash * e,
                                      np.full_like(out, 255), a.flash * e, 0)
        wr.write(out)
    wr.close()
    print(f"beat -> {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("speed-ramp"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--points", default="0:1,0.4:0.25,0.6:0.25,1:2")
    s.add_argument("--slices", type=int, default=24)
    s.add_argument("--smooth", action="store_true", help="minterpolate slow parts")
    s.set_defaults(fn=cmd_speed_ramp)

    s = sub.add_parser("keyframe"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--text", default="BANTU EDITOR"); s.add_argument("--overlay")
    s.add_argument("--keys", default=json.dumps([
        {"t": 0, "x": .15, "y": .85, "scale": .6, "opacity": 0, "rotate": -8},
        {"t": 1, "x": .5, "y": .5, "scale": 1.15, "opacity": 1, "rotate": 0},
        {"t": 2, "x": .5, "y": .5, "scale": 1, "opacity": 1, "rotate": 0},
        {"t": 3, "x": .85, "y": .15, "scale": .6, "opacity": 0, "rotate": 8}]))
    s.set_defaults(fn=cmd_keyframe)

    s = sub.add_parser("track"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--box", help="x,y,w,h initial box; default auto motion")
    s.add_argument("--label", default="TRACKED")
    s.set_defaults(fn=cmd_track)

    s = sub.add_parser("stabilize"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--shakiness", type=int, default=8)
    s.add_argument("--smoothing", type=int, default=20)
    s.add_argument("--zoom", type=int, default=2)
    s.set_defaults(fn=cmd_stabilize)

    s = sub.add_parser("lut"); s.add_argument("input", nargs="?")
    s.add_argument("out", nargs="?"); s.add_argument("--preset", default="teal-orange")
    s.add_argument("--intensity", type=float, default=1.0)
    s.add_argument("--list", action="store_true")
    s.set_defaults(fn=cmd_lut)

    s = sub.add_parser("freeze-zoom"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--at", type=float, default=1.5)
    s.add_argument("--hold", type=float, default=1.2)
    s.add_argument("--zoom", type=float, default=1.6)
    s.set_defaults(fn=cmd_freeze_zoom)

    s = sub.add_parser("mask"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--shape", default="heart",
                   choices=["circle", "heart", "rounded", "rect", "diamond"])
    s.add_argument("--bg"); s.add_argument("--bg-color", default="101018")
    s.add_argument("--feather", type=float, default=3)
    s.set_defaults(fn=cmd_mask)

    s = sub.add_parser("chroma"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--color", default="green")
    s.add_argument("--similarity", type=float, default=0.18)
    s.add_argument("--blend", type=float, default=0.08)
    s.add_argument("--feather", type=int, default=2)
    s.add_argument("--bg"); s.add_argument("--bg-color", default="1a1a2e")
    s.set_defaults(fn=cmd_chroma)

    s = sub.add_parser("reframe"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--width", type=int, default=720)
    s.set_defaults(fn=cmd_reframe)

    s = sub.add_parser("beat"); s.add_argument("input"); s.add_argument("out")
    s.add_argument("--flash", type=float, default=0.45)
    s.add_argument("--shake", type=float, default=10)
    s.set_defaults(fn=cmd_beat)

    a = p.parse_args()
    if a.cmd == "lut" and a.list:
        a.fn(a); return  # listing presets needs no cv2/numpy
    _load_deps()
    os.makedirs(TMPROOT, exist_ok=True)
    if getattr(a, "input", None) and not (a.cmd == "lut" and a.list):
        probe(a.input)  # one clear error for missing/not-video input, all commands
    a.fn(a)


if __name__ == "__main__":
    main()
