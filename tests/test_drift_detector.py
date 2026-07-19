from copy import deepcopy
import unittest

from app.core.drift_detector import DriftCategory, detect_drift
from app.models.operational_state import OperationalState
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class DriftDetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)

    def _report(self, raw_state: dict):
        return detect_drift(
            self.contract,
            OperationalState.from_dict(raw_state),
            generated_at="2026-07-19T03:00:00Z",
        )

    def test_clean_state_has_no_drift(self) -> None:
        report = self._report(deepcopy(STATE))
        self.assertFalse(report.drift_detected)
        self.assertEqual(report.findings, ())
        self.assertFalse(report.all_repairable)

    def test_detects_objective_drift_as_unrepairable(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        report = self._report(raw)
        self.assertEqual(report.findings[0].category, DriftCategory.OBJECTIVE_DRIFT)
        self.assertFalse(report.findings[0].repairable)
        self.assertFalse(report.all_repairable)

    def test_detects_missing_invariant(self) -> None:
        raw = deepcopy(STATE)
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        report = self._report(raw)
        self.assertEqual(report.findings[0].category, DriftCategory.MISSING_INVARIANT)
        self.assertTrue(report.all_repairable)

    def test_detects_protected_path_violation(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        report = self._report(raw)
        self.assertEqual(
            report.findings[0].category,
            DriftCategory.PROTECTED_PATH_VIOLATION,
        )
        self.assertTrue(report.all_repairable)

    def test_detects_state_step_conflict(self) -> None:
        raw = deepcopy(STATE)
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        report = self._report(raw)
        self.assertEqual(report.findings[0].category, DriftCategory.STATE_STEP_CONFLICT)
        self.assertTrue(report.all_repairable)

    def test_reports_multiple_findings_in_fixed_order(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        report = self._report(raw)
        self.assertEqual(
            [item.category for item in report.findings],
            [
                DriftCategory.OBJECTIVE_DRIFT,
                DriftCategory.MISSING_INVARIANT,
                DriftCategory.PROTECTED_PATH_VIOLATION,
                DriftCategory.STATE_STEP_CONFLICT,
            ],
        )


if __name__ == "__main__":
    unittest.main()
