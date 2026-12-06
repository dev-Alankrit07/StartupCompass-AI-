import unittest
from decimal import Decimal

from app import (
    MarketAssumption,
    MarketPersona,
    MarketResearchAnalysis,
    StartupIdea,
    User,
    app,
    db,
)
from market_research import (
    MarketInputError,
    calculate_bottom_up,
    calculate_top_down,
    generate_market_recommendations,
)
from test_support import create_logged_in_user, post_with_csrf


class MarketSizingTests(unittest.TestCase):
    def test_bottom_up_calculation_matches_documented_formulas(self):
        result = calculate_bottom_up("10000", "120", "30", "5")

        self.assertEqual(result["tam"], Decimal("1200000.00"))
        self.assertEqual(result["sam"], Decimal("360000.00"))
        self.assertEqual(result["som"], Decimal("18000.00"))
        self.assertIn("10000", str(result["inputs"]["potential_customers"]))
        self.assertEqual(len(result["formulas"]), 3)

    def test_top_down_calculation_and_zero_values(self):
        result = calculate_top_down("5000000", "20", "4")
        self.assertEqual(result["tam"], Decimal("5000000.00"))
        self.assertEqual(result["sam"], Decimal("1000000.00"))
        self.assertEqual(result["som"], Decimal("40000.00"))

        zero_result = calculate_bottom_up("0", "0", "0", "0")
        self.assertEqual(zero_result["tam"], Decimal("0.00"))
        self.assertEqual(zero_result["sam"], Decimal("0.00"))
        self.assertEqual(zero_result["som"], Decimal("0.00"))

    def test_rejects_negative_invalid_fractional_count_and_percentages(self):
        invalid_cases = [
            ("-1", "10", "25", "5"),
            ("5.5", "10", "25", "5"),
            ("5", "NaN", "25", "5"),
            ("5", "10", "101", "5"),
            ("5", "10", "25", "-1"),
        ]
        for values in invalid_cases:
            with self.subTest(values=values):
                with self.assertRaises(MarketInputError):
                    calculate_bottom_up(*values)
        with self.assertRaises(MarketInputError):
            calculate_top_down("100", "101", "5")

    def test_recommendations_use_idea_details_without_fabricated_sources(self):
        class Idea:
            name = "CampusMatch"
            target_customer = "college students seeking project teammates"
            problem = "difficulty finding teammates with complementary skills"
            solution = "a skill-based matching platform"

        recommendations = generate_market_recommendations(Idea())
        self.assertEqual(len(recommendations), 6)
        self.assertTrue(any("college students" in item["detail"] for item in recommendations))
        self.assertTrue(any("skill-based matching" in item["detail"] for item in recommendations))
        self.assertFalse(any("market size is" in item["detail"].lower() for item in recommendations))


class MarketResearchRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.user_id, _email = create_logged_in_user(self.client)
        self.idea = StartupIdea(
            owner_id=self.user_id,
            name="Temporary Market Research Test",
            description="A temporary test idea for the market workspace.",
            target_customer="College students",
            problem="Students have difficulty finding teammates.",
            solution="A skill-based project matching service.",
            competitors="",
            validation_evidence="",
            business_model="",
        )
        with app.app_context():
            db.session.add(self.idea)
            db.session.commit()
            self.idea_id = self.idea.id

    def tearDown(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            if user is not None:
                db.session.delete(user)
                db.session.commit()

    def post(self, values):
        return post_with_csrf(
            self.client,
            f"/market-research/{self.idea_id}",
            values,
        )

    def test_analysis_personas_assumptions_and_calculators_persist(self):
        page = self.client.get(f"/market-research/{self.idea_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Market opportunity analysis", page.data)

        analysis_response = self.post({
            "action": "save_analysis",
            "target_market": "<script>alert('market')</script> students in city colleges",
            "customer_segments": "First-year project teams",
            "problem_frequency": "Around major project deadlines; to verify",
            "problem_severity": "Missed deadlines and uneven workload",
            "existing_alternatives": "Group chats and campus notice boards",
            "potential_differentiators": "Skill and schedule matching",
            "barriers_to_entry": "Campus adoption and trust",
            "risks_uncertainties": "Willingness to pay is unknown",
            "next_research_steps": "Interview student project teams",
        })
        self.assertEqual(analysis_response.status_code, 302)
        page = self.client.get(f"/market-research/{self.idea_id}")
        self.assertIn(b"&lt;script&gt;alert(&#39;market&#39;)&lt;/script&gt;", page.data)
        self.assertNotIn(b"<script>alert('market')</script>", page.data)

        persona_data = {
            "action": "save_persona",
            "name": "Deadline-focused team lead",
            "segment": "College project team leaders",
            "demographics": "Optional, not yet established",
            "location": "Local colleges",
            "needs_pain_points": "Needs teammates with relevant skills",
            "alternatives": "Class chats",
            "buying_motivations": "Faster team formation",
            "adoption_barriers": "Trust and campus coverage",
            "supporting_evidence": "Research hypothesis; interviews not yet done",
        }
        self.assertEqual(self.post(persona_data).status_code, 302)
        with app.app_context():
            persona = MarketPersona.query.filter_by(idea_id=self.idea_id).one()
            persona_id = persona.id
            foreign_idea = StartupIdea(
                owner_id=self.user_id,
                name="Temporary Foreign Idea",
                description="Separate idea used to test relationship scoping.",
                target_customer="Other students",
                problem="A different problem needing more than ten characters.",
                solution="A different solution with enough detail for validation.",
                competitors="",
                validation_evidence="",
                business_model="",
            )
            db.session.add(foreign_idea)
            db.session.commit()
            foreign_idea_id = foreign_idea.id
        self.assertEqual(self.post(persona_data).status_code, 400)
        self.assertEqual(
            self.client.get(
                f"/market-research/{self.idea_id}?edit_persona={persona_id}"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                f"/market-research/{foreign_idea_id}?edit_persona={persona_id}"
            ).status_code,
            404,
        )
        self.assertIn(
            f"/market-research/{self.idea_id}".encode(),
            self.client.get("/dashboard").data,
        )
        self.assertIn(
            f"/market-research/{self.idea_id}".encode(),
            self.client.get(f"/results/{self.idea_id}").data,
        )
        with app.app_context():
            foreign_idea = db.session.get(StartupIdea, foreign_idea_id)
            db.session.delete(foreign_idea)
            db.session.commit()

        updated_persona = dict(persona_data, persona_id=str(persona_id), name="Student team lead")
        self.assertEqual(self.post(updated_persona).status_code, 302)
        self.assertEqual(
            self.client.get(f"/market-research/999999").status_code,
            404,
        )
        self.assertEqual(self.client.get("/market-research?idea_id=not-an-id").status_code, 404)

        bottom_up = {
            "action": "calculate_bottom_up",
            "bottom_up_currency": "USD",
            "bottom_up_customers": "10000",
            "bottom_up_annual_spend": "120",
            "bottom_up_serviceable_percentage": "30",
            "bottom_up_obtainable_percentage": "5",
        }
        self.assertEqual(self.post(bottom_up).status_code, 302)
        page = self.client.get(f"/market-research/{self.idea_id}")
        self.assertIn(b"USD 1,200,000.00", page.data)
        self.assertIn(b"USD 360,000.00", page.data)
        self.assertIn(b"USD 18,000.00", page.data)

        with app.app_context():
            analysis = MarketResearchAnalysis.query.filter_by(idea_id=self.idea_id).one()
            analysis_id = analysis.id
            self.assertEqual(analysis.sizing_method, "bottom_up")
            self.assertEqual(analysis.bottom_up_customers, "10000")

        top_down = {
            "action": "calculate_top_down",
            "top_down_currency": "INR",
            "top_down_market_size": "5000000",
            "top_down_serviceable_percentage": "20",
            "top_down_obtainable_percentage": "4",
        }
        self.assertEqual(self.post(top_down).status_code, 302)
        page = self.client.get(f"/market-research/{self.idea_id}")
        self.assertIn(b"USD 1,200,000.00", page.data)
        self.assertIn(b"INR 1,000,000.00", page.data)
        self.assertIn(b"INR 40,000.00", page.data)
        with app.app_context():
            analysis = db.session.get(MarketResearchAnalysis, analysis_id)
            self.assertEqual(analysis.sizing_method, "top_down")
            self.assertEqual(analysis.currency, "INR")
            self.assertEqual(analysis.bottom_up_currency, "USD")
            self.assertEqual(analysis.top_down_currency, "INR")

        invalid = dict(bottom_up, bottom_up_customers="-2")
        self.assertEqual(self.post(invalid).status_code, 400)
        invalid_percentage = dict(bottom_up, bottom_up_serviceable_percentage="101")
        self.assertEqual(self.post(invalid_percentage).status_code, 400)

        assumption_data = {
            "action": "save_assumption",
            "statement": "Students face this problem before project deadlines",
            "importance": "High",
            "confidence": "Low",
            "evidence": "No interview evidence yet",
            "validation_status": "Untested",
            "next_action": "Interview students who recently formed teams",
        }
        self.assertEqual(self.post(assumption_data).status_code, 302)
        with app.app_context():
            assumption = MarketAssumption.query.filter_by(idea_id=self.idea_id).one()
            assumption_id = assumption.id
        self.assertEqual(self.post(assumption_data).status_code, 400)
        update_assumption = dict(
            assumption_data,
            assumption_id=str(assumption_id),
            confidence="Medium",
            validation_status="In Progress",
            evidence="Two interviews completed; more needed",
        )
        self.assertEqual(self.post(update_assumption).status_code, 302)
        self.assertEqual(
            self.client.get(
                f"/market-research/{self.idea_id}?edit_assumption={assumption_id}"
            ).status_code,
            200,
        )

        self.assertEqual(self.post({
            "action": "delete_assumption",
            "assumption_id": str(assumption_id),
        }).status_code, 302)
        self.assertEqual(self.post({
            "action": "delete_persona",
            "persona_id": str(persona_id),
        }).status_code, 302)
        with app.app_context():
            self.assertEqual(MarketAssumption.query.filter_by(idea_id=self.idea_id).count(), 0)
            self.assertEqual(MarketPersona.query.filter_by(idea_id=self.idea_id).count(), 0)


if __name__ == "__main__":
    unittest.main()
