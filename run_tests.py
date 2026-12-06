import os
from pathlib import Path
import sys
import tempfile
import unittest


def main():
    project_dir = Path(__file__).resolve().parent
    original_environment = {
        name: os.environ.get(name)
        for name in (
            "STARTUPCOMPASS_DATABASE_URI",
            "STARTUPCOMPASS_TESTING",
            "FLASK_SECRET_KEY",
            "APP_ENV",
        )
    }

    with tempfile.TemporaryDirectory(prefix="startupcompass-tests-") as temp_dir:
        database_path = Path(temp_dir) / "startupcompass-test.db"
        os.environ["STARTUPCOMPASS_DATABASE_URI"] = (
            "sqlite:///" + database_path.as_posix()
        )
        os.environ["STARTUPCOMPASS_TESTING"] = "1"
        os.environ["FLASK_SECRET_KEY"] = "startupcompass-isolated-test-key"
        os.environ["APP_ENV"] = "development"

        try:
            suite = unittest.defaultTestLoader.discover(
                start_dir=str(project_dir / "tests"),
                top_level_dir=str(project_dir / "tests"),
            )
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            return 0 if result.wasSuccessful() else 1
        finally:
            app_module = sys.modules.get("app")
            if app_module is not None:
                with app_module.app.app_context():
                    app_module.db.session.remove()
                    app_module.db.engine.dispose()
            for name, value in original_environment.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


if __name__ == "__main__":
    raise SystemExit(main())
