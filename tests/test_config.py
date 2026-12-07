from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.config import AgentAppConfig  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_asr_chunk_settings_are_configurable_from_environment(self) -> None:
        with patch.dict(
            os.environ,
            {
                "ASR_TARGET_CHUNK_SECONDS": "300",
                "ASR_MAX_CHUNK_SECONDS": "360",
                "ASR_OVERLAP_SECONDS": "3",
                "ASR_CONTEXT_CHARS": "150",
                "ASR_MEMORY_FRACTION": "0.92",
            },
            clear=False,
        ):
            config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        self.assertEqual(300, config.video.asr_target_chunk_seconds)
        self.assertEqual(360, config.video.asr_max_chunk_seconds)
        self.assertEqual(3.0, config.video.asr_overlap_seconds)
        self.assertEqual(150, config.video.asr_context_chars)
        self.assertEqual(0.92, config.video.asr_memory_fraction)

    def test_bot_settings_are_loaded(self) -> None:
        config = AgentAppConfig.from_file(ROOT / "config" / "example.json")
        self.assertEqual("im.message.receive_v1", config.bot.event_key)
        self.assertTrue(config.bot.reply_enabled)
        self.assertEqual("bot", config.bot.base_identity)


if __name__ == "__main__":
    unittest.main()
