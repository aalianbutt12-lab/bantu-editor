#!/usr/bin/env python3
"""Bantu Editor — animated word-timed captions (ASS via ffmpeg/libass).

80 styles: the 75-style pack (16 core motion styles, 14 preset looks,
15 animation families, 26 fun/template-inspired looks, 4 video-template
looks — all original ASS implementations) plus 5 classic aliases
(karaoke, bold, reveal, tiktok, classic) kept for compatibility.

Highlights: word highlight / box highlight / karaoke fill, pop, bounce,
typewriter, glow, flicker, focus zoom, graffiti bubble, neon tube,
glitch, 3D extrude, horror, marker swipe, cinematic gold, pixel arcade,
gold Nastaliq, mixed Roman+Urdu in one line (fun-roman-urdu), Nastaliq
verse stack with phrase highlight, Roman stacked caps, glow bloom.

Fonts are referenced by name (Anton, Montserrat ExtraBold, Inter Bold,
Luckiest Guy, Playfair Display, Bebas Neue, DejaVu Sans Mono,
Noto Nastaliq Urdu). Install them or drop .ttf files in ./fonts (or set
BANTU_FONTS) — missing fonts fall back to a system sans, look changes.

Usage:
  captions.py --list-styles
  captions.py --words words.json --style fun-roman-urdu --ass out.ass
  captions.py --transcribe audio.mp3 --style cc-word-highlight --ass out.ass
  captions.py --words words.json --style tpl-glow-bloom --render in.mp4 --out out.mp4
words.json: [{"word": "Hoke", "start": 0.0, "end": 0.4}, ...]
"""
import argparse, json, os, subprocess, sys

CAPTION_STYLES = {
    "karaoke-bold":   {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 4, "align": 2, "margin": 180},
    "karaoke-sweep":  {"font": "Montserrat ExtraBold", "size": 56, "color": "&H0000D7FF", "outline": 4, "align": 2, "margin": 180},
    "word-pop":       {"font": "Anton", "size": 72, "color": "&H00FFFFFF", "outline": 5, "align": 5, "margin": 60},
    "bounce-in":      {"font": "Anton", "size": 62, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 200},
    "typewriter":     {"font": "Inter Bold", "size": 48, "color": "&H00FFFFFF", "outline": 3, "align": 2, "margin": 170},
    "neon-glow":      {"font": "Anton", "size": 60, "color": "&H00FFFF00", "outline": 2, "align": 2, "margin": 190},
    "boxed-pill":     {"font": "Inter Bold", "size": 46, "color": "&H00FFFFFF", "outline": 12, "align": 2, "margin": 160, "box": True},
    "outline-stroke": {"font": "Anton", "size": 64, "color": "&H00000000", "outline": 7, "align": 5, "margin": 60},
    "gradient":       {"font": "Montserrat ExtraBold", "size": 58, "color": "&H00FFFFFF", "outline": 4, "align": 2, "margin": 185},
    "shake-keywords": {"font": "Anton", "size": 60, "color": "&H00FFFFFF", "outline": 5, "align": 5, "margin": 60},
    "fade-slide":     {"font": "Inter Bold", "size": 50, "color": "&H00FFFFFF", "outline": 3, "align": 2, "margin": 175},
    "star-accent":    {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 4, "align": 2, "margin": 180},
    "boxed":          {"font": "Inter Bold", "size": 46, "color": "&H00FFFFFF", "outline": 10, "align": 2, "margin": 160, "box": True},
    "minimal":        {"font": "Inter Bold", "size": 40, "color": "&H00E8E8E8", "outline": 2, "align": 2, "margin": 120},
    "neon":           {"font": "Anton", "size": 58, "color": "&H0000FFFF", "outline": 4, "align": 2, "margin": 190},
    "pop":            {"font": "Anton", "size": 64, "color": "&H0000D7FF", "outline": 5, "align": 5, "margin": 60},

    # --- CapCut-inspired preset looks (original ASS implementation) ---
    "cc-black-pill":    {"font": "Montserrat ExtraBold", "size": 50, "color": "&H00FFFFFF", "outline": 12, "align": 2, "margin": 170, "box": True, "outline_color": "&H00000000", "anim": "word-highlight", "hl": "&H0000FFFF"},
    "cc-white-pill":    {"font": "Montserrat ExtraBold", "size": 50, "color": "&H00000000", "outline": 12, "align": 2, "margin": 170, "box": True, "outline_color": "&H00FFFFFF", "anim": "word-highlight", "hl": "&H00ED3A7C"},
    "cc-white-outline": {"font": "Anton", "size": 62, "color": "&H00FFFFFF", "outline": 8, "align": 2, "margin": 185, "anim": "pop"},
    "cc-black-halo":    {"font": "Anton", "size": 62, "color": "&H00000000", "outline": 7, "align": 2, "margin": 185, "outline_color": "&H00FFFFFF", "shadow": 0, "anim": "pop"},
    "cc-purple-bg":     {"font": "Montserrat ExtraBold", "size": 50, "color": "&H00FFFFFF", "outline": 12, "align": 2, "margin": 170, "box": True, "outline_color": "&H00ED3A7C", "anim": "word-highlight", "hl": "&H0000FFFF"},
    "cc-yellow-marker": {"font": "Montserrat ExtraBold", "size": 50, "color": "&H00000000", "outline": 12, "align": 2, "margin": 170, "box": True, "outline_color": "&H0000FFFF", "anim": "box-highlight"},
    "cc-blue-outline":  {"font": "Anton", "size": 62, "color": "&H00FF7828", "outline": 6, "align": 2, "margin": 185, "outline_color": "&H00201008", "anim": "bounce"},
    "cc-white-thin":    {"font": "Inter Bold", "size": 48, "color": "&H00FFFFFF", "outline": 2, "align": 2, "margin": 170, "anim": "reveal"},
    "cc-mint-pill":     {"font": "Montserrat ExtraBold", "size": 50, "color": "&H00BEFF6E", "outline": 12, "align": 2, "margin": 170, "box": True, "outline_color": "&H00000000", "anim": "word-highlight", "hl": "&H00FFFFFF"},
    "cc-pink-outline":  {"font": "Anton", "size": 62, "color": "&H00962DFF", "outline": 6, "align": 2, "margin": 185, "outline_color": "&H00FFFFFF", "shadow": 0, "anim": "pop-zoom"},
    "cc-green-outline": {"font": "Anton", "size": 62, "color": "&H005ADC28", "outline": 6, "align": 2, "margin": 185, "anim": "bounce"},
    "cc-sunset":        {"font": "Montserrat ExtraBold", "size": 58, "color": "&H0000FFFF", "outline": 5, "align": 2, "margin": 185, "outline_color": "&H000000FF", "anim": "gradient-sunset"},
    "cc-yellow-outline":{"font": "Anton", "size": 64, "color": "&H0000FFFF", "outline": 8, "align": 2, "margin": 185, "anim": "pop"},
    "cc-sky-glow":      {"font": "Anton", "size": 60, "color": "&H00FFC85A", "outline": 3, "align": 2, "margin": 185, "outline_color": "&H00FFFFFF", "shadow": 0, "anim": "glow"},
    # --- CapCut-inspired animation families (original ASS implementation) ---
    "cc-word-highlight":    {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "word-highlight", "hl": "&H0000FFFF"},
    "cc-dynamic-highlight": {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "dynamic-highlight", "hl": "&H0000FFFF"},
    "cc-box-highlight":     {"font": "Montserrat ExtraBold", "size": 52, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "box-highlight"},
    "cc-karaoke-fill":      {"font": "Montserrat ExtraBold", "size": 54, "color": "&H0000FFFF", "outline": 5, "align": 2, "margin": 180, "anim": "karaoke-fill"},
    "cc-pop":               {"font": "Anton", "size": 64, "color": "&H00FFFFFF", "outline": 6, "align": 2, "margin": 190, "anim": "pop"},
    "cc-pop-zoom":          {"font": "Anton", "size": 66, "color": "&H00FFFFFF", "outline": 6, "align": 5, "margin": 60, "anim": "pop-zoom"},
    "cc-bounce":            {"font": "Anton", "size": 62, "color": "&H00FFFFFF", "outline": 6, "align": 2, "margin": 200, "anim": "bounce"},
    "cc-reveal":            {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "reveal"},
    "cc-word-reveal":       {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "word-reveal"},
    "cc-typewriter":        {"font": "Inter Bold", "size": 50, "color": "&H00FFFFFF", "outline": 4, "align": 2, "margin": 175, "anim": "typewriter-cc"},
    "cc-glow":              {"font": "Anton", "size": 60, "color": "&H00FFFFFF", "outline": 3, "align": 2, "margin": 190, "outline_color": "&H00FFC85A", "shadow": 0, "anim": "glow"},
    "cc-flicker":           {"font": "Anton", "size": 62, "color": "&H0000FFFF", "outline": 6, "align": 2, "margin": 190, "anim": "flicker"},
    "cc-focus-zoom":        {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "focus-zoom", "hl": "&H0000FFFF"},
    "cc-dynamic":           {"font": "Anton", "size": 78, "color": "&H00FFFFFF", "outline": 7, "align": 5, "margin": 60, "anim": "dynamic"},
    "cc-color-pop":         {"font": "Montserrat ExtraBold", "size": 54, "color": "&H00FFFFFF", "outline": 5, "align": 2, "margin": 180, "anim": "color-pop"},
    # --- FUN pack: CapCut-template-inspired looks, original ASS code ---
    "fun-graffiti":      {"font": "Luckiest Guy", "size": 66, "color": "&H002828E8", "outline": 9, "align": 2, "margin": 190, "shadow": 5, "anim": "fun", "fun": "graffiti"},
    "fun-crown":         {"font": "Luckiest Guy", "size": 62, "color": "&H0000C8FF", "outline": 7, "align": 2, "margin": 190, "outline_color": "&H00143C6E", "shadow": 4, "anim": "fun", "fun": "crown"},
    "fun-neon-tube":     {"font": "Bebas Neue", "size": 74, "color": "&H00FFFFFF", "outline": 3, "align": 2, "margin": 190, "outline_color": "&H00F0E040", "shadow": 0, "anim": "fun", "fun": "neon-tube"},
    "fun-neon-green":    {"font": "Anton", "size": 62, "color": "&H006EFF3C", "outline": 3, "align": 2, "margin": 190, "outline_color": "&H0028C814", "shadow": 0, "anim": "fun", "fun": "neon-solid"},
    "fun-neon-red":      {"font": "Anton", "size": 62, "color": "&H003C3CFF", "outline": 3, "align": 2, "margin": 190, "outline_color": "&H001414C8", "shadow": 0, "anim": "fun", "fun": "neon-solid"},
    "fun-glow-serif":    {"font": "Playfair Display", "size": 58, "color": "&H00FFFFFF", "outline": 2, "align": 2, "margin": 190, "outline_color": "&H00E8D8B0", "shadow": 0, "anim": "fun", "fun": "glow-serif"},
    "fun-neon-stack":    {"font": "Anton", "size": 60, "color": "&H00FFFFFF", "outline": 3, "align": 5, "margin": 60, "shadow": 0, "anim": "fun", "fun": "neon-stack"},
    "fun-gothic":        {"font": "Playfair Display", "size": 60, "color": "&H00D060F0", "outline": 4, "align": 2, "margin": 190, "outline_color": "&H00501478", "shadow": 0, "anim": "fun", "fun": "gothic"},
    "fun-nastaliq-gold": {"font": "Noto Nastaliq Urdu", "size": 118, "color": "&H0000C8FF", "outline": 3, "align": 2, "margin": 200, "outline_color": "&H001478B4", "shadow": 0, "anim": "fun", "fun": "nastaliq"},
    "fun-handwritten":   {"font": "Playfair Display", "size": 56, "color": "&H00FFFFFF", "outline": 3, "align": 2, "margin": 190, "anim": "fun", "fun": "handwritten"},
    "fun-marker-yellow": {"font": "Montserrat ExtraBold", "size": 52, "color": "&H00000000", "outline": 13, "align": 2, "margin": 175, "box": True, "outline_color": "&H0000E8FF", "anim": "fun", "fun": "marker-swipe"},
    "fun-retro-poster":  {"font": "Anton", "size": 60, "color": "&H00FFFFFF", "outline": 5, "align": 5, "margin": 60, "anim": "fun", "fun": "retro"},
    "fun-meme-impact":   {"font": "Anton", "size": 64, "color": "&H00FFFFFF", "outline": 8, "align": 8, "margin": 90, "anim": "fun", "fun": "meme"},
    "fun-pixel-block":   {"font": "DejaVu Sans Mono", "size": 46, "color": "&H00FFFFFF", "outline": 12, "align": 2, "margin": 175, "box": True, "outline_color": "&H003C8C28", "anim": "fun", "fun": "pixel-block"},
    "fun-slime":         {"font": "Luckiest Guy", "size": 64, "color": "&H0040E83C", "outline": 7, "align": 2, "margin": 190, "outline_color": "&H0014640A", "shadow": 6, "anim": "fun", "fun": "slime"},
    "fun-gradient-fire": {"font": "Montserrat ExtraBold", "size": 60, "color": "&H0000D7FF", "outline": 5, "align": 2, "margin": 190, "outline_color": "&H00002896", "anim": "fun", "fun": "fire"},
    "fun-glitch":        {"font": "Anton", "size": 62, "color": "&H00FFFFFF", "outline": 5, "align": 5, "margin": 60, "anim": "fun", "fun": "glitch"},
    "fun-pop-bubble":    {"font": "Luckiest Guy", "size": 64, "color": "&H00962DFF", "outline": 8, "align": 2, "margin": 190, "outline_color": "&H00FFFFFF", "shadow": 3, "anim": "fun", "fun": "bubble"},
    "fun-3d-extrude":    {"font": "Anton", "size": 66, "color": "&H00008CFF", "outline": 5, "align": 5, "margin": 60, "shadow": 0, "anim": "fun", "fun": "extrude"},
    "fun-horror":        {"font": "Playfair Display", "size": 62, "color": "&H001414E8", "outline": 4, "align": 5, "margin": 60, "outline_color": "&H00000064", "shadow": 0, "anim": "fun", "fun": "horror"},
    "fun-marker-swipe":  {"font": "Montserrat ExtraBold", "size": 52, "color": "&H00FFFFFF", "outline": 13, "align": 2, "margin": 175, "box": True, "outline_color": "&H00962DFF", "anim": "fun", "fun": "marker-swipe"},
    "fun-brush-gold":    {"font": "Playfair Display", "size": 54, "color": "&H00141414", "outline": 13, "align": 2, "margin": 175, "box": True, "outline_color": "&H0000B8E8", "anim": "fun", "fun": "brush"},
    "fun-cinematic-gold":{"font": "Playfair Display", "size": 50, "color": "&H0050C8E8", "outline": 2, "align": 2, "margin": 150, "shadow": 2, "anim": "fun", "fun": "cinematic"},
    "fun-pixel-arcade":  {"font": "DejaVu Sans Mono", "size": 48, "color": "&H006EFF3C", "outline": 4, "align": 2, "margin": 185, "outline_color": "&H00003200", "shadow": 0, "anim": "fun", "fun": "arcade"},
    "fun-elegant-gold":  {"font": "Playfair Display", "size": 56, "color": "&H0050D0F0", "outline": 2, "align": 2, "margin": 190, "outline_color": "&H001478B4", "shadow": 0, "anim": "fun", "fun": "elegant"},
    # Owner special: Roman + Urdu Nastaliq mixed in ONE line (not in CapCut)
    "fun-roman-urdu":    {"font": "Montserrat ExtraBold", "size": 56, "color": "&H00FFFFFF", "outline": 6, "align": 2, "margin": 200, "anim": "fun", "fun": "roman-urdu"},
    # --- Template pack: CapCut video-template caption looks, original ASS ---
    "tpl-nastaliq-minimal": {"font": "Noto Nastaliq Urdu", "size": 112, "color": "&H00FFFFFF", "outline": 2, "align": 2, "margin": 280, "shadow": 1, "anim": "tpl", "tpl": "nastaliq-minimal"},
    "tpl-nastaliq-verse":   {"font": "Noto Nastaliq Urdu", "size": 124, "color": "&H00FFFFFF", "outline": 2, "align": 5, "margin": 60, "shadow": 1, "anim": "tpl", "tpl": "nastaliq-verse"},
    "tpl-roman-stack":      {"font": "Bebas Neue", "size": 64, "color": "&H00FFFFFF", "outline": 5, "align": 7, "margin": 60, "shadow": 2, "anim": "tpl", "tpl": "roman-stack"},
    "tpl-glow-bloom":       {"font": "Anton", "size": 112, "color": "&H00FFFFFF", "outline": 4, "align": 5, "margin": 60, "shadow": 0, "anim": "tpl", "tpl": "glow-bloom"},
}

ALIASES = {"karaoke": "cc-word-highlight", "bold": "cc-white-outline",
           "reveal": "cc-reveal", "tiktok": "cc-box-highlight",
           "classic": "minimal"}
STYLES = list(ALIASES) + [s for s in CAPTION_STYLES if s not in ALIASES]

def _ass_time(t):
    t = max(0.0, float(t))
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _chunks(words, n=4):
    out, cur = [], []
    for wd in words:
        cur.append(wd)
        if len(cur) >= n or str(wd["word"]).endswith((".", "!", "?")):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _lerp_color(c1, c2, t):
    return "&H00" + "".join(f"{round(a + (b - a) * t):02X}" for a, b in zip(c1, c2))


def _build_ass_text(words, style, w, h):
    st = CAPTION_STYLES.get(style, CAPTION_STYLES["karaoke-bold"])
    border = 3 if st.get("box") else 1
    back = st.get("back", "&H90000000" if st.get("box") else "&H00000000")
    primary = st["color"]
    secondary = "&H00FFFFFF" if style in ("karaoke-sweep",) or st.get("anim") == "karaoke-fill" else st["color"]
    outline_color = st.get("outline_color", "&H00000000")
    shadow = st.get("shadow", 1)
    head = (
        f"[Script Info]\nPlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV\n"
        f"Style: Cap,{st['font']},{st['size']},{primary},{secondary},"
        f"{outline_color},{back},-1,{border},{st['outline']},{shadow},{st['align']},60,60,"
        f"{st['margin']}\n"
        f"Style: CapBox,{st['font']},{st['size']},&H00000000,&H00000000,"
        f"&H0000FFFF,&H00000000,-1,3,9,0,{st['align']},60,60,{st['margin']}\n"
        "\n[Events]\nFormat: Layer, Start, End, Style, Text\n"
    )
    lines = []

    def add(start, end, text, layer=0):
        if end > start:
            lines.append(f"Dialogue: {layer},{_ass_time(start)},{_ass_time(end)},Cap,{text}")

    cx, cy = w // 2, h - st["margin"] - 40
    if style == "word-pop":
        for wd in words:
            add(wd["start"], max(wd["end"], wd["start"] + 0.28),
                r"{\an5\pos(%d,%d)\fscx40\fscy40\t(0,110,\fscx118\fscy118)"
                r"\t(110,200,\fscx100\fscy100)}%s" % (w // 2, h // 2, str(wd["word"]).upper()))
    elif style == "karaoke-sweep":
        for ch in _chunks(words):
            text = "".join(
                r"{\kf%d}%s " % (max(8, int((x["end"] - x["start"]) * 100)),
                                 str(x["word"]).upper()) for x in ch
            )
            add(ch[0]["start"], ch[-1]["end"] + 0.15, text.strip())
    elif style == "typewriter":
        for ch in _chunks(words, 5):
            full = " ".join(str(x["word"]) for x in ch)
            t0, t1 = ch[0]["start"], ch[-1]["end"]
            for i in range(1, len(full) + 1):
                add(t0 + (t1 - t0) * (i - 1) / len(full),
                    t0 + (t1 - t0) * i / len(full) + 0.02, full[:i])
    elif style == "gradient":
        pink, purple = (0x66, 0x52, 0xF2), (0xFF, 0x5C, 0x9B)
        for ch in _chunks(words):
            text = " ".join(str(x["word"]).upper() for x in ch)
            n = max(1, len(text) - 1)
            colored = "".join(
                (r"{\c%s}%s" % (_lerp_color(pink, purple, i / n), c)) if c != " " else " "
                for i, c in enumerate(text)
            )
            add(ch[0]["start"], ch[-1]["end"] + 0.12, r"{\fad(90,90)}" + colored)
    elif st.get("anim"):
        anim, hl = st["anim"], st.get("hl", "&H0000FFFF")
        vivid = ["&H0000FFFF", "&H00962DFF", "&H00BEFF6E", "&H00FFC85A", "&H00008CFF"]
        if anim == "dynamic":
            for i, wd in enumerate(words):
                add(wd["start"], max(wd["end"], wd["start"] + 0.30),
                    r"{\an5\pos(%d,%d)\c%s\fscx50\fscy50\t(0,100,\fscx120\fscy120)"
                    r"\t(100,190,\fscx100\fscy100)}%s"
                    % (w // 2, h // 2, vivid[i % len(vivid)], str(wd["word"]).upper()))
        elif anim == "typewriter-cc":
            for ch in _chunks(words, 5):
                full = " ".join(str(x["word"]) for x in ch)
                t0, t1 = ch[0]["start"], ch[-1]["end"]
                for i in range(1, len(full) + 1):
                    add(t0 + (t1 - t0) * (i - 1) / len(full),
                        t0 + (t1 - t0) * i / len(full) + 0.02, r"{\q2}" + full[:i] + "|")
        elif anim == "gradient-sunset":
            yel, org = (0x00, 0xFF, 0xFF), (0x00, 0x8C, 0xFF)
            for ch in _chunks(words):
                text = " ".join(str(x["word"]).upper() for x in ch)
                n = max(1, len(text) - 1)
                colored = "".join(
                    (r"{\c%s}%s" % (_lerp_color(yel, org, i / n), c)) if c != " " else " "
                    for i, c in enumerate(text))
                add(ch[0]["start"], ch[-1]["end"] + 0.12, r"{\fad(90,90)}" + colored)
        elif anim in ("word-highlight", "dynamic-highlight", "box-highlight",
                      "focus-zoom", "color-pop", "word-reveal"):
            for ch in _chunks(words):
                chunk_end = ch[-1]["end"] + 0.12
                for i, x in enumerate(ch):
                    t0 = x["start"]
                    t1 = ch[i + 1]["start"] if i + 1 < len(ch) else chunk_end
                    parts = []
                    for j, y in enumerate(ch):
                        wd = str(y["word"]).upper()
                        if anim == "word-reveal" and j > i:
                            continue
                        if j == i:
                            if anim == "word-highlight":
                                parts.append(r"{\c%s}%s{\r}" % (hl, wd))
                            elif anim == "dynamic-highlight":
                                parts.append(r"{\c%s\fscx125\fscy125}%s{\r}" % (hl, wd))
                            elif anim == "box-highlight":
                                parts.append(r"{\rCapBox}%s{\r}" % wd)
                            elif anim == "focus-zoom":
                                parts.append(r"{\c%s\fscx135\fscy135}%s{\r}" % (hl, wd))
                            elif anim == "color-pop":
                                parts.append(r"{\c%s\fscx118\fscy118}%s{\r}"
                                             % (vivid[j % len(vivid)], wd))
                            else:
                                parts.append(r"{\c%s}%s{\r}" % (hl, wd))
                        elif anim == "focus-zoom":
                            parts.append(r"{\alpha&H70&}%s{\r}" % wd)
                        else:
                            parts.append(wd)
                    add(t0, t1, " ".join(parts))

        elif anim == "tpl":
            tpl = st.get("tpl", "")
            urdu_map = {"mohabbat": "محبت", "dil": "دل", "ishq": "عشق", "zindagi": "زندگی",
                        "duniya": "دنیا", "raat": "رات", "din": "دن", "chand": "چاند",
                        "sitaray": "ستارے", "khushi": "خوشی", "gham": "غم", "yaad": "یاد",
                        "safar": "سفر", "manzil": "منزل", "umeed": "امید", "khwab": "خواب",
                        "ankhein": "آنکھیں", "baatein": "باتیں", "lamha": "لمحہ", "waqt": "وقت",
                        "pyar": "پیار", "dard": "درد", "aansoo": "آنسو", "muskaan": "مسکان",
                        "rooh": "روح", "qismat": "قسمت", "naseeb": "نصیب", "dua": "دعا",
                        "sukoon": "سکون", "junoon": "جنون", "saans": "سانس", "awaaz": "آواز",
                        "hai": "ہے", "mein": "میں", "se": "سے", "ka": "کا", "ki": "کی",
                        "aur": "اور", "bhi": "بھی", "nahi": "نہیں", "kya": "کیا", "yeh": "یہ"}
            def to_urdu(chunk):
                return " ".join(urdu_map.get(str(x["word"]).strip(".,!?").lower(),
                                             str(x["word"])) for x in chunk)
            chunks = _chunks(words)
            if tpl == "nastaliq-minimal":
                # one Nastaliq line at a time, minimal white, slow fade, lower-third
                for ch in chunks:
                    add(ch[0]["start"], ch[-1]["end"] + 0.25,
                        r"{\an2\pos(%d,%d)\fad(280,240)\blur1\bord2\3c&H00000000&}"
                        % (w // 2, int(h * 0.78)) + to_urdu(ch))
            elif tpl == "nastaliq-verse":
                # verse stack (up to 4 lines); cyan pill highlight moves line by line
                for i, ch in enumerate(chunks):
                    t0 = ch[0]["start"]
                    t1 = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else ch[-1]["end"] + 0.3
                    lo = max(0, min(i - 1, len(chunks) - 4))
                    window = chunks[lo:lo + 4]
                    lines_out = []
                    for j, wc in enumerate(window):
                        if lo + j == i:
                            lines_out.append(
                                r"{\rCapBox\fnNoto Nastaliq Urdu\fs112\3c&H00F0E040&\bord5\blur1}"
                                + to_urdu(wc) + r"{\r}")
                        else:
                            lines_out.append(r"{\fs124\alpha&H25&\bord3\3c&H00000000&}" + to_urdu(wc) + r"{\r}")
                    add(t0, t1, r"{\an5\pos(%d,%d)\fad(120,0)}" % (w // 2, int(h * 0.62))
                        + (r"\N{\fs30} \N{\r}").join(lines_out))
            elif tpl == "roman-stack":
                # condensed caps stack top-left, lines accumulate (reset every 4),
                # key words (longest / 6+ letters) rendered larger in yellow
                for i, ch in enumerate(chunks):
                    t0 = ch[0]["start"]
                    t1 = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else ch[-1]["end"] + 0.3
                    base = (i // 4) * 4
                    lines_out = []
                    for wc in chunks[base:i + 1]:
                        raw = [str(x["word"]).strip(".,!?").upper() for x in wc]
                        key = max(raw, key=len) if raw else ""
                        parts = []
                        for wd in raw:
                            if wd == key and len(wd) >= 5:
                                parts.append(r"{\fs92\c&H0000FFFF&}%s{\r}" % wd)
                            else:
                                parts.append(r"{\fs64}%s{\r}" % wd)
                        lines_out.append(" ".join(parts))
                    add(t0, t1, r"{\an7\pos(56,110)\fad(90,0)\fsp2}"
                        + (r"\N{\fs30} \N{\r}").join(lines_out))
            elif tpl == "glow-bloom":
                # bold words, multicolor per-word pop with soft glow bloom behind
                for i, wd in enumerate(words):
                    col = vivid[i % len(vivid)]
                    t0, t1 = wd["start"], max(wd["end"], wd["start"] + 0.34)
                    txt = str(wd["word"]).upper()
                    add(t0, t1, r"{\an5\pos(%d,%d)\c%s\alpha&H30&\bord14\blur16\fscx60\fscy60"
                                r"\t(0,130,\fscx122\fscy122)\t(130,260,\fscx100\fscy100)}%s"
                        % (w // 2, h // 2, col, txt), layer=0)
                    add(t0, t1, r"{\an5\pos(%d,%d)\c%s\bord4\3c&H00000000&\blur1\fscx60\fscy60"
                                r"\t(0,130,\fscx122\fscy122)\t(130,260,\fscx100\fscy100)}%s"
                        % (w // 2, h // 2, col, txt), layer=1)
            else:
                for ch in chunks:
                    add(ch[0]["start"], ch[-1]["end"] + 0.12,
                        " ".join(str(x["word"]).upper() for x in ch))
        elif anim == "fun":
            fun = st.get("fun", "")
            urdu_map = {"mohabbat": "محبت", "dil": "دل", "ishq": "عشق", "zindagi": "زندگی",
                        "duniya": "دنیا", "raat": "رات", "din": "دن", "chand": "چاند",
                        "sitaray": "ستارے", "khushi": "خوشی", "gham": "غم", "yaad": "یاد",
                        "safar": "سفر", "manzil": "منزل", "umeed": "امید", "khwab": "خواب",
                        "ankhein": "آنکھیں", "baatein": "باتیں", "lamha": "لمحہ", "waqt": "وقت",
                        "pyar": "پیار", "dard": "درد", "aansoo": "آنسو", "muskaan": "مسکان",
                        "rooh": "روح", "qismat": "قسمت", "naseeb": "نصیب", "dua": "دعا",
                        "sukoon": "سکون", "junoon": "جنون", "saans": "سانس", "awaaz": "آواز"}
            for ch in _chunks(words):
                t0, t1 = ch[0]["start"], ch[-1]["end"] + 0.15
                raw = [str(x["word"]) for x in ch]
                text = " ".join(x.upper() for x in raw)
                if fun == "graffiti":
                    add(t0, t1, r"{\frz-3\fscx50\fscy50\t(0,130,\fscx115\fscy115)\t(130,240,\fscx100\fscy100)}" + text)
                elif fun == "crown":
                    add(t0, t1, r"{\fad(80,80)\fscx60\fscy60\t(0,150,\fscx108\fscy108)\t(150,260,\fscx100\fscy100)}♛ " + text + " ♛")
                elif fun == "neon-tube":
                    add(t0, t1, r"{\1a&HFF&\bord3\blur3\fsp4\t(0,300,\blur6)\t(300,600,\blur3)}" + text)
                elif fun == "neon-solid":
                    add(t0, t1, r"{\blur4\bord3\t(0,250,\blur9)\t(250,500,\blur4)\t(500,750,\blur9)}" + text)
                elif fun == "glow-serif":
                    add(t0, t1, r"{\fad(200,150)\blur4\bord2\t(0,400,\blur8)}" + " ".join(raw))
                elif fun == "neon-stack":
                    cols = ["&H00FFFFFF", "&H00F0E040", "&H00962DFF", "&H006EFF3C"]
                    stacked = r"\N".join(
                        r"{\c%s\blur4\bord3}%s" % (cols[i % 4], x.upper())
                        for i, x in enumerate(raw))
                    add(t0, t1, r"{\an5\pos(%d,%d)\fad(80,80)}" % (w // 2, h // 2) + stacked)
                elif fun == "gothic":
                    add(t0, t1, r"{\fad(150,120)\blur4\bord4\fsp3\t(0,350,\blur8)}" + text)
                elif fun == "nastaliq":
                    add(t0, t1, r"{\fad(150,120)\blur3\bord3\t(0,350,\blur7)}" + " ".join(raw))
                elif fun == "handwritten":
                    for i, x in enumerate(ch):
                        seg = " ".join(raw[:i + 1])
                        add(x["start"], t1 if i == len(ch) - 1 else ch[i + 1]["start"],
                            r"{\i1\fad(120,0)}" + seg)
                elif fun == "marker-swipe":
                    add(t0, t1, r"{\an2\move(%d,%d,%d,%d,0,220)\frz-1}" % (cx - 160, cy, cx, cy) + text)
                elif fun == "retro":
                    fonts = ["Anton", "Playfair Display", "Montserrat ExtraBold", "Bebas Neue"]
                    cols = ["&H0000D7FF", "&H00FFFFFF", "&H00962DFF", "&H00F0E040"]
                    parts = [r"{\fn%s\c%s\fs%d\frz%d}%s{\r}" % (fonts[i % 4], cols[i % 4],
                             st["size"] + (14 if i % 2 else 0), -3 if i % 2 else 2, x.upper())
                             for i, x in enumerate(raw)]
                    add(t0, t1, r"{\an5\pos(%d,%d)\fad(60,60)}" % (w // 2, h // 2) + " ".join(parts))
                elif fun == "meme":
                    add(t0, t1, r"{\an8\pos(%d,%d)\fscx160\fscy160\t(0,90,\fscx100\fscy100)}"
                        % (w // 2, 90) + text)
                elif fun == "pixel-block":
                    add(t0, t1, r"{\fsp5}" + text)
                elif fun == "slime":
                    add(t0, t1, r"{\xshad0\yshad8\4c&H0014640A&\frz-2\t(0,180,\frz2)\t(180,360,\frz-2)\t(360,540,\frz0)}" + text)
                elif fun == "fire":
                    yel, red = (0x00, 0xFF, 0xFF), (0x00, 0x00, 0xFF)
                    n = max(1, len(text) - 1)
                    colored = "".join((r"{\c%s}%s" % (_lerp_color(yel, red, i / n), c))
                                      if c != " " else " " for i, c in enumerate(text))
                    add(t0, t1, r"{\blur2\bord5\fad(60,60)}" + colored)
                elif fun == "glitch":
                    base = r"{\an5\pos(%d,%d)}" % (w // 2, h // 2)
                    add(t0, t1, r"{\an5\pos(%d,%d)\c&H000000FF&\alpha&H40&}" % (w // 2 - 5, h // 2) + text, layer=0)
                    add(t0, t1, r"{\an5\pos(%d,%d)\c&H00FFFF00&\alpha&H40&}" % (w // 2 + 5, h // 2) + text, layer=1)
                    add(t0, t1, base + r"{\frz-1\t(0,60,\frz1)\t(60,120,\frz-1)\t(120,200,\frz0)}" + text, layer=2)
                elif fun == "bubble":
                    add(t0, t1, r"{\fscx55\fscy55\t(0,140,\fscx118\fscy118)\t(140,260,\fscx96\fscy96)"
                                r"\t(260,380,\fscx104\fscy104)\t(380,500,\fscx100\fscy100)}" + text)
                elif fun == "extrude":
                    for i, off in enumerate((12, 8, 4)):
                        add(t0, t1, r"{\an5\pos(%d,%d)\c&H00003278&\bord5}"
                            % (w // 2 + off, h // 2 + off) + text, layer=i)
                    add(t0, t1, r"{\an5\pos(%d,%d)\fad(50,50)}" % (w // 2, h // 2) + text, layer=3)
                elif fun == "horror":
                    add(t0, t1, r"{\an5\pos(%d,%d)\blur4\bord4\frz-2\t(0,70,\frz2)\t(70,140,\frz-2)"
                                r"\t(140,210,\frz1)\t(210,300,\frz0)}" % (w // 2, h // 2) + text)
                elif fun == "brush":
                    add(t0, t1, r"{\i1\frz-1\fad(100,80)}" + " ".join(raw))
                elif fun == "cinematic":
                    add(t0, t1, r"{\fad(300,250)\fsp9}" + text)
                elif fun == "arcade":
                    add(t0, t1, r"{\fsp4\blur3\bord4\t(0,90,\alpha&H50&)\t(90,180,\alpha&H00&)}" + text)
                elif fun == "elegant":
                    add(t0, t1, r"{\fad(250,200)\blur3\bord2\fsp2}" + " ".join(raw))
                elif fun == "roman-urdu":
                    # one line, word-by-word pop; Urdu-script words (or known
                    # Roman-Urdu words) render in gold Nastaliq, rest Roman bold
                    for i, x in enumerate(ch):
                        t_i = x["start"]
                        t_n = ch[i + 1]["start"] if i + 1 < len(ch) else t1
                        parts = []
                        for j, y in enumerate(raw):
                            key = y.strip(".,!?").lower()
                            is_urdu = any("\u0600" <= c <= "\u06ff" for c in y) or key in urdu_map
                            shown = urdu_map.get(key, y) if key in urdu_map else y
                            pop = r"\fscx125\fscy125" if j == i else ""
                            if is_urdu:
                                parts.append(r"{\fnNoto Nastaliq Urdu\c&H0000C8FF&\3c&H001478B4&\bord3\blur2\fs118%s}%s{\r}"
                                             % (pop, shown))
                            else:
                                parts.append(r"{\fnMontserrat ExtraBold\c&H00FFFFFF&\bord6%s}%s{\r}"
                                             % (pop, y.upper()))
                        add(t_i, t_n, " ".join(parts))
                else:
                    add(t0, t1, text)
        elif anim == "karaoke-fill":
            for ch in _chunks(words):
                text = "".join(
                    r"{\kf%d}%s " % (max(8, int((x["end"] - x["start"]) * 100)),
                                      str(x["word"]).upper()) for x in ch)
                add(ch[0]["start"], ch[-1]["end"] + 0.15, text.strip())
        else:  # chunk-level animations
            for ch in _chunks(words):
                text = " ".join(str(x["word"]).upper() for x in ch)
                t0, t1 = ch[0]["start"], ch[-1]["end"] + 0.12
                if anim == "pop":
                    text = (r"{\fscx55\fscy55\t(0,120,\fscx112\fscy112)"
                            r"\t(120,220,\fscx100\fscy100)}") + text
                elif anim == "pop-zoom":
                    text = (r"{\an5\pos(%d,%d)\fad(60,60)\fscx35\fscy35"
                            r"\t(0,160,\fscx125\fscy125)\t(160,280,\fscx100\fscy100)}"
                            % (w // 2, h // 2)) + text
                elif anim == "bounce":
                    text = (r"{\an2\move(%d,%d,%d,%d,0,300)\fscx75\fscy75"
                            r"\t(0,200,\fscx110\fscy110)\t(200,340,\fscx100\fscy100)}"
                            % (cx, cy + 150, cx, cy)) + text
                elif anim == "reveal":
                    text = (r"{\fad(200,120)\move(%d,%d,%d,%d,0,280)}"
                            % (cx, cy + 70, cx, cy)) + text
                elif anim == "glow":
                    text = (r"{\blur5\bord4\t(0,350,\blur11)\t(350,700,\blur5)}") + text
                elif anim == "flicker":
                    text = (r"{\t(0,80,\alpha&H60&)\t(80,160,\alpha&H00&)"
                            r"\t(160,240,\alpha&H50&)\t(240,340,\alpha&H00&)}") + text
                add(t0, t1, text)
    else:
        for ch in _chunks(words):
            text = " ".join(str(x["word"]).upper() for x in ch)
            t0, t1 = ch[0]["start"], ch[-1]["end"] + 0.12
            if style == "bounce-in":
                text = (r"{\an2\move(%d,%d,%d,%d,0,260)\fscx70\fscy70"
                        r"\t(0,180,\fscx112\fscy112)\t(180,300,\fscx100\fscy100)}"
                        % (cx, cy + 130, cx, cy)) + text
            elif style == "neon-glow":
                text = r"{\blur6\bord2\3c&H00FFFF00&\t(0,300,\blur10)\t(300,600,\blur5)}" + text
            elif style == "outline-stroke":
                text = r"{\bord7\3c&H00FFFFFF&\shad0}" + text
            elif style == "shake-keywords":
                parts = []
                for x in ch:
                    wd = str(x["word"]).upper()
                    if len(wd.strip(".,!?")) >= 6:
                        parts.append(r"{\c&H0000D7FF&\frz-4\t(0,70,\frz4)\t(70,140,\frz-4)\t(140,210,\frz0)}"
                                     + wd + r"{\r}")
                    else:
                        parts.append(wd)
                text = " ".join(parts)
            elif style == "fade-slide":
                text = (r"{\an2\fad(160,160)\move(%d,%d,%d,%d,0,300)}"
                        % (cx - 90, cy, cx, cy)) + text
            elif style == "star-accent":
                parts = []
                for x in ch:
                    wd = str(x["word"]).upper()
                    if len(wd.strip(".,!?")) >= 6:
                        parts.append(r"{\c&H0000D7FF&}★ " + wd + r" ★{\r}")
                    else:
                        parts.append(wd)
                text = " ".join(parts)
            add(t0, t1, text)
    return head + "\n".join(lines) + "\n"

def build_ass(words, style, W=1080, H=1920):
    style = ALIASES.get(style, style)
    if style not in CAPTION_STYLES:
        raise ValueError(f"unknown style {style!r}; run --list-styles ({len(STYLES)} styles)")
    clean = []
    for i, w in enumerate(words):
        if not isinstance(w, dict) or not {"word", "start", "end"} <= set(w):
            raise ValueError(f"word {i} must be {{word,start,end}}, got {w!r}")
        try:
            st, en = float(w["start"]), float(w["end"])
        except (TypeError, ValueError):
            raise ValueError(f"word {i} start/end must be numbers: {w!r}")
        if en < st:
            raise ValueError(f"word {i} end ({en}) before start ({st}): {w!r}")
        txt = str(w["word"]).replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()
        if txt:
            clean.append({"word": txt, "start": st, "end": max(en, st + 0.05)})
    if not clean:
        raise ValueError("no words to caption (empty words list)")
    return _build_ass_text(clean, style, W, H)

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
    ap.add_argument("--style", default="karaoke", choices=STYLES, help="one of 80 styles, see --list-styles")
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
