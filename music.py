"""Bantu Editor music generation: optional GPU engines (not wired yet)
with a local fallback (music bed + Kokoro voice). Without a GPU,
generate_song() uses the local fallback and says so.
CLI: music.py [--list] | music.py --lyrics-file L.txt --out song.mp3
"""
import os, subprocess, json
_HERE=os.path.dirname(os.path.abspath(__file__))
MUSIC_TOOLS=os.environ.get("BANTU_MUSIC_TOOLS") or os.path.join(
    os.path.dirname(_HERE),"music-tools")
TOOLS={"ace-step":f"{MUSIC_TOOLS}/ACE-Step-1.5","yue":f"{MUSIC_TOOLS}/YuE",
"the-muser":f"{MUSIC_TOOLS}/the-muser","ace-step-ui":f"{MUSIC_TOOLS}/ace-step-ui",
"yue2-studio":f"{MUSIC_TOOLS}/YuE2-Studio","sonora-studio":f"{MUSIC_TOOLS}/sonora-studio"}
def available():
    try:
        import torch
        gpu = bool(torch.cuda.is_available())
    except Exception:
        gpu = False  # torch missing (system python) must not crash --list
    return {k:{"installed":os.path.isdir(v),"gpu_ready":gpu} for k,v in TOOLS.items()}
def generate_song(lyrics, style="sufi devotional, male vocal, harmonium, tabla", out="song.mp3", engine="auto"):
    """GPU engine if available else local bed+Kokoro. Returns path."""
    if engine not in ("auto","ace-step","yue","local"):
        raise ValueError(f"unknown engine {engine!r} (auto|ace-step|yue|local)")
    gpu=False
    try:
        import torch
        gpu=bool(torch.cuda.is_available())
    except Exception:
        pass
    if engine in ("ace-step","yue") or (engine=="auto" and gpu):
        # Honest: GPU pipeline is a hook only, never silently pretend it ran.
        print(f"NOTE: {engine} GPU pipeline not wired yet "
              f"(gpu_available={gpu}) — using local bed+Kokoro fallback")
    # local fallback
    lines=[l.strip() for l in (lyrics or "").strip().splitlines() if l.strip()]
    if not lines:
        raise ValueError("lyrics is empty — nothing to sing")
    script=os.environ.get("BANTU_MUSIC_BED_DIR") or os.path.join(_HERE,"music-bed")
    bed=os.path.join(script,"bed.wav")
    if not os.path.exists(bed):
        raise FileNotFoundError(
            f"fallback music bed not found: {bed} "
            "(local fallback needs bed.wav in $BANTU_MUSIC_BED_DIR; GPU engines not wired)")
    kokoro_py=os.environ.get("BANTU_KOKORO_PYTHON") or os.path.join(
        os.path.dirname(_HERE),"tools-venv","bin","python")
    if not os.path.exists(kokoro_py):
        raise FileNotFoundError(f"Kokoro python not found: {kokoro_py} (set BANTU_KOKORO_PYTHON)")
    subprocess.run([kokoro_py,"-c",f"""
from kokoro_onnx import Kokoro
import soundfile as sf, numpy as np
import os as _os
_models=_os.environ.get("BANTU_MODELS_DIR") or _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),"models")
k=Kokoro(_os.path.join(_models,"kokoro-v1.0.onnx"),_os.path.join(_models,"voices-v1.0.bin"))
parts=[]
for ln in {lines!r}:
    a,s=k.create(ln,voice="am_michael",speed=0.85,lang="en-us")
    parts.append(a); parts.append(np.zeros(int(24000*0.7)))
sf.write("/tmp/bantu_editor_voice.wav",np.concatenate(parts),24000)
"""],check=True)
    subprocess.run(["ffmpeg","-v","error","-y","-i",f"{script}/bed.wav","-i","/tmp/bantu_editor_voice.wav",
      "-filter_complex","[1:a]aresample=44100,adelay=4000|4000,volume=1.4,aecho=0.8:0.7:120:0.35[v];[0:a]volume=0.55[b];[b][v]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14[a]",
      "-map","[a]","-t","64",out],check=True)
    return out
if __name__=="__main__":
    import argparse, sys
    ap=argparse.ArgumentParser(description="Music generation (local fallback; GPU not wired).")
    ap.add_argument("--list",action="store_true",help="show installed music tools + GPU state")
    ap.add_argument("--lyrics-file",help="text file, one lyric line per row")
    ap.add_argument("--style",default="sufi devotional, male vocal, harmonium, tabla")
    ap.add_argument("--engine",default="auto",choices=["auto","ace-step","yue","local"])
    ap.add_argument("--out",default="song.mp3")
    a=ap.parse_args()
    if a.list or not a.lyrics_file:
        print(json.dumps(available(),indent=1))
        if not a.list:
            print("Give --lyrics-file L.txt --out song.mp3 to generate (local fallback).")
        sys.exit(0)
    if not os.path.exists(a.lyrics_file):
        sys.exit(f"ERROR: lyrics file not found: {a.lyrics_file}")
    try:
        print(generate_song(open(a.lyrics_file).read(),a.style,a.out,a.engine))
    except (ValueError,FileNotFoundError) as e:
        sys.exit(f"ERROR: {e}")
