import unittest
from types import SimpleNamespace

from app import _valid_optional_url
from competitor_intelligence import analyze_differentiation


class CompetitorIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.idea = SimpleNamespace(
            solution="A platform matches students by skills and availability.",
            problem="Students struggle to find reliable project teammates.",
            target_customer="College students needing teammates for projects",
            description="A campus project matching service.",
        )

    def test_analysis_uses_entered_features_and_marks_outputs_as_hypotheses(self):
        competitors = [
            SimpleNamespace(
                id=1,
                name="GroupChat",
                description="Messaging tool",
                target_customers="College students",
                features="Messaging, file sharing, messaging",
                weaknesses="Hard to find members by skill",
            ),
            SimpleNamespace(
                id=2,
                name="CampusBoard",
                description="Student project board",
                target_customers="College students",
                features="Messaging, team posts",
                weaknesses="",
            ),
        ]

        result = analyze_differentiation(self.idea, competitors)

        self.assertIn("messaging", result["common_features"])
        self.assertTrue(result["potential_gaps"])
        self.assertEqual(len(result["differentiators"]), 3)
        self.assertEqual(len(result["research_questions"]), 5)
        self.assertEqual(len(result["actions"]), 3)
        self.assertIn("hypotheses", result["note"])
        self.assertTrue(result["has_competitors"])

    def test_empty_competitor_set_does_not_invent_market_gaps(self):
        result = analyze_differentiation(self.idea, [])

        self.assertFalse(result["common_features"])
        self.assertFalse(result["has_competitors"])
        self.assertIn("No competitors are recorded", result["potential_gaps"][0])
        self.assertIn("hypotheses", result["note"])

    def test_optional_urls_require_safe_http_urls_and_valid_ports(self):
        self.assertTrue(_valid_optional_url(""))
        self.assertTrue(_valid_optional_url("https://example.com:443/path"))
        self.assertFalse(_valid_optional_url("javascript:alert(1)"))
        self.assertFalse(_valid_optional_url("https://example.com:65536"))
        self.assertFalse(_valid_optional_url("https://example.com:invalid"))


if __name__ == "__main__":
    unittest.main()
