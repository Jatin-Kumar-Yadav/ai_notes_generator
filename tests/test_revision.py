import unittest

from backend.revision import revision_path


class RevisionPathTest(unittest.TestCase):
    def setUp(self):
        self.graph = {
            "topics": [
                {"id": "algebra", "title": "Algebra", "assessed": 5, "correct": 4},
                {"id": "factors", "title": "Factorization", "assessed": 3, "correct": 1},
                {"id": "quadratics", "title": "Quadratics", "assessed": 0, "correct": 0},
            ],
            "prerequisites": [
                {"before": "algebra", "after": "factors"},
                {"before": "factors", "after": "quadratics"},
            ],
        }

    def test_initial_mastery_and_ordered_actions(self):
        result = revision_path(self.graph, "quadratics")
        self.assertEqual(result["status"], "found")
        self.assertEqual(result["initial"], ["algebra"])
        self.assertEqual(result["cost"], 2)
        self.assertEqual([step["id"] for step in result["steps"]], ["factors", "quadratics"])
        self.assertEqual([step["action"] for step in result["steps"]],
                         ["Review and take a quiz", "Study and take a quiz"])

    def test_already_mastered_target_has_zero_cost(self):
        self.assertEqual(revision_path(self.graph, "algebra")["cost"], 0)

    def test_no_path_when_unmastered_topics_require_each_other(self):
        self.graph["prerequisites"].append({"before": "quadratics", "after": "factors"})
        self.assertEqual(revision_path(self.graph, "quadratics")["status"], "blocked")
