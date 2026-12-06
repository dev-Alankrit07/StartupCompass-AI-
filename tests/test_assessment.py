import unittest
from types import SimpleNamespace

from assessment import assess_idea


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.idea = SimpleNamespace(
            name="CampusConnect",
            description="A service that helps students find project teammates.",
            target_customer="College students looking for teammates for class projects",
            problem=(
                "Students often spend hours finding reliable teammates before a "
                "project deadline, and mismatched schedules delay their work."
            ),
            solution=(
                "A platform matches students for class projects by skills, "
                "availability, and preferred working style."
            ),
            competitors="Class group chats and campus forums; compare their reach and response time.",
            validation_evidence="Interviewed 5 students last week; 4 use group chats and 3 reported delays.",
            business_model=(
                "Students use the basic matching service free; campus departments "
                "pay a monthly subscription. Estimate support and acquisition costs."
            ),
        )

    def test_returns_complete_structured_assessment(self):
        result = assess_idea(self.idea)

        self.assertEqual(len(result["categories"]), 6)
        self.assertEqual(len(result["strengths"]), 3)
        self.assertEqual(len(result["risks"]), 3)
        self.assertEqual(len(result["action_plan"]), 5)
        self.assertEqual(len(result["interview_questions"]), 6)
        self.assertEqual(len(result["experiments"]), 4)
        self.assertEqual(len(result["competitor_research"]), 3)
        self.assertTrue(0 <= result["score"] <= 100)
        self.assertTrue(all(0 <= item["score"] <= 100 for item in result["categories"]))

    def test_new_evidence_fields_improve_their_relevant_scores(self):
        without_evidence = SimpleNamespace(**vars(self.idea))
        without_evidence.validation_evidence = ""
        without_evidence.business_model = ""

        with_evidence = assess_idea(self.idea)
        without_evidence_result = assess_idea(without_evidence)

        with_scores = {item["key"]: item["score"] for item in with_evidence["categories"]}
        without_scores = {
            item["key"]: item["score"] for item in without_evidence_result["categories"]
        }
        self.assertGreater(with_scores["validation"], without_scores["validation"])
        self.assertGreater(with_scores["business_model"], without_scores["business_model"])

    def test_planned_or_denied_research_is_not_counted_as_validation(self):
        idea = SimpleNamespace(**vars(self.idea))
        idea.validation_evidence = (
            "No interviews yet; I plan to survey 5 students next week."
        )

        result = assess_idea(idea)
        validation = next(
            category for category in result["categories"]
            if category["key"] == "validation"
        )

        self.assertEqual(validation["score"], 0)
        self.assertIn("plans to test are not results", validation["missing"][0])

    def test_missing_optional_fields_and_special_characters_are_safe(self):
        sparse_idea = SimpleNamespace(
            name='A & "B"',
            description="A small idea description.",
            target_customer="",
            problem=None,
            solution="",
            competitors=None,
            validation_evidence=None,
            business_model=None,
        )

        result = assess_idea(sparse_idea)

        self.assertEqual(len(result["action_plan"]), 5)
        self.assertIn('A & "B"', result["summary"])
        self.assertTrue(all(item["missing"] for item in result["categories"]))


if __name__ == "__main__":
    unittest.main()
