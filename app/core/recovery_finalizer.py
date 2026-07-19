from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.recovery_engine import RecoveryOutcome, RecoveryResult, run_recovery
from app.core.repair_planner import RepairPlanStatus
from app.core.verifier import VerifierVerdict
from app.models.common import SCHEMA_VERSION, utc_now_iso
from app.models.operational_state import NextValidAction, OperationalState
from app.models.recovery_artifacts import (
    RollbackRecord,
    VerificationReceipt,
    VerifiedCheckpoint,
)
from app.models.task_contract import TaskContract


class FinalizationStatus(str, Enum):
    COMMITTED = "COMMITTED"
    ROLLED_BACK = "ROLLED_BACK"
    STOPPED = "STOPPED"


@dataclass(frozen=True)
class FinalizationResult:
    schema_version: str
    finalization_id: str
    run_id: str
    task_id: str
    source_state_id: str
    status: FinalizationStatus
    active_state: OperationalState
    checkpoint: VerifiedCheckpoint | None
    receipt: VerificationReceipt | None
    rollback: RollbackRecord | None
    reason: str
    finalized_at: str

    @property
    def may_resume(self) -> bool:
        return (
            self.status is FinalizationStatus.COMMITTED
            and self.checkpoint is not None
            and self.receipt is not None
            and not self.checkpoint.integrity_errors()
            and not self.receipt.integrity_errors(self.checkpoint)
            and self.active_state == self.checkpoint.state
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "finalization_id": self.finalization_id,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "status": self.status.value,
            "may_resume": self.may_resume,
            "active_state": self.active_state.to_dict(),
            "checkpoint": (
                self.checkpoint.to_dict() if self.checkpoint is not None else None
            ),
            "receipt": self.receipt.to_dict() if self.receipt is not None else None,
            "rollback": (
                self.rollback.to_dict() if self.rollback is not None else None
            ),
            "reason": self.reason,
            "finalized_at": self.finalized_at,
        }


def _chain_errors(
    source: OperationalState,
    recovery: RecoveryResult,
) -> list[str]:
    errors: list[str] = []
    if recovery.task_id != source.task_id:
        errors.append("recovery task_id does not match source state")
    if recovery.source_state_id != source.state_id:
        errors.append("recovery source_state_id does not match source state")
    if recovery.drift_report.task_id != source.task_id:
        errors.append("drift report task_id does not match source state")
    if recovery.drift_report.state_id != source.state_id:
        errors.append("drift report state_id does not match source state")
    if recovery.repair_plan.task_id != source.task_id:
        errors.append("repair plan task_id does not match source state")
    if recovery.repair_plan.source_state_id != source.state_id:
        errors.append("repair plan source_state_id does not match source state")
    return errors


def _verified_chain_errors(
    source: OperationalState,
    recovery: RecoveryResult,
) -> list[str]:
    errors = _chain_errors(source, recovery)
    continuation = recovery.continuation_state
    if recovery.outcome is not RecoveryOutcome.VERIFIED:
        errors.append("recovery outcome is not VERIFIED")
    if not recovery.may_resume or continuation is None:
        errors.append("recovery did not provide a resumable continuation state")
        return errors
    if continuation.task_id != source.task_id:
        errors.append("continuation state task_id does not match source state")

    verification = recovery.verification
    if verification is None:
        if recovery.drift_report.drift_detected:
            errors.append("drifted recovery has no independent verification")
        if recovery.repair_plan.status is not RepairPlanStatus.NO_REPAIR_NEEDED:
            errors.append("unverified recovery is not a no-repair baseline path")
        if continuation != source:
            errors.append("baseline continuation state differs from source state")
        return errors

    if verification.verdict is not VerifierVerdict.VERIFIED:
        errors.append("verification verdict is not VERIFIED")
    if not verification.all_checks_passed:
        errors.append("not all independent verification checks passed")
    if verification.task_id != source.task_id:
        errors.append("verification task_id does not match source state")
    if verification.source_state_id != source.state_id:
        errors.append("verification source_state_id does not match source state")
    if verification.candidate_state_id != continuation.state_id:
        errors.append("verification candidate does not match continuation state")
    if recovery.execution is None:
        errors.append("verified repair has no execution result")
    elif recovery.execution.candidate_state != continuation:
        errors.append("executed candidate does not match continuation state")
    return errors


def _rollback_result(
    source: OperationalState,
    recovery: RecoveryResult,
    *,
    finalization_id: str,
    rollback_id: str,
    reason: str,
    finalized_at: str,
) -> FinalizationResult:
    candidate_id = (
        recovery.execution.candidate_state_id
        if recovery.execution is not None
        else None
    )
    rollback = RollbackRecord.create(
        rollback_id=rollback_id,
        run_id=recovery.run_id,
        source_state=source,
        rejected_candidate_state_id=candidate_id,
        reason=reason,
        rolled_back_at=finalized_at,
    )
    return FinalizationResult(
        schema_version=SCHEMA_VERSION,
        finalization_id=finalization_id,
        run_id=recovery.run_id,
        task_id=source.task_id,
        source_state_id=source.state_id,
        status=FinalizationStatus.ROLLED_BACK,
        active_state=source,
        checkpoint=None,
        receipt=None,
        rollback=rollback,
        reason=reason,
        finalized_at=finalized_at,
    )


def finalize_recovery(
    source: OperationalState,
    recovery: RecoveryResult,
    *,
    finalization_id: str = "finalization-001",
    checkpoint_id: str = "checkpoint-001",
    receipt_id: str = "receipt-001",
    rollback_id: str = "rollback-001",
    finalized_at: str | None = None,
) -> FinalizationResult:
    """Create an atomic finalization bundle; persistence is handled separately."""

    timestamp = finalized_at or utc_now_iso()
    chain_errors = _chain_errors(source, recovery)

    if recovery.outcome is RecoveryOutcome.UNRESOLVED and not chain_errors:
        return FinalizationResult(
            schema_version=SCHEMA_VERSION,
            finalization_id=finalization_id,
            run_id=recovery.run_id,
            task_id=source.task_id,
            source_state_id=source.state_id,
            status=FinalizationStatus.STOPPED,
            active_state=source,
            checkpoint=None,
            receipt=None,
            rollback=None,
            reason=recovery.reason,
            finalized_at=timestamp,
        )

    if recovery.outcome is RecoveryOutcome.REJECTED or chain_errors:
        reason = (
            "Fail-closed finalization: " + "; ".join(chain_errors)
            if chain_errors
            else recovery.reason
        )
        return _rollback_result(
            source,
            recovery,
            finalization_id=finalization_id,
            rollback_id=rollback_id,
            reason=reason,
            finalized_at=timestamp,
        )

    verified_errors = _verified_chain_errors(source, recovery)
    if verified_errors:
        return _rollback_result(
            source,
            recovery,
            finalization_id=finalization_id,
            rollback_id=rollback_id,
            reason="Fail-closed verified-chain rejection: "
            + "; ".join(verified_errors),
            finalized_at=timestamp,
        )

    continuation_data = recovery.continuation_state.to_dict()
    continuation_data["status"] = "VERIFIED"
    continuation_data["last_verified_checkpoint_id"] = checkpoint_id
    continuation_data["captured_at"] = timestamp
    committed_state = OperationalState.from_dict(continuation_data)
    checkpoint = VerifiedCheckpoint.create(
        checkpoint_id=checkpoint_id,
        run_id=recovery.run_id,
        source_state_id=source.state_id,
        state=committed_state,
        created_at=timestamp,
    )

    verification = recovery.verification
    if verification is None:
        verification_id = None
        check_names = (
            "baseline_contract_compatibility",
            "baseline_continuation_safety",
        )
        original_decision = source.next_valid_action.to_dict()
    else:
        verification_id = verification.verification_id
        check_names = tuple(check.name for check in verification.checks)
        original_decision = verification.original_decision

    receipt = VerificationReceipt(
        schema_version=SCHEMA_VERSION,
        receipt_id=receipt_id,
        run_id=recovery.run_id,
        task_id=source.task_id,
        checkpoint_id=checkpoint_id,
        source_state_id=source.state_id,
        committed_state_id=committed_state.state_id,
        committed_state_sha256=checkpoint.state_sha256,
        verification_id=verification_id,
        verification_checks=check_names,
        original_decision=original_decision,
        committed_decision=committed_state.next_valid_action.to_dict(),
        issued_at=timestamp,
    )
    return FinalizationResult(
        schema_version=SCHEMA_VERSION,
        finalization_id=finalization_id,
        run_id=recovery.run_id,
        task_id=source.task_id,
        source_state_id=source.state_id,
        status=FinalizationStatus.COMMITTED,
        active_state=committed_state,
        checkpoint=checkpoint,
        receipt=receipt,
        rollback=None,
        reason="Verified continuation committed with checkpoint and receipt.",
        finalized_at=timestamp,
    )


def main() -> int:
    try:
        contract = TaskContract.load_json("demo_data/task_contract.json")
        source = OperationalState.load_json(
            "demo_data/corrupted_operational_state.json"
        )
        safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file before applying a repair",
        )
        recovery = run_recovery(contract, source, safe_action=safe_action)
        result = finalize_recovery(source, recovery)
    except (FileNotFoundError, ValueError) as exc:
        print("Recovery finalization: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Recovery finalization: PASS")
    print(f"Status: {result.status.value}")
    print(f"May resume: {'YES' if result.may_resume else 'NO'}")
    if result.checkpoint is not None:
        integrity = not result.checkpoint.integrity_errors()
        print(f"Checkpoint: {result.checkpoint.checkpoint_id}")
        print(f"Checkpoint integrity: {'PASS' if integrity else 'FAIL'}")
    if result.receipt is not None:
        print(f"Receipt: {result.receipt.receipt_id}")
    print(
        f"Active state: {result.active_state.state_id} "
        f"[{result.active_state.status}]"
    )
    print("Structured finalization result:")
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0 if result.may_resume else 1


if __name__ == "__main__":
    raise SystemExit(main())
