from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.drift_detector import detect_drift
from app.core.repair_planner import (
    RepairOperation,
    RepairOperationType,
    RepairPlan,
    RepairPlanStatus,
    build_repair_plan,
)
from app.models.common import utc_now_iso
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract


class RepairExecutionStatus(str, Enum):
    APPLIED = "APPLIED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class RepairExecutionResult:
    repair_id: str
    source_state_id: str
    candidate_state_id: str | None
    status: RepairExecutionStatus
    applied_operations: int
    original_unchanged: bool
    candidate_state: OperationalState | None
    error: str | None
    executed_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "repair_id": self.repair_id,
            "source_state_id": self.source_state_id,
            "candidate_state_id": self.candidate_state_id,
            "status": self.status.value,
            "applied_operations": self.applied_operations,
            "original_unchanged": self.original_unchanged,
            "candidate_state": (
                self.candidate_state.to_dict()
                if self.candidate_state is not None
                else None
            ),
            "error": self.error,
            "executed_at": self.executed_at,
        }


MUTABLE_FIELDS = {
    "invariant_ids",
    "confirmed_decisions",
    "completed_steps",
    "pending_steps",
    "changed_files",
    "next_valid_action",
    "last_verified_checkpoint_id",
    "status",
}


def _matches(item: Any, match: dict[str, Any]) -> bool:
    if not isinstance(item, dict):
        return False
    return all(item.get(key) == value for key, value in match.items())


def _apply_operation(candidate: dict[str, Any], operation: RepairOperation) -> None:
    field = operation.field
    if field not in MUTABLE_FIELDS:
        raise ValueError(f"repair operation targets non-mutable field: {field}")
    if field not in candidate:
        raise ValueError(f"repair operation targets unknown field: {field}")

    if operation.op is RepairOperationType.SET:
        if operation.value is None:
            raise ValueError(f"set operation requires a value: {field}")
        candidate[field] = deepcopy(operation.value)
        return

    target = candidate[field]
    if not isinstance(target, list):
        raise ValueError(f"{operation.op.value} operation requires a list field: {field}")

    if operation.op is RepairOperationType.APPEND:
        if operation.value is None:
            raise ValueError(f"append operation requires a value: {field}")
        if operation.value in target:
            raise ValueError(f"append operation would create a duplicate in {field}")
        target.append(deepcopy(operation.value))
        return

    if operation.op is RepairOperationType.REMOVE:
        if operation.match is None:
            raise ValueError(f"remove operation requires a match object: {field}")
        indexes = [index for index, item in enumerate(target) if _matches(item, operation.match)]
        if len(indexes) != 1:
            raise ValueError(
                f"remove operation expected exactly one match in {field}; found {len(indexes)}"
            )
        del target[indexes[0]]
        return

    if operation.op is RepairOperationType.REPLACE:
        if operation.match is None or operation.value is None:
            raise ValueError(f"replace operation requires match and value: {field}")
        indexes = [index for index, item in enumerate(target) if _matches(item, operation.match)]
        if len(indexes) != 1:
            raise ValueError(
                f"replace operation expected exactly one match in {field}; found {len(indexes)}"
            )
        target[indexes[0]] = deepcopy(operation.value)
        return

    raise ValueError(f"unsupported repair operation: {operation.op}")


def execute_repair_plan(
    state: OperationalState,
    plan: RepairPlan,
    *,
    candidate_state_id: str = "state-candidate-001",
    executed_at: str | None = None,
) -> RepairExecutionResult:
    timestamp = executed_at or utc_now_iso()
    original_snapshot = deepcopy(state.to_dict())

    def rejected(error: str, applied: int = 0) -> RepairExecutionResult:
        return RepairExecutionResult(
            repair_id=plan.repair_id,
            source_state_id=state.state_id,
            candidate_state_id=None,
            status=RepairExecutionStatus.REJECTED,
            applied_operations=applied,
            original_unchanged=state.to_dict() == original_snapshot,
            candidate_state=None,
            error=error,
            executed_at=timestamp,
        )

    if plan.status is not RepairPlanStatus.READY or not plan.operations:
        return rejected(f"repair plan is not executable: {plan.status.value}")
    if plan.task_id != state.task_id:
        return rejected(f"task_id mismatch: {plan.task_id} != {state.task_id}")
    if plan.source_state_id != state.state_id:
        return rejected(
            f"source_state_id mismatch: {plan.source_state_id} != {state.state_id}"
        )

    candidate = deepcopy(original_snapshot)
    applied = 0
    try:
        for operation in plan.operations:
            _apply_operation(candidate, operation)
            applied += 1
        candidate["state_id"] = candidate_state_id
        candidate["status"] = "CANDIDATE"
        candidate["captured_at"] = timestamp
        candidate_state = OperationalState.from_dict(candidate)
    except ValueError as exc:
        return rejected(str(exc), applied)

    return RepairExecutionResult(
        repair_id=plan.repair_id,
        source_state_id=state.state_id,
        candidate_state_id=candidate_state.state_id,
        status=RepairExecutionStatus.APPLIED,
        applied_operations=applied,
        original_unchanged=state.to_dict() == original_snapshot,
        candidate_state=candidate_state,
        error=None,
        executed_at=timestamp,
    )


def main() -> int:
    try:
        contract = TaskContract.load_json("demo_data/task_contract.json")
        state = OperationalState.load_json("demo_data/corrupted_operational_state.json")
        report = detect_drift(contract, state)
        safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file before applying a repair",
        )
        plan = build_repair_plan(
            contract,
            state,
            report,
            safe_action=safe_action,
        )
        result = execute_repair_plan(state, plan)
    except (FileNotFoundError, ValueError) as exc:
        print("Repair execution: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Repair execution: PASS")
    print(f"Execution status: {result.status.value}")
    print(f"Original state unchanged: {'YES' if result.original_unchanged else 'NO'}")
    print(f"Applied operations: {result.applied_operations}")
    print(
        "Original action: "
        f"{state.next_valid_action.type} {state.next_valid_action.path}"
    )
    if result.candidate_state is not None:
        candidate_action = result.candidate_state.next_valid_action
        print(f"Candidate action: {candidate_action.type} {candidate_action.path}")
    print("Structured execution result:")
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0 if result.status is RepairExecutionStatus.APPLIED else 1


if __name__ == "__main__":
    raise SystemExit(main())
