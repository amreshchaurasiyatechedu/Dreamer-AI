import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.schemas import ExportOptions
from app.services.export_jobs import (
    get_export_job,
    get_output_path,
    submit_export_job,
)
from app.services.intelligence import suggest_captions
from app.services.media import detect_silence
from app.services.subtitles import (
    _export_dimensions,
    _monitor_ffmpeg,
    export_capabilities,
)


class AdvancedWorkflowTests(unittest.TestCase):
    def test_local_caption_suggestions_preserve_mixed_script_source(self):
        words = [
            {"word": "क्या", "start": 0.0, "end": 0.3},
            {"word": "amazing?", "start": 0.3, "end": 0.7},
            {"word": "है!", "start": 0.7, "end": 1.0},
        ]

        result = suggest_captions(words, "hi")

        self.assertEqual(result["provider"], "local")
        self.assertEqual(result["source_text"], "क्या amazing? है!")
        self.assertIn("question", result["tone"])
        self.assertTrue(result["meaning_preserved"])

    def test_ai_suggestions_are_not_called_without_explicit_opt_in(self):
        with patch("app.services.intelligence.settings.openai_api_key", "test-key"), patch(
            "app.services.intelligence._openai_suggestions"
        ) as hosted:
            result = suggest_captions([{"word": "Hello"}], "en", use_ai=False)

        hosted.assert_not_called()
        self.assertEqual(result["provider"], "local")

    def test_hosted_suggestions_reject_non_source_quotes(self):
        source = "This is an important moment."
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps({
                        "important_words": ["important", "invented"],
                        "tone": ["exciting", "question"],
                        "template": "not-a-template",
                        "colors": ["#112233", "not-a-color"],
                        "emojis": ["🔥"],
                        "short_caption": "An invented paraphrase",
                        "title": source,
                        "description": "A made up description",
                    }))
                )
            ]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_kwargs: response)
            )
        )
        with patch("openai.OpenAI", return_value=client), patch(
            "app.services.intelligence.settings.openai_api_key", "test-key"
        ):
            result = suggest_captions(
                [{"word": word} for word in source.split()], "en", use_ai=True
            )

        self.assertEqual(result["short_caption"], source)
        self.assertEqual(result["title"], source)
        self.assertEqual(result["description"], source)
        self.assertEqual(result["important_words"], ["important"])
        self.assertEqual(result["template"], "minimal-clean")
        self.assertEqual(result["colors"], ["B8D7FF", "FFFFFF", "A8E6CF"])

    def test_silence_parser_closes_intervals_from_ffmpeg_output(self):
        process = SimpleNamespace(
            returncode=0,
            stderr=(
                "[silencedetect] silence_start: 1.25\n"
                "[silencedetect] silence_end: 2.75 | silence_duration: 1.5\n"
            ),
        )
        with patch("app.services.media.subprocess.run", return_value=process):
            intervals = detect_silence("audio.wav")

        self.assertEqual(intervals, [{"start": 1.25, "end": 2.75}])

    def test_export_dimensions_follow_aspect_ratio_and_short_edge(self):
        cases = {
            "9:16": (1080, 1920),
            "16:9": (1920, 1080),
            "1:1": (1080, 1080),
            "4:5": (1080, 1350),
        }
        for aspect_ratio, expected in cases.items():
            with self.subTest(aspect_ratio=aspect_ratio):
                options = ExportOptions(aspect_ratio=aspect_ratio, resolution=1080)
                self.assertEqual(_export_dimensions(options), expected)

    def test_capabilities_report_installed_encoders_and_optional_services(self):
        process = SimpleNamespace(
            returncode=0,
            stdout=(
                " V..... libx264 H.264 / AVC / MPEG-4 AVC\n"
                " V..... libx265 H.265 / HEVC\n"
            ),
        )
        with patch("app.services.subtitles.subprocess.run", return_value=process):
            capabilities = export_capabilities()

        self.assertEqual(capabilities["codecs"], ["h264", "h265"])
        self.assertIn(2160, capabilities["resolutions"])
        self.assertFalse(capabilities["speaker_diarization"])

    def test_ffmpeg_progress_is_read_and_render_timeout_kills_stalled_process(self):
        progress = []

        class CompletedProcess:
            stdout = iter(("out_time_ms=500000\n", "progress=continue\n"))

            def poll(self):
                return 0

            def wait(self):
                return 0

        result = _monitor_ffmpeg(
            CompletedProcess(),
            1.0,
            progress.append,
            timeout_seconds=2,
        )
        self.assertEqual(result, 0)
        self.assertEqual(progress, [50])

        import threading

        stopped = threading.Event()

        class StalledOutput:
            def __iter__(self):
                return self

            def __next__(self):
                stopped.wait()
                raise StopIteration

        class StalledProcess:
            stdout = StalledOutput()
            return_code = None

            def poll(self):
                return self.return_code

            def kill(self):
                self.return_code = -9
                stopped.set()

            def wait(self):
                return self.return_code

        stalled = StalledProcess()
        with self.assertRaisesRegex(TimeoutError, "configured timeout"):
            _monitor_ffmpeg(stalled, None, None, timeout_seconds=0.01)
        self.assertEqual(stalled.return_code, -9)

    def test_render_job_records_progress_and_sanitizes_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "incoming.mp4"
            source.write_bytes(b"temporary input")

            def fake_render(_source, _segments, output_dir, **kwargs):
                kwargs["progress_callback"](42)
                output = Path(output_dir) / "rendered.mp4"
                output.write_bytes(b"rendered")
                return str(output)

            payload = {
                "segments": [],
                "words": [],
                "template": "rainbow-pop",
                "mode": "word",
                "words_per_line": 3,
                "position": "bottom",
                "style": None,
                "options": {"codec": "h264"},
            }
            with patch("app.services.export_jobs.render", side_effect=fake_render):
                job = submit_export_job(
                    str(source), payload, str(root / "exports"), r"..\secret\sample.mov"
                )
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    completed = get_export_job(str(root / "exports"), job["id"])
                    if completed["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.01)

            self.assertEqual(completed["status"], "completed")
            self.assertEqual(completed["progress"], 100)
            self.assertEqual(completed["filename"], "sample-captioned.mp4")
            self.assertEqual(get_output_path(str(root / "exports"), job["id"]).name, "rendered.mp4")
            self.assertFalse(source.exists())

    def test_failed_render_is_reported_and_source_is_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "incoming.mp4"
            source.write_bytes(b"temporary input")
            payload = {
                "segments": [],
                "words": [],
                "template": "rainbow-pop",
                "mode": "word",
                "words_per_line": 3,
                "position": "bottom",
                "style": None,
                "options": {"codec": "h264"},
            }
            with patch(
                "app.services.export_jobs.render", side_effect=RuntimeError("encoder failed")
            ):
                job = submit_export_job(
                    str(source), payload, str(root / "exports"), "sample.mp4"
                )
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    failed = get_export_job(str(root / "exports"), job["id"])
                    if failed["status"] in {"completed", "failed"}:
                        break
                    time.sleep(0.01)

            self.assertEqual(failed["status"], "failed")
            self.assertIn("encoder failed", failed["error"])
            self.assertFalse(source.exists())


if __name__ == "__main__":
    unittest.main()
