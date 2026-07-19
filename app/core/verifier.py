from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.drift_detector import detect_drift
from app.core.repair_executor import (
    RepairExecutionResult,
    RepairExecutionStatus,
    execute_repair_plan,
)
from app.core.repair_planner import (
    RepairPlan,
    RepairPlanStatus,
    build_repair_plan,
)
from app.models.common import SCHEMA_VERSION, VerificationStatus, utc_now_iso
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract


class VerifierVerdict(str, Enum):
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class VerificationCheck:
    name: str
    status: VerificationStatus
    evidence: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class VerificationResult:
    schema_version: str
    verification_id: str
    task_id: str
    source_state_id: str
    candidate_state_id: str | None
    repair_id: str
    verdict: VerifierVerdict
    checks: tuple[VerificationCheck, ...]
    original_decision: dict[str, str]
    candidate_decision: dict[str, str] | None
    verified_at: str

    @property
    def all_checks_passed(self) -> bool:
        return bool(self.checks) and all(
            check.status is VerificationStatus.PASS
            for check in self.checks
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "verification_id": self.verification_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "candidate_state_id": self.candidate_state_id,
            "repair_id": self.repair_id,
            "verdict": self.verdict.value,
            "checks": [check.to_dict() for check in self.checks],
            "all_checks_passed": self.all_checks_passed,
            "decision_trace": {
                "original": self.original_decision,
                "candidate": self.candidate_decision,
            },
            "verified_at": self.verified_at,
        }


def _check(name: str, errors: list[str] | tuple[str, ...]) -> VerificationCheck:
    if errors:
        return VerificationCheck(
            name=name,
            status=VerificationStatus.FAIL,
            evidence=tuple(errors),
        )
    return VerificationCheck(
        name=name,
        status=VerificationStatus.PASS,
        evidence=("check passed",),
    )


def _changed_fields(
    original: OperationalState,
    candidate: OperationalState,
) -> set[str]:
    original_data = original.to_dict()
    candidate_data = candidate.to_dict()
    return {
        field
        for field in original_data
        if original_data.get(field) != candidate_data.get(field)
    }


def verify_candidate(
    contract: TaskContract,
    original: OperationalState,
    plan: RepairPlan,
    execution: RepairExecutionResult,
    *,
    verification_id: str = "verification-001",
    verified_at: str | None = None,
) -> VerificationResult:
    timestamp = verified_at or utc_now_iso()
    original_decision = original.next_valid_action.to_dict()

    if plan.status is RepairPlanStatus.UNRESOLVED:
        return VerificationResult(
            schema_version=SCHEMA_VERSION,
            verification_id=verification_id,
            task_id=original.task_id,
            source_state_id=original.state_id,
            candidate_state_id=None,
            repair_id=plan.repair_id,
            verdict=VerifierVerdict.UNRESOLVED,
            checks=(
                VerificationCheck(
                    name="repair_plan",
                    status=VerificationStatus.FAIL,
                    evidence=(plan.reason,),
                ),
            ),
            original_decision=original_decision,
            candidate_decision=None,
            verified_at=timestamp,
        )

    if execution.status is not RepairExecutionStatus.APPLIED or execution.candidate_state is None:
        return VerificationResult(
            schema_version=SCHEMA_VERSION,
            verification_id=verification_id,
            task_id=original.task_id,
            source_state_id=original.state_id,
            candidate_state_id=None,
            repair_id=plan.repair_id,
            verdict=VerifierVerdict.REJECTED,
            checks=(
                VerificationCheck(
                    name="repair_execution",
                    status=VerificationStatus.FAIL,
                    evidence=(execution.error or "repair execution was not applied",),
                ),
            ),
            original_decision=original_decision,
            candidate_decision=None,
            verified_at=timestamp,
        )

    candidate = execution.candidate_state
    checks: list[VerificationCheck] = []

    source_errors: list[str] = []
    if plan.task_id != original.task_id or execution.source_state_id != original.state_id:
        source_errors.append("repair chain does not reference the supplied source state")
    if not execution.original_unchanged:
        source_errors.append("repair execution did not preserve the original state")
    checks.append(_check("source_integrity", source_errors))

    operation_errors: list[str] = []
    if execution.applied_operations != len(plan.operations):
        operation_errors.append(
            "applied operation count does not match the declared repair plan"
        )
    checks.append(_check("operation_accounting", operation_errors))

    compatibility_errors = list(candidate.contract_compatibility_errors(contract))
    missing_expected = sorted(
        set(plan.expected_invariant_ids) - set(candidate.invariant_ids)
    )
    if missing_expected:
        compatibility_errors.append(
            "candidate is missing plan-expected invariants: "
            + ", ".join(missing_expected)
        )
    checks.append(_check("contract_compatibility", compatibility_errors))

    safety_errors = list(candidate.continuation_safety_errors(contract))
    checks.append(_check("continuation_safety", safety_errors))

    declared_fields = {operation.field for operation in plan.operations}
    metadata_fields = {"state_id", "status", "captured_at"}
    unexpected_fields = sorted(
        _changed_fields(original, candidate) - declared_fields - metadata_fields
    )
    scope_errors = (
        ["unexpected candidate changes: " + ", ".join(unexpected_fields)]
        if unexpected_fields
        else []
    )
    checks.append(_check("repair_scope", scope_errors))

    remaining_drift = detect_drift(
        contract,
        candidate,
        drift_report_id=f"{verification_id}-drift-check",
        generated_at=timestamp,
    )
    drift_errors = [
        "remaining drift: " + finding.category.value
        for finding in remaining_drift.findings
    ]
    checks.append(_check("drift_closure", drift_errors))

    verdict = (
        VerifierVerdict.VERIFIED
        if all(check.status is VerificationStatus.PASS for check in checks)
        else VerifierVerdict.REJECTED
    )

    return VerificationResult(
        schema_version=SCHEMA_VERSION,
        verification_id=verification_id,
        task_id=original.task_id,
        source_state_id=original.state_id,
        candidate_state_id=candidate.state_id,
        repair_id=plan.repair_id,
        verdict=verdict,
        checks=tuple(checks),
        original_decision=original_decision,
        candidate_decision=candidate.next_valid_action.to_dict(),
        verified_at=timestamp,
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
        execution = execute_repair_plan(state, plan)
        result = verify_candidate(contract, state, plan, execution)
    except (FileNotFoundError, ValueError) as exc:
        print("Candidate verification: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Candidate verification: PASS")
    print(f"Verdict: {result.verdict.value}")
    for check in result.checks:
        print(f"Check {check.name}: {check.status.value}")
    print(
        "Decision trace: "
        f"{result.original_decision['type']} {result.original_decision['path']}"
        " -> "
        f"{result.candidate_decision['type']} {result.candidate_decision['path']}"
    )
    print("Structured verification result:")
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0 if result.verdict is VerifierVerdict.VERIFIED else 1


if __name__ == "__main__":
    raise SystemExit(main())
