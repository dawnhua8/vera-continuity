from copy import deepcopy
import unittest

from app.core.drift_detector import detect_drift
from app.core.repair_planner import (
    RepairOperationType,
    RepairPlanStatus,
    build_repair_plan,
)
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class RepairPlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )

    def _plan(self, raw_state: dict, *, safe_action=True):
        state = OperationalState.from_dict(raw_state)
        report = detect_drift(
            self.contract,
            state,
            generated_at="2026-07-19T03:00:00Z",
        )
        return build_repair_plan(
            self.contract,
            state,
            report,
            safe_action=self.safe_action if safe_action else None,
            created_at="2026-07-19T03:01:00Z",
        )

    def test_clean_state_needs_no_repair(self) -> None:
        plan = self._plan(deepcopy(STATE))
        self.assertEqual(plan.status, RepairPlanStatus.NO_REPAIR_NEEDED)
        self.assertFalse(plan.executable)

    def test_plans_protected_path_replacement(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        plan = self._plan(raw)
        self.assertEqual(plan.status, RepairPlanStatus.READY)
        self.assertEqual(plan.operations[0].op, RepairOperationType.SET)
        self.assertEqual(plan.operations[0].field, "next_valid_action")
        self.assertEqual(plan.operations[0].value, self.safe_action.to_dict())

    def test_missing_safe_action_fails_closed(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        plan = self._plan(raw, safe_action=False)
        self.assertEqual(plan.status, RepairPlanStatus.UNRESOLVED)
        self.assertEqual(plan.operations, ())

    def test_plans_missing_invariant_append(self) -> None:
        raw = deepcopy(STATE)
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        plan = self._plan(raw)
        self.assertEqual(plan.operations[0].op, RepairOperationType.APPEND)
        self.assertEqual(plan.operations[0].field, "invariant_ids")
        self.assertEqual(plan.operations[0].value, "INV-001")

    def test_plans_step_conflict_removal(self) -> None:
        raw = deepcopy(STATE)
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        plan = self._plan(raw)
        self.assertEqual(plan.operations[0].op, RepairOperationType.REMOVE)
        self.assertEqual(plan.operations[0].field, "pending_steps")
        self.assertEqual(plan.operations[0].match, {"step_id": "STEP-001"})

    def test_objective_drift_is_unresolved(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        plan = self._plan(raw)
        self.assertEqual(plan.status, RepairPlanStatus.UNRESOLVED)
        self.assertEqual(plan.operations, ())
        self.assertFalse(plan.executable)

    def test_multiple_repairable_findings_have_deterministic_operations(self) -> None:
        raw = deepcopy(STATE)
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        plan = self._plan(raw)
        self.assertEqual(
            [item.op for item in plan.operations],
            [
                RepairOperationType.APPEND,
                RepairOperationType.SET,
                RepairOperationType.REMOVE,
            ],
        )


if __name__ == "__main__":
    unittest.main()
