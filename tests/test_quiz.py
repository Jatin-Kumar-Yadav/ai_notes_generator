import unittest
from collections import Counter

from backend.quiz import Question, evaluate_expression, excerpt_questions, numerical_answer, select_questions, validate_pool


class QuizConstraintsTest(unittest.TestCase):
    def test_fallback_recall_has_one_exact_answer(self):
        excerpts = [
            "Substitution replaces one variable with a known expression.",
            "Elimination combines the equations to remove one variable.",
            "A derivative gives the instantaneous rate of change.",
            "A constant function has zero slope at every point.",
        ]
        passages = [{"id": index, "job_id": "math", "title": "Math", "heading": "Methods", "text": excerpt}
                    for index, excerpt in enumerate(excerpts, 1)]
        questions = list(excerpt_questions(passages))
        self.assertEqual(len(questions), 4)
        for question, excerpt in zip(questions, excerpts):
            self.assertEqual(question.kind, "mcq")
            self.assertEqual(len(set(question.choices)), 4)
            self.assertIn(question.choices[question.answer], excerpt.casefold())
            self.assertEqual(question.explanation, excerpt)

    def setUp(self):
        self.pool = [
            {"difficulty": "easy", "topic": "Definitions", "kind": "mcq"},
            {"difficulty": "easy", "topic": "Examples", "kind": "true_false"},
            {"difficulty": "medium", "topic": "Definitions", "kind": "mcq"},
            {"difficulty": "hard", "topic": "Applications", "kind": "mcq"},
        ]

    def test_balances_difficulty_and_backtracks_for_coverage(self):
        counts = {"easy": 1, "medium": 1, "hard": 1}
        selected = select_questions(self.pool, counts, minimum_topics=3, minimum_true_false=1)
        self.assertEqual(Counter(q["difficulty"] for q in selected), counts)
        self.assertEqual({q["topic"] for q in selected}, {"Definitions", "Examples", "Applications"})
        self.assertEqual(sum(q["kind"] == "true_false" for q in selected), 1)

    def test_reports_infeasible_even_with_enough_questions(self):
        self.assertIsNone(select_questions(self.pool, {"easy": 1, "medium": 1}, 2, 2))

    def test_removes_duplicate_and_invalid_candidates(self):
        question = Question(prompt="Is this a function?", choices=["True", "False"],
                            answer=0, explanation="Each input has one output.",
                            kind="true_false", difficulty="easy", source=1)
        duplicate = question.model_copy(update={"prompt": " IS THIS A FUNCTION! "})
        invalid = question.model_copy(update={"prompt": "Different question", "answer": 2})
        pool = validate_pool([question, duplicate, invalid], {1: {"heading": "Functions"}})
        self.assertEqual(len(pool), 1)
        self.assertIsNone(select_questions(pool, {"easy": 2}, 1, 0))

    def test_minimum_lectures_counts_distinct_source_jobs(self):
        pool = [
            {"difficulty": "easy", "topic": "Definitions", "kind": "mcq", "source": {"job_id": lecture}}
            for lecture in ("a", "a", "b")
        ]
        selected = select_questions(pool, {"easy": 2}, 2, 0, minimum_lectures=2)
        self.assertEqual({question["source"]["job_id"] for question in selected}, {"a", "b"})
        self.assertIsNone(select_questions(pool[:2], {"easy": 2}, 1, 0, minimum_lectures=2))

    def test_numerical_answers_use_exact_arithmetic(self):
        self.assertEqual(evaluate_expression("(0.1 + 0.2) / 0.6"), numerical_answer("1/2"))
        self.assertEqual(evaluate_expression("(-2) ** 2"), numerical_answer("4.0"))
        for expression in ("1 // 2", "2 ** 1000", "sqrt(9)"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                evaluate_expression(expression)

    def test_numerical_constraint_selects_verified_question(self):
        question = Question(prompt="Unverified prompt", expression="3 / 6", answer=7,
                            explanation="Unverified explanation", kind="numerical", difficulty="easy", source=1)
        pool = validate_pool([question], {1: {"heading": "Fractions"}})
        selected = select_questions(pool, {"easy": 1}, 1, 0, minimum_numerical=1)
        self.assertEqual(selected[0]["answer"], "1/2")
        self.assertEqual(selected[0]["prompt"], "Evaluate `3 / 6`.")
        self.assertIsNone(select_questions(self.pool, {"easy": 1}, 1, 0, minimum_numerical=1))
