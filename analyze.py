#!/usr/bin/env python3
"""Bantu Editor — analyze a video BEFORE editing it (never edit blind).

Step 1 of the closed loop: analyze -> plan -> validate -> render -> report.
Probes the file, finds scene cuts and silences, extracts keyframes to look
at, and optionally transcribes speech with word timings. Output is JSON
(plus frame JPGs) so a human or an AI agent can write an edit plan from
evidence, not guesswork.

Usage:
  analyze.py in.mp4                      # JSON report to stdout
  analyze.py in.mp4 --frames frames/     # also extract 6 keyframes
  analyze.py in.mp4 --transcribe         # + word timings (faster-whisper)
  analyze.py in.mp4 --out analysis.json
"""
import argparse, json, os, re, subprocess, sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
             "-of", "json", path])
    if r.returncode != 0:
        sys.exit(f"ERROR: ffprobe failed for {path}: {r.stderr.strip()[:300]}")
    data = json.loads(r.stdout)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    fps = 0.0
    if v.get("avg_frame_rate") and "/" in v["avg_frame_rate"]:
        num, den = v["avg_frame_rate"].split("/")
        fps = round(float(num) / float(den), 3) if float(den) else 0.0
    return {
        "duration": round(float(data["format"].get("duration", 0)), 3),
        "width": v.get("width"), "height": v.get("height"), "fps": fps,
        "video_codec": v.get("codec_name"),
        "has_audio": a is not None,
        "audio_codec": a.get("codec_name") if a else None,
        "audio_channels": a.get("channels") if a else None,
    }


def scene_cuts(path, threshold=0.30, max_cuts=60):
    """Scene-cut timestamps via ffmpeg scdet (select=gt(scene) is broken
    on some ffmpeg builds and silently returns nothing)."""
    r = run(["ffmpeg", "-i", path, "-filter:v", f"scdet=t={threshold}",
             "-f", "null", "-"])
    cuts = [round(float(x), 3)
            for x in re.findall(r"lavfi\.scd\.time: ([\d.]+)", r.stderr)]
    return cuts[:max_cuts]


def silences(path, thresh_db=-35, min_sil=0.6):
    r = run(["ffmpeg", "-i", path, "-af",
             f"silencedetect=noise={thresh_db}dB:d={min_sil}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    out = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        out.append({"start": round(s, 3), "end": round(e, 3) if e else None})
    return out


def volume(path):
    r = run(["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"])
    mean = re.search(r"mean_volume: ([-\d.]+) dB", r.stderr)
    mx = re.search(r"max_volume: ([-\d.]+) dB", r.stderr)
    return {"mean_db": float(mean.group(1)) if mean else None,
            "max_db": float(mx.group(1)) if mx else None}


def extract_frames(path, out_dir, duration, count=6):
    os.makedirs(out_dir, exist_ok=True)
    frames = []
    for i in range(count):
        t = duration * (i + 0.5) / count if duration else 0
        f = os.path.join(out_dir, f"frame_{i:02d}_{int(t * 1000)}ms.jpg")
        r = run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", path,
                 "-frames:v", "1", "-vf", "scale=720:-2", f])
        if r.returncode == 0 and os.path.exists(f):
            frames.append({"t": round(t, 3), "path": f})
    return frames


def transcribe(path, model="small", language=None):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {"error": "faster-whisper not installed in this python; "
                         "pip install faster-whisper (see requirements.txt)"}
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, info = m.transcribe(path, word_timestamps=True, language=language)
    words = [{"word": w.word.strip(), "start": round(w.start, 3),
              "end": round(w.end, 3),
              "confidence": round(getattr(w, "probability", 0) or 0, 3)}
             for s in segs for w in (s.words or []) if w.word.strip()]
    low = [w for w in words if w["confidence"] < 0.5]
    return {"language": info.language, "words": words,
            "low_confidence_words": low,
            "note": "verify low-confidence words on frames before captioning"}


def main():
    ap = argparse.ArgumentParser(description="Analyze a video before editing: probe, scene cuts, silences, volume, keyframes, optional transcript.")
    ap.add_argument("input")
    ap.add_argument("--frames", help="directory to extract keyframes into")
    ap.add_argument("--frame-count", type=int, default=6)
    ap.add_argument("--transcribe", action="store_true",
                    help="word-timed transcript via faster-whisper (optional dep)")
    ap.add_argument("--model", default="small",
                    choices=["tiny", "base", "small", "medium", "large-v3-turbo"])
    ap.add_argument("--language", help="transcript language hint, e.g. en, ur")
    ap.add_argument("--out", help="write JSON here instead of stdout")
    a = ap.parse_args()
    if not os.path.exists(a.input):
        ap.error(f"input not found: {a.input}")
    info = probe(a.input)
    report = {"file": os.path.basename(a.input), **info,
              "scene_cuts": scene_cuts(a.input),
              "silences": silences(a.input) if info["has_audio"] else [],
              "volume": volume(a.input) if info["has_audio"] else None,
              "next_steps": [
                  "1. LOOK at the keyframes + read the transcript",
                  "2. PLAN: write EDIT-PLAN.md, every tool justified by a timestamped moment",
                  "3. VALIDATE: pro_edit.py --dry-run (profile-forbidden steps are skipped with reason)",
                  "4. RENDER: pro_edit.py with only justified opt-ins + --reason each",
                  "5. REPORT: frame-check output vs plan, read the used/skipped report",
              ]}
    if a.frames:
        report["frames"] = extract_frames(a.input, a.frames,
                                          info["duration"], a.frame_count)
    if a.transcribe:
        report["transcript"] = transcribe(a.input, a.model, a.language)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text + "\n")
        print(f"Analysis written: {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
