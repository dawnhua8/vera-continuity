# Vera Continuity Architecture v0.1

## Purpose

Vera Continuity restores verified operational state for long-running Codex tasks after context loss, interruption, or session restart.

It restores:

- objective
- invariants
- confirmed decisions
- completed steps
- pending steps
- artifact state
- test state
- next valid action

## Public Boundary

Included:

- Task Contract
- Operational State
- Verified Checkpoint
- Drift Detection
- State Reconstruction
- Verification
- Recovery Receipt
- Codex Adapter

Excluded:

- Vera private core
- core-anchor mechanisms
- safety-layer calibration
- P01-P04 materials
- stock-analysis functions
- private evidence archives
- internal OpenAI mechanism assumptions

## Core Flow

Task Contract
-> Codex Execution
-> Capture Operational State
-> Verify Invariants
-> Create Verified Checkpoint
-> Simulate Context Interruption
-> Detect Drift
-> Reconstruct Minimal Continuation Context
-> Continue Codex Task
-> Verify Recovery
-> Generate Recovery Receipt

## Core Components

### Capture

Creates an Operational State from:

- task contract
- Codex output
- git state
- test result

### Checkpoint

Creates a checkpoint only when required invariant checks pass.

Invalid checkpoints are rejected, and the last-known-good checkpoint is retained.

### Drift Detection

The initial version detects:

- objective drift
- invariant loss
- duplicate action
- artifact mismatch

### Reconstruction

Produces the minimum continuation context required to resume the task.

It does not replay the complete conversation.

### Verification

Performs:

- contract verification
- artifact verification
- regression verification

Codex cannot approve its own recovery.

### Receipt

Produces one of:

- VERIFIED_CONTINUATION
- RECOVERY_FAILED
- MANUAL_REVIEW_REQUIRED

## Control Separation

Codex may:

- inspect the bug
- propose changes
- generate a patch
- continue from recovered state

Codex may not:

- modify the task contract
- modify invariants
- approve checkpoints
- declare recovery success
- change verifier verdicts
- write directly to main

The verifier owns the final decision.

## v0.1 Scope Exclusions

The initial version does not implement:

- multi-agent consensus
- vector databases
- user accounts
- cloud permission management
- concurrent task orchestration
- automatic model switching
- complex UI
- automatic deployment
- production-grade security

## Demo Success Criteria

The system must support:

    python3 scripts/run_baseline.py
    python3 scripts/run_continuity.py

Expected comparison:

Baseline:

- invariant retention fails
- duplicate action may occur
- regression tests fail

Vera Continuity:

- all invariants retained
- no duplicate action
- regression tests pass
- final verdict is VERIFIED_CONTINUATION
