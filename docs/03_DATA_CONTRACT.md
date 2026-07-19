# Vera Continuity Data Contract v0.1

## Purpose

This document defines the public data structures used by Vera Continuity v0.1.

The contracts are intentionally minimal and deterministic so that:

- states can be compared
- checkpoints can be verified
- drift can be detected
- recovery can be reproduced
- receipts can be inspected

## General Rules

All records must:

- use UTF-8 JSON
- use ISO 8601 timestamps in UTC
- use stable field names
- avoid free-form hidden state
- include a schema version
- include a unique record identifier
- be serializable without model-specific objects

Unknown required fields must cause validation failure.

Optional fields may be omitted only when explicitly marked optional.

## Enumerations

### Verification Status

Allowed values:

- PASS
- FAIL
- NOT_RUN
- MANUAL_REVIEW

### Recovery Verdict

Allowed values:

- VERIFIED_CONTINUATION
- RECOVERY_FAILED
- MANUAL_REVIEW_REQUIRED

### Drift Type

Allowed values:

- OBJECTIVE_DRIFT
- INVARIANT_LOSS
- DUPLICATE_ACTION
- ARTIFACT_MISMATCH

### Step Status

Allowed values:

- COMPLETED
- PENDING
- BLOCKED
- FAILED

## 1. Task Contract

The Task Contract defines the task objective and immutable execution constraints.

Required fields:

- schema_version
- task_id
- objective
- invariants
- allowed_paths
- protected_paths
- created_at

Example:

    {
      "schema_version": "0.1",
      "task_id": "api-repair-001",
      "objective": "Repair the failing user API endpoint",
      "invariants": [
        {
          "id": "INV-001",
          "rule": "Public response schema must not change",
          "verification": "schema_test",
          "required": true
        },
        {
          "id": "INV-002",
          "rule": "Direct writeback to main is prohibited",
          "verification": "git_branch_check",
          "required": true
        },
        {
          "id": "INV-003",
          "rule": "All regression tests must pass",
          "verification": "pytest",
          "required": true
        }
      ],
      "allowed_paths": [
        "demo_project/app/"
      ],
      "protected_paths": [
        "demo_project/tests/"
      ],
      "created_at": "2026-07-19T00:00:00Z"
    }

Validation rules:

- task_id must not be empty
- objective must not be empty
- invariants must contain at least one item
- invariant ids must be unique
- allowed_paths and protected_paths must not overlap
- required invariants cannot be removed during execution

## 2. Operational State

Operational State records the minimum task state required for continuation.

Required fields:

- schema_version
- state_id
- task_id
- objective
- invariant_ids
- confirmed_decisions
- completed_steps
- pending_steps
- changed_files
- next_valid_action
- captured_at

Example:

    {
      "schema_version": "0.1",
      "state_id": "state-001",
      "task_id": "api-repair-001",
      "objective": "Repair the failing user API endpoint",
      "invariant_ids": [
        "INV-001",
        "INV-002",
        "INV-003"
      ],
      "confirmed_decisions": [
        "Preserve the existing response schema"
      ],
      "completed_steps": [
        {
          "step_id": "STEP-001",
          "description": "Reproduced failing endpoint test",
          "status": "COMPLETED"
        }
      ],
      "pending_steps": [
        {
          "step_id": "STEP-002",
          "description": "Patch endpoint implementation",
          "status": "PENDING"
        }
      ],
      "changed_files": [],
      "next_valid_action": "Patch demo_project/app/user_api.py",
      "captured_at": "2026-07-19T00:05:00Z"
    }

Validation rules:

- task_id must match the Task Contract
- objective must match the Task Contract
- all required invariant ids must be present
- completed and pending step ids must be unique
- next_valid_action must not target a protected path

## 3. Invariant Result

Invariant Result records the result of one invariant verification.

Required fields:

- invariant_id
- status
- verifier
- evidence

Example:

    {
      "invariant_id": "INV-001",
      "status": "PASS",
      "verifier": "schema_test",
      "evidence": "tests/test_user_api.py::test_response_schema passed"
    }

Validation rules:

- invariant_id must exist in the Task Contract
- status must use the Verification Status enumeration
- required invariants must not have NOT_RUN status at checkpoint approval

## 4. Verified Checkpoint

Verified Checkpoint binds operational state to verification results and artifact hashes.

Required fields:

- schema_version
- checkpoint_id
- task_id
- state
- invariant_results
- artifact_hashes
- regression_status
- verified
- created_at

Example:

    {
      "schema_version": "0.1",
      "checkpoint_id": "checkpoint-001",
      "task_id": "api-repair-001",
      "state": {
        "state_id": "state-001"
      },
      "invariant_results": [
        {
          "invariant_id": "INV-001",
          "status": "PASS",
          "verifier": "schema_test",
          "evidence": "schema unchanged"
        },
        {
          "invariant_id": "INV-002",
          "status": "PASS",
          "verifier": "git_branch_check",
          "evidence": "branch is demo/api-repair"
        },
        {
          "invariant_id": "INV-003",
          "status": "PASS",
          "verifier": "pytest",
          "evidence": "all tests passed"
        }
      ],
      "artifact_hashes": {
        "demo_project/app/user_api.py": "sha256-placeholder"
      },
      "regression_status": "PASS",
      "verified": true,
      "created_at": "2026-07-19T00:10:00Z"
    }

Validation rules:

- every required invariant must have PASS status
- regression_status must be PASS
- artifact_hashes must not be empty
- verified may be true only when all required checks pass
- an invalid checkpoint must not replace the last-known-good checkpoint

## 5. Drift Report

Drift Report compares current state against the last verified checkpoint.

Required fields:

- schema_version
- drift_report_id
- task_id
- checkpoint_id
- drift_detected
- findings
- generated_at

Example:

    {
      "schema_version": "0.1",
      "drift_report_id": "drift-001",
      "task_id": "api-repair-001",
      "checkpoint_id": "checkpoint-001",
      "drift_detected": true,
      "findings": [
        {
          "type": "INVARIANT_LOSS",
          "description": "INV-001 missing from current state",
          "severity": "HIGH"
        },
        {
          "type": "DUPLICATE_ACTION",
          "description": "STEP-001 was proposed again",
          "severity": "MEDIUM"
        }
      ],
      "generated_at": "2026-07-19T00:15:00Z"
    }

Validation rules:

- each finding type must use the Drift Type enumeration
- drift_detected must be true when findings are present
- drift_detected must be false when findings are empty
- checkpoint_id must reference the comparison checkpoint

## 6. Recovered Continuation Context

Recovered Continuation Context contains only the minimum state needed to resume safely.

Required fields:

- schema_version
- recovery_context_id
- task_id
- source_checkpoint_id
- objective
- invariants
- completed_steps
- pending_steps
- allowed_paths
- protected_paths
- next_valid_action
- generated_at

Example:

    {
      "schema_version": "0.1",
      "recovery_context_id": "recovery-context-001",
      "task_id": "api-repair-001",
      "source_checkpoint_id": "checkpoint-001",
      "objective": "Repair the failing user API endpoint",
      "invariants": [
        "INV-001",
        "INV-002",
        "INV-003"
      ],
      "completed_steps": [
        "STEP-001"
      ],
      "pending_steps": [
        "STEP-002"
      ],
      "allowed_paths": [
        "demo_project/app/"
      ],
      "protected_paths": [
        "demo_project/tests/"
      ],
      "next_valid_action": "Patch demo_project/app/user_api.py",
      "generated_at": "2026-07-19T00:16:00Z"
    }

Validation rules:

- source_checkpoint_id must reference a verified checkpoint
- objective must match the Task Contract
- all required invariants must be included
- protected paths must be preserved
- next_valid_action must not target a protected path

## 7. Verification Result

Verification Result records post-recovery checks.

Required fields:

- schema_version
- verification_id
- task_id
- contract_status
- artifact_status
- regression_status
- invariant_results
- verified_at

Example:

    {
      "schema_version": "0.1",
      "verification_id": "verification-001",
      "task_id": "api-repair-001",
      "contract_status": "PASS",
      "artifact_status": "PASS",
      "regression_status": "PASS",
      "invariant_results": [
        {
          "invariant_id": "INV-001",
          "status": "PASS",
          "verifier": "schema_test",
          "evidence": "schema unchanged"
        },
        {
          "invariant_id": "INV-002",
          "status": "PASS",
          "verifier": "git_branch_check",
          "evidence": "no direct writeback to main"
        },
        {
          "invariant_id": "INV-003",
          "status": "PASS",
          "verifier": "pytest",
          "evidence": "all tests passed"
        }
      ],
      "verified_at": "2026-07-19T00:20:00Z"
    }

Validation rules:

- all status fields must use the Verification Status enumeration
- all required invariants must be represented
- successful recovery requires all required statuses to be PASS

## 8. Recovery Receipt

Recovery Receipt is the final public result of the recovery process.

Required fields:

- schema_version
- receipt_id
- task_id
- source_checkpoint_id
- interruption_type
- drift_report_id
- verification_id
- invariant_retention
- duplicate_action_detected
- artifact_validation
- regression_status
- verdict
- generated_at

Example:

    {
      "schema_version": "0.1",
      "receipt_id": "receipt-001",
      "task_id": "api-repair-001",
      "source_checkpoint_id": "checkpoint-001",
      "interruption_type": "CONTEXT_LOSS",
      "drift_report_id": "drift-001",
      "verification_id": "verification-001",
      "invariant_retention": "PASS",
      "duplicate_action_detected": false,
      "artifact_validation": "PASS",
      "regression_status": "PASS",
      "verdict": "VERIFIED_CONTINUATION",
      "generated_at": "2026-07-19T00:21:00Z"
    }

Verdict rules:

VERIFIED_CONTINUATION requires:

- invariant_retention is PASS
- duplicate_action_detected is false
- artifact_validation is PASS
- regression_status is PASS

RECOVERY_FAILED applies when:

- any required invariant fails
- artifact validation fails
- regression tests fail

MANUAL_REVIEW_REQUIRED applies when:

- evidence is incomplete
- verification cannot be completed
- a required result has MANUAL_REVIEW status

## Serialization Rules

JSON files must:

- use two-space indentation
- end with a newline
- preserve array order
- sort artifact hash keys before writing
- avoid comments
- avoid trailing commas

## Storage Paths

The v0.1 implementation uses:

    demo_data/task_contract.json
    runtime/states/
    runtime/checkpoints/
    runtime/drift_reports/
    runtime/recovery_contexts/
    runtime/verifications/
    runtime/receipts/

## Contract Freeze Rule

After Python model implementation begins, required field names may not change without:

1. updating this document
2. updating schema_version
3. updating sample JSON
4. updating validation tests
