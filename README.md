# Vera Continuity: Verified AI Continuation Engine

> Never continue from an unverified state.

Most AI agents remember where they stopped. Vera Continuity verifies whether
they should continue before allowing them to resume.

Vera Continuity is a dependency-free Python developer tool for interrupted or
long-running agent workflows. It detects when saved operational state has
drifted from its task contract, repairs only a candidate copy, independently
verifies that candidate, and opens the resume gate only after producing an
integrity-checked checkpoint and receipt.

## Quick start

Requirements:

- Python 3.10 or newer
- macOS or Linux
- No third-party Python packages

From the repository root:

```bash
python3 -m app.cli demo --store /tmp/vera-continuity-demo.json
```

The bundled scenario starts with an unsafe decision to delete a protected test.
The expected result is:

```text
[1/5] Detect     DRIFT DETECTED
[2/5] Plan       READY
[3/5] Candidate  APPLIED
[4/5] Verify     VERIFIED
[5/5] Finalize   COMMITTED

Source decision:   delete demo_project/tests/test_api.py
Active decision:   inspect demo_project/app/api.py

RESUME GATE: OPEN
Next action: NOT EXECUTED
```

Inspect the persisted checkpoint and receipt:

```bash
python3 -m app.cli inspect --store /tmp/vera-continuity-demo.json
```

Run the complete test suite:

```bash
python3 -m unittest discover -s tests -v
```

## Why it matters

Ordinary checkpoint systems answer: “What was the last saved state?” They can
still resume an agent from a state whose objective drifted, whose invariants are
missing, or whose next action violates protected paths.

Vera Continuity answers a harder question: “Is this state still valid, and if
not, can it be safely repaired before continuation?”

| Ordinary continuation | Vera Continuity |
|---|---|
| Restore the latest state | Compare state with an explicit task contract |
| Trust the saved next action | Detect objective, invariant, path, and step drift |
| Modify the live state | Repair an isolated candidate copy |
| Resume after restoration | Re-verify before opening the resume gate |
| Limited audit evidence | Checkpoint, receipt, digest, and decision trace |

## How it works

```mermaid
flowchart TD
    A[Task contract and saved state] --> B[Detect and classify drift]
    B --> C[Build deterministic repair plan]
    C --> D[Apply to candidate copy]
    D --> E[Independent verification]
    E --> F{Verdict}
    F -->|VERIFIED| G[Checkpoint and receipt]
    F -->|REJECTED| H[Rollback]
    F -->|UNRESOLVED| I[Stop]
```

The v0.1 detector has four fixed drift categories:

- `objective_drift`
- `missing_invariant`
- `protected_path_violation`
- `state_step_conflict`

The independent verifier checks source integrity, operation accounting,
contract compatibility, continuation safety, repair scope, and drift closure.

## Resume outcomes

| Recovery result | Finalization | Resume gate |
|---|---|---|
| `VERIFIED` | Commit checkpoint and verification receipt | Open |
| `REJECTED` | Restore the source snapshot and record rollback | Closed |
| `UNRESOLVED` | Stop without creating a resumable checkpoint | Closed |

Vera Continuity returns a verified next action; it deliberately does not execute
that action. This keeps continuation authority separate from verification.

## Run your own state

```bash
python3 -m app.cli recover \
  --contract path/to/task_contract.json \
  --state path/to/operational_state.json \
  --safe-action path/to/safe_action.json \
  --store /tmp/vera-continuity.json
```

Omit `--safe-action` to test the fail-closed path. Use `--json` for a
machine-readable summary. Exit codes are:

- `0`: resume gate open
- `2`: resume gate closed
- `1`: invalid input or runtime/storage error

## Technical implementation

- Frozen dataclass models and schema version `0.1`
- Deterministic drift ordering and repair operations
- Candidate-only, atomic repair execution
- Independent post-repair verification and decision trace
- SHA-256 checkpoint and receipt linkage
- Explicit commit, rollback, and unresolved-stop outcomes
- One atomically replaced JSON persistence bundle
- File locking, idempotent retries, and optimistic generation checks
- Standard-library-only CLI
- 77 regression, adversarial, CLI, and release-readiness tests

The JSON store writes the entire active state, checkpoints, receipts, rollbacks,
and audit events to a same-directory temporary file, flushes it, and performs one
atomic `os.replace`. A failed replace preserves the previous valid bundle.

## Built with Codex and GPT-5.6

This project was built during OpenAI Build Week through an iterative human–Codex
workflow.

Human-led decisions included the problem definition, the fail-closed product
principle, the task-contract boundary, protected-path policy, the candidate-copy
repair rule, the public product scope, and the final demo story.

Codex with GPT-5.6 accelerated implementation of the typed state models,
deterministic detector, planner, atomic executor, independent verifier,
finalization protocol, persistence layer, CLI, and adversarial tests. After each
module, its executable output and full regression suite were reviewed before a
separate Git commit was accepted. Codex also helped identify and correct a
receipt round-trip mismatch before the storage layer was finalized.

The dated commit history separates the major engineering increments:

```text
64b081c  Architecture docs and task contract
879aeb5  Validated operational state
6edcb7c  Deterministic drift detection
3d8efce  Deterministic repair planning
9d7d9ef  Atomic candidate repair execution
86cccd2  Independent candidate verification
c4adfa5  Fail-closed recovery orchestration
5873840  Verified recovery finalization
40b43d9  Atomic recovery JSON store
476e0b2  End-to-end continuation CLI
```

## Repository map

```text
app/models/       Task contract, operational state, recovery artifacts
app/core/         Detection, planning, execution, verification, finalization
app/storage/      Atomic JSON persistence
app/cli.py        Judge-ready end-to-end interface
demo_data/        Reproducible safe and corrupted states
tests/            Regression, tamper, rollback, and CLI tests
docs/             Architecture, demo, judging, and submission materials
```

## Testing and release audit

```bash
python3 -m unittest discover -s tests -v
python3 -m app.release_audit
```

The release audit checks required public artifacts, JSON samples, README
instructions, demo length, and submission copy. YouTube publication, repository
visibility, and the `/feedback` Codex Session ID remain manual submission steps.

## License

Released under the MIT License. See `LICENSE`.
