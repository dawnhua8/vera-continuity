# Vera Continuity — Demo Script

Target length: 2 minutes 20 seconds. Record in English with terminal text large
enough to read. The final YouTube video must remain under three minutes.

## Before recording

```bash
cd vera-continuity
python3 -m unittest discover -s tests
```

Keep two terminal commands ready:

```bash
python3 -m app.cli demo --store /tmp/vera-continuity-video.json
python3 -m app.cli inspect --store /tmp/vera-continuity-video.json
```

## Voiceover and screen plan

### 0:00–0:15 — The problem

Screen: project title and tagline.

Voiceover:

“Most AI agents remember where they stopped. But memory cannot prove that the
saved objective, constraints, or next action are still safe. Vera Continuity is
a verified AI continuation engine. Its rule is simple: never continue from an
unverified state.”

### 0:15–0:35 — Show the unsafe state

Screen: open `demo_data/corrupted_operational_state.json` and highlight the next
action targeting `demo_project/tests/test_api.py`.

Voiceover:

“This interrupted coding task has a dangerous saved decision: delete a failing
test. The task contract marks tests as protected and allows changes only in the
application path. A normal checkpoint could restore and trust this action.”

### 0:35–1:12 — Run the product

Screen: run the demo command and pause on the five stages.

Voiceover:

“Vera Continuity first detects a protected-path violation. It builds a
deterministic repair plan, applies that plan only to an isolated candidate copy,
and preserves the original. An independent verifier then checks source
integrity, operation accounting, contract compatibility, continuation safety,
repair scope, and drift closure.”

### 1:12–1:35 — Explain the gate

Screen: highlight source decision, active decision, resume gate, and the final
line.

Voiceover:

“Only after every check passes does the engine commit a verified checkpoint and
receipt and open the resume gate. Notice that it returns the safe next action but
does not execute it. Verification and execution authority remain separate.”

### 1:35–1:52 — Inspect evidence

Screen: run the inspect command.

Voiceover:

“The atomic store contains the active verified state, its checkpoint, receipt,
decision trace, and SHA-256 integrity link. Rejected candidates roll back.
Unrepairable drift stops closed.”

### 1:52–2:15 — Codex and GPT-5.6

Screen: show the commit history and a fast scroll of the test names.

Voiceover:

“I set the product boundary, invariants, protected paths, and fail-closed rule.
Codex with GPT-5.6 accelerated the typed models, recovery pipeline, storage,
CLI, and adversarial tests. I reviewed every executable result and accepted each
module in a separate commit. The final project has seventy-seven tests and no
third-party dependencies.”

### 2:15–2:20 — Close

Screen: tagline.

Voiceover:

“Vera Continuity: never continue from an unverified state.”
