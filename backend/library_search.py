"""Search and sort saved lectures using their current note versions."""

import re
import sqlite3
from contextlib import closing

from backend.library import read_note


def search_lectures(jobs, jobs_dir, query, sort):
    documents = []
    for job in jobs:
        markdown = read_note(jobs_dir, job["id"]) if job["status"] == "complete" else None
        heading = re.search(r"^#[ \t]+(.+)$", markdown or "", re.MULTILINE)
        title = heading[1].strip() if heading else job["filename"]
        frame_dir = jobs_dir / job["id"] / "outputs" / "detected_keyframes" / "lecture"
        preview = min(
            (path.name for path in frame_dir.glob("keyframe_*.jpg")
             if re.fullmatch(r"keyframe_\d+_\d+(?:\.\d+)?s\.jpg", path.name) and path.is_file()),
            default=None,
        ) if markdown is not None else None
        documents.append(({**job, "title": title, "preview_frame": preview}, markdown or ""))

    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold())))[:24]
    if terms and documents:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE notes USING fts5(title, filename, body, tokenize='porter unicode61')")
            db.executemany("INSERT INTO notes VALUES (?, ?, ?)", (
                (job["title"], job["filename"], markdown) for job, markdown in documents
            ))
            match = " AND ".join(f'"{term}"' for term in terms)
            rows = db.execute("""
                SELECT rowid, snippet(notes, 2, char(1), char(2), ' … ', 22)
                FROM notes WHERE notes MATCH ? ORDER BY bm25(notes, 5, 3, 1), rowid
            """, (match,))
            results = [
                {**documents[row_id - 1][0],
                 "excerpt": excerpt.replace("\x01", "").replace("\x02", "") if "\x01" in excerpt else ""}
                for row_id, excerpt in rows
            ]
    elif query.strip():
        results = [
            job for job, markdown in documents
            if query.casefold().strip() in f"{job['title']}\n{job['filename']}\n{markdown}".casefold()
        ]
    else:
        results = [job for job, _ in documents]

    if sort == "title":
        results.sort(key=lambda job: job["title"].casefold())
    elif sort == "lecture_date":
        results.sort(key=lambda job: job.get("lecture_date") or "", reverse=True)
    elif sort == "newest":
        results.sort(key=lambda job: job["created_at"], reverse=True)
    return results
