import io
import threading
from src.logger import setup_logger

logger = setup_logger("core.audio_buffer")


class VoiceInteractionService:
    _instance = None
    MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB safety cap per upload

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._lock = threading.Lock()
        self._buffers = {}  # Dict[str, io.BytesIO]
        self._last_logged_size = {}  # Dict[str, int]

    def get_buffer(self, device_token: str) -> io.BytesIO:
        with self._lock:
            if device_token not in self._buffers:
                self._buffers[device_token] = io.BytesIO()
            return self._buffers[device_token]

    def clear_buffer(self, device_token: str):
        with self._lock:
            buf = self._buffers.pop(device_token, None)
            if buf is not None:
                buf.close()
            self._last_logged_size.pop(device_token, None)

    def append_chunk(self, device_token: str, chunk: bytes):
        buf = self.get_buffer(device_token)
        current_size = buf.tell()
        if current_size + len(chunk) > self.MAX_AUDIO_BYTES:
            raise ValueError("Audio payload exceeds maximum allowed size (25 MB)")
        is_first = current_size == 0
        buf.write(chunk)

        current_size = buf.tell()
        last_size = self._last_logged_size.get(device_token, 0)

        if is_first:
            logger.debug(f"[VoiceInteractionService] Started buffering voice stream for token {device_token[:5]}***. First chunk: {len(chunk)} bytes.")
            self._last_logged_size[device_token] = current_size
        elif current_size - last_size >= 512 * 1024:
            logger.debug(f"[VoiceInteractionService] Buffered {current_size} bytes total (passed 512KB milestone) for token {device_token[:5]}***.")
            self._last_logged_size[device_token] = current_size

    def get_full_audio(self, device_token: str) -> bytes:
        buf = self.get_buffer(device_token)
        data = buf.getvalue()
        logger.debug(f"[VoiceInteractionService] Finished buffering. Total size compiled: {len(data)} bytes for token {device_token[:5]}***.")
        return data
