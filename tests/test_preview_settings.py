from __future__ import annotations

import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.html_review_workbench import cli
from scripts.html_review_workbench.preview_server import PreviewConfigurationError, start_preview
from scripts.html_review_workbench.plan_preview import create_plan_preview, stop_plan_preview
from scripts.html_review_workbench.preview_settings import (
    PREVIEW_SETTINGS_PATH,
    load_preview_settings,
    resolve_preview_mode,
)


ROOT = Path(__file__).resolve().parents[1]


class PreviewSettingsTest(unittest.TestCase):
    def test_plugin_settings_default_to_local(self) -> None:
        self.assertEqual(PREVIEW_SETTINGS_PATH, ROOT / "preview-settings.json")
        settings = load_preview_settings()

        self.assertEqual(settings.schema_version, "1.2")
        self.assertEqual(settings.default_preview_mode, "local")
        self.assertEqual(settings.image_editor_app, "CLIP STUDIO PAINT.app")
        self.assertEqual(settings.gemini_model, "gemini-3.7-flash")
        self.assertFalse(settings.allow_shared_viewer_execution)
        self.assertEqual(settings.secret_broker_profile, "reviewable-html-workbench")
        self.assertEqual(settings.trusted_browser_ttl_days, 90)
        self.assertEqual(settings.access_request_ttl_minutes, 10)
        self.assertEqual(resolve_preview_mode(None), "local")

    def test_each_supported_default_mode_is_accepted(self) -> None:
        for mode in ("auto", "tailscale", "local", "lan"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "settings.json"
                path.write_text(
                    json.dumps(
                        {
                            "schema_version": "1.2",
                            "default_preview_mode": mode,
                            "image_editor_app": "CLIP STUDIO PAINT.app",
                            "gemini_model": "gemini-3.7-flash",
                            "allow_shared_viewer_execution": True,
                            "secret_broker_profile": "reviewable-html-workbench",
                            "trusted_browser_ttl_days": 90,
                            "access_request_ttl_minutes": 10,
                        }
                    ),
                    encoding="utf-8",
                )
                with patch(
                    "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                    path,
                ):
                    self.assertEqual(load_preview_settings().default_preview_mode, mode)

    def test_ttl_values_require_in_range_integers(self) -> None:
        base = {
            "schema_version": "1.2",
            "default_preview_mode": "lan",
            "image_editor_app": "CLIP STUDIO PAINT.app",
            "gemini_model": "gemini-3.7-flash",
            "allow_shared_viewer_execution": True,
            "secret_broker_profile": "reviewable-html-workbench",
            "trusted_browser_ttl_days": 90,
            "access_request_ttl_minutes": 10,
        }
        invalid_values = (
            ("trusted_browser_ttl_days", 0),
            ("trusted_browser_ttl_days", 366),
            ("trusted_browser_ttl_days", True),
            ("trusted_browser_ttl_days", 90.0),
            ("access_request_ttl_minutes", 0),
            ("access_request_ttl_minutes", 61),
            ("access_request_ttl_minutes", False),
            ("access_request_ttl_minutes", 10.0),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            for key, value in invalid_values:
                with self.subTest(key=key, value=value):
                    document = dict(base)
                    document[key] = value
                    path.write_text(json.dumps(document), encoding="utf-8")
                    with patch(
                        "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                        path,
                    ):
                        with self.assertRaises(PreviewConfigurationError):
                            load_preview_settings()

    def test_ttl_values_accept_the_approved_defaults(self) -> None:
        document = {
            "schema_version": "1.2",
            "default_preview_mode": "lan",
            "image_editor_app": "CLIP STUDIO PAINT.app",
            "gemini_model": "gemini-3.7-flash",
            "allow_shared_viewer_execution": True,
            "secret_broker_profile": "reviewable-html-workbench",
            "trusted_browser_ttl_days": 90,
            "access_request_ttl_minutes": 10,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with patch(
                "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                path,
            ):
                settings = load_preview_settings()
        self.assertEqual(settings.trusted_browser_ttl_days, 90)
        self.assertEqual(settings.access_request_ttl_minutes, 10)

    def test_editor_app_must_be_a_name_not_a_path_or_shell_expression(self) -> None:
        for editor_app in (
            "/Applications/CLIP STUDIO PAINT.app",
            "../CLIP STUDIO PAINT.app",
            "Applications/CLIP STUDIO PAINT.app",
            r"Applications\CLIP STUDIO PAINT.app",
            "CLIP STUDIO;PAINT.app",
            "CLIP STUDIO|PAINT.app",
        ):
            with self.subTest(editor_app=editor_app), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "settings.json"
                path.write_text(
                    json.dumps(
                        {
                            "schema_version": "1.2",
                            "default_preview_mode": "lan",
                            "image_editor_app": editor_app,
                            "gemini_model": "gemini-3.7-flash",
                            "allow_shared_viewer_execution": True,
                            "secret_broker_profile": "reviewable-html-workbench",
                            "trusted_browser_ttl_days": 90,
                            "access_request_ttl_minutes": 10,
                        }
                    ),
                    encoding="utf-8",
                )
                with patch(
                    "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                    path,
                ):
                    with self.assertRaises(PreviewConfigurationError):
                        load_preview_settings()

    def test_explicit_mode_bypasses_missing_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-missing-settings.json"
            with patch(
                "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                missing,
            ):
                for mode in ("auto", "tailscale", "local", "lan", "off"):
                    with self.subTest(mode=mode):
                        self.assertEqual(resolve_preview_mode(mode), mode)

    def test_invalid_settings_use_stable_error_without_path_details(self) -> None:
        invalid_documents = (
            "",
            "not-json",
            "[]",
            '{}',
            '{"schema_version":"1.0","default_preview_mode":"lan","extra":true}',
            '{"schema_version":"2.0","default_preview_mode":"lan"}',
            '{"schema_version":"1.0","default_preview_mode":"off"}',
            '{"schema_version":"1.0","default_preview_mode":"public"}',
            '{"schema_version":"1.0","default_preview_mode":true}',
            '{"schema_version":"1.0","schema_version":"1.0","default_preview_mode":"lan"}',
            '{"schema_version":"1.0","default_preview_mode":"lan","default_preview_mode":"local"}',
            '{"schema_version":"1.1","default_preview_mode":"lan"}',
            '{"schema_version":"1.1","default_preview_mode":"lan","image_editor_app":"CLIP STUDIO PAINT.app","gemini_model":"gemini-3.7-flash","allow_shared_viewer_execution":true}',
            '{"schema_version":"1.1","default_preview_mode":"lan","image_editor_app":"CLIP STUDIO PAINT.app","gemini_model":"gemini-3.7-flash","allow_shared_viewer_execution":"yes","secret_broker_profile":"reviewable-html-workbench"}',
        )
        with tempfile.TemporaryDirectory() as tmp:
            private_path = Path(tmp) / "private-settings.json"
            for document in invalid_documents:
                with self.subTest(document=document):
                    private_path.write_text(document, encoding="utf-8")
                    with patch(
                        "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                        private_path,
                    ):
                        with self.assertRaises(PreviewConfigurationError) as raised:
                            load_preview_settings()

                    self.assertEqual(raised.exception.error_code, "preview_config_invalid")
                    self.assertNotIn(str(private_path), str(raised.exception))

    def test_missing_and_oversized_settings_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-missing-settings.json"
            for path in (missing, Path(tmp) / "oversized-settings.json"):
                if path.name.startswith("oversized"):
                    path.write_text(" " * 4097, encoding="utf-8")
                with self.subTest(path=path.name), patch(
                    "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                    path,
                ):
                    with self.assertRaises(PreviewConfigurationError) as raised:
                        load_preview_settings()
                    self.assertEqual(raised.exception.error_code, "preview_config_invalid")
                    self.assertNotIn(str(path), str(raised.exception))

    def test_cli_parsers_keep_omitted_mode_distinct_and_plan_accepts_lan(self) -> None:
        parser = cli.build_parser()
        preview_args = parser.parse_args(["preview", "--root", "/tmp/out"])
        safe_preview_args = parser.parse_args(
            ["preview", "--root", "/tmp/out", "--disable-image-editor-launch"]
        )
        plan_args = parser.parse_args(["plan-preview", "--mode", "lan"])

        self.assertIsNone(preview_args.mode)
        self.assertFalse(preview_args.disable_image_editor_launch)
        self.assertTrue(safe_preview_args.disable_image_editor_launch)
        self.assertEqual(plan_args.mode, "lan")
        self.assertIsNone(parser.parse_args(["plan-preview"]).mode)

    def test_preview_cli_uses_configured_local_when_mode_is_omitted(self) -> None:
        args = argparse.Namespace(
            root="/tmp/out",
            mode=None,
            owner_session=None,
            owner_pid=None,
            idle_timeout=60,
            owner_grace=300,
            port=0,
        )
        session = SimpleNamespace(to_payload=lambda: {"status": "running", "mode": "local"})
        stdout = io.StringIO()
        with patch("scripts.html_review_workbench.cli.start_preview", return_value=session) as starter:
            with redirect_stdout(stdout):
                exit_code = cli.preview(args)

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["mode"], "local")
        self.assertEqual(starter.call_args.args[1], "local")
    def test_preview_cli_uses_configured_lan_when_mode_is_omitted(self) -> None:
        directory = self.enterContext(tempfile.TemporaryDirectory())
        settings = Path(directory) / "settings.json"
        payload = json.loads(PREVIEW_SETTINGS_PATH.read_text())
        payload["default_preview_mode"] = "lan"
        settings.write_text(json.dumps(payload))
        self.enterContext(patch(
            "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH", settings,
        ))
        args = argparse.Namespace(
            root="/tmp/out",
            mode=None,
            owner_session=None,
            owner_pid=None,
            idle_timeout=60,
            owner_grace=300,
            port=0,
        )
        session = SimpleNamespace(to_payload=lambda: {"status": "running", "mode": "lan"})
        stdout = io.StringIO()
        with patch("scripts.html_review_workbench.cli.start_preview", return_value=session) as starter:
            with redirect_stdout(stdout):
                exit_code = cli.preview(args)

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["mode"], "lan")
        self.assertEqual(starter.call_args.args[1], "lan")

    def test_preview_cli_explicit_auto_does_not_read_invalid_settings(self) -> None:
        args = argparse.Namespace(
            root="/tmp/out",
            mode="auto",
            owner_session=None,
            owner_pid=None,
            idle_timeout=60,
            owner_grace=300,
            port=0,
        )
        session = SimpleNamespace(to_payload=lambda: {"status": "running", "mode": "auto"})
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"
            with patch(
                "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                missing,
            ), patch("scripts.html_review_workbench.cli.start_preview", return_value=session) as starter:
                with redirect_stdout(io.StringIO()):
                    exit_code = cli.preview(args)

        self.assertEqual(exit_code, 0)
        self.assertEqual(starter.call_args.args[1], "auto")

    def test_preview_cli_config_error_has_stable_safe_payload(self) -> None:
        args = argparse.Namespace(
            root="/tmp/private-preview-root",
            mode=None,
            owner_session=None,
            owner_pid=None,
            idle_timeout=60,
            owner_grace=300,
            port=0,
        )
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-settings.json"
            stdout = io.StringIO()
            with patch(
                "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                missing,
            ), redirect_stdout(stdout):
                exit_code = cli.preview(args)

        payload = json.loads(stdout.getvalue())
        self.assertEqual(exit_code, 2)
        self.assertEqual(payload["error_code"], "preview_config_invalid")
        self.assertNotIn(str(missing), stdout.getvalue())
        self.assertNotIn(args.root, stdout.getvalue())

    def test_plan_preview_cli_omitted_mode_passes_configured_local(self) -> None:
        seen: dict[str, object] = {}
        result_holder: list[object] = []

        def fake_start_preview(root: Path, mode: str, idle_timeout: float) -> SimpleNamespace:
            seen["mode"] = mode
            return SimpleNamespace(
                url="http://127.0.0.1:54321/index.html",
                pid=12345,
                process=None,
            )

        def create_with_fake(payload: dict[str, object], ttl: float, mode: str | None) -> object:
            result = create_plan_preview(
                payload,
                ttl=ttl,
                mode=mode,
                preview_starter=fake_start_preview,
                cleanup_starter=lambda root, pid, ttl: None,
            )
            result_holder.append(result)
            return result

        args = argparse.Namespace(payload="-", ttl=60, mode=None)
        stdout = io.StringIO()
        try:
            with patch(
                "scripts.html_review_workbench.cli.read_plan_preview_payload",
                return_value={"source_text": "# Local plan\n\n## Step\n本文"},
            ), patch(
                "scripts.html_review_workbench.cli.create_plan_preview",
                side_effect=create_with_fake,
            ), redirect_stdout(stdout):
                exit_code = cli.plan_preview(args)
        finally:
            for result in result_holder:
                stop_plan_preview(result.root)

        self.assertEqual(exit_code, 0)
        self.assertEqual(seen["mode"], "local")
        self.assertEqual(json.loads(stdout.getvalue())["status"], "running")
    def test_plan_preview_cli_omitted_mode_passes_configured_lan(self) -> None:
        directory = self.enterContext(tempfile.TemporaryDirectory())
        settings = Path(directory) / "settings.json"
        payload = json.loads(PREVIEW_SETTINGS_PATH.read_text())
        payload["default_preview_mode"] = "lan"
        settings.write_text(json.dumps(payload))
        self.enterContext(patch(
            "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH", settings,
        ))
        seen: dict[str, object] = {}
        result_holder: list[object] = []

        def fake_start_preview(root: Path, mode: str, idle_timeout: float) -> SimpleNamespace:
            seen["mode"] = mode
            return SimpleNamespace(
                url="http://192.168.13.10:54321/index.html",
                pid=12345,
                process=None,
            )

        def create_with_fake(payload: dict[str, object], ttl: float, mode: str | None) -> object:
            result = create_plan_preview(
                payload,
                ttl=ttl,
                mode=mode,
                preview_starter=fake_start_preview,
                cleanup_starter=lambda root, pid, ttl: None,
            )
            result_holder.append(result)
            return result

        args = argparse.Namespace(payload="-", ttl=60, mode=None)
        stdout = io.StringIO()
        try:
            with patch(
                "scripts.html_review_workbench.cli.read_plan_preview_payload",
                return_value={"source_text": "# LAN plan\n\n## Step\n本文"},
            ), patch(
                "scripts.html_review_workbench.cli.create_plan_preview",
                side_effect=create_with_fake,
            ), redirect_stdout(stdout):
                exit_code = cli.plan_preview(args)
        finally:
            for result in result_holder:
                stop_plan_preview(result.root)

        self.assertEqual(exit_code, 0)
        self.assertEqual(seen["mode"], "lan")
        self.assertEqual(json.loads(stdout.getvalue())["status"], "running")

    def test_plan_preview_cli_explicit_modes_bypass_missing_settings(self) -> None:
        for explicit_mode in ("auto", "tailscale", "local", "lan"):
            with self.subTest(mode=explicit_mode), tempfile.TemporaryDirectory() as tmp:
                seen: dict[str, object] = {}
                result_holder: list[object] = []
                missing = Path(tmp) / "private-missing-settings.json"

                def fake_start_preview(root: Path, mode: str, idle_timeout: float) -> SimpleNamespace:
                    seen["mode"] = mode
                    return SimpleNamespace(
                        url="http://127.0.0.1:54321/index.html",
                        pid=12345,
                        process=None,
                    )

                def create_with_fake(payload: dict[str, object], ttl: float, mode: str | None) -> object:
                    result = create_plan_preview(
                        payload,
                        ttl=ttl,
                        mode=mode,
                        preview_starter=fake_start_preview,
                        cleanup_starter=lambda root, pid, ttl: None,
                    )
                    result_holder.append(result)
                    return result

                args = argparse.Namespace(payload="-", ttl=60, mode=explicit_mode)
                try:
                    with patch(
                        "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                        missing,
                    ), patch(
                        "scripts.html_review_workbench.cli.read_plan_preview_payload",
                        return_value={"source_text": "# Explicit mode\n\n## Step\n本文"},
                    ), patch(
                        "scripts.html_review_workbench.cli.create_plan_preview",
                        side_effect=create_with_fake,
                    ), redirect_stdout(io.StringIO()):
                        exit_code = cli.plan_preview(args)
                finally:
                    for result in result_holder:
                        stop_plan_preview(result.root)

                self.assertEqual(exit_code, 0)
                self.assertEqual(seen["mode"], explicit_mode)

    def test_plan_preview_cli_missing_settings_returns_stable_error(self) -> None:
        args = argparse.Namespace(payload="-", ttl=60, mode=None)
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "private-missing-settings.json"
            stdout = io.StringIO()
            with patch(
                "scripts.html_review_workbench.preview_settings.PREVIEW_SETTINGS_PATH",
                missing,
            ), patch(
                "scripts.html_review_workbench.cli.read_plan_preview_payload",
                return_value={"source_text": "# Invalid settings"},
            ), redirect_stdout(stdout):
                exit_code = cli.plan_preview(args)

        payload = json.loads(stdout.getvalue())
        self.assertEqual(exit_code, 2)
        self.assertEqual(payload["error_code"], "preview_config_invalid")
        self.assertNotIn(str(missing), stdout.getvalue())

    def test_start_preview_omitted_mode_resolves_shared_settings_before_bind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch(
                "scripts.html_review_workbench.preview_server.resolve_preview_mode",
                return_value="lan",
            ) as resolver, patch(
                "scripts.html_review_workbench.preview_server.resolve_binds",
                side_effect=PreviewConfigurationError("stop"),
            ) as bind_resolver:
                with self.assertRaisesRegex(PreviewConfigurationError, "stop"):
                    start_preview(root)

        resolver.assert_called_once_with(None)
        bind_resolver.assert_called_once_with("lan")


if __name__ == "__main__":
    unittest.main()
