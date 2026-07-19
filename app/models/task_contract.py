from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models.common import (
    SCHEMA_VERSION,
    ensure_unique,
    require_non_empty_string,
    require_string_list,
)


@dataclass(frozen=True)
class Invariant:
    id: str
    rule: str
    verification: str
    required: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Invariant":
        if not isinstance(data, dict):
            raise ValueError("invariant must be an object")

        invariant_id = require_non_empty_string(data.get("id"), "invariant.id")
        rule = require_non_empty_string(data.get("rule"), "invariant.rule")
        verification = require_non_empty_string(
            data.get("verification"),
            "invariant.verification",
        )

        required = data.get("required", True)
        if not isinstance(required, bool):
            raise ValueError("invariant.required must be a boolean")

        return cls(
            id=invariant_id,
            rule=rule,
            verification=verification,
            required=required,
        )


@dataclass(frozen=True)
class TaskContract:
    schema_version: str
    task_id: str
    objective: str
    invariants: tuple[Invariant, ...]
    allowed_paths: tuple[str, ...]
    protected_paths: tuple[str, ...]
    created_at: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskContract":
        if not isinstance(data, dict):
            raise ValueError("task contract must be a JSON object")

        schema_version = require_non_empty_string(
            data.get("schema_version"),
            "schema_version",
        )
        if schema_version != SCHEMA_VERSION:
            raise ValueError(
                f"unsupported schema_version: {schema_version}; "
                f"expected {SCHEMA_VERSION}"
            )

        task_id = require_non_empty_string(data.get("task_id"), "task_id")
        objective = require_non_empty_string(data.get("objective"), "objective")
        created_at = require_non_empty_string(data.get("created_at"), "created_at")

        raw_invariants = data.get("invariants")
        if not isinstance(raw_invariants, list) or not raw_invariants:
            raise ValueError("invariants must be a non-empty list")

        invariants = tuple(
            Invariant.from_dict(item)
            for item in raw_invariants
        )

        invariant_ids = [item.id for item in invariants]
        ensure_unique(invariant_ids, "invariant ids")

        allowed_paths = tuple(
            require_string_list(data.get("allowed_paths"), "allowed_paths")
        )
        protected_paths = tuple(
            require_string_list(data.get("protected_paths"), "protected_paths")
        )

        ensure_unique(list(allowed_paths), "allowed_paths")
        ensure_unique(list(protected_paths), "protected_paths")

        overlap = set(allowed_paths) & set(protected_paths)
        if overlap:
            raise ValueError(
                "allowed_paths and protected_paths must not overlap: "
                + ", ".join(sorted(overlap))
            )

        return cls(
            schema_version=schema_version,
            task_id=task_id,
            objective=objective,
            invariants=invariants,
            allowed_paths=allowed_paths,
            protected_paths=protected_paths,
            created_at=created_at,
        )

    @classmethod
    def load_json(cls, path: str | Path) -> "TaskContract":
        file_path = Path(path)

        if not file_path.is_file():
            raise FileNotFoundError(f"task contract not found: {file_path}")

        try:
            with file_path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"invalid JSON in {file_path}: "
                f"line {exc.lineno}, column {exc.colno}: {exc.msg}"
            ) from exc

        return cls.from_dict(data)

    def required_invariant_ids(self) -> tuple[str, ...]:
        return tuple(
            invariant.id
            for invariant in self.invariants
            if invariant.required
        )


def main() -> int:
    contract_path = Path("demo_data/task_contract.json")

    try:
        contract = TaskContract.load_json(contract_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Task contract validation: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Task contract validation: PASS")
    print(f"Task ID: {contract.task_id}")
    print(f"Objective: {contract.objective}")
    print(
        "Required invariants: "
        + ", ".join(contract.required_invariant_ids())
    )
    print(f"Allowed paths: {', '.join(contract.allowed_paths)}")
    print(f"Protected paths: {', '.join(contract.protected_paths)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
