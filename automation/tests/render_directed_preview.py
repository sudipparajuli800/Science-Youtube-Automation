"""No-publish, silent visual preview with approximate word timings.
Uses the same exact-topic reviewed manifest and production renderer as scheduled Shorts.
"""
import json
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
from automation.media.reviewed_short import load_episode,build_manifest,script_for
from automation.media.visual_quality import check_visual_quality
from automation.media.video_shorts import VideoShortsGenerator

def main(output, narrate=False):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    pack=load_episode('Prince Rupert’s Drop Detonation Shockwaves')
    manifest=build_manifest(pack,output/'assets')
    offsets=[];t=0.
    for scene in pack['scenes']:
        words=scene['narration'].split()
        for word in words:
            duration=max(.25,min(.6,.12+len(word)*.045))
            offsets.append({'word':word,'start':t,'duration':duration})
            t+=duration
        t+=.28
    check_visual_quality(manifest)
    if narrate:
        # Identical production narrator, real word cues, no music or public upload.
        from automation.media.kokoro_tts import generate_audio
        audio, offsets=generate_audio(script_for(pack),str(output/'narration.mp3'),directed=True)
        filename='directed-preview-narrated.mp4'
    else:
        audio=output/'silent.wav'
        sf.write(audio,np.zeros(round(t*24000),dtype=np.float32),24000)
        filename='directed-preview-with-silent-track.mp4'
    VideoShortsGenerator().create_shorts_from_scenes(
        manifest,str(audio),str(output/filename),offsets,
        {'theme':'light','channel_name':'Daily Deep Space','music_volume':0,'directed_audio':narrate},pack['title'])
    (output/'script.txt').write_text(script_for(pack),encoding='utf8')
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf8')

if __name__=='__main__':
    main(sys.argv[1], narrate='--narrate' in sys.argv[2:])
