import json
import unittest
import uuid
from unittest.mock import patch

from app import (
    Competitor,
    CompetitorResearch,
    FinancialExpense,
    FinancialPlan,
    MarketAssumption,
    MarketPersona,
    MarketResearchAnalysis,
    StartupIdea,
    User,
    ValidationActivity,
    ValidationPlan,
    app,
    db,
)
from report_builder import REPORT_TYPES, ReportTooLargeError
from test_support import TEST_PASSWORD, create_logged_in_user


class ReportsTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.user_id, _email = create_logged_in_user(self.client, "Report owner")
        with app.app_context():
            idea = StartupIdea(
                owner_id=self.user_id,
                name="Path/../ <script>",
                description="<script>alert('description')</script> startup idea",
                target_customer="College students building project teams",
                problem="Students struggle to find project teammates with complementary skills.",
                solution="A skill-based project matching service for campus teams.",
                competitors="Group chats and campus notice boards",
                validation_evidence="Interviewed 3 students in a first exploratory round.",
                business_model="Possible student subscription; willingness to pay is unverified.",
            )
            db.session.add(idea)
            db.session.flush()
            self.idea_id = idea.id

            validation = ValidationPlan(
                idea_id=idea.id,
                interview_json=json.dumps({
                    "questions": ["Tell me about your last project team search."],
                    "follow_ups": ["What did you do next?"],
                }),
                survey_json=json.dumps([{
                    "type": "multiple_choice",
                    "question": "How often do you seek teammates?",
                    "choices": ["Weekly", "Monthly"],
                }]),
                experiment_json=json.dumps([]),
            )
            db.session.add(validation)
            db.session.flush()
            db.session.add(ValidationActivity(
                plan_id=validation.id,
                activity_type="experiment",
                title="Customer interview pilot",
                details="Recruit a small set of students.",
                status="Completed",
                observations="Three participants described recent team searches.",
                outcome="Problem frequency needs more interviews.",
            ))
            db.session.add(Competitor(
                idea_id=idea.id,
                name="Campus Teams",
                website_url="https://example.test",
                description="A saved alternative for team formation.",
                target_customers="University students",
                main_problem="Finding teammates",
                features="Profile matching",
                pricing="Not verified",
                strengths="Existing campus reach",
                weaknesses="Limited schedule filters",
                source_notes="Notes from a founder review",
            ))
            db.session.add(CompetitorResearch(
                idea_id=idea.id,
                source_name="Product page",
                source_url="https://example.test/source",
                notes="Pricing and availability require verification.",
            ))
            db.session.add(MarketResearchAnalysis(
                idea_id=idea.id,
                target_market="Students in project-based courses",
                customer_segments="Course teams",
                problem_frequency="More common near project deadlines",
                risks_uncertainties="Willingness to pay is unknown",
                bottom_up_customers="1000",
                bottom_up_annual_spend="120",
                bottom_up_serviceable_percentage="25",
                bottom_up_obtainable_percentage="10",
                bottom_up_currency="USD",
            ))
            db.session.add(MarketPersona(
                idea_id=idea.id,
                name="Deadline-focused team lead",
                segment="Course project leaders",
                demographics="College students",
                location="Local campuses",
                needs_pain_points="Find reliable teammates quickly",
                alternatives="Class group chats",
                buying_motivations="Reduce coordination time",
                adoption_barriers="Trust and adoption",
                supporting_evidence="Interview notes; small sample",
            ))
            db.session.add(MarketAssumption(
                idea_id=idea.id,
                statement="Team leaders will try a matching workflow",
                importance="High",
                confidence="Low",
                evidence="One exploratory interview",
                validation_status="Unvalidated",
                next_action="Run five problem interviews",
            ))
            db.session.add(FinancialPlan(
                idea_id=idea.id,
                value_proposition="Help student teams find project partners",
                target_customer="College students",
                customer_problem="Finding teammates with suitable skills",
                revenue_model="Subscription",
                sales_channels="Campus communities",
                acquisition_approach="Test student club outreach",
                key_activities="Maintain matching platform",
                key_resources="Software and community support",
                key_partners="Campus clubs",
                main_cost_drivers="Hosting and support",
                pricing_currency="USD",
                product_name="Team plan",
                pricing_model="Subscription",
                proposed_price="20",
                billing_frequency="Monthly",
                expected_customers="50",
                purchases_per_customer="2",
                discount_percent="10",
                pricing_variable_cost="4",
                starting_customers="10",
                new_customers_per_month="5",
                monthly_churn_percent="10",
                average_revenue_per_customer="20",
                variable_cost_per_customer="3",
                monthly_fixed_costs="100",
                initial_startup_costs="200",
                starting_cash="1000",
                projection_months=2,
            ))
            db.session.add(FinancialExpense(
                idea_id=idea.id,
                name="Hosting",
                category="Hosting and software",
                amount="120",
                currency="USD",
                frequency="Monthly",
                notes="Early estimate",
            ))
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            if user is not None:
                db.session.delete(user)
                db.session.commit()
            if getattr(self, "other_user_id", None):
                other_user = db.session.get(User, self.other_user_id)
                if other_user is not None:
                    db.session.delete(other_user)
                    db.session.commit()

    def test_preview_and_both_exports_work_for_every_report_type(self):
        expected_text = {
            "assessment": "Documentation and evidence readiness",
            "validation": "Survey responses are not stored",
            "evidence": "Assumptions, experiments, and recorded evidence",
            "competitors": "Campus Teams",
            "market": "TAM, SAM, and SOM estimates",
            "financial": "Revenue and cash-flow projection",
            "dossier": "Complete Startup Dossier",
        }
        for report_type in REPORT_TYPES:
            with self.subTest(report_type=report_type):
                center = self.client.get(
                    f"/reports?idea_id={self.idea_id}&report_type={report_type}"
                )
                self.assertEqual(center.status_code, 200)
                self.assertIn(b"reportPreview", center.data)
                self.assertIn(
                    b"Reports &amp; Export",
                    self.client.get("/dashboard").data,
                )
                self.assertIn(
                    b"Create a report",
                    self.client.get(f"/results/{self.idea_id}").data,
                )

                preview = self.client.get(
                    f"/reports/{self.idea_id}/{report_type}/preview"
                )
                self.assertEqual(preview.status_code, 200)
                self.assertIn(expected_text[report_type].encode(), preview.data)

                html = self.client.get(
                    f"/reports/{self.idea_id}/{report_type}/html"
                )
                self.assertEqual(html.status_code, 200)
                self.assertIn("attachment;", html.headers["Content-Disposition"])
                self.assertTrue(html.headers["Content-Disposition"].endswith(".html\""))
                self.assertIn(b"StartupCompass AI", html.data)

                pdf = self.client.get(
                    f"/reports/{self.idea_id}/{report_type}/pdf"
                )
                self.assertEqual(pdf.status_code, 200)
                self.assertTrue(pdf.data.startswith(b"%PDF-"))
                self.assertIn(".pdf\"", pdf.headers["Content-Disposition"])

    def test_reports_escape_untrusted_html_and_include_saved_assumptions(self):
        preview = self.client.get(
            f"/reports/{self.idea_id}/assessment/preview"
        )
        self.assertIn(b"&lt;script&gt;alert(&#39;description&#39;)&lt;/script&gt;", preview.data)
        self.assertNotIn(b"<script>alert('description')</script>", preview.data)

        financial = self.client.get(
            f"/reports/{self.idea_id}/financial/preview"
        )
        self.assertIn(b"USD 1800.00", financial.data)
        self.assertIn(b"USD 140.00", financial.data)
        self.assertIn(b"Month 1", financial.data)
        self.assertIn(b"guarantees of business success", financial.data)
        dossier = self.client.get(f"/reports/{self.idea_id}/dossier/preview")
        self.assertIn(b"Campus Teams", dossier.data)
        self.assertIn(b"Interview guide", dossier.data)
        self.assertIn(b"Pricing estimates and break-even", dossier.data)

        market = self.client.get(f"/reports/{self.idea_id}/market/preview")
        self.assertIn(b"3000.00", market.data)
        self.assertIn(b"Deadline-focused team lead", market.data)

    def test_report_center_rejects_invalid_ids_and_report_types(self):
        self.assertEqual(self.client.get("/reports?idea_id=invalid").status_code, 404)
        self.assertEqual(self.client.get("/reports?idea_id=99999999").status_code, 404)
        self.assertEqual(
            self.client.get(f"/reports/{self.idea_id}/unknown/preview").status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/reports/99999999/dossier/pdf").status_code,
            404,
        )

    def test_oversized_report_errors_are_handled_without_a_fake_download(self):
        with patch("app.build_report", side_effect=ReportTooLargeError()):
            preview = self.client.get(
                f"/reports/{self.idea_id}/dossier/preview"
            )
            self.assertEqual(preview.status_code, 413)
            self.assertIn(b"too large to preview", preview.data)

            html_download = self.client.get(
                f"/reports/{self.idea_id}/dossier/html"
            )
            pdf_download = self.client.get(
                f"/reports/{self.idea_id}/dossier/pdf"
            )
            self.assertEqual(html_download.status_code, 302)
            self.assertEqual(pdf_download.status_code, 302)
            self.assertNotIn("Content-Disposition", html_download.headers)
            self.assertNotIn("Content-Disposition", pdf_download.headers)

    def test_pdf_handles_long_text_and_unusual_characters(self):
        with app.app_context():
            idea = db.session.get(StartupIdea, self.idea_id)
            idea.description = (
                chr(0x20B9)
                + chr(0x1F680)
                + "\x01"
                + "A detailed saved note. " * 600
            )
            db.session.commit()

        response = self.client.get(
            f"/reports/{self.idea_id}/assessment/pdf"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"%PDF-"))
        self.assertGreater(len(response.data), 1000)

    def test_reports_are_live_views_and_missing_data_is_explicit(self):
        with app.app_context():
            empty_idea = StartupIdea(
                owner_id=self.user_id,
                name="Idea without saved workspaces",
                description="An idea without optional workspace records.",
                target_customer="Students exploring a problem",
                problem="A problem with enough text for the saved idea.",
                solution="A simple proposed solution with enough description.",
                competitors="",
                validation_evidence="",
                business_model="",
            )
            db.session.add(empty_idea)
            db.session.commit()
            empty_id = empty_idea.id

        validation = self.client.get(f"/reports/{empty_id}/validation/preview")
        self.assertIn(b"No saved customer validation plan", validation.data)
        market = self.client.get(f"/reports/{empty_id}/market/preview")
        self.assertIn(b"No saved customer personas", market.data)
        financial = self.client.get(f"/reports/{empty_id}/financial/preview")
        self.assertIn(b"No saved business model or financial plan", financial.data)

        update_token = self.client.get("/reports").data
        self.assertIn(b"Reports &amp; Export", update_token)
        with app.app_context():
            idea = db.session.get(StartupIdea, self.idea_id)
            idea.name = "Updated name"
            db.session.commit()
        refreshed = self.client.get(f"/reports/{self.idea_id}/assessment/preview")
        self.assertIn(b"Updated name", refreshed.data)

    def test_other_account_cannot_preview_or_export_an_idea(self):
        other_client = app.test_client()
        self.other_user_id, other_email = create_logged_in_user(
            other_client,
            "Different account",
        )
        self.assertNotIn(
            b"Path/../",
            other_client.get("/reports").data,
        )
        for route in ("preview", "html", "pdf"):
            response = other_client.get(
                f"/reports/{self.idea_id}/dossier/{route}"
            )
            self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
