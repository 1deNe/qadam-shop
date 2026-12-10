import html
import re
from django.utils.html import strip_tags


def clean_text(text):
    return ' '.join(html.unescape(strip_tags(text)).split())


def split_text(text, max_chars=400):
    """Pack paragraphs, then sentences/words; hard split only oversized words."""
    if max_chars < 1:
        raise ValueError('max_chars must be positive')
    units = []
    for paragraph in re.split(r'\n\s*\n', text.strip()):
        paragraph = clean_text(paragraph)
        if len(paragraph) <= max_chars:
            if paragraph:
                units.append(paragraph)
            continue
        for sentence in re.split(r'(?<=[.!?])\s+', paragraph):
            if len(sentence) <= max_chars:
                units.append(sentence)
            else:
                for word in sentence.split():
                    units.extend(word[i:i + max_chars] for i in range(0, len(word), max_chars))
    chunks, current = [], ''
    for unit in units:
        if current and len(current) + 1 + len(unit) > max_chars:
            chunks.append(current)
            current = ''
        current = f'{current} {unit}'.strip()
    if current:
        chunks.append(current)
    return chunks
