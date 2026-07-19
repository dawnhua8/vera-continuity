from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from app.core.recovery_engine import run_recovery
from app.core.recovery_finalizer import (
    FinalizationResult,
    FinalizationStatus,
    finalize_recovery,
)
from app.models.common import SCHEMA_VERSION
from app.models.operational_state import NextValidAction, OperationalState
from app.models.recovery_artifacts import (
    RollbackRecord,
    VerificationReceipt,
    VerifiedCheckpoint,
)
from app.models.task_contract import TaskContract


class StoreConflictError(RuntimeError):
    pass


class StoreIntegrityError(ValueError):
    pass


@dataclass(frozen=True)
class StoreSnapshot:
    generation: int
    active_state: OperationalState | None
    checkpoints: tuple[VerifiedCheckpoint, ...]
    receipts: tuple[VerificationReceipt, ...]
    rollbacks: tuple[RollbackRecord, ...]
    events: tuple[dict[str, Any], ...]

    def checkpoint(self, checkpoint_id: str) -> VerifiedCheckpoint | None:
        return next(
            (item for item in self.checkpoints if item.checkpoint_id == checkpoint_id),
            None,
        )

    def receipt(self, receipt_id: str) -> VerificationReceipt | None:
        return next(
            (item for item in self.receipts if item.receipt_id == receipt_id),
            None,
        )

    def rollback(self, rollback_id: str) -> RollbackRecord | None:
        return next(
            (item for item in self.rollbacks if item.rollback_id == rollback_id),
            None,
        )


class JsonStore:
    """Persist the complete recovery state as one atomically replaced JSON file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    @staticmethod
    def _empty_data() -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "generation": 0,
            "active_state": None,
            "checkpoints": {},
            "receipts": {},
            "rollbacks": {},
            "events": [],
        }

    @contextmanager
    def _exclusive_lock(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _read_data(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_data()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise StoreIntegrityError(
                f"invalid store JSON at line {exc.lineno}, column {exc.colno}: "
                f"{exc.msg}"
            ) from exc
        self._validate_data(data)
        return data

    @staticmethod
    def _require_mapping(data: dict[str, Any], name: str) -> dict[str, Any]:
        value = data.get(name)
        if not isinstance(value, dict):
            raise StoreIntegrityError(f"{name} must be an object")
        return value

    @classmethod
    def _validate_data(cls, data: Any) -> None:
        if not isinstance(data, dict):
            raise StoreIntegrityError("store must be a JSON object")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise StoreIntegrityError("unsupported store schema_version")
        generation = data.get("generation")
        if not isinstance(generation, int) or generation < 0:
            raise StoreIntegrityError("generation must be a non-negative integer")

        checkpoint_data = cls._require_mapping(data, "checkpoints")
        receipt_data = cls._require_mapping(data, "receipts")
        rollback_data = cls._require_mapping(data, "rollbacks")
        events = data.get("events")
        if not isinstance(events, list):
            raise StoreIntegrityError("events must be a list")

        checkpoints: dict[str, VerifiedCheckpoint] = {}
        try:
            for key, value in checkpoint_data.items():
                checkpoint = VerifiedCheckpoint.from_dict(value)
                if key != checkpoint.checkpoint_id:
                    raise StoreIntegrityError("checkpoint key/id mismatch")
                checkpoints[key] = checkpoint

            for key, value in receipt_data.items():
                receipt = VerificationReceipt.from_dict(value)
                if key != receipt.receipt_id:
                    raise StoreIntegrityError("receipt key/id mismatch")
                checkpoint = checkpoints.get(receipt.checkpoint_id)
                if checkpoint is None:
                    raise StoreIntegrityError(
                        f"receipt references missing checkpoint: {receipt.checkpoint_id}"
                    )
                errors = receipt.integrity_errors(checkpoint)
                if errors:
                    raise StoreIntegrityError("; ".join(errors))

            for key, value in rollback_data.items():
                rollback = RollbackRecord.from_dict(value)
                if key != rollback.rollback_id:
                    raise StoreIntegrityError("rollback key/id mismatch")
        except ValueError as exc:
            if isinstance(exc, StoreIntegrityError):
                raise
            raise StoreIntegrityError(str(exc)) from exc

        event_ids: set[str] = set()
        for event in events:
            if not isinstance(event, dict):
                raise StoreIntegrityError("events must contain only objects")
            event_id = event.get("finalization_id")
            if not isinstance(event_id, str) or not event_id.strip():
                raise StoreIntegrityError("event finalization_id must be non-empty")
            if event_id in event_ids:
                raise StoreIntegrityError(f"duplicate finalization event: {event_id}")
            event_ids.add(event_id)

        active_data = data.get("active_state")
        if active_data is not None:
            try:
                active = OperationalState.from_dict(active_data)
            except ValueError as exc:
                raise StoreIntegrityError(str(exc)) from exc
            checkpoint_id = active.last_verified_checkpoint_id
            if active.status == "VERIFIED" and checkpoint_id is None:
                raise StoreIntegrityError(
                    "VERIFIED active state has no checkpoint reference"
                )
            if checkpoint_id is not None:
                checkpoint = checkpoints.get(checkpoint_id)
                if checkpoint is None:
                    raise StoreIntegrityError(
                        f"active state references missing checkpoint: {checkpoint_id}"
                    )
                if checkpoint.state != active:
                    raise StoreIntegrityError(
                        "active state does not match its verified checkpoint"
                    )

    @staticmethod
    def _snapshot(data: dict[str, Any]) -> StoreSnapshot:
        active_data = data["active_state"]
        return StoreSnapshot(
            generation=data["generation"],
            active_state=(
                OperationalState.from_dict(active_data)
                if active_data is not None
                else None
            ),
            checkpoints=tuple(
                VerifiedCheckpoint.from_dict(item)
                for item in data["checkpoints"].values()
            ),
            receipts=tuple(
                VerificationReceipt.from_dict(item)
                for item in data["receipts"].values()
            ),
            rollbacks=tuple(
                RollbackRecord.from_dict(item)
                for item in data["rollbacks"].values()
            ),
            events=tuple(dict(item) for item in data["events"]),
        )

    def load(self) -> StoreSnapshot:
        with self._exclusive_lock():
            return self._snapshot(self._read_data())

    @staticmethod
    def _event(result: FinalizationResult) -> dict[str, Any]:
        return {
            "finalization_id": result.finalization_id,
            "run_id": result.run_id,
            "task_id": result.task_id,
            "source_state_id": result.source_state_id,
            "status": result.status.value,
            "may_resume": result.may_resume,
            "active_state_id": result.active_state.state_id,
            "checkpoint_id": (
                result.checkpoint.checkpoint_id
                if result.checkpoint is not None
                else None
            ),
            "receipt_id": (
                result.receipt.receipt_id if result.receipt is not None else None
            ),
            "rollback_id": (
                result.rollback.rollback_id if result.rollback is not None else None
            ),
            "reason": result.reason,
            "finalized_at": result.finalized_at,
        }

    @staticmethod
    def _validate_finalization(result: FinalizationResult) -> None:
        if result.status is FinalizationStatus.COMMITTED:
            if not result.may_resume:
                raise StoreIntegrityError(
                    "COMMITTED finalization did not pass its resume gate"
                )
            if result.checkpoint is None or result.receipt is None:
                raise StoreIntegrityError(
                    "COMMITTED finalization requires checkpoint and receipt"
                )
            if result.rollback is not None:
                raise StoreIntegrityError(
                    "COMMITTED finalization must not contain rollback"
                )
            return

        if result.status is FinalizationStatus.ROLLED_BACK:
            if result.rollback is None or result.rollback.integrity_errors():
                raise StoreIntegrityError(
                    "ROLLED_BACK finalization requires a valid rollback record"
                )
            if result.active_state != result.rollback.restored_state:
                raise StoreIntegrityError(
                    "rollback active state does not match restored state"
                )
            if result.checkpoint is not None or result.receipt is not None:
                raise StoreIntegrityError(
                    "ROLLED_BACK finalization must not contain commit artifacts"
                )
            return

        if result.status is FinalizationStatus.STOPPED:
            if result.may_resume:
                raise StoreIntegrityError("STOPPED finalization may not resume")
            if any((result.checkpoint, result.receipt, result.rollback)):
                raise StoreIntegrityError(
                    "STOPPED finalization must not contain finalization artifacts"
                )
            return

        raise StoreIntegrityError(f"unsupported finalization status: {result.status}")

    @staticmethod
    def _insert_unique(
        target: dict[str, Any],
        key: str,
        value: dict[str, Any],
        label: str,
    ) -> None:
        existing = target.get(key)
        if existing is not None and existing != value:
            raise StoreConflictError(f"conflicting {label} id: {key}")
        target[key] = value

    def _atomic_write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_path = Path(handle.name)
                json.dump(data, handle, indent=2, ensure_ascii=False, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
            temp_path = None
            try:
                directory_fd = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def persist_finalization(
        self,
        result: FinalizationResult,
        *,
        expected_generation: int | None = None,
    ) -> StoreSnapshot:
        self._validate_finalization(result)
        event = self._event(result)

        with self._exclusive_lock():
            data = self._read_data()
            if (
                expected_generation is not None
                and data["generation"] != expected_generation
            ):
                raise StoreConflictError(
                    "store generation conflict: "
                    f"expected {expected_generation}, found {data['generation']}"
                )

            existing_event = next(
                (
                    item
                    for item in data["events"]
                    if item["finalization_id"] == result.finalization_id
                ),
                None,
            )
            if existing_event is not None:
                if existing_event != event:
                    raise StoreConflictError(
                        f"conflicting finalization id: {result.finalization_id}"
                    )
                return self._snapshot(data)

            if result.checkpoint is not None:
                self._insert_unique(
                    data["checkpoints"],
                    result.checkpoint.checkpoint_id,
                    result.checkpoint.to_dict(),
                    "checkpoint",
                )
            if result.receipt is not None:
                self._insert_unique(
                    data["receipts"],
                    result.receipt.receipt_id,
                    result.receipt.to_dict(),
                    "receipt",
                )
            if result.rollback is not None:
                self._insert_unique(
                    data["rollbacks"],
                    result.rollback.rollback_id,
                    result.rollback.to_dict(),
                    "rollback",
                )

            data["active_state"] = result.active_state.to_dict()
            data["events"].append(event)
            data["generation"] += 1
            self._validate_data(data)
            self._atomic_write(data)
            return self._snapshot(data)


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
        finalization = finalize_recovery(source, recovery)
        with tempfile.TemporaryDirectory() as directory:
            store = JsonStore(Path(directory) / "vera-continuity.json")
            saved = store.persist_finalization(finalization)
            loaded = store.load()
    except (FileNotFoundError, OSError, ValueError) as exc:
        print("Atomic JSON store: FAIL")
        print(f"Reason: {exc}")
        return 1

    print("Atomic JSON store: PASS")
    print(f"Generation: {loaded.generation}")
    print(f"Finalization events: {len(loaded.events)}")
    print(f"Checkpoints: {len(loaded.checkpoints)}")
    print(f"Receipts: {len(loaded.receipts)}")
    print(f"Rollbacks: {len(loaded.rollbacks)}")
    print(
        "Active state: "
        f"{loaded.active_state.state_id} [{loaded.active_state.status}]"
    )
    print(f"Round trip: {'PASS' if loaded == saved else 'FAIL'}")
    return 0 if loaded == saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
