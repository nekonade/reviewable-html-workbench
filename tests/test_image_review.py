"""画像コピー&レビュー機能のテスト。"""

from __future__ import annotations

import os
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from scripts.html_review_workbench.image_review import (
    ImageReviewError,
    create_image_review,
    open_image_review_copy,
    resolve_image_review_copy,
)


class ImageReviewTest(unittest.TestCase):
    def _make_bundle(self, tmp: str) -> Path:
        root = Path(tmp)
        images_dir = root / "assets" / "images"
        images_dir.mkdir(parents=True)
        (images_dir / "sample.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        (root / "index.html").write_text('<h1>Preview</h1><img src="assets/images/sample.png">', encoding="utf-8")
        (root / "renderer-manifest.json").write_text(
            json.dumps(
                {
                    "image_assets": [
                        {
                            "image_id": "img-block-1",
                            "path": "assets/images/sample.png",
                            "extension": "png",
                            "mime": "image/png",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return root

    def test_create_image_review_copies_registered_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            result = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )

            self.assertTrue(result.review_id.startswith("img_"))
            self.assertEqual(result.image_id, "img-block-1")
            self.assertEqual(result.extension, "png")
            self.assertFalse(result.launched)
            copy = root / result.copy_path
            self.assertTrue(copy.is_file())
            self.assertEqual(copy.read_bytes(), (root / "assets/images/sample.png").read_bytes())
            # 元画像は変更されない
            self.assertEqual((root / "assets/images/sample.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_create_image_review_duplicate_names_get_unique_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            first = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )
            second = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )

            self.assertNotEqual(first.review_id, second.review_id)
            self.assertNotEqual(first.copy_path, second.copy_path)
            self.assertTrue((root / first.copy_path).is_file())
            self.assertTrue((root / second.copy_path).is_file())

    def test_create_image_review_raises_on_empty_copy(self) -> None:
        """コピー先が空（サイズ0）なら image_review_copy_failed を投げる。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.shutil.copy2") as copy2:
                copy2.side_effect = lambda _src, dst: Path(dst).write_bytes(b"")
                with self.assertRaises(ImageReviewError) as raised:
                    create_image_review(
                        root,
                        image_id="img-block-1",
                        relative_path="assets/images/sample.png",
                        extension="png",
                        launch_editor=False,
                    )
            self.assertEqual(raised.exception.error_code, "image_review_copy_failed")

    def test_create_image_review_raises_on_mismatched_copy(self) -> None:
        """コピー先のバイト列がコピー元と一致しない場合は image_review_copy_failed を投げる。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.shutil.copy2") as copy2:
                copy2.side_effect = lambda _src, dst: Path(dst).write_bytes(b"corrupted")
                with self.assertRaises(ImageReviewError) as raised:
                    create_image_review(
                        root,
                        image_id="img-block-1",
                        relative_path="assets/images/sample.png",
                        extension="png",
                        launch_editor=False,
                    )
            self.assertEqual(raised.exception.error_code, "image_review_copy_failed")

    def test_create_image_review_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="../outside.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_invalid_path")

    def test_create_image_review_rejects_absolute_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path=str(root / "assets/images/sample.png"),
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_invalid_path")

    def test_create_image_review_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            outside = Path(tmp) / "outside.png"
            outside.write_bytes(b"outside")
            images_dir = root / "assets" / "images"
            (images_dir / "link.png").symlink_to(outside)

            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/link.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_symlink_rejected")

    def test_create_image_review_rejects_hardlinked_registered_source(self) -> None:
        """登録済みassets/imagesのsource自体が外部hardlinkならコピーしない。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            outside = Path(tmp) / "outside.png"
            outside.write_bytes(b"outside")
            linked_source = root / "assets" / "images" / "linked.png"
            os.link(outside, linked_source)

            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/linked.png",
                    extension="png",
                    launch_editor=False,
                )

            self.assertEqual(raised.exception.error_code, "image_review_hardlink_rejected")
            reviews_dir = root / "annotations" / "image-reviews"
            self.assertFalse(reviews_dir.exists())

    def test_create_image_review_rejects_symlink_parent_directories(self) -> None:
        """annotationsとimage-reviewsの親symlink経由の作成を拒否する。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            outside_annotations = Path(tmp) / "outside-annotations"
            (outside_annotations / "image-reviews").mkdir(parents=True)
            (root / "annotations").symlink_to(outside_annotations, target_is_directory=True)

            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_symlink_rejected")

        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            outside_reviews = Path(tmp) / "outside-reviews"
            outside_reviews.mkdir()
            annotations = root / "annotations"
            annotations.mkdir()
            (annotations / "image-reviews").symlink_to(outside_reviews, target_is_directory=True)

            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_symlink_rejected")

    def test_create_image_review_rejects_existing_copy_collision(self) -> None:
        """UUID衝突で既存regular fileを上書きしない。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            copy_dir = root / "annotations" / "image-reviews"
            copy_dir.mkdir(parents=True)
            fixed_uuid = uuid.UUID("12345678123456781234567812345678")
            destination = copy_dir / "img_123456781234.png"
            destination.write_bytes(b"existing")
            with patch(
                "scripts.html_review_workbench.image_review.uuid.uuid4",
                return_value=fixed_uuid,
            ):
                with self.assertRaises(ImageReviewError) as raised:
                    create_image_review(
                        root,
                        image_id="img-block-1",
                        relative_path="assets/images/sample.png",
                        extension="png",
                        launch_editor=False,
                    )
            self.assertEqual(raised.exception.error_code, "image_review_copy_collision")
            self.assertEqual(destination.read_bytes(), b"existing")

    def test_create_image_review_rejects_existing_hardlink_destination(self) -> None:
        """既存hardlink inodeをcopy先として使用しない。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            copy_dir = root / "annotations" / "image-reviews"
            copy_dir.mkdir(parents=True)
            fixed_uuid = uuid.UUID("12345678123456781234567812345678")
            inode_source = Path(tmp) / "inode-source"
            inode_source.write_bytes(b"existing")
            destination = copy_dir / "img_123456781234.png"
            os.link(inode_source, destination)
            with patch(
                "scripts.html_review_workbench.image_review.uuid.uuid4",
                return_value=fixed_uuid,
            ):
                with self.assertRaises(ImageReviewError) as raised:
                    create_image_review(
                        root,
                        image_id="img-block-1",
                        relative_path="assets/images/sample.png",
                        extension="png",
                        launch_editor=False,
                    )
            self.assertEqual(raised.exception.error_code, "image_review_hardlink_rejected")

    def test_create_image_review_rejects_unregistered_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            (root / "unregistered.png").write_bytes(b"data")
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="unregistered.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_not_registered")

    def test_create_image_review_rejects_client_path_for_different_image_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/other.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_asset_mismatch")

    def test_create_image_review_rejects_hidden_manifest_asset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            (root / "assets" / "images" / "hidden.png").write_bytes(
                b"\x89PNG\r\n\x1a\n" + b"0" * 16
            )
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="hidden-image",
                    relative_path="assets/images/hidden.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_not_registered")

    def test_create_image_review_rejects_manifest_mime_spoof(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            manifest = json.loads((root / "renderer-manifest.json").read_text(encoding="utf-8"))
            manifest["image_assets"][0]["mime"] = "image/jpeg"
            (root / "renderer-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_mime_mismatch")

    def test_create_image_review_rejects_invalid_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="exe",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_unsupported_extension")

    def test_create_image_review_rejects_invalid_image_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with self.assertRaises(ImageReviewError) as raised:
                create_image_review(
                    root,
                    image_id="../bad",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    launch_editor=False,
                )
            self.assertEqual(raised.exception.error_code, "image_review_invalid_image_id")

    def test_create_image_review_launches_editor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                run.return_value = _CompletedProcess(0, "")
                result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="CLIP STUDIO PAINT.app",
                    launch_editor=True,
                )
            self.assertTrue(result.launched)
            self.assertEqual(result.warning, "")
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/usr/bin/open", "-a", "CLIP STUDIO PAINT.app", str((root / result.copy_path).resolve())],
            )
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertEqual(run.call_args.kwargs.get("timeout"), 30)

    def test_create_image_review_does_not_resolve_editor_app_path(self) -> None:
        """アプリの配置を探索せず、指定したアプリ名をそのままLaunchServicesへ渡す。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                run.return_value = _CompletedProcess(0, "")
                result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="My Editor",
                    launch_editor=True,
                )
            self.assertTrue(result.launched)
            self.assertEqual(result.warning, "")
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/usr/bin/open", "-a", "My Editor.app", str((root / result.copy_path).resolve())],
            )

    def test_open_image_review_copy_reuses_existing_copy(self) -> None:
        """下書きの「画像を開く」は既存コピーをそのまま起動する。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            created = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                run.return_value = _CompletedProcess(0, "")
                result = open_image_review_copy(
                    root,
                    image_id="img-block-1",
                    relative_path=created.copy_path,
                    extension="png",
                    editor_app="My Editor.app",
                    launch_editor=True,
                )
            self.assertTrue(result.launched)
            self.assertEqual(result.relative_path, created.copy_path)
            self.assertEqual(result.copy_path, created.copy_path)
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/usr/bin/open", "-a", "My Editor.app", str((root / created.copy_path).resolve())],
            )

    def test_create_image_review_rejects_unsafe_editor_app_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            invalid_values = (
                "/Applications/My Editor.app",
                "../My Editor.app",
                "My/Editor.app",
                r"My\Editor.app",
                "My;Editor.app",
                "My|Editor.app",
                "My`Editor.app",
                "My$Editor.app",
            )
            for editor_app in invalid_values:
                with self.subTest(editor_app=editor_app), patch(
                    "scripts.html_review_workbench.image_review.subprocess.run"
                ) as run:
                    result = create_image_review(
                        root,
                        image_id="img-block-1",
                        relative_path="assets/images/sample.png",
                        extension="png",
                        editor_app=editor_app,
                        launch_editor=True,
                    )
                    self.assertFalse(result.launched)
                    self.assertIn("invalid editor application", result.warning)
                    run.assert_not_called()

    def test_create_image_review_reports_launch_failure_with_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                run.return_value = _CompletedProcess(1, "Unable to find application")
                result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="CLIP STUDIO PAINT.app",
                    launch_editor=True,
                )
            self.assertFalse(result.launched)
            self.assertIn("起動に失敗", result.warning)
            self.assertIn("コピーは保持", result.warning)
            self.assertIn("再試行", result.warning)
            self.assertNotIn("Unable to find application", result.warning)
            copy = root / result.copy_path
            self.assertTrue(copy.is_file())
            self.assertEqual(copy.read_bytes(), (root / "assets/images/sample.png").read_bytes())
            # timeoutは安全な定型文でコピー保持と再試行案内を確認する。
            import subprocess as _sp_v5
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run2:
                run2.side_effect = _sp_v5.TimeoutExpired(cmd=["/usr/bin/open"], timeout=30)
                timeout_result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="CLIP STUDIO PAINT.app",
                    launch_editor=True,
                )
            self.assertFalse(timeout_result.launched)
            self.assertIn("タイムアウト", timeout_result.warning)
            self.assertIn("コピーは保持", timeout_result.warning)
            self.assertTrue((root / timeout_result.copy_path).is_file())
            # OSErrorも例外転載せず安全な定型文でコピー保持を確認する。
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run3:
                run3.side_effect = OSError("no such file")
                os_result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="CLIP STUDIO PAINT.app",
                    launch_editor=True,
                )
            self.assertFalse(os_result.launched)
            self.assertIn("起動に失敗", os_result.warning)
            self.assertNotIn("no such file", os_result.warning)
            self.assertTrue((root / os_result.copy_path).is_file())

    def test_create_image_review_falls_back_to_launch_services(self) -> None:
        """未登録のアプリ名でもLaunchServicesへそのまま渡す。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                run.return_value = _CompletedProcess(0, "")
                result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="SomeOtherEditor.app",
                    launch_editor=True,
                )
            self.assertTrue(result.launched)
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                ["/usr/bin/open", "-a", "SomeOtherEditor.app", str((root / result.copy_path).resolve())],
            )

    def test_create_image_review_does_not_launch_arbitrary_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            with patch("scripts.html_review_workbench.image_review.subprocess.run") as run:
                result = create_image_review(
                    root,
                    image_id="img-block-1",
                    relative_path="assets/images/sample.png",
                    extension="png",
                    editor_app="../../bin/evil",
                    launch_editor=True,
                )
            self.assertFalse(result.launched)
            self.assertIn("invalid editor application", result.warning)
            run.assert_not_called()

    def test_resolve_image_review_copy_validates_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            result = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )
            resolved = resolve_image_review_copy(root, result.copy_path)
            self.assertTrue(resolved.is_file())

            with self.assertRaises(ImageReviewError):
                resolve_image_review_copy(root, "../outside.png")

    def test_resolve_image_review_copy_rejects_outside_review_dir(self) -> None:
        """annotations/image-reviews/ 配下以外のファイルは拒否される。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            annotations = root / "annotations"
            annotations.mkdir(parents=True, exist_ok=True)
            (annotations / "comments.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ImageReviewError) as raised:
                resolve_image_review_copy(root, "annotations/comments.json")
            self.assertEqual(raised.exception.error_code, "image_review_invalid_path")

    def test_resolve_image_review_copy_rejects_non_image_extension(self) -> None:
        """画像以外の拡張子のファイルは拒否される。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            image_reviews = root / "annotations" / "image-reviews"
            image_reviews.mkdir(parents=True, exist_ok=True)
            (image_reviews / "payload.txt").write_text("data", encoding="utf-8")
            with self.assertRaises(ImageReviewError) as raised:
                resolve_image_review_copy(root, "annotations/image-reviews/payload.txt")
            self.assertEqual(raised.exception.error_code, "image_review_invalid_path")

    def test_resolve_image_review_copy_rejects_symlink_parent(self) -> None:
        """レビューコピーまでの親ディレクトリがsymlinkなら拒否する。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            outside_annotations = Path(tmp) / "outside-annotations"
            outside_reviews = outside_annotations / "image-reviews"
            outside_reviews.mkdir(parents=True)
            (outside_reviews / "copy.png").write_bytes(b"outside")
            (root / "annotations").symlink_to(outside_annotations, target_is_directory=True)

            with self.assertRaises(ImageReviewError) as raised:
                resolve_image_review_copy(root, "annotations/image-reviews/copy.png")
            self.assertEqual(raised.exception.error_code, "image_review_symlink_rejected")

    def test_resolve_image_review_copy_rejects_hardlink(self) -> None:
        """レビューコピーがhardlinkなら拒否する。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            result = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )
            copy_path = root / result.copy_path
            hardlink_path = copy_path.with_name("hardlink.png")
            os.link(copy_path, hardlink_path)

            with self.assertRaises(ImageReviewError) as raised:
                resolve_image_review_copy(root, result.copy_path)
            self.assertEqual(raised.exception.error_code, "image_review_hardlink_rejected")

    def test_resolve_image_review_copy_accepts_review_copy(self) -> None:
        """正しい画像レビューコピーは解決できる。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bundle(tmp)
            result = create_image_review(
                root,
                image_id="img-block-1",
                relative_path="assets/images/sample.png",
                extension="png",
                launch_editor=False,
            )
            resolved = resolve_image_review_copy(root, result.copy_path)
            self.assertTrue(resolved.is_file())


class _CompletedProcess:
    """subprocess.run のモック戻り値。"""

    def __init__(self, returncode: int, stderr: str) -> None:
        self.returncode = returncode
        self.stderr = stderr


def _remove_tree(path: Path) -> None:
    """テスト用に一時ディレクトリツリーを安全に削除する。"""
    import shutil

    if path.exists():
        shutil.rmtree(path)


if __name__ == "__main__":
    unittest.main()
