"""The directed Shorts format: one observation, one mechanism, one payoff.

The sentence/beat text is program-owned, for both audio and visual planning.
"""
import re

WORDS = re.compile(r"\b[\w’'-]+\b")

def beats(script):
    # Prefer explicit visual beats; older callers may provide plain paragraphs.
    lines = [line.strip() for line in str(script).splitlines() if line.strip()]
    if 3 <= len(lines) <= 5 and all(3 <= len(WORDS.findall(x)) <= 24 for x in lines):
        return lines
    sentences = re.split(r'(?<=[.!?])\s+', ' '.join(lines))
    result, pending = [], ''
    for sentence in sentences:
        if not sentence.strip():
            continue
        candidate = (pending + ' ' + sentence).strip()
        if len(WORDS.findall(candidate)) < 6:
            pending = candidate
        else:
            result.append(candidate)
            pending = ''
    if pending:
        if result:
            result[-1] += ' ' + pending
        else:
            result = [pending]
    return result

def valid_short(script):
    lines = beats(script)
    return (30 <= len(WORDS.findall(script)) <= 75 and 3 <= len(lines) <= 5
            and all(3 <= len(WORDS.findall(line)) <= 24 for line in lines)
            and len(set(lines)) == len(lines)
            and not re.search(r'\b(?:subscribe|smash that like|mind[- ]blowing|welcome back)\b',script,re.I))

def shot_heading(candidate, narration, fallback):
    """Reject new numerical or subject claims in model-proposed scene headings."""
    title = ' '.join(str(candidate or '').strip().split())
    if (2 <= len(title.split()) <= 8 and len(title) <= 65
            and set(WORDS.findall(title.casefold())) <= set(WORDS.findall(str(narration).casefold()))):
        return title
    # Prefer the actual topic to a sentence fragment when no grounded heading exists.
    return ' '.join(str(fallback).strip().split()[:8])

def delivery(index, count):
    # Short explicit pauses and a slight pace shift at the reveal.
    if index == 0:
        return {'pace': 1.04, 'pause': .38, 'gain': .15}
    if index == count - 1:
        return {'pace': 1.01, 'pause': .20, 'gain': .40}
    return {'pace': 1.05, 'pause': .23, 'gain': 0.0}
