from copy import deepcopy
import unittest

from app.core.recovery_engine import RecoveryOutcome, run_recovery
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class RecoveryEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )
        self.timestamp = "2026-07-19T04:00:00Z"

    def _run(self, raw_state: dict, safe_action=None):
        return run_recovery(
            self.contract,
            OperationalState.from_dict(raw_state),
            safe_action=safe_action,
            run_id="recovery-test",
            candidate_state_id="state-candidate-test",
            completed_at=self.timestamp,
        )

    def test_repairable_drift_is_verified_before_resume(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["type"] = "delete"
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        result = self._run(raw, self.safe_action)

        self.assertEqual(result.outcome, RecoveryOutcome.VERIFIED)
        self.assertTrue(result.may_resume)
        self.assertIsNotNone(result.execution)
        self.assertIsNotNone(result.verification)
        self.assertEqual(result.verification.verdict.value, "VERIFIED")
        self.assertEqual(
            result.continuation_state.next_valid_action.path,
            "demo_project/app/api.py",
        )

    def test_repair_does_not_mutate_source_state(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        source = OperationalState.from_dict(raw)
        original = source.to_dict()
        result = run_recovery(
            self.contract,
            source,
            safe_action=self.safe_action,
            completed_at=self.timestamp,
        )

        self.assertEqual(source.to_dict(), original)
        self.assertTrue(result.execution.original_unchanged)

    def test_clean_state_passes_without_candidate_repair(self) -> None:
        result = self._run(deepcopy(STATE))

        self.assertEqual(result.outcome, RecoveryOutcome.VERIFIED)
        self.assertTrue(result.may_resume)
        self.assertIsNone(result.execution)
        self.assertIsNone(result.verification)
        self.assertEqual(result.continuation_state.state_id, STATE["state_id"])

    def test_missing_safe_action_is_unresolved(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        result = self._run(raw)

        self.assertEqual(result.outcome, RecoveryOutcome.UNRESOLVED)
        self.assertFalse(result.may_resume)
        self.assertIsNone(result.execution)
        self.assertIsNone(result.continuation_state)

    def test_objective_drift_is_unresolved(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        result = self._run(raw, self.safe_action)

        self.assertEqual(result.outcome, RecoveryOutcome.UNRESOLVED)
        self.assertFalse(result.may_resume)

    def test_unsafe_replacement_is_rejected_by_verifier(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        unsafe_action = NextValidAction(
            decision_id="DEC-UNSAFE-001",
            type="edit",
            path="demo_project/tests/test_api.py",
            reason="Unsafe replacement",
        )
        result = self._run(raw, unsafe_action)

        self.assertEqual(result.outcome, RecoveryOutcome.REJECTED)
        self.assertFalse(result.may_resume)
        self.assertEqual(result.verification.verdict.value, "REJECTED")
        self.assertIsNone(result.continuation_state)

    def test_baseline_safety_error_fails_closed(self) -> None:
        raw = deepcopy(STATE)
        raw["completed_steps"][0]["status"] = "PENDING"
        result = self._run(raw)

        self.assertFalse(result.drift_report.drift_detected)
        self.assertEqual(result.outcome, RecoveryOutcome.REJECTED)
        self.assertFalse(result.may_resume)
        self.assertIn("completed step STEP-001", result.reason)

    def test_phase_trace_and_ids_are_deterministic(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        first = self._run(raw, self.safe_action).to_dict()
        second = self._run(raw, self.safe_action).to_dict()

        self.assertEqual(first, second)
        self.assertEqual(
            first["phases"],
            [
                "drift_detection",
                "repair_planning",
                "candidate_execution",
                "candidate_verification",
                "resume_gate",
            ],
        )
        self.assertEqual(first["drift_report"]["drift_report_id"], "recovery-test-drift")
        self.assertEqual(first["repair_plan"]["repair_id"], "recovery-test-repair")


if __name__ == "__main__":
    unittest.main()
