"""Reviewed source-first episodes for previously under-sourced evergreen stories.

The manifest is repo-owned, not model output. Only exact topic matches may use
reviewed photographs and authored scientific diagrams. Other topics use the
normal directed writer, real media verification, and visual quality gate.
"""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent / 'reviewed'
ART = {'glass-stress', 'glass-crack'}

def normalize(topic):
    return ' '.join(re.findall(r"\w+", str(topic).replace('’', "'").casefold()))

def load_episode(topic):
    for path in ROOT.glob('*.json'):
        pack = json.loads(path.read_text(encoding='utf-8'))
        if normalize(pack['topic']) == normalize(topic):
            return pack
    return None

def script_for(pack):
    return '\n'.join(scene['narration'] for scene in pack['scenes'])

def draw_diagram(art, progress):
    """Original schematic: colors indicate qualitative stress, not measurements."""
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    im = Image.new('RGB', (960, 790), '#f7fbfc')
    d = ImageDraw.Draw(im)
    fonts = Path(__file__).resolve().parents[1] / 'fonts'
    def f(n, bold=True):
        return ImageFont.truetype(str(fonts/('Barlow-Bold.ttf' if bold else 'Barlow-Regular.ttf')), n)
    def line(points, color='#205c76', width=8):
        d.line(points, fill=color, width=width, joint='curve')
    def arrow(start, end, color, width=6):
        import math
        line([start,end], color, width)
        angle=math.atan2(end[1]-start[1],end[0]-start[0])
        size=18
        points=[end, (end[0]-size*math.cos(angle-.48),end[1]-size*math.sin(angle-.48)),
                (end[0]-size*math.cos(angle+.48),end[1]-size*math.sin(angle+.48))]
        d.polygon(points,fill=color)
    d.text((480,54), 'ILLUSTRATION · NOT TO SCALE', font=f(24), fill='#205c76', anchor='mm')
    # Large original cutaway of a glass tadpole, not a generic icon or stock image.
    body=[(105,380),(110,323),(132,274),(172,231),(224,205),(282,196),(340,201),
          (392,223),(438,259),(490,308),(545,345),(605,366),(682,378),(859,386),
          (682,397),(605,410),(545,433),(490,469),(438,506),(392,541),(340,561),
          (282,567),(224,558),(172,532),(132,490),(110,438)]
    d.polygon(body,fill='#3d8493',outline='#205c76',width=5)
    core=[(151,380),(161,328),(187,283),(229,252),(284,241),(337,248),(383,270),
          (430,305),(486,346),(540,372),(620,387),(540,405),(486,434),(430,469),
          (383,501),(337,516),(284,520),(229,509),(187,478),(161,432)]
    d.polygon(core,fill='#f0c880',outline='#b77a29',width=3)
    if art == 'glass-stress':
        for start,end in [((200,147),(218,215)),((350,147),(330,213)),((200,617),(218,552)),((350,617),(330,552))]:
            arrow(start,end,'#205c76')
        if progress > .28:
            arrow((293,380),(209,380),'#9a5b0e')
            arrow((293,380),(378,380),'#9a5b0e')
        d.text((480,103),'Surface: compressed',font=f(43),fill='#205c76',anchor='mm')
        d.text((480,674),'Interior: in tension',font=f(43),fill='#8b530d',anchor='mm')
    elif art == 'glass-crack':
        crack=[(813,389),(699,392),(632,376),(538,416),(480,352),(413,402),(355,336),(277,419),(205,358)]
        portion=max(2,min(len(crack),round(progress*(len(crack)-1))+1))
        line(crack[:portion],'#c74739',9)
        if portion > 4:
            line([(480,352),(430,306),(398,276)],'#c74739',6)
            line([(413,402),(380,449),(344,491)],'#c74739',6)
        if portion > 7:
            line([(277,419),(248,471),(225,507)],'#c74739',6)
            line([(277,419),(257,340),(274,258)],'#c74739',6)
        d.text((480,103),'Crack propagation',font=f(43),fill='#a13f34',anchor='mm')
        d.text((480,674),'From tail to interior',font=f(40),fill='#205c76',anchor='mm')
    else:
        raise ValueError('Unknown reviewed scientific diagram')
    d.text((480,750),'Qualitative schematic, based on published research',font=f(24,False),fill='#205c76',anchor='mm')
    return np.asarray(im)

def build_manifest(pack, output_dir):
    # Local original art only; no audio, network or publication actions.
    from moviepy.editor import VideoClip
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    scenes=[]
    for index, original in enumerate(pack['scenes']):
        scene = {key:original[key] for key in ('narration','scene_title','scene_label')}
        if original['kind']=='photo':
            path=ROOT/original['file']
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=original['sha256']:
                raise ValueError('Reviewed photo is missing or changed')
            scene.update(visual_type='image',asset_type='image',asset_path=str(path),source=dict(original['source']))
        else:
            art=original.get('art')
            if art not in ART:
                raise ValueError('Unreviewed diagram')
            path=output_dir/f'{art}.mp4'
            clip=VideoClip(lambda t, art=art: draw_diagram(art, min(1,t/3.5)),duration=5)
            try:
                clip.write_videofile(str(path),fps=24,codec='libx264',audio=False,threads=1,preset='fast',logger=None)
            finally:
                clip.close()
            scene.update(visual_type='reviewed_animation',asset_type='animation',asset_path=str(path),
                         reviewed_art=art,asset_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                         source={'provider':'Daily Deep Space','kind':'authored explanatory schematic','photographic_evidence':False})
        scenes.append(scene)
    manifest = {'topic':pack['topic'],'directed_short':True,'reviewed_episode':True,'scenes':scenes}
    (output_dir/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf8')
    return manifest

def valid_reviewed_animation(scene, topic):
    if scene.get('visual_type')!='reviewed_animation' or scene.get('asset_type')!='animation':
        return False
    pack=load_episode(topic)
    if not pack:
        return False
    if not any(s.get('kind')=='diagram' and s.get('art')==scene.get('reviewed_art')
               and s['narration']==scene.get('narration') for s in pack['scenes']):
        return False
    path=Path(scene.get('asset_path') or '')
    return (path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==scene.get('asset_sha256'))

def publication_notes(pack):
    notes = ['Research: '+url for url in pack['sources']]
    for scene in pack['scenes']:
        if scene['kind']=='photo':
            s=scene['source']
            notes.append(f"Photo: {s['creator']} · {s['license_label']} · {s['url']} · {s['license']}"+
                         (' · '+s['changes'] if s.get('changes') else ''))
    notes.append('Original diagrams are qualitative illustrations, not measured footage.')
    return '\n'.join(notes)
