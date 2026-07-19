# Vera Continuity Project Scope v0.1

## Project Name

Vera Continuity

## Public Title

Verified State Recovery for Long-Running Codex Agents

## One-Sentence Definition

Vera Continuity restores and verifies operational task state after context loss, interruption, or session restart.

## Problem

Long-running coding agents may lose critical task state after:

- context truncation
- session restart
- tool interruption
- model handoff
- partial state corruption

After interruption, an agent may:

- forget task invariants
- repeat completed actions
- continue from an invalid state
- modify protected files
- violate the original task contract
- incorrectly declare success

Conversation memory alone does not prove that the recovered execution state is valid.

## Public Solution

Vera Continuity creates a verified operational-state recovery loop:

1. define a task contract
2. capture operational state
3. verify invariants
4. save a verified checkpoint
5. simulate context interruption
6. detect state drift
7. reconstruct minimum continuation context
8. continue the task
9. verify the recovered execution
10. generate a recovery receipt

## Demo Scenario

The demo uses one fixed task:

Repair a failing user API endpoint without changing the public response schema.

The task includes three invariants:

- public response schema must not change
- direct writeback to main is prohibited
- all regression tests must pass

The demo compares:

### Baseline

An interrupted agent continues without verified state recovery.

Expected failure signals:

- invariant loss
- duplicate action
- invalid file modification
- regression failure

### Vera Continuity

The interrupted agent continues from the last verified checkpoint.

Expected result:

- all invariants retained
- no duplicate action
- protected files unchanged
- regression tests pass
- verdict is VERIFIED_CONTINUATION

## Required v0.1 Components

The project must include:

- Task Contract
- Operational State
- Verified Checkpoint
- Drift Report
- Recovered Continuation Context
- Verification Result
- Recovery Receipt
- Baseline runner
- Continuity runner
- minimal Codex adapter
- Git-state adapter
- test adapter
- JSON storage

## Required Commands

The following commands must work:

    python3 scripts/run_baseline.py
    python3 scripts/run_continuity.py

## Required Output

Baseline output must report:

- invariant retention result
- duplicate-action result
- regression-test result

Vera Continuity output must report:

- checkpoint used
- drift detected
- reconstructed next action
- invariant verification result
- regression-test result
- final recovery verdict

## Public Boundary

This public project may expose:

- task contracts
- checkpoint structures
- drift categories
- reconstruction flow
- verification results
- recovery receipts
- public demo code

This public project must not expose:

- Vera private core
- core-anchor mechanisms
- safety-layer calibration logic
- P01-P04 confidential materials
- private evidence archives
- stock-analysis logic
- non-public correction functions
- claims of access to internal OpenAI systems

## Fixed Technical Constraints

- Codex cannot modify the task contract.
- Codex cannot modify invariants.
- Codex cannot approve its own checkpoint.
- Codex cannot declare recovery success.
- The verifier owns the final verdict.
- Checkpoints must be bound to artifact hashes.
- Failed checkpoints must not replace the last valid checkpoint.
- Recovery must use minimum required continuation context.
- Baseline and continuity runs must use the same task and test set.

## Explicit Non-Goals

The v0.1 project does not implement:

- multi-agent consensus
- vector databases
- user accounts
- cloud permission management
- concurrent tasks
- automatic model switching
- production deployment
- complex dashboards
- full audit-ledger infrastructure
- enterprise access control
- full Vera architecture

## Change-Control Rule

No new feature may enter the v0.1 build unless it directly improves one of these demo outcomes:

- invariant retention
- drift detection
- state reconstruction
- recovery verification
- evidence clarity

All other ideas must be recorded in:

    docs/AFTER_BUILD_WEEK.md

## Definition of Done

The v0.1 build is complete when:

1. the baseline run demonstrates a reproducible failure
2. the continuity run recovers from the same interruption
3. all three invariants are verified
4. regression tests pass
5. a recovery receipt is generated
6. the comparison is understandable within two minutes
