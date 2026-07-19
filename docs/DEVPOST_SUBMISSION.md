# Devpost Submission Copy

## Project title

Vera Continuity: Verified AI Continuation Engine

## Category

Developer Tools

## One-line pitch

Most AI agents remember where they stopped. Vera Continuity verifies whether
they should continue before allowing them to resume.

## Short description

Vera Continuity is a fail-closed continuation engine for interrupted AI-agent
workflows. It compares saved operational state with an explicit task contract,
detects drift, repairs only an isolated candidate, independently re-verifies the
candidate, and commits a checkpoint and receipt only when continuation is safe.

## Inspiration

Long-running coding agents are increasingly capable, but interruptions and
context loss create a subtle reliability problem. Restoring the latest memory or
checkpoint does not prove that the objective, invariants, completed steps, or
next action remain valid. We wanted continuation to be earned by verification,
not assumed from recency.

## What it does

Vera Continuity models a task contract and operational state, then checks four
forms of drift: objective drift, missing invariants, protected-path violations,
and completed/pending step conflicts. Repairable findings produce deterministic
operations applied to a candidate copy. Six independent checks decide whether
the candidate can be committed. Verified states receive a SHA-256-linked
checkpoint and receipt; rejected candidates roll back; unresolved cases stop.

The bundled demo catches an unsafe instruction to delete a protected test and
replaces it with an allowed inspection of the application implementation. The
resume gate opens, but the CLI deliberately does not execute the returned next
action.

## How we built it

The project uses Python 3.10+ and only the standard library. Frozen dataclasses
represent contracts, states, findings, plans, execution results, verification
results, checkpoints, receipts, and rollback records. Persistence uses one
locked JSON bundle written through a same-directory temporary file and atomic
`os.replace`. The CLI provides human-readable and JSON output.

Human decisions defined the problem, product scope, invariants, protected paths,
candidate-only repair rule, and fail-closed outcomes. Codex with GPT-5.6
accelerated implementation, test generation, integration, and review. Each
module was compiled, executed, regression-tested, and accepted in its own dated
commit. A Codex review also caught a receipt serialization mismatch before the
storage layer shipped.

## Challenges

The central challenge was preventing a repair system from becoming a second
source of unsafe mutation. We solved this by keeping the source immutable,
restricting repairable fields, accounting for every operation, detecting
undeclared candidate changes, and refusing to persist a finalization bundle when
artifact links or digests disagree.

## Accomplishments

- Complete detect → plan → repair → verify → commit/rollback loop
- Deterministic repair plans and decision traces
- Candidate-only atomic execution
- Independent six-check verifier
- Integrity-linked checkpoint and receipt
- Fail-closed rollback and unresolved-stop paths
- Atomic, idempotent JSON persistence
- Runnable CLI with JSON output
- 77 regression, adversarial, CLI, and release-readiness tests
- No third-party dependencies

## What we learned

Reliable continuation is not primarily a memory problem. It is a state-validity
problem. Explicit contracts, immutable sources, independent verification, and
auditable finalization make a resumed workflow much easier to trust and debug.

## What's next

Future versions can connect the verified resume gate to Codex and other agent
runtimes, add signed receipts, and support policy adapters for repository,
testing, and deployment environments. The core boundary will remain unchanged:
verification decides whether continuation is allowed; it never silently performs
the next action.

## Testing instructions

Supported platforms: macOS and Linux with Python 3.10 or newer.

```bash
python3 -m app.cli demo --store /tmp/vera-continuity-demo.json
python3 -m app.cli inspect --store /tmp/vera-continuity-demo.json
python3 -m unittest discover -s tests -v
```

No installation or external service account is required.
