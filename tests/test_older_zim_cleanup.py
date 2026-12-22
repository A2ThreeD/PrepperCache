# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Regression coverage for review and rollback of superseded ZIM editions.

import io
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree

from test_kiwix_catalog import portal


class OlderZimCleanupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.index = self.root / "library.xml"
        self.old = self.root / "book_en_mini_2025-01.zim"
        self.new = self.root / "book_en_mini_2025-02.zim"
        self.variant = self.root / "book_en_maxi_2025-01.zim"
        for path in (self.old, self.new, self.variant):
            path.write_bytes(b"test archive")
        self.write_index(self.old, self.new, self.variant)
        state = self.state = portal.PortalState.__new__(portal.PortalState)
        state.data_dir = state.repo_root = self.root
        state.kiwix_library_dir = lambda: self.root
        state.zim_index_path = lambda: self.index
        state.list_installed_zims = lambda: [{"name": path.name} for path in sorted(self.root.glob("*.zim"))]
        state.read_managed_links_manifest = lambda _: {}
        state.install_destinations = lambda _: []
        state.apply_lock = state.zim_upload_lock = threading.Lock()
        state.load_apply_state = lambda: {"status": "idle"}
        state.launch_apply = Mock()

    def write_index(self, *paths):
        root = ElementTree.Element("library")
        for path in paths:
            ElementTree.SubElement(root, "book", path=path.name)
        ElementTree.ElementTree(root).write(self.index)

    def test_review_requires_indexed_newer_edition_and_preserves_variants(self):
        review = self.state.older_zim_review()
        self.assertEqual([(row["name"], row["keep"]) for row in review["entries"]],
                         [(self.old.name, self.new.name)])
        self.write_index(self.old, self.variant)
        self.assertEqual(self.state.older_zim_review()["entries"], [])
        with self.assertRaisesRegex(ValueError, "changed"):
            self.state.start_older_zim_cleanup(review["review_id"])
        self.state.launch_apply.assert_not_called()

    def test_cleanup_removes_only_reviewed_older_file(self):
        review = self.state.older_zim_review()
        self.state.start_older_zim_cleanup(review["review_id"])

        def run(command, **_):
            if command[0] != "systemctl":
                self.assertFalse(self.old.exists())
                self.write_index(self.new, self.variant)
            return 0

        self.state.run_logged_command = run
        self.assertIn("Removed 1", self.state.remove_older_zim_editions({}, io.StringIO()))
        self.assertFalse(self.old.exists())
        self.assertTrue(self.variant.exists())
        self.assertTrue(self.new.exists())
        self.assertFalse(list(self.root.glob(".older-zims-*")))

    def test_rolls_back_when_rebuilt_index_loses_newer_file(self):
        self.state.start_older_zim_cleanup(self.state.older_zim_review()["review_id"])
        original_index = self.index.read_bytes()

        def run(command, **_):
            if command[0] != "systemctl":
                self.write_index(self.variant)
            return 0

        self.state.run_logged_command = run
        with self.assertRaisesRegex(RuntimeError, "Older editions were restored"):
            self.state.remove_older_zim_editions({}, io.StringIO())
        self.assertTrue(self.old.exists())
        self.assertEqual(self.index.read_bytes(), original_index)
        self.assertFalse(list(self.root.glob(".older-zims-*")))
