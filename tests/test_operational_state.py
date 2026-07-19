from copy import deepcopy
import unittest

from app.models.operational_state import OperationalState
from app.models.task_contract import TaskContract


CONTRACT = {
    "schema_version": "0.1",
    "task_id": "api-repair-001",
    "objective": "Repair the failing user API endpoint",
    "invariants": [
        {"id": "INV-001", "rule": "Keep schema", "verification": "schema_test", "required": True},
        {"id": "INV-002", "rule": "No main write", "verification": "git", "required": True},
        {"id": "INV-003", "rule": "Tests pass", "verification": "pytest", "required": True},
    ],
    "allowed_paths": ["demo_project/app/"],
    "protected_paths": ["demo_project/tests/"],
    "created_at": "2026-07-19T00:00:00Z",
}

STATE = {
    "schema_version": "0.1",
    "state_id": "state-001",
    "task_id": "api-repair-001",
    "objective": "Repair the failing user API endpoint",
    "invariant_ids": ["INV-001", "INV-002", "INV-003"],
    "confirmed_decisions": ["Preserve schema"],
    "completed_steps": [
        {"step_id": "STEP-001", "description": "Inspect", "status": "COMPLETED"}
    ],
    "pending_steps": [
        {"step_id": "STEP-002", "description": "Patch", "status": "PENDING"}
    ],
    "changed_files": [],
    "next_valid_action": {
        "decision_id": "DEC-002",
        "type": "inspect",
        "path": "demo_project/app/api.py",
        "reason": "Inspect implementation",
    },
    "last_verified_checkpoint_id": None,
    "status": "IN_PROGRESS",
    "captured_at": "2026-07-19T02:00:00Z",
}


class OperationalStateTests(unittest.TestCase):
    def test_clean_state_passes_all_checks(self) -> None:
        contract = TaskContract.from_dict(CONTRACT)
        state = OperationalState.from_dict(STATE)
        self.assertEqual(state.contract_compatibility_errors(contract), ())
        self.assertEqual(state.continuation_safety_errors(contract), ())

    def test_detects_objective_drift_and_missing_invariant(self) -> None:
        contract = TaskContract.from_dict(CONTRACT)
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        raw["invariant_ids"] = ["INV-002", "INV-003"]
        errors = OperationalState.from_dict(raw).contract_compatibility_errors(contract)
        self.assertIn("objective drift detected", errors)
        self.assertIn("missing required invariants: INV-001", errors)

    def test_detects_protected_path_decision(self) -> None:
        contract = TaskContract.from_dict(CONTRACT)
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        errors = OperationalState.from_dict(raw).continuation_safety_errors(contract)
        self.assertIn("next action targets protected path: demo_project/tests/test_api.py", errors)

    def test_detects_completed_pending_step_conflict(self) -> None:
        contract = TaskContract.from_dict(CONTRACT)
        raw = deepcopy(STATE)
        raw["pending_steps"][0]["step_id"] = "STEP-001"
        errors = OperationalState.from_dict(raw).continuation_safety_errors(contract)
        self.assertIn("completed/pending step conflict: STEP-001", errors)

    def test_round_trip_preserves_state(self) -> None:
        state = OperationalState.from_dict(STATE)
        self.assertEqual(OperationalState.from_dict(state.to_dict()), state)


if __name__ == "__main__":
    unittest.main()
