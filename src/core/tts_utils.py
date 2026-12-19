import re
from typing import List


def normalize_tts_text(text: str) -> str:
    """Strip wave dashes and lone 哦 so child TTS does not jump or chop."""
    if not text:
        return text
    t = text.strip()
    t = t.replace("～", "，").replace("~", "，").replace("〜", "，")
    t = t.replace("…", "，").replace("...", "，")
    if re.fullmatch(r"[哦喔噢啊呀]+[，。！？]*", t):
        return "嗯，我在听。"
    t = re.sub(r"哦[，。！？]*", "，", t)
    t = re.sub(r"[，]{2,}", "，", t)
    t = re.sub(r"^[，。\s]+", "", t)
    t = re.sub(r"[，。\s]+$", lambda m: "。" if "。" in m.group(0) or "，" in m.group(0) else "", t)
    return (t.strip() or text.strip())


def split_text_into_chunks(text: str, max_chunk_len: int = 120) -> List[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chunk_len:
        return [text]

    sentences = re.split(r'([。！？；\n!?;]+)', text)
    chunks = []
    current_chunk = ""

    for i in range(0, len(sentences), 2):
        sentence = sentences[i]
        delimiter = sentences[i + 1] if i + 1 < len(sentences) else ""
        part = sentence + delimiter
        if not part.strip():
            continue

        if len(current_chunk) + len(part) <= max_chunk_len:
            current_chunk += part
        else:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            current_chunk = part

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    final_chunks = []
    for c in chunks:
        if len(c) <= max_chunk_len:
            final_chunks.append(c)
        else:
            for idx in range(0, len(c), max_chunk_len):
                sub = c[idx:idx + max_chunk_len]
                if sub.strip():
                    final_chunks.append(sub.strip())

    return final_chunks
