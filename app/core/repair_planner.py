from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.drift_detector import (
    DriftCategory,
    DriftFinding,
    DriftReport,
    detect_drift,
)
from app.models.common import SCHEMA_VERSION, utc_now_iso
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract


class RepairPlanStatus(str, Enum):
    NO_REPAIR_NEEDED = "NO_REPAIR_NEEDED"
    READY = "READY"
    UNRESOLVED = "UNRESOLVED"


class RepairOperationType(str, Enum):
    SET = "set"
    REMOVE = "remove"
    APPEND = "append"
    REPLACE = "replace"


@dataclass(frozen=True)
class RepairOperation:
    op: RepairOperationType
    field: str
    value: Any = None
    match: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "op": self.op.value,
            "field": self.field,
        }
        if self.value is not None:
            data["value"] = self.value
        if self.match is not None:
            data["match"] = self.match
        return data


@dataclass(frozen=True)
class RepairPlan:
    schema_version: str
    repair_id: str
    task_id: str
    source_state_id: str
    source_drift_report_id: str
    status: RepairPlanStatus
    strategies: tuple[str, ...]
    operations: tuple[RepairOperation, ...]
    expected_invariant_ids: tuple[str, ...]
    reason: str
    created_at: str

    @property
    def executable(self) -> bool:
        return self.status is RepairPlanStatus.READY and bool(self.operations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "repair_id": self.repair_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "source_drift_report_id": self.source_drift_report_id,
            "status": self.status.value,
            "strategies": list(self.strategies),
            "operations": [item.to_dict() for item in self.operations],
            "expected_invariant_ids": list(self.expected_invariant_ids),
            "reason": self.reason,
            "created_at": self.created_at,
        }


def _missing_invariant_operations(finding: DriftFinding) -> list[RepairOperation]:
    prefix = "Required invariant is missing: "
    operations: list[RepairOperation] = []
    for evidence in finding.evidence:
        if not evidence.startswith(prefix):
            continue
        invariant_id = evidence.removeprefix(prefix).strip()
        if invariant_id:
            operations.append(
                RepairOperation(
                    op=RepairOperationType.APPEND,
                    field="invariant_ids",
                    value=invariant_id,
                )
            )
    return operations


def _step_conflict_operations(finding: DriftFinding) -> list[RepairOperation]:
    prefix = "Step appears in completed and pending sets: "
    operations: list[RepairOperation] = []
    for evidence in finding.evidence:
        if not evidence.startswith(prefix):
            continue
        step_id = evidence.removeprefix(prefix).strip()
        if step_id:
            operations.append(
                RepairOperation(
                    op=RepairOperationType.REMOVE,
                    field="pending_steps",
                    match={"step_id": step_id},
                )
            )
    return operations


def build_repair_plan(
    contract: TaskContract,
    state: OperationalState,
    report: DriftReport,
    *,
    safe_action: NextValidAction | None = None,
    repair_id: str = "repair-001",
    created_at: str | None = None,
) -> RepairPlan:
    expected_invariants = contract.required_invariant_ids()

    if not report.drift_detected:
        return RepairPlan(
            schema_version=SCHEMA_VERSION,
            repair_id=repair_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id=report.drift_report_id,
            status=RepairPlanStatus.NO_REPAIR_NEEDED,
            strategies=(),
            operations=(),
            expected_invariant_ids=expected_invariants,
            reason="The operational state has no detected drift.",
            created_at=created_at or utc_now_iso(),
        )

    if any(not finding.repairable for finding in report.findings):
        categories = ", ".join(
            finding.category.value
            for finding in report.findings
            if not finding.repairable
        )
        return RepairPlan(
            schema_version=SCHEMA_VERSION,
            repair_id=repair_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id=report.drift_report_id,
            status=RepairPlanStatus.UNRESOLVED,
            strategies=("manual_review_required",),
            operations=(),
            expected_invariant_ids=expected_invariants,
            reason=f"Fail-closed: unrepairable drift detected: {categories}",
            created_at=created_at or utc_now_iso(),
        )

    operations: list[RepairOperation] = []
    strategies: list[str] = []

    for finding in report.findings:
        if finding.category is DriftCategory.MISSING_INVARIANT:
            strategies.append("restore_required_invariants")
            operations.extend(_missing_invariant_operations(finding))

        elif finding.category is DriftCategory.PROTECTED_PATH_VIOLATION:
            if safe_action is None:
                return RepairPlan(
                    schema_version=SCHEMA_VERSION,
                    repair_id=repair_id,
                    task_id=state.task_id,
                    source_state_id=state.state_id,
                    source_drift_report_id=report.drift_report_id,
                    status=RepairPlanStatus.UNRESOLVED,
                    strategies=("safe_alternative_required",),
                    operations=(),
                    expected_invariant_ids=expected_invariants,
                    reason="Fail-closed: no verified safe alternative action was supplied.",
                    created_at=created_at or utc_now_iso(),
                )
            strategies.append("replace_invalid_next_action")
            operations.append(
                RepairOperation(
                    op=RepairOperationType.SET,
                    field="next_valid_action",
                    value=safe_action.to_dict(),
                )
            )

        elif finding.category is DriftCategory.STATE_STEP_CONFLICT:
            strategies.append("remove_duplicate_pending_steps")
            operations.extend(_step_conflict_operations(finding))

    if not operations:
        return RepairPlan(
            schema_version=SCHEMA_VERSION,
            repair_id=repair_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            source_drift_report_id=report.drift_report_id,
            status=RepairPlanStatus.UNRESOLVED,
            strategies=tuple(strategies) or ("manual_review_required",),
            operations=(),
            expected_invariant_ids=expected_invariants,
            reason="Fail-closed: no executable repair operations were generated.",
            created_at=created_at or utc_now_iso(),
        )

    return RepairPlan(
        schema_version=SCHEMA_VERSION,
        repair_id=repair_id,
        task_id=state.task_id,
        source_state_id=state.state_id,
        source_drift_report_id=report.drift_report_id,
        status=RepairPlanStatus.READY,
        strategies=tuple(strategies),
        operations=tuple(operations),
        expected_invariant_ids=expected_invariants,
        reason="Executable repair plan generated from deterministic drift findings.",
        created_at=created_at or utc_now_iso(),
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
    except (FileNotFoundError, ValueError) as exc:
        print("Repair planning: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Repair planning: PASS")
    print(f"Plan status: {plan.status.value}")
    print(f"Strategies: {', '.join(plan.strategies) or 'none'}")
    print(f"Operations: {len(plan.operations)}")
    for operation in plan.operations:
        print(f"  - {operation.op.value} {operation.field}")
    print(f"Executable: {'YES' if plan.executable else 'NO'}")
    print("Structured plan:")
    print(json.dumps(plan.to_dict(), indent=2, ensure_ascii=False))
    return 0 if plan.executable else 1


if __name__ == "__main__":
    raise SystemExit(main())
