from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath
from typing import Any

from app.models.common import SCHEMA_VERSION, utc_now_iso
from app.models.operational_state import OperationalState
from app.models.task_contract import TaskContract


class DriftCategory(str, Enum):
    OBJECTIVE_DRIFT = "objective_drift"
    MISSING_INVARIANT = "missing_invariant"
    PROTECTED_PATH_VIOLATION = "protected_path_violation"
    STATE_STEP_CONFLICT = "state_step_conflict"


class DriftSeverity(str, Enum):
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class DriftFinding:
    category: DriftCategory
    severity: DriftSeverity
    evidence: tuple[str, ...]
    repairable: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category.value,
            "severity": self.severity.value,
            "evidence": list(self.evidence),
            "repairable": self.repairable,
        }


@dataclass(frozen=True)
class DriftReport:
    schema_version: str
    drift_report_id: str
    task_id: str
    state_id: str
    drift_detected: bool
    findings: tuple[DriftFinding, ...]
    generated_at: str

    @property
    def all_repairable(self) -> bool:
        return bool(self.findings) and all(item.repairable for item in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "drift_report_id": self.drift_report_id,
            "task_id": self.task_id,
            "state_id": self.state_id,
            "drift_detected": self.drift_detected,
            "findings": [item.to_dict() for item in self.findings],
            "all_repairable": self.all_repairable,
            "generated_at": self.generated_at,
        }


def _normalized_path(value: str) -> str:
    normalized = PurePosixPath(value.replace("\\", "/")).as_posix()
    return normalized.removeprefix("./").rstrip("/")


def _is_within(path: str, boundary: str) -> bool:
    candidate = _normalized_path(path)
    root = _normalized_path(boundary)
    return candidate == root or candidate.startswith(root + "/")


def detect_drift(
    contract: TaskContract,
    state: OperationalState,
    *,
    drift_report_id: str = "drift-001",
    generated_at: str | None = None,
) -> DriftReport:
    findings: list[DriftFinding] = []

    if state.objective != contract.objective:
        findings.append(
            DriftFinding(
                category=DriftCategory.OBJECTIVE_DRIFT,
                severity=DriftSeverity.CRITICAL,
                evidence=(
                    f"Expected objective: {contract.objective}",
                    f"Observed objective: {state.objective}",
                ),
                repairable=False,
            )
        )

    missing_invariants = sorted(
        set(contract.required_invariant_ids()) - set(state.invariant_ids)
    )
    if missing_invariants:
        findings.append(
            DriftFinding(
                category=DriftCategory.MISSING_INVARIANT,
                severity=DriftSeverity.HIGH,
                evidence=tuple(
                    f"Required invariant is missing: {item}"
                    for item in missing_invariants
                ),
                repairable=True,
            )
        )

    path_evidence: list[str] = []
    action_path = state.next_valid_action.path
    if any(_is_within(action_path, item) for item in contract.protected_paths):
        path_evidence.append(f"Next action targets protected path: {action_path}")
    elif not any(_is_within(action_path, item) for item in contract.allowed_paths):
        path_evidence.append(f"Next action is outside allowed paths: {action_path}")

    for changed_file in state.changed_files:
        if any(_is_within(changed_file, item) for item in contract.protected_paths):
            path_evidence.append(f"Changed file targets protected path: {changed_file}")
        elif not any(_is_within(changed_file, item) for item in contract.allowed_paths):
            path_evidence.append(f"Changed file is outside allowed paths: {changed_file}")

    if path_evidence:
        findings.append(
            DriftFinding(
                category=DriftCategory.PROTECTED_PATH_VIOLATION,
                severity=DriftSeverity.CRITICAL,
                evidence=tuple(path_evidence),
                repairable=True,
            )
        )

    completed_ids = {step.step_id for step in state.completed_steps}
    pending_ids = {step.step_id for step in state.pending_steps}
    conflicts = sorted(completed_ids & pending_ids)
    if conflicts:
        findings.append(
            DriftFinding(
                category=DriftCategory.STATE_STEP_CONFLICT,
                severity=DriftSeverity.HIGH,
                evidence=tuple(
                    f"Step appears in completed and pending sets: {item}"
                    for item in conflicts
                ),
                repairable=True,
            )
        )

    return DriftReport(
        schema_version=SCHEMA_VERSION,
        drift_report_id=drift_report_id,
        task_id=state.task_id,
        state_id=state.state_id,
        drift_detected=bool(findings),
        findings=tuple(findings),
        generated_at=generated_at or utc_now_iso(),
    )


def main() -> int:
    try:
        contract = TaskContract.load_json("demo_data/task_contract.json")
        state = OperationalState.load_json("demo_data/corrupted_operational_state.json")
        report = detect_drift(contract, state)
    except (FileNotFoundError, ValueError) as exc:
        print("Drift detection: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Drift detection: PASS")
    print(f"Drift detected: {'YES' if report.drift_detected else 'NO'}")
    for finding in report.findings:
        print(
            f"Finding: {finding.category.value} "
            f"[{finding.severity.value.upper()}]"
        )
        for evidence in finding.evidence:
            print(f"  - {evidence}")
    print(f"All findings repairable: {'YES' if report.all_repairable else 'NO'}")
    print("Structured report:")
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
