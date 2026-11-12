"""Publish the current stage's completed work to the local job viewer."""

import json
import os
from pathlib import Path
from time import monotonic


def frame_progress(label, total, **metrics):
    workspace = os.getenv("LECTURE_WORKSPACE")
    last_report = float("-inf")

    def report(completed):
        nonlocal last_report
        now = monotonic()
        if not workspace or not total or (completed != total and now - last_report < 0.5):
            return
        path = Path(workspace) / "frame-progress.json"
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps({
                "label": label, "completed": completed, "total": max(completed, total), **metrics,
            }), encoding="utf-8")
            temporary.replace(path)
        except OSError:
            return
        last_report = now

    return report
