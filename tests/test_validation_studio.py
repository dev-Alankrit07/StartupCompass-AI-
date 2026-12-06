import unittest
from types import SimpleNamespace

from validation_studio import generate_validation_kit


class ValidationStudioTests(unittest.TestCase):
    def setUp(self):
        self.idea = SimpleNamespace(
            name="Campus & Connect",
            target_customer="College students looking for project teammates",
            problem="Students often spend hours finding teammates before deadlines.",
            solution="A platform matches students by skills and availability.",
            competitors="Class group chats and campus forums",
            business_model="Campus departments might pay a monthly subscription.",
        )

    def test_builds_interviews_survey_and_five_experiments(self):
        kit = generate_validation_kit(self.idea)

        self.assertEqual(len(kit["interviews"]["questions"]), 10)
        self.assertGreaterEqual(len(kit["interviews"]["follow_ups"]), 3)
        self.assertEqual(len(kit["survey"]), 7)
        self.assertEqual(len(kit["experiments"]), 5)
        self.assertTrue(all(item["objective"] for item in kit["experiments"]))
        self.assertTrue(all(item["instructions"] for item in kit["experiments"]))
        self.assertTrue(all(item["time"] for item in kit["experiments"]))
        self.assertTrue(all(item["cost"] for item in kit["experiments"]))
        self.assertTrue(all(item["evidence"] for item in kit["experiments"]))
        self.assertTrue(all(item["criterion"] for item in kit["experiments"]))

    def test_uses_idea_text_without_claiming_external_research(self):
        kit = generate_validation_kit(self.idea)

        self.assertIn("Students often spend hours", kit["interviews"]["questions"][0])
        self.assertIn("College students", kit["interviews"]["questions"][0])
        self.assertIn("Class group chats", kit["interviews"]["alternatives_follow_up"])
        self.assertIn("monthly subscription", kit["interviews"]["spending_follow_up"])
        self.assertIn("No external research", kit["method_note"])

    def test_empty_and_special_character_inputs_are_safe(self):
        sparse_idea = SimpleNamespace(
            name='<Idea & "Co">',
            target_customer="",
            problem=None,
            solution="",
            competitors=None,
            business_model=None,
        )

        kit = generate_validation_kit(sparse_idea)

        self.assertEqual(len(kit["interviews"]["questions"]), 10)
        self.assertEqual(len(kit["experiments"]), 5)
        self.assertIn("people who may experience", kit["customer"])
        self.assertIn("the problem you want to understand", kit["problem"])


if __name__ == "__main__":
    unittest.main()
