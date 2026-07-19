from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AuditCheck:
    name: str
    passed: bool
    detail: str


REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "app/cli.py",
    "app/core/recovery_engine.py",
    "app/core/recovery_finalizer.py",
    "app/storage/json_store.py",
    "demo_data/task_contract.json",
    "demo_data/corrupted_operational_state.json",
    "demo_data/safe_action.json",
    "docs/02_ARCHITECTURE.md",
    "docs/04_PUBLIC_BOUNDARY.md",
    "docs/DEMO_SCRIPT.md",
    "docs/DEVPOST_SUBMISSION.md",
    "docs/SUBMISSION_CHECKLIST.md",
)

README_PHRASES = (
    "Vera Continuity: Verified AI Continuation Engine",
    "Never continue from an unverified state.",
    "## Quick start",
    "## How it works",
    "## Built with Codex and GPT-5.6",
    "## Testing and release audit",
    "macOS or Linux",
    "python3 -m app.cli demo",
)

MANUAL_ITEMS = (
    "Public YouTube video under three minutes with audio",
    "Repository URL and private-repository judge access if applicable",
    "/feedback Codex Session ID in the Devpost form",
    "Signed-out verification of every submitted link",
)


def _file_checks(root: Path) -> list[AuditCheck]:
    checks: list[AuditCheck] = []
    missing = [
        path
        for path in REQUIRED_FILES
        if not (root / path).is_file() or (root / path).stat().st_size == 0
    ]
    checks.append(
        AuditCheck(
            name="required_files",
            passed=not missing,
            detail=("all required files present" if not missing else ", ".join(missing)),
        )
    )
    return checks


def _readme_checks(root: Path) -> list[AuditCheck]:
    path = root / "README.md"
    if not path.is_file():
        return [AuditCheck("readme_content", False, "README.md is missing")]
    text = path.read_text(encoding="utf-8")
    missing = [phrase for phrase in README_PHRASES if phrase not in text]
    placeholders = [token for token in ("TODO", "TBD", "<repo-url>") if token in text]
    return [
        AuditCheck(
            "readme_content",
            not missing,
            "required README sections present" if not missing else "missing: " + ", ".join(missing),
        ),
        AuditCheck(
            "readme_placeholders",
            not placeholders,
            "no release placeholders" if not placeholders else "found: " + ", ".join(placeholders),
        ),
    ]


def _sample_checks(root: Path) -> list[AuditCheck]:
    try:
        contract = TaskContract.load_json(root / "demo_data/task_contract.json")
        state = OperationalState.load_json(
            root / "demo_data/corrupted_operational_state.json"
        )
        with (root / "demo_data/safe_action.json").open(
            "r", encoding="utf-8"
        ) as handle:
            action = NextValidAction.from_dict(json.load(handle))
        errors: list[str] = []
        if contract.task_id != state.task_id:
            errors.append("contract/state task_id mismatch")
        if action.path == state.next_valid_action.path:
            errors.append("safe action does not change the corrupted path")
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return [AuditCheck("demo_data", False, str(exc))]
    return [
        AuditCheck(
            "demo_data",
            not errors,
            "sample data loads and links correctly" if not errors else "; ".join(errors),
        )
    ]


def _submission_checks(root: Path) -> list[AuditCheck]:
    demo_path = root / "docs/DEMO_SCRIPT.md"
    devpost_path = root / "docs/DEVPOST_SUBMISSION.md"
    if not demo_path.is_file() or not devpost_path.is_file():
        return [AuditCheck("submission_docs", False, "submission docs missing")]
    demo = demo_path.read_text(encoding="utf-8")
    devpost = devpost_path.read_text(encoding="utf-8")
    voiceover_words = len(demo.split())
    demo_ok = 250 <= voiceover_words <= 650
    devpost_phrases = (
        "Developer Tools",
        "Codex with GPT-5.6",
        "## Testing instructions",
        "77 regression, adversarial, CLI, and release-readiness tests",
    )
    missing = [phrase for phrase in devpost_phrases if phrase not in devpost]
    return [
        AuditCheck(
            "demo_script",
            demo_ok,
            f"demo document word count: {voiceover_words}",
        ),
        AuditCheck(
            "devpost_copy",
            not missing,
            "submission copy complete" if not missing else "missing: " + ", ".join(missing),
        ),
    ]


def run_audit(root: str | Path = PROJECT_ROOT) -> tuple[AuditCheck, ...]:
    repo = Path(root)
    return tuple(
        _file_checks(repo)
        + _readme_checks(repo)
        + _sample_checks(repo)
        + _submission_checks(repo)
    )


def main(argv: Sequence[str] | None = None) -> int:
    root = Path(argv[0]) if argv else PROJECT_ROOT
    checks = run_audit(root)
    passed = sum(check.passed for check in checks)
    print(f"Release readiness audit: {'PASS' if passed == len(checks) else 'FAIL'}")
    for check in checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"[{status}] {check.name}: {check.detail}")
    print(f"Automated checks: {passed}/{len(checks)}")
    print(f"Manual submission items remaining: {len(MANUAL_ITEMS)}")
    for item in MANUAL_ITEMS:
        print(f"  - {item}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
