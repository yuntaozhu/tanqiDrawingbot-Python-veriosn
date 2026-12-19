import unittest

from src.core.intent_heuristics import (
    parse_bool,
    check_assistant_drawing_trigger,
    _is_short_affirmation,
    _is_print_intent,
    _merge_draft_prompt,
    _extract_robot_command,
)
from src.core.tts_utils import normalize_tts_text, split_text_into_chunks
from src.core.audio_buffer import VoiceInteractionService
from src.core.audio_format import detect_audio_format


class TestIntentHeuristics(unittest.TestCase):
    def test_parse_bool(self):
        self.assertTrue(parse_bool(True))
        self.assertTrue(parse_bool("true"))
        self.assertTrue(parse_bool("requires_drawing"))
        self.assertFalse(parse_bool("false"))
        self.assertFalse(parse_bool(0))

    def test_assistant_drawing_trigger(self):
        self.assertTrue(check_assistant_drawing_trigger("好的，这就给你画一只小猫！"))
        self.assertFalse(check_assistant_drawing_trigger("你想画什么呀？"))
        self.assertFalse(check_assistant_drawing_trigger("要不要画出来呢？"))

    def test_short_affirmation(self):
        self.assertTrue(_is_short_affirmation("好的！"))
        self.assertTrue(_is_short_affirmation("画吧"))
        self.assertFalse(_is_short_affirmation("你好"))

    def test_print_intent(self):
        self.assertTrue(_is_print_intent("打印出来"))
        self.assertTrue(_is_print_intent("帮我打印"))
        self.assertFalse(_is_print_intent("不要打印"))
        self.assertFalse(_is_print_intent("画完再打印"))

    def test_merge_draft_prompt(self):
        self.assertEqual(_merge_draft_prompt("一只小猫", "画出来"), "一只小猫")
        self.assertEqual(_merge_draft_prompt("一只小猫", "蓝色的小猫在草地上"), "蓝色的小猫在草地上")

    def test_extract_robot_command(self):
        cmd_walk = _extract_robot_command("往前走两步")
        self.assertIsNotNone(cmd_walk)
        self.assertEqual(cmd_walk["command"], "walk_forward")
        self.assertGreater(cmd_walk["speed"], 0)

        cmd_dance = _extract_robot_command("给我们跳个舞吧")
        self.assertEqual(cmd_dance, {"command": "dance"})

        self.assertIsNone(_extract_robot_command("今天天气真好"))


class TestTtsUtilsAndAudioBuffer(unittest.TestCase):
    def test_normalize_tts_text(self):
        self.assertEqual(normalize_tts_text("哦～"), "嗯，我在听。")
        self.assertEqual(normalize_tts_text("你好呀～小兔子..."), "你好呀，小兔子。")

    def test_split_text_into_chunks(self):
        chunks = split_text_into_chunks("第一句话。第二句话！第三句话？", max_chunk_len=6)
        self.assertEqual(chunks, ["第一句话。", "第二句话！", "第三句话？"])

    def test_voice_buffer_lifecycle_and_limit(self):
        svc = VoiceInteractionService()
        svc.append_chunk("dev-1", b"abc")
        svc.append_chunk("dev-1", b"def")
        self.assertEqual(svc.get_full_audio("dev-1"), b"abcdef")
        svc.clear_buffer("dev-1")
        self.assertNotIn("dev-1", svc._buffers)

        with self.assertRaises(ValueError):
            svc.append_chunk("dev-2", b"x" * (svc.MAX_AUDIO_BYTES + 1))
        svc.clear_buffer("dev-2")

    def test_detect_audio_format(self):
        self.assertEqual(detect_audio_format(b"RIFF\x00\x00\x00\x00WAVE"), "wav")
        self.assertEqual(detect_audio_format(b"\x1a\x45\xdf\xa3\x9f\x42\x86"), "webm")
        self.assertEqual(detect_audio_format(b"OggS\x00\x02"), "ogg")
        self.assertEqual(detect_audio_format(b"ID3\x03\x00"), "mp3")
        self.assertEqual(detect_audio_format(b"\x00\x00\x00\x18ftypmp42"), "m4a")
        self.assertEqual(detect_audio_format(b"\x00\x01\x02\x03", "audio/webm;codecs=opus"), "webm")


if __name__ == "__main__":
    unittest.main()
