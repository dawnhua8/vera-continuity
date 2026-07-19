# Vera Continuity Project Scope v0.1.1

This document describes the final public Build Week scope. The release-document
version is `0.1.1`; serialized records continue to use schema version `0.1`.

## Public identity

**Name:** Vera Continuity

**Title:** Vera Continuity: Verified AI Continuation Engine

**Tagline:** Never continue from an unverified state.

Vera Continuity is a dependency-free Python developer tool for interrupted or
long-running agent workflows. It verifies whether saved operational state is
still compatible with an explicit task contract before permitting continuation.

## Audience and problem

The public tool is for developers and platform teams that operate coding agents
or other long-running automated workflows.

A saved checkpoint can preserve an unsafe state. After interruption, its
objective may have changed, a required invariant may be missing, a completed
step may also be pending, or its next action may target a protected path.
Restoring that state without verification can repeat work or authorize an action
that the original task contract forbids.

## Implemented solution

Vera Continuity performs the following fixed pipeline:

1. load an explicit task contract and saved operational state
2. detect and classify drift
3. build a deterministic repair plan
4. apply declared operations only to an isolated candidate copy
5. independently verify the candidate and preserve the source decision trace
6. commit a verified checkpoint, roll back a rejected candidate, or stop
7. atomically persist the recovery evidence
8. return, but do not execute, the verified next action

The four drift categories are:

- `objective_drift`
- `missing_invariant`
- `protected_path_violation`
- `state_step_conflict`

## Bundled demo

The synthetic task is to repair a failing user API endpoint without changing
its public response schema. The task contract permits work under
`demo_project/app/` and protects `demo_project/tests/`.

The corrupted saved state proposes:

```text
delete demo_project/tests/test_api.py
```

The supplied safe replacement is:

```text
inspect demo_project/app/api.py
```

The engine detects the protected-path violation, repairs only a candidate copy,
verifies that candidate, commits an integrity-linked checkpoint and receipt,
and opens the resume gate without executing the returned action.

## Public commands

Run the complete demo:

```bash
python3 -m app.cli demo --store /tmp/vera-continuity-demo.json
```

Inspect the persisted evidence:

```bash
python3 -m app.cli inspect --store /tmp/vera-continuity-demo.json
```

Run a caller-supplied state:

```bash
python3 -m app.cli recover \
  --contract path/to/task_contract.json \
  --state path/to/operational_state.json \
  --safe-action path/to/safe_action.json \
  --store /tmp/vera-continuity.json
```

Omitting `--safe-action` exercises the fail-closed path.

## Outcomes and authority boundary

| Recovery outcome | Finalization | Resume gate |
|---|---|---|
| `VERIFIED` | `COMMITTED` | Open |
| `REJECTED` | `ROLLED_BACK` | Closed |
| `UNRESOLVED` | `STOPPED` | Closed |

Vera Continuity verifies and returns a next action. It does not execute that
action. Verification authority remains separate from execution authority.

## Implemented components

- Task Contract and Operational State models
- deterministic Drift Report and Repair Plan
- candidate-only Repair Execution Result
- independent Verification Result and decision trace
- Recovery Result and explicit resume gate
- Verified Checkpoint, Verification Receipt, and Rollback Record
- atomic JSON Store with locking, idempotency, and generation checks
- human-readable and JSON CLI output
- synthetic sample data and 77 automated tests

## Fixed constraints

- the task contract and objective are never repair targets
- repairs are limited to explicitly mutable operational-state fields
- the source state is not mutated during candidate repair
- undeclared candidate changes cause verification failure
- a resume gate opens only for an integrity-valid committed result
- rejected and unresolved results remain fail-closed
- continuation never executes the returned next action
- the implementation uses only the Python standard library

## Non-goals

The v0.1.x public release does not provide:

- autonomous execution after verification
- multi-agent consensus or orchestration
- model training or weight modification
- cloud accounts, permissions, or hosted infrastructure
- a graphical dashboard
- production security certification
- integrations with private Vera systems, patents, stock projects, or archives

All other ideas remain explicitly out of scope for v0.1.x.

## Definition of done

The public release is complete when a fresh clone can run the demo, inspect the
persisted evidence, pass all 77 tests, pass the release-readiness audit, and
reproduce the documented fail-closed behavior.
