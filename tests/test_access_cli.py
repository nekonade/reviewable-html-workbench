from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from scripts.html_review_workbench.access_registry import AccessRegistry
from scripts.html_review_workbench.cli import main


class AccessCliTest(unittest.TestCase):
    def test_list_and_approval_require_user_flag_without_exposing_proofs(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            path = Path(tempdir) / "access.sqlite3"
            registry = AccessRegistry(path)
            item, _ = registry.create_request(
                session_id="0123456789abcdef0123456789abcdef",
                device_credential="A" * 43,
                session_credential="B" * 43,
            )
            output = StringIO()
            with redirect_stdout(output), patch(
                "scripts.html_review_workbench.cli.default_registry_path", return_value=path
            ):
                self.assertEqual(main_args(("access-requests", "list")), 0)
            listed = json.loads(output.getvalue())
            self.assertEqual(listed[0]["number"], 1)
            self.assertEqual(listed[0]["request_id"], item.request_id)
            self.assertNotIn("A" * 43, output.getvalue())
            self.assertNotIn("B" * 43, output.getvalue())

            output = StringIO()
            with redirect_stdout(output):
                with patch("scripts.html_review_workbench.cli.default_registry_path", return_value=path):
                    self.assertEqual(
                        main_args(
                            (
                                "access-requests",
                                "approve",
                                "--request-id",
                                item.request_id,
                                "--requested-at",
                                item.requested_at,
                            )
                        ),
                        2,
                    )
            self.assertIn("--user-approved", output.getvalue())

            output = StringIO()
            with redirect_stdout(output):
                with patch("scripts.html_review_workbench.cli.default_registry_path", return_value=path):
                    self.assertEqual(
                        main_args(
                            (
                                "access-requests",
                                "reject",
                                "--request-id",
                                item.request_id,
                                "--requested-at",
                                item.requested_at,
                            )
                        ),
                        2,
                    )
            self.assertIn("--user-approved", output.getvalue())

            registry.approve(request_id=item.request_id, requested_at=item.requested_at)
            output = StringIO()
            with redirect_stdout(output):
                with patch("scripts.html_review_workbench.cli.default_registry_path", return_value=path):
                    self.assertEqual(
                        main_args(
                            (
                                "trusted-devices",
                                "revoke",
                                "--request-id",
                                item.request_id,
                            )
                        ),
                        2,
                    )
            self.assertIn("--user-approved", output.getvalue())


def main_args(argv: tuple[str, ...]) -> int:
    from unittest.mock import patch

    with patch("sys.argv", ["html-review-workbench", *argv]):
        return main()
