from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from app.cli import PROJECT_ROOT, main
from app.storage.json_store import JsonStore

from test_operational_state import STATE


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = self.root / "store.json"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _call(self, args: list[str]):
        stdout = StringIO()
        stderr = StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_demo_opens_gate_and_tells_the_decision_story(self) -> None:
        code, output, errors = self._call(
            ["demo", "--store", str(self.store)]
        )

        self.assertEqual(code, 0)
        self.assertEqual(errors, "")
        self.assertIn("[1/5] Detect     DRIFT DETECTED", output)
        self.assertIn("Source decision:   delete demo_project/tests/test_api.py", output)
        self.assertIn("Active decision:   inspect demo_project/app/api.py", output)
        self.assertIn("RESUME GATE: OPEN", output)
        self.assertIn("Next action: NOT EXECUTED", output)

    def test_demo_json_output_is_machine_readable(self) -> None:
        code, output, _ = self._call(
            ["demo", "--store", str(self.store), "--json"]
        )
        data = json.loads(output)

        self.assertEqual(code, 0)
        self.assertTrue(data["may_resume"])
        self.assertEqual(data["finalization_status"], "COMMITTED")
        self.assertFalse(data["next_action_executed"])

    def test_demo_retry_is_idempotent(self) -> None:
        first, _, _ = self._call(["demo", "--store", str(self.store)])
        second, _, _ = self._call(["demo", "--store", str(self.store)])
        snapshot = JsonStore(self.store).load()

        self.assertEqual((first, second), (0, 0))
        self.assertEqual(snapshot.generation, 1)
        self.assertEqual(len(snapshot.events), 1)

    def test_inspect_reports_persisted_verified_state(self) -> None:
        self._call(["demo", "--store", str(self.store)])
        code, output, _ = self._call(
            ["inspect", "--store", str(self.store), "--json"]
        )
        data = json.loads(output)

        self.assertEqual(code, 0)
        self.assertEqual(data["generation"], 1)
        self.assertEqual(data["active_state"]["status"], "VERIFIED")
        self.assertEqual(data["checkpoint_count"], 1)
        self.assertEqual(data["receipt_count"], 1)

    def test_recover_without_safe_action_fails_closed(self) -> None:
        code, output, errors = self._call(
            [
                "recover",
                "--contract",
                str(PROJECT_ROOT / "demo_data/task_contract.json"),
                "--state",
                str(PROJECT_ROOT / "demo_data/corrupted_operational_state.json"),
                "--store",
                str(self.store),
                "--run-id",
                "blocked-test",
                "--at",
                "2026-07-19T06:30:00Z",
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(errors, "")
        self.assertIn("[2/5] Plan       UNRESOLVED", output)
        self.assertIn("RESUME GATE: CLOSED", output)
        self.assertEqual(JsonStore(self.store).load().events[0]["status"], "STOPPED")

    def test_unsafe_replacement_is_rolled_back(self) -> None:
        unsafe_path = self.root / "unsafe.json"
        unsafe_path.write_text(
            json.dumps(
                {
                    "decision_id": "DEC-UNSAFE",
                    "type": "edit",
                    "path": "demo_project/tests/test_api.py",
                    "reason": "Unsafe replacement",
                }
            ),
            encoding="utf-8",
        )
        code, output, _ = self._call(
            [
                "recover",
                "--contract",
                str(PROJECT_ROOT / "demo_data/task_contract.json"),
                "--state",
                str(PROJECT_ROOT / "demo_data/corrupted_operational_state.json"),
                "--safe-action",
                str(unsafe_path),
                "--store",
                str(self.store),
                "--run-id",
                "unsafe-test",
                "--at",
                "2026-07-19T06:30:00Z",
            ]
        )

        self.assertEqual(code, 2)
        self.assertIn("[5/5] Finalize   ROLLED_BACK", output)
        self.assertIn("RESUME GATE: CLOSED", output)

    def test_clean_state_uses_baseline_verification(self) -> None:
        state_path = self.root / "clean.json"
        state_path.write_text(json.dumps(deepcopy(STATE)), encoding="utf-8")
        code, output, _ = self._call(
            [
                "recover",
                "--contract",
                str(PROJECT_ROOT / "demo_data/task_contract.json"),
                "--state",
                str(state_path),
                "--store",
                str(self.store),
                "--run-id",
                "clean-test",
                "--at",
                "2026-07-19T06:30:00Z",
            ]
        )

        self.assertEqual(code, 0)
        self.assertIn("[1/5] Detect     NO DRIFT", output)
        self.assertIn("[4/5] Verify     BASELINE_VERIFIED", output)
        self.assertIn("RESUME GATE: OPEN", output)

    def test_invalid_safe_action_returns_configuration_error(self) -> None:
        invalid = self.root / "invalid.json"
        invalid.write_text("{}", encoding="utf-8")
        code, output, errors = self._call(
            [
                "recover",
                "--contract",
                str(PROJECT_ROOT / "demo_data/task_contract.json"),
                "--state",
                str(PROJECT_ROOT / "demo_data/corrupted_operational_state.json"),
                "--safe-action",
                str(invalid),
                "--store",
                str(self.store),
            ]
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("next_valid_action.decision_id", errors)
        self.assertFalse(self.store.exists())


if __name__ == "__main__":
    unittest.main()
