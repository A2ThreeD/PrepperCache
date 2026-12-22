#!/usr/bin/env python3
# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# In-place release transaction for an installed Raspberry Pi. Launched by upgrade.sh.
# SPDX-License-Identifier: MIT

import fcntl
import getpass
import io
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

PORTAL = "preppercache-portal.service"
SITE = Path("/etc/nginx/sites-available/preppercache.conf")
BACKUPS = Path("/var/backups/preppercache")
LOCK = Path("/run/preppercache-upgrade.lock")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def version(tag):
    require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag), "Expected a stable release tag.")
    return tuple(map(int, tag[1:].split(".")))


def run(*cmd):
    return subprocess.check_output(cmd, timeout=90).decode().strip()


def git_cmd(*args):
    # Keep .git and the checkout owned by the original user, including on rollback.
    return ["sudo", "-H", "-u", "#" + os.environ["SUDO_UID"], "git", *args]


def git(*args):
    return run(*git_cmd(*args))


def archive(ref):
    return subprocess.check_output(git_cmd("archive", "--format=tar", ref), timeout=120)


def read_config(path):
    result = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def site_config(source, config):
    # Render only the installer heredoc. Never execute the user's environment as shell code.
    body = source.split("preppercache.conf <<EOF\n", 1)[1].split("\nEOF\n", 1)[0]
    def replace(match):
        value = config[match[1]]
        require(re.fullmatch(r"[/A-Za-z0-9_.-]+", value), "Unsupported Nginx path or port.")
        return value
    return (re.sub(r"\$([A-Z_]+)", replace, body).replace("\\$", "$") + "\n").encode()


def local_json(path, port=80, password=None, cookie=None):
    # Direct loopback only. No proxies or redirects for the admin password.
    conn = HTTPConnection("127.0.0.1", port, timeout=6)
    try:
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        body = json.dumps({"password": password}) if password is not None else None
        if path == "/api/admin/logout":
            body = "{}"
        conn.request("POST" if body else "GET", path, body=body, headers=headers)
        response = conn.getresponse()
        require(response.status == 200, f"Local {path} returned HTTP {response.status}.")
        if password is not None:
            return response.getheader("Set-Cookie", "").split(";", 1)[0]
        return json.load(response)
    finally:
        conn.close()


def check_cli_download(directory):
    # Direct shell downloads share this lock with the portal's ZIM worker.
    lock = directory / ".preppercache-zim-download.lock"
    if lock.is_file():
        with lock.open("rb") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("A ZIM download is active. Wait for it to finish.") from exc


def portal_process(port):
    pid = int(run("systemctl", "show", PORTAL, "--property=MainPID", "--value"))
    require(pid > 1, "Portal is not running.")
    proc = Path("/proc") / str(pid)
    args = (proc / "cmdline").read_bytes().decode().split("\0")
    require("--repo-root" in args and Path(args[args.index("--repo-root") + 1]).resolve() == Path.cwd(),
            "This is not the checkout used by the running portal.")
    config = read_config(Path("config/preppercache.env"))
    require("--data-dir" in args and Path(args[args.index("--data-dir") + 1]).resolve() == Path(config["PREPPERCACHE_DATA_ROOT"]).resolve()
            and "--port" in args and args[args.index("--port") + 1] == str(port),
            "Portal service settings differ from this installation. Check the service configuration.")
    return proc


def check_idle(port, old, web=False):
    proc = portal_process(port)
    cookie = None
    # Web requests already passed the authenticated job gate. New writes and
    # scheduled tasks are inhibited until this independent worker finishes.
    paths = [] if web else ["/api/apply", "/api/maps/sync"]
    if not web and old >= (1, 0, 1):
        paths += ["/api/files/transfer", "/api/system/storage/prepare"]
        if local_json("/api/admin/session", port)["enabled"]:
            cookie = local_json("/api/admin/login", port, password=getpass.getpass("PrepperCache Settings password: "))
            require(cookie, "Cannot check active jobs without a Settings login.")
    try:
        for path in paths:
            job = local_json(path, port, cookie=cookie)
            require(job.get("status") != "running", f"Busy: {path}. Wait for it to finish and try again.")
    finally:
        if cookie:
            local_json("/api/admin/logout", port, cookie=cookie)
    # Older portals have no job API for uploads and synchronous operations.
    for _ in range(10):
        if len(list((proc / "task").iterdir())) <= 2:
            return
        time.sleep(.3)
    raise RuntimeError("Portal is busy. Close browser tabs and retry after transfers finish.")


def atomic_write(path, data, mode, owner=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            if owner is not None:
                os.fchown(out.fileno(), *owner)
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def snapshot(folder, paths):
    records = []
    for path in sorted(set(paths)):
        require(not path.is_symlink(), f"Refusing to replace a symbolic link: {path}")
        require(path.parent.is_dir(), f"Missing installation directory: {path.parent}")
        record = {"path": str(path)}
        if path.exists():
            require(path.is_file(), f"Expected a regular file: {path}")
            st = path.stat()
            record.update(mode=st.st_mode & 0o777, uid=st.st_uid, gid=st.st_gid, file=str(len(records)))
            shutil.copyfile(path, folder / record["file"])
        records.append(record)
    return records


def restore_files(folder, records):
    for entry in records:
        path = Path(entry["path"])
        if "file" in entry:
            saved = folder / entry["file"]
            if not path.is_file() or path.read_bytes() != saved.read_bytes():
                atomic_write(path, saved.read_bytes(), entry["mode"], (entry["uid"], entry["gid"]))
        else:
            path.unlink(missing_ok=True)


def verify(tag, locked):
    for _ in range(15):
        try:
            build = local_json("/build-info.json")
            session = local_json("/api/admin/session")
            if build["version"] == tag and session["enabled"] == locked:
                return
        except (OSError, HTTPException, ValueError, KeyError, RuntimeError):
            pass
        time.sleep(1)
    raise RuntimeError("The new portal did not report the expected version and Settings protection.")


def verify_restored(old_tag):
    endpoint = "/api/apply" if version(old_tag) == (1, 0, 0) else "/api/admin/session"
    for _ in range(15):
        try:
            response = local_json(endpoint)
            if ("status" if endpoint == "/api/apply" else "enabled") in response:
                return
        except (OSError, HTTPException, ValueError, RuntimeError):
            pass
        time.sleep(1)
    raise RuntimeError("The previous files are back, but the portal did not respond. Keep the backup.")


def deploy_files(config, tag, release):
    # Stage exclusively from the fetched tag, never from local or ignored files.
    with tarfile.open(fileobj=io.BytesIO(release)) as tar:
        blobs = {entry.name: tar.extractfile(entry).read() for entry in tar if entry.isfile()}
    compile(blobs["app/preppercache_portal.py"], "preppercache_portal.py", "exec")
    require(blobs["VERSION"].decode().strip() == tag, "Incorrect source archive.")
    root = Path(config["PREPPERCACHE_ROOT"])
    web = Path(config["PREPPERCACHE_WEB_ROOT"])
    admin = Path(config["PREPPERCACHE_ADMIN_ROOT"])
    maps = Path(config["PREPPERCACHE_MAPS_ROOT"])
    files = {root / "app/preppercache_portal.py": (blobs["app/preppercache_portal.py"], 0o755)}
    files[root / "app/software_updates.py"] = (blobs["app/software_updates.py"], 0o644)
    files[root / "app/upgrade.py"] = (blobs["scripts/upgrade.py"], 0o644)
    # Only update files owned by the web installer. No map assets or content trees.
    for name, blob in blobs.items():
        if not name.startswith("web/"):
            continue
        relative = Path(name).relative_to("web")
        require(".." not in relative.parts and relative.suffix in {".html", ".js", ".css"},
                f"Unexpected web file: {name}")
        if relative.parts[0] in ("admin", "maps"):
            dest = (admin if relative.parts[0] == "admin" else maps).joinpath(*relative.parts[1:])
        else:
            dest = web / relative
        files[dest] = (blob, 0o644)
    for name in ("theme.js", "theme.css"):
        files[web / "kiwix-placeholder" / name] = files[web / name]
    for name in ("preppercache.png", "preppercache-blue.png"):
        for directory in (web, web / "kiwix-placeholder"):
            files[directory / "images" / name] = (blobs["images/" + name], 0o644)
    files[web / "license.txt"] = (blobs["LICENSE"], 0o644)
    build = {"version": tag, "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    files[web / "build-info.json"] = ((json.dumps(build) + "\n").encode(), 0o644)
    return files


def settings_files(config):
    data = Path(config["PREPPERCACHE_DATA_ROOT"])
    maps = Path(config["PREPPERCACHE_MAPS_ROOT"])
    paths = [Path.cwd() / "config" / name for name in (
        "preppercache.env", "install-profile.env", "kiwix-zim-urls.txt",
        "kiwix-zim-urls.custom.txt", "kiwix-zim-selection.json",
    )]
    paths += [data / name for name in (
        "software-updates.json", "admin-password.json", "gpio-settings.json", "portal-state.json", "content-update.json",
        "apply-state.json", "map-sync-state.json", "external-maps-links.json", "external-zims-links.json",
        "kiwix-zim-urls.extra.txt",
    )]
    return paths + [maps / "config.json", maps / "state.json", Path(config["KIWIX_LIBRARY_XML"])]


def checkout(ref):
    git("checkout", "--quiet", "--no-overwrite-ignore", "--detach", ref)


def rollback(folder, manifest):
    run("systemctl", "stop", PORTAL)
    restore_files(folder, manifest["files"])
    if git("rev-parse", "HEAD") != manifest["commit"]:
        checkout(manifest["commit"])
    if manifest["branch"] != "HEAD" and git("rev-parse", "--abbrev-ref", "HEAD") == "HEAD":
        git("checkout", "--quiet", "--no-overwrite-ignore", manifest["branch"])
    if manifest["nginx"]:
        run("nginx", "-t")
        run("systemctl", "reload", "nginx")
    run("systemctl", "start", PORTAL)
    run("systemctl", "is-active", PORTAL)


def upgrade(tag, report=None):
    web = report is not None
    if not report:
        report = lambda percent, message: None
    old_tag = Path("VERSION").read_text().strip()
    old = version(old_tag)
    require(version(tag) > old >= (1, 0, 0), "Only forward upgrades from stable PrepperCache releases are supported.")
    ref = "refs/tags/" + tag
    commit = git("rev-parse", "HEAD")
    require(commit == git("rev-parse", f"refs/tags/{old_tag}^{{commit}}"), "Checkout is not at an installed release tag.")
    require(git("show", ref + ":VERSION") == tag, "Unexpected release version.")
    require(not git("status", "--porcelain", "--untracked-files=no"), "Local tracked changes found. Save your changes before upgrading.")
    config = read_config(Path("config/preppercache.env"))
    for key in ("PREPPERCACHE_WEB_ROOT", "PREPPERCACHE_ROOT", "PREPPERCACHE_ADMIN_ROOT",
                "PREPPERCACHE_MAPS_ROOT", "PREPPERCACHE_DATA_ROOT", "KIWIX_LIBRARY_XML"):
        require(Path(config[key]).is_absolute(), f"Expected an absolute path for {key}.")
    root = Path(config["PREPPERCACHE_ROOT"])
    require((root / "app/preppercache_portal.py").is_file(), "Cannot find the installed portal.")
    require(shutil.which("ip"), "Install iproute2 first: sudo apt install iproute2")
    run(sys.executable, "-I", "-c", "import yaml")
    run("systemctl", "is-active", "nginx")
    run("nginx", "-t")
    old_site = site_config(Path("scripts/install_nginx_site.sh").read_text(), config)
    new_site = site_config(git("show", ref + ":scripts/install_nginx_site.sh"), config)
    change_site = old_site != new_site
    if change_site:
        require(SITE.read_bytes() == old_site, "Local Nginx changes found. Review the site before upgrading.")
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    files = deploy_files(config, tag, archive(ref))
    if change_site:
        files[SITE] = (new_site, 0o644)
    settings = settings_files(config)
    # Never allow an upgrade to claim existing configuration or content.
    require(not set(files).intersection(settings), "Web files overlap local settings.")
    reserved = {str(path.relative_to(Path.cwd())) for path in settings if path.is_relative_to(Path.cwd())}
    require(not reserved.intersection(git("ls-tree", "-r", "--name-only", ref).splitlines()),
            "Release would overwrite local configuration.")
    previous_source = archive(commit)
    check_cli_download(Path(config["KIWIX_LIBRARY_DIR"]))
    report(32, "Checking the installation and active jobs…")
    check_idle(int(config["ADMIN_PORT"]), old, web=web)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=old_tag + "-", dir=BACKUPS))
    print(f"Upgrading {old_tag} to {tag}. Backup: {folder}", flush=True)
    report(42, "Backing up the current software…")
    (folder / "source.tar").write_bytes(previous_source)
    manifest = None
    try:
        report(52, "Saving settings and restarting the portal…")
        run("systemctl", "stop", PORTAL)
        for name in ("apply-state.json", "map-sync-state.json"):
            state = Path(config["PREPPERCACHE_DATA_ROOT"]) / name
            if state.exists():
                require(json.loads(state.read_text()).get("status") != "running", "A download started. Retry after it finishes.")
        records = snapshot(folder, [*files, *settings])
        manifest = {"commit": commit, "branch": branch, "nginx": change_site, "files": records}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
        report(65, "Installing the new release…")
        checkout(ref)
        locked = (Path(config["PREPPERCACHE_DATA_ROOT"]) / "admin-password.json").exists()
        for path, (data, mode) in files.items():
            atomic_write(path, data, mode)
        if change_site:
            run("nginx", "-t")
            run("systemctl", "reload", "nginx")
        run("systemctl", "start", PORTAL)
        report(87, "Checking the new portal and password protection…")
        verify(tag, locked)
    except BaseException:
        report(90, "Update failed. Restoring the previous version…")
        print(f"Upgrade failed. Restoring from {folder}…", file=sys.stderr)
        if manifest:
            rollback(folder, manifest)
        else:
            run("systemctl", "start", PORTAL)
        verify_restored(old_tag)
        report(100, f"Update failed. Restored {old_tag}.")
        print(f"Restored {old_tag}.", file=sys.stderr)
        raise
    print(f"PrepperCache {tag} is running. Refresh the browser and sign in to Settings again.")


def interrupted(signum, frame):
    raise InterruptedError(f"Received signal {signum}")


def web_upgrade(tag, job, job_id):
    # Only the root-owned installed worker and sibling module run with privilege.
    if __name__ == "__main__":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import software_updates as updates
    else:
        from app import software_updates as updates

    updates.version(tag)
    state = updates.read(job)
    require(state.get("id") == job_id and state.get("target") == tag and state.get("status") == "running",
            "This software update request has expired.")
    stage = 0
    require(re.fullmatch("[a-f0-9]{32}", job_id), "Invalid update job identifier.")
    web_root = Path(read_config(Path("config/preppercache.env"))["PREPPERCACHE_WEB_ROOT"])
    marker = web_root / f"update-{job_id}.json"

    def report(percent, message, status="running"):
        nonlocal stage
        stage = percent
        try:
            updates.progress(job, job_id, tag, percent, message, status)
            # Nginx stays up during the portal restart. Only publish fixed stage
            # text, never the private job record, errors or backup paths.
            if status == "running" and 52 <= percent < 100:
                public = json.dumps({"percent": percent, "message": message}).encode()
                atomic_write(marker, public, 0o644)
        except OSError:
            # A full disk must not prevent the rollback itself.
            print(message, file=sys.stderr)

    try:
        with LOCK.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            report(8, "Confirming the latest stable release…")
            require(updates.latest_release()["latest"] == tag,
                    "The latest release changed. Check again and review the new version.")
            os.environ["SUDO_UID"] = str(Path(".git").stat().st_uid)
            os.environ["GIT_TERMINAL_PROMPT"] = "0"
            report(18, "Downloading the release from GitHub…")
            ref = "refs/tags/" + tag
            git("fetch", "--no-tags", "--no-recurse-submodules",
                "https://github.com/A2ThreeD/PrepperCache.git", f"{ref}:{ref}")
            upgrade(tag, report)
        report(100, f"PrepperCache {tag} is installed.", "succeeded")
    except BaseException as exc:
        if stage == 100:
            report(100, "Update failed. The previous version was restored and verified.", "rolled_back")
        elif stage == 90:
            report(stage, "Rollback could not be verified. Keep the backup and check the Pi via SSH.", "failed")
        else:
            message = str(exc) if isinstance(exc, RuntimeError) else (
                "Could not download the release. Check the Pi’s internet connection." if stage == 18
                and isinstance(exc, subprocess.CalledProcessError) and "fetch" in exc.cmd
                else "Update stopped. Check the software update service log on the Pi.")
            report(stage, message, "failed")
        raise
    finally:
        try:
            marker.unlink(missing_ok=True)
        except OSError:
            print("Could not remove temporary update progress.", file=sys.stderr)


def main():
    web = len(sys.argv) == 5 and sys.argv[1] == "--web"
    require(os.geteuid() == 0 and (web or ("SUDO_UID" in os.environ and len(sys.argv) == 2)), "Use bash scripts/upgrade.sh from your PrepperCache folder.")
    os.umask(0o077)
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupted)
    if web:
        web_upgrade(sys.argv[2], Path(sys.argv[3]), sys.argv[4])
        return
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        upgrade(sys.argv[1])


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        sys.exit(f"PrepperCache upgrade stopped: {exc}")
