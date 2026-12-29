from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from scripts.html_review_workbench.access_registry import (
    AccessRegistry,
    AccessRegistryDatabaseLimitError,
    AccessRegistryError,
    AccessRegistryPendingLimitError,
)


class _Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 8, 22, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.value


def _credential(char: str) -> str:
    return char * 43


class AccessRegistryTest(unittest.TestCase):
    def test_default_registry_path_ignores_untrusted_environment_override(self) -> None:
        from scripts.html_review_workbench.access_registry import default_registry_path

        with patch.dict("os.environ", {"RHW_ACCESS_REGISTRY_PATH": "/tmp/repo/access.sqlite3"}):
            self.assertNotEqual(default_registry_path(), Path("/tmp/repo/access.sqlite3"))

    def test_pending_approval_authorization_and_revoke(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            clock = _Clock()
            path = Path(tempdir) / "runtime" / "access.sqlite3"
            registry = AccessRegistry(path, clock=clock)
            device = _credential("A")
            session = _credential("B")
            item, state = registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=device,
                session_credential=session,
            )
            self.assertEqual(state, "pending")
            self.assertEqual(registry.list_pending()[0], item)
            self.assertFalse(
                registry.authorize(
                    session_id="0123456789abcdef0123456789abcdef",
                    device_credential=device,
                    session_credential=session,
                )
            )
            registry.approve(request_id=item.request_id, requested_at=item.requested_at)
            self.assertTrue(
                registry.authorize(
                    session_id="0123456789abcdef0123456789abcdef",
                    device_credential=device,
                    session_credential=session,
                )
            )
            self.assertEqual(registry.list_trusted()[0].request_id, item.request_id)
            registry.revoke(request_id=item.request_id)
            self.assertFalse(
                registry.authorize(
                    session_id="0123456789abcdef0123456789abcdef",
                    device_credential=device,
                    session_credential=session,
                )
            )

    def test_trusted_device_auto_approves_new_session(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            registry = AccessRegistry(Path(tempdir) / "access.sqlite3")
            device = _credential("C")
            first, _ = registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=device,
                session_credential=_credential("D"),
            )
            registry.approve(request_id=first.request_id, requested_at=first.requested_at)
            second, state = registry.create_request(
                session_id="fedcba9876543210fedcba9876543210",
                device_credential=device,
                session_credential=_credential("E"),
            )
            self.assertEqual(state, "approved")
            self.assertEqual(registry.status_for_request(second.request_id), "approved")

    def test_revoke_invalidates_all_parallel_sessions_for_same_device(self) -> None:
        """片方の取消で同一端末の並走preview認可をすべて即時失効する。"""
        with tempfile.TemporaryDirectory() as tempdir:
            registry = AccessRegistry(Path(tempdir) / "access.sqlite3")
            device = _credential("K")
            session_a_id = "0123456789abcdef0123456789abcdef"
            session_b_id = "fedcba9876543210fedcba9876543210"
            first, first_state = registry.create_request(
                session_id=session_a_id,
                device_credential=device,
                session_credential=_credential("L"),
            )
            second, second_state = registry.create_request(
                session_id=session_b_id,
                device_credential=device,
                session_credential=_credential("M"),
            )
            self.assertEqual((first_state, second_state), ("pending", "pending"))
            registry.approve(request_id=first.request_id, requested_at=first.requested_at)
            registry.approve(request_id=second.request_id, requested_at=second.requested_at)
            self.assertTrue(
                registry.authorize(
                    session_id=session_a_id,
                    device_credential=device,
                    session_credential=_credential("L"),
                )
            )
            self.assertTrue(
                registry.authorize(
                    session_id=session_b_id,
                    device_credential=device,
                    session_credential=_credential("M"),
                )
            )

            registry.revoke(request_id=first.request_id)

            self.assertFalse(
                registry.authorize(
                    session_id=session_a_id,
                    device_credential=device,
                    session_credential=_credential("L"),
                )
            )
            self.assertFalse(
                registry.authorize(
                    session_id=session_b_id,
                    device_credential=device,
                    session_credential=_credential("M"),
                )
            )
            third, third_state = registry.create_request(
                session_id="00112233445566778899aabbccddeeff",
                device_credential=device,
                session_credential=_credential("N"),
            )
            self.assertEqual(third_state, "pending")
            self.assertEqual(registry.status_for_request(third.request_id), "pending")

    def test_revoke_does_not_restore_an_old_auto_approved_session_after_reapproval(self) -> None:
        """取消前の自動承認sessionは、同端末を再承認しても復活しない。"""
        with tempfile.TemporaryDirectory() as tempdir:
            registry = AccessRegistry(Path(tempdir) / "access.sqlite3")
            device = _credential("O")
            session_a_id = "0123456789abcdef0123456789abcdef"
            session_c_id = "fedcba9876543210fedcba9876543210"
            session_d_id = "00112233445566778899aabbccddeeff"
            first, _ = registry.create_request(
                session_id=session_a_id,
                device_credential=device,
                session_credential=_credential("P"),
            )
            registry.approve(request_id=first.request_id, requested_at=first.requested_at)
            auto, auto_state = registry.create_request(
                session_id=session_c_id,
                device_credential=device,
                session_credential=_credential("Q"),
            )
            self.assertEqual(auto_state, "approved")
            self.assertTrue(
                registry.authorize(
                    session_id=session_c_id,
                    device_credential=device,
                    session_credential=_credential("Q"),
                )
            )

            registry.revoke(request_id=first.request_id)
            renewed, renewed_state = registry.create_request(
                session_id=session_d_id,
                device_credential=device,
                session_credential=_credential("R"),
            )
            self.assertEqual(renewed_state, "pending")
            registry.approve(request_id=renewed.request_id, requested_at=renewed.requested_at)

            self.assertFalse(
                registry.authorize(
                    session_id=session_c_id,
                    device_credential=device,
                    session_credential=_credential("Q"),
                )
            )
            self.assertTrue(
                registry.authorize(
                    session_id=session_d_id,
                    device_credential=device,
                    session_credential=_credential("R"),
                )
            )
            self.assertEqual(registry.status_for_request(auto.request_id), "revoked")

    def test_approve_and_revoke_are_serialized_without_trusted_state_gap(self) -> None:
        """承認中の取消は同一transaction完了後に実行され、端末を必ず失効する。"""
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            approver = AccessRegistry(path)
            device = _credential("S")
            session = _credential("T")
            session_id = "0123456789abcdef0123456789abcdef"
            item, _ = approver.create_request(
                session_id=session_id,
                device_credential=device,
                session_credential=session,
            )
            device_updated = Event()
            continue_approval = Event()
            revoke_finished = Event()
            errors: list[BaseException] = []
            original_connect = approver._connect
            case = self

            class _PausedConnection:
                def __init__(self, connection: sqlite3.Connection) -> None:
                    self._connection = connection
                    self._paused = False

                def execute(self, sql: str, parameters: tuple[object, ...] = ()) -> sqlite3.Cursor:
                    cursor = self._connection.execute(sql, parameters)
                    if (
                        not self._paused
                        and "SET state = 'trusted'" in sql
                        and "request_id = ?" in sql
                    ):
                        self._paused = True
                        device_updated.set()
                        case.assertTrue(continue_approval.wait(timeout=2))
                    return cursor

                def commit(self) -> None:
                    self._connection.commit()

                def rollback(self) -> None:
                    self._connection.rollback()

                def close(self) -> None:
                    self._connection.close()

            def paused_connect() -> _PausedConnection:
                return _PausedConnection(original_connect())

            approver._connect = paused_connect  # type: ignore[method-assign]

            def run_approve() -> None:
                try:
                    approver.approve(request_id=item.request_id, requested_at=item.requested_at)
                except BaseException as exc:  # テストthreadから例外を回収する。
                    errors.append(exc)

            def run_revoke() -> None:
                try:
                    AccessRegistry(path).revoke(request_id=item.request_id)
                except BaseException as exc:  # テストthreadから例外を回収する。
                    errors.append(exc)
                finally:
                    revoke_finished.set()

            approve_thread = Thread(target=run_approve)
            approve_thread.start()
            self.assertTrue(device_updated.wait(timeout=2))
            revoke_thread = Thread(target=run_revoke)
            revoke_thread.start()
            self.assertFalse(revoke_finished.wait(timeout=0.1))
            continue_approval.set()
            approve_thread.join(timeout=2)
            revoke_thread.join(timeout=2)
            self.assertFalse(approve_thread.is_alive())
            self.assertFalse(revoke_thread.is_alive())
            self.assertEqual(errors, [])
            self.assertFalse(
                AccessRegistry(path).authorize(
                    session_id=session_id,
                    device_credential=device,
                    session_credential=session,
                )
            )

    def test_expiration_and_timestamp_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            clock = _Clock()
            registry = AccessRegistry(Path(tempdir) / "access.sqlite3", clock=clock)
            item, _ = registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=_credential("F"),
                session_credential=_credential("G"),
            )
            with self.assertRaises(AccessRegistryError):
                registry.approve(request_id=item.request_id, requested_at="wrong")
            clock.value += timedelta(minutes=11)
            self.assertEqual(registry.status_for_request(item.request_id), "expired")
            with self.assertRaises(AccessRegistryError):
                registry.approve(request_id=item.request_id, requested_at=item.requested_at)

    def test_database_stores_hashes_only_and_enforces_secure_file(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            registry = AccessRegistry(path)
            device = _credential("H")
            session = _credential("I")
            registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=device,
                session_credential=session,
            )
            connection = sqlite3.connect(path)
            rows = connection.execute("SELECT * FROM access_registry").fetchall()
            connection.close()
            text = repr(rows)
            self.assertNotIn(device, text)
            self.assertNotIn(session, text)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.stat().st_nlink, 1)
            os.chmod(path, 0o644)
            with self.assertRaises(AccessRegistryError):
                AccessRegistry(path)

    def test_legacy_registry_migration_revokes_unmappable_auto_session(self) -> None:
        """旧5列DBで端末対応を復元できないauto sessionをfail-closedにする。"""
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            path.parent.chmod(0o700)
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE access_registry ("
                "request_id TEXT NOT NULL, credential_hash TEXT NOT NULL, "
                "state TEXT NOT NULL, requested_at TEXT NOT NULL, expires_at TEXT NOT NULL, "
                "PRIMARY KEY (request_id, credential_hash))"
            )
            connection.execute(
                "INSERT INTO access_registry VALUES (?, ?, ?, ?, ?)",
                ("a" * 32 + ":device", "device-hash", "trusted", "2026-08-22T00:00:00Z", "2026-11-20T00:00:00Z"),
            )
            connection.execute(
                "INSERT INTO access_registry VALUES (?, ?, ?, ?, ?)",
                ("a" * 32, "session-hash", "approved", "2026-08-22T00:00:00Z", "2026-11-20T00:00:00Z"),
            )
            # 旧自動承認sessionにはdevice rowがないため、安全側で失効する。
            connection.execute(
                "INSERT INTO access_registry VALUES (?, ?, ?, ?, ?)",
                ("b" * 32, "orphan-session-hash", "approved", "2026-08-22T00:00:00Z", "2026-11-20T00:00:00Z"),
            )
            connection.commit()
            connection.close()
            path.chmod(0o600)

            AccessRegistry(path)

            with sqlite3.connect(path) as migrated:
                rows = dict(
                    migrated.execute(
                        "SELECT request_id, state || ':' || device_hash FROM access_registry"
                    ).fetchall()
                )
            self.assertEqual(rows["a" * 32 + ":device"], "trusted:device-hash")
            self.assertEqual(rows["a" * 32], "approved:device-hash")
            self.assertEqual(rows["b" * 32], "revoked:")

    def test_hardlink_and_symlink_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            source = root / "source.sqlite3"
            AccessRegistry(source)
            hardlink = root / "hard.sqlite3"
            os.link(source, hardlink)
            with self.assertRaises(AccessRegistryError):
                AccessRegistry(hardlink)
            symlink = root / "link.sqlite3"
            symlink.symlink_to(source)
            with self.assertRaises(AccessRegistryError):
                AccessRegistry(symlink)

    def test_parallel_requests_are_transactionally_consistent(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            AccessRegistry(path)

            def create(index: int) -> str:
                registry = AccessRegistry(path)
                item, state = registry.create_request(
                    session_id=f"{index:032x}",
                    device_credential=_credential(chr(ord("J") + index)),
                    session_credential=_credential(chr(ord("a") + index)),
                )
                self.assertEqual(state, "pending")
                return item.request_id

            with ThreadPoolExecutor(max_workers=4) as executor:
                request_ids = list(executor.map(create, range(8)))
            self.assertEqual(len(request_ids), len(set(request_ids)))
            self.assertEqual(len(AccessRegistry(path).list_pending()), 8)

    def test_create_prunes_expired_rows_inside_transaction(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            clock = _Clock()
            path = Path(tempdir) / "access.sqlite3"
            registry = AccessRegistry(path, clock=clock)
            first, _ = registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=_credential("P"),
                session_credential=_credential("Q"),
            )
            clock.value += timedelta(minutes=11)
            second, _ = registry.create_request(
                session_id="fedcba9876543210fedcba9876543210",
                device_credential=_credential("R"),
                session_credential=_credential("S"),
            )
            with sqlite3.connect(path) as connection:
                rows = connection.execute("SELECT request_id FROM access_registry").fetchall()
            self.assertNotIn(first.request_id, {str(row[0]) for row in rows})
            self.assertIn(second.request_id, {str(row[0]) for row in rows})

    def test_pending_and_database_capacity_fail_closed_without_raw_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            registry = AccessRegistry(path)
            first_device = _credential("T")
            first_session = _credential("U")
            registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential=first_device,
                session_credential=first_session,
            )
            with patch(
                "scripts.html_review_workbench.access_registry.MAX_PENDING_REQUESTS",
                1,
            ), self.assertRaises(AccessRegistryPendingLimitError) as pending:
                registry.create_request(
                    session_id="fedcba9876543210fedcba9876543210",
                    device_credential=_credential("V"),
                    session_credential=_credential("W"),
                )
            self.assertNotIn(first_device, str(pending.exception))
            self.assertNotIn(first_session, str(pending.exception))

            with patch(
                "scripts.html_review_workbench.access_registry.MAX_REGISTRY_BYTES",
                1,
            ), self.assertRaises(AccessRegistryDatabaseLimitError):
                registry.create_request(
                    session_id="00112233445566778899aabbccddeeff",
                    device_credential=_credential("X"),
                    session_credential=_credential("Y"),
                )
