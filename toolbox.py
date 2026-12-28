#!/usr/bin/env python3
"""Bantu Editor toolbox — optional external-tool helpers.
Timeline JSON may carry optional keys; engine.py render is unchanged without them:
  "stems": "demucs"            -> separate song into vocals/no_vocals before render
  "silence_cut": true          -> auto-editor pass on source clip
  "reference_cuts": "ref.mp4"  -> PySceneDetect cut list for matching pacing
CLI: toolbox.py map | demucs <in.wav> <outdir> | silence <in.mp4> <out.mp4> | cuts <in.mp4>
"""
import os, subprocess, sys
VT = os.environ.get("BANTU_EDITOR_TOOLS") or os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))
TOOLS = {  # job -> tool (see README tool map)
 "stems": "demucs-venv/bin/demucs (alt: audio-separator in venv)",
 "silence_cut": "tools-venv/bin/auto-editor",
 "scene_cuts": "venv/bin/scenedetect",
 "word_timings": "venv faster-whisper / whisperx-venv",
 "download": "venv/bin/yt-dlp",
 "sfx": "openverse_sfx.py + earshot-venv + real-sfx/",
 "motion_graphics": "hyperframes/ (HTML) | remotion/ (React) | gsap/ + custom-skills/gsap",
 "3d": "threejs/ + custom-skills/threejs | blender headless",
 "math_anim": "anim-venv manim (no LaTeX)",
 "subtitles_translate_dub": "VideoLingo/ + videolingo-venv (LLM key needed for translation)",
 "auto_shorts": "MoneyPrinterTurbo/ | ShortGPT/ (LLM+stock keys for full auto; Edge TTS free)",
 "conversational_edit": "video-use/ | ai-video-editor/ (faster-whisper transcript workaround, no ElevenLabs key)",
 "style_animation": "optional external animation tools (see README)",
 "gui_only": "scarlet (Tauri desktop, headless parts built) | davinci-resolve-mcp (needs Resolve Studio GUI)",
}
def _run(exe, args, inp=None):
    if not os.path.exists(exe):
        sys.exit(f"ERROR: tool not installed: {exe} (see README tool map)")
    if inp and not os.path.exists(os.path.expanduser(inp)):
        sys.exit(f"ERROR: input file not found: {inp}")
    r = subprocess.run([exe]+args)
    if r.returncode != 0:
        sys.exit(f"ERROR: {os.path.basename(exe)} failed (exit {r.returncode})")
def demucs(inp, outdir):
    _run(f"{VT}/demucs-venv/bin/demucs",
         ["-d","cpu","--two-stems=vocals","-o",outdir,os.path.expanduser(inp)], inp)
def silence(inp,out):
    _run(f"{VT}/tools-venv/bin/auto-editor",
         [os.path.expanduser(inp),"--edit","audio:threshold=0.04",
          "-o",os.path.expanduser(out)], inp)
def cuts(inp):
    _run(f"{VT}/venv/bin/scenedetect",
         ["-i",os.path.expanduser(inp),"detect-content","list-scenes"], inp)
USAGE = "usage: toolbox.py map | demucs <in.wav> <outdir> | silence <in.mp4> <out.mp4> | cuts <in.mp4>"
if __name__=="__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Bantu Editor toolbox helpers.")
    ap.add_argument("cmd", choices=["map","demucs","silence","cuts"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    need = {"map":0, "demucs":2, "silence":2, "cuts":1}[a.cmd]
    if len(a.args) != need:
        ap.error(f"{a.cmd} needs {need} argument(s)\n{USAGE}")
    {"demucs":lambda:demucs(a.args[0],a.args[1]),
     "silence":lambda:silence(a.args[0],a.args[1]),
     "cuts":lambda:cuts(a.args[0]),
     "map":lambda:print("\n".join(f"{k}: {v}" for k,v in TOOLS.items()))}[a.cmd]()
