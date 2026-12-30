"""Editorial light-theme layout for production Shorts using verified media.

The layout follows the approved pale blue/ink review palette but never fixes an
episode's title, subjects or images in code. Assets stay uncropped so the subject
is visible. All narration is supplied by the existing timed caption renderer.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import CompositeVideoClip, ImageClip, VideoFileClip, vfx

BG = '#f1f7fa'
ACCENT = '#205c76'
INK = '#102b3e'
EDGE = '#dceaf2'
SIZE = (1080, 1920)
# Reserve the existing 70%-height caption track and bottom UI safe area.
MEDIA_BOX = (75, 390, 1005, 1250)


def _font(size, bold=True):
    return ImageFont.truetype(str(Path(__file__).resolve().parents[1] / 'fonts' /
                                  ('Barlow-Bold.ttf' if bold else 'Barlow-Regular.ttf')), size)


def _wrapped(draw, text, max_width, max_lines=2):
    words = str(text).replace('*', '').split()
    for size in range(69, 33, -2):
        font = _font(size)
        lines, current = [], ''
        for word in words:
            candidate = (current + ' ' + word).strip()
            if current and draw.textlength(candidate, font=font) > max_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        if (len(lines) <= max_lines and (len(lines) == 1 or font.size <= 55)
                and all(draw.textlength(line,font=font) <= max_width for line in lines)):
            return font, lines
    # Rare long topics shouldn't clip or overflow the video safe area.
    font = _font(34)
    text = ' '.join(words)
    while text and draw.textlength(text + '…', font=font) > max_width:
        text = text[:-1]
    return font, [text.rstrip() + '…']


def card(topic, scene, size=SIZE):
    if size != SIZE:
        raise ValueError('Light Shorts layout expects 1080 x 1920')
    image = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(image)
    # Same quiet dot texture and white card as the approved science review.
    for y in range(365, 1280, 43):
        for x in range(36, 1040, 43):
            d.ellipse((x, y, x + 3, y + 3), fill=EDGE)
    d.rounded_rectangle((75, 78, 800, 153), radius=23, fill='white', outline=EDGE, width=3)
    d.text((100, 114), 'DAILY DEEP SPACE', font=_font(35), fill=ACCENT, anchor='lm')
    label = 'AUTHORED EXPLAINER' if scene.get('visual_type') in ('animation','reviewed_animation') else (
        'AI-GENERATED ILLUSTRATION' if (scene.get('source') or {}).get('generated') else 'SCIENCE / EXPLAINED')
    label = scene.get('scene_label') or label
    d.text((76, 198), label, font=_font(30), fill=ACCENT)
    font, lines = _wrapped(d, str(scene.get('scene_title') or topic), 930)
    for index, line in enumerate(lines):
        d.text((75, 244 + index * (font.size + 3)), line, font=font, fill=INK)
    d.rounded_rectangle((60, 375, 1020, 1265), radius=32,
                        fill='white', outline=EDGE, width=3)
    source = scene.get('context_source') or scene.get('source') or {}
    creator = source.get('creator')
    if creator:
        credit = f"{source.get('provider', 'Image')}: {creator}"
        if source.get('license_label'):
            credit += f" · {source['license_label']}"
        # Barlow lacks Cyrillic in some builds; preserve original author spelling.
        unicode_fonts = [Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),Path('C:/Windows/Fonts/arial.ttf')]
        face = next((p for p in unicode_fonts if p.is_file()),None)
        credit_font=ImageFont.truetype(str(face),25) if face else _font(26,False)
        while len(credit)>1 and d.textlength(credit,font=credit_font)>920:
            credit=credit[:-1]
        d.text((80,1280),credit,font=credit_font,fill=ACCENT)
    return image


def render_light_visual(scene, duration, topic, content=None):
    """Frame a verified source. Accept an existing diagram clip for context scenes."""
    if duration <= 0:
        raise ValueError('Scene duration must be positive')
    path = scene.get('asset_path')
    base = ImageClip(np.asarray(card(topic, scene))).set_duration(duration)
    if content is None:
        if not path or not Path(path).is_file():
            base.close()
            raise ValueError('No verified source for light-theme scene')
        if path.lower().endswith(('.mp4', '.mov', '.webm', '.mkv', '.avi')):
            source = VideoFileClip(path).without_audio()
            if source.duration < duration and scene.get('visual_type') == 'reviewed_animation':
                # Keep the finished explanatory diagram on screen, not a reset to its opening.
                content=source.fl_time(lambda t:min(t,max(0,source.duration-1/24))).set_duration(duration)
            else:
                content=source.fx(vfx.loop,duration=duration) if source.duration < duration else source.subclip(0,duration)
        else:
            source = ImageClip(path).set_duration(duration)
            content = source
    else:
        source = content
        if scene.get('context_path'):
            # The legacy overlay centers its diagram within 31–71% of the
            # source portrait. Keep this central area large inside the card;
            # the card owns the title, while the diagram remains legible.
            content = content.crop(y1=int(content.h * .26), y2=int(content.h * .76))
    x1,y1,x2,y2 = MEDIA_BOX
    scale = min((x2-x1)/content.w, (y2-y1)/content.h)
    target = (max(1,round(content.w*scale)), max(1,round(content.h*scale)))
    # MoviePy 1.x's PIL fallback uses the removed Image.ANTIALIAS symbol.
    # Use public Pillow resampling directly, without modifying global modules.
    fitted = content.fl_image(lambda frame: np.asarray(Image.fromarray(frame).resize(
        target, Image.Resampling.LANCZOS)))
    fitted = fitted.set_position((x1 + (x2-x1-fitted.w)/2, y1 + (y2-y1-fitted.h)/2))
    composite = CompositeVideoClip([base, fitted], size=SIZE).set_duration(duration)
    close = composite.close
    def close_all():
        close()
        source.close()
        base.close()
    composite.close = close_all
    return composite
