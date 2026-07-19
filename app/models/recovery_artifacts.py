from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.models.common import (
    SCHEMA_VERSION,
    ensure_unique,
    require_non_empty_string,
    require_string_list,
)
from app.models.operational_state import NextValidAction, OperationalState


def state_digest(state: OperationalState) -> str:
    canonical = json.dumps(
        state.to_dict(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class VerifiedCheckpoint:
    schema_version: str
    checkpoint_id: str
    run_id: str
    task_id: str
    source_state_id: str
    state: OperationalState
    state_sha256: str
    created_at: str

    @classmethod
    def create(
        cls,
        *,
        checkpoint_id: str,
        run_id: str,
        source_state_id: str,
        state: OperationalState,
        created_at: str,
    ) -> "VerifiedCheckpoint":
        return cls(
            schema_version=SCHEMA_VERSION,
            checkpoint_id=checkpoint_id,
            run_id=run_id,
            task_id=state.task_id,
            source_state_id=source_state_id,
            state=state,
            state_sha256=state_digest(state),
            created_at=created_at,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VerifiedCheckpoint":
        if not isinstance(data, dict):
            raise ValueError("verified checkpoint must be an object")
        schema_version = require_non_empty_string(
            data.get("schema_version"), "schema_version"
        )
        if schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version: {schema_version}")
        state = OperationalState.from_dict(data.get("state"))
        checkpoint = cls(
            schema_version=schema_version,
            checkpoint_id=require_non_empty_string(
                data.get("checkpoint_id"), "checkpoint_id"
            ),
            run_id=require_non_empty_string(data.get("run_id"), "run_id"),
            task_id=require_non_empty_string(data.get("task_id"), "task_id"),
            source_state_id=require_non_empty_string(
                data.get("source_state_id"), "source_state_id"
            ),
            state=state,
            state_sha256=require_non_empty_string(
                data.get("state_sha256"), "state_sha256"
            ),
            created_at=require_non_empty_string(
                data.get("created_at"), "created_at"
            ),
        )
        errors = checkpoint.integrity_errors()
        if errors:
            raise ValueError("invalid verified checkpoint: " + "; ".join(errors))
        return checkpoint

    def integrity_errors(self) -> tuple[str, ...]:
        errors: list[str] = []
        if self.task_id != self.state.task_id:
            errors.append("checkpoint task_id does not match its state")
        if self.state.last_verified_checkpoint_id != self.checkpoint_id:
            errors.append("state does not reference this checkpoint")
        if self.state.status != "VERIFIED":
            errors.append("checkpoint state status is not VERIFIED")
        if self.state_sha256 != state_digest(self.state):
            errors.append("checkpoint state digest mismatch")
        return tuple(errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "checkpoint_id": self.checkpoint_id,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "state": self.state.to_dict(),
            "state_sha256": self.state_sha256,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class VerificationReceipt:
    schema_version: str
    receipt_id: str
    run_id: str
    task_id: str
    checkpoint_id: str
    source_state_id: str
    committed_state_id: str
    committed_state_sha256: str
    verification_id: str | None
    verification_checks: tuple[str, ...]
    original_decision: dict[str, str]
    committed_decision: dict[str, str]
    issued_at: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VerificationReceipt":
        if not isinstance(data, dict):
            raise ValueError("verification receipt must be an object")
        schema_version = require_non_empty_string(
            data.get("schema_version"), "schema_version"
        )
        if schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version: {schema_version}")
        verification_id = data.get("verification_id")
        if verification_id is not None:
            verification_id = require_non_empty_string(
                verification_id, "verification_id"
            )
        checks = tuple(
            require_string_list(
                data.get("verification_checks"), "verification_checks"
            )
        )
        if not checks:
            raise ValueError("verification_checks must not be empty")
        ensure_unique(list(checks), "verification_checks")
        decision_trace = data.get("decision_trace")
        if not isinstance(decision_trace, dict):
            raise ValueError("decision_trace must be an object")
        original = NextValidAction.from_dict(
            decision_trace.get("original")
        ).to_dict()
        committed = NextValidAction.from_dict(
            decision_trace.get("committed")
        ).to_dict()
        return cls(
            schema_version=schema_version,
            receipt_id=require_non_empty_string(data.get("receipt_id"), "receipt_id"),
            run_id=require_non_empty_string(data.get("run_id"), "run_id"),
            task_id=require_non_empty_string(data.get("task_id"), "task_id"),
            checkpoint_id=require_non_empty_string(
                data.get("checkpoint_id"), "checkpoint_id"
            ),
            source_state_id=require_non_empty_string(
                data.get("source_state_id"), "source_state_id"
            ),
            committed_state_id=require_non_empty_string(
                data.get("committed_state_id"), "committed_state_id"
            ),
            committed_state_sha256=require_non_empty_string(
                data.get("committed_state_sha256"), "committed_state_sha256"
            ),
            verification_id=verification_id,
            verification_checks=checks,
            original_decision=original,
            committed_decision=committed,
            issued_at=require_non_empty_string(data.get("issued_at"), "issued_at"),
        )

    def integrity_errors(
        self,
        checkpoint: VerifiedCheckpoint,
    ) -> tuple[str, ...]:
        errors: list[str] = []
        if self.run_id != checkpoint.run_id:
            errors.append("receipt run_id does not match checkpoint")
        if self.task_id != checkpoint.task_id:
            errors.append("receipt task_id does not match checkpoint")
        if self.checkpoint_id != checkpoint.checkpoint_id:
            errors.append("receipt checkpoint_id does not match checkpoint")
        if self.source_state_id != checkpoint.source_state_id:
            errors.append("receipt source_state_id does not match checkpoint")
        if self.committed_state_id != checkpoint.state.state_id:
            errors.append("receipt committed_state_id does not match checkpoint")
        if self.committed_state_sha256 != checkpoint.state_sha256:
            errors.append("receipt state digest does not match checkpoint")
        return tuple(errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "receipt_id": self.receipt_id,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "checkpoint_id": self.checkpoint_id,
            "source_state_id": self.source_state_id,
            "committed_state_id": self.committed_state_id,
            "committed_state_sha256": self.committed_state_sha256,
            "verification_id": self.verification_id,
            "verification_checks": list(self.verification_checks),
            "decision_trace": {
                "original": self.original_decision,
                "committed": self.committed_decision,
            },
            "issued_at": self.issued_at,
        }


@dataclass(frozen=True)
class RollbackRecord:
    schema_version: str
    rollback_id: str
    run_id: str
    task_id: str
    source_state_id: str
    rejected_candidate_state_id: str | None
    restored_state: OperationalState
    restored_state_sha256: str
    reason: str
    rolled_back_at: str

    @classmethod
    def create(
        cls,
        *,
        rollback_id: str,
        run_id: str,
        source_state: OperationalState,
        rejected_candidate_state_id: str | None,
        reason: str,
        rolled_back_at: str,
    ) -> "RollbackRecord":
        return cls(
            schema_version=SCHEMA_VERSION,
            rollback_id=rollback_id,
            run_id=run_id,
            task_id=source_state.task_id,
            source_state_id=source_state.state_id,
            rejected_candidate_state_id=rejected_candidate_state_id,
            restored_state=source_state,
            restored_state_sha256=state_digest(source_state),
            reason=reason,
            rolled_back_at=rolled_back_at,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RollbackRecord":
        if not isinstance(data, dict):
            raise ValueError("rollback record must be an object")
        schema_version = require_non_empty_string(
            data.get("schema_version"), "schema_version"
        )
        if schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version: {schema_version}")
        candidate_id = data.get("rejected_candidate_state_id")
        if candidate_id is not None:
            candidate_id = require_non_empty_string(
                candidate_id, "rejected_candidate_state_id"
            )
        record = cls(
            schema_version=schema_version,
            rollback_id=require_non_empty_string(
                data.get("rollback_id"), "rollback_id"
            ),
            run_id=require_non_empty_string(data.get("run_id"), "run_id"),
            task_id=require_non_empty_string(data.get("task_id"), "task_id"),
            source_state_id=require_non_empty_string(
                data.get("source_state_id"), "source_state_id"
            ),
            rejected_candidate_state_id=candidate_id,
            restored_state=OperationalState.from_dict(data.get("restored_state")),
            restored_state_sha256=require_non_empty_string(
                data.get("restored_state_sha256"), "restored_state_sha256"
            ),
            reason=require_non_empty_string(data.get("reason"), "reason"),
            rolled_back_at=require_non_empty_string(
                data.get("rolled_back_at"), "rolled_back_at"
            ),
        )
        errors = record.integrity_errors()
        if errors:
            raise ValueError("invalid rollback record: " + "; ".join(errors))
        return record

    def integrity_errors(self) -> tuple[str, ...]:
        errors: list[str] = []
        if self.source_state_id != self.restored_state.state_id:
            errors.append("rollback source_state_id does not match restored state")
        if self.task_id != self.restored_state.task_id:
            errors.append("rollback task_id does not match restored state")
        if self.restored_state_sha256 != state_digest(self.restored_state):
            errors.append("rollback state digest mismatch")
        return tuple(errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "rollback_id": self.rollback_id,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "source_state_id": self.source_state_id,
            "rejected_candidate_state_id": self.rejected_candidate_state_id,
            "restored_state": self.restored_state.to_dict(),
            "restored_state_sha256": self.restored_state_sha256,
            "reason": self.reason,
            "rolled_back_at": self.rolled_back_at,
        }
