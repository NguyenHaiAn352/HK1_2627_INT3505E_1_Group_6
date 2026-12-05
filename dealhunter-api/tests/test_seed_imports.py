"""Verify the seed entry point imports correctly when run as a script."""

import os
import subprocess
import sys
import unittest
from pathlib import Path


class SeedImportTests(unittest.TestCase):
    def test_seed_script_imports_with_src_on_pythonpath(self):
        project_root = Path(__file__).resolve().parents[1]
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(project_root / "src")
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import runpy; runpy.run_path('seed_data.py', run_name='seed_import_check')",
            ],
            cwd=project_root / "scripts",
            env=environment,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
