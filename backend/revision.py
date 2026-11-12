"""Build the topic graph and search for a feasible revision sequence."""

import hashlib
import re
from heapq import heappop, heappush
from itertools import count

from backend.study_chat import note_passages


def topic_key(job_id, heading):
    return hashlib.sha256(f"{job_id}\n{heading}".encode()).hexdigest()[:24]


def extract_topics(jobs, jobs_dir):
    topics = {}
    generic = {
        "topic overview", "key concepts", "important formulas", "worked examples", "key takeaways",
        "important explanations", "uncertain or missing information", "problem statement", "given information",
        "step-by-step solution", "final answer", "determine sub-domain",
    }
    for passage in note_passages(jobs, jobs_dir):
        source = {key: passage[key] for key in ("job_id", "title", "heading")}
        heading = re.sub(r"^(?:\d+\.\s+|Example \d+:\s*)", "", passage["heading"], flags=re.I)
        heading = re.sub(r"\s+\[[\d.:s –-]+\]$", "", heading)
        labels = re.findall(
            r"(?mi)^\s*(?:[-*]|\d+\.)?\s*(?:(?:a|an|the)\s+)?\*\*([^*\n]+)\*\*",
            passage["text"],
        )
        for label in [heading, *labels]:
            label = label.strip(" :.")
            key = " ".join(re.findall(r"\w+", label.casefold()))
            if not key or label.casefold() in generic or len(label) > 120:
                continue
            topic = topics.setdefault(key, {
                "id": topic_key("plan", key), "title": label, "complete": False, "sources": [],
                "review": next((line.strip() for line in passage["text"].splitlines()
                                if label.casefold() in line.casefold() and 20 <= len(line) <= 350), ""),
            })
            if source not in topic["sources"]:
                topic["sources"].append(source)
    return list(topics.values())


def build_graph(jobs, jobs_dir, attempts, prerequisites):
    topics = {}
    for passage in note_passages(jobs, jobs_dir):
        key = topic_key(passage["job_id"], passage["heading"])
        heading = re.sub(r"^\d+\.\s+", "", passage["heading"])
        topics[key] = {
            "id": key, "title": heading, "lecture": passage["title"],
            "job_id": passage["job_id"], "lecture_date": passage["lecture_date"],
            "assessed": 0, "correct": 0,
        }
    for attempt in attempts:
        for question in attempt["questions"]:
            key = topic_key(question["source"]["job_id"], question["topic"])
            if key in topics:
                topics[key]["assessed"] += 1
                topics[key]["correct"] += question["correct"]
    return {
        "topics": list(topics.values()),
        "prerequisites": [
            {"before": before, "after": after, "provenance": "user"}
            for before, after in prerequisites if before in topics and after in topics
        ],
    }


def revision_path(graph, target):
    topics = {topic["id"]: topic for topic in graph["topics"]}
    parents = {key: set() for key in topics}
    for edge in graph["prerequisites"]:
        parents[edge["after"]].add(edge["before"])

    needed = {target}
    frontier = [target]
    while frontier:
        before = parents[frontier.pop()] - needed
        needed.update(before)
        frontier.extend(before)

    initial = frozenset(key for key in needed if (
        topics[key]["assessed"] >= 2 and topics[key]["correct"] * 5 >= topics[key]["assessed"] * 4
    ))
    # A* lower bound: every missing topic needs at least one action.
    # Prefer deeper states on ties to avoid exploring equivalent orders first.
    sequence = count()
    queue = [(len(needed - initial), 0, next(sequence), initial, [])]
    visited = {initial}
    while queue:
        _, _, _, state, path = heappop(queue)
        if state == needed:
            return {"status": "found", "cost": len(path), "initial": sorted(initial), "steps": path}
        available = sorted(
            (key for key in needed - state if parents[key] <= state),
            key=lambda key: (key == target, topics[key]["title"].casefold(), key),
        )
        for key in available:
            next_state = state | {key}
            if next_state in visited:
                continue
            visited.add(next_state)
            if len(visited) > 10_000:
                return {"status": "limit", "initial": sorted(initial), "steps": []}
            action = "Review and take a quiz" if topics[key]["assessed"] else "Study and take a quiz"
            next_path = [*path, {**topics[key], "action": action}]
            cost = len(next_path)
            heappush(queue, (cost + len(needed - next_state), -cost, next(sequence), next_state, next_path))
    return {"status": "blocked", "initial": sorted(initial), "steps": []}
