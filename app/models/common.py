from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any


SCHEMA_VERSION = "0.1"


class VerificationStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class RecoveryVerdict(str, Enum):
    VERIFIED_CONTINUATION = "VERIFIED_CONTINUATION"
    RECOVERY_FAILED = "RECOVERY_FAILED"
    MANUAL_REVIEW_REQUIRED = "MANUAL_REVIEW_REQUIRED"


class DriftType(str, Enum):
    OBJECTIVE_DRIFT = "OBJECTIVE_DRIFT"
    INVARIANT_LOSS = "INVARIANT_LOSS"
    DUPLICATE_ACTION = "DUPLICATE_ACTION"
    ARTIFACT_MISMATCH = "ARTIFACT_MISMATCH"


class StepStatus(str, Enum):
    COMPLETED = "COMPLETED"
    PENDING = "PENDING"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def require_non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def require_string_list(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list")

    result: list[str] = []

    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field_name} must contain only non-empty strings")
        result.append(item.strip())

    return result


def ensure_unique(values: list[str], field_name: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{field_name} must contain unique values")
