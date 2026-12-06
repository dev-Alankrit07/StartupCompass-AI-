import unittest
import uuid
from datetime import date

from app import (
    ExperimentEvidence,
    IdeaAssumption,
    StartupIdea,
    User,
    ValidationExperiment,
    app,
    db,
)
from evidence_loop import dashboard_metrics, recommend_next_actions
from test_support import create_logged_in_user, post_with_csrf


class EvidenceLoopTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.user_id, _email = create_logged_in_user(self.client, "Evidence owner")
        with app.app_context():
            idea = StartupIdea(
                owner_id=self.user_id,
                name="Campus Shirt Studio",
                description="A made-to-order shirt design service for campus groups.",
                target_customer="Student clubs choosing merchandise for events",
                problem="Student clubs spend time finding affordable event shirts.",
                solution="Offer sample designs and small-batch local printing.",
                competitors="Online print shops and local printers",
                validation_evidence="",
                business_model="Possible per-shirt price; willingness to pay is untested.",
            )
            db.session.add(idea)
            db.session.commit()
            self.idea_id = idea.id

    def tearDown(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            if user is not None:
                db.session.delete(user)
                db.session.commit()

    def create_assumption(self, description="Club leaders will request sample designs"):
        response = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "create_assumption",
                "description": description,
                "category": "demand",
                "importance": "high",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            return IdeaAssumption.query.filter_by(
                idea_id=self.idea_id,
                description=description,
            ).one().id

    def create_experiment(self, assumption_id):
        response = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "create_experiment",
                "assumption_id": str(assumption_id),
                "title": "Show three sample shirt designs",
                "hypothesis": "At least three of five club leaders request a quote.",
                "target_group": "Student club leaders planning an event",
                "method": "prototype",
                "steps": "Show three mockups and record selections and quote requests.",
                "success_criteria": "At least three participants request a printing quote.",
                "expected_budget": "20.50",
                "start_date": "2026-10-01",
                "target_completion_date": "2026-10-10",
                "status": "planned",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            return ValidationExperiment.query.filter_by(
                idea_id=self.idea_id,
                title="Show three sample shirt designs",
            ).one().id

    def test_assumptions_are_created_and_supported_requires_evidence(self):
        invalid = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "create_assumption",
                "description": "x" * 501,
                "category": "invented",
                "importance": "urgent",
            },
        )
        self.assertEqual(invalid.status_code, 400)

        assumption_id = self.create_assumption()
        unsupported = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "update_assumption",
                "assumption_id": str(assumption_id),
                "description": "Club leaders will request sample designs",
                "category": "demand",
                "importance": "high",
                "status": "supported",
                "evidence_summary": "",
            },
        )
        self.assertEqual(unsupported.status_code, 400)
        self.assertIn(b"Add the evidence supporting this status", unsupported.data)

        saved = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "update_assumption",
                "assumption_id": str(assumption_id),
                "description": "Club leaders will request sample designs",
                "category": "demand",
                "importance": "high",
                "status": "supported",
                "evidence_summary": "Two club leaders requested a quote.",
            },
        )
        self.assertEqual(saved.status_code, 302)
        with app.app_context():
            assumption = db.session.get(IdeaAssumption, assumption_id)
            self.assertEqual(assumption.status, "supported")
            self.assertEqual(assumption.evidence_summary, "Two club leaders requested a quote.")

    def test_experiment_and_evidence_persist_and_update_the_linked_assumption(self):
        assumption_id = self.create_assumption()
        experiment_id = self.create_experiment(assumption_id)
        with app.app_context():
            assumption = db.session.get(IdeaAssumption, assumption_id)
            experiment = db.session.get(ValidationExperiment, experiment_id)
            self.assertEqual(assumption.status, "testing")
            self.assertEqual(experiment.assumption_id, assumption_id)
            self.assertEqual(experiment.expected_budget, 20.5)

        invalid = post_with_csrf(
            self.client,
            f"/evidence/{self.idea_id}",
            {
                "action": "save_evidence",
                "experiment_id": str(experiment_id),
                "actions_taken": "Showed mockups.",
                "participant_count": "-1",
                "observations": "No quote requests.",
                "conclusion": "rejected",
                "recorded_date": "2026-10-11",
            },
        )
        self.assertEqual(invalid.status_code, 400)

        data = {
            "action": "save_evidence",
            "experiment_id": str(experiment_id),
            "actions_taken": "Showed three sample designs to five club leaders.",
            "participant_count": "5",
            "observations": "One person requested a quote; four did not.",
            "customer_feedback": "The price estimate was higher than expected.",
            "actual_expenses": "12.25",
            "conclusion": "rejected",
            "source_url": "https://example.test/notes",
            "recorded_date": "2026-10-11",
        }
        first = post_with_csrf(self.client, f"/evidence/{self.idea_id}", data)
        self.assertEqual(first.status_code, 302)

        with app.app_context():
            experiment = db.session.get(ValidationExperiment, experiment_id)
            assumption = db.session.get(IdeaAssumption, assumption_id)
            record = experiment.evidence
            self.assertEqual(experiment.status, "completed")
            self.assertEqual(assumption.status, "rejected")
            self.assertEqual(record.participant_count, 5)
            self.assertEqual(record.actual_expenses, 12.25)
            self.assertEqual(record.recorded_at.date(), date(2026, 10, 11))
            self.assertEqual(
                ExperimentEvidence.query.filter_by(experiment_id=experiment_id).count(),
                1,
            )
            recommendation = recommend_next_actions(
                92, [assumption], [experiment], [record]
            )[0]
            self.assertIn("customer", recommendation["title"].casefold())

        data["observations"] = "A repeated second test still had low quote requests."
        updated = post_with_csrf(self.client, f"/evidence/{self.idea_id}", data)
        self.assertEqual(updated.status_code, 302)
        with app.app_context():
            self.assertEqual(
                ExperimentEvidence.query.filter_by(experiment_id=experiment_id).count(),
                1,
            )
            self.assertEqual(
                db.session.get(ValidationExperiment, experiment_id).evidence.observations,
                data["observations"],
            )

    def test_inconclusive_evidence_recommends_retest_not_validation(self):
        assumption = IdeaAssumption(
            id=100001,
            idea_id=self.idea_id,
            description="People prefer custom designs",
            category="differentiation",
            importance="high",
            status="inconclusive",
            evidence_summary="Participants had mixed reactions.",
        )
        recommendation = recommend_next_actions(85, [assumption], [], [])
        self.assertEqual(recommendation[0]["title"], "Redesign the inconclusive experiment")

    def test_dashboard_uses_persisted_data_and_owner_scope(self):
        assumption_id = self.create_assumption()
        experiment_id = self.create_experiment(assumption_id)
        response = self.client.get(f"/evidence/{self.idea_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"1</strong><span>Untested or testing", response.data)
        self.assertIn(b"Show three sample shirt designs", response.data)
        self.assertIn(b"Evidence recorded in the last six months", response.data)

        other_client = app.test_client()
        other_id, _ = create_logged_in_user(other_client, "Different account")
        try:
            self.assertEqual(
                other_client.get(f"/evidence/{self.idea_id}").status_code,
                404,
            )
            denied = post_with_csrf(
                other_client,
                f"/evidence/{self.idea_id}",
                {
                    "action": "update_experiment",
                    "experiment_id": str(experiment_id),
                    "assumption_id": str(assumption_id),
                },
            )
            self.assertEqual(denied.status_code, 404)
        finally:
            with app.app_context():
                user = db.session.get(User, other_id)
                if user is not None:
                    db.session.delete(user)
                    db.session.commit()

    def test_dashboard_metric_counts_are_derived_from_records(self):
        class Item:
            def __init__(self, status, recorded_at=None):
                self.status = status
                self.recorded_at = recorded_at

        metrics = dashboard_metrics(
            [Item("untested"), Item("supported"), Item("rejected")],
            [Item("planned"), Item("completed"), Item("cancelled")],
            [],
        )
        self.assertEqual(metrics["assumptions"], 3)
        self.assertEqual(metrics["untested"], 1)
        self.assertEqual(metrics["supported"], 1)
        self.assertEqual(metrics["rejected"], 1)
        self.assertEqual(metrics["planned_experiments"], 1)
        self.assertEqual(metrics["completed_experiments"], 1)
        self.assertEqual(sum(item["count"] for item in metrics["timeline"]), 0)


if __name__ == "__main__":
    unittest.main()
