#!/usr/bin/env python3
# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Download and publish Kiwix archives using a bounded worker pool.

import argparse
import fcntl
import json
import os
import secrets
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.client import HTTPException
from pathlib import Path
from urllib import error, parse, request


MIRROR = "https://cdimage.debian.org/mirror/kiwix.org/zim/"
MIRROR_OPTIONS = Path(__file__).resolve().parents[1] / "catalog" / "zim-mirrors.json"
MIRROR_ROOTS = ("https://download.kiwix.org/zim/", *(item["url"] for item in json.loads(MIRROR_OPTIONS.read_text())["mirrors"]))


STALL_SECONDS = 300


def archive_size(path: Path) -> int:
    with path.open("rb") as source:
        header = source.read(80)
    return int.from_bytes(header[72:80], "little") + 16 if len(header) == 80 else 0


def open_archive(url, start=None):
    headers = {"User-Agent": "PrepperCache/1.0.2", "Accept-Encoding": "identity"}
    if start is not None:
        headers["Range"] = f"bytes={start}-"
    return request.urlopen(request.Request(url, headers=headers), timeout=45)


def transfer(url: str, path: Path) -> None:
    """Check edition, length and overlap before appending to a staged archive."""
    offset = path.stat().st_size if path.exists() else 0
    with open_archive(url) as response:
        header = response.read(80)
        if response.status != 200 or len(header) != 80 or header[:4] != b"ZIM\x04":
            raise ValueError("Invalid ZIM response")
        # ZIM checksum position followed by the 16-byte trailer.
        total = int.from_bytes(header[72:80], "little") + 16
        if total <= 96 or int(response.headers.get("Content-Length", total)) != total:
            raise ValueError("Inconsistent archive length")
        if offset >= 80:
            with path.open("rb") as source:
                if source.read(80) != header or offset > total:
                    raise ValueError("Different ZIM edition or size, keeping partial file")
                start = max(0, offset - 65536)
                source.seek(start)
                overlap = source.read(offset - start)
        else:
            with path.open("wb") as output:
                output.write(header)
                copy_body(response, output, total - 80)
            return

    with open_archive(url, start) as response:
        expected = f"bytes {start}-{total - 1}/{total}"
        if response.status != 206 or response.headers.get("Content-Range") != expected:
            raise ValueError("Mirror did not honor the requested byte range")
        if response.read(len(overlap)) != overlap:
            raise ValueError("Partial file differs from mirror, keeping partial file")
        with path.open("ab") as output:
            copy_body(response, output, total - offset)


def copy_body(response, output, remaining):
    while remaining:
        chunk = response.read1(min(256 * 1024, remaining))
        if not chunk:
            raise ConnectionError("Transfer ended early")
        output.write(chunk)
        remaining -= len(chunk)


def transfer_main(url, path):
    try:
        transfer(url, path)
    except error.HTTPError as exc:
        print(f"{exc.code} {exc.reason}", flush=True)
        return 4 if exc.code in (408, 429) or exc.code >= 500 else 8
    except ValueError as exc:
        print(exc, flush=True)
        return 8
    except (OSError, HTTPException) as exc:
        print(f"Transfer interrupted: {exc}", flush=True)
        return 3 if getattr(exc, "errno", None) in (13, 28, 30, 122) else 4
    return 0


def attempt(url, path, skip):
    # Isolate blocking DNS, TLS and reads so skip and the watchdog remain responsive.
    size = path.stat().st_size if path.exists() else 0
    last_growth = sample = time.monotonic()
    previous = size
    with subprocess.Popen([sys.executable, __file__, "--transfer", url, str(path)]) as process:
        try:
            while True:
                try:
                    return process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
                if skip and skip.exists():
                    return 2
                now = time.monotonic()
                current = path.stat().st_size if path.exists() else 0
                if current > previous:
                    last_growth = now
                previous = current
                if now - last_growth >= STALL_SECONDS:
                    print(f"Stalled for five minutes: {path.name}", flush=True)
                    return 4
                if now - sample >= 5:
                    rate = max(0, round((current - size) / (now - sample)))
                    total = archive_size(path) if current >= 80 else 0
                    print(f"PROGRESS_DOWNLOAD_SAMPLE|{current}|{total}|{rate}|{path.name}", flush=True)
                    sample, size = now, current
        finally:
            if process.poll() is None:
                process.kill()


def sources(url):
    yield url
    for root in MIRROR_ROOTS[1:]:
        if url.startswith(root):
            for alternate in MIRROR_ROOTS[1:]:
                if alternate != root:
                    yield alternate + url[len(root):]
            break


def download(url: str, target: Path, index: int, total: int) -> bool | None:
    token = secrets.token_hex(16)
    control = os.environ.get("PREPPERCACHE_SKIP_DIR")
    skip = Path(control) / token if control else None
    print(f"PROGRESS_DOWNLOAD_FILE|{index}|{total}|{target.name}", flush=True)
    print(f"PROGRESS_DOWNLOAD_TOKEN|{token}|{target.name}", flush=True)
    print(f"Downloading {target.name}", flush=True)
    staged = target.parent / ".preppercache-download-tmp" / target.name
    try:
        if staged.is_symlink() or staged.parent.is_symlink():
            raise OSError("Unsafe ZIM staging path")
        for number, source in enumerate(sources(url)):
            if number:
                print(f"Trying alternate mirror {parse.urlparse(source).hostname} for {target.name}", flush=True)
            for retry in range(2):
                if retry:
                    print(f"Retrying {target.name} from the last saved byte", flush=True)
                result = attempt(source, staged, skip)
                if result == 2 or (skip and skip.exists()):
                    print(f"Skipped: {target.name} (partial download retained)", flush=True)
                    return None
                if result == 0:
                    if staged.stat().st_size != archive_size(staged):
                        raise OSError("Incomplete archive")
                    staged.replace(target)
                    print(f"Ready: {target.name}", flush=True)
                    return True
                if result != 4:
                    break
            if result == 3:
                break
        reason = "network error" if result == 4 else "storage error" if result == 3 else "no compatible source"
        print(f"Failed: {target.name} ({reason})", flush=True)
    except OSError as exc:
        print(f"{target.name}: {exc}", flush=True)
    return False


def manifest_targets(manifest: Path, library: Path, wikipedia: Path, mirror: str = MIRROR) -> dict[Path, str]:
    targets = {}
    for line in manifest.read_text().splitlines():
        url = line.strip()
        if not url or url.startswith("#"):
            continue
        for prefix in MIRROR_ROOTS:
            if url.startswith(prefix):
                url = mirror + url.removeprefix(prefix)
                break
        name = url.rsplit("/", 1)[-1]
        directory = wikipedia if "/zim/wikipedia/" in url or name.startswith("wikipedia_") else library
        targets.setdefault(directory / name, url)
    return targets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("download_dir", type=Path)
    parser.add_argument("wikipedia_dir", type=Path)
    parser.add_argument("jobs", type=int, choices=range(1, 4))
    parser.add_argument("--mirror", default=MIRROR)
    args = parser.parse_args()
    mirror = args.mirror.rstrip("/") + "/"
    if mirror == MIRROR_ROOTS[0]:
        mirror = MIRROR

    targets = manifest_targets(args.manifest, args.download_dir.resolve(), args.wikipedia_dir.resolve(), mirror)
    deferred = set(json.loads(os.environ.get("PREPPERCACHE_DEFERRED_ZIMS", "[]")))
    targets = {target: url for target, url in targets.items() if target.name not in deferred}
    retry_names = json.loads(os.environ.get("PREPPERCACHE_RETRY_ZIM_NAMES", "[]"))
    if retry_names:
        targets = {target: url for target, url in targets.items() if target.name in retry_names}
    if os.environ.get("PREPPERCACHE_SKIP_INSTALLED_ZIMS") == "1":
        targets = {
            target: url for target, url in targets.items()
            if not target.is_file() and not (args.library / target.name).is_file()
        }
    failures = []
    with (args.library / ".preppercache-zim-download.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "Another ZIM download is already running.\n")
        # Recheck at transfer time so fallback manifests and saved retries
        # cannot request an older copy after another job installs a newer one.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from app.preppercache_portal import dated_zim, latest_installed_editions
        installed = {
            path.name for root in {args.library, args.download_dir, args.wikipedia_dir}
            for path in root.glob("*.zim") if path.is_file()
        }
        latest = latest_installed_editions(installed)
        def superseded(target):
            edition = dated_zim(target.name)
            return edition is not None and latest.get(edition[0], edition[1]) > edition[1]
        targets = {target: url for target, url in targets.items() if not superseded(target)}
        total = len(targets)
        print(f"PROGRESS_DOWNLOAD_TOTAL|{total}", flush=True)
        print(f"PROGRESS_DOWNLOAD_FINISHED|0|{total}|", flush=True)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = {
                pool.submit(download, url, target, index, total): (target, url)
                for index, (target, url) in enumerate(targets.items(), 1)
            }
            for finished, task in enumerate(as_completed(pending), 1):
                target, url = pending[task]
                succeeded = task.result()
                if succeeded is None:
                    print(f"PROGRESS_DOWNLOAD_SKIPPED|{target.name}", flush=True)
                elif not succeeded:
                    failures.append(target.name)
                    print(f"PROGRESS_DOWNLOAD_FAILED|{target.name}", flush=True)
                print(f"PROGRESS_DOWNLOAD_FINISHED|{finished}|{total}|{target.name}", flush=True)
        print(f"PROGRESS_DOWNLOAD_COMPLETE|{total}", flush=True)

    if failures:
        print(f"WARNING: {len(failures)} ZIM download(s) failed. Retry the content download to try again:", flush=True)
        print("Failed files: " + ", ".join(failures), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--transfer":
        sys.exit(transfer_main(sys.argv[2], Path(sys.argv[3])))
    main()
