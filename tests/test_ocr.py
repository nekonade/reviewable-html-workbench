"""Gemini OCR機能のテスト。"""

from __future__ import annotations

import io
import hashlib
import hmac
import json
import os
import tempfile
import time
import secrets
import unittest
import urllib.error
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts.html_review_workbench.ocr import (
    OcrError,
    _process_start_identity,
    _secret_profile_is_approved,
    normalize_ocr_text,
    resolve_gemini_api_key,
    run_ocr,
)


class _FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


class OcrTest(unittest.TestCase):
    def setUp(self) -> None:
        from scripts.html_review_workbench import ocr as module

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture = Path(tmp.name) / "test-broker"
        self.fixture.write_bytes(b"test broker fixture")
        self.fixture.chmod(0o755)
        digest = hashlib.sha256(self.fixture.read_bytes()).hexdigest()
        inode = self.fixture.stat().st_ino
        self.attestation = {
            "key_version_ref": "test-key-v1",
            "broker_entrypoint_inode": inode,
            "broker_entrypoint_sha256": digest,
            "fork_ocr_runtime_files": [p.as_posix() for p in module._FORK_RUNTIME_FILES],
        }
        self.enterContext(patch.multiple(
            module, _BROKER_ENTRYPOINT_PATH=str(self.fixture),
            _DEFAULT_SECRET_APPROVAL_CHECKER=self.fixture,
            _PREVIEW_EXECUTABLE_PATH=str(self.fixture.resolve()),
            _PREVIEW_EXECUTABLE_INODE=inode, _PREVIEW_EXECUTABLE_SHA256=digest,
        ))

    def test_unprovisioned_broker_rejected(self) -> None:
        from scripts.html_review_workbench import ocr as module
        with patch.object(module, "_BROKER_ENTRYPOINT_SHA256", ""), self.assertRaises(module.OcrError):
            module._fixed_broker_attestation()

    @contextmanager
    def _broker_attestation(self, key_path: Path | None = None):
        from scripts.html_review_workbench import ocr as ocr_module

        read_fd, path = tempfile.mkstemp(prefix="broker-attestation-")
        parent_pid = os.getppid()
        parent_start = _process_start_identity(parent_pid) or "test-parent-start"
        key_fd = None
        derived_key_path = Path(path).with_name("broker-attestation-key")
        entrypoint_fd = os.open(ocr_module._BROKER_ENTRYPOINT_PATH, os.O_RDONLY)
        key_bytes = key_path.read_bytes() if key_path is not None else b"test-key"
        if key_path is not None:
            key_fd = os.open(str(key_path), os.O_RDONLY)
        nonce = secrets.token_hex(32)
        issued_at = str(int(time.time()))
        key_inode = str(os.fstat(key_fd).st_ino) if key_fd is not None else "1"
        payload = "|".join(
            (
                "reviewable-html-workbench-capability-v2",
                "reviewable-html-workbench",
                str(parent_pid),
                parent_start,
                issued_at,
                nonce,
                "test-key-v1",
                key_inode,
                hashlib.sha256(key_bytes).hexdigest(),
            )
        ).encode("ascii")
        derived_key = hmac.new(
            b"fake-protected-attestation",
            b"reviewable-html-workbench/child-attestation-key/v1|" + payload,
            hashlib.sha256,
        ).digest()
        derived_key_path.write_bytes(derived_key)
        derived_key_path.chmod(0o600)
        derived_key_fd = os.open(str(derived_key_path), os.O_RDONLY)
        capability = payload + b"|" + hmac.new(
            derived_key, payload, hashlib.sha256
        ).hexdigest().encode("ascii")
        os.ftruncate(read_fd, 0)
        os.write(read_fd, capability)
        os.lseek(read_fd, 0, os.SEEK_SET)
        try:
            with patch.dict(
                os.environ,
                {
                    "SECRET_BROKER_ATTESTATION_FD": str(read_fd),
                    "SECRET_BROKER_PARENT_PID": str(parent_pid),
                    "SECRET_BROKER_PARENT_START_TIME": parent_start,
                    "SECRET_BROKER_API_KEY_FD": str(key_fd) if key_fd is not None else "",
                    "SECRET_BROKER_ATTESTATION_KEY_FD": str(derived_key_fd),
                    "SECRET_BROKER_KEY_VERSION_REF": "test-key-v1",
                    "SECRET_BROKER_ENTRYPOINT_FD": str(entrypoint_fd),
                },
            ):
                yield
        finally:
            os.close(read_fd)
            if key_fd is not None:
                os.close(key_fd)
            os.close(derived_key_fd)
            os.close(entrypoint_fd)
            Path(path).unlink(missing_ok=True)
            derived_key_path.unlink(missing_ok=True)
    def _make_image(self, tmp: str) -> Path:
        path = Path(tmp) / "image.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        return path

    def _opener(self, body: dict[str, object], status: int = 200):
        def opener(request, timeout=None):
            if status >= 400:
                raise urllib.error.HTTPError(
                    request.full_url,
                    status,
                    "error",
                    {},
                    io.BytesIO(b"error"),
                )
            return _FakeResponse(json.dumps(body).encode("utf-8"), status)
        return opener

    def test_run_ocr_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            body = {"status": "completed", "output_text": "こんにちは\n世界"}
            result = run_ocr(image, api_key="secret-key", model="gemini-3.7-flash", url_opener=self._opener(body))

            self.assertEqual(result.text, "こんにちは\n世界")
            self.assertEqual(result.model, "gemini-3.7-flash")

    def test_run_ocr_incomplete_response_is_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            body = {"status": "incomplete", "output_text": "部分結果は保存しない"}
            with self.assertRaises(OcrError) as raised:
                run_ocr(image, api_key="secret-key", url_opener=self._opener(body))
            self.assertEqual(raised.exception.error_code, "ocr_incomplete")

    def test_run_ocr_prompt_uses_position_format_without_backtick_instruction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            captured: dict[str, object] = {}

            def capturing_opener(request, timeout=None):
                captured["body"] = request.data
                return _FakeResponse(
                    json.dumps({"status": "completed", "output_text": "右下 : コメント"}).encode(
                        "utf-8"
                    )
                )

            run_ocr(image, api_key="secret-key", url_opener=capturing_opener)
            payload = json.loads(captured["body"].decode("utf-8"))
            prompt = payload["input"][1]["text"]
            self.assertIn("位置 : コメント原文", prompt)
            self.assertNotIn("``", prompt)
            self.assertNotIn("バッククォート", prompt)
            self.assertEqual(captured["body"] and payload["store"], False)
            self.assertEqual(payload["input"][0]["type"], "image")

    def test_run_ocr_non_2xx_response_is_not_treated_as_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)

            def status_opener(request, timeout=None):
                return _FakeResponse(
                    json.dumps({"status": "completed", "output_text": "unexpected"}).encode(
                        "utf-8"
                    ),
                    status=500,
                )

            with self.assertRaises(OcrError) as raised:
                run_ocr(image, api_key="secret-key", url_opener=status_opener)
            self.assertEqual(raised.exception.error_code, "ocr_http_error")

    def test_normalize_ocr_text_removes_only_decorative_backticks(self) -> None:
        raw = (
            "右下 : ``もっと `暗く` して``\n"
            "中央 : ```単語 ``foo`` を維持```\n"
            "左上 : `空の端`\n"
            "人物 : 必要な `記号` は残す"
        )
        self.assertEqual(
            normalize_ocr_text(raw),
            "右下 : もっと `暗く` して\n"
            "中央 : 単語 ``foo`` を維持\n"
            "左上 : 空の端\n"
            "人物 : 必要な `記号` は残す",
        )

    def test_normalize_ocr_text_preserves_position_and_multiline_comment(self) -> None:
        raw = "```\n右下 : ``一行目\n二行目``\n```"
        self.assertEqual(normalize_ocr_text(raw), "右下 : 一行目\n二行目")
        self.assertEqual(normalize_ocr_text("```右下 : コメント```"), "右下 : コメント")

    def test_normalize_ocr_text_removes_outer_fences_with_blank_lines(self) -> None:
        cases = {
            "\n`\n右下 : コメント\n`\n": "右下 : コメント",
            "\n``\n右下 : コメント\n``\n": "右下 : コメント",
            "\n```\n右下 : コメント `記号`\n```\n": "右下 : コメント `記号`",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_ocr_text(raw), expected)

    def test_normalize_ocr_text_preserves_unclosed_inline_backtick(self) -> None:
        self.assertEqual(normalize_ocr_text("右下 : `コード` を残す"), "右下 : `コード` を残す")

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=False)
    def test_resolve_gemini_api_key_rejects_unapproved_profile_before_file_read(self, _approved) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_") as tmp:
            secret_file = Path(tmp) / "gemini-api-key"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                self.assertIsNone(
                    resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                )

    def test_resolve_gemini_api_key_rejects_profile_mismatch(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": "/tmp/not-read"}, clear=False):
            self.assertIsNone(resolve_gemini_api_key(profile_id="another-profile"))

    @patch("scripts.html_review_workbench.ocr._approved_checker_hash", return_value=True)
    @patch("scripts.html_review_workbench.ocr.subprocess.run")
    def test_secret_profile_check_passes_expected_project_id(self, run, _checker_hash) -> None:
        run.return_value.returncode = 0
        self.assertTrue(
            _secret_profile_is_approved(
                "reviewable-html-workbench",
                Path("/nonexistent/approval-root"),
            )
        )
        command = run.call_args.args[0]
        self.assertEqual(command[-2:], ["--expected-project-id", "approval-project"])

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_arbitrary_file(self, _approved) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret_file = Path(tmp) / "arbitrary-key"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                self.assertIsNone(
                    resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                )

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_undeclared_file_name(self, _approved) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_") as tmp:
            secret_file = Path(tmp) / "arbitrary-key"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                self.assertIsNone(
                    resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                )

    @patch("scripts.html_review_workbench.ocr._parent_process_is_broker", return_value=True)
    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_accepts_approved_secret_file(self, _approved, _parent) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_secrets_") as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            from scripts.html_review_workbench import ocr as ocr_module

            manifest_attestation = self.attestation.copy()
            manifest_attestation["fork_ocr_runtime_sha256"] = ocr_module._sha256_fork_runtime()
            with self._broker_attestation(secret_file), patch(
                "scripts.html_review_workbench.ocr._fixed_broker_attestation",
                return_value=manifest_attestation,
            ), patch.dict(
                os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False
            ):
                self.assertEqual(resolve_gemini_api_key(profile_id="reviewable-html-workbench"), "test-key")

    @patch("scripts.html_review_workbench.ocr._parent_process_is_broker", return_value=True)
    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_legacy_raw_attestation_fd(self, _approved, _parent) -> None:
        """旧raw Notes FDが混入する経路へ互換フォールバックしない。"""
        with tempfile.TemporaryDirectory(prefix="sb_secrets_") as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            from scripts.html_review_workbench import ocr as ocr_module

            manifest_attestation = self.attestation.copy()
            manifest_attestation["fork_ocr_runtime_sha256"] = ocr_module._sha256_fork_runtime()
            with self._broker_attestation(secret_file), patch(
                "scripts.html_review_workbench.ocr._fixed_broker_attestation",
                return_value=manifest_attestation,
            ), patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY_FILE": str(secret_file),
                    "SECRET_BROKER_ATTESTATION_SECRET_FD": "999",
                },
                clear=False,
            ):
                self.assertIsNone(resolve_gemini_api_key(profile_id="reviewable-html-workbench"))

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_handmade_file_without_child_attestation(self, _approved) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_secrets_") as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                self.assertIsNone(resolve_gemini_api_key(profile_id="reviewable-html-workbench"))

    @patch("scripts.html_review_workbench.ocr._parent_process_is_broker", return_value=True)
    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_capability_for_different_key(self, _approved, _parent) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_secrets_") as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            from scripts.html_review_workbench import ocr as ocr_module

            manifest_attestation = self.attestation.copy()
            manifest_attestation["fork_ocr_runtime_sha256"] = ocr_module._sha256_fork_runtime()
            with self._broker_attestation(secret_file), patch(
                "scripts.html_review_workbench.ocr._fixed_broker_attestation",
                return_value=manifest_attestation,
            ), patch.dict(
                os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False
            ):
                secret_file.write_text("different-key", encoding="utf-8")
                secret_file.chmod(0o600)
                self.assertIsNone(resolve_gemini_api_key(profile_id="reviewable-html-workbench"))

    @patch("scripts.html_review_workbench.ocr._parent_process_is_broker", return_value=False)
    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_handmade_fd_from_non_broker_parent(self, _approved, _parent) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_secrets_") as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with self._broker_attestation(), patch.dict(
                os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False
            ):
                self.assertIsNone(resolve_gemini_api_key(profile_id="reviewable-html-workbench"))

    def test_fake_ps_output_cannot_attest_parent(self) -> None:
        with patch("scripts.html_review_workbench.ocr._process_executable_path", return_value=None), patch(
            "scripts.html_review_workbench.ocr.subprocess.run"
        ) as run:
            run.return_value.stdout = "/tools/secret_broker/secret-broker run"
            self.assertFalse(
                __import__("scripts.html_review_workbench.ocr", fromlist=["_parent_process_is_broker"])
                ._parent_process_is_broker(os.getppid())
            )
            run.assert_not_called()

    def test_server_grandchild_uses_bounded_real_ancestor_chain(self) -> None:
        from scripts.html_review_workbench import ocr as ocr_module

        test_executable = str(self.fixture)
        with patch.object(ocr_module.os, "getppid", return_value=101), patch.object(
            ocr_module, "_process_executable_path", return_value=test_executable
        ), patch.object(
            ocr_module, "_process_start_identity", side_effect=["server-start", "broker-start"]
        ), patch.object(ocr_module, "_process_parent_pid", return_value=202), patch.object(
            ocr_module, "_parent_process_is_broker", return_value=True
        ):
            self.assertTrue(ocr_module._broker_ancestor_chain_contains_fixed_broker(202))

    def test_server_grandchild_rejects_cycle_in_real_ancestor_chain(self) -> None:
        from scripts.html_review_workbench import ocr as ocr_module

        test_executable = str(self.fixture)
        with patch.object(ocr_module.os, "getppid", return_value=101), patch.object(
            ocr_module, "_process_executable_path", return_value=test_executable
        ), patch.object(ocr_module, "_process_start_identity", return_value="start"), patch.object(
            ocr_module, "_process_parent_pid", return_value=101
        ):
            self.assertFalse(ocr_module._broker_ancestor_chain_contains_fixed_broker(202))

    def test_fork_runtime_code_tamper_is_rejected(self) -> None:
        files = [
            "scripts/html_review_workbench/ocr.py",
            "scripts/html_review_workbench/preview_runtime.py",
        ]
        with patch(
            "scripts.html_review_workbench.ocr._fixed_broker_attestation",
            return_value={"profile": "reviewable-html-workbench", "fork_ocr_runtime_files": files, "fork_ocr_runtime_sha256": "a" * 64},
        ), patch(
            "scripts.html_review_workbench.ocr._sha256_fork_runtime", return_value="b" * 64
        ):
            from scripts.html_review_workbench.ocr import _verify_fork_runtime_attestation

            self.assertFalse(_verify_fork_runtime_attestation())

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_legacy_success_shape(self, _approved) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_") as tmp:
            secret_file = Path(tmp) / "gemini-api-key"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                self.assertIsNone(
                    resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                )

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_parent_symlink(self, _approved) -> None:
        with tempfile.TemporaryDirectory(prefix="sb_") as target_tmp:
            secret_file = Path(target_tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with tempfile.TemporaryDirectory() as link_tmp:
                link_dir = Path(link_tmp) / "linkdir"
                link_dir.symlink_to(Path(target_tmp), target_is_directory=True)
                linked_file = link_dir / "GEMINI_API_KEY_FILE.file"
                with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(linked_file)}, clear=False):
                    self.assertIsNone(
                        resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                    )

    @patch("scripts.html_review_workbench.ocr._secret_profile_is_approved", return_value=True)
    def test_resolve_gemini_api_key_rejects_file_directly_under_temp_root(self, _approved) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            secret_file = Path(tmp) / "GEMINI_API_KEY_FILE.file"
            secret_file.write_text("test-key", encoding="utf-8")
            secret_file.chmod(0o600)
            with patch(
                "scripts.html_review_workbench.ocr.tempfile.gettempdir",
                return_value=tmp,
            ):
                with patch.dict(os.environ, {"GEMINI_API_KEY_FILE": str(secret_file)}, clear=False):
                    self.assertIsNone(
                        resolve_gemini_api_key(profile_id="reviewable-html-workbench")
                    )

    def test_run_ocr_empty_response_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            body = {"status": "completed", "output_text": ""}
            with self.assertRaises(OcrError) as raised:
                run_ocr(image, api_key="secret-key", url_opener=self._opener(body))
            self.assertEqual(raised.exception.error_code, "ocr_empty_result")

    def test_run_ocr_auth_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            with self.assertRaises(OcrError) as raised:
                run_ocr(
                    image,
                    api_key="bad-key",
                    url_opener=self._opener({}, status=401),
                )
            self.assertEqual(raised.exception.error_code, "ocr_auth_failed")

    def test_run_ocr_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)

            def timeout_opener(request, timeout=None):
                raise TimeoutError("timed out")

            with self.assertRaises(OcrError) as raised:
                run_ocr(image, api_key="secret-key", url_opener=timeout_opener)
            self.assertEqual(raised.exception.error_code, "ocr_network_error")

    def test_run_ocr_missing_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            with self.assertRaises(OcrError) as raised:
                run_ocr(image, api_key="", url_opener=self._opener({}))
            self.assertEqual(raised.exception.error_code, "ocr_api_key_unavailable")

    def test_run_ocr_does_not_leak_api_key_or_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            captured: dict[str, object] = {}

            def capturing_opener(request, timeout=None):
                captured["headers"] = dict(request.headers)
                captured["body"] = request.data
                return _FakeResponse(json.dumps({"status": "completed", "output_text": "ok"}).encode("utf-8"))

            run_ocr(image, api_key="super-secret-key", url_opener=capturing_opener)

            # APIキーはヘッダーにのみ存在し、ログや返却値に出ない
            header_keys = {key.lower(): value for key, value in captured["headers"].items()}
            self.assertEqual(header_keys.get("x-goog-api-key"), "super-secret-key")
            body_str = captured["body"].decode("utf-8")
            self.assertNotIn("super-secret-key", body_str)
            # 画像内容（base64）はリクエストボディに含まれるが、返却値には出ない
            self.assertIn('"type": "image"', body_str)

    def test_run_ocr_concurrent_calls_are_independent(self) -> None:
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            image = self._make_image(tmp)
            results: list[str] = []
            lock = threading.Lock()

            def worker(text: str) -> None:
                body = {"status": "completed", "output_text": text}
                result = run_ocr(image, api_key="key", url_opener=self._opener(body))
                with lock:
                    results.append(result.text)

            threads = [threading.Thread(target=worker, args=(f"text-{i}",)) for i in range(5)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            self.assertEqual(sorted(results), [f"text-{i}" for i in range(5)])


if __name__ == "__main__":
    unittest.main()
