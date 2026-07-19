from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence
from uuid import uuid4

from app.core.recovery_engine import RecoveryResult, run_recovery
from app.core.recovery_finalizer import FinalizationResult, finalize_recovery
from app.models.common import SCHEMA_VERSION
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract
from app.storage.json_store import JsonStore, StoreSnapshot


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STORE = Path(".vera-continuity/recovery.json")
DEMO_TIMESTAMP = "2026-07-19T06:30:00Z"


@dataclass(frozen=True)
class WorkflowSummary:
    run_id: str
    source_state_id: str
    drift_detected: bool
    findings: tuple[str, ...]
    repair_status: str
    execution_status: str
    verification_verdict: str
    recovery_outcome: str
    finalization_status: str
    may_resume: bool
    source_action: dict[str, str]
    active_action: dict[str, str]
    checkpoint_id: str | None
    receipt_id: str | None
    rollback_id: str | None
    store_generation: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "source_state_id": self.source_state_id,
            "drift_detected": self.drift_detected,
            "findings": list(self.findings),
            "repair_status": self.repair_status,
            "execution_status": self.execution_status,
            "verification_verdict": self.verification_verdict,
            "recovery_outcome": self.recovery_outcome,
            "finalization_status": self.finalization_status,
            "may_resume": self.may_resume,
            "decision_trace": {
                "source": self.source_action,
                "active": self.active_action,
            },
            "checkpoint_id": self.checkpoint_id,
            "receipt_id": self.receipt_id,
            "rollback_id": self.rollback_id,
            "store_generation": self.store_generation,
            "next_action_executed": False,
        }


def _load_safe_action(path: str | Path | None) -> NextValidAction | None:
    if path is None:
        return None
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"invalid safe action JSON at line {exc.lineno}, "
                f"column {exc.colno}: {exc.msg}"
            ) from exc
    return NextValidAction.from_dict(data)


def _summarize(
    source: OperationalState,
    recovery: RecoveryResult,
    finalization: FinalizationResult,
    snapshot: StoreSnapshot,
) -> WorkflowSummary:
    if recovery.execution is None:
        execution_status = "NOT_REQUIRED"
    else:
        execution_status = recovery.execution.status.value
    if recovery.verification is None:
        verification_verdict = (
            "BASELINE_VERIFIED" if recovery.may_resume else "NOT_RUN"
        )
    else:
        verification_verdict = recovery.verification.verdict.value

    return WorkflowSummary(
        run_id=recovery.run_id,
        source_state_id=source.state_id,
        drift_detected=recovery.drift_report.drift_detected,
        findings=tuple(
            finding.category.value for finding in recovery.drift_report.findings
        ),
        repair_status=recovery.repair_plan.status.value,
        execution_status=execution_status,
        verification_verdict=verification_verdict,
        recovery_outcome=recovery.outcome.value,
        finalization_status=finalization.status.value,
        may_resume=finalization.may_resume,
        source_action=source.next_valid_action.to_dict(),
        active_action=finalization.active_state.next_valid_action.to_dict(),
        checkpoint_id=(
            finalization.checkpoint.checkpoint_id
            if finalization.checkpoint is not None
            else None
        ),
        receipt_id=(
            finalization.receipt.receipt_id
            if finalization.receipt is not None
            else None
        ),
        rollback_id=(
            finalization.rollback.rollback_id
            if finalization.rollback is not None
            else None
        ),
        store_generation=snapshot.generation,
    )


def execute_workflow(
    *,
    contract_path: str | Path,
    state_path: str | Path,
    safe_action_path: str | Path | None,
    store_path: str | Path,
    run_id: str | None = None,
    timestamp: str | None = None,
) -> WorkflowSummary:
    contract = TaskContract.load_json(contract_path)
    source = OperationalState.load_json(state_path)
    safe_action = _load_safe_action(safe_action_path)
    identifier = run_id or f"recovery-{uuid4().hex[:12]}"

    recovery = run_recovery(
        contract,
        source,
        safe_action=safe_action,
        run_id=identifier,
        candidate_state_id=f"{source.state_id}-candidate-{identifier}",
        completed_at=timestamp,
    )
    finalization = finalize_recovery(
        source,
        recovery,
        finalization_id=f"{identifier}-finalization",
        checkpoint_id=f"{identifier}-checkpoint",
        receipt_id=f"{identifier}-receipt",
        rollback_id=f"{identifier}-rollback",
        finalized_at=timestamp,
    )
    snapshot = JsonStore(store_path).persist_finalization(finalization)
    return _summarize(source, recovery, finalization, snapshot)


def _print_workflow(summary: WorkflowSummary) -> None:
    print("VERA CONTINUITY")
    print("Never continue from an unverified state.")
    print()
    detection = "DRIFT DETECTED" if summary.drift_detected else "NO DRIFT"
    print(f"[1/5] Detect     {detection}")
    for finding in summary.findings:
        print(f"      - {finding}")
    print(f"[2/5] Plan       {summary.repair_status}")
    print(f"[3/5] Candidate  {summary.execution_status}")
    print(f"[4/5] Verify     {summary.verification_verdict}")
    print(f"[5/5] Finalize   {summary.finalization_status}")
    print()
    print(
        "Source decision:   "
        f"{summary.source_action['type']} {summary.source_action['path']}"
    )
    print(
        "Active decision:   "
        f"{summary.active_action['type']} {summary.active_action['path']}"
    )
    if summary.checkpoint_id is not None:
        print(f"Checkpoint:        {summary.checkpoint_id}")
    if summary.receipt_id is not None:
        print(f"Receipt:           {summary.receipt_id}")
    if summary.rollback_id is not None:
        print(f"Rollback:          {summary.rollback_id}")
    print(f"Store generation:  {summary.store_generation}")
    print()
    gate = "OPEN" if summary.may_resume else "CLOSED"
    print(f"RESUME GATE: {gate}")
    print("Next action: NOT EXECUTED")


def _inspect_store(path: str | Path, *, as_json: bool) -> int:
    snapshot = JsonStore(path).load()
    latest = snapshot.events[-1] if snapshot.events else None
    data = {
        "schema_version": SCHEMA_VERSION,
        "generation": snapshot.generation,
        "active_state": (
            snapshot.active_state.to_dict()
            if snapshot.active_state is not None
            else None
        ),
        "checkpoint_count": len(snapshot.checkpoints),
        "receipt_count": len(snapshot.receipts),
        "rollback_count": len(snapshot.rollbacks),
        "latest_event": latest,
    }
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    print("VERA CONTINUITY STORE")
    print(f"Generation:  {snapshot.generation}")
    print(f"Checkpoints: {len(snapshot.checkpoints)}")
    print(f"Receipts:    {len(snapshot.receipts)}")
    print(f"Rollbacks:   {len(snapshot.rollbacks)}")
    if snapshot.active_state is None:
        print("Active state: none")
    else:
        state = snapshot.active_state
        action = state.next_valid_action
        print(f"Active state: {state.state_id} [{state.status}]")
        print(f"Next action:  {action.type} {action.path}")
    if latest is not None:
        print(f"Latest event: {latest['status']} ({latest['finalization_id']})")
    return 0


def _add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--store",
        default=str(DEFAULT_STORE),
        help=f"atomic JSON bundle path (default: {DEFAULT_STORE})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print a machine-readable summary",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vera-continuity",
        description="Verify whether an AI workflow may safely continue.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    recover = subparsers.add_parser(
        "recover", help="run the full continuation verification workflow"
    )
    recover.add_argument("--contract", required=True, help="task contract JSON")
    recover.add_argument("--state", required=True, help="operational state JSON")
    recover.add_argument(
        "--safe-action",
        help="optional pre-approved safe alternative action JSON",
    )
    recover.add_argument("--run-id", help="stable id for an idempotent retry")
    recover.add_argument(
        "--at",
        dest="timestamp",
        help="fixed ISO timestamp for deterministic replay",
    )
    _add_output_options(recover)

    demo = subparsers.add_parser(
        "demo", help="run the bundled protected-path recovery scenario"
    )
    _add_output_options(demo)

    inspect = subparsers.add_parser(
        "inspect", help="inspect a persisted recovery bundle"
    )
    _add_output_options(inspect)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            return _inspect_store(args.store, as_json=args.json)

        if args.command == "demo":
            summary = execute_workflow(
                contract_path=PROJECT_ROOT / "demo_data/task_contract.json",
                state_path=PROJECT_ROOT
                / "demo_data/corrupted_operational_state.json",
                safe_action_path=PROJECT_ROOT / "demo_data/safe_action.json",
                store_path=args.store,
                run_id="demo-001",
                timestamp=DEMO_TIMESTAMP,
            )
        else:
            summary = execute_workflow(
                contract_path=args.contract,
                state_path=args.state,
                safe_action_path=args.safe_action,
                store_path=args.store,
                run_id=args.run_id,
                timestamp=args.timestamp,
            )
    except (FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        print(f"vera-continuity: error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary.to_dict(), indent=2, ensure_ascii=False))
    else:
        _print_workflow(summary)
    return 0 if summary.may_resume else 2


if __name__ == "__main__":
    raise SystemExit(main())
