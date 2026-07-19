from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from app.release_audit import PROJECT_ROOT, main, run_audit


class ReleaseAuditTests(unittest.TestCase):
    def _copy_release_tree(self, target: Path) -> None:
        for relative in (
            "README.md",
            "LICENSE",
            "app",
            "demo_data",
            "docs",
        ):
            source = PROJECT_ROOT / relative
            destination = target / relative
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)

    def test_current_release_passes_automated_audit(self) -> None:
        checks = run_audit(PROJECT_ROOT)
        self.assertTrue(all(check.passed for check in checks), checks)

    def test_missing_required_file_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._copy_release_tree(root)
            (root / "LICENSE").unlink()
            checks = run_audit(root)
        failed = {check.name for check in checks if not check.passed}
        self.assertIn("required_files", failed)

    def test_readme_placeholder_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._copy_release_tree(root)
            with (root / "README.md").open("a", encoding="utf-8") as handle:
                handle.write("\nTODO\n")
            checks = run_audit(root)
        failed = {check.name for check in checks if not check.passed}
        self.assertIn("readme_placeholders", failed)

    def test_invalid_demo_json_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._copy_release_tree(root)
            (root / "demo_data/safe_action.json").write_text(
                json.dumps({}), encoding="utf-8"
            )
            checks = run_audit(root)
        failed = {check.name for check in checks if not check.passed}
        self.assertIn("demo_data", failed)

    def test_main_reports_manual_items_without_failing(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            code = main([str(PROJECT_ROOT)])

        self.assertEqual(code, 0)
        self.assertIn("Release readiness audit: PASS", output.getvalue())
        self.assertIn("Manual submission items remaining: 4", output.getvalue())

    def test_devpost_copy_names_category_and_tools(self) -> None:
        text = (PROJECT_ROOT / "docs/DEVPOST_SUBMISSION.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Developer Tools", text)
        self.assertIn("Codex with GPT-5.6", text)
        self.assertIn("## Testing instructions", text)


if __name__ == "__main__":
    unittest.main()
