"""Match the approved editorial voice mix, keeping already-rendered pixels intact."""
from pathlib import Path
import os
import subprocess

FILTER = ('highpass=f=72,equalizer=f=190:t=q:w=0.8:g=1.2,'
          'treble=f=6900:g=-1.7,acompressor=threshold=0.135:ratio=1.55:attack=20:release=90,'
          'loudnorm=I=-16:TP=-1.5:LRA=9')

def normalize_video_narration(output_path):
    path=Path(output_path)
    temp=path.with_name(path.stem+'-normalized-tmp.mp4')
    try:
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(path),
                        '-map','0:v:0','-map','0:a:0','-c:v','copy','-af',FILTER,
                        '-c:a','aac','-ar','48000','-b:a','160k','-shortest',
                        '-movflags','+faststart',str(temp)],check=True,timeout=120)
        if not temp.is_file() or not temp.stat().st_size:
            raise RuntimeError('Could not normalize directed narration')
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)
