# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# In-place upgrades in disposable Git installations. SPDX-License-Identifier: MIT

import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app import software_updates as sw
from scripts import upgrade


ROOT = Path(__file__).resolve().parents[1]
TARGET = "v1.0.99"  # Synthetic release exists only inside each temporary repository.


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        repo = self.base / "checkout"
        repo.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(repo)
        git("init", "-q")
        git("fetch", "-q", "--no-tags", str(ROOT), "refs/tags/v1.0.0:refs/tags/v1.0.0",
            "refs/tags/v1.0.1:refs/tags/v1.0.1")
        git("checkout", "-q", "--detach", "v1.0.1")
        for directory in ("web", "app", "scripts"):
            shutil.copytree(ROOT / directory, directory, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        Path("VERSION").write_text(TARGET + "\n")
        git("add", "VERSION", "web", "app", "scripts")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "Disposable upgrade fixture")
        git("tag", TARGET)
        self.site = self.base / "preppercache.conf"
        self.web = self.base / "www"
        self.data = self.base / "data"
        self.data.mkdir()
        self.app = self.base / "app"
        self.app.mkdir()
        self.backups = self.base / "backups"
        self.commands = []
        self.start_patch(patch.object(upgrade, "BACKUPS", self.backups))
        self.start_patch(patch.object(upgrade, "SITE", self.site))
        self.start_patch(patch.object(upgrade, "git_cmd", lambda *args: ["git", *args]))
        self.idle = self.start_patch(patch.object(upgrade, "check_idle"))
        self.start_patch(patch.object(upgrade.shutil, "which", return_value="/usr/bin/ip"))
        self.start_patch(patch.object(upgrade, "run", side_effect=self.command))
        self.start_patch(patch.object(upgrade, "local_json", side_effect=self.endpoint))

    def start_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def command(self, *args):
        if args[0] == "git":
            return git(*args[1:])
        self.commands.append(args)
        return ""

    def endpoint(self, path):
        if path == "/api/apply":
            return {"status": "idle"}
        if path == "/build-info.json":
            return json.loads((self.web / "build-info.json").read_text())
        self.assertEqual(path, "/api/admin/session")
        return {"enabled": (self.data / "admin-password.json").exists()}

    def install(self, tag):
        git("checkout", "-q", "--detach", tag)
        config = upgrade.read_config(Path("config/preppercache.env.example"))
        config.update(PREPPERCACHE_ROOT=str(self.base), PREPPERCACHE_WEB_ROOT=str(self.web),
                      PREPPERCACHE_MAPS_ROOT=str(self.web / "maps"),
                      PREPPERCACHE_ADMIN_ROOT=str(self.web / "admin"),
                      PREPPERCACHE_DATA_ROOT=str(self.data),
                      KIWIX_LIBRARY_XML=str(self.data / "library.xml"), KIWIX_LIBRARY_DIR=str(self.base / "usb"),
                      PREPPERCACHE_AP_SSID="Cabin", PREPPERCACHE_AP_PASSPHRASE="old-passphrase",
                      PREPPERCACHE_ZIM_INSTALL_DIR=str(self.base / "usb"))
        self.env = Path("config/preppercache.env")
        self.env.write_text("".join(f"{key}={value}\n" for key, value in config.items()))
        self.site.write_bytes(upgrade.site_config(Path("scripts/install_nginx_site.sh").read_text(), config))
        subprocess.run(["bash", "scripts/install_web_pages.sh"], check=True, stdout=subprocess.DEVNULL)
        shutil.copyfile("app/preppercache_portal.py", self.app / "preppercache_portal.py")
        self.keep = {self.env: self.env.read_bytes(), Path("config/install-profile.env"): b"INSTALL_KOLIBRI=1",
                     self.data / "gpio-settings.json": b'{"enabled":true}', self.data / "library.xml": b"index",
                     self.data / "portal-state.json": b'{"setup_complete":true}',
                     self.base / "usb" / "wiki.zim": b"existing library",
                     self.base / "usb" / ".preppercache-download-tmp" / "partial.zim": b"partial",
                     self.base / "maps" / "state.pmtiles": b"map"}
        if tag == "v1.0.1":
            self.keep[self.data / "admin-password.json"] = b'{"digest":"protected"}'
        for path, data in self.keep.items():
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)

    def assert_preserved(self):
        for path, data in self.keep.items():
            self.assertEqual(path.read_bytes(), data, str(path))
        folder, = self.backups.iterdir()
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertTrue((folder / "source.tar").is_file())
        files = {Path(item["path"]): item for item in manifest["files"]}
        self.assertEqual((folder / files[self.env.resolve()]["file"]).read_bytes(), self.keep[self.env])
        self.assertFalse(any(p.suffix in (".zim", ".pmtiles") for p in files))

    def test_upgrade_from_v100_migrates_stock_nginx(self):
        self.install("v1.0.0")
        self.assertNotIn("/api/content/upload", self.site.read_text())
        upgrade.upgrade(TARGET)
        self.assertIn("/api/content/upload", self.site.read_text())
        self.assertIn(("systemctl", "reload", "nginx"), self.commands)
        self.assert_preserved()

    def test_upgrade_from_v101_keeps_settings_and_content(self):
        self.install("v1.0.1")
        upgrade.upgrade(TARGET)
        self.assertEqual(git("describe", "--tags", "--exact-match"), TARGET)
        self.assertIn(("systemctl", "reload", "nginx"), self.commands)
        self.assertIn('location ^~ /viewer', self.site.read_text())
        self.assertIn('/kiwix-skin/preppercache-kiwix.css', self.site.read_text())
        self.assertEqual((self.web / "mobile.html").read_bytes(), (ROOT / "web/mobile.html").read_bytes())
        self.assertEqual((self.app / "preppercache_portal.py").read_bytes(), (ROOT / "app/preppercache_portal.py").read_bytes())
        self.assert_preserved()

    def test_browser_worker_updates_files_without_an_interactive_password(self):
        self.install("v1.0.1")
        job = self.data / "software-update-job.json"
        job_id = "a" * 32
        marker = self.web / f"update-{job_id}.json"
        sw.progress(job, job_id, TARGET, 2, "Starting")
        # The fixture's target tag is already present. Intercept just the
        # network fetch while exercising the real checkout and transaction.
        real_git = upgrade.git
        def git_command(*args):
            if args[0] == "fetch":
                self.assertIn("https://github.com/A2ThreeD/PrepperCache.git", args)
                return ""
            return real_git(*args)
        def verify(tag, locked):
            self.assertTrue(locked)
            self.assertEqual(tag, TARGET)
            self.assertEqual(sw.read(marker)["percent"], 87)
            self.assertEqual(set(sw.read(marker)), {"percent", "message"})
        with patch.dict(os.environ), patch.object(upgrade, "git", side_effect=git_command), \
                patch.object(upgrade, "LOCK", self.base / "lock"), patch.object(upgrade, "verify", side_effect=verify), \
                patch.object(sw, "latest_release", return_value={"latest": TARGET}):
            upgrade.web_upgrade(TARGET, job, job_id)
        self.assertEqual(sw.read(job)["status"], "succeeded")
        self.assertFalse(marker.exists())
        self.assertTrue(self.idle.call_args.kwargs["web"])
        self.assertTrue((self.app / "upgrade.py").exists())
        self.assertTrue((self.app / "software_updates.py").exists())
        self.assert_preserved()

    def test_failed_health_check_rolls_back(self):
        self.install("v1.0.0")
        before = {p: p.read_bytes() for p in (self.site, self.app / "preppercache_portal.py",
                                              self.web / "index.html", self.web / "build-info.json")}
        def fail(*args):
            self.assertTrue((self.web / "mobile.html").exists())
            self.env.write_text("changed")
            raise RuntimeError("unhealthy")
        with patch.object(upgrade, "verify", side_effect=fail), self.assertRaisesRegex(RuntimeError, "unhealthy"):
            upgrade.upgrade(TARGET)
        self.assertEqual(git("describe", "--tags", "--exact-match"), "v1.0.0")
        for path, data in before.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertFalse((self.web / "mobile.html").exists())
        self.assertIn(("systemctl", "start", upgrade.PORTAL), self.commands)
        self.assert_preserved()

    def test_refuses_busy_or_modified_installations_before_service_stop(self):
        self.install("v1.0.0")
        self.idle.side_effect = RuntimeError("Busy")
        with self.assertRaisesRegex(RuntimeError, "Busy"):
            upgrade.upgrade(TARGET)
        self.site.write_text("custom settings")
        with self.assertRaisesRegex(RuntimeError, "Local Nginx"):
            upgrade.upgrade(TARGET)
        Path("readme.md").write_text("custom edits")
        with self.assertRaisesRegex(RuntimeError, "Local tracked changes"):
            upgrade.upgrade(TARGET)
        self.assertNotIn(("systemctl", "stop", upgrade.PORTAL), self.commands)


class UpgradeSafetyTests(unittest.TestCase):
    def test_busy_transfer_is_detected_and_temporary_login_closed(self):
        with patch.object(upgrade, "portal_process"), patch.object(upgrade.getpass, "getpass", return_value="test"), patch.object(
            upgrade, "local_json", side_effect=[{"enabled": True}, "token", {}, {}, {"status": "running"}, {}]
        ) as api, self.assertRaisesRegex(RuntimeError, "Busy"):
            upgrade.check_idle(8081, (1, 0, 1))
        self.assertEqual(api.call_args.args[0], "/api/admin/logout")

    def test_direct_zim_download_blocks_upgrade(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            with (directory / ".preppercache-zim-download.lock").open("a") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX)
                with self.assertRaisesRegex(RuntimeError, "ZIM download is active"):
                    upgrade.check_cli_download(directory)
            upgrade.check_cli_download(directory)

    def test_rollback_requires_responsive_portal(self):
        with patch.object(upgrade, "local_json", side_effect=ConnectionError), patch.object(upgrade.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "did not respond"):
                upgrade.verify_restored("v1.0.1")

    def test_rejects_unstable_versions(self):
        for tag in ("v1.0.2-rc1", "latest", "main", "../v1.0.2"):
            with self.assertRaises(RuntimeError):
                upgrade.version(tag)
