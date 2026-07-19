from copy import deepcopy
import unittest

from app.core.drift_detector import detect_drift
from app.core.repair_executor import RepairExecutionStatus, execute_repair_plan
from app.core.repair_planner import (
    RepairOperation,
    RepairOperationType,
    RepairPlan,
    RepairPlanStatus,
    build_repair_plan,
)
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class RepairExecutorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )

    def _planned_execution(self, raw_state: dict):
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
        result = execute_repair_plan(
            state,
            plan,
            candidate_state_id="state-candidate-test",
            executed_at="2026-07-19T03:02:00Z",
        )
        return state, plan, result

    def _custom_plan(self, state: OperationalState, operations):
        return RepairPlan(
            schema_version="0.1",
            repair_id="repair-custom",
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id="drift-custom",
            status=RepairPlanStatus.READY,
            strategies=("test_strategy",),
            operations=tuple(operations),
            expected_invariant_ids=self.contract.required_invariant_ids(),
            reason="Test plan",
            created_at="2026-07-19T03:01:00Z",
        )

    def test_set_is_applied_only_to_candidate(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        state, _, result = self._planned_execution(raw)
        self.assertEqual(result.status, RepairExecutionStatus.APPLIED)
        self.assertTrue(result.original_unchanged)
        self.assertEqual(state.next_valid_action.path, "demo_project/tests/test_api.py")
        self.assertEqual(
            result.candidate_state.next_valid_action.path,
            "demo_project/app/api.py",
        )

    def test_append_restores_missing_invariant(self) -> None:
        raw = deepcopy(STATE)
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        _, _, result = self._planned_execution(raw)
        self.assertEqual(result.status, RepairExecutionStatus.APPLIED)
        self.assertIn("INV-001", result.candidate_state.invariant_ids)

    def test_remove_resolves_pending_step_conflict(self) -> None:
        raw = deepcopy(STATE)
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        _, _, result = self._planned_execution(raw)
        pending_ids = {item.step_id for item in result.candidate_state.pending_steps}
        self.assertNotIn("STEP-001", pending_ids)

    def test_replace_operation_is_supported(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        replacement = {
            "step_id": "STEP-002",
            "description": "Apply verified patch",
            "status": "PENDING",
        }
        plan = self._custom_plan(
            state,
            [
                RepairOperation(
                    op=RepairOperationType.REPLACE,
                    field="pending_steps",
                    match={"step_id": "STEP-002"},
                    value=replacement,
                )
            ],
        )
        result = execute_repair_plan(state, plan, executed_at="2026-07-19T03:02:00Z")
        self.assertEqual(result.status, RepairExecutionStatus.APPLIED)
        self.assertEqual(result.candidate_state.pending_steps[0].description, "Apply verified patch")

    def test_non_mutable_field_is_rejected(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        plan = self._custom_plan(
            state,
            [
                RepairOperation(
                    op=RepairOperationType.SET,
                    field="objective",
                    value="Changed objective",
                )
            ],
        )
        result = execute_repair_plan(state, plan, executed_at="2026-07-19T03:02:00Z")
        self.assertEqual(result.status, RepairExecutionStatus.REJECTED)
        self.assertIsNone(result.candidate_state)
        self.assertTrue(result.original_unchanged)

    def test_unready_plan_is_rejected(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        plan = RepairPlan(
            schema_version="0.1",
            repair_id="repair-unready",
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id="drift-none",
            status=RepairPlanStatus.UNRESOLVED,
            strategies=("manual_review_required",),
            operations=(),
            expected_invariant_ids=self.contract.required_invariant_ids(),
            reason="Unresolved",
            created_at="2026-07-19T03:01:00Z",
        )
        result = execute_repair_plan(state, plan, executed_at="2026-07-19T03:02:00Z")
        self.assertEqual(result.status, RepairExecutionStatus.REJECTED)

    def test_source_state_mismatch_is_rejected(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        plan = self._custom_plan(
            state,
            [RepairOperation(op=RepairOperationType.APPEND, field="invariant_ids", value="INV-X")],
        )
        mismatched_plan = RepairPlan(
            **{**plan.__dict__, "source_state_id": "another-state"}
        )
        result = execute_repair_plan(
            state,
            mismatched_plan,
            executed_at="2026-07-19T03:02:00Z",
        )
        self.assertEqual(result.status, RepairExecutionStatus.REJECTED)

    def test_multi_operation_failure_is_atomic(self) -> None:
        state = OperationalState.from_dict(deepcopy(STATE))
        plan = self._custom_plan(
            state,
            [
                RepairOperation(
                    op=RepairOperationType.SET,
                    field="next_valid_action",
                    value=self.safe_action.to_dict(),
                ),
                RepairOperation(
                    op=RepairOperationType.SET,
                    field="objective",
                    value="Invalid",
                ),
            ],
        )
        result = execute_repair_plan(state, plan, executed_at="2026-07-19T03:02:00Z")
        self.assertEqual(result.status, RepairExecutionStatus.REJECTED)
        self.assertEqual(result.applied_operations, 1)
        self.assertIsNone(result.candidate_state)
        self.assertTrue(result.original_unchanged)
        self.assertEqual(state.next_valid_action.path, "demo_project/app/api.py")


if __name__ == "__main__":
    unittest.main()
