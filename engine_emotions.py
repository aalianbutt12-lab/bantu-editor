#!/usr/bin/env python3
"""LEGACY one-off (2026-12-23): hardcoded Bikhra emotions render.
Superseded by engine.py + bikhra.timeline.json — use those for new videos:
  venv/bin/python engine.py bikhra.timeline.json vocals.wav instrumental.wav out.mp4
Kept only as the original reference render. Running it directly re-renders
bikhra-full-silent.mp4 (77.3s) from the hardcoded sample scenes; importing
it is refused so it can never start a render by accident.
"""
import sys
if __name__ != "__main__":
    raise SystemExit("engine_emotions.py is a legacy one-off script, not a library. "
                     "Use engine.py + timeline JSON.")
if "--help" in sys.argv or "-h" in sys.argv:
    print(__doc__); sys.exit(0)
import os, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter
try:
    from rembg import remove
except ImportError:
    sys.exit("ERROR: rembg not in this python — install requirements and retry")

S=os.environ.get("BANTU_SAMPLE_SCENES") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)),"sample-scenes")
if not os.path.isdir(S):
    sys.exit(f"ERROR: sample scenes dir not found: {S} (set BANTU_SAMPLE_SCENES)")
FONTS=next((d for d in (os.environ.get("BANTU_FONTS",""),
    os.path.join(os.path.dirname(os.path.abspath(__file__)),"fonts"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"fonts"),
    os.path.expanduser("~/.local/share/fonts"))
    if d and os.path.exists(os.path.join(d,"Anton-Regular.ttf"))), None)
if not FONTS:
    sys.exit("ERROR: Anton-Regular.ttf not found (set BANTU_FONTS=<dir>)")
W,H,FPS=720,1280,30
BAND_Y,BAND_H=356,487
DUR=77.3
# correct rel times: ra(t)=1.5+(t-9.7); words (roman, rel_time), hero index
LINES=[
 (1.84,6.54,"media-generation-anime-webtoon-style-illustrati-0-9dcce50f-38dd-4cf8-99c7-2379031d3ca2.webp","note",
  [("dekh",1.84),("le",3.10),("tu",3.52),("aajzi",3.78),("ye",5.48),("meri",6.08)]),
 (6.54,11.10,"media-generation-anime-webtoon-style-illustrati-0-1c7c7cff-2210-4edc-8ce5-b34912a83399.webp","big",
  [("AAJ",6.54),("BHI",7.94),("MAIN",8.30),("THEHRA",8.78),("YAHIN",10.04)]),
 (11.10,16.34,"media-generation-anime-webtoon-style-illustrati-0-099d74bd-c91f-4dca-9fb3-c03981ea2b4a.webp","big",
  [("AARZU",11.10),("JO",13.14),("TERI",14.20),("YUN",14.78),("HONE",15.44),("LAGI",15.62)]),
 (16.34,20.18,"media-generation-anime-webtoon-style-illustrati-0-a9bac186-ab67-4e7d-93e0-18846504ed88.webp","sub",
  [("Hoshon",16.34),("mein",17.98),("rehta",18.26),("nahi",19.76)]),
 (20.18,25.34,"media-generation-anime-webtoon-style-illustrati-0-f8786512-72d0-4d55-b829-b3f6713b8e75.webp","big",
  [("NA",20.18),("JAANE",21.04),("KYUN",21.76),("TU",22.32),("HI",22.68),("TU",22.98),("DIL",23.62),("MEIN",24.16),("BASA",24.48),("HAI",25.05)]),
 (25.34,28.46,"media-generation-anime-webtoon-style-illustrati-0-97c7cdf5-7ee0-4ba7-a9c0-79fa5417fecf.webp","note",
  [("tere",25.34),("bina",26.34),("kya",26.90),("jiyun",27.54)]),
 (28.46,35.44,"media-generation-anime-webtoon-style-illustrati-0-66db9c97-2121-4db9-8af8-5a29a0f3634f.webp","big",
  [("BIKHRA",29.26),("YE",31.08),("MAN",31.30),("KYA",31.70),("SITAM",32.34),("TUNE",32.90),("HAIN",33.70),("DHAAYE",34.20)]),
 (35.44,38.62,"media-generation-anime-webtoon-style-illustrati-0-e0562b81-d7e2-45e0-94aa-8b79df805d03.webp","sub",
  [("Phir",35.44),("bhi",35.94),("main",36.32),("kuch",36.66),("na",37.26),("kahun",37.96)]),
 (39.02,44.10,"media-generation-anime-webtoon-style-illustrati-0-fe728a66-c4c5-4069-a97c-e1cdf4d7ee39.webp","big",
  [("YE",39.02),("TO",39.86),("BATA",40.14),("KYA",40.56),("HAI",40.86),("MUBTALA",41.00),("MERI",41.68),("NAZAR",42.32),("KE",42.82),("SHIKAR",43.06),("MEIN",43.76)]),
 (44.10,50.06,"media-generation-anime-webtoon-style-illustrati-0-94160f18-999d-449d-8dfa-4291c2c60585.webp","big",
  [("YE",44.10),("TO",44.72),("PATA",44.96),("TUJHE",45.38),("HAI",46.00),("BHALA",46.14),("SAB",46.50),("HAI",46.88),("TERE",47.14),("IKHTIYAAR",47.66),("MEIN",48.62)]),
 (50.06,58.72,"media-generation-anime-webtoon-style-illustrati-0-b5a2d714-1e11-43e1-a2b7-b0e58016e6aa.webp","note",
  [("jaan",50.06),("le",51.02),("tu",51.40),("badal",51.64),("bhi",53.16),("jaayein",53.44),("sabhi",53.86),("main",55.04),("rahunga",55.58),("ik",56.88),("sa",57.20),("yahin",57.66)]),
 (58.72,63.76,"media-generation-anime-webtoon-style-illustrati-0-f8786512-72d0-4d55-b829-b3f6713b8e75.webp","big",
  [("NA",58.72),("JAANE",59.30),("KYUN",60.06),("TU",60.64),("HI",61.00),("TU",61.32),("DIL",61.76),("MEIN",62.48),("BASA",62.80),("HAI",63.35)]),
 (63.76,67.06,"media-generation-anime-webtoon-style-illustrati-0-97c7cdf5-7ee0-4ba7-a9c0-79fa5417fecf.webp","note",
  [("tere",63.76),("bina",64.62),("kya",65.20),("jiyun",65.86)]),
 (67.06,73.20,"media-generation-anime-webtoon-style-illustrati-0-66db9c97-2121-4db9-8af8-5a29a0f3634f.webp","big",
  [("BIKHRA",68.56),("YE",69.36),("MAN",69.58),("KYA",69.94),("SITAM",70.58),("TUNE",71.20),("HAIN",71.80),("DHAAYE",72.46)]),
 (73.20,76.24,"media-generation-anime-webtoon-style-illustrati-0-cf495996-54ae-43d8-8fe4-ed7b700c8f06.webp","sub",
  [("Phir",73.20),("bhi",73.70),("main",74.12),("kuch",74.44),("na",74.94),("kahun",75.76)]),
]
HERO={"THEHRA","AARZU","DIL","BIKHRA","NAZAR","IKHTIYAAR"}
DELAY=0.12

def band_crop(img,u):
    zoom=1.0+0.07*u
    cw=int(img.width/zoom); ch=int(cw*BAND_H/W)
    x0=int((img.width-cw)*(0.3+0.4*u)); y0=max(0,(img.height-ch)//2)
    return img.crop((x0,y0,x0+cw,y0+ch)).resize((W,BAND_H),Image.LANCZOS)

print("cutouts...")
DATA=[]
for st,en,f,kind,words in LINES:
    img=Image.open(os.path.join(S,f)).convert("RGB")
    cut=remove(band_crop(img,0.5)) if kind=="big" else None
    DATA.append((st,en,img,cut,kind,words)); print(kind,words[0][0])

def smooth(u): u=max(0.0,min(1.0,u)); return u*u*(3-2*u)
def sprite(text,font_path,size,color,maxw=620):
    f=ImageFont.truetype(font_path,size)
    tmp=Image.new("RGBA",(1800,520),(0,0,0,0))
    ImageDraw.Draw(tmp).text((900,260),text,font=f,fill=color+(255,),anchor="mm")
    sp=tmp.crop(tmp.getbbox())
    if sp.width>maxw:
        k=maxw/sp.width; sp=sp.resize((maxw,int(sp.height*k)),Image.LANCZOS)
    return sp
def header():
    serif=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",40)
    emoji=ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",109)
    tmp=Image.new("RGBA",(900,140),(0,0,0,0)); d=ImageDraw.Draw(tmp); x=60
    for part,is_e in [("Song ",0),("❌",1),(" Emotions ",0),("✅",1)]:
        if is_e:
            et=Image.new("RGBA",(160,160),(0,0,0,0))
            ImageDraw.Draw(et).text((10,10),part,font=emoji,embedded_color=True)
            et=et.crop(et.getbbox()).resize((44,44),Image.LANCZOS)
            tmp.paste(et,(x,34),et); x+=52
        else:
            d.text((x,38),part,font=serif,fill=(245,245,245,255)); x+=int(d.textlength(part,font=serif))
    return tmp.crop(tmp.getbbox())
HEAD=header()

# word sprites + layout for big lines: rows of words, hero huge
def layout_big(words):
    items=[]
    for w,t in words:
        hero=w in HERO
        size=175 if hero else 66
        color=(198,24,40) if hero else (245,245,245)
        items.append((sprite(w,os.path.join(FONTS,"Anton-Regular.ttf"),size,color),t,hero))
    # place: flow rows centered, hero on own row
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
    if total_h>415:
        k=415/total_h
        rows=[[(sp.resize((max(1,int(sp.width*k)),max(1,int(sp.height*k))),Image.LANCZOS),t,hero) for sp,t,hero in r] for r in rows]
    placed=[]; y=BAND_Y+24
    for r in rows:
        total=sum(sp.width for sp,_,_ in r)+24*(len(r)-1)
        rh=max(sp.height for sp,_,_ in r)
        x=(W-total)/2
        for sp,t,hero in r:
            placed.append((sp,x+sp.width/2,y+rh/2,t,hero))
            x+=sp.width+24
        y+=rh+14
    return placed

def note_sprite(words):
    text=" ".join(w for w,_ in words)
    mid=len(text)//2
    cut=text.rfind(" ",0,mid+4)
    l1,l2=text[:cut]+",",text[cut+1:]+","
    nw,nh=470,300
    note=Image.new("RGBA",(nw+40,nh+40),(0,0,0,0)); d=ImageDraw.Draw(note)
    d.rounded_rectangle([20,20,nw+20,nh+20],6,fill=(238,232,216,255))
    for y in range(70,nh+10,34): d.line([(36,y),(nw+4,y)],fill=(180,175,160,255),width=2)
    for y in (80,140,200,260): d.ellipse([38,y,50,y+12],fill=(150,145,130,255))
    size=34
    while size>20:
        f=ImageFont.truetype(os.path.join(FONTS,"Poppins-ExtraBold.ttf"),size)
        if max(f.getlength(l1),f.getlength(l2))<=380: break
        size-=2
    d.rectangle([78,86,78+int(d.textlength(l1,font=f))+16,132],fill=(250,230,90,255))
    d.rectangle([78,140,78+int(d.textlength(l2,font=f))+16,186],fill=(250,230,90,255))
    d.text((84,88),l1,font=f,fill=(20,20,20,255))
    d.text((84,142),l2,font=f,fill=(20,20,20,255))
    return note.rotate(4,expand=True,resample=Image.BICUBIC)

SPR=[]
for st,en,img,cut,kind,words in DATA:
    if kind=="big": SPR.append(layout_big(words))
    elif kind=="note": SPR.append(note_sprite(words))
    else: SPR.append([(sprite(w,os.path.join(FONTS,"Poppins-ExtraBold.ttf"),30,(245,245,245)),t) for w,t in words])

def paste(f,s,cx,cy,al,scale=1.0):
    if al<=0: return
    if scale!=1.0: s=s.resize((max(1,int(s.width*scale)),max(1,int(s.height*scale))),Image.LANCZOS)
    a=s.split()[3].point(lambda v:int(v*al)); s=s.copy(); s.putalpha(a)
    f.paste(s,(int(cx-s.width/2),int(cy-s.height/2)),s)

def frame(t):
    f=Image.new("RGBA",(W,H),(0,0,0,255))
    idx=None
    for i,(st,en,*_) in enumerate(DATA):
        if st-0.45<=t<en: idx=i; break
    if idx is None: idx=0 if t<DATA[0][0] else len(DATA)-1
    st,en,img,cut,kind,words=DATA[idx]
    u=max(0.0,min(1.0,(t-st)/(en-st)))
    fade=smooth((t-(st-0.45))/0.45)*smooth((en-t)/0.45)
    band=band_crop(img,u)
    if kind=="note": band=band.filter(ImageFilter.GaussianBlur(3))
    band=band.point(lambda v:int(v*(0.15+0.85*fade)))
    f.paste(band,(0,BAND_Y))
    if kind=="big":
        for sp,cx,cy,wt,hero in SPR[idx]:
            al=smooth((t-wt-DELAY)/0.3)*smooth((en-t)/0.4)
            paste(f,sp,cx,cy,al,scale=1.0+0.10*(1-smooth((t-wt-DELAY)/0.35)))
        c=cut.copy(); a=c.split()[3].point(lambda v:int(v*fade)); c.putalpha(a)
        f.paste(c,(0,BAND_Y),c)
    elif kind=="note":
        al=smooth((t-st-DELAY)/0.4)*smooth((en-t)/0.4)
        paste(f,SPR[idx],W/2,BAND_Y+BAND_H/2+int(24*(1-al)),al,scale=0.92+0.08*al)
    else:
        items=SPR[idx]
        total=sum(sp.width for sp,_ in items)+14*(len(items)-1)
        x=(W-total)/2
        for sp,wt in items:
            al=smooth((t-wt-DELAY)/0.3)*smooth((en-t)/0.4)
            paste(f,sp,x+sp.width/2,BAND_Y+BAND_H-30,al)
            x+=sp.width+14
    paste(f,HEAD,W/2,318,1.0)
    return f

out="bikhra-full-silent.mp4"
p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
 "-r",str(FPS),"-i","-","-c:v","libx264","-crf","21","-preset","medium","-pix_fmt","yuv420p",out],stdin=subprocess.PIPE)
for i in range(int(DUR*FPS)):
    p.stdin.write(frame(i/FPS).convert("RGB").tobytes())
p.stdin.close(); p.wait(); print("silent done")
