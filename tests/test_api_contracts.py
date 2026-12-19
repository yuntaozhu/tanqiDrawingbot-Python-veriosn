import base64
import json
import unittest
from unittest.mock import patch, MagicMock

try:
    from fastapi.testclient import TestClient
    from src.main import app
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "fastapi runtime dependencies not installed")
class TestApiContracts(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_admin_requires_auth(self):
        resp = self.client.get("/api/admin/reports/test-device")
        self.assertIn(resp.status_code, (403, 503))

    def test_device_draw_requires_token(self):
        resp = self.client.post("/api/device/v1/draw", json={"prompt": "一只小猫"})
        self.assertEqual(resp.status_code, 401)

    @patch("src.routes.device.generate_image_with_fallback")
    def test_device_draw_for_course_player(self, mock_gen):
        mock_gen.return_value = {
            "urls": ["https://example.com/cat.png"],
            "metadata": [None],
            "engine": "ideogram",
        }
        resp = self.client.post(
            "/api/device/v1/draw",
            json={"prompt": "一只小猫"},
            headers={"x-device-token": "course-player-01"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["image_url"], "https://example.com/cat.png")
        self.assertEqual(body["url"], "https://example.com/cat.png")
        self.assertEqual(body["engine"], "ideogram")

    @patch("src.routes.device.process_llm_interaction")
    def test_device_voice_webm_for_tqrobot(self, mock_process):
        mock_process.return_value = {
            "text_response": "好的，我来跳个舞！",
            "action": {"type": "robot", "robot_command": {"command": "dance"}},
            "audio_base64": "dGVzdA==",
        }
        # EBML header for WebM + dummy payload
        webm_bytes = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
        resp = self.client.post(
            "/api/device/v1/voice",
            content=webm_bytes,
            headers={
                "x-device-token": "bumi-robot-01",
                "Content-Type": "audio/webm",
            },
        )
        self.assertEqual(resp.status_code, 200)
        mock_process.assert_called_once()
        _, kwargs = mock_process.call_args
        self.assertEqual(kwargs.get("audio_format"), "webm")

    @patch("src.services.convert_audio_to_target_samplerate", side_effect=lambda b, target_sr=24000: b)
    @patch("src.services.VOLC_TTS_V3_API_KEY", "test-volc-api-key")
    @patch("src.services.requests.post")
    def test_doubao_tts_v3_official_protocol(self, mock_post, _mock_conv):
        from src.services import DeepSeekAPI

        chunk1 = base64.b64encode(b"MP3DATA1").decode("utf-8")
        chunk2 = base64.b64encode(b"MP3DATA2").decode("utf-8")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = [
            json.dumps({"code": 0, "data": chunk1}).encode("utf-8"),
            json.dumps({"code": 20000000, "data": chunk2}).encode("utf-8"),
        ]
        mock_post.return_value = mock_resp

        audio = DeepSeekAPI()._generate_speech_v3("你好小朋友")
        self.assertEqual(audio, b"MP3DATA1MP3DATA2")

        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["headers"]["X-Api-Key"], "test-volc-api-key")
        self.assertEqual(kwargs["headers"]["X-Api-Resource-Id"], "seed-tts-2.0")
        self.assertIn("X-Api-Request-Id", kwargs["headers"])
        self.assertEqual(kwargs["json"]["req_params"]["text"], "你好小朋友")
        self.assertEqual(kwargs["json"]["req_params"]["audio_params"]["format"], "mp3")

    @patch("src.core.psych_analysis.query_psych_vectors")
    def test_psych_similarity_search_and_empty_summary(self, mock_query):
        from src.core.psych_analysis import similarity_search_vectors, generate_growths_summary

        mock_query.return_value = [
            {"id": "1", "embedding": [1.0, 0.0], "child_text": "小猫", "ai_response": "好", "timestamp": 1.0, "metadata": {}},
            {"id": "2", "embedding": [0.0, 1.0], "child_text": "恐龙", "ai_response": "好", "timestamp": 2.0, "metadata": {}},
        ]
        hits = similarity_search_vectors("dev-1", [1.0, 0.1], top_k=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "1")

        mock_query.return_value = []
        summary = generate_growths_summary("dev-1")
        self.assertEqual(summary["total_interactions"], 0)
        self.assertEqual(summary["emotions"], [])

    def test_high_res_preview_and_320_bitmap(self):
        import io
        from PIL import Image
        from src.utils import process_line_art_and_bitmap

        buf = io.BytesIO()
        Image.new("RGB", (512, 512), "white").save(buf, format="PNG")
        data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")

        preview_uri, bitmap_hex = process_line_art_and_bitmap(data_uri)
        self.assertTrue(preview_uri.startswith("data:image/png;base64,"))
        preview_bytes = base64.b64decode(preview_uri.split(",", 1)[1])
        preview_img = Image.open(io.BytesIO(preview_bytes))
        self.assertEqual(preview_img.size, (1024, 1024))
        self.assertEqual(len(bitmap_hex), 320 * 320 // 8 * 2)


if __name__ == "__main__":
    unittest.main()
