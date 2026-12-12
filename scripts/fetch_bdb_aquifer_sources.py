#!/usr/bin/env python3
"""Fetch the pinned BDB sources by commit and check them against the manifest.

sources/bdb_aquifer/manifest.json pins each source the BDB rebuild reads:

- BibleAquifer/BDBHebrewLexicon and BibleAquifer/BDBAramaicLexicon (CC0), the
  23 eng/json/NNN.content.json files and eng/metadata.json of each, at the
  commit their v2026-11-20 release tags;
- jcuenod/BDB's data/raw.html, read only for entry numbers and printed pages.

Every file is pinned by its git blob id (what GitHub's tree lists at the
commit) and its SHA-256. A file is fetched from raw.githubusercontent.com at
the pinned commit, never a branch, checked against both, and only then moved
into place. Files already present are checked and left alone; a present file
that does not match is refused, not overwritten, unless --replace is given.

Usage:
    python3 scripts/fetch_bdb_aquifer_sources.py          # fetch what is missing, check all
    python3 scripts/fetch_bdb_aquifer_sources.py --check  # check only, fetch nothing
"""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = REPOSITORY_ROOT / "sources/bdb_aquifer"
MANIFEST = SOURCE_ROOT / "manifest.json"
RAW_URL = "https://raw.githubusercontent.com/{repository}/{commit}/{path}"


class SourceMismatch(ValueError):
    pass


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# What the manifest must pin: every Aquifer content file and the metadata of
# both repositories, and raw.html. A manifest missing one, or naming a branch
# rather than a commit, is refused.
INVENTORY = {
    "aquifer-hebrew": {f"eng/json/{n:03d}.content.json" for n in range(23)} | {"eng/metadata.json"},
    "aquifer-aramaic": {f"eng/json/{n:03d}.content.json" for n in range(23)} | {"eng/metadata.json"},
    "jcuenod-raw": {"data/raw.html"},
}


def load_manifest(path: Path = MANIFEST) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    check_manifest(manifest)
    return manifest


def check_manifest(manifest: dict):
    sources = {source.get("id"): source for source in manifest.get("sources", [])}
    if set(sources) != set(INVENTORY) or len(sources) != len(manifest["sources"]):
        raise SourceMismatch(f"manifest sources {sorted(map(str, sources))}, expected {sorted(INVENTORY)}")
    for source_id, source in sources.items():
        repository = str(source.get("repository"))
        if (not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
                or any(part in (".", "..") for part in repository.split("/"))):
            raise SourceMismatch(f"{source_id}: repository {source.get('repository')!r} is not owner/name")
        if not re.fullmatch(r"[0-9a-f]{40}", str(source.get("commit"))):
            raise SourceMismatch(f"{source_id}: commit {source.get('commit')!r} is not a full commit id")
        if set(source.get("files", {})) != INVENTORY[source_id]:
            raise SourceMismatch(f"{source_id}: pinned files differ from the inventory: "
                                 f"{sorted(set(source.get('files', {})) ^ INVENTORY[source_id])}")
        for path, pin in source["files"].items():
            if (not isinstance(pin.get("size"), int) or not re.fullmatch(r"[0-9a-f]{40}", str(pin.get("gitBlob")))
                    or not re.fullmatch(r"[0-9a-f]{64}", str(pin.get("sha256")))):
                raise SourceMismatch(f"{source_id} {path}: pin of unknown shape")


def pinned_files(manifest: dict) -> Iterator[Tuple[dict, str, dict]]:
    """(source, path within its repository, pin) for every pinned file."""
    for source in manifest["sources"]:
        for path, pin in source["files"].items():
            yield source, path, pin


def local_path(root: Path, source: dict, path: str) -> Path:
    return root / source["directory"] / path


def check_bytes(data: bytes, pin: dict, label: str):
    problems = []
    if len(data) != pin["size"]:
        problems.append(f"size {len(data)} != {pin['size']}")
    if git_blob_id(data) != pin["gitBlob"]:
        problems.append("git blob id differs")
    if sha256(data) != pin["sha256"]:
        problems.append("SHA-256 differs")
    if problems:
        raise SourceMismatch(f"{label}: " + "; ".join(problems))


def check_file(path: Path, pin: dict) -> Optional[str]:
    """None if the file matches its pin, else why not."""
    if path.is_symlink() and not path.exists():
        return "a dangling link"
    if not path.is_file():
        return "missing"
    try:
        check_bytes(path.read_bytes(), pin, str(path))
    except SourceMismatch as error:
        return str(error)
    return None


def write_atomically(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        if os.path.lexists(temporary):
            os.unlink(temporary)
        raise


def fetch(source: dict, path: str) -> bytes:
    url = RAW_URL.format(repository=source["repository"], commit=source["commit"], path=path)
    request = urllib.request.Request(url, headers={"User-Agent": "source-fetch"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def run(root: Path, manifest: dict, check_only: bool, replace: bool) -> List[str]:
    """Fetch or check every pinned file; return the problems left."""
    problems = []
    for source, path, pin in pinned_files(manifest):
        target = local_path(root, source, path)
        state = check_file(target, pin)
        if state is None:
            continue
        if check_only or (state != "missing" and not replace):
            problems.append(f"{source['repository']} {path}: {state}")
            continue
        data = fetch(source, path)
        check_bytes(data, pin, f"{source['repository']}@{source['commit'][:7]} {path}")
        # Look again before moving the download into place: a file that
        # appeared meanwhile is left alone unless --replace. (A file created
        # between this look and the move is still replaced; one fetch at a
        # time is assumed.)
        if not replace and os.path.lexists(target):
            if check_file(target, pin) is not None:
                problems.append(f"{source['repository']} {path}: appeared during the fetch and does not match")
            continue
        write_atomically(target, data)
        print(f"fetched {target.relative_to(root)}")
    return problems


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=SOURCE_ROOT)
    parser.add_argument("--check", action="store_true", help="check only; fetch nothing")
    parser.add_argument("--replace", action="store_true", help="replace present files that do not match")
    args = parser.parse_args(argv)
    try:
        problems = run(args.root, load_manifest(), args.check, args.replace)
    except SourceMismatch as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    count = sum(1 for _ in pinned_files(load_manifest()))
    print(f"All {count} pinned files match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
