#!/usr/bin/env python3
"""Bantu Editor engine — renders a timeline JSON (emotions template) to mp4.

Usage:
  engine.py <timeline.json> <vocals.wav> <instrumental.wav> <out.mp4>
  engine.py --validate <timeline.json>     check timeline + files, no render
  engine.py --list-templates               summarise templates.json
Options: --template tpl-0001 (override timeline template_id),
         --no-rembg (skip character cutouts; big words sit ON the scene
                     instead of behind the character — locked style needs rembg)

Run with the venv python (rembg lives there, system python3 lacks it):
  python3 engine.py ...
Features: scene band + header, word-synced captions (big/note/sub), rembg cutouts,
slow zoom/pan, transitions, auto-fit captions inside frame, voice 100% /
music = timeline "music_volume" (locked lyrical default 0.2 = 20%).

Template layouts (template "layout", or timeline top-level "layout" override):
  band-center  DEFAULT / locked lyrical style: scene band centred between
               black bars, header above the band, hook in the top bar.
               Timelines/templates without a layout render exactly this.
  band-top     scene band flush with the top edge; header + hook move into
               the black area below the band. Captions stay in the band.
  full-frame   scene fills the whole 720x1280 frame (cover crop, no black
               bars); header/hook over a dark top scrim, big captions in
               the upper-middle, note centred lower, sub above the bottom
               safe area. Big words still sit behind the rembg cutout.
  split        scene panel on top half, caption panel below it: header and
               big/note/sub captions live in the lower black panel, hook
               overlays the scene. No rembg cutout (words are not under
               the scene, so behind-character does not apply).
Unknown layout names warn and fall back to band-center.
"""
import argparse, json, math, os, subprocess, sys
try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError:
    sys.exit("ERROR: Pillow (PIL) not found. Run with the venv python:\n"
             "  python3 engine.py ...")

HERE=os.path.dirname(os.path.abspath(__file__))
# Font search order: $BANTU_FONTS, ./fonts, ../fonts, ~/.local/share/fonts
FONT_DIRS=[os.environ.get("BANTU_FONTS",""),os.path.join(HERE,"fonts"),
 os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"fonts"),
 os.path.expanduser("~/.local/share/fonts")]
def font_path(filename):
    for d in FONT_DIRS:
        if d and os.path.exists(os.path.join(d,filename)):
            return os.path.join(d,filename)
    return None
def need_font(filename):
    p=font_path(filename)
    if not p:
        sys.exit(f"ERROR: font {filename} not found in {FONT_DIRS}. "
                 "Put fonts in editor/fonts/ or set BANTU_FONTS=<dir>.")
    return p
W,H,FPS=720,1280,30
BAND_Y,BAND_H=356,487
# Layout geometry on the 720x1280 canvas. band-center values are the locked
# lyrical style and must not drift: scene (0,356,720,487), header y=318,
# hook y=175, big captions from y=380 capped at 415px tall, note centred in
# the band, sub 30px above the band's bottom edge.
#   scene=(x,y,w,h)  header_y/hook_y = sprite centres  big_y0/big_max_h =
#   big-caption block top + height cap  note_cy/sub_y = centres
#   scrim = dark gradient top/bottom for text over a full-bleed scene
#   cutout = rembg behind-character paste applies (split: words are in the
#   lower panel, not under the scene, so no cutout is computed or pasted)
LAYOUTS={
 "band-center":dict(scene=(0,BAND_Y,W,BAND_H),header_y=318,hook_y=175,
   big_y0=BAND_Y+24,big_max_h=415,note_cy=BAND_Y+BAND_H/2,
   sub_y=BAND_Y+BAND_H-30,scrim=False,cutout=True),
 "band-top":dict(scene=(0,0,W,BAND_H),header_y=565,hook_y=665,
   big_y0=44,big_max_h=395,note_cy=BAND_H/2,
   sub_y=BAND_H-30,scrim=False,cutout=True),
 "full-frame":dict(scene=(0,0,W,H),header_y=92,hook_y=178,
   big_y0=300,big_max_h=600,note_cy=800,
   sub_y=1130,scrim=True,cutout=True),
 "split":dict(scene=(0,0,W,620),header_y=692,hook_y=84,
   big_y0=745,big_max_h=440,note_cy=960,
   sub_y=1175,scrim=False,cutout=False),
}
def resolve_layout(tl,tpl):
    """Timeline top-level "layout" wins over the template's; default is the
    locked band-center. Unknown names warn and fall back to band-center."""
    name=tl.get("layout") or tpl.get("layout") or "band-center"
    if name not in LAYOUTS:
        print(f"WARNING: unknown template layout {name!r} — "
              "rendering locked band-center layout",file=sys.stderr)
        name="band-center"
    return name
DELAY=0.12
HOOKS=["Song ❌ Emotions ✅","Wait for the last line 💔","Ye line dil ko lagegi","Headphones laga lo 🎧"]
TRANSITIONS=["fade","slide","zoom","blur","wipe","circle","pixelize","dissolve"]
# templates.json font names have no spaces ("BebasNeue"); accept both spellings.
# (Before 2026-12-27 only spaced names matched, so 4 of 5 template fonts
# silently fell back to Anton.)
FONT_FILES={"Anton":"Anton-Regular.ttf","Archivo Black":"ArchivoBlack-Regular.ttf",
 "ArchivoBlack":"ArchivoBlack-Regular.ttf","Bebas Neue":"BebasNeue-Regular.ttf",
 "BebasNeue":"BebasNeue-Regular.ttf","Poppins ExtraBold":"Poppins-ExtraBold.ttf",
 "Poppins-ExtraBold":"Poppins-ExtraBold.ttf","Luckiest Guy":"LuckiestGuy-Regular.ttf",
 "LuckiestGuy":"LuckiestGuy-Regular.ttf"}
def load_template(tl):
    """Timeline may carry template_id (from templates.json beside this file) or an inline template dict."""
    tpl=dict(tl.get("template") or {})
    tid=tl.get("template_id") or tpl.get("id")
    if tid:
        path=os.path.join(HERE,"templates.json")
        try:
            found=False
            for t in json.load(open(path)).get("templates",[]):
                if t.get("id")==tid: tpl={**t,**tpl}; found=True; break
            if not found:
                print(f"WARNING: template_id {tid!r} not in templates.json — using defaults",file=sys.stderr)
        except Exception as e:
            print(f"WARNING: could not read templates.json ({e}) — using defaults",file=sys.stderr)
    return tpl
def hex_rgb(s,default=(198,24,40)):
    try:
        s=s.lstrip("#"); return tuple(int(s[i:i+2],16) for i in (0,2,4))
    except Exception: return default
import random
random.seed(7)
PARTICLES=[(random.random(),random.random(),random.uniform(0.5,1.5),random.uniform(1,3)) for _ in range(60)]

def smooth(u): u=max(0.0,min(1.0,u)); return u*u*(3-2*u)
def scene_crop(img,u,w,h):
    """Cover-crop the scene to a w x h panel with the slow zoom/pan.
    band_crop (720x487) is the locked band-center case of this."""
    zoom=1.0+0.07*u
    cw=max(1,int(img.width/zoom)); ch=int(cw*h/w)
    if ch>img.height:  # tall/narrow scene: fit by height instead of padding black
        ch=img.height; cw=max(1,int(ch*w/h))
    if cw>img.width:  # very wide panel / narrow scene: fit by width
        cw=img.width; ch=max(1,int(cw*h/w))
    x0=int((img.width-cw)*(0.3+0.4*u)); y0=max(0,(img.height-ch)//2)
    x0=max(0,min(x0,img.width-cw)); y0=max(0,min(y0,img.height-ch))
    return img.crop((x0,y0,x0+cw,y0+ch)).resize((w,h),Image.LANCZOS)
def band_crop(img,u):
    return scene_crop(img,u,W,BAND_H)
def sprite(text,font_file,size,color,maxw=620):
    f=ImageFont.truetype(font_file,size)
    tmp=Image.new("RGBA",(1800,520),(0,0,0,0))
    ImageDraw.Draw(tmp).text((900,260),text or " ",font=f,fill=color+(255,),anchor="mm")
    bbox=tmp.getbbox()
    if bbox is None:  # empty/whitespace word: 1x1 transparent, never crash
        return Image.new("RGBA",(1,1),(0,0,0,0))
    sp=tmp.crop(bbox)
    if sp.width>maxw:
        k=maxw/sp.width; sp=sp.resize((maxw,int(sp.height*k)),Image.LANCZOS)
    return sp
def header():
    serif_file="/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
    if not os.path.exists(serif_file):
        serif_file=need_font("Poppins-ExtraBold.ttf")  # fallback, never crash on header
    serif=ImageFont.truetype(serif_file,40)
    emoji_file="/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
    emoji=ImageFont.truetype(emoji_file,109) if os.path.exists(emoji_file) else None
    tmp=Image.new("RGBA",(900,140),(0,0,0,0)); d=ImageDraw.Draw(tmp); x=60
    for part,is_e in [("Song ",0),("❌",1),(" Emotions ",0),("✅",1)]:
        if is_e and emoji is None:
            continue  # no colour-emoji font on this machine: text-only header
        if is_e:
            et=Image.new("RGBA",(160,160),(0,0,0,0))
            ImageDraw.Draw(et).text((10,10),part,font=emoji,embedded_color=True)
            et=et.crop(et.getbbox()).resize((44,44),Image.LANCZOS)
            tmp.paste(et,(x,34),et); x+=52
        else:
            d.text((x,38),part,font=serif,fill=(245,245,245,255)); x+=int(d.textlength(part,font=serif))
    return tmp.crop(tmp.getbbox())

def fail(msg):
    sys.exit("ERROR: "+msg)

def load_timeline(path):
    if not os.path.exists(path): fail(f"timeline file not found: {path}")
    try:
        tl=json.load(open(path))
    except json.JSONDecodeError as e:
        fail(f"timeline is not valid JSON ({path}): {e}")
    if not isinstance(tl,dict): fail("timeline JSON must be an object")
    for key in ("duration","lines","scenes_dir"):
        if key not in tl: fail(f"timeline missing required key {key!r}")
    try: dur=float(tl["duration"])
    except (TypeError,ValueError): fail(f"duration must be a number, got {tl['duration']!r}")
    if dur<=0: fail(f"duration must be > 0, got {dur}")
    tl["duration"]=dur
    mv=tl.get("music_volume",0.2)
    try: mv=float(mv)
    except (TypeError,ValueError): fail(f"music_volume must be a number 0..1, got {mv!r}")
    if not 0<=mv<=1: fail(f"music_volume must be 0..1 (locked lyrical = 0.2), got {mv}")
    tl["music_volume"]=mv
    if not tl["lines"]: fail("timeline has no lines")
    scenes_dir=os.path.expanduser(str(tl["scenes_dir"]))
    for i,ln in enumerate(tl["lines"]):
        for key in ("start","end","scene","caption","words"):
            if key not in ln: fail(f"line {i}: missing key {key!r}")
        if ln["caption"] not in ("big","note","sub"):
            fail(f"line {i}: caption must be big|note|sub, got {ln['caption']!r}")
        try: st,en=float(ln["start"]),float(ln["end"])
        except (TypeError,ValueError): fail(f"line {i}: start/end must be numbers")
        if en<=st: fail(f"line {i}: end ({en}) must be after start ({st})")
        ln["start"],ln["end"]=st,en
        scene=os.path.join(scenes_dir,ln["scene"])
        if not os.path.exists(scene): fail(f"line {i}: scene image not found: {scene}")
        if not ln["words"]: fail(f"line {i}: words is empty")
        for w in ln["words"]:
            if not (isinstance(w,(list,tuple)) and len(w)==2):
                fail(f"line {i}: each word must be [text, time], got {w!r}")
            try: float(w[1])
            except (TypeError,ValueError): fail(f"line {i}: word time must be a number, got {w!r}")
    tl.setdefault("hero_words",[])
    return tl

def main(argv=None):
    ap=argparse.ArgumentParser(description="Bantu Editor engine: timeline JSON -> mp4 (720x1280).",
        epilog="Example: venv/bin/python engine.py bikhra.timeline.json vocals.wav instrumental.wav out.mp4")
    ap.add_argument("timeline",nargs="?",help="timeline JSON")
    ap.add_argument("vocals",nargs="?",help="vocals wav (mixed at 100%%)")
    ap.add_argument("instrumental",nargs="?",help="instrumental wav (music_volume, default 20%%)")
    ap.add_argument("out",nargs="?",help="output mp4")
    ap.add_argument("--validate",action="store_true",help="check timeline/files only, no render")
    ap.add_argument("--list-templates",action="store_true",help="summarise templates.json and exit")
    ap.add_argument("--template",help="template id override, e.g. tpl-0001")
    ap.add_argument("--no-rembg",action="store_true",
        help="skip rembg cutouts (big words on scene, not behind character)")
    a=ap.parse_args(argv)
    if a.list_templates:
        path=os.path.join(HERE,"templates.json")
        ts=json.load(open(path)).get("templates",[])
        from collections import Counter
        print(f"{len(ts)} templates in {path}")
        for k in ("font","hero_color","caption_anim","transition","layout"):
            print(k,dict(Counter(str(t.get(k)) for t in ts)))
        print("first:",ts[0] if ts else None)
        return
    if not a.timeline: ap.error("timeline.json required (or --list-templates)")
    tl=load_timeline(a.timeline)
    if a.template: tl["template_id"]=a.template
    if a.validate:
        tpl=load_template(tl)
        print(f"OK: {a.timeline} duration={tl['duration']}s lines={len(tl['lines'])} "
              f"music_volume={tl['music_volume']} hero_words={tl['hero_words']} "
              f"template={tpl.get('id','(defaults)')} layout={resolve_layout(tl,tpl)}")
        return
    if not (a.vocals and a.instrumental and a.out):
        ap.error("render needs: timeline.json vocals.wav instrumental.wav out.mp4 "
                 "(or use --validate)")
    vocals,instr,out=a.vocals,a.instrumental,a.out
    for label,p in (("vocals",vocals),("instrumental",instr)):
        if not os.path.exists(p): fail(f"{label} file not found: {p}")
    TPL=load_template(tl)
    LAYOUT=resolve_layout(tl,TPL); GEO=LAYOUTS[LAYOUT]
    SX,SY,SW,SH=GEO["scene"]
    remove=None
    # split puts captions in the lower panel, not under the scene, so the
    # behind-character cutout does not apply and rembg is not required.
    if not a.no_rembg and GEO["cutout"] and any(ln["caption"]=="big" for ln in tl["lines"]):
        try:
            from rembg import remove
        except ImportError:
            fail("rembg not found in this python (needed for behind-character cutouts).\n"
                 "  Run: python3 engine.py ...\n"
                 "  Or add --no-rembg to render without cutouts.")
    HERO=set(tl["hero_words"]); DUR=tl["duration"]; HEAD=header()
    _font_name=TPL.get("font","Anton")
    if _font_name not in FONT_FILES:
        print(f"WARNING: unknown template font {_font_name!r} — using Anton",file=sys.stderr)
    TPL_FONT=need_font(FONT_FILES.get(_font_name,"Anton-Regular.ttf"))
    POPPINS=need_font("Poppins-ExtraBold.ttf")
    TPL_HERO=hex_rgb(TPL.get("hero_color","#C61828"))
    TPL_ANIM=TPL.get("caption_anim","pop")
    if TPL_ANIM not in ("pop","fade","slide-up","zoom","typewriter","bounce","glow"):
        print(f"WARNING: unknown caption_anim {TPL_ANIM!r} — using pop",file=sys.stderr); TPL_ANIM="pop"
    _tr=TPL.get("transition")
    if _tr and _tr not in TRANSITIONS:
        print(f"WARNING: unknown transition {_tr!r} — rotating defaults",file=sys.stderr)
    TPL_TRANSITIONS=([_tr]+[t for t in TRANSITIONS if t!=_tr]) if _tr in TRANSITIONS else TRANSITIONS
    _hook="".join(c for c in (TPL.get("hook") or tl.get("hook") or "") if ord(c)<0x2500).strip()
    HOOK=sprite(_hook,POPPINS,36,(245,245,245),maxw=640) if _hook else None
    if TPL: print("template",TPL.get("id"),LAYOUT,TPL_ANIM,_tr,_hook,flush=True)
    # full-frame only: dark gradient scrim so header/hook/sub stay readable
    # over a bright scene (top 320px fading out, bottom 340px fading in).
    SCRIM=None
    if GEO["scrim"]:
        SCRIM=Image.new("RGBA",(W,H),(0,0,0,0)); sd=ImageDraw.Draw(SCRIM)
        for y in range(320): sd.line([(0,y),(W,y)],fill=(0,0,0,int(150*(1-y/320))))
        for y in range(340): sd.line([(0,H-340+y),(W,H-340+y)],fill=(0,0,0,int(130*y/340)))
    DATA=[]
    for ln in tl["lines"]:
        img=Image.open(os.path.join(os.path.expanduser(str(tl["scenes_dir"])),ln["scene"])).convert("RGB")
        # full-frame: cut out the full source scene so frame() can apply the
        # same moving cover-crop to the cutout — a static panel cutout ghosts
        # against the panning full-frame scene. Band layouts keep the locked
        # static band cutout exactly as before.
        if ln["caption"]=="big" and remove:
            cut=remove(img) if LAYOUT=="full-frame" else remove(scene_crop(img,0.5,SW,SH))
        else:
            cut=None
        DATA.append((ln["start"],ln["end"],img,cut,ln["caption"],
                     [(str(w),float(t)) for w,t in ln["words"]]))
        print(ln["caption"],ln["words"][0][0],flush=True)
    def layout_big(words):
        items=[]
        for w,t in words:
            hero=w in HERO
            items.append((sprite(w,TPL_FONT,175 if hero else 66,
                                 TPL_HERO if hero else (245,245,245)),t,hero))
        rows=[]; row=[]; row_w=0
        for sp,t,hero in items:
            if hero:
                if row: rows.append(row); row=[]; row_w=0
                rows.append([(sp,t,hero)]); continue
            if row_w+sp.width+24>640 and row:
                rows.append(row); row=[]; row_w=0
            row.append((sp,t,hero)); row_w+=sp.width+24
        if row: rows.append(row)
        total_h=sum(max(sp.height for sp,_,_ in r)+14 for r in rows)
        if total_h>GEO["big_max_h"]:
            k=GEO["big_max_h"]/total_h
            rows=[[(sp.resize((max(1,int(sp.width*k)),max(1,int(sp.height*k))),Image.LANCZOS),t,hero) for sp,t,hero in r] for r in rows]
        placed=[]; y=GEO["big_y0"]
        for r in rows:
            total=sum(sp.width for sp,_,_ in r)+24*(len(r)-1)
            rh=max(sp.height for sp,_,_ in r); x=(W-total)/2
            for sp,t,hero in r:
                placed.append((sp,x+sp.width/2,y+rh/2,t,hero)); x+=sp.width+24
            y+=rh+14
        return placed
    def note_sprite(words):
        text=" ".join(w for w,_ in words); mid=len(text)//2
        cut=text.rfind(" ",0,mid+4)
        if cut<=0: l1,l2=text+"," , ""  # single-word note: one line, no garble
        else: l1,l2=text[:cut]+",",text[cut+1:]+","
        nw,nh=470,300
        note=Image.new("RGBA",(nw+40,nh+40),(0,0,0,0)); d=ImageDraw.Draw(note)
        d.rounded_rectangle([20,20,nw+20,nh+20],6,fill=(238,232,216,255))
        for y in range(70,nh+10,34): d.line([(36,y),(nw+4,y)],fill=(180,175,160,255),width=2)
        for y in (80,140,200,260): d.ellipse([38,y,50,y+12],fill=(150,145,130,255))
        size=34
        while size>20:
            f=ImageFont.truetype(POPPINS,size)
            if max(f.getlength(l1),f.getlength(l2))<=380: break
            size-=2
        d.rectangle([78,86,78+int(d.textlength(l1,font=f))+16,132],fill=(250,230,90,255))
        d.rectangle([78,140,78+int(d.textlength(l2,font=f))+16,186],fill=(250,230,90,255))
        d.text((84,88),l1,font=f,fill=(20,20,20,255)); d.text((84,142),l2,font=f,fill=(20,20,20,255))
        return note.rotate(4,expand=True,resample=Image.BICUBIC)
    SPR=[]
    for st,en,img,cut,kind,words in DATA:
        if kind=="big": SPR.append(layout_big(words))
        elif kind=="note": SPR.append(note_sprite(words))
        else: SPR.append([(sprite(w,POPPINS,30,(245,245,245)),t) for w,t in words])
    def paste(f,s,cx,cy,al,scale=1.0):
        if al<=0: return
        if scale!=1.0: s=s.resize((max(1,int(s.width*scale)),max(1,int(s.height*scale))),Image.LANCZOS)
        a=s.split()[3].point(lambda v:int(v*al)); s=s.copy(); s.putalpha(a)
        f.paste(s,(int(cx-s.width/2),int(cy-s.height/2)),s)
    def frame(t):
        f=Image.new("RGBA",(W,H),(0,0,0,255)); idx=None
        for i,(st,en,*_) in enumerate(DATA):
            if st-0.45<=t<en: idx=i; break
        if idx is None: idx=0 if t<DATA[0][0] else len(DATA)-1
        st,en,img,cut,kind,words=DATA[idx]
        u=max(0.0,min(1.0,(t-st)/(en-st)))
        fade=smooth((t-(st-0.45))/0.45)*smooth((en-t)/0.45)
        band=scene_crop(img,u,SW,SH)
        if kind=="note": band=band.filter(ImageFilter.GaussianBlur(3))
        band=band.point(lambda v:int(v*(0.15+0.85*fade)))
        # transition from previous scene (same panel geometry every layout)
        if idx>0 and t<st+0.45:
            pst,pen,pimg,pcut,pkind,pwords=DATA[idx-1]
            pband=scene_crop(pimg,1.0,SW,SH)
            u2=smooth((t-(st-0.45))/0.9)
            tr=TPL_TRANSITIONS[idx%len(TPL_TRANSITIONS)]
            if tr=="slide":
                off=int(SW*u2); comp=pband.copy(); comp.paste(band,(off-SW,0)); band=comp
            elif tr=="wipe":
                comp=pband.copy(); comp.paste(band.crop((0,0,int(SW*u2),SH)),(0,0)); band=comp
            elif tr=="zoom":
                z=1.0+0.25*(1-u2); zb=band.resize((int(SW*z),int(SH*z)),Image.LANCZOS)
                x0=(zb.width-SW)//2; y0=(zb.height-SH)//2
                band=Image.blend(pband,zb.crop((x0,y0,x0+SW,y0+SH)),u2)
            elif tr=="blur":
                band=Image.blend(pband.filter(ImageFilter.GaussianBlur(8*(1-u2))),band,u2)
            elif tr=="circle":
                mask=Image.new("L",(SW,SH),0); md=ImageDraw.Draw(mask)
                r=int(u2*max(SW,SH)*0.75)
                md.ellipse([SW/2-r,SH/2-r,SW/2+r,SH/2+r],fill=255)
                band=Image.composite(band,pband,mask)
            elif tr=="pixelize":
                k=max(2,int(48*(1-u2))+2)  # big blocks -> sharp
                small=band.resize((max(1,SW//k),max(1,SH//k)),Image.BILINEAR)
                band=Image.blend(pband,small.resize((SW,SH),Image.NEAREST),u2)
            else:  # fade / dissolve
                band=Image.blend(pband,band,u2)
        f.paste(band,(SX,SY))
        if SCRIM is not None: f.alpha_composite(SCRIM)
        if LAYOUT=="split":  # divider between scene panel and caption panel
            ImageDraw.Draw(f).line([(0,SH),(W,SH)],fill=(245,245,245,255),width=3)
        if kind=="big":
            for sp,cx,cy,wt,hero in SPR[idx]:
                p=smooth((t-wt-DELAY)/0.35)
                al=smooth((t-wt-DELAY)/0.3)*smooth((en-t)/0.4)
                sc,yoff=1.0,0
                if TPL_ANIM=="pop": sc=1.0+0.10*(1-p)
                elif TPL_ANIM=="zoom": sc=0.7+0.3*p
                elif TPL_ANIM=="slide-up": yoff=int(46*(1-p))
                elif TPL_ANIM=="bounce": yoff=-int(26*abs(math.sin(p*3.14159))*(1-p))
                elif TPL_ANIM=="typewriter": al*=p
                if TPL_ANIM=="glow" and al>0:
                    paste(f,sp.filter(ImageFilter.GaussianBlur(9)),cx,cy,al*0.85,scale=1.04)
                paste(f,sp,cx,cy+yoff,al,scale=sc)
            if cut is not None:  # --no-rembg / split: words stay on scene/panel
                c=scene_crop(cut,u,SW,SH) if LAYOUT=="full-frame" else cut.copy()
                a=c.split()[3].point(lambda v:int(v*fade)); c.putalpha(a)
                f.paste(c,(SX,SY),c)
        elif kind=="note":
            al=smooth((t-st-DELAY)/0.4)*smooth((en-t)/0.4)
            paste(f,SPR[idx],W/2,GEO["note_cy"]+int(24*(1-al)),al,scale=0.92+0.08*al)
        else:
            items=SPR[idx]; total=sum(sp.width for sp,_ in items)+14*(len(items)-1)
            k=min(1.0,660/total) if total else 1.0  # shrink long sub lines, never off-screen
            x=(W-total*k)/2
            for sp,wt in items:
                al=smooth((t-wt-DELAY)/0.3)*smooth((en-t)/0.4)
                paste(f,sp,x+sp.width*k/2,GEO["sub_y"],al,scale=k); x+=(sp.width+14)*k
        # v2 golden particles drifting in the scene panel
        pd=ImageDraw.Draw(f)
        for px,py,sp,r in PARTICLES:
            x=SX+(px*SW + t*12*sp)%SW; y=SY+((py*SH - t*18*sp)%SH)
            a=int(90+70*abs(((t*sp+px)%1)-0.5)*2)
            pd.ellipse([x-r,y-r,x+r,y+r],fill=(255,205,120,a))
        paste(f,HEAD,W/2,GEO["header_y"],1.0)
        if HOOK is not None and t<3.4:  # opening hook, first ~3s only
            hal=smooth(t/0.35)*smooth((3.4-t)/0.45)
            if LAYOUT=="split":  # hook sits on the scene: dark pill behind it
                pw,ph=HOOK.width+44,HOOK.height+26
                pill=Image.new("RGBA",(pw,ph),(0,0,0,0))
                ImageDraw.Draw(pill).rounded_rectangle([0,0,pw-1,ph-1],ph//2,
                    fill=(0,0,0,int(165*hal)))
                f.alpha_composite(pill,(int(W/2-pw/2),int(GEO["hook_y"]-ph/2)))
            paste(f,HOOK,W/2,GEO["hook_y"],hal)
        return f
    root,ext=os.path.splitext(out)
    silent=root+"-silent"+(ext or ".mp4")  # out without .mp4 must not equal silent
    try:
        p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
         "-r",str(FPS),"-i","-","-c:v","libx264","-crf","21","-preset","medium","-pix_fmt","yuv420p",silent],stdin=subprocess.PIPE)
    except FileNotFoundError:
        fail("ffmpeg not found on PATH — install ffmpeg first")
    try:
        for i in range(int(DUR*FPS)):
            p.stdin.write(frame(i/FPS).convert("RGB").tobytes())
        p.stdin.close()
    except BrokenPipeError:
        fail("ffmpeg died during frame render (see messages above)")
    if p.wait()!=0: fail(f"ffmpeg frame render failed, no {silent}")
    mv=tl["music_volume"]
    # Optional SFX cues, mixed low under voice(100%)/music(mv) at exact times:
    # "sfx":[{"t":3.0,"file":"path.wav","gain_db":-14},
    #        {"t":6.0,"openverse_query":"whoosh"},
    #        {"t":9.0,"earshot":"whoosh_fast/crisp","dur":0.6}]
    # No "sfx" key -> identical render to before.
    sfx_files=[]
    for cue in tl.get("sfx",[]):
        if not isinstance(cue,dict): fail(f"sfx cue must be an object, got {cue!r}")
        try: float(cue.get("t",0)); float(cue.get("gain_db",-14))
        except (TypeError,ValueError): fail(f"sfx cue t/gain_db must be numbers: {cue}")
        if cue.get("file"):
            f=os.path.expanduser(cue["file"])
            if not os.path.exists(f): fail(f"sfx file not found: {f}")
            sfx_files.append(f)
        elif cue.get("openverse_query"):
            sys.path.insert(0,HERE)
            from openverse_sfx import get_sfx
            try:
                sfx_files.append(get_sfx(cue["openverse_query"],cue.get("index",0)))
            except Exception as e:
                fail(f"Openverse sfx {cue['openverse_query']!r} failed: {e}")
        elif cue.get("earshot"):
            # rendered by the optional earshot CLI in its own venv
            name=cue["earshot"].replace("/","-")
            dst=os.path.join(os.environ.get("BANTU_SFX_LIBRARY") or
                os.path.join(os.path.dirname(HERE),"sfx-library"),f"earshot-{name}.wav")
            if not os.path.exists(dst):
                exe=os.environ.get("EARSHOT_BIN") or os.path.join(os.path.dirname(HERE),"earshot-venv","bin","earshot")
                if not os.path.exists(exe):
                    fail("earshot venv missing: "+exe)
                os.makedirs(os.path.dirname(dst),exist_ok=True)
                subprocess.run([exe,"sfx","render",cue["earshot"],"-o",dst,
                                "--dur",str(cue.get("dur",0.8))],check=True)
            sfx_files.append(dst)
        else:
            fail(f"sfx cue needs file/openverse_query/earshot: {cue}")
    inputs=["-i",silent,"-i",vocals,"-i",instr]
    for f in sfx_files: inputs+=["-i",f]
    fc=f"[1:a]volume=1.0[v];[2:a]volume={mv}[m]"
    labels="[v][m]"
    for i,cue in enumerate(tl.get("sfx",[])):
        ms=int(round(float(cue.get("t",0))*1000)); g=cue.get("gain_db",-14)
        fc+=f";[{3+i}:a]aresample=48000,volume={g}dB,adelay={ms}|{ms}[s{i}]"
        labels+=f"[s{i}]"
    fc+=f";{labels}amix=inputs={2+len(sfx_files)}:duration=longest:normalize=0[a]"
    r=subprocess.run(["ffmpeg","-v","error","-y"]+inputs+
     ["-filter_complex",fc,
      "-map","0:v","-map","[a]","-t",str(DUR),"-c:v","copy","-c:a","aac","-b:a","160k",out])
    if r.returncode!=0: fail("ffmpeg audio mix failed (vocals/instrumental/sfx inputs?)")
    print("done",out)
if __name__=="__main__": main()
