"""LAN preview の端末承認レジストリ。

このモジュールは資格情報そのものを扱うのは受信リクエストの瞬間だけで、
永続化するのは非可逆なハッシュだけに限定する。DBはGit管理外のowner限定
runtime領域へ作成し、毎回のopen前にsymlink/hardlink/permissionを検査する。
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable


REQUEST_ID_RE = re.compile(r"^[0-9a-f]{32}$")
CREDENTIAL_RE = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
DEVICE_COOKIE_NAME = "rhw_device_v1"
DEVICE_SUFFIX = ":device"
SCHEMA = """
CREATE TABLE IF NOT EXISTS access_registry (
    request_id TEXT NOT NULL,
    credential_hash TEXT NOT NULL,
    device_hash TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'approved', 'trusted', 'rejected', 'revoked')),
    requested_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    PRIMARY KEY (request_id, credential_hash)
)
"""


class AccessRegistryError(RuntimeError):
    """レジストリの安全性・整合性エラー。"""


class AccessRegistryCapacityError(AccessRegistryError):
    """認可台帳の容量または保留件数上限に達した。"""


class AccessRegistryDatabaseLimitError(AccessRegistryCapacityError):
    """認可台帳のDB容量上限に達した。"""


class AccessRegistryPendingLimitError(AccessRegistryCapacityError):
    """認可台帳の保留申請件数上限に達した。"""


MIN_TRUSTED_TTL_DAYS = 1
MAX_TRUSTED_TTL_DAYS = 365
MIN_ACCESS_REQUEST_TTL_MINUTES = 1
MAX_ACCESS_REQUEST_TTL_MINUTES = 60
MAX_REGISTRY_BYTES = 4 * 1024 * 1024
MAX_PENDING_REQUESTS = 256


# アプリケーション実装側は、ここで返る状態だけをHTTPへ投影し、
# 資格情報本文やcookie本文を監査出力へ渡してはならない。


@dataclass(frozen=True)
class RegistryItem:
    request_id: str
    requested_at: str
    expires_at: str


def default_registry_path() -> Path:
    """Git管理外のowner限定runtime DBパスを返す。"""
    return Path.home() / "Library" / "Application Support" / "reviewable-html-workbench" / "access.sqlite3"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _hash_credential(domain: str, *parts: str) -> str:
    payload = "\0".join((domain, *parts)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _validate_credential(value: str) -> None:
    if not isinstance(value, str) or CREDENTIAL_RE.fullmatch(value) is None:
        raise AccessRegistryError("credential format is invalid")


def _validate_session_id(value: str) -> None:
    if not isinstance(value, str) or REQUEST_ID_RE.fullmatch(value) is None:
        raise AccessRegistryError("session identifier is invalid")


class AccessRegistry:
    """SQLite backed端末・session承認台帳。

    session行にも端末資格情報の不可逆hashを保存する。これにより、既にtrustedな
    端末が自動承認したsessionも、端末取消で同じtransaction内に失効できる。
    """

    def __init__(
        self,
        path: Path | None = None,
        *,
        trusted_ttl_days: int = 90,
        access_request_ttl_minutes: int = 10,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        if (
            isinstance(trusted_ttl_days, bool)
            or not isinstance(trusted_ttl_days, int)
            or not MIN_TRUSTED_TTL_DAYS <= trusted_ttl_days <= MAX_TRUSTED_TTL_DAYS
            or isinstance(access_request_ttl_minutes, bool)
            or not isinstance(access_request_ttl_minutes, int)
            or not MIN_ACCESS_REQUEST_TTL_MINUTES
            <= access_request_ttl_minutes
            <= MAX_ACCESS_REQUEST_TTL_MINUTES
        ):
            raise AccessRegistryError("access registry TTL is invalid")
        self.path = (path or default_registry_path()).expanduser()
        self.trusted_ttl_days = trusted_ttl_days
        self.access_request_ttl_minutes = access_request_ttl_minutes
        self._clock = clock
        self._ensure_secure_path()
        self._initialize()

    def _ensure_secure_path(self) -> None:
        parent = self.path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._check_directory(parent)
        try:
            stat_result = self.path.lstat()
        except FileNotFoundError:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            descriptor = os.open(self.path, flags, 0o600)
            os.close(descriptor)
            stat_result = self.path.lstat()
        if not stat_result or not _is_owned_regular(stat_result, 0o600):
            raise AccessRegistryError("access registry path is not a secure regular file")
        os.chmod(self.path, 0o600)

    @staticmethod
    def _check_directory(path: Path) -> None:
        stat_result = path.lstat()
        if not stat_result or not _is_owned_directory(stat_result, 0o700):
            raise AccessRegistryError("access registry directory is not owner-only")

    def _connect(self) -> sqlite3.Connection:
        self._ensure_secure_path()
        connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(SCHEMA)
            self._migrate_device_hash_column(connection)
            connection.commit()

    @staticmethod
    def _migrate_device_hash_column(connection: sqlite3.Connection) -> None:
        """旧5列DBへ端末hashを追加し、対応づけ不能な旧sessionは失効する。"""
        columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(access_registry)").fetchall()
        }
        if "device_hash" not in columns:
            connection.execute(
                "ALTER TABLE access_registry "
                "ADD COLUMN device_hash TEXT NOT NULL DEFAULT ''"
            )
        connection.execute(
            "UPDATE access_registry SET device_hash = credential_hash "
            "WHERE request_id LIKE ? AND device_hash = ''",
            ("%" + DEVICE_SUFFIX,),
        )
        connection.execute(
            "UPDATE access_registry AS session SET device_hash = ("
            "SELECT device.credential_hash FROM access_registry AS device "
            "WHERE device.request_id = session.request_id || ?"
            ") WHERE session.request_id NOT LIKE ? AND session.device_hash = '' "
            "AND EXISTS (SELECT 1 FROM access_registry AS device "
            "WHERE device.request_id = session.request_id || ?)",
            (DEVICE_SUFFIX, "%" + DEVICE_SUFFIX, DEVICE_SUFFIX),
        )
        # 旧auto-approved sessionにはどの端末資格情報かを復元できない。認可を
        # 引き継がず、次回にHuman承認を要求する（fail-closed）。
        connection.execute(
            "UPDATE access_registry SET state = 'revoked' "
            "WHERE request_id NOT LIKE ? AND device_hash = '' "
            "AND state IN ('pending', 'approved', 'trusted')",
            ("%" + DEVICE_SUFFIX,),
        )

    def create_request(
        self,
        *,
        session_id: str,
        device_credential: str,
        session_credential: str,
    ) -> tuple[RegistryItem, str]:
        """申請を記録し、status（pendingまたはapproved）だけを返す。"""

        _validate_session_id(session_id)
        _validate_credential(device_credential)
        _validate_credential(session_credential)
        now = self._clock()
        requested_at = _iso(now)
        request_id = secrets.token_hex(16)
        pending_expiry = _iso(now + timedelta(minutes=self.access_request_ttl_minutes))
        approved_expiry = _iso(now + timedelta(days=self.trusted_ttl_days))
        device_hash = _hash_credential("device", device_credential)
        session_hash = _hash_credential("session", device_credential, session_id, session_credential)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            # 期限切れ行は新規申請トランザクション内でのみ整理する。
            connection.execute("DELETE FROM access_registry WHERE expires_at <= ?", (requested_at,))
            self._check_database_capacity(connection)
            trusted = connection.execute(
                "SELECT 1 FROM access_registry WHERE device_hash = ? "
                "AND request_id LIKE ? AND state = 'trusted' AND expires_at > ? LIMIT 1",
                (device_hash, "%" + DEVICE_SUFFIX, requested_at),
            ).fetchone()
            if trusted:
                connection.execute(
                    "INSERT INTO access_registry "
                    "(request_id, credential_hash, device_hash, state, requested_at, expires_at) "
                    "VALUES (?, ?, ?, 'approved', ?, ?)",
                    (request_id, session_hash, device_hash, requested_at, approved_expiry),
                )
                self._check_database_capacity(connection)
                status = "approved"
                expires_at = approved_expiry
            else:
                pending_count = connection.execute(
                    "SELECT COUNT(*) FROM access_registry "
                    "WHERE request_id NOT LIKE ? AND state = 'pending' AND expires_at > ?",
                    ("%" + DEVICE_SUFFIX, requested_at),
                ).fetchone()
                if pending_count is not None and int(pending_count[0]) >= MAX_PENDING_REQUESTS:
                    raise AccessRegistryPendingLimitError("access request capacity is full")
                connection.execute(
                    "INSERT INTO access_registry "
                    "(request_id, credential_hash, device_hash, state, requested_at, expires_at) "
                    "VALUES (?, ?, ?, 'pending', ?, ?)",
                    (request_id + DEVICE_SUFFIX, device_hash, device_hash, requested_at, pending_expiry),
                )
                connection.execute(
                    "INSERT INTO access_registry "
                    "(request_id, credential_hash, device_hash, state, requested_at, expires_at) "
                    "VALUES (?, ?, ?, 'pending', ?, ?)",
                    (request_id, session_hash, device_hash, requested_at, pending_expiry),
                )
                self._check_database_capacity(connection)
                status = "pending"
                expires_at = pending_expiry
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return RegistryItem(request_id, requested_at, expires_at), status

    def _check_database_capacity(self, connection: sqlite3.Connection) -> None:
        """SQLiteの論理ページ容量を監査し、上限超過時はfail-closedにする。"""
        try:
            page_count = int(connection.execute("PRAGMA page_count").fetchone()[0])
            page_size = int(connection.execute("PRAGMA page_size").fetchone()[0])
            logical_size = page_count * page_size
            file_size = self.path.stat().st_size
        except (OSError, TypeError, ValueError, sqlite3.DatabaseError) as exc:
            raise AccessRegistryDatabaseLimitError("access registry capacity is unavailable") from exc
        if max(logical_size, file_size) > MAX_REGISTRY_BYTES:
            raise AccessRegistryDatabaseLimitError("access registry capacity is full")

    def status_for_request(self, request_id: str) -> str:
        self._validate_request_id(request_id)
        now = _iso(self._clock())
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state, expires_at FROM access_registry WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            return "unknown"
        state, expires_at = row
        if state == "pending" and expires_at <= now:
            return "expired"
        if state in {"approved", "trusted"} and expires_at <= now:
            return "expired"
        return str(state)

    def list_pending(self) -> list[RegistryItem]:
        now = _iso(self._clock())
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT request_id, requested_at, expires_at FROM access_registry "
                "WHERE request_id NOT LIKE ? AND state = 'pending' AND expires_at > ? "
                "ORDER BY requested_at, request_id",
                ("%" + DEVICE_SUFFIX, now),
            ).fetchall()
        return [RegistryItem(str(a), str(b), str(c)) for a, b, c in rows]

    def list_trusted(self) -> list[RegistryItem]:
        now = _iso(self._clock())
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT request_id, requested_at, expires_at FROM access_registry "
                "WHERE request_id LIKE ? AND state = 'trusted' AND expires_at > ? "
                "ORDER BY requested_at, request_id",
                ("%" + DEVICE_SUFFIX, now),
            ).fetchall()
        return [RegistryItem(str(a)[: -len(DEVICE_SUFFIX)], str(b), str(c)) for a, b, c in rows]

    def approve(self, *, request_id: str, requested_at: str) -> None:
        """保留申請と端末信頼を一つのtransactionで承認する。"""
        self._validate_request_id(request_id)
        if not isinstance(requested_at, str) or not requested_at:
            raise AccessRegistryError("requested_at is required")
        now = _iso(self._clock())
        trusted_expiry = _iso(self._clock() + timedelta(days=self.trusted_ttl_days))
        connection = self._connect()
        try:
            # revoke() もBEGIN IMMEDIATEを利用するため、このtransaction内では
            # device/sessionの承認とtrusted化の中間状態を観測できない。
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT expires_at FROM access_registry "
                "WHERE request_id = ? AND state = 'pending' AND requested_at = ?",
                (request_id, requested_at),
            ).fetchone()
            if row is None:
                raise AccessRegistryError("pending access request was not found")
            if str(row[0]) <= now:
                connection.execute(
                    "UPDATE access_registry SET state = 'rejected' "
                    "WHERE request_id IN (?, ?) AND requested_at = ? AND state = 'pending'",
                    (request_id, request_id + DEVICE_SUFFIX, requested_at),
                )
                connection.commit()
                raise AccessRegistryError("access request has expired")
            device_update = connection.execute(
                "UPDATE access_registry SET state = 'trusted', expires_at = ? "
                "WHERE request_id = ? AND requested_at = ? AND state = 'pending'",
                (trusted_expiry, request_id + DEVICE_SUFFIX, requested_at),
            )
            session_update = connection.execute(
                "UPDATE access_registry SET state = 'approved', expires_at = ? "
                "WHERE request_id = ? AND requested_at = ? AND state = 'pending'",
                (trusted_expiry, request_id, requested_at),
            )
            if device_update.rowcount != 1 or session_update.rowcount != 1:
                raise AccessRegistryError("pending access request was not found")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def reject(self, *, request_id: str, requested_at: str) -> None:
        self._transition(request_id, requested_at, "rejected")

    def revoke(self, *, request_id: str) -> None:
        """端末資格情報に紐づく全preview sessionを原子的に取り消す。"""
        self._validate_request_id(request_id)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT credential_hash FROM access_registry "
                "WHERE request_id = ? AND state = 'trusted'",
                (request_id + DEVICE_SUFFIX,),
            ).fetchone()
            if row is None:
                raise AccessRegistryError("trusted device was not found")
            device_hash = str(row[0])
            connection.execute(
                "UPDATE access_registry SET state = 'revoked' "
                "WHERE device_hash = ? "
                "AND state IN ('pending', 'approved', 'trusted')",
                (device_hash,),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def authorize(self, *, session_id: str, device_credential: str, session_credential: str) -> bool:
        try:
            _validate_session_id(session_id)
            _validate_credential(device_credential)
            _validate_credential(session_credential)
        except AccessRegistryError:
            return False
        now = _iso(self._clock())
        device_hash = _hash_credential("device", device_credential)
        session_hash = _hash_credential("session", device_credential, session_id, session_credential)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM access_registry WHERE device_hash = ? AND request_id LIKE ? "
                "AND state = 'trusted' AND expires_at > ? LIMIT 1",
                (device_hash, "%" + DEVICE_SUFFIX, now),
            ).fetchone()
            if row is None:
                return False
            row = connection.execute(
                "SELECT 1 FROM access_registry WHERE credential_hash = ? AND device_hash = ? "
                "AND state = 'approved' AND expires_at > ? LIMIT 1",
                (session_hash, device_hash, now),
            ).fetchone()
        return row is not None

    def _transition(self, request_id: str, requested_at: str, state: str) -> None:
        self._validate_request_id(request_id)
        if not isinstance(requested_at, str) or not requested_at:
            raise AccessRegistryError("requested_at is required")
        now = _iso(self._clock())
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT expires_at FROM access_registry WHERE request_id = ? AND state = 'pending' AND requested_at = ?",
                (request_id, requested_at),
            ).fetchone()
            if row is None:
                raise AccessRegistryError("pending access request was not found")
            if str(row[0]) <= now:
                connection.execute(
                    "UPDATE access_registry SET state = 'rejected' WHERE request_id IN (?, ?) AND requested_at = ?",
                    (request_id, request_id + DEVICE_SUFFIX, requested_at),
                )
                connection.commit()
                raise AccessRegistryError("access request has expired")
            connection.execute(
                "UPDATE access_registry SET state = ? WHERE request_id IN (?, ?) AND requested_at = ? AND state = 'pending'",
                (state, request_id, request_id + DEVICE_SUFFIX, requested_at),
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _validate_request_id(request_id: str) -> None:
        if not isinstance(request_id, str) or REQUEST_ID_RE.fullmatch(request_id) is None:
            raise AccessRegistryError("request identifier is invalid")


def _is_owned_regular(stat_result: os.stat_result, mode: int) -> bool:
    return stat_result.st_uid == os.getuid() and stat_result.st_nlink == 1 and stat_result.st_mode & 0o170000 == 0o100000 and stat_result.st_mode & 0o777 == mode


def _is_owned_directory(stat_result: os.stat_result, mode: int) -> bool:
    return stat_result.st_uid == os.getuid() and stat_result.st_mode & 0o170000 == 0o040000 and stat_result.st_mode & 0o777 == mode
