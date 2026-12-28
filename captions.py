#!/usr/bin/env python3
"""Bantu Editor — CapCut-style animated captions.

Word-timed captions (faster-whisper / WhisperX timings) rendered as ASS
(libass via ffmpeg). Ten styles (ideas reimplemented from MIT GitHub projects: abep29/ai-caption-maker, JOrdaN-Labs005/word-by-word-captions, jasveerai88/shorts-caption-studio, dengineproblem video-captions, JosiahSiegel ffmpeg-kinetic-captions):
  karaoke   line, active word yellow + scaled (CapCut karaoke)
  pop       one word at a time, centre, scale-bounce pop-in
  bold      bold stroke subtitle, bottom centre, slide-up
  typewriter character-by-character with cursor
  reveal    big centre words accumulating, newest word red + pop
  boxed     boxed highlight line, active word gets coloured box

Roman Urdu + English. Safe margins for 1080x1920 (configurable W/H).
Does not touch the locked lyrical behind-character caption system.

Usage:
  captions.py --words words.json --style karaoke --ass out.ass
  captions.py --transcribe audio.mp3 --style pop --ass out.ass
  captions.py --words words.json --style bold --render in.mp4 --out out.mp4
words.json: [{"word": "Hoke", "start": 0.0, "end": 0.4}, ...]
"""
import argparse, json, os, subprocess, sys

STYLES = ["karaoke","pop","bold","typewriter","reveal","boxed","tiktok","minimal","neon","classic"]

def ts(t):
    t = max(0.0, t); h = int(t // 3600); m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def esc(w):
    return w.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")

def group_lines(words, max_words=4, max_dur=2.8):
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["end"] - cur[0]["start"] > max_dur):
            lines.append(cur); cur = []
        cur.append(w)
    if cur: lines.append(cur)
    return lines

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,{borderstyle},{outline},{shadow},{align},60,60,{marginv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

def ev(start, end, text):
    return f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{text}"

def build_ass(words, style, W=1080, H=1920):
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}, choose from {STYLES}")
    clean = []
    for i, w in enumerate(words):
        if not isinstance(w, dict) or not {"word","start","end"} <= set(w):
            raise ValueError(f"word {i} must be {{word,start,end}}, got {w!r}")
        try:
            st, en = float(w["start"]), float(w["end"])
        except (TypeError, ValueError):
            raise ValueError(f"word {i} start/end must be numbers: {w!r}")
        if en < st:
            raise ValueError(f"word {i} end ({en}) before start ({st}): {w!r}")
        if str(w["word"]).strip():
            clean.append({"word": esc(str(w["word"]).strip()),
                          "start": st, "end": max(en, st + 0.05)})
    words = clean
    if not words:
        raise ValueError("no words to caption (empty words list)")
    lines = group_lines(words)
    cfg = {
        # font, size, borderstyle, outline, shadow, align, marginv
        "karaoke":    ("Poppins ExtraBold", 64, 1, 5, 2, 2, 420),
        "pop":        ("Anton", 150, 1, 6, 3, 5, 0),
        "bold":       ("Poppins ExtraBold", 58, 1, 7, 0, 2, 300),
        "typewriter": ("Montserrat", 56, 1, 4, 1, 2, 420),
        "reveal":     ("Anton", 110, 1, 6, 3, 5, 0),
        "boxed":      ("Poppins ExtraBold", 60, 3, 14, 0, 2, 420),
        "tiktok":     ("Poppins ExtraBold", 66, 3, 16, 0, 5, 0),
        "minimal":    ("Montserrat", 48, 1, 2, 1, 2, 360),
        "neon":       ("Anton", 96, 1, 3, 0, 5, 0),
        "classic":    ("Montserrat", 54, 3, 10, 0, 2, 260),
    }[style]
    font, size, bs, outline, shadow, align, marginv = cfg
    out = [HEADER.format(W=W, H=H, font=font, size=size, borderstyle=bs,
                         outline=outline, shadow=shadow, align=align, marginv=marginv)]
    cx, cy = W // 2, H // 2
    for line in lines:
        ls, le = line[0]["start"], line[-1]["end"]
        if style == "karaoke":
            for i, w in enumerate(line):
                parts = []
                for j, x in enumerate(line):
                    if j == i:
                        parts.append(r"{\c&H0000FFFF&\fscx118\fscy118}" + x["word"] + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                    else:
                        parts.append(x["word"])
                end = line[i + 1]["start"] if i + 1 < len(line) else le
                out.append(ev(w["start"], max(end, w["start"] + 0.05), " ".join(parts)))
        elif style == "pop":
            for w in line:
                txt = (rf"{{\an5\pos({cx},{cy})\fscx30\fscy30\frz-4"
                       rf"\t(0,140,\fscx122\fscy122\frz2)\t(140,260,\fscx100\fscy100\frz0)"
                       rf"\fad(0,60)}}" + w["word"].upper())
                out.append(ev(w["start"], w["end"], txt))
        elif style == "bold":
            txt = (rf"{{\move({cx},{H-240},{cx},{H-300},0,180)\fad(120,80)}}"
                   + " ".join(x["word"] for x in line))
            out.append(ev(ls, le, txt))
        elif style == "typewriter":
            full = " ".join(x["word"] for x in line)
            total = max(le - ls, 0.3)
            for k in range(1, len(full) + 1):
                t0 = ls + total * (k - 1) / len(full)
                t1 = ls + total * k / len(full) if k < len(full) else le
                out.append(ev(t0, t1, esc(full[:k]) + r"{\c&H0000FFFF&}|"))
        elif style == "reveal":
            for i, w in enumerate(line):
                parts = []
                for j, x in enumerate(line[: i + 1]):
                    if j == i:
                        parts.append(r"{\c&H002222EE&\fscx130\fscy130\t(0,160,\fscx100\fscy100)}"
                                     + x["word"].upper() + r"{\c&H00FFFFFF&}")
                    else:
                        parts.append(x["word"].upper())
                end = line[i + 1]["start"] if i + 1 < len(line) else le
                out.append(ev(w["start"], max(end, w["start"] + 0.05),
                              rf"{{\an5\pos({cx},{cy})}}" + " ".join(parts)))
        elif style == "boxed":
            for i, w in enumerate(line):
                parts = []
                for j, x in enumerate(line):
                    if j == i:
                        parts.append(r"{\3c&H002222EE&\c&H00FFFFFF&}" + x["word"] + r"{\3c&H00000000&}")
                    else:
                        parts.append(x["word"])
                end = line[i + 1]["start"] if i + 1 < len(line) else le
                out.append(ev(w["start"], max(end, w["start"] + 0.05), " ".join(parts)))
        elif style in ("tiktok","minimal","neon","classic"):
            for i, w in enumerate(line):
                parts=[]
                for j,x in enumerate(line):
                    if style=="tiktok":
                        parts.append((r"{\3c&H0000D7FF&\c&H00000000&}"+x["word"]+r"{\3c&H00000000&\c&H00FFFFFF&}") if j==i else x["word"])
                    elif style=="neon":
                        parts.append((r"{\c&H00FFFF00&\blur6\fscx115\fscy115}"+x["word"].upper()+r"{\c&H00FFFFFF&\blur0\fscx100\fscy100}") if j==i else x["word"].upper())
                    elif style=="minimal":
                        parts.append((r"{\c&H0000FFFF&}"+x["word"]+r"{\c&H00FFFFFF&}") if j==i else x["word"])
                    else:
                        parts.append(x["word"])
                end = line[i+1]["start"] if i+1 < len(line) else le
                pre = rf"{{\an5\pos({cx},{cy})}}" if style in ("tiktok","neon") else r"{\fad(100,60)}"
                if style=="classic" and i>0: continue
                out.append(ev(ls if style=="classic" else w["start"], le if style=="classic" else max(end,w["start"]+0.05), pre+" ".join(parts)))
    return "\n".join(out) + "\n"

def transcribe(path):
    if not os.path.exists(path):
        sys.exit(f"ERROR: audio file not found: {path}")
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("ERROR: faster-whisper not in this python. Run with:\n"
                 "  python3 captions.py ...")
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(path, word_timestamps=True)
    return [{"word": w.word, "start": w.start, "end": w.end}
            for s in segs for w in (s.words or [])]

def _ffmpeg_filter_path(p):
    # escape for use inside an ffmpeg filtergraph value
    return (os.path.abspath(p).replace("\\", "/")
            .replace(":", "\\:").replace("'", "\\'")
            .replace(",", "\\,").replace("[", "\\[").replace("]", "\\]"))

def main():
    ap = argparse.ArgumentParser(description="CapCut-style word-timed captions (ASS via ffmpeg).")
    ap.add_argument("--words", help='words.json: [{"word":"Hoke","start":0.0,"end":0.4}]')
    ap.add_argument("--transcribe", help="audio file to transcribe with faster-whisper (venv)")
    ap.add_argument("--style", default="karaoke", choices=STYLES)
    ap.add_argument("--list-styles", action="store_true")
    ap.add_argument("--ass", help="write .ass here (default /tmp/captions.ass)")
    ap.add_argument("--render", help="input mp4 to burn captions into")
    ap.add_argument("--out", help="output mp4 (required with --render)")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    a = ap.parse_args()
    if a.list_styles:
        print("\n".join(STYLES)); return
    if a.width <= 0 or a.height <= 0:
        ap.error("--width/--height must be positive")
    if a.render and not a.out:
        ap.error("--out required with --render")
    if a.render and not os.path.exists(a.render):
        ap.error(f"--render file not found: {a.render}")
    if a.words:
        if not os.path.exists(a.words):
            ap.error(f"--words file not found: {a.words}")
        try:
            words = json.load(open(a.words))
        except json.JSONDecodeError as e:
            ap.error(f"--words is not valid JSON: {e}")
        if not isinstance(words, list):
            ap.error("--words JSON must be a list of {word,start,end}")
    elif a.transcribe:
        words = transcribe(a.transcribe)
    else:
        ap.error("--words or --transcribe required (or --list-styles)")
    try:
        ass = build_ass(words, a.style, a.width, a.height)
    except ValueError as e:
        ap.error(str(e))
    ass_path = a.ass or "/tmp/captions.ass"
    parent = os.path.dirname(os.path.abspath(ass_path))
    os.makedirs(parent, exist_ok=True)
    open(ass_path, "w").write(ass)
    print(f"ASS written: {ass_path} style={a.style} words={len(words)}")
    if a.render:
        fonts = next((d for d in (os.environ.get("BANTU_FONTS", ""),
                      os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"fonts"),
                      os.path.expanduser("~/.local/share/fonts"))
                      if d and os.path.isdir(d)), None)
        vf = f"ass={_ffmpeg_filter_path(ass_path)}"
        if fonts:
            vf += f":fontsdir={_ffmpeg_filter_path(fonts)}"
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", a.render,
               "-vf", vf, "-c:a", "copy", a.out]
        r = subprocess.run(cmd)
        if r.returncode != 0:
            sys.exit("ERROR: ffmpeg caption render failed (see messages above)")
        print(f"Rendered: {a.out}")

if __name__ == "__main__":
    main()
