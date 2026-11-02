import math
import re
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from app.schemas import CaptionStyle, ExportRequest, FONT_REGISTRY, Segment, Word
from app.services.subtitles import (
    MAX_PHRASE_WORDS,
    _font_file,
    _phrase_groups,
    _resolve_font,
    _word_color,
    make_ass,
    make_srt,
)
from app.services.transcription import _estimated_words, transcribe_local


class CaptionReliabilityTests(unittest.TestCase):
    def test_word_timestamps_must_be_finite_and_ordered(self):
        with self.assertRaises(ValidationError):
            Word(word="hello", start=1.0, end=1.0)
        with self.assertRaises(ValidationError):
            Word(word="hello", start=math.nan, end=2.0)
        with self.assertRaises(ValidationError):
            Segment(start=3.0, end=2.0, text="invalid interval")

    def test_empty_transcript_produces_no_caption_events(self):
        self.assertEqual(_estimated_words([]), [])
        self.assertEqual(make_ass({"segments": [], "words": []}), "")
        self.assertEqual(make_srt([]), "")

    def test_phrase_groups_are_bounded_for_long_transcripts(self):
        words = [
            {"word": f"word{index}", "start": index * 0.2, "end": index * 0.2 + 0.15}
            for index in range(1000)
        ]
        groups = list(_phrase_groups(words))
        self.assertGreater(len(groups), 100)
        self.assertTrue(all(len(group) <= MAX_PHRASE_WORDS for group in groups))
        self.assertEqual(sum(map(len, groups)), len(words))

    def test_segment_fallback_preserves_unicode_punctuation_and_bounds(self):
        words = _estimated_words([{"start": 1.0, "end": 2.0, "text": "नमस्ते। मित्रों!"}])
        self.assertEqual([word["word"] for word in words], ["नमस्ते।", "मित्रों!"])
        self.assertTrue(all(word["estimated"] for word in words))
        self.assertEqual(words[0]["start"], 1.0)
        self.assertEqual(words[-1]["end"], 2.0)

    def test_font_resolution_falls_back_to_caption_script(self):
        devanagari = [{"word": "नमस्ते", "start": 0.0, "end": 0.5}]
        self.assertEqual(_resolve_font("Anton", "hi", devanagari), "Noto Sans Devanagari")
        self.assertEqual(_resolve_font("Hind", "hi", devanagari), "Hind")
        mixed = [
            {"word": "Hello", "start": 0.0, "end": 0.25},
            {"word": "नमस्ते", "start": 0.25, "end": 0.5},
        ]
        self.assertEqual(_resolve_font("Montserrat", "en", mixed), "Noto Sans Devanagari")
        self.assertEqual(_resolve_font("Poppins", "en", mixed), "Poppins")

    def test_font_registry_has_unique_script_compatible_families(self):
        families = [font["family"] for font in FONT_REGISTRY]
        identifiers = [font["id"] for font in FONT_REGISTRY]
        self.assertGreaterEqual(len(FONT_REGISTRY), 50)
        self.assertEqual(len(families), len(set(families)))
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertTrue(all(font["weights"] and font["repository_path"] for font in FONT_REGISTRY))
        devanagari = [{"word": "नमस्ते", "start": 0.0, "end": 0.5}]
        hindi_fonts = [font for font in FONT_REGISTRY if "devanagari" in font["scripts"]]
        self.assertGreaterEqual(len(hindi_fonts), 16)
        for font in hindi_fonts:
            with self.subTest(font=font["family"]):
                self.assertEqual(_resolve_font(font["family"], "hi", devanagari), font["family"])

    def test_font_files_are_cached_after_verified_download(self):
        class FakeResponse:
            def __init__(self, status_code=200, payload=None):
                self.status_code = status_code
                self.payload = payload

            def json(self):
                return self.payload

            def iter_content(self, chunk_size):
                yield b"\x00\x01\x00\x00fontdata"

            def close(self):
                pass

        font_api = FakeResponse(payload=[{
            "type": "file",
            "name": "Mukta-Bold.ttf",
            "download_url": "https://raw.githubusercontent.com/google/fonts/main/ofl/mukta/Mukta-Bold.ttf",
        }])
        font_file = FakeResponse()
        with tempfile.TemporaryDirectory() as cache_dir:
            with patch("app.services.subtitles.settings.font_cache_dir", cache_dir):
                with patch("app.services.subtitles.requests.get", side_effect=[font_api, font_file]) as get:
                    first = _font_file("Mukta", 700)
                    second = _font_file("Mukta", 700)
                    signature = first.read_bytes()[:4]
        self.assertEqual(first, second)
        self.assertEqual(signature, b"\x00\x01\x00\x00")
        self.assertEqual(get.call_count, 2)

    def test_cinematic_template_uses_configured_gradient(self):
        style = CaptionStyle(
            animation="word-color-transition",
            gradient_start="001122",
            gradient_end="AABBCC",
        )
        self.assertEqual(_word_color(0, True, style, "cinematic-gradient", 2), "001122")
        self.assertEqual(_word_color(1, True, style, "cinematic-gradient", 2), "AABBCC")

    def test_simple_palette_is_applied_to_caption_rendering(self):
        style = CaptionStyle.model_validate({"palette": "simple"})
        self.assertEqual(
            style.word_colors,
            ["FFFFFF", "D1D5DB", "9CA3AF", "64748B"],
        )
        self.assertEqual(_word_color(0, True, style, "rainbow-pop", 4), "FFFFFF")
        self.assertEqual(_word_color(1, True, style, "rainbow-pop", 4), "D1D5DB")

        ass = make_ass(
            {"words": [{"word": "नमस्ते", "start": 0.1, "end": 0.4}], "segments": []},
            template="rainbow-pop",
            style=style.model_dump(),
        )
        self.assertIn("&H00FFFFFF", ass)

    def test_pure_white_overrides_word_template_and_animation_colors(self):
        for animation, template in (
            ("karaoke-highlight", "karaoke-rainbow"),
            ("word-color-transition", "cinematic-gradient"),
            ("pop-in", "rainbow-pop"),
        ):
            with self.subTest(animation=animation, template=template):
                style = CaptionStyle.model_validate({
                    "palette": "pure-white",
                    "animation": animation,
                    "text_color": "123456",
                    "highlight_color": "ABCDEF",
                    "gradient_start": "001122",
                    "gradient_end": "334455",
                    "word_colors": ["AABBCC", "DDEEFF"],
                })
                self.assertEqual(_word_color(0, True, style, template, 2), "FFFFFF")
                ass = make_ass(
                    {"words": [
                        {"word": "नमस्ते", "start": 0.1, "end": 0.4},
                        {"word": "world!", "start": 0.4, "end": 0.8},
                    ], "segments": []},
                    template=template,
                    style=style.model_dump(),
                )
                color_tags = re.findall(r"\\1c(&H[0-9A-F]+)", ass)
                self.assertTrue(color_tags)
                self.assertEqual(set(color_tags), {"&H00FFFFFF"})
                self.assertEqual(style.word_colors, ["FFFFFF"])

    def test_local_transcription_requests_actual_hindi_word_timestamps(self):
        segment = SimpleNamespace(
            start=1.0,
            end=1.8,
            text="बाबा आए",
            words=[
                SimpleNamespace(word="बाबा", start=1.0, end=1.35),
                SimpleNamespace(word=" आए", start=1.4, end=1.8),
            ],
        )
        model = SimpleNamespace(
            transcribe=lambda *args, **kwargs: ([segment], SimpleNamespace(language="hi"))
        )
        with patch("app.services.transcription._whisper_model", return_value=model):
            result = transcribe_local("audio.wav", "hi")

        self.assertEqual(result["word_timing"], "actual")
        self.assertEqual(result["words"][0], {
            "word": "बाबा", "start": 1.0, "end": 1.35, "estimated": False,
        })
        self.assertEqual(result["words"][1]["word"], "आए")

    def test_new_caption_styles_validate_and_render_ass(self):
        template_ids = [
            "rainbow-pop", "neon-glow", "creator-bold", "cinematic-gradient",
            "karaoke-rainbow", "minimal-clean", "gaming-style", "podcast",
            "motivational", "social-viral",
        ]
        words = [
            {"word": "नमस्ते", "start": 0.1, "end": 0.4},
            {"word": "world!", "start": 0.4, "end": 0.8},
        ]
        style = {
            "animation": "elastic",
            "animation_intensity": 2.0,
            "word_colors": ["AABBCC", "112233"],
            "word_spacing": 15,
            "letter_spacing": 1.5,
        }
        for template in template_ids:
            with self.subTest(template=template):
                request = ExportRequest(template=template)
                self.assertEqual(request.template, template)
                ass = make_ass(
                    {"words": words, "segments": []},
                    template=template,
                    mode="group",
                    style=style,
                )
                self.assertIn("[Events]", ass)
                self.assertIn(r"\fscx", ass)
                self.assertIn(r"\fsp1.5", ass)
                self.assertIn(r"\h", ass)
                self.assertIn("नमस्ते", ass)


if __name__ == "__main__":
    unittest.main()
