# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Browser software update checks and handoff. SPDX-License-Identifier: MIT
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from app import software_updates as sw
from scripts import upgrade


class SoftwareTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "VERSION").write_text("v1.0.2")
        self.portal = Mock(data_dir=self.root, repo_root=self.root, zim_upload_lock=threading.Lock())
        self.jobs = [self.portal.load_apply_state, self.portal.load_map_sync_state,
                     self.portal.storage_prepare_status, self.portal.file_transfer_status]
        for job in self.jobs:
            job.return_value = {}
        self.updates = sw.SoftwareUpdates(self.portal)
        self.release = {"latest": "v1.0.10", "notes": "New version"}

    def test_only_stable_metadata_is_accepted(self):
        for change in ({"draft": True}, {"prerelease": True}, {"tag_name": "main"}, {}):
            metadata = dict(tag_name="v1.0.10", draft=False, prerelease=False, body="New version")
            metadata.update(change)
            with patch.object(sw.request, "urlopen", return_value=BytesIO(json.dumps(metadata).encode())):
                if change:
                    with self.assertRaises(RuntimeError):
                        sw.latest_release()
                else:
                    self.assertEqual(sw.latest_release(), self.release)

    def test_schedule_defaults_off_checks_daily_and_never_installs(self):
        with patch.object(sw, "latest_release", return_value=self.release) as fetch, \
                patch.object(sw.subprocess, "run") as launch:
            self.updates.check(scheduled=True)
            fetch.assert_not_called()
            self.updates.configure(True)
            self.updates.check(scheduled=True)
            self.updates.check(scheduled=True)
            fetch.assert_called_once()
            state = self.updates.status()
            self.assertTrue(state["automatic"])
            self.assertTrue(state["available"])
            with patch.object(sw.time, "time", return_value=state["attempt"] + sw.DAY):
                self.updates.check(scheduled=True)
            self.assertEqual(fetch.call_count, 2)
            launch.assert_not_called()

    def test_offline_preserves_last_success_and_prevents_install(self):
        with patch.object(sw, "latest_release", return_value=self.release):
            self.updates.check()
        previous = self.updates.status()
        with patch.object(sw.request, "urlopen", side_effect=TimeoutError):
            self.updates.check()
        state = self.updates.status()
        self.assertEqual(previous["checked"], state["checked"])
        self.assertEqual(previous["notes"], state["notes"])
        self.assertIn("internet", state["error"])
        with self.assertRaises(ValueError):
            self.updates.install({"version": "v1.0.10", "confirmed": True})

    def test_job_guard_confirmation_and_single_launch(self):
        sw.save(self.updates.settings, self.release)
        payload = {"version": "v1.0.10", "confirmed": True}
        with patch.object(sw, "__file__", str(self.root / "software_updates.py")), \
                patch.object(sw.subprocess, "run") as run:
            (self.root / "upgrade.py").touch()
            for invalid in ({}, dict(payload, confirmed=False), dict(payload, version="v1.0.9")):
                with self.assertRaises(ValueError):
                    self.updates.install(invalid)
            for job in self.jobs:
                job.return_value = {"status": "running"}
                with self.assertRaises(RuntimeError):
                    self.updates.install(payload)
                job.return_value = {}
            with self.portal.zim_upload_lock, self.assertRaises(RuntimeError):
                self.updates.install(payload)
            run.assert_not_called()
            self.updates.install(payload)
            with self.assertRaises(RuntimeError):
                self.updates.install(payload)
            run.assert_called_once()
            command = run.call_args.args[0]
            self.assertEqual(command[0], "systemd-run")
            self.assertEqual(command[-4:-2], ["--web", "v1.0.10"])
            self.assertEqual(self.updates.status()["job"]["status"], "running")

    def test_worker_rechecks_confirmed_release(self):
        self.start_config = patch.object(upgrade, "read_config", return_value={"PREPPERCACHE_WEB_ROOT": str(self.root)})
        self.start_config.start()
        self.addCleanup(self.start_config.stop)
        sw.progress(self.updates.job, "a"*32, "v1.0.10", 2, "Started")
        with patch.object(upgrade, "LOCK", self.root / "lock"), patch.object(upgrade, "git") as git, \
                patch.object(sw, "latest_release", return_value={"latest": "v1.0.11"}):
            with self.assertRaisesRegex(RuntimeError, "release changed"):
                upgrade.web_upgrade("v1.0.10", self.updates.job, "a"*32)
            git.assert_not_called()
        self.assertEqual(self.updates.status()["job"]["status"], "failed")

    def test_interrupted_service_does_not_leave_settings_locked(self):
        sw.progress(self.updates.job, "test", "v1.0.10", 40, "Started")
        with patch.object(sw.time, "time", return_value=sw.time.time() + 35), \
                patch.object(sw.subprocess, "run", return_value=Mock(returncode=3)):
            self.assertFalse(self.updates.running())
        self.assertEqual(self.updates.status()["job"]["status"], "failed")
