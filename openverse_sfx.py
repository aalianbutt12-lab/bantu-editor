#!/usr/bin/env python3
"""Openverse CC0 sound-effect client for Bantu Editor.

Free API, no key: https://api.openverse.org/v1/audio/
Anonymous limits ~20/min, 200/day -> results + files are cached in
the local SFX cache ($BANTU_SFX_LIBRARY or ../sfx-library) and reused.
Only CC0 (license=cc0) sounds are fetched, so no attribution is required;
the license/creator record is still saved next to each file as .json.

CLI:
  openverse_sfx.py search "whoosh"          list CC0 results
  openverse_sfx.py get "whoosh"             download best CC0 match, print path
  openverse_sfx.py get "pop" --index 2      pick another result
Library:
  from openverse_sfx import get_sfx; path = get_sfx("whoosh")
"""
import argparse, hashlib, json, os, re, sys, urllib.parse, urllib.request

API = "https://api.openverse.org/v1/audio/"
LIB = os.environ.get("BANTU_SFX_LIBRARY") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sfx-library")
UA = {"User-Agent": "BantuEditor/1.0 (video editor)"}

def _get_json(url):
    import time, urllib.error
    for attempt in range(4):  # anonymous limit ~20/min: back off on 429
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            time.sleep(15 * (attempt + 1))

def search(query, page_size=10):
    """CC0-only audio search. Returns list of result dicts."""
    q = urllib.parse.urlencode({"q": query, "license": "cc0",
                                "page_size": min(page_size, 20)})
    data = _get_json(API + "?" + q)
    return [r for r in data.get("results", []) if r.get("url")]

def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "sfx"

def get_sfx(query, index=0):
    """Download (or reuse cached) CC0 sound for query; return local path."""
    if not str(query).strip():
        raise ValueError("sfx query is empty")
    if index < 0:
        raise ValueError(f"sfx index must be >= 0, got {index}")
    os.makedirs(LIB, exist_ok=True)
    tag = _slug(query)
    cached = sorted(f for f in os.listdir(LIB)
                    if f.startswith(tag + "-") and not f.endswith(".json"))
    if cached and index == 0:
        return os.path.join(LIB, cached[0])
    results = search(query)
    if not results:
        raise RuntimeError(f"Openverse: no CC0 audio for {query!r}")
    r = results[min(index, len(results) - 1)]
    ext = os.path.splitext(urllib.parse.urlparse(r["url"]).path)[1].lower()
    if ext not in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
        ext = ".mp3"
    name = f"{tag}-{hashlib.md5(r['url'].encode()).hexdigest()[:8]}{ext}"
    path = os.path.join(LIB, name)
    if not os.path.exists(path):
        req = urllib.request.Request(r["url"], headers=UA)
        tmp = path + ".part"
        try:
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
                f.write(resp.read())
            os.replace(tmp, path)  # atomic: no half-downloaded cache files
        except Exception:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
    record = {k: r.get(k) for k in
              ("title", "creator", "license", "license_version",
               "foreign_landing_url", "url", "duration", "source")}
    with open(path + ".json", "w") as f:
        json.dump(record, f, indent=1)
    return path

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["search", "get"])
    ap.add_argument("query")
    ap.add_argument("--index", type=int, default=0)
    a = ap.parse_args()
    try:
        if a.cmd == "search":
            results = search(a.query)
            if not results:
                print(f"No CC0 audio found for {a.query!r}")
            for i, r in enumerate(results):
                print(i, r.get("license"), r.get("duration"), r.get("title"),
                      "|", r.get("creator"), "|", r.get("source"))
        else:
            print(get_sfx(a.query, a.index))
    except (RuntimeError, ValueError) as e:
        sys.exit(f"ERROR: {e}")
    except Exception as e:  # network down, 429 after backoff, DNS, ...
        sys.exit(f"ERROR: Openverse request failed ({type(e).__name__}: {e}). "
                 "Cached sounds in sfx-library/ still work offline.")
