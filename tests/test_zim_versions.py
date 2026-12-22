# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Ensure dated ZIM editions never downgrade installed content.

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from app.preppercache_portal import dated_zim, latest_installed_editions, remove_superseded_selection, zim_is_satisfied
from scripts import resolve_zim_manifest
from app.preppercache_portal import PortalState


class ZimVersionTests(unittest.TestCase):
    def test_dated_editions_compare_by_book_year_month_and_suffix(self):
        self.assertEqual(dated_zim("wiki_en_2026-08.zim"), ("wiki_en", (2026, 8, "")))
        self.assertTrue(zim_is_satisfied("wiki_en_2026-08.zim", {"wiki_en_2026-11.zim"}))
        self.assertFalse(zim_is_satisfied("wiki_en_2026-12.zim", {"wiki_en_2026-11.zim"}))
        self.assertFalse(zim_is_satisfied("wiki_other_2026-08.zim", {"wiki_en_2026-11.zim"}))

    def test_same_month_lettered_revision_is_newer(self):
        self.assertTrue(zim_is_satisfied("meds_2026-09.zim", {"meds_2026-09b.zim"}))
        self.assertEqual(latest_installed_editions({"meds_2026-09.zim", "meds_2026-09b.zim"})["meds"], (2026, 9, "b"))

    def test_selection_keeps_only_latest_missing_edition_per_book(self):
        names = ["book_en_2026-04.zim", "book_en_2026-07.zim", "other_en_2026-04.zim"]
        self.assertEqual(remove_superseded_selection(names, set()), ["book_en_2026-07.zim", "other_en_2026-04.zim"])
        self.assertEqual(remove_superseded_selection(names, {"book_en_2026-08.zim"}), ["other_en_2026-04.zim"])

    def test_manifest_resolver_picks_latest_catalog_edition(self):
        with patch.object(resolve_zim_manifest, "listing", side_effect=[["devdocs/"], ["bash_2026-04.zim", "bash_2026-10.zim"]]):
            self.assertEqual(resolve_zim_manifest.latest_catalog_names("https://mirror.example/zim/")["bash"][0], (2026, 10, ""))

    def test_curated_manifest_uses_latest_and_skips_newer_installed_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            state = PortalState.__new__(PortalState)
            state.data_dir = Path(temp)
            state.curated_resources = lambda *_: [
                {"filename": "book_en_2026-04.zim", "url": "https://mirror/old.zim"},
                {"filename": "other_en_2026-04.zim", "url": "https://mirror/other-old.zim"},
            ]
            state.build_kiwix_catalog_payload = lambda **_: {"items": [
                {"name": "book_en_2026-10.zim", "download_url": "https://mirror/book_en_2026-10.zim"},
                {"name": "other_en_2026-11.zim", "download_url": "https://mirror/other_en_2026-11.zim"},
            ]}
            state.list_installed_zims = lambda: [{"name": "other_en_2026-12.zim"}]
            manifest = state.prepare_latest_curated_manifest("essential", "top-mini")
            self.assertEqual(manifest.read_text().splitlines(), ["https://mirror/book_en_2026-10.zim"])


if __name__ == "__main__":
    unittest.main()
