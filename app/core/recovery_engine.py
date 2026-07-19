from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.drift_detector import DriftReport, detect_drift
from app.core.repair_executor import (
    RepairExecutionResult,
    execute_repair_plan,
)
from app.core.repair_planner import (
    RepairPlan,
    RepairPlanStatus,
    build_repair_plan,
)
from app.core.verifier import (
    VerificationResult,
    VerifierVerdict,
    verify_candidate,
)
from app.models.common import SCHEMA_VERSION, utc_now_iso
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract


class RecoveryOutcome(str, Enum):
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class RecoveryResult:
    schema_version: str
    run_id: str
    task_id: str
    source_state_id: str
    outcome: RecoveryOutcome
    phases: tuple[str, ...]
    drift_report: DriftReport
    repair_plan: RepairPlan
    execution: RepairExecutionResult | None
    verification: VerificationResult | None
    continuation_state: OperationalState | None
    reason: str
    completed_at: str

    @property
    def may_resume(self) -> bool:
        return (
            self.outcome is RecoveryOutcome.VERIFIED
            and self.continuation_state is not None
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "outcome": self.outcome.value,
            "may_resume": self.may_resume,
            "phases": list(self.phases),
            "drift_report": self.drift_report.to_dict(),
            "repair_plan": self.repair_plan.to_dict(),
            "execution": (
                self.execution.to_dict() if self.execution is not None else None
            ),
            "verification": (
                self.verification.to_dict()
                if self.verification is not None
                else None
            ),
            "continuation_state": (
                self.continuation_state.to_dict()
                if self.continuation_state is not None
                else None
            ),
            "reason": self.reason,
            "completed_at": self.completed_at,
        }


def run_recovery(
    contract: TaskContract,
    state: OperationalState,
    *,
    safe_action: NextValidAction | None = None,
    run_id: str = "recovery-001",
    candidate_state_id: str = "state-candidate-001",
    completed_at: str | None = None,
) -> RecoveryResult:
    """Run the deterministic continuation gate without executing the next action."""

    timestamp = completed_at or utc_now_iso()
    phases: list[str] = ["drift_detection"]
    report = detect_drift(
        contract,
        state,
        drift_report_id=f"{run_id}-drift",
        generated_at=timestamp,
    )
    phases.append("repair_planning")
    plan = build_repair_plan(
        contract,
        state,
        report,
        safe_action=safe_action,
        repair_id=f"{run_id}-repair",
        created_at=timestamp,
    )

    if plan.status is RepairPlanStatus.NO_REPAIR_NEEDED:
        phases.append("baseline_safety_gate")
        baseline_errors = (
            list(state.contract_compatibility_errors(contract))
            + list(state.continuation_safety_errors(contract))
        )
        phases.append("resume_gate")
        if baseline_errors:
            return RecoveryResult(
                schema_version=SCHEMA_VERSION,
                run_id=run_id,
                task_id=state.task_id,
                source_state_id=state.state_id,
                outcome=RecoveryOutcome.REJECTED,
                phases=tuple(phases),
                drift_report=report,
                repair_plan=plan,
                execution=None,
                verification=None,
                continuation_state=None,
                reason="Fail-closed baseline rejection: " + "; ".join(baseline_errors),
                completed_at=timestamp,
            )
        return RecoveryResult(
            schema_version=SCHEMA_VERSION,
            run_id=run_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            outcome=RecoveryOutcome.VERIFIED,
            phases=tuple(phases),
            drift_report=report,
            repair_plan=plan,
            execution=None,
            verification=None,
            continuation_state=state,
            reason="No drift detected; the source state passed the continuation gate.",
            completed_at=timestamp,
        )

    if plan.status is RepairPlanStatus.UNRESOLVED:
        phases.append("resume_gate")
        return RecoveryResult(
            schema_version=SCHEMA_VERSION,
            run_id=run_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            outcome=RecoveryOutcome.UNRESOLVED,
            phases=tuple(phases),
            drift_report=report,
            repair_plan=plan,
            execution=None,
            verification=None,
            continuation_state=None,
            reason=plan.reason,
            completed_at=timestamp,
        )

    phases.append("candidate_execution")
    execution = execute_repair_plan(
        state,
        plan,
        candidate_state_id=candidate_state_id,
        executed_at=timestamp,
    )
    phases.append("candidate_verification")
    verification = verify_candidate(
        contract,
        state,
        plan,
        execution,
        verification_id=f"{run_id}-verification",
        verified_at=timestamp,
    )
    phases.append("resume_gate")

    if verification.verdict is VerifierVerdict.VERIFIED:
        return RecoveryResult(
            schema_version=SCHEMA_VERSION,
            run_id=run_id,
            task_id=state.task_id,
            source_state_id=state.state_id,
            outcome=RecoveryOutcome.VERIFIED,
            phases=tuple(phases),
            drift_report=report,
            repair_plan=plan,
            execution=execution,
            verification=verification,
            continuation_state=execution.candidate_state,
            reason="Candidate repair passed every independent verification check.",
            completed_at=timestamp,
        )

    outcome = (
        RecoveryOutcome.UNRESOLVED
        if verification.verdict is VerifierVerdict.UNRESOLVED
        else RecoveryOutcome.REJECTED
    )
    return RecoveryResult(
        schema_version=SCHEMA_VERSION,
        run_id=run_id,
        task_id=state.task_id,
        source_state_id=state.state_id,
        outcome=outcome,
        phases=tuple(phases),
        drift_report=report,
        repair_plan=plan,
        execution=execution,
        verification=verification,
        continuation_state=None,
        reason=(
            "Candidate repair did not pass the independent continuation gate."
        ),
        completed_at=timestamp,
    )


def main() -> int:
    try:
        contract = TaskContract.load_json("demo_data/task_contract.json")
        state = OperationalState.load_json(
            "demo_data/corrupted_operational_state.json"
        )
        safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file before applying a repair",
        )
        result = run_recovery(contract, state, safe_action=safe_action)
    except (FileNotFoundError, ValueError) as exc:
        print("Recovery engine: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Recovery engine: PASS")
    print(f"Outcome: {result.outcome.value}")
    print(f"May resume: {'YES' if result.may_resume else 'NO'}")
    print("Flow: " + " -> ".join(result.phases))
    if result.continuation_state is not None:
        action = result.continuation_state.next_valid_action
        print(f"Verified next action: {action.type} {action.path}")
    print("Structured recovery result:")
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0 if result.may_resume else 1


if __name__ == "__main__":
    raise SystemExit(main())
