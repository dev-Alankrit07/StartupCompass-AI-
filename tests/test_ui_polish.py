import unittest
from unittest.mock import patch

from app import User, app, db
from sqlalchemy.exc import SQLAlchemyError
from test_support import create_logged_in_user


class SharedInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def tearDown(self):
        if getattr(self, "user_id", None):
            with app.app_context():
                user = db.session.get(User, self.user_id)
                if user is not None:
                    db.session.delete(user)
                    db.session.commit()

    def test_signed_out_navigation_shows_only_public_actions(self):
        self.assertTrue(app.config["TESTING"])
        self.assertNotIn(
            "startupcompass.db",
            app.config["SQLALCHEMY_DATABASE_URI"].casefold(),
        )
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(
            response.headers["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )
        self.assertIn(b"Skip to content", response.data)
        self.assertIn(b"Create account", response.data)
        self.assertIn(b'aria-current="page">Home</a>', response.data)
        self.assertIn(b"aria-controls=\"primary-links\"", response.data)
        self.assertNotIn(b'href="/reports"', response.data)
        self.assertIn(b'src="/static/js/base.js"', response.data)
        self.assertIn(b'href="/static/favicon.svg"', response.data)

    def test_authenticated_navigation_marks_modules_active_and_assets_load(self):
        self.user_id, _email = create_logged_in_user(self.client)
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(
            dashboard.headers["Cache-Control"],
            "private, no-store",
        )
        self.assertIn(b'aria-current="page">Dashboard</a>', dashboard.data)
        self.assertIn(b'href="/reports"', dashboard.data)
        self.assertIn(b">Reports</a>", dashboard.data)

        market = self.client.get("/market-research")
        self.assertIn(b'aria-current="page">Market Research</a>', market.data)

        for asset in (
            "/static/js/base.js",
            "/static/css/base.css",
            "/static/favicon.svg",
        ):
            with self.subTest(asset=asset):
                response = self.client.get(asset)
                self.assertEqual(response.status_code, 200)
                response.close()

    def test_idea_form_progress_is_exposed_accessibly(self):
        self.user_id, _email = create_logged_in_user(self.client)
        response = self.client.get("/analyze")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'role="progressbar"', response.data)
        self.assertIn(b'aria-valuemin="0"', response.data)
        self.assertIn(b'aria-valuemax="5"', response.data)
        self.assertIn(b'aria-live="polite"', response.data)

    def test_health_check_is_public_minimal_and_database_backed(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_health_check_hides_database_errors(self):
        with patch.object(
            db.session,
            "execute",
            side_effect=SQLAlchemyError("private database diagnostic"),
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {"status": "unavailable"})
        self.assertNotIn(b"private database diagnostic", response.data)

    def test_not_found_page_is_safe_and_uses_shared_branding(self):
        response = self.client.get("/this-page-does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"We couldn't find that page.", response.data)
        self.assertNotIn(b"Traceback", response.data)


if __name__ == "__main__":
    unittest.main()
