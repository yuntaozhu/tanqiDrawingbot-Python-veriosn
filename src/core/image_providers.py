import hashlib
from typing import Optional, List
import requests
from src.config import IDEOGRAM_API_KEY
from src.logger import setup_logger
from src.utils import retry_with_backoff

logger = setup_logger("core.image_providers")


class IdeogramAPI:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.api_key = IDEOGRAM_API_KEY
        self.base_url = "https://api.ideogram.ai/v1"

    @retry_with_backoff(max_retries=1)
    def generate_image(
        self,
        prompt: str,
        seed: Optional[int] = None,
        protagonist: Optional[str] = None,
        ref_image: Optional[str] = None,
        aspect_ratio: str = "1:1",
        num_images: int = 1,
        style: str = "default",
    ) -> Optional[List[str]]:
        if not self.api_key:
            return None

        char_context = f"Main character: {protagonist}. " if protagonist else ""
        style_prompts = {
            "cartoon": "Line art artistic cartoon work, black and white, coloring book style.",
            "realistic": "Realistic sketch, highly detailed line art, black and white, pencil sketch style.",
            "watercolor": "Watercolor style line art, black and white ink wash, expressive brush strokes.",
            "default": "Simple black and white line art, 1-bit color style, binary image.",
        }
        style_keywords = style_prompts.get(style.lower(), style_prompts["default"])

        constraints = "Pure white background. No text, letters, logos, shading, gradients, or gray tones."
        full_prompt = f"{style_keywords} {char_context}Scenario: {prompt}. {constraints}"
        url = f"{self.base_url}/ideogram-v4/generate"

        resolution_by_aspect_ratio = {
            "1:1": "2048x2048",
            "16:9": "2304x1296",
            "9:16": "1296x2304",
            "4:3": "2304x1728",
            "3:4": "1728x2304",
        }
        resolution = resolution_by_aspect_ratio.get(aspect_ratio, "2048x2048")

        if ref_image:
            logger.warning("[IDEOGRAM] V4 text generation does not use style references; ignoring ref_image.")

        multipart_fields = [
            ("text_prompt", (None, full_prompt)),
            ("resolution", (None, resolution)),
            ("rendering_speed", (None, "DEFAULT")),
        ]
        response = requests.post(
            url,
            headers={"Api-Key": self.api_key},
            files=multipart_fields,
            timeout=45,
        )

        if response.status_code == 200:
            result = response.json()
            if result.get("data") and len(result["data"]) > 0:
                return [item["url"] for item in result["data"]]
            return None
        else:
            error_msg = f"Ideogram API Error: {response.status_code} {response.text}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)


def get_image_cache_key(
    prompt,
    seed,
    protagonist,
    ref_image,
    aspect_ratio,
    num_images,
    style,
    preferred_engine,
):
    key_parts = [
        str(prompt),
        str(seed),
        str(protagonist),
        str(aspect_ratio),
        str(num_images),
        str(style),
        str(preferred_engine),
    ]
    if ref_image:
        key_parts.append(hashlib.md5(ref_image.encode("utf-8")).hexdigest())

    key_str = "|".join(key_parts)
    return hashlib.md5(key_str.encode("utf-8")).hexdigest()
