import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class NoteFormattingTest(unittest.TestCase):
    def test_inserts_images_for_valid_source_ranges(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            workspace = Path(temporary_directory)
            outputs = workspace / "outputs"
            generated = outputs / "generated_notes"
            fusion = outputs / "fusion"
            keyframes = outputs / "detected_keyframes" / "lecture"
            for directory in (generated, fusion, keyframes):
                directory.mkdir(parents=True)

            records = []
            for timestamp in (16, 53, 110):
                frame = keyframes / f"board_{timestamp}.jpg"
                frame.touch()
                records.append({
                    "timestamp": timestamp,
                    "keyframe": frame.relative_to(workspace).as_posix(),
                })
            (fusion / "lecture.json").write_text(json.dumps(records), encoding="utf-8")
            (generated / "lecture.md").write_text(
                "## Clock range [0:09 - 0:43]\n"
                "## Seconds range [50.00s - 55.00s]\n"
                "## Invalid range [1:45 - 1:88]\n",
                encoding="utf-8",
            )

            subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "src/notes/format_notes.py")],
                env={**os.environ, "LECTURE_WORKSPACE": str(workspace)},
                check=True,
                capture_output=True,
            )

            final_notes = (outputs / "final_notes" / "lecture.md").read_text(encoding="utf-8")
            self.assertIn("(../detected_keyframes/lecture/board_16.jpg)", final_notes)
            self.assertIn("(../detected_keyframes/lecture/board_53.jpg)", final_notes)
            self.assertNotIn("board_110.jpg", final_notes)
