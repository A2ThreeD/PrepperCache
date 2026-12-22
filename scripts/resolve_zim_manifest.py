#!/usr/bin/env python3
# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Replace dated manifest URLs with the newest edition in the selected catalog.

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.preppercache_portal import dated_zim


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href", "")
            if href:
                self.hrefs.append(href)


def listing(url: str) -> list[str]:
    request = Request(url, headers={"User-Agent": "PrepperCache-Portal"})
    with urlopen(request, timeout=30) as response:
        parser = Links()
        parser.feed(response.read().decode("utf-8", errors="replace"))
    return parser.hrefs


def latest_catalog_names(root: str) -> dict[str, tuple[tuple[int, int, str], str]]:
    root = root.rstrip("/") + "/"
    categories = {
        href.rstrip("/") for href in listing(root)
        if re.fullmatch(r"[A-Za-z0-9_-]+/", href)
    }
    newest = {}
    for category in sorted(categories):
        directory = urljoin(root, category + "/")
        for href in listing(directory):
            if "/" in href or not href.endswith(".zim"):
                continue
            name = Path(urlparse(href).path).name
            edition = dated_zim(name)
            if not edition:
                continue
            family, version = edition
            if family not in newest or version > newest[family][0]:
                newest[family] = (version, urljoin(directory, href))
    return newest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--catalog-root", required=True)
    args = parser.parse_args()
    newest = latest_catalog_names(args.catalog_root)
    lines = []
    for line in args.manifest.read_text().splitlines():
        url = line.strip()
        if not url or url.startswith("#"):
            lines.append(line)
            continue
        edition = dated_zim(Path(urlparse(url).path).name)
        latest = newest.get(edition[0]) if edition else None
        lines.append(latest[1] if latest and latest[0] > edition[1] else line)
    args.output.write_text("\n".join(lines).rstrip() + "\n")


if __name__ == "__main__":
    main()
