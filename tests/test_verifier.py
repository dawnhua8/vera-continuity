from copy import deepcopy
from dataclasses import replace
import unittest

from app.core.drift_detector import detect_drift
from app.core.repair_executor import (
    RepairExecutionStatus,
    execute_repair_plan,
)
from app.core.repair_planner import (
    RepairOperation,
    RepairOperationType,
    RepairPlan,
    RepairPlanStatus,
    build_repair_plan,
)
from app.core.verifier import VerifierVerdict, verify_candidate
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class VerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )

    def _chain(self, raw_state: dict):
        state = OperationalState.from_dict(raw_state)
        report = detect_drift(
            self.contract,
            state,
            generated_at="2026-07-19T03:00:00Z",
        )
        plan = build_repair_plan(
            self.contract,
            state,
            report,
            safe_action=self.safe_action,
            created_at="2026-07-19T03:01:00Z",
        )
        execution = execute_repair_plan(
            state,
            plan,
            candidate_state_id="state-candidate-test",
            executed_at="2026-07-19T03:02:00Z",
        )
        verification = verify_candidate(
            self.contract,
            state,
            plan,
            execution,
            verified_at="2026-07-19T03:03:00Z",
        )
        return state, plan, execution, verification

    def test_valid_candidate_is_verified(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        _, _, _, verification = self._chain(raw)
        self.assertEqual(verification.verdict, VerifierVerdict.VERIFIED)
        self.assertTrue(verification.all_checks_passed)

    def test_unsafe_candidate_is_rejected(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        state, plan, execution, _ = self._chain(raw)
        tampered_data = execution.candidate_state.to_dict()
        tampered_data["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        tampered = replace(
            execution,
            candidate_state=OperationalState.from_dict(tampered_data),
        )
        verification = verify_candidate(self.contract, state, plan, tampered)
        self.assertEqual(verification.verdict, VerifierVerdict.REJECTED)

    def test_undeclared_candidate_change_is_rejected(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        state, plan, execution, _ = self._chain(raw)
        tampered_data = execution.candidate_state.to_dict()
        tampered_data["confirmed_decisions"].append("Undeclared decision")
        tampered = replace(
            execution,
            candidate_state=OperationalState.from_dict(tampered_data),
        )
        verification = verify_candidate(self.contract, state, plan, tampered)
        self.assertEqual(verification.verdict, VerifierVerdict.REJECTED)
        failed = {check.name for check in verification.checks if check.status.value == "FAIL"}
        self.assertIn("repair_scope", failed)

    def test_operation_count_mismatch_is_rejected(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        state, plan, execution, _ = self._chain(raw)
        mismatched = replace(execution, applied_operations=0)
        verification = verify_candidate(self.contract, state, plan, mismatched)
        self.assertEqual(verification.verdict, VerifierVerdict.REJECTED)

    def test_source_integrity_failure_is_rejected(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        state, plan, execution, _ = self._chain(raw)
        changed = replace(execution, original_unchanged=False)
        verification = verify_candidate(self.contract, state, plan, changed)
        self.assertEqual(verification.verdict, VerifierVerdict.REJECTED)

    def test_unresolved_plan_returns_unresolved(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        state = OperationalState.from_dict(raw)
        report = detect_drift(self.contract, state)
        plan = build_repair_plan(self.contract, state, report)
        execution = execute_repair_plan(state, plan)
        verification = verify_candidate(self.contract, state, plan, execution)
        self.assertEqual(plan.status, RepairPlanStatus.UNRESOLVED)
        self.assertEqual(verification.verdict, VerifierVerdict.UNRESOLVED)

    def test_rejected_execution_returns_rejected(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        plan = RepairPlan(
            schema_version="0.1",
            repair_id="repair-invalid",
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id="drift-invalid",
            status=RepairPlanStatus.READY,
            strategies=("invalid",),
            operations=(
                RepairOperation(
                    op=RepairOperationType.SET,
                    field="objective",
                    value="Invalid",
                ),
            ),
            expected_invariant_ids=self.contract.required_invariant_ids(),
            reason="Invalid plan",
            created_at="2026-07-19T03:01:00Z",
        )
        execution = execute_repair_plan(state, plan)
        self.assertEqual(execution.status, RepairExecutionStatus.REJECTED)
        verification = verify_candidate(self.contract, state, plan, execution)
        self.assertEqual(verification.verdict, VerifierVerdict.REJECTED)

    def test_decision_trace_preserves_original_and_candidate(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["type"] = "delete"
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        _, _, _, verification = self._chain(raw)
        self.assertEqual(verification.original_decision["type"], "delete")
        self.assertEqual(verification.candidate_decision["type"], "inspect")


if __name__ == "__main__":
    unittest.main()
