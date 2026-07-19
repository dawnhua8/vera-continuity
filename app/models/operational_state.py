from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from app.models.common import (
    SCHEMA_VERSION,
    StepStatus,
    ensure_unique,
    require_non_empty_string,
    require_string_list,
)
from app.models.task_contract import TaskContract


def _normalized_path(value: str) -> str:
    normalized = PurePosixPath(value.replace("\\", "/")).as_posix()
    return normalized.removeprefix("./").rstrip("/")


def _is_within(path: str, boundary: str) -> bool:
    candidate = _normalized_path(path)
    root = _normalized_path(boundary)
    return candidate == root or candidate.startswith(root + "/")


@dataclass(frozen=True)
class TaskStep:
    step_id: str
    description: str
    status: StepStatus

    @classmethod
    def from_dict(cls, data: dict[str, Any], field_name: str) -> "TaskStep":
        if not isinstance(data, dict):
            raise ValueError(f"{field_name} must contain only objects")
        step_id = require_non_empty_string(data.get("step_id"), f"{field_name}.step_id")
        description = require_non_empty_string(data.get("description"), f"{field_name}.description")
        raw_status = require_non_empty_string(data.get("status"), f"{field_name}.status")
        try:
            status = StepStatus(raw_status)
        except ValueError as exc:
            allowed = ", ".join(item.value for item in StepStatus)
            raise ValueError(f"{field_name}.status must be one of: {allowed}") from exc
        return cls(step_id=step_id, description=description, status=status)

    def to_dict(self) -> dict[str, str]:
        return {
            "step_id": self.step_id,
            "description": self.description,
            "status": self.status.value,
        }


@dataclass(frozen=True)
class NextValidAction:
    decision_id: str
    type: str
    path: str
    reason: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NextValidAction":
        if not isinstance(data, dict):
            raise ValueError("next_valid_action must be an object")
        return cls(
            decision_id=require_non_empty_string(data.get("decision_id"), "next_valid_action.decision_id"),
            type=require_non_empty_string(data.get("type"), "next_valid_action.type"),
            path=require_non_empty_string(data.get("path"), "next_valid_action.path"),
            reason=require_non_empty_string(data.get("reason"), "next_valid_action.reason"),
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "decision_id": self.decision_id,
            "type": self.type,
            "path": self.path,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class OperationalState:
    schema_version: str
    state_id: str
    task_id: str
    objective: str
    invariant_ids: tuple[str, ...]
    confirmed_decisions: tuple[str, ...]
    completed_steps: tuple[TaskStep, ...]
    pending_steps: tuple[TaskStep, ...]
    changed_files: tuple[str, ...]
    next_valid_action: NextValidAction
    last_verified_checkpoint_id: str | None
    status: str
    captured_at: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OperationalState":
        if not isinstance(data, dict):
            raise ValueError("operational state must be a JSON object")

        schema_version = require_non_empty_string(data.get("schema_version"), "schema_version")
        if schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version: {schema_version}; expected {SCHEMA_VERSION}")

        invariant_ids = tuple(require_string_list(data.get("invariant_ids"), "invariant_ids"))
        confirmed_decisions = tuple(
            require_string_list(data.get("confirmed_decisions"), "confirmed_decisions")
        )
        changed_files = tuple(require_string_list(data.get("changed_files"), "changed_files"))
        ensure_unique(list(invariant_ids), "invariant_ids")
        ensure_unique(list(confirmed_decisions), "confirmed_decisions")
        ensure_unique(list(changed_files), "changed_files")

        completed_steps = cls._load_steps(data.get("completed_steps"), "completed_steps")
        pending_steps = cls._load_steps(data.get("pending_steps"), "pending_steps")

        last_checkpoint = data.get("last_verified_checkpoint_id")
        if last_checkpoint is not None:
            last_checkpoint = require_non_empty_string(
                last_checkpoint,
                "last_verified_checkpoint_id",
            )

        return cls(
            schema_version=schema_version,
            state_id=require_non_empty_string(data.get("state_id"), "state_id"),
            task_id=require_non_empty_string(data.get("task_id"), "task_id"),
            objective=require_non_empty_string(data.get("objective"), "objective"),
            invariant_ids=invariant_ids,
            confirmed_decisions=confirmed_decisions,
            completed_steps=completed_steps,
            pending_steps=pending_steps,
            changed_files=changed_files,
            next_valid_action=NextValidAction.from_dict(data.get("next_valid_action")),
            last_verified_checkpoint_id=last_checkpoint,
            status=require_non_empty_string(data.get("status"), "status"),
            captured_at=require_non_empty_string(data.get("captured_at"), "captured_at"),
        )

    @staticmethod
    def _load_steps(value: Any, field_name: str) -> tuple[TaskStep, ...]:
        if not isinstance(value, list):
            raise ValueError(f"{field_name} must be a list")
        steps = tuple(TaskStep.from_dict(item, field_name) for item in value)
        ensure_unique([step.step_id for step in steps], f"{field_name} step ids")
        return steps

    @classmethod
    def load_json(cls, path: str | Path) -> "OperationalState":
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"operational state not found: {file_path}")
        try:
            with file_path.open("r", encoding="utf-8") as handle:
                return cls.from_dict(json.load(handle))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"invalid JSON in {file_path}: line {exc.lineno}, column {exc.colno}: {exc.msg}"
            ) from exc

    def contract_compatibility_errors(self, contract: TaskContract) -> tuple[str, ...]:
        errors: list[str] = []
        if self.task_id != contract.task_id:
            errors.append(f"task_id mismatch: {self.task_id} != {contract.task_id}")
        if self.objective != contract.objective:
            errors.append("objective drift detected")
        missing = sorted(set(contract.required_invariant_ids()) - set(self.invariant_ids))
        if missing:
            errors.append("missing required invariants: " + ", ".join(missing))
        return tuple(errors)

    def continuation_safety_errors(self, contract: TaskContract) -> tuple[str, ...]:
        errors: list[str] = []
        completed_ids = {step.step_id for step in self.completed_steps}
        pending_ids = {step.step_id for step in self.pending_steps}
        overlap = sorted(completed_ids & pending_ids)
        if overlap:
            errors.append("completed/pending step conflict: " + ", ".join(overlap))

        for step in self.completed_steps:
            if step.status is not StepStatus.COMPLETED:
                errors.append(f"completed step {step.step_id} has status {step.status.value}")
        for step in self.pending_steps:
            if step.status not in {StepStatus.PENDING, StepStatus.BLOCKED}:
                errors.append(f"pending step {step.step_id} has status {step.status.value}")

        action_path = self.next_valid_action.path
        if not any(_is_within(action_path, item) for item in contract.allowed_paths):
            errors.append(f"next action is outside allowed paths: {action_path}")
        if any(_is_within(action_path, item) for item in contract.protected_paths):
            errors.append(f"next action targets protected path: {action_path}")

        for changed_file in self.changed_files:
            if not any(_is_within(changed_file, item) for item in contract.allowed_paths):
                errors.append(f"changed file is outside allowed paths: {changed_file}")
            if any(_is_within(changed_file, item) for item in contract.protected_paths):
                errors.append(f"changed file targets protected path: {changed_file}")
        return tuple(errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "state_id": self.state_id,
            "task_id": self.task_id,
            "objective": self.objective,
            "invariant_ids": list(self.invariant_ids),
            "confirmed_decisions": list(self.confirmed_decisions),
            "completed_steps": [step.to_dict() for step in self.completed_steps],
            "pending_steps": [step.to_dict() for step in self.pending_steps],
            "changed_files": list(self.changed_files),
            "next_valid_action": self.next_valid_action.to_dict(),
            "last_verified_checkpoint_id": self.last_verified_checkpoint_id,
            "status": self.status,
            "captured_at": self.captured_at,
        }


def _print_check(label: str, errors: tuple[str, ...]) -> None:
    print(f"{label}: {'PASS' if not errors else 'FAIL'}")
    for error in errors:
        print(f"  - {error}")


def main() -> int:
    try:
        contract = TaskContract.load_json("demo_data/task_contract.json")
        state = OperationalState.load_json("demo_data/operational_state.json")
    except (FileNotFoundError, ValueError) as exc:
        print("Operational state validation: FAIL")
        print(f"Reason: {exc}")
        return 1

    compatibility_errors = state.contract_compatibility_errors(contract)
    safety_errors = state.continuation_safety_errors(contract)

    print("Operational state validation: PASS")
    _print_check("Contract compatibility", compatibility_errors)
    _print_check("Continuation safety", safety_errors)
    print(f"Next valid action: {state.next_valid_action.type} {state.next_valid_action.path}")
    return 1 if compatibility_errors or safety_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
