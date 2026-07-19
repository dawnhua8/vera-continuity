# Vera Continuity Architecture v0.1.1

This document describes the architecture implemented by the public repository.
The serialized schema version remains `0.1`.

## Design principle

A saved state is not trusted merely because it is the latest state. Vera
Continuity compares it with an immutable task contract, repairs only a candidate
copy, independently verifies the result, and opens the resume gate only after
finalization evidence passes integrity checks.

## System flow

```mermaid
flowchart TD
    A[Task contract and saved state] --> B[Detect drift]
    B --> C[Build repair plan]
    C --> D[Apply to candidate copy]
    D --> E[Independent verification]
    E --> F{Recovery outcome}
    F -->|VERIFIED| G[Commit checkpoint and receipt]
    F -->|REJECTED| H[Rollback]
    F -->|UNRESOLVED| I[Stop]
    G --> J[Resume gate open]
    H --> K[Resume gate closed]
    I --> K
```

The engine returns the verified next action but never executes it.

## Component map

| Component | Canonical module | Responsibility |
|---|---|---|
| Task Contract | `app/models/task_contract.py` | Objective, invariants, allowed paths, protected paths |
| Operational State | `app/models/operational_state.py` | Saved task state and next action |
| Drift Detector | `app/core/drift_detector.py` | Deterministic drift findings and severity |
| Repair Planner | `app/core/repair_planner.py` | Declarative, deterministic repair operations |
| Repair Executor | `app/core/repair_executor.py` | Atomic candidate-only application |
| Verifier | `app/core/verifier.py` | Independent checks, verdict, and decision trace |
| Recovery Engine | `app/core/recovery_engine.py` | Phase orchestration and resume outcome |
| Recovery Finalizer | `app/core/recovery_finalizer.py` | Commit, rollback, or stop |
| Recovery Artifacts | `app/models/recovery_artifacts.py` | Checkpoint, receipt, rollback, SHA-256 linkage |
| JSON Store | `app/storage/json_store.py` | Locked, atomic durable bundle |
| CLI | `app/cli.py` | `demo`, `recover`, and `inspect` interfaces |

## Detection

The detector emits findings in a fixed order:

1. `objective_drift`
2. `missing_invariant`
3. `protected_path_violation`
4. `state_step_conflict`

Objective drift is unrepairable. The remaining categories can be repaired only
when the planner has sufficient declared evidence and, for an unsafe next
action, a caller-supplied safe replacement.

## Planning and candidate execution

The planner emits `set`, `append`, `remove`, or `replace` operations against a
small allowlist of operational-state fields. It never targets the task contract
or objective.

The executor deep-copies the serialized source state, applies all operations to
that candidate, validates the complete candidate, and returns it only if the
whole operation set succeeds. A failure rejects the candidate without mutating
the source.

## Independent verification

The verifier checks:

- source integrity
- operation accounting
- contract compatibility
- continuation safety
- declared repair scope
- drift closure

It also preserves both the original decision and the candidate decision. Any
undeclared mutation, unsafe path, unresolved drift, source change, or operation
count mismatch prevents a verified result.

## Recovery and finalization

The recovery engine produces one of:

- `VERIFIED`: a continuation state is eligible for finalization
- `REJECTED`: a candidate existed but failed verification
- `UNRESOLVED`: a safe repair could not be constructed

The finalizer maps those outcomes to:

- `COMMITTED`: create a Verified Checkpoint and Verification Receipt
- `ROLLED_BACK`: restore the source state and record a Rollback Record
- `STOPPED`: preserve the source state without resumable artifacts

Only an integrity-valid `COMMITTED` result may open the resume gate.

## Integrity and persistence

The checkpoint stores a SHA-256 digest of canonical JSON for the complete
verified Operational State. The receipt stores the same digest and links the
run, source state, committed state, checkpoint, verification evidence, and
decision trace. A mismatch closes the gate.

The JSON Store keeps active state, checkpoints, receipts, rollbacks, generation,
and finalization events in one bundle. It uses a file lock, writes and flushes a
same-directory temporary file, and replaces the bundle with one atomic
`os.replace`. Generation checks reject conflicting writers; repeated identical
finalizations are idempotent.

## Runtime boundary

The default durable bundle is:

```text
.vera-continuity/recovery.json
```

Callers may override it with `--store`. Runtime output is not committed to the
repository.

## Supported environment

- Python 3.10 or newer
- macOS or Linux
- Python standard library only

The public implementation is a runnable developer tool, not a production
authorization service or an executor for the returned action.
