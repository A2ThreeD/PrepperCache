# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Stable release checks and browser-initiated software updates.
# SPDX-License-Identifier: MIT

import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
from http.client import HTTPException
from urllib import error, request

RELEASE_API = "https://api.github.com/repos/A2ThreeD/PrepperCache/releases/latest"
UNIT = "preppercache-software-update.service"
DAY = 86400


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}", tag):
        raise ValueError("Expected a stable release version.")
    return tuple(int(part) for part in tag[1:].split("."))


def latest_release():
    req = request.Request(RELEASE_API, headers={"User-Agent": "PrepperCache", "Accept": "application/vnd.github+json"})
    try:
        with request.urlopen(req, timeout=12) as response:
            release = json.loads(response.read(1024 * 1024))
        tag = release["tag_name"]
        version(tag)
        if release["draft"] is not False or release["prerelease"] is not False:
            raise ValueError()
        return {"latest": tag, "notes": str(release.get("body") or "")[:100000]}
    except error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RuntimeError("GitHub limited update checks. Try again later.") from exc
        raise RuntimeError(f"GitHub returned HTTP {exc.code}. Try again later.") from exc
    except (OSError, HTTPException) as exc:
        raise RuntimeError("Cannot reach GitHub. Check the Pi’s internet connection and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("GitHub did not return a valid stable release.") from exc


def read(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def progress(path, job_id, tag, percent, message, status="running"):
    job = dict(id=job_id, target=tag, percent=percent, message=message, status=status, updated=time.time())
    save(path, job)
    return job


class SoftwareUpdates:
    def __init__(self, portal):
        self.portal = portal
        self.settings = portal.data_dir / "software-updates.json"
        self.job = portal.data_dir / "software-update-job.json"
        self.current = (portal.repo_root / "VERSION").read_text().strip()
        self.lock = threading.RLock()
        self.check_lock = threading.Lock()
        self.writers = 0

    def running(self):
        job = read(self.job)
        if job.get("status") != "running":
            return False
        if time.time() - job["updated"] > 30:
            check = subprocess.run(["systemctl", "is-active", "--quiet", UNIT], timeout=5)
            if check.returncode and read(self.job) == job:
                progress(self.job, job["id"], job["target"], job["percent"],
                         "Update interrupted. Check the installed version before retrying.", "failed")
                return False
        return True

    def busy(self):
        p = self.portal
        return (p.zim_upload_lock.locked() or p.load_apply_state().get("status") == "running"
                or p.load_map_sync_state().get("status") == "running"
                or p.storage_prepare_status().get("status") == "running"
                or p.file_transfer_status().get("status") == "running")

    def status(self):
        with self.lock:
            data = read(self.settings)
            latest = data.get("latest")
            running = self.running()
            return {**data, "installed": self.current, "job": read(self.job),
                    "busy": not running and self.busy(), "checking": self.check_lock.locked(),
                    "available": bool(latest and version(latest) > version(self.current))}

    def check(self, scheduled=False):
        if not self.check_lock.acquire(blocking=False):
            return
        try:
            with self.lock:
                data = read(self.settings)
                if self.running() or (scheduled and (not data.get("automatic")
                        or time.time() - data.get("attempt", 0) < DAY)):
                    return
            try:
                result = dict(latest_release(), checked=time.time(), error=None)
            except RuntimeError as exc:
                # Preserve the last verified notes and date while offline.
                result = {"error": str(exc)}
            with self.lock:
                save(self.settings, {**read(self.settings), **result, "attempt": time.time()})
        finally:
            self.check_lock.release()

    def configure(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("Choose whether to check for software updates daily.")
        with self.lock:
            save(self.settings, {**read(self.settings), "automatic": enabled})

    def install(self, payload):
        with self.lock:
            state = self.status()
            if self.running() or self.check_lock.locked() or self.writers > 1 or state["busy"]:
                raise RuntimeError("Wait for current downloads, transfers and other jobs to finish.")
            if (not state["available"] or state.get("error") or payload.get("confirmed") is not True
                    or payload.get("version") != state["latest"]):
                raise ValueError("Check for updates and confirm the available release first.")
            tag = state["latest"]
            worker = Path(__file__).with_name("upgrade.py")
            if not worker.is_file():
                raise RuntimeError("The installed updater is missing. Use the SSH upgrade command.")
            job_id = secrets.token_hex(16)
            progress(self.job, job_id, tag, 2, "Starting the updater…")
            try:
                subprocess.run([
                    "systemd-run", "--quiet", "--collect", "--unit=" + UNIT,
                    "--working-directory=" + str(self.portal.repo_root), "--property=Type=exec",
                    "/usr/bin/python3", "-I", str(worker), "--web", tag, str(self.job), job_id,
                ], check=True, timeout=15)
            except (OSError, subprocess.SubprocessError) as exc:
                message = "Could not start the system update service. Check the Pi’s system log."
                progress(self.job, job_id, tag, 0, message, "failed")
                raise RuntimeError(message) from exc
