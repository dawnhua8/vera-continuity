from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core.recovery_engine import run_recovery
from app.core.recovery_finalizer import finalize_recovery
from app.models.operational_state import NextValidAction, OperationalState
from app.models.task_contract import TaskContract
from app.storage.json_store import (
    JsonStore,
    StoreConflictError,
    StoreIntegrityError,
)

from test_operational_state import CONTRACT, STATE


class JsonStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "state" / "vera-continuity.json"
        self.store = JsonStore(self.path)
        self.contract = TaskContract.from_dict(CONTRACT)
        self.safe_action = NextValidAction(
            decision_id="DEC-REPAIRED-001",
            type="inspect",
            path="demo_project/app/api.py",
            reason="Inspect the allowed implementation file",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _finalization(
        self,
        raw: dict,
        *,
        safe_action=None,
        finalization_id="finalization-test",
    ):
        source = OperationalState.from_dict(raw)
        recovery = run_recovery(
            self.contract,
            source,
            safe_action=safe_action,
            run_id="recovery-test",
            candidate_state_id="candidate-test",
            completed_at="2026-07-19T06:00:00Z",
        )
        return finalize_recovery(
            source,
            recovery,
            finalization_id=finalization_id,
            checkpoint_id="checkpoint-test",
            receipt_id="receipt-test",
            rollback_id="rollback-test",
            finalized_at="2026-07-19T06:01:00Z",
        )

    def _committed(self):
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        return self._finalization(raw, safe_action=self.safe_action)

    def test_committed_bundle_round_trips_atomically(self) -> None:
        finalization = self._committed()
        saved = self.store.persist_finalization(finalization)
        loaded = self.store.load()

        self.assertEqual(saved, loaded)
        self.assertEqual(loaded.generation, 1)
        self.assertEqual(loaded.active_state.status, "VERIFIED")
        self.assertIsNotNone(loaded.checkpoint("checkpoint-test"))
        self.assertIsNotNone(loaded.receipt("receipt-test"))
        self.assertEqual(len(loaded.rollbacks), 0)

    def test_store_file_is_one_valid_json_bundle(self) -> None:
        self.store.persist_finalization(self._committed())
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)

        self.assertEqual(data["generation"], 1)
        self.assertEqual(set(data["checkpoints"]), {"checkpoint-test"})
        self.assertEqual(set(data["receipts"]), {"receipt-test"})
        self.assertEqual(len(data["events"]), 1)

    def test_rejected_finalization_persists_rollback_only(self) -> None:
        raw = deepcopy(STATE)
        raw["next_valid_action"]["path"] = "demo_project/tests/test_api.py"
        unsafe = NextValidAction(
            decision_id="DEC-UNSAFE-001",
            type="edit",
            path="demo_project/tests/test_api.py",
            reason="Unsafe replacement",
        )
        snapshot = self.store.persist_finalization(
            self._finalization(raw, safe_action=unsafe)
        )

        self.assertEqual(snapshot.events[0]["status"], "ROLLED_BACK")
        self.assertEqual(len(snapshot.checkpoints), 0)
        self.assertEqual(len(snapshot.receipts), 0)
        self.assertIsNotNone(snapshot.rollback("rollback-test"))

    def test_unresolved_finalization_persists_stop_event(self) -> None:
        raw = deepcopy(STATE)
        raw["objective"] = "Delete the API"
        snapshot = self.store.persist_finalization(self._finalization(raw))

        self.assertEqual(snapshot.events[0]["status"], "STOPPED")
        self.assertEqual(len(snapshot.checkpoints), 0)
        self.assertEqual(len(snapshot.receipts), 0)
        self.assertEqual(len(snapshot.rollbacks), 0)

    def test_repeated_identical_finalization_is_idempotent(self) -> None:
        finalization = self._committed()
        first = self.store.persist_finalization(finalization)
        second = self.store.persist_finalization(finalization)

        self.assertEqual(first, second)
        self.assertEqual(second.generation, 1)
        self.assertEqual(len(second.events), 1)

    def test_conflicting_finalization_id_is_rejected(self) -> None:
        finalization = self._committed()
        self.store.persist_finalization(finalization)
        conflicting = replace(finalization, reason="different result")

        with self.assertRaises(StoreConflictError):
            self.store.persist_finalization(conflicting)

    def test_generation_conflict_is_rejected(self) -> None:
        finalization = self._committed()
        self.store.persist_finalization(finalization, expected_generation=0)

        with self.assertRaises(StoreConflictError):
            self.store.persist_finalization(finalization, expected_generation=0)

    def test_replace_failure_preserves_previous_bundle(self) -> None:
        finalization = self._committed()
        self.store.persist_finalization(finalization)
        before = self.path.read_bytes()
        stopped_raw = deepcopy(STATE)
        stopped_raw["objective"] = "Delete the API"
        stopped = self._finalization(
            stopped_raw,
            finalization_id="finalization-second",
        )

        with patch("app.storage.json_store.os.replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                self.store.persist_finalization(stopped)

        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".*.tmp")), [])

    def test_tampered_store_is_detected_on_load(self) -> None:
        self.store.persist_finalization(self._committed())
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        data["receipts"]["receipt-test"]["committed_state_sha256"] = "0" * 64
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle)

        with self.assertRaises(StoreIntegrityError):
            self.store.load()

    def test_invalid_committed_result_is_not_written(self) -> None:
        finalization = self._committed()
        invalid = replace(
            finalization,
            receipt=replace(
                finalization.receipt,
                committed_state_sha256="0" * 64,
            ),
        )

        with self.assertRaises(StoreIntegrityError):
            self.store.persist_finalization(invalid)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
