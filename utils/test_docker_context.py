"""Run with `python3 utils/test_docker_context.py`; requires local Docker.

Builds only synthetic fixtures using FROM scratch, without pulling images or
copying the repository's actual environment files into Docker.
"""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class DockerContextTests(unittest.TestCase):
    def test_excludes_private_files_and_generated_assets_but_keeps_sources(self):
        root = Path(__file__).resolve().parents[1]
        secret_names = (
            ".env", ".env.local", ".env.production", ".env.backup",
            "tls.pem", "tls.key", "database.sqlite3",
        )
        directories = (Path("."), Path("nested"), Path("nested/deeper"))
        private_trees = ("runtime", "secrets", "pgdata", "certificates", "acme")
        excluded_trees = ("media", "static", "tmp/static", "docs", "frontend/tests", "ops")
        with tempfile.TemporaryDirectory(
            prefix="docker-context-", dir=os.environ.get("DOCKER_TEST_TMPDIR")
        ) as temporary:
            context = Path(temporary) / "context"
            output = Path(temporary) / "output"
            context.mkdir()
            shutil.copyfile(root / ".dockerignore", context / ".dockerignore")
            (context / "Dockerfile").write_text("FROM scratch\nCOPY . /app\n")
            for directory in directories:
                target = context / directory
                target.mkdir(parents=True, exist_ok=True)
                for name in secret_names:
                    (target / name).write_text("SYNTHETIC_SECRET=test-only\n")
                (target / ".env.example").write_text("SYNTHETIC_SECRET=\n")
            for directory in private_trees + excluded_trees:
                target = context / directory
                target.mkdir(parents=True, exist_ok=True)
                (target / "marker").touch()
                if directory in private_trees:
                    (target / ".env.example").touch()
            (context / "frontend/static").mkdir()
            (context / "frontend/static/source.js").touch()
            (context / "application.py").write_text("# Ordinary application source\n")

            subprocess.run(
                [
                    os.environ.get("DOCKER_BIN", "docker"),
                    "build", "--network=none", "--no-cache",
                    "--output", f"type=local,dest={output}", str(context),
                ],
                check=True,
            )

            for directory in directories:
                for name in secret_names:
                    with self.subTest(path=str(directory / name)):
                        self.assertFalse((output / "app" / directory / name).exists())
                with self.subTest(example=str(directory / ".env.example")):
                    self.assertEqual(
                        (output / "app" / directory / ".env.example").read_text(),
                        "SYNTHETIC_SECRET=\n",
                    )
            for directory in private_trees + excluded_trees:
                with self.subTest(path=directory):
                    self.assertFalse((output / "app" / directory).exists())
            self.assertTrue((output / "app/frontend/static/source.js").is_file())
            self.assertEqual(
                (output / "app/application.py").read_text(),
                "# Ordinary application source\n",
            )


if __name__ == "__main__":
    unittest.main()
