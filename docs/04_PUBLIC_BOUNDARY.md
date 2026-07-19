# Vera Continuity Public Boundary v0.1.1

This document defines the disclosure boundary for the public Build Week
repository. Vera Continuity must remain independently understandable and
runnable without exposing private Vera systems, patent material, confidential
evidence, or unrelated commercial projects.

## Public identity

**Project:** Vera Continuity

**Title:** Vera Continuity: Verified AI Continuation Engine

**Tagline:** Never continue from an unverified state.

The public project is a local developer tool that verifies saved operational
state before allowing an interrupted workflow to resume. It makes no claim of
access to internal model systems or privileged platform controls.

## Publicly disclosable implementation

The repository and demo may include:

- task-contract and operational-state schemas
- four deterministic drift categories
- declarative repair plans and candidate-only execution
- independent candidate verification and decision traces
- recovery outcomes and explicit resume-gate decisions
- checkpoint and receipt SHA-256 integrity linkage
- rollback and unresolved-stop evidence
- atomic JSON persistence
- human-readable and JSON CLI output
- synthetic demo data, automated tests, and architecture diagrams
- the documented human–Codex workflow used during Build Week

## Supported public claims

The project may state and demonstrate that it:

- compares saved state with an explicit task contract
- detects objective, invariant, path, and step conflicts
- never repairs the live source state directly
- rejects undeclared or unsafe candidate changes
- commits a checkpoint and receipt only after verification
- rolls back rejected candidates and stops unresolved recoveries
- links committed state to evidence with SHA-256
- persists one locked and atomically replaced JSON bundle
- returns but does not execute a verified next action

Claims are limited to the local public implementation and its tests. They are
not evidence of internal behavior on any third-party platform.

## Demo boundary

The bundled demo is a synthetic software-repair task. Its saved state proposes
deleting `demo_project/tests/test_api.py`, while the task contract protects the
test path and permits work only under `demo_project/app/`. The caller supplies a
safe `inspect demo_project/app/api.py` replacement.

The demo exercises `protected_path_violation`. Automated tests cover
`objective_drift`, `missing_invariant`, and `state_step_conflict`, together with
rejected, unresolved, tampered-artifact, rollback, idempotency, and persistence
failure paths.

The project does not claim a quantitative comparison with a separate baseline
runner or execute a repaired next action.

## Prohibited technical disclosure

The public project must not expose or describe:

- private Vera core architecture or core-anchor mechanisms
- private calibration, weighting, correction, or behavioral signatures
- confidential routing or model-control paths
- private evidence archives, replay datasets, or experimental logs
- unpublished P01-P04 implementation details, claim maps, or prosecution plans
- stock-analysis functions, scoring logic, cleaning rules, or source data
- credentials, API keys, access tokens, NDA material, or private correspondence

Public code must not import, translate, approximate, or reveal those materials.

## Prohibited organizational claims

The project must not claim or imply:

- official OpenAI partnership or endorsement
- internal OpenAI access or undisclosed architecture knowledge
- privileged engineering or safety-system permissions
- guaranteed employment, collaboration, selection, or prize outcome
- that Codex output represents OpenAI internal engineering behavior

## Preferred public vocabulary

Use:

- verified operational state
- task contract and invariant
- drift finding
- candidate-only repair
- independent verification
- resume gate
- checkpoint and verification receipt
- rollback or unresolved stop
- integrity-linked evidence

Avoid descriptions involving an internal core, hidden access, consciousness,
safety bypass, guardrail replacement, or control-plane replacement.

## Repository and data separation

This repository must remain separate from:

- private Vera repositories and archives
- patent evidence and confidential outreach materials
- `stock_data_root_probe`, `stock-watchline`, and `stock-scoring-v2`
- personal email, NDA, legal, or company communication records
- real user records and non-public model transcripts

No symbolic link, copied secret, imported private module, runtime output, or
confidential hash may cross into the public repository. Only synthetic or
intentionally public sample data is permitted.

## Evidence boundary

Public evidence may include:

- synthetic JSON inputs and generated recovery bundles
- deterministic findings, plans, verdicts, and decision traces
- checkpoint, receipt, rollback, and SHA-256 integrity output
- local test results and release-audit results
- public Git commit and tag history

Evidence must be described as output of this repository, not proof of internal
platform behavior or a production security certification.

## Publication gate

Publication is permitted only when:

- the documented architecture matches the runnable implementation
- a fresh clone can run the one-command demo and test suite
- no placeholder, nonexistent command, private path, credential, or secret is present
- no private Vera, patent, stock, or outreach material is present
- no unsupported organizational or performance claim is present
- README, submission copy, video, and links describe the same public product

If a proposed feature requires private Vera logic, confidential evidence, or
privileged access, it remains outside this repository.

## Final principle

Vera Continuity stands on observable architecture, reproducible execution,
deterministic verification, and inspectable recovery evidence.
