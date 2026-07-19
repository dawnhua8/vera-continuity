from copy import deepcopy
from dataclasses import replace
import unittest

from app.core.recovery_engine import RecoveryOutcome, run_recovery
from app.core.recovery_finalizer import (
    FinalizationStatus,
    finalize_recovery,
)
from app.models.operational_state import NextValidAction, OperationalState
from app.models.recovery_artifacts import (
    RollbackRecord,
    VerificationReceipt,
    VerifiedCheckpoint,
    state_digest,
)
from app.models.task_contract import TaskContract

from test_operational_state import CONTRACT, STATE


class RecoveryFinalizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )
        self.timestamp = "2026-07-19T05:00:00Z"

    def _source(self, raw: dict) -> OperationalState:
        return OperationalState.from_dict(raw)

    def _finalize(self, source: OperationalState, recovery):
        return finalize_recovery(
            source,
            recovery,
            finalization_id="finalization-test",
            checkpoint_id="checkpoint-test",
            receipt_id="receipt-test",
            rollback_id="rollback-test",
            finalized_at=self.timestamp,
        )

    def _verified_recovery(self):
        raw = deepcopy(STATE)
        raw["next_valid_action"]["type"] = "delete"
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        source = self._source(raw)
        recovery = run_recovery(
            self.contract,
            source,
            safe_action=self.safe_action,
            completed_at="2026-07-19T04:00:00Z",
        )
        return source, recovery

    def test_verified_recovery_commits_checkpoint_and_receipt(self) -> None:
        source, recovery = self._verified_recovery()
        result = self._finalize(source, recovery)

        self.assertEqual(result.status, FinalizationStatus.COMMITTED)
        self.assertTrue(result.may_resume)
        self.assertEqual(result.active_state.status, "VERIFIED")
        self.assertEqual(
            result.active_state.last_verified_checkpoint_id,
            "checkpoint-test",
        )
        self.assertEqual(result.checkpoint.checkpoint_id, "checkpoint-test")
        self.assertEqual(result.receipt.receipt_id, "receipt-test")
        self.assertIsNone(result.rollback)

    def test_finalization_does_not_mutate_source_or_candidate(self) -> None:
        source, recovery = self._verified_recovery()
        source_before = source.to_dict()
        candidate_before = recovery.continuation_state.to_dict()
        self._finalize(source, recovery)

        self.assertEqual(source.to_dict(), source_before)
        self.assertEqual(recovery.continuation_state.to_dict(), candidate_before)

    def test_checkpoint_digest_and_round_trip_are_valid(self) -> None:
        source, recovery = self._verified_recovery()
        result = self._finalize(source, recovery)
        checkpoint = result.checkpoint

        self.assertEqual(checkpoint.integrity_errors(), ())
        self.assertEqual(checkpoint.state_sha256, state_digest(result.active_state))
        self.assertEqual(
            VerifiedCheckpoint.from_dict(checkpoint.to_dict()),
            checkpoint,
        )

    def test_receipt_preserves_decision_trace_and_verification(self) -> None:
        source, recovery = self._verified_recovery()
        receipt = self._finalize(source, recovery).receipt

        self.assertEqual(receipt.original_decision["type"], "delete")
        self.assertEqual(receipt.committed_decision["type"], "inspect")
        self.assertEqual(
            receipt.verification_id,
            recovery.verification.verification_id,
        )
        self.assertIn("drift_closure", receipt.verification_checks)

    def test_receipt_round_trip_and_checkpoint_link_are_valid(self) -> None:
        source, recovery = self._verified_recovery()
        result = self._finalize(source, recovery)
        receipt = VerificationReceipt.from_dict(result.receipt.to_dict())

        self.assertEqual(receipt, result.receipt)
        self.assertEqual(receipt.integrity_errors(result.checkpoint), ())

    def test_clean_verified_baseline_can_be_committed(self) -> None:
        source = self._source(deepcopy(STATE))
        recovery = run_recovery(
            self.contract,
            source,
            completed_at="2026-07-19T04:00:00Z",
        )
        result = self._finalize(source, recovery)

        self.assertEqual(result.status, FinalizationStatus.COMMITTED)
        self.assertTrue(result.may_resume)
        self.assertIsNone(result.receipt.verification_id)
        self.assertIn(
            "baseline_continuation_safety",
            result.receipt.verification_checks,
        )

    def test_rejected_candidate_rolls_back_to_source(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        source = self._source(raw)
        unsafe = NextValidAction(
            decision_id="DEC-UNSAFE-001",
            type="edit",
            path="demo_project/tests/test_api.py",
            reason="Unsafe replacement",
        )
        recovery = run_recovery(
            self.contract,
            source,
            safe_action=unsafe,
            completed_at="2026-07-19T04:00:00Z",
        )
        result = self._finalize(source, recovery)

        self.assertEqual(recovery.outcome, RecoveryOutcome.REJECTED)
        self.assertEqual(result.status, FinalizationStatus.ROLLED_BACK)
        self.assertFalse(result.may_resume)
        self.assertEqual(result.active_state, source)
        self.assertEqual(result.rollback.integrity_errors(), ())
        self.assertEqual(
            RollbackRecord.from_dict(result.rollback.to_dict()),
            result.rollback,
        )
        self.assertIsNone(result.checkpoint)
        self.assertIsNone(result.receipt)

    def test_unresolved_recovery_stops_without_commit(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        source = self._source(raw)
        recovery = run_recovery(
            self.contract,
            source,
            completed_at="2026-07-19T04:00:00Z",
        )
        result = self._finalize(source, recovery)

        self.assertEqual(result.status, FinalizationStatus.STOPPED)
        self.assertFalse(result.may_resume)
        self.assertEqual(result.active_state, source)
        self.assertIsNone(result.checkpoint)
        self.assertIsNone(result.receipt)
        self.assertIsNone(result.rollback)

    def test_tampered_verified_chain_is_rolled_back(self) -> None:
        source, recovery = self._verified_recovery()
        tampered = replace(
            recovery,
            verification=replace(
                recovery.verification,
                verdict=recovery.verification.verdict.REJECTED,
            ),
        )
        result = self._finalize(source, tampered)

        self.assertEqual(result.status, FinalizationStatus.ROLLED_BACK)
        self.assertFalse(result.may_resume)
        self.assertIn("verification verdict is not VERIFIED", result.reason)

    def test_tampered_receipt_closes_resume_gate(self) -> None:
        source, recovery = self._verified_recovery()
        result = self._finalize(source, recovery)
        tampered = replace(
            result,
            receipt=replace(
                result.receipt,
                committed_state_sha256="0" * 64,
            ),
        )

        self.assertFalse(tampered.may_resume)

    def test_finalization_is_deterministic_for_fixed_inputs(self) -> None:
        source, recovery = self._verified_recovery()
        first = self._finalize(source, recovery).to_dict()
        second = self._finalize(source, recovery).to_dict()

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
