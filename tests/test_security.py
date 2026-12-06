import os
import unittest
from html.parser import HTMLParser
from unittest.mock import patch
import uuid

from app import (
    Competitor,
    CompetitorResearch,
    FinancialExpense,
    FinancialPlan,
    MarketAssumption,
    MarketPersona,
    MarketResearchAnalysis,
    MentorConversation,
    MentorMessage,
    StartupIdea,
    User,
    ValidationActivity,
    ValidationPlan,
    app,
    db,
    migrate_user_ownership_columns,
)
from test_support import TEST_PASSWORD, csrf_token, post_with_csrf


class PostFormCsrfParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self._active_post_form = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form":
            is_post = attributes.get("method", "get").casefold() == "post"
            if is_post:
                self._active_post_form = False
        elif (
            tag == "input"
            and self._active_post_form is not None
            and attributes.get("name") == "csrf_token"
            and attributes.get("value")
        ):
            self._active_post_form = True

    def handle_endtag(self, tag):
        if tag == "form" and self._active_post_form is not None:
            self.forms.append(self._active_post_form)
            self._active_post_form = None


def test_user(name, email=None):
    email = email or f"security-{uuid.uuid4().hex}@example.test"
    with app.app_context():
        user = User(name=name, email=email)
        user.set_password(TEST_PASSWORD)
        db.session.add(user)
        db.session.commit()
        return user.id, user.email


def signed_in_client(email, password=TEST_PASSWORD):
    client = app.test_client()
    token = csrf_token(client)
    response = client.post(
        "/login",
        data={"csrf_token": token, "email": email, "password": password},
    )
    if response.status_code != 302:
        raise AssertionError(f"Could not sign in test account: {response.status_code}")
    return client


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.remote_addr = f"127.0.0.{10 + (uuid.uuid4().int % 200)}"

    def test_registration_login_logout_and_password_hashing(self):
        self.assertEqual(self.client.get("/register").status_code, 200)
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(
            self.client.post("/login", data={"email": "x@example.test", "password": "bad"}).status_code,
            400,
        )

        invalid = post_with_csrf(self.client, "/register", {
            "name": "New user",
            "email": "new-user@example.test",
            "password": "short",
            "password_confirmation": "different",
        })
        self.assertEqual(invalid.status_code, 400)

        email = f"new-{uuid.uuid4().hex}@example.test"
        registration = post_with_csrf(self.client, "/register", {
            "name": "New user",
            "email": email,
            "password": TEST_PASSWORD,
            "password_confirmation": TEST_PASSWORD,
        })
        self.assertEqual(registration.status_code, 302)
        with app.app_context():
            user = User.query.filter_by(email=email).one()
            user_id = user.id
            self.assertNotEqual(user.password_hash, TEST_PASSWORD)
            self.assertTrue(user.check_password(TEST_PASSWORD))

        duplicate_client = app.test_client()
        duplicate = post_with_csrf(duplicate_client, "/register", {
            "name": "Duplicate",
            "email": email.upper(),
            "password": TEST_PASSWORD,
            "password_confirmation": TEST_PASSWORD,
        })
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn(b"already exists", duplicate.data)

        logout = post_with_csrf(self.client, "/logout")
        self.assertEqual(logout.status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        bad_login = post_with_csrf(self.client, "/login", {
            "email": email,
            "password": "Wrong-password-000!",
        })
        self.assertEqual(bad_login.status_code, 401)
        good_login = post_with_csrf(self.client, "/login", {
            "email": email,
            "password": TEST_PASSWORD,
        })
        self.assertEqual(good_login.status_code, 302)

        with app.app_context():
            user = db.session.get(User, user_id)
            db.session.delete(user)
            db.session.commit()

    def test_csrf_protects_authenticated_and_signed_out_state_changes(self):
        visitor = app.test_client()
        self.assertEqual(
            visitor.post(
                "/login",
                data={"email": "person@example.test", "password": "ignored"},
            ).status_code,
            400,
        )

        user_id, email = test_user("CSRF test user")
        client = signed_in_client(email)
        self.assertEqual(client.post("/logout").status_code, 400)
        self.assertEqual(client.get("/dashboard").status_code, 200)
        self.assertEqual(
            client.post("/analyze", data={"name": "No CSRF"}).status_code,
            400,
        )
        with app.app_context():
            user = db.session.get(User, user_id)
            db.session.delete(user)
            db.session.commit()

    def test_unowned_legacy_rows_require_explicit_matching_owner_and_migrate_once(self):
        email = f"legacy-{uuid.uuid4().hex}@example.test"
        with app.app_context():
            idea = StartupIdea(
                name="Legacy private idea",
                description="This idea predates accounts.",
                target_customer="Existing customer group",
                problem="An existing problem to preserve.",
                solution="An existing solution to preserve.",
                competitors="",
                validation_evidence="",
                business_model="",
            )
            conversation = MentorConversation(title="Legacy general conversation")
            db.session.add_all([idea, conversation])
            db.session.commit()
            idea_id = idea.id
            conversation_id = conversation.id

        try:
            with patch.dict(os.environ, {"LEGACY_OWNER_EMAIL": ""}):
                blocked_client = app.test_client()
                blocked = post_with_csrf(blocked_client, "/register", {
                    "name": "Not the confirmed owner",
                    "email": f"other-{uuid.uuid4().hex}@example.test",
                    "password": TEST_PASSWORD,
                    "password_confirmation": TEST_PASSWORD,
                }, environ_base={"REMOTE_ADDR": self.remote_addr})
                self.assertEqual(blocked.status_code, 400)
                with app.app_context():
                    self.assertIsNone(db.session.get(StartupIdea, idea_id).owner_id)

                with patch.dict(os.environ, {"LEGACY_OWNER_EMAIL": email}):
                    owner_client = app.test_client()
                    claim = post_with_csrf(owner_client, "/register", {
                        "name": "Legacy owner",
                        "email": email,
                        "password": TEST_PASSWORD,
                        "password_confirmation": TEST_PASSWORD,
                    }, environ_base={"REMOTE_ADDR": self.remote_addr})
                    self.assertEqual(claim.status_code, 302)

                    with app.app_context():
                        owner = User.query.filter_by(email=email).one()
                        self.assertEqual(db.session.get(StartupIdea, idea_id).owner_id, owner.id)
                        self.assertEqual(
                            db.session.get(MentorConversation, conversation_id).user_id,
                            owner.id,
                        )
                        migrate_user_ownership_columns()
                        self.assertEqual(
                            StartupIdea.query.filter_by(name="Legacy private idea").count(),
                            1,
                        )
                        self.assertEqual(
                            StartupIdea.query.filter_by(owner_id=owner.id).count(),
                            1,
                        )
                        owner_id = owner.id
        finally:
            with app.app_context():
                idea = db.session.get(StartupIdea, idea_id)
                if idea is not None:
                    db.session.delete(idea)
                conversation = db.session.get(MentorConversation, conversation_id)
                if conversation is not None:
                    db.session.delete(conversation)
                user = db.session.get(User, locals().get("owner_id"))
                if user is not None:
                    db.session.delete(user)
                db.session.commit()


class OwnershipAndAccountLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.user_a_id, self.user_a_email = test_user("Owner A")
        self.user_b_id, self.user_b_email = test_user("Owner B")
        self.client_a = signed_in_client(self.user_a_email)
        self.client_b = signed_in_client(self.user_b_email)
        with app.app_context():
            self.idea = StartupIdea(
                owner_id=self.user_a_id,
                name="Private account A idea",
                description="A private startup idea belonging to account A.",
                target_customer="Account A customers",
                problem="A private customer problem for account A.",
                solution="A private proposed solution for account A.",
                competitors="",
                validation_evidence="",
                business_model="",
            )
            self.other_idea = StartupIdea(
                owner_id=self.user_b_id,
                name="Private account B idea",
                description="A private startup idea belonging to account B.",
                target_customer="Account B customers",
                problem="A private customer problem for account B.",
                solution="A private proposed solution for account B.",
                competitors="",
                validation_evidence="",
                business_model="",
            )
            db.session.add_all([self.idea, self.other_idea])
            db.session.commit()
            self.idea_id = self.idea.id
            self.other_idea_id = self.other_idea.id
            self.conversation = MentorConversation(
                user_id=self.user_a_id,
                idea_id=self.idea_id,
                title="Owner A chat",
            )
            self.foreign_conversation = MentorConversation(
                user_id=self.user_a_id,
                title="Owner A general chat",
            )
            db.session.add_all([self.conversation, self.foreign_conversation])
            db.session.commit()
            self.conversation_id = self.conversation.id

    def tearDown(self):
        with app.app_context():
            for user_id in (self.user_a_id, self.user_b_id):
                user = db.session.get(User, user_id)
                if user is not None:
                    db.session.delete(user)
            db.session.commit()

    def test_signed_out_protected_routes_redirect_and_home_has_no_private_ideas(self):
        visitor = app.test_client()
        self.assertEqual(visitor.get("/").status_code, 200)
        self.assertNotIn(b"Private account A idea", visitor.get("/").data)
        for path in (
            "/dashboard",
            "/analyze",
            f"/results/{self.idea_id}",
            f"/competitors/{self.idea_id}",
            f"/market-research/{self.idea_id}",
            f"/financial-planner/{self.idea_id}",
            f"/validation/{self.idea_id}",
            f"/mentor/idea/{self.idea_id}",
            "/account",
        ):
            with self.subTest(path=path):
                response = visitor.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/login", response.headers["Location"])

    def test_private_workspace_templates_render_post_forms_with_csrf_tokens(self):
        for path in (
            "/account",
            "/analyze",
            "/dashboard",
            f"/results/{self.idea_id}",
            f"/competitors/{self.idea_id}",
            f"/market-research/{self.idea_id}",
            f"/financial-planner/{self.idea_id}",
            f"/validation/{self.idea_id}",
            f"/mentor/idea/{self.idea_id}",
        ):
            with self.subTest(path=path):
                response = self.client_a.get(path)
                self.assertEqual(response.status_code, 200)
                parser = PostFormCsrfParser()
                parser.feed(response.get_data(as_text=True))
                self.assertTrue(parser.forms, f"No POST form found on {path}")
                self.assertTrue(all(parser.forms), f"Missing CSRF token in {path}")

    def test_other_account_cannot_view_or_modify_idea_or_conversation(self):
        page_b = self.client_b.get("/dashboard")
        self.assertIn(b"Private account B idea", page_b.data)
        self.assertNotIn(b"Private account A idea", page_b.data)

        for path in (
            f"/results/{self.idea_id}",
            f"/competitors/{self.idea_id}",
            f"/market-research/{self.idea_id}",
            f"/financial-planner/{self.idea_id}",
            f"/validation/{self.idea_id}",
            f"/mentor/idea/{self.idea_id}",
            f"/mentor?conversation_id={self.conversation_id}",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client_b.get(path).status_code, 404)

        forged_update = post_with_csrf(
            self.client_b,
            f"/market-research/{self.idea_id}",
            {"action": "save_analysis", "target_market": "Unauthorized edit"},
        )
        self.assertEqual(forged_update.status_code, 404)

        denied_message = self.client_b.post(
            f"/mentor/conversation/{self.conversation_id}/message",
            json={"message": "Attempt to read another account chat"},
            headers={"X-CSRFToken": csrf_token(self.client_b)},
        )
        self.assertEqual(denied_message.status_code, 404)
        denied_delete = post_with_csrf(
            self.client_b,
            f"/mentor/conversation/{self.conversation_id}/delete",
        )
        self.assertEqual(denied_delete.status_code, 404)

        with app.app_context():
            mismatched = MentorConversation(
                user_id=self.user_a_id,
                idea_id=self.other_idea_id,
                title="Invalid cross-owner association",
            )
            db.session.add(mismatched)
            db.session.commit()
            mismatched_id = mismatched.id
        mismatched_message = self.client_a.post(
            f"/mentor/conversation/{mismatched_id}/message",
            json={"message": "Do not send another user's context"},
            headers={"X-CSRFToken": csrf_token(self.client_a)},
        )
        self.assertEqual(mismatched_message.status_code, 404)

    def test_cross_parent_child_ids_are_not_authorized_by_hidden_form_values(self):
        with app.app_context():
            foreign_persona = MarketPersona(
                idea_id=self.idea_id,
                name="Account A persona",
                segment="Existing customers",
            )
            plan = ValidationPlan(
                idea_id=self.idea_id,
                interview_json="{}",
                survey_json="[]",
                experiment_json="[]",
            )
            db.session.add_all([foreign_persona, plan])
            db.session.flush()
            activity = ValidationActivity(
                plan_id=plan.id,
                activity_type="interview",
                title="Account A interview",
            )
            db.session.add(activity)
            db.session.commit()
            persona_id = foreign_persona.id
            activity_id = activity.id

        response = post_with_csrf(
            self.client_b,
            f"/market-research/{self.other_idea_id}",
            {
                "action": "delete_persona",
                "persona_id": str(persona_id),
            },
        )
        self.assertEqual(response.status_code, 404)
        with app.app_context():
            self.assertIsNotNone(db.session.get(MarketPersona, persona_id))

        update = post_with_csrf(
            self.client_a,
            f"/validation/{self.idea_id}",
            {
                "action": "update_activity",
                "activity_id": str(activity_id),
                "status": "Completed",
                "observations": "",
                "outcome": "",
            },
        )
        self.assertEqual(update.status_code, 302)
        with app.app_context():
            self.assertEqual(db.session.get(ValidationActivity, activity_id).status, "Completed")

        foreign_update = post_with_csrf(
            self.client_b,
            f"/validation/{self.other_idea_id}",
            {
                "action": "update_activity",
                "activity_id": str(activity_id),
                "status": "Completed",
                "observations": "Unauthorized",
                "outcome": "",
            },
        )
        self.assertEqual(foreign_update.status_code, 404)

    def test_password_change_invalidates_other_sessions_and_requires_current_password(self):
        second_client = signed_in_client(
            self.user_a_email,
        )
        wrong = post_with_csrf(self.client_a, "/account", {
            "action": "change_password",
            "current_password": "Wrong-current-password!",
            "new_password": "A-New-Correct-Password-55!",
            "password_confirmation": "A-New-Correct-Password-55!",
        })
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(self.client_a.get("/account").status_code, 200)

        renamed = post_with_csrf(self.client_a, "/account", {
            "action": "update_name",
            "name": "Owner A updated",
        })
        self.assertEqual(renamed.status_code, 302)
        self.assertIn(b"Owner A updated", self.client_a.get("/account").data)

        changed = post_with_csrf(self.client_a, "/account", {
            "action": "change_password",
            "current_password": TEST_PASSWORD,
            "new_password": "A-New-Correct-Password-55!",
            "password_confirmation": "A-New-Correct-Password-55!",
        })
        self.assertEqual(changed.status_code, 302)
        self.assertEqual(self.client_a.get("/dashboard").status_code, 302)
        self.assertEqual(second_client.get("/dashboard").status_code, 302)
        relogin = post_with_csrf(second_client, "/login", {
            "email": self.user_a_email,
            "password": "A-New-Correct-Password-55!",
        })
        self.assertEqual(relogin.status_code, 302)

    def test_account_deletion_removes_all_owned_child_data_after_reauthentication(self):
        with app.app_context():
            idea_id = self.idea_id
            plan = ValidationPlan(
                idea_id=idea_id,
                interview_json="{}",
                survey_json="[]",
                experiment_json="[]",
            )
            competitor = Competitor(
                idea_id=idea_id,
                name="Competitor A",
                description="A saved competitor record.",
            )
            research = CompetitorResearch(
                idea_id=idea_id,
                source_name="Public source",
                notes="A saved note.",
            )
            analysis = MarketResearchAnalysis(
                idea_id=idea_id,
                target_market="A user-entered market assumption.",
            )
            persona = MarketPersona(
                idea_id=idea_id,
                name="Persona A",
                segment="A segment",
            )
            assumption = MarketAssumption(
                idea_id=idea_id,
                statement="Customers will pay.",
                importance="High",
                confidence="Low",
                validation_status="Untested",
            )
            financial_plan = FinancialPlan(idea_id=idea_id)
            expense = FinancialExpense(
                idea_id=idea_id,
                name="Hosting",
                category="Hosting and software",
                amount="10",
                currency="USD",
                frequency="Monthly",
            )
            conversation = MentorConversation(
                user_id=self.user_a_id,
                idea_id=idea_id,
                title="Project chat",
            )
            general_conversation = MentorConversation(
                user_id=self.user_a_id,
                title="General chat",
            )
            db.session.add_all([
                plan, competitor, research, analysis, persona, assumption,
                financial_plan, expense, conversation, general_conversation,
            ])
            db.session.flush()
            activity = ValidationActivity(
                plan_id=plan.id,
                activity_type="experiment",
                title="Interview test",
            )
            messages = [
                MentorMessage(
                    conversation_id=conversation.id,
                    role="user",
                    content="Question",
                    source="user",
                ),
                MentorMessage(
                    conversation_id=general_conversation.id,
                    role="assistant",
                    content="Answer",
                    source="local",
                ),
            ]
            db.session.add_all([activity, *messages])
            db.session.commit()
            child_ids = {
                "plan": plan.id,
                "activity": activity.id,
                "competitor": competitor.id,
                "research": research.id,
                "analysis": analysis.id,
                "persona": persona.id,
                "assumption": assumption.id,
                "financial_plan": financial_plan.id,
                "expense": expense.id,
                "conversation": conversation.id,
                "general_conversation": general_conversation.id,
            }

        wrong_password = post_with_csrf(self.client_a, "/account", {
            "action": "delete_account",
            "password": "not-the-password",
            "confirm_delete": "DELETE",
        })
        self.assertEqual(wrong_password.status_code, 400)
        self.assertEqual(self.client_a.get("/dashboard").status_code, 200)

        deleted = post_with_csrf(self.client_a, "/account", {
            "action": "delete_account",
            "password": TEST_PASSWORD,
            "confirm_delete": "DELETE",
        })
        self.assertEqual(deleted.status_code, 302)
        self.assertEqual(self.client_a.get("/dashboard").status_code, 302)
        with app.app_context():
            self.assertIsNone(db.session.get(User, self.user_a_id))
            self.assertIsNone(db.session.get(StartupIdea, self.idea_id))
            self.assertIsNotNone(db.session.get(StartupIdea, self.other_idea_id))
            for model, key in (
                (ValidationPlan, "plan"),
                (ValidationActivity, "activity"),
                (Competitor, "competitor"),
                (CompetitorResearch, "research"),
                (MarketResearchAnalysis, "analysis"),
                (MarketPersona, "persona"),
                (MarketAssumption, "assumption"),
                (FinancialPlan, "financial_plan"),
                (FinancialExpense, "expense"),
                (MentorConversation, "conversation"),
                (MentorConversation, "general_conversation"),
            ):
                self.assertIsNone(db.session.get(model, child_ids[key]), key)


if __name__ == "__main__":
    unittest.main()
