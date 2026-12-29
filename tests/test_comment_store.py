from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.html_review_workbench.comment_store import (
    CommentStore,
    CommentStoreError,
    empty_comments,
    resolve_comments_path,
)


class CommentStoreTest(unittest.TestCase):
    def test_comment_store_writes_threads_replies_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))

            thread = store.add_thread(
                document_id="doc-1",
                block_id="overview",
                selected_text="selected text",
                prefix="before ",
                suffix=" after",
                comment="Please clarify this.",
                created_at="2026-05-17T00:00:00+00:00",
            )
            reply = store.add_reply(
                document_id="doc-1",
                thread_id=thread["id"],
                author="codex",
                role="agent",
                kind="clarification_request",
                body="Which audience should this target?",
                created_at="2026-05-17T00:01:00+00:00",
            )
            agent_reply_payload = store.read("doc-1")
            self.assertEqual(agent_reply_payload["comments"][0]["status"], "needs_user_reply")
            store.add_reply(
                document_id="doc-1",
                thread_id=thread["id"],
                author="user",
                role="user",
                kind="note",
                body="Target product reviewers.",
                created_at="2026-05-17T00:02:00+00:00",
            )
            user_reply_payload = store.read("doc-1")
            self.assertEqual(user_reply_payload["comments"][0]["status"], "needs_agent_review")
            updated = store.update_status(document_id="doc-1", thread_id=thread["id"], status="needs_user_reply")

            payload = store.read("doc-1")

            self.assertEqual(payload["document_id"], "doc-1")
            self.assertEqual(payload["comments"][0]["id"], thread["id"])
            self.assertEqual(payload["comments"][0]["replies"][0]["id"], reply["id"])
            self.assertEqual(len(payload["comments"][0]["replies"]), 2)
            self.assertEqual(updated["status"], "needs_user_reply")

    def test_comment_store_rejects_paths_outside_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            with self.assertRaisesRegex(CommentStoreError, "relative"):
                resolve_comments_path(root, str(root / "comments.json"))
            with self.assertRaisesRegex(CommentStoreError, "parent traversal"):
                resolve_comments_path(root, "../comments.json")

    def test_comment_store_validates_payload_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            payload = empty_comments("doc-1")
            payload["comments"].append(
                {
                    "id": "cmt-invalid",
                    "document_id": "doc-1",
                    "block_id": "overview",
                    "selected_text": "selection",
                    "comment": "body",
                    "status": "waiting",
                    "created_at": "2026-05-17T00:00:00+00:00",
                    "replies": [],
                }
            )

            with self.assertRaisesRegex(CommentStoreError, "status"):
                store.write(payload)

    def test_initialize_creates_comments_with_expected_document_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))

            store.initialize("example-review")

            payload = json.loads(store.path.read_text(encoding="utf-8"))
            self.assertEqual(payload, empty_comments("example-review"))

    def test_initialize_migrates_only_empty_document_id_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.write(empty_comments("document"))

            store.initialize("example-review")

            payload = json.loads(store.path.read_text(encoding="utf-8"))
            self.assertEqual(payload, empty_comments("example-review"))

    def test_initialize_preserves_matching_existing_comments_exactly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            thread = store.add_thread(
                document_id="example-review",
                block_id="overview",
                selected_text="selected text",
                comment="Keep this comment.",
            )
            before = store.path.read_bytes()

            store.initialize("example-review")

            self.assertEqual(store.path.read_bytes(), before)
            self.assertEqual(store.read("example-review")["comments"][0]["id"], thread["id"])

    def test_initialize_rejects_non_empty_document_id_mismatch_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_thread(
                document_id="old-review",
                block_id="overview",
                selected_text="selected text",
                comment="Do not overwrite this comment.",
            )
            before = store.path.read_bytes()

            with self.assertRaises(CommentStoreError) as raised:
                store.initialize("example-review")

            self.assertEqual(raised.exception.error_code, "comments_document_id_mismatch")
            self.assertEqual(store.path.read_bytes(), before)

    def test_read_rejects_thread_document_id_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            payload = empty_comments("example-review")
            payload["comments"].append(
                {
                    "id": "cmt-wrong-document",
                    "document_id": "other-review",
                    "block_id": "overview",
                    "selected_text": "selection",
                    "prefix": "",
                    "suffix": "",
                    "comment": "This thread belongs elsewhere.",
                    "status": "needs_agent_review",
                    "created_at": "2026-08-03T00:00:00+00:00",
                    "replies": [],
                }
            )
            store.path.parent.mkdir(parents=True)
            store.path.write_text(json.dumps(payload), encoding="utf-8")
            before = store.path.read_bytes()

            with self.assertRaises(CommentStoreError) as raised:
                store.read("example-review")

            self.assertEqual(raised.exception.error_code, "comments_document_id_mismatch")
            self.assertEqual(store.path.read_bytes(), before)

    def test_add_image_review_creates_draft_thread(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            thread = store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )

            self.assertTrue(thread["draft"])
            self.assertEqual(thread["anchor"], {"kind": "image", "image_id": "img-block-1"})
            self.assertEqual(thread["image_review"]["relative_path"], "annotations/image-reviews/img_abc123.png")
            self.assertEqual(thread["image_review"]["extension"], "png")
            self.assertEqual(thread["comment"], "")

            payload = store.read("doc-1")
            self.assertEqual(payload["comments"][0]["id"], thread["id"])

    def test_image_review_draft_can_be_saved_with_comment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["comment"] = "この画像の色を調整してください"
            payload["comments"][0]["draft"] = False
            store.write(payload)

            payload = store.read("doc-1")
            self.assertFalse(payload["comments"][0]["draft"])
            self.assertEqual(payload["comments"][0]["comment"], "この画像の色を調整してください")

    def test_image_review_saved_without_comment_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["draft"] = False
            payload["comments"][0]["comment"] = ""
            with self.assertRaises(CommentStoreError):
                store.write(payload)

    def test_make_image_review_thread_validates_anchor_image_id_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["image_review"]["image_id"] = "different-id"
            with self.assertRaises(CommentStoreError):
                store.write(payload)

    def test_image_review_relative_path_rejects_parent_traversal(self) -> None:
        """`..` を含む relative_path は保存時に拒否される。"""
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["image_review"]["relative_path"] = "../outside.png"
            with self.assertRaises(CommentStoreError):
                store.write(payload)

    def test_image_review_relative_path_rejects_absolute_path(self) -> None:
        """絶対パスの relative_path は保存時に拒否される。"""
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["image_review"]["relative_path"] = "/etc/passwd"
            with self.assertRaises(CommentStoreError):
                store.write(payload)

    def test_image_review_relative_path_rejects_outside_review_dir(self) -> None:
        """annotations/image-reviews/ 配下以外の relative_path は保存時に拒否される。"""
        with tempfile.TemporaryDirectory() as tmp:
            store = CommentStore(Path(tmp))
            store.add_image_review(
                document_id="doc-1",
                block_id="image-block",
                image_id="img-block-1",
                relative_path="annotations/image-reviews/img_abc123.png",
                extension="png",
            )
            payload = store.read("doc-1")
            payload["comments"][0]["image_review"]["relative_path"] = "annotations/comments.json"
            with self.assertRaises(CommentStoreError):
                store.write(payload)


if __name__ == "__main__":
    unittest.main()
