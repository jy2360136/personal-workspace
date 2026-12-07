from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.video.asr import (  # noqa: E402
    Qwen3LocalASRAdapter,
    find_low_energy_cut,
    join_overlap_text,
    plan_audio_slices,
)
from phase0_agent.video.models import Transcript, TranscriptSegment  # noqa: E402


class Qwen3LocalASRTests(unittest.TestCase):
    def test_fuzzy_overlap_deduplication_removes_split_sentence_prefix(self) -> None:
        previous = "对，现在就是挺流行的了。那你个人最喜欢的穿搭是哪一种？最喜欢穿一身黑，或者是一身灰。我觉得不同。"
        current = "那你个人喜欢的穿搭是哪种？最喜欢穿一身黑或者一身灰。我觉得不同的颜色它有不同的性格和气质。"
        joined = join_overlap_text(previous, current)
        self.assertTrue(joined.startswith("的颜色它有不同的性格和气质"))
        self.assertNotIn("那你个人", joined)

    def test_overlap_deduplication_keeps_unmatched_text(self) -> None:
        previous = "上一段完整结束。"
        current = "这是完全不同的下一段。"
        self.assertEqual(current, join_overlap_text(previous, current))

    def test_slice_plan_caps_chunk_length_and_keeps_overlap(self) -> None:
        slices = plan_audio_slices(
            600,
            target_chunk_seconds=180,
            max_chunk_seconds=240,
            overlap_seconds=2,
            energy_finder=lambda center: center - 1.5,
        )
        self.assertEqual(4, len(slices))
        self.assertEqual(0.0, slices[0].start)
        self.assertEqual(600.0, slices[-1].end)
        self.assertTrue(all(item.end - item.start <= 240 for item in slices))
        for previous, current in zip(slices, slices[1:]):
            self.assertAlmostEqual(previous.end - 2.0, current.start, places=3)
            self.assertEqual(2.0, current.overlap_seconds)

    def test_low_energy_cut_prefers_silence(self) -> None:
        import imageio_ffmpeg

        with tempfile.TemporaryDirectory() as temporary:
            audio = Path(temporary) / "silence.wav"
            subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:sample_rate=16000:duration=20",
                    "-af",
                    "volume=enable='between(t,8,12)':volume=0",
                    "-t",
                    "20",
                    str(audio),
                ],
                check=True,
                timeout=60,
            )
            cut = find_low_energy_cut(audio, 10.5, 4.0)
        self.assertGreaterEqual(cut, 8.0)
        self.assertLessEqual(cut, 12.0)

    def test_local_qwen_markdown_contains_no_timestamps(self) -> None:
        transcript = Transcript(
            text="这是纯净文稿。",
            segments=[TranscriptSegment(0.0, 5.0, "这是纯净文稿。")],
            source="local_qwen3_asr",
            language="Chinese",
        )
        markdown = transcript.to_markdown("测试")
        self.assertIn("这是纯净文稿。", markdown)
        self.assertNotIn("[00:00]", markdown)

    def test_adapter_uses_worker_and_returns_plain_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            python = root / "python.exe"
            worker = root / "worker.py"
            python.write_bytes(b"fake")
            worker.write_text("# fake", encoding="utf-8")
            model = root / "model"
            model.mkdir()
            audio = root / "audio.mp3"
            audio.write_bytes(b"fake-audio")
            calls = []

            def runner(slice_path: Path, work: Path, context: str, duration: float) -> dict:
                calls.append((slice_path, work, context, duration))
                return {"text": "这是纯净文稿。", "language": "Chinese"}

            adapter = Qwen3LocalASRAdapter(
                python_executable=str(python),
                model_path=str(model),
                worker_script=str(worker),
                worker_runner=runner,
            )
            transcript = adapter.transcribe(audio, duration=60, language="Chinese")

        self.assertEqual("这是纯净文稿。", transcript.text)
        self.assertEqual("local_qwen3_asr", transcript.source)
        self.assertEqual(1, len(calls))


if __name__ == "__main__":
    unittest.main()
