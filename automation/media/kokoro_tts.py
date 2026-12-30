"""CPU narration with word cues from Kokoro's synthesis tokens."""
import os
import re
import tempfile


def generate_audio(text, output_path, *, directed=False):
    import torch
    torch.set_num_threads(2)
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    from moviepy.editor import AudioFileClip
    from spacy.util import is_package

    if not is_package('en_core_web_sm'):
        raise RuntimeError('Install the English pronunciation model: python -m spacy download en_core_web_sm')

    sample_rate = 24000
    voice = (os.getenv('KOKORO_SHORT_VOICE', 'af_heart') if directed
             else os.getenv('KOKORO_VOICE', 'am_michael'))
    speed = float(os.getenv('KOKORO_SPEED', '0.96'))
    pipeline = KPipeline(repo_id='hexgrad/Kokoro-82M', lang_code='b' if voice.startswith('b') else 'a', device='cpu')
    parts, offsets = [], []
    samples = 0
    from ..content.directed_short import beats, delivery
    phrases = beats(text) if directed else [text]
    for index, phrase in enumerate(phrases):
        direction = delivery(index, len(phrases)) if directed else {'pace':speed, 'pause':0, 'gain':0}
        phrase_start = samples
        for result in pipeline(phrase, voice=voice, speed=direction['pace']):
            if result.audio is None:
                continue
            raw = result.audio.detach().cpu().numpy() if hasattr(result.audio, 'detach') else np.asarray(result.audio)
            trim_start, trim_stop = 0, len(raw)
            if directed:
                active = np.flatnonzero(np.abs(raw) > .006)
                if not len(active):
                    continue
                trim_start = max(0, int(active[0])-720)
                trim_stop = min(len(raw), int(active[-1])+1320)
            cut = raw[trim_start:trim_stop].copy() * 10**(direction['gain']/20)
            fade = min(72, len(cut)//2)
            if directed and fade:
                ramp = np.linspace(0, 1, fade)
                cut[:fade] *= ramp
                cut[-fade:] *= ramp[::-1]
            tokens = result.tokens or []
            group = []
            for token_index, token in enumerate(tokens):
                group.append(token)
                if not token.whitespace and token_index < len(tokens) - 1:
                    continue
                timed = [item for item in group if item.start_ts is not None and item.end_ts is not None]
                word = ''.join(item.text for item in group).strip()
                if timed and re.search(r'\w', word):
                    start = max(0.0, timed[0].start_ts - trim_start / sample_rate)
                    end = min(len(cut) / sample_rate, timed[-1].end_ts - trim_start / sample_rate)
                    if end > start:
                        offsets.append({'word': word, 'start': samples / sample_rate + start,
                                        'duration': end - start})
                group = []
            parts.append(cut)
            samples += len(cut)
        if samples == phrase_start:
            raise RuntimeError('Kokoro produced no audio for a narration beat')
        pause = round(sample_rate * direction['pause'])
        if pause:
            parts.append(np.zeros(pause, dtype=np.float32))
            samples += pause

    if not parts or not offsets:
        raise RuntimeError('Kokoro produced no audio or word cues')
    with tempfile.TemporaryDirectory() as temp_dir:
        wav = os.path.join(temp_dir, 'narration.wav')
        sf.write(wav, np.concatenate(parts), sample_rate)
        with AudioFileClip(wav) as clip:
            clip.write_audiofile(output_path, codec='libmp3lame', logger=None)
    return output_path, offsets
