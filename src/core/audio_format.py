def detect_audio_format(audio_bytes: bytes, content_type: str = "") -> str:
    """Detect audio container format from magic bytes or Content-Type header."""
    if audio_bytes and len(audio_bytes) >= 4:
        if audio_bytes[:4] == b"RIFF":
            return "wav"
        if audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
            return "webm"
        if audio_bytes[:4] == b"OggS":
            return "ogg"
        if audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
            return "mp3"
        if len(audio_bytes) >= 8 and audio_bytes[4:8] == b"ftyp":
            return "m4a"
    ct = (content_type or "").lower()
    for fmt in ("webm", "wav", "ogg", "mp3", "m4a", "mp4"):
        if fmt in ct:
            return "m4a" if fmt == "mp4" else fmt
    return "wav"
