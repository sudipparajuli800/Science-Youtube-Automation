"""Render a captioned vertical review Short from a directed scene manifest."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE=(720,1280)
FPS=24
RATE=24000

def font(size,bold=False):
    paths=[
        Path('C:/Windows/Fonts')/('arialbd.ttf' if bold else 'arial.ttf'),
        Path('/usr/share/fonts/truetype/dejavu')/('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'),
    ]
    return ImageFont.truetype(str(next(path for path in paths if path.is_file())),size)

def wrap(text,draw,face,width):
    lines=[]
    current=''
    for word in text.split():
        candidate=f'{current} {word}'.strip()
        if current and draw.textlength(candidate,font=face)>width:
            lines.append(current)
            current=word
        else:
            current=candidate
    return lines+[current]

def generate(manifest,wav):
    import torch
    from kokoro import KPipeline
    torch.set_num_threads(2)
    pipeline=KPipeline(repo_id='hexgrad/Kokoro-82M',lang_code=manifest['language'],device='cpu')
    voice=manifest['voice']
    if bank:=os.environ.get('KOKORO_VOICE_BANK'):
        with np.load(bank) as voices:
            voice=torch.from_numpy(voices[voice])
    sections=[]
    timings=[]
    offset=0
    for scene in manifest['scenes']:
        tokens=[]
        for beat in scene['beats'] if 'beats' in scene else [scene]:
            for result in pipeline(beat['line'],voice=voice,speed=beat['pace']):
                if result.audio is None:
                    continue
                raw=result.audio.detach().cpu().numpy()
                active=np.flatnonzero(np.abs(raw)>.006)
                if not len(active):
                    continue
                start=max(0,int(active[0])-720)
                stop=min(len(raw),int(active[-1])+1320)
                cut=raw[start:stop].copy()*10**(beat.get('gain',0)/20)
                ramp=np.linspace(0,1,72)
                cut[:72]*=ramp
                cut[-72:]*=ramp[::-1]
                group=[]
                items=result.tokens or []
                for i,token in enumerate(items):
                    group.append(token)
                    if not token.whitespace and i<len(items)-1:
                        continue
                    word=''.join(part.text for part in group).strip()
                    timed=[part for part in group if part.start_ts is not None and part.end_ts is not None]
                    if timed and any(ch.isalnum() for ch in word):
                        tokens.append((word,(offset+max(0,timed[0].start_ts*RATE-start))/RATE,
                                       min(offset+len(cut),offset+timed[-1].end_ts*RATE-start)/RATE))
                    group=[]
                sections.append(cut)
                offset+=len(cut)
            pause=round(RATE*beat['pause'])
            sections.append(np.zeros(pause,dtype=np.float32))
            offset+=pause
        if not tokens:
            raise RuntimeError(f"No narration cues for {scene['title']}")
        timings.append((offset/RATE,tokens))
        print(f"Synthesized {scene['title']}",flush=True)
    sf.write(wav,np.concatenate(sections),RATE)
    return timings

def group_captions(tokens):
    groups=[]
    group=[]
    for token in tokens:
        if group and (len(group)>=5 or len(' '.join(t[0] for t in [*group,token]))>33):
            groups.append(group)
            group=[]
        group.append(token)
        if token[0].endswith(('.', '?','!')):
            groups.append(group)
            group=[]
    if group:
        groups.append(group)
    return groups

def card(manifest,scene,space):
    bg,accent,ink=('#f1f7fa','#205c76','#102b3e') if space else ('#f4f7ee','#31704e','#182e24')
    im=Image.new('RGB',SIZE,bg)
    d=ImageDraw.Draw(im)
    pale='#dceaf2' if space else '#dce8d8'
    for y in range(335,980,37):
        for x in range(30,700,37):
            d.ellipse((x,y,x+2,y+2),fill=pale)
    d.rounded_rectangle((48,56,672,111),radius=18,fill='white',outline=pale,width=2)
    d.text((69,83),manifest['channel'].upper(),font=font(22,True),anchor='lm',fill=accent)
    d.text((52,150),scene['label'],font=font(21,True),fill=accent)
    for i,row in enumerate(wrap(scene['title'],d,font(54,True),612)):
        d.text((50,186+i*60),row,font=font(54,True),fill=ink)
    d.rounded_rectangle((50,338,670,957),radius=28,fill='white',outline=pale,width=3)
    for i,row in enumerate(wrap(scene['note'],d,font(19),570)):
        d.text((73,902+i*22),row,font=font(19),fill=accent)
    return im,accent,ink

def football(d,art,p,accent,ink):
    if art=='corner':
        d.rounded_rectangle((103,395,618,869),radius=17,fill='#dcebd8',outline=accent,width=4)
        d.line((103,625,618,625),fill=accent,width=4)
        d.line((232,397,232,530,498,530,498,397),fill=accent,width=4)
        d.rectangle((319,378,410,395),outline=accent,width=4)
        d.arc((88,380,142,435),0,95,fill=accent,width=4)
        d.line((104,395,104,348),fill=ink,width=4)
        d.polygon([(105,348),(148,360),(105,374)],fill='#ce723e')
        d.ellipse((109,397,132,420),fill='white',outline=ink,width=3)
        d.arc((81,373,162,454),0,round(360*p),fill='#ce723e',width=4)
        return
    if art=='count':
        # The five highlighted steps represent the referee’s visible countdown.
        for i in range(5):
            x=94+i*108
            lit=i<=int(p*5)
            d.rounded_rectangle((x,530,x+96,682),radius=18,fill=accent if lit else '#e6eee3')
            d.text((x+48,605),str(5-i),font=font(58,True),fill='white' if lit else ink,anchor='mm')
        d.text((360,751),'REFEREE’S VISIBLE COUNT',font=font(23,True),fill=accent,anchor='mm')
        return
    d.arc((168,412,552,796),-90,269,fill='#dbe9d8',width=24)
    d.arc((168,412,552,796),-90,-90+round(360*p),fill=accent,width=24)
    d.text((360,596),'8' if art=='eight' else '?',font=font(172,True),fill=ink,anchor='mm')
    d.text((360,682),'SECONDS' if art=='eight' else 'SECONDS?',font=font(24,True),fill=accent,anchor='mm')

def saturn(d,art,p):
    # Render the front half of the bands over Saturn so rotation reads as a change of angle.
    opening={'rings':.40,'tilt':.40-.37*p,'edge':.018,'return':.02+.38*p}[art]
    cx,cy=360,616
    for r,color in [(247,'#bb9e74'),(227,'#dfc69c'),(208,'#947b61'),(186,'#ddc9a9')]:
        h=max(2,round(r*opening))
        d.ellipse((cx-r,cy-h,cx+r,cy+h),outline=color,width=7 if opening>.045 else 2)
    d.ellipse((248,504,472,728),fill='#e8c58a',outline='#9d794f',width=3)
    for offset,band in [(-72,'#f2d9ab'),(-42,'#d9a978'),(-12,'#f5dcb0'),(29,'#cca06a'),(67,'#e1bb80')]:
        half=round(math.sqrt(108**2-offset**2))
        d.line((cx-half,cy+offset,cx+half,cy+offset),fill=band,width=9)
    for r,color in [(247,'#bb9e74'),(227,'#dfc69c'),(208,'#947b61'),(186,'#ddc9a9')]:
        h=max(2,round(r*opening))
        d.arc((cx-r,cy-h,cx+r,cy+h),0,180,fill=color,width=7 if opening>.045 else 2)
    d.text((360,815),'EDGE-ON VIEW' if opening<.055 else 'RING PLANE',font=font(22,True),fill='#205c76',anchor='mm')

def video_frames(path):
    command=['ffmpeg','-v','error','-i',str(path),'-an','-vf',
             'fps=24,scale=572:475:force_original_aspect_ratio=increase,crop=572:475',
             '-pix_fmt','rgb24','-f','rawvideo','-']
    result=subprocess.run(command,capture_output=True,check=True).stdout
    stride=572*475*3
    return [Image.frombytes('RGB',(572,475),result[i:i+stride]) for i in range(0,len(result),stride)]


def photo(path):
    image=ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    return ImageOps.pad(image,(572,475),color='#111d26')


def render(manifest,wav,timing,output,media):
    space=manifest['language']=='a'
    process=subprocess.Popen([
        'ffmpeg','-v','error','-y','-f','rawvideo','-pixel_format','rgb24','-video_size','720x1280',
        '-framerate',str(FPS),'-i','-','-i',str(wav),'-c:v','libx264','-preset','fast','-crf','17',
        '-pix_fmt','yuv420p','-af','highpass=f=72,equalizer=f=190:t=q:w=0.8:g=1.2,treble=f=6900:g=-1.7,acompressor=threshold=0.135:ratio=1.55:attack=20:release=90,loudnorm=I=-16:TP=-1.5:LRA=9',
        '-c:a','aac','-b:a','160k','-movflags','+faststart',str(output)],stdin=subprocess.PIPE)
    first=0
    keeper=video_frames(media/'keeper-catch-source.mp4') if (media/'keeper-catch-source.mp4').is_file() else []
    keeper_still=photo(media/'keeper-catch.jpg') if (media/'keeper-catch.jpg').is_file() else None
    hubble=photo(media/'saturn-hubble.jpg') if (media/'saturn-hubble.jpg').is_file() else None
    for scene,(end,words) in zip(manifest['scenes'],timing):
        last=math.ceil(end*FPS)
        base,accent,ink=card(manifest,scene,space)
        groups=group_captions(words)
        for frame in range(first,last):
            time=frame/FPS
            progress=(frame-first)/max(1,last-first-1)
            im=base.copy()
            d=ImageDraw.Draw(im)
            art=scene['art']
            if art=='keeper' and (keeper or keeper_still):
                sample=frame-first
                if sample<len(keeper)*.70:
                    picture=keeper[sample]
                else:
                    picture=keeper_still or keeper[-1]
                im.paste(picture,(74,375))
            elif art=='hubble' and hubble:
                im.paste(hubble,(74,375))
            elif space:
                saturn(d,'edge' if art=='hubble' else art,progress)
            else:
                football(d,'timer' if art=='keeper' else art,progress,accent,ink)
            for i,group in enumerate(groups):
                next_start=groups[i+1][0][1] if i+1<len(groups) else end
                if group[0][1]<=time<min(next_start,group[-1][2]+.22):
                    face=font(36,True)
                    rows=wrap(' '.join(word[0] for word in group),d,face,548)
                    d.rounded_rectangle((50,1011,670,1130),radius=18,fill='white')
                    for j,row in enumerate(rows):
                        d.text((360,1070+(j-(len(rows)-1)/2)*42),row,font=face,fill=ink,anchor='mm')
                    break
            d.rectangle((55,1172,665,1177),fill='#dce5e6')
            d.rectangle((55,1172,55+round(610*time/timing[-1][0]),1177),fill=accent)
            process.stdin.write(im.tobytes())
        first=last
    process.stdin.close()
    if process.wait():
        raise RuntimeError('Video encoding failed')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--media',type=Path,default=Path('.'))
    args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        wav=Path(work)/'voice.wav'
        render(manifest,wav,generate(manifest,wav),args.output,args.media)

if __name__=='__main__':
    main()
