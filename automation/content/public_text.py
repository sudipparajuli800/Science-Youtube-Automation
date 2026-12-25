"""Plain text at publishing boundaries, independent of model formatting."""
import re


def plain_public_text(value):
    text = '' if value is None else str(value)
    # Preserve the meaning of mathematical operators while removing emphasis stars.
    text = re.sub(r'(\d)\s*\*\*\s*(\d)', r'\1^\2', text)
    text = re.sub(r'(\d)\s*\*\s*(\d)', r'\1 × \2', text)
    text = text.replace('\\*', '').replace('*', '')
    text = re.sub(r'[ \t]+', ' ', text)
    return '\n'.join(line.rstrip() for line in text.splitlines()).strip()


def overlay_headline(value, topic, caption):
    """Prefer a concise grounded headline; safely fall back to the actual topic."""
    candidate = plain_public_text(value).strip('"\' ')
    candidate = re.sub(r'#\w+|https?://\S+', '', candidate).strip()
    numbers = set(re.findall(r'\d+(?:\.\d+)?', caption))
    if (not 2 <= len(candidate.split()) <= 8 or len(candidate) > 70 or '\n' in candidate
            or not set(re.findall(r'\d+(?:\.\d+)?', candidate)) <= numbers):
        candidate = plain_public_text(topic)
        candidate = ' '.join(candidate.split()[:8])[:70].strip()
    if any(len(word) > 32 for word in candidate.split()):
        candidate = ''
    return candidate or 'A closer look at science'


def instagram_caption(value):
    """Keep complete sentences/words inside Instagram's 2,200-character limit."""
    text = plain_public_text(value)
    if len(text) <= 2200:
        return text
    prefix = text[:2199]
    endings = list(re.finditer(r'[.!?](?:\s|$)', prefix))
    if endings and endings[-1].end() >= 1600:
        return prefix[:endings[-1].start() + 1].rstrip()
    return prefix.rsplit(' ', 1)[0].rstrip(' ,;:') + '…'


def science_video_title(topic, narration):
    """Use a complete opening question when it names a relevant subject."""
    topic = " ".join(plain_public_text(topic).split()).strip('" ')
    opening = re.split(r'(?<=[!?])\s+|(?<=\.)\s+', plain_public_text(narration), maxsplit=2)
    terms = {term for term in re.findall(r"[^\W_]+", topic.casefold()) if len(term) >= 4}
    for sentence in opening[:2]:
        candidate = " ".join(sentence.split()).strip('" ')
        words = set(re.findall(r"[^\W_]+", candidate.casefold()))
        if candidate.endswith("?") and 12 <= len(candidate) <= 100 and terms & words:
            return candidate
    if len(topic) <= 100:
        return topic or "A closer look at science"
    prefix = topic[:100].rsplit(" ", 1)[0] if " " in topic[:100] else topic[:99]
    return prefix.rstrip(" ,:;–—-")[:99] + "…"
