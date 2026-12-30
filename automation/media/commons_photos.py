"""Bounded, free Wikimedia Commons still-photo sourcing for directed Shorts.

Metadata makes a candidate eligible; the existing strict visual relevance
validator must still approve it. No logos, charts, videos or AI media.
"""
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image

ENDPOINT = 'https://commons.wikimedia.org/w/api.php'
STOP = {'a','an','the','of','in','on','with','at','photo','photograph','image','science',
        'scientific','real','close','up','view','stock','background','picture','and'}
BAD = re.compile(r'\b(?:diagram|chart|graph|logo|icon|flag|map|illustration|drawing|AI.generated)\b',re.I)

def _text(value):
    return html.unescape(re.sub(r'<[^>]*>',' ',str(value or ''))).strip()

def _tokens(value):
    return {w.rstrip('s') for w in re.findall(r'[a-z0-9]+',str(value).casefold()) if w not in STOP and len(w)>2}

def eligible(info, title, query):
    meta=info.get('extmetadata') or {}
    def val(key): return _text(meta.get(key,{}).get('value'))
    license_name=val('LicenseShortName')
    if not re.fullmatch(r'CC BY (?:2\.0|2\.5|3\.0|4\.0)|CC0 1\.0|Public domain',license_name,re.I):
        return None
    artist=val('Artist')
    license_url=val('LicenseUrl') or ('https://creativecommons.org/publicdomain/mark/1.0/' if license_name.lower()=='public domain' else '')
    subject=_tokens(query)
    actual=_tokens(title+' '+val('ImageDescription')+' '+val('Categories'))
    if len(subject)<2 or len(subject & actual)<2 or BAD.search(title) or not artist or not license_url:
        return None
    if info.get('mime') not in ('image/jpeg','image/png') or min(info.get('width',0),info.get('height',0))<420:
        return None
    image_url=info.get('thumburl') or info.get('url')
    page_url=info.get('descriptionurl')
    if urlparse(image_url or '').hostname not in {'upload.wikimedia.org','thumb.wikimedia.org'} or urlparse(page_url or '').hostname!='commons.wikimedia.org':
        return None
    return {'provider':'Wikimedia Commons','creator':artist,'license_label':license_name,
            'license':license_url,'url':page_url,'download_url':image_url,'photographic_evidence':True}

def fetch_photos(query,count,directory,prefix):
    if len(_tokens(query))<2:
        return []
    headers={'User-Agent':'DailyDeepSpace/1.0 (science education; attribution preserved)'}
    result=[]
    try:
        response=requests.get(ENDPOINT,params={'action':'query','format':'json','generator':'search',
            'gsrnamespace':6,'gsrsearch':str(query)[:100],'gsrlimit':min(12,max(4,count*3)),
            'prop':'imageinfo','iiprop':'url|size|mime|extmetadata','iiurlwidth':1280},headers=headers,timeout=12)
        response.raise_for_status()
        for page in response.json().get('query',{}).get('pages',{}).values():
            info=next(iter(page.get('imageinfo',[])),{})
            meta=eligible(info,page.get('title',''),query)
            if not meta:
                continue
            image_url=meta.pop('download_url')
            path=Path(directory)/f'{prefix}_commons_{len(result)}.img'
            try:
                with requests.get(image_url,headers=headers,timeout=15,stream=True) as download:
                    download.raise_for_status()
                    size=0
                    with path.open('wb') as out:
                        for chunk in download.iter_content(65536):
                            size+=len(chunk)
                            if size>8_000_000:
                                raise ValueError('Photo too large')
                            out.write(chunk)
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    converted=image.convert('RGB')
                    if min(converted.size)<420:
                        raise ValueError('Photo too small')
                    final=path.with_suffix('.jpg')
                    converted.save(final,quality=90)
                path.unlink(missing_ok=True)
                meta['changes']='Resized/recompressed for display if needed'
                Path(str(final)+'.source.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
                result.append(str(final))
                if len(result)>=count:
                    break
            except (requests.RequestException,OSError,ValueError,Image.DecompressionBombError):
                path.unlink(missing_ok=True)
    except (requests.RequestException,ValueError,TypeError):
        return result
    return result
