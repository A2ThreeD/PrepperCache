# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Local HTTP transfer and recovery tests. SPDX-License-Identifier: MIT

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import sys
import time
import tempfile
import threading
import unittest
from unittest.mock import patch

from scripts import download_zim_batch as batch
from test_kiwix_catalog import portal


ARCHIVE = b"ZIM\x04" + bytes(68) + (131072 - 16).to_bytes(8, "little") + bytes(131072 - 80)


class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        offset = self.headers.get("Range")
        self.server.requests.append((self.path, offset))
        start = int(offset[6:-1]) if offset else 0
        if self.path == "/ignore":
            offset, start = None, 0
        self.send_response(206 if offset else 200)
        if offset:
            self.send_header("Content-Range", f"bytes {start}-{len(ARCHIVE)-1}/{len(ARCHIVE)}")
        self.send_header("Content-Length", str(len(ARCHIVE) - start))
        self.end_headers()
        if self.path == "/slow.zim":
            self.wfile.write(ARCHIVE[:90000])
            self.server.stop.wait(15)
            return
        if self.path == "/hang":
            self.server.stop.wait(10)
            return
        data = bytearray(ARCHIVE[start:])
        if self.path == "/cut":
            data = data[:90000] if not offset else data[:200]
        if self.path == "/other":
            data[10] = 1
        if self.path == "/overlap" and offset:
            data[0] = 1
        self.wfile.write(data)


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Mirror)
        server.requests = []
        server.stop = threading.Event()
        cls.server = server
        cls.base = f"http://127.0.0.1:{server.server_port}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.addClassCleanup(server.stop.set)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name) / "wiki.zim"
        self.staged = self.target.parent / ".preppercache-download-tmp" / self.target.name
        self.staged.parent.mkdir()
        self.server.requests.clear()

    def test_interruption_retry_then_compatible_mirror(self):
        with patch.object(batch, "sources", return_value=[self.base + "/cut", self.base + "/good"]):
            self.assertTrue(batch.download(self.base + "/cut", self.target, 1, 1))
        self.assertEqual(self.target.read_bytes(), ARCHIVE)
        self.assertFalse(self.staged.exists())
        self.assertEqual(self.server.requests[-1], ("/good", "bytes=24464-"))
        self.assertEqual(self.server.requests.count(("/cut", None)), 2)

    def test_incompatible_sources_preserve_partial_and_installed_copy(self):
        self.target.write_bytes(b"old")
        self.staged.write_bytes(ARCHIVE[:90000])
        for name in ("other", "ignore", "overlap"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    batch.transfer(self.base + "/" + name, self.staged)
                self.assertEqual(self.staged.read_bytes(), ARCHIVE[:90000])
                self.assertEqual(self.target.read_bytes(), b"old")

    def test_stall_and_skip_terminate_blocked_reader(self):
        self.staged.write_bytes(ARCHIVE[:90000])
        with patch.object(batch, "STALL_SECONDS", 1):
            self.assertEqual(batch.attempt(self.base + "/hang", self.staged, None), 4)
        skip = self.target.parent / "skip"
        skip.touch()
        self.assertEqual(batch.attempt(self.base + "/hang", self.staged, skip), 2)
        self.assertEqual(self.staged.read_bytes(), ARCHIVE[:90000])

    def test_live_batch_skip_preserves_partial_and_finishes_next_file(self):
        root = self.target.parent
        state = portal.PortalState.__new__(portal.PortalState)
        state.repo_root = root
        state.data_dir = root
        state.apply_log_file = root / "apply.log"
        state.apply_state_file = root / "apply.json"
        state.preppercache_env = root / "test.env"
        state.apply_lock = threading.Lock()
        state.skip_dir = root
        state.download_samples = {}
        manifest = root / "urls"
        manifest.write_text(f"{self.base}/slow.zim\n{self.base}/good.zim\n")
        state.apply_thread = threading.current_thread()
        state.save_apply_state({
            "status": "running", "action": "full", "current_step_index": 5, "total_steps": 8,
            "step": "Downloading selected Kiwix content",
        })
        with state.apply_log_file.open("a") as log:
            worker = threading.Thread(target=state.run_logged_command, args=([
                sys.executable, batch.__file__, str(manifest), str(root), str(root), str(root), "1",
            ],), kwargs={"log_handle": log, "env": {**os.environ, "PREPPERCACHE_SKIP_DIR": str(root)}})
            worker.start()
            try:
                deadline = time.monotonic() + 10
                while not state.download_samples and time.monotonic() < deadline:
                    time.sleep(0.1)
                active = state.load_apply_state()["active_downloads"][0]
                self.assertEqual(active["downloaded_bytes"], 90000)
                self.assertGreater(active["bytes_per_second"], 0)
                state.skip_download(active["token"])
            finally:
                worker.join(timeout=12)
        self.assertFalse(worker.is_alive())
        self.assertEqual(state.load_apply_state()["skipped_download_names"], ["slow.zim"])
        self.assertFalse((root / "slow.zim").exists())
        self.assertEqual((self.staged.parent / "slow.zim").read_bytes(), ARCHIVE[:90000])
        self.assertEqual((root / "good.zim").read_bytes(), ARCHIVE)

    def test_catalog_only_failover(self):
        self.assertEqual(list(batch.sources(self.base + "/custom")), [self.base + "/custom"])
        self.assertEqual(list(batch.sources(batch.MIRROR + "wiki.zim")),
                         [root + "wiki.zim" for root in batch.MIRROR_ROOTS[1:]])
