"""index.html の実内容に基づく更新通知テスト。"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path
import unittest
from unittest import mock

from scripts.html_review_workbench.event_bus import EventBus
from scripts.html_review_workbench.preview_runtime import (
    DocumentRevisionTracker,
    _start_document_file_watcher,
)


class DocumentRevisionTrackerTest(unittest.TestCase):
    def test_initial_and_same_content_are_no_op(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_text("<h1>initial</h1>", encoding="utf-8")
            event_bus = EventBus()
            tracker = DocumentRevisionTracker(root, event_bus)

            result = tracker.publish_if_changed(source="agent", message="更新済み")

            self.assertFalse(result["changed"])
            self.assertEqual(result["reason"], "document_not_changed")
            self.assertEqual(event_bus.last_id, 0)

    def test_changed_content_is_published_once_per_current_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            index_path = root / "index.html"
            index_path.write_text("<h1>initial</h1>", encoding="utf-8")
            event_bus = EventBus()
            tracker = DocumentRevisionTracker(root, event_bus)

            index_path.write_text("<h1>updated</h1>", encoding="utf-8")
            first = tracker.publish_if_changed(source="agent", message="更新済み")
            duplicate = tracker.publish_if_changed(source="file_watcher")

            self.assertTrue(first["changed"])
            self.assertFalse(duplicate["changed"])
            self.assertEqual(duplicate["reason"], "document_not_changed")
            self.assertEqual(event_bus.last_id, 1)
            event = next(event_bus.subscribe(last_event_id=0))
            self.assertEqual(event.type, "document_updated")
            self.assertEqual(event.data["source"], "agent")
            self.assertEqual(event.data["message"], "更新済み")
            self.assertEqual(event.data["revision"], first["revision"])

    def test_unstable_candidate_is_not_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_text("<h1>initial</h1>", encoding="utf-8")
            event_bus = EventBus()
            tracker = DocumentRevisionTracker(root, event_bus)
            initial_revision = tracker.revision

            with mock.patch.object(
                tracker,
                "_read_current_revision",
                side_effect=("candidate-a", "candidate-b"),
            ):
                result = tracker.publish_if_changed(
                    source="file_watcher",
                    stability_delay=0.001,
                )

            self.assertFalse(result["changed"])
            self.assertEqual(result["reason"], "document_not_stable")
            self.assertEqual(tracker.revision, initial_revision)
            self.assertEqual(event_bus.last_id, 0)

    def test_root_escape_symlink_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as outside:
            root = Path(tmpdir)
            outside_index = Path(outside) / "index.html"
            outside_index.write_text("<h1>outside</h1>", encoding="utf-8")
            (root / "index.html").symlink_to(outside_index)
            event_bus = EventBus()

            tracker = DocumentRevisionTracker(root, event_bus)
            result = tracker.publish_if_changed(source="agent")

            self.assertIsNone(tracker.revision)
            self.assertEqual(result["reason"], "document_unavailable")
            self.assertEqual(event_bus.last_id, 0)


class DocumentFileWatcherTest(unittest.TestCase):
    def test_index_change_is_detected_automatically(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            index_path = root / "index.html"
            index_path.write_text("<h1>initial</h1>", encoding="utf-8")
            event_bus = EventBus()
            tracker = DocumentRevisionTracker(root, event_bus)
            received = []

            def collect() -> None:
                for event in event_bus.subscribe(last_event_id=0):
                    if event.type == "document_updated":
                        received.append(event)
                        return

            collector = threading.Thread(target=collect, daemon=True)
            collector.start()
            _start_document_file_watcher(tracker, interval=0.05, stability_delay=0.02)
            index_path.write_text("<h1>updated</h1>", encoding="utf-8")
            collector.join(timeout=2)

            self.assertEqual(len(received), 1)
            self.assertEqual(received[0].data["source"], "file_watcher")

    def test_annotation_changes_do_not_publish_document_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_text("<h1>initial</h1>", encoding="utf-8")
            annotations = root / "annotations"
            annotations.mkdir()
            event_bus = EventBus()
            tracker = DocumentRevisionTracker(root, event_bus)
            _start_document_file_watcher(tracker, interval=0.05, stability_delay=0.01)

            (annotations / "comments.json").write_text("{}", encoding="utf-8")
            (annotations / "review-cycle-state.json").write_text("{}", encoding="utf-8")
            time.sleep(0.2)

            self.assertEqual(event_bus.last_id, 0)


if __name__ == "__main__":
    unittest.main()
