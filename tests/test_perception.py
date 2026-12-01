"""Stage 2 perception unit tests (class mapping and honest missing-video error)."""

from __future__ import annotations

import unittest
from pathlib import Path

from dra.perception.detector import map_class_name, run_detection_and_tracking


class TestPerception(unittest.TestCase):
    def test_class_mapping(self) -> None:
        self.assertEqual(map_class_name("person"), "person")
        self.assertEqual(map_class_name("pedestrian"), "person")
        self.assertEqual(map_class_name("car"), "vehicle")
        self.assertEqual(map_class_name("boat"), "vehicle")
        self.assertEqual(map_class_name("building-major-damage"), "building")
        self.assertIsNone(map_class_name("potted plant"))

    def test_missing_video_raises_honest_error(self) -> None:
        with self.assertRaises(FileNotFoundError):
            run_detection_and_tracking(video_path=Path("data/raw/does_not_exist_12345.mp4"))


if __name__ == "__main__":
    unittest.main()
