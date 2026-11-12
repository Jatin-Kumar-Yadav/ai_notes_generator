"""Persistent organization for saved lecture jobs."""

import sqlite3
from contextlib import contextmanager


@contextmanager
def library(jobs_dir):
    jobs_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(jobs_dir / "library.sqlite3")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE
                );
                CREATE TABLE IF NOT EXISTS lecture_metadata (
                    job_id TEXT PRIMARY KEY,
                    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
                    lecture_date TEXT
                );
                CREATE TABLE IF NOT EXISTS flashcard_reviews (
                    job_id TEXT NOT NULL,
                    card_id TEXT NOT NULL,
                    interval_days INTEGER NOT NULL,
                    due_at TEXT NOT NULL,
                    PRIMARY KEY (job_id, card_id)
                );
                CREATE TABLE IF NOT EXISTS study_turns (
                    id INTEGER PRIMARY KEY,
                    result TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS study_conversations (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL
                );
                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id INTEGER PRIMARY KEY,
                    conversation_id INTEGER NOT NULL REFERENCES study_conversations(id) ON DELETE CASCADE,
                    result TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS conversation_turns_thread ON conversation_turns(conversation_id, id);
                CREATE TABLE IF NOT EXISTS quizzes (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    questions TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    id INTEGER PRIMARY KEY,
                    quiz_id TEXT NOT NULL REFERENCES quizzes(id),
                    result TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS topic_prerequisites (
                    before_id TEXT NOT NULL,
                    after_id TEXT NOT NULL,
                    PRIMARY KEY (before_id, after_id)
                );
                CREATE TABLE IF NOT EXISTS note_versions (
                    id INTEGER PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    markdown TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS note_versions_job ON note_versions(job_id, id);
                CREATE TABLE IF NOT EXISTS revision_plans (
                    id TEXT PRIMARY KEY,
                    data TEXT NOT NULL
                );
            """)
            yield connection
    finally:
        connection.close()


def read_note(jobs_dir, job_id):
    original = jobs_dir / job_id / "outputs" / "final_notes" / "lecture.md"
    if not original.is_file():
        return None
    with library(jobs_dir) as db:
        current = db.execute(
            "SELECT markdown FROM note_versions WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)
        ).fetchone()
    return current["markdown"] if current else original.read_text(encoding="utf-8")
