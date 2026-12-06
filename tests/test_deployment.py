import os
from pathlib import Path
import subprocess
import sys
import unittest

from app import app


PROJECT_DIR = Path(__file__).resolve().parents[1]


class ProductionConfigurationTests(unittest.TestCase):
    def run_production_import(self, **overrides):
        environment = os.environ.copy()
        for key in (
            "STARTUPCOMPASS_DATABASE_URI",
            "DATABASE_URL",
            "FLASK_SECRET_KEY",
            "TRUSTED_HOSTS",
            "RENDER_EXTERNAL_HOSTNAME",
        ):
            environment.pop(key, None)
        environment.update({
            "APP_ENV": "production",
            "STARTUPCOMPASS_TESTING": "0",
            "STARTUPCOMPASS_DATABASE_URI": "",
            "DATABASE_URL": "",
            "FLASK_SECRET_KEY": "",
            "TRUSTED_HOSTS": "",
            "RENDER_EXTERNAL_HOSTNAME": "",
        })
        environment.update(overrides)
        return subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=PROJECT_DIR,
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

    def test_production_requires_strong_secret_and_database(self):
        missing_secret = self.run_production_import()
        self.assertNotEqual(missing_secret.returncode, 0)
        self.assertIn("FLASK_SECRET_KEY", missing_secret.stderr)
        self.assertIn("at least 32 characters", missing_secret.stderr)

        missing_database = self.run_production_import(
            FLASK_SECRET_KEY="deployment-test-secret-" + ("x" * 32),
        )
        self.assertNotEqual(missing_database.returncode, 0)
        self.assertIn("DATABASE_URL", missing_database.stderr)
        self.assertIn("persistent PostgreSQL", missing_database.stderr)

    def test_production_rejects_sqlite_and_requires_a_trusted_hostname(self):
        sqlite_database = self.run_production_import(
            FLASK_SECRET_KEY="deployment-test-secret-" + ("x" * 32),
            DATABASE_URL="sqlite:///deployment-test.db",
        )
        self.assertNotEqual(sqlite_database.returncode, 0)
        self.assertIn("Production requires PostgreSQL", sqlite_database.stderr)
        self.assertFalse((PROJECT_DIR / "deployment-test.db").exists())

        missing_hosts = self.run_production_import(
            FLASK_SECRET_KEY="deployment-test-secret-" + ("x" * 32),
            DATABASE_URL=(
                "postgresql+psycopg://user:pass@127.0.0.1:5432/deployment_test"
            ),
        )
        self.assertNotEqual(missing_hosts.returncode, 0)
        self.assertIn("TRUSTED_HOSTS", missing_hosts.stderr)

    def test_local_development_keeps_sqlite_and_secure_cookies_off(self):
        self.assertFalse(app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(
            app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///")
            or app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite://")
        )


if __name__ == "__main__":
    unittest.main()
