# Vera Continuity Data Contract v0.1.1

The document version is `0.1.1`. Serialized records emitted by the frozen
implementation continue to use `schema_version: "0.1"`.

## Canonical sources

Python code is authoritative when this summary and the implementation differ.

- Task Contract: `app/models/task_contract.py`
- Operational State: `app/models/operational_state.py`
- Drift Report: `app/core/drift_detector.py`
- Repair Plan: `app/core/repair_planner.py`
- Repair Execution Result: `app/core/repair_executor.py`
- Verification Result: `app/core/verifier.py`
- Recovery Result: `app/core/recovery_engine.py`
- Finalization Result: `app/core/recovery_finalizer.py`
- Finalization artifacts: `app/models/recovery_artifacts.py`
- Durable bundle: `app/storage/json_store.py`

## Serialization rules

- JSON text is UTF-8.
- Timestamps are non-empty UTC ISO 8601 strings in bundled data.
- Array order is preserved where ordering is meaningful.
- Canonical state hashing uses sorted keys and compact separators.
- Required identifiers and strings reject empty values.
- The active schema version is exactly `0.1`.

## Active enumerations

| Domain | Values |
|---|---|
| Verification status | `PASS`, `FAIL`, `NOT_RUN`, `MANUAL_REVIEW` |
| Step status | `COMPLETED`, `PENDING`, `BLOCKED`, `FAILED` |
| Drift category | `objective_drift`, `missing_invariant`, `protected_path_violation`, `state_step_conflict` |
| Drift severity | `medium`, `high`, `critical` |
| Repair plan status | `NO_REPAIR_NEEDED`, `READY`, `UNRESOLVED` |
| Repair operation | `set`, `remove`, `append`, `replace` |
| Repair execution status | `APPLIED`, `REJECTED` |
| Verifier verdict | `VERIFIED`, `REJECTED`, `UNRESOLVED` |
| Recovery outcome | `VERIFIED`, `REJECTED`, `UNRESOLVED` |
| Finalization status | `COMMITTED`, `ROLLED_BACK`, `STOPPED` |

## Input records

### TaskContract

Required serialized fields:

- `schema_version`
- `task_id`
- `objective`
- `invariants`
- `allowed_paths`
- `protected_paths`
- `created_at`

Each invariant contains `id`, `rule`, `verification`, and boolean `required`.
Invariant identifiers and path lists must be unique. Allowed and protected path
entries may not overlap exactly.

### OperationalState

Required serialized fields:

- `schema_version`
- `state_id`
- `task_id`
- `objective`
- `invariant_ids`
- `confirmed_decisions`
- `completed_steps`
- `pending_steps`
- `changed_files`
- `next_valid_action`
- `last_verified_checkpoint_id`
- `status`
- `captured_at`

Each task step contains `step_id`, `description`, and `status`.
`next_valid_action` contains `decision_id`, `type`, `path`, and `reason`.

Compatibility requires matching task and objective identifiers and all required
invariants. Continuation safety rejects a step that is both complete and pending,
a protected next-action path, or a next action outside allowed paths.

Canonical input examples are stored in `demo_data/`:

- `task_contract.json`
- `operational_state.json`
- `corrupted_operational_state.json`
- `safe_action.json`

## Pipeline records

### DriftReport

Serialized fields:

- `schema_version`
- `drift_report_id`
- `task_id`
- `state_id`
- `drift_detected`
- `findings`
- computed `all_repairable`
- `generated_at`

Each finding contains `category`, `severity`, `evidence`, and `repairable`.

### RepairPlan

Serialized fields:

- `schema_version`
- `repair_id`
- `task_id`
- `source_state_id`
- `source_drift_report_id`
- `status`
- `strategies`
- `operations`
- `expected_invariant_ids`
- `reason`
- `created_at`

Each operation contains `op`, `field`, and, when applicable, `value` or `match`.

### RepairExecutionResult

Serialized fields:

- `repair_id`
- `source_state_id`
- `candidate_state_id`
- `status`
- `applied_operations`
- `original_unchanged`
- `candidate_state`
- `error`
- `executed_at`

Execution is atomic with respect to the returned candidate: a failed operation
set returns no candidate and leaves the source object unchanged.

### VerificationResult

Serialized fields:

- `schema_version`
- `verification_id`
- `task_id`
- `source_state_id`
- `candidate_state_id`
- `repair_id`
- `verdict`
- `checks`
- computed `all_checks_passed`
- `decision_trace`
- `verified_at`

Each check contains `name`, `status`, and `evidence`. `decision_trace` contains
`original` and nullable `candidate` next-action objects.

### RecoveryResult

Serialized fields:

- `schema_version`
- `run_id`
- `task_id`
- `source_state_id`
- `outcome`
- computed `may_resume`
- `phases`
- `drift_report`
- `repair_plan`
- nullable `execution`
- nullable `verification`
- nullable `continuation_state`
- `reason`
- `completed_at`

`may_resume` is true only for a `VERIFIED` outcome with a continuation state.

## Finalization artifacts

### VerifiedCheckpoint

Fields:

- `schema_version`
- `checkpoint_id`
- `run_id`
- `task_id`
- `source_state_id`
- complete verified `state`
- `state_sha256`
- `created_at`

`state_sha256` is the SHA-256 digest of canonical JSON for the complete verified
Operational State. The state must identify this checkpoint and have status
`VERIFIED`.

### VerificationReceipt

Fields:

- `schema_version`
- `receipt_id`
- `run_id`
- `task_id`
- `checkpoint_id`
- `source_state_id`
- `committed_state_id`
- `committed_state_sha256`
- nullable `verification_id`
- `verification_checks`
- `decision_trace`
- `issued_at`

The receipt decision trace contains `original` and `committed` next actions. Its
run, task, checkpoint, source state, committed state, and SHA-256 digest must
match the linked checkpoint.

### RollbackRecord

Fields:

- `schema_version`
- `rollback_id`
- `run_id`
- `task_id`
- `source_state_id`
- nullable `rejected_candidate_state_id`
- complete `restored_state`
- `restored_state_sha256`
- `reason`
- `rolled_back_at`

The restored state identifier, task identifier, and digest must pass integrity
validation.

### FinalizationResult

Serialized fields:

- `schema_version`
- `finalization_id`
- `run_id`
- `task_id`
- `source_state_id`
- `status`
- computed `may_resume`
- `active_state`
- nullable `checkpoint`
- nullable `receipt`
- nullable `rollback`
- `reason`
- `finalized_at`

`COMMITTED` requires a valid checkpoint and receipt. `ROLLED_BACK` requires a
valid rollback record. `STOPPED` contains none of those finalization artifacts.

## Durable JSON bundle

The default CLI store is:

```text
.vera-continuity/recovery.json
```

The top-level bundle contains:

- `schema_version`
- non-negative `generation`
- nullable `active_state`
- checkpoint map keyed by checkpoint identifier
- receipt map keyed by receipt identifier
- rollback map keyed by rollback identifier
- ordered finalization `events`

Each event records the finalization identifiers, status, resume decision,
artifact identifiers, reason, and timestamp. A writer may supply an expected
generation; a mismatch is rejected as a conflict. A repeated identical
finalization identifier is idempotent, while a conflicting reuse is rejected.

## Compatibility rule

Changing serialized field names, enum values, hash canonicalization, or bundle
structure requires corresponding implementation, sample-data, and test changes.
This v0.1.1 documentation correction does not change any serialized contract.
