"""Extract review cards from generated lecture notes."""

import hashlib
import re


def extract_flashcards(markdown):
    cards = {}
    section = "the lecture"
    formula = None
    formula_number = 0
    context = ""
    in_code = False
    seen_answers = set()
    heading_concepts = {}
    topical_heading = False

    def add(question, answer, source=None):
        key = hashlib.sha256(f"{question}\n{answer}".encode()).hexdigest()[:24]
        cards[key] = {"id": key, "question": question, "answer": answer, "section": source or section}

    for line in markdown.splitlines():
        line = line.strip()
        if line.startswith(("```", "~~~")) and formula is None:
            in_code = not in_code
            continue
        if in_code:
            continue
        if line == "$$":
            if formula is None:
                formula = []
            else:
                if formula:
                    formula_number += 1
                    prompt = f"Recall the formula for {context}." if context else (
                        f"Recall equation {formula_number} in {section}."
                    )
                    add(prompt,
                        "$$\n" + "\n".join(formula) + "\n$$")
                formula = None
                context = ""
            continue
        if formula is not None:
            formula.append(line)
            continue
        if line.startswith("#"):
            section = line.lstrip("# ").strip()
            topical_heading = line.startswith(("### ", "#### ")) and not re.match(
                r"(?i)^(?:part \d|example \d|step \d|solution|answer|overview)", section
            )
            formula_number = 0
            context = ""
            continue
        if topical_heading and 45 <= len(line) <= 480 and not line.startswith(("![", "---", "**", "- ")):
            heading_concepts.setdefault(section, line)
        definition = re.match(r"^(?:[-*]\s+)?\*\*([^*]+?)\*\*[: ]*\s+(.+)$", line)
        if definition:
            term, explanation = definition.groups()
            term = term.rstrip(":")
            if not re.match(r"(?i)^(?:given|final answer|step-by-step|problem statement|determine)", term):
                add(f"Explain {term}.", explanation)
                seen_answers.add(explanation)
        prose_definition = re.match(r"^(?:An?|The) \*\*([^*]+)\*\* (is|means|refers to) .+", line)
        if prose_definition:
            add(f"Explain {prose_definition[1]}.", line)
        bullet = re.match(r"^[-*]\s+(?!\*\*|!\[)(.{35,360})$", line)
        if bullet and re.search(r"\b(?:key concepts|takeaways|important explanations)\b", section, re.I):
            answer = bullet[1]
            words = answer.split()
            if len(words) >= 8 and answer not in seen_answers:
                cue = " ".join(words[:4]).rstrip(",.:;")
                if "$" not in cue:
                    add(f"Complete this point from {section}: {cue} …", answer)
                    seen_answers.add(answer)
        if line and line.endswith(":") and "$" not in line and len(line) < 100:
            context = line.strip("* :")
        elif line:
            context = ""
    for topic, explanation in heading_concepts.items():
        if explanation not in seen_answers and not any(
            topic.casefold() in card["question"].casefold() for card in cards.values()
        ):
            add(f"Explain {topic}.", explanation, source=topic)
            seen_answers.add(explanation)
    return list(cards.values())
