#!/usr/bin/env python3
"""
Compile module JSON into a standalone .lamp with lamp-bible-core.

`lamp-module build` is the apps' own module builder, so a module built here
has core's current layout and its module_format record, and installs as the
type its JSON declares. Core names a module by its meta.id (or the JSON's
filename when there is none), so the output must be <id>.lamp.

lamp-bible-core is expected beside this repository; `core` names another
checkout. Core is built at a named commit, never from whatever that shared
checkout's tree holds: its HEAD by default, or LAMP_CORE_COMMIT. The commit
is exported once into .cache/lamp-bible-core/<commit> and built there under
the machine's build lock; `core_commit()` says which commit a run used.
"""

import sys

# 3.10 for the annotations below; built_database also needs 3.11's
# Connection.deserialize, and checks for it itself.
if sys.version_info < (3, 10):
    sys.exit(f"This needs Python 3.10 or later; this is {sys.version.split()[0]}. "
             "Use .venv/bin/python or Homebrew's python3.")

import contextlib
import fcntl
import functools
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
import zlib
from pathlib import Path
from typing import Optional

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORE = REPOSITORY_ROOT.parent / "lamp-bible-core"
CORE_BUILDS = REPOSITORY_ROOT / ".cache" / "lamp-bible-core"
BUILDLOCK = Path.home() / ".claude" / "bin" / "buildlock"
KEPT_BUILDS = 2
BUILT_STAMP = ".lamp-module-built"
USERS = ".users"


def core_commit(core: Path = DEFAULT_CORE) -> str:
    """The full commit hash core is built at: LAMP_CORE_COMMIT, or core's HEAD."""
    revision = os.environ.get("LAMP_CORE_COMMIT", "HEAD")
    return subprocess.run(
        ["git", "-C", str(core), "rev-parse", "--verify", f"{revision}^{{commit}}"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


@contextlib.contextmanager
def cache_lock():
    """One process at a time exports or prunes; building happens outside it."""
    CORE_BUILDS.mkdir(parents=True, exist_ok=True)
    with open(CORE_BUILDS / ".lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def in_use(tree: Path) -> bool:
    """Whether a live process other than this one is using the export."""
    for user in (tree / USERS).glob("*"):
        try:
            pid = int(user.name)
        except ValueError:
            continue
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            user.unlink(missing_ok=True)
        except PermissionError:
            return True
    return False


def export_core(core: Path, commit: str) -> Path:
    """Core's tree at `commit`, exported once.

    The export is extracted under a name of its own and published by rename,
    under the cache lock, so two runs never share or remove each other's
    copy. A run records itself in the export it uses (a process uses one at
    a time); beyond the latest KEPT_BUILDS, an export goes once no live
    process is recorded in it, so a long run keeps what it took.
    """
    tree = CORE_BUILDS / commit
    with cache_lock():
        for partial in CORE_BUILDS.glob("*.partial-*"):
            # Only a run that died leaves one: extraction holds this lock.
            shutil.rmtree(partial, ignore_errors=True)
        if not (tree / "Package.swift").exists():
            staging = Path(tempfile.mkdtemp(prefix=f"{commit}.partial-", dir=CORE_BUILDS))
            try:
                # The context closes the pipe and waits, so no open file is left to the collector.
                with subprocess.Popen(["git", "-C", str(core), "archive", commit], stdout=subprocess.PIPE) as archive:
                    subprocess.run(["tar", "-x", "-C", str(staging)], stdin=archive.stdout, check=True)
                if archive.returncode != 0:
                    raise RuntimeError(f"git archive {commit} failed in {core}")
                shutil.rmtree(tree, ignore_errors=True)
                staging.rename(tree)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
        for other in CORE_BUILDS.glob(f"*/{USERS}/{os.getpid()}"):
            other.unlink(missing_ok=True)
        (tree / USERS).mkdir(exist_ok=True)
        (tree / USERS / str(os.getpid())).touch()
        tree.touch()
        exports = sorted((p for p in CORE_BUILDS.iterdir() if p.is_dir() and ".partial-" not in p.name),
                         key=lambda p: p.stat().st_mtime, reverse=True)
        for old in exports[KEPT_BUILDS:]:
            if old != tree and not in_use(old):
                shutil.rmtree(old, ignore_errors=True)
    return tree


def finished_build(tree: Path) -> Optional[Path]:
    """The executable a finished build recorded, if it is still one."""
    try:
        recorded = (tree / BUILT_STAMP).read_text().strip()
    except OSError:
        return None
    executable = Path(recorded) if recorded else None
    if executable and executable.is_file() and os.access(executable, os.X_OK):
        return executable
    return None


def locked(command: list) -> list:
    """`command` run under the machine's build lock, where this machine has one."""
    if not BUILDLOCK.exists():
        return command
    name = os.environ.get("LAMP_BUILDLOCK_NAME", "lamp-bible-modules")
    return [str(BUILDLOCK), "--name", name, "--", *command]


def lamp_module_cli(core: Path = DEFAULT_CORE) -> Path:
    """Core's `lamp-module` at a named commit, built once per run.

    Each call touches its export, so a run that keeps using one keeps it from
    being pruned, and checks the executable is still there before handing it
    out, building it again if it is not."""
    # One commit for the whole run, even if the checkout moves on meanwhile,
    # resolved once: a branch deleted later cannot fail the run.
    if core not in _run_commits:
        _run_commits[core] = core_commit(core)
    commit = _run_commits[core]
    executable = _built_cli(core, commit)
    # Recorded as using it, then checked, both under the cache lock: pruning
    # takes that lock and spares a live process's export, so what is checked
    # here is still there when the caller runs it.
    with cache_lock():
        users = CORE_BUILDS / commit / USERS
        if users.parent.is_dir():
            users.mkdir(exist_ok=True)
            (users / str(os.getpid())).touch()
            (CORE_BUILDS / commit).touch()
        runnable = executable.is_file() and os.access(executable, os.X_OK)
    if not runnable:
        _built_cli.cache_clear()
        executable = _built_cli(core, commit)
    return executable


_run_commits: dict = {}


@functools.lru_cache(maxsize=None)
def _built_cli(core: Path, commit: str) -> Path:
    tree = export_core(core, commit)
    # An export never changes, so once its build has finished it is final:
    # later runs take it without queueing for the lock behind others' builds.
    executable = finished_build(tree)
    if executable is None:
        build = ["swift", "build", "-c", "release", "--package-path", str(tree)]
        result = subprocess.run(locked([*build, "--product", "lamp-module"]))
        if result.returncode == 75:
            raise RuntimeError("The build lock could not be taken in time; wait and run again.")
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, build)
        bin_path = subprocess.run(
            [*build, "--show-bin-path"], check=True, capture_output=True, text=True
        ).stdout.strip()
        executable = Path(bin_path) / "lamp-module"
        # Written whole, then renamed: a run that dies mid-write leaves no stamp.
        partial = tree / f"{BUILT_STAMP}.{os.getpid()}"
        partial.write_text(f"{executable}\n")
        os.replace(partial, tree / BUILT_STAMP)
    print(f"lamp-bible-core {commit}", file=sys.stderr)
    return executable


def _clear_run():
    _built_cli.cache_clear()
    _run_commits.clear()


lamp_module_cli.cache_clear = _clear_run


def list_search_words(database_path: Path, core: Path = DEFAULT_CORE) -> None:
    """List each full-text index's words in an uncompressed database.

    Core's `*word` search reads these lists, and `lamp-module build` writes them
    into every module it compiles; a database assembled here needs this call
    instead. Run it after the last write to any FTS table: a later write leaves
    that index's list stale, which search notices and reads the text instead.
    """
    subprocess.run(
        [str(lamp_module_cli(core)), "search-words", str(database_path)],
        check=True,
    )


def versify(references, source: str, target: str, core: Path = DEFAULT_CORE) -> dict:
    """Each BBCCCVVV reference in `source`'s numbering, as `target` numbers it.

    Maps a reference to (verse, last verse of its chapter) in the target, or to
    None where the source has no such verse or the target none for it. The
    schemes are core's, by the names a module's `versification` field takes
    ("org" for the Hebrew and Greek, "eng" for Lamp's own).

    Where the target numbers two verses for one (core 8b505b1 onwards prints
    them all, "19050001,19050002 21"), this takes the first, as core's
    `convert` did, so what these scripts write is unchanged. A psalm title,
    verse 0, maps to None, as `versify` answered before it accepted verse 0:
    no caller has yet been made to place a title.
    """
    references = sorted(set(references))
    result = subprocess.run(
        [str(lamp_module_cli(core)), "versify", source, target],
        input="".join(f"{reference}\n" for reference in references),
        capture_output=True, text=True, check=True,
    )
    lines = result.stdout.splitlines()
    if len(lines) != len(references):
        raise RuntimeError(f"lamp-module versify answered {len(lines)} of {len(references)} references")
    return {reference: None if reference % 1_000 == 0 else parse_versify_line(line)
            for reference, line in zip(references, lines)}


def parse_versify_line(line: str) -> tuple[int, int] | None:
    """(first counterpart, last verse of its chapter) from one line of
    `lamp-module versify`, or None for "-"."""
    fields = line.split()
    if not fields or fields[0] == "-":
        return None
    return int(fields[0].split(",")[0]), int(fields[1])


def build_module(json_path: Path, lamp_path: Path, core: Path = DEFAULT_CORE) -> Path:
    """Compile `json_path` into `lamp_path` and return it."""
    lamp_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(lamp_module_cli(core)), "build", str(json_path), str(lamp_path)],
        check=True,
    )
    return lamp_path


NAME_MAX = 255


def printable(text: str) -> str:
    """`text` as sys.stdout can always print it: whatever its encoding
    cannot write (a lone surrogate, or any non-ASCII on an ASCII stream)
    escaped with backslashreplace. UTF-8 where stdout names no encoding."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    return text.encode(encoding, "backslashreplace").decode(encoding)


def is_plain_filename(module_id) -> bool:
    """Whether `<module_id>.json` and `<module_id>.lamp` each name one file in
    a folder: no path separator, no control character or line break, strict
    UTF-8, and short enough."""
    if not isinstance(module_id, str) or not module_id:
        return False
    # Control characters (NUL among them) and line or paragraph separators:
    # every boundary str.splitlines knows is one of these.
    if any(unicodedata.category(character) in ("Cc", "Zl", "Zp") for character in module_id):
        return False
    if Path(module_id).name != module_id:
        return False
    # "." and ".." pass the test above; core reads "...lamp" as no extension.
    if not module_id.strip("."):
        return False
    try:
        # Strict: os.fsencode would let a lone surrogate through.
        return len(f"{module_id}.lamp".encode("utf-8")) <= NAME_MAX
    except UnicodeError:
        return False


# Foundation's JSON parser reads an integer literal as a Decimal: the longest
# run of leading digits that fits its 128-bit mantissa, then a power of ten
# of at most 127 for the digits it drops. Measured against lamp-module at
# ed3e543: 2**128 - 1 times 10**127 is read; 10**166 is "not valid JSON".
# A literal with a fraction or an exponent is a Double, as every finite
# Python float is.
DECIMAL_MANTISSA = 2 ** 128 - 1
DECIMAL_MAX_EXPONENT = 127


def parsable_integer(value: int) -> bool:
    """Whether core's JSON parser reads `value` written as an integer literal."""
    if abs(value) >= 10 ** (len(str(DECIMAL_MANTISSA)) + DECIMAL_MAX_EXPONENT):
        return False  # 167 digits or more, decided before str() meets its limit
    digits = str(abs(value))
    kept = len(str(DECIMAL_MANTISSA))
    if int(digits[:kept]) > DECIMAL_MANTISSA:
        kept -= 1
    return len(digits) - kept <= DECIMAL_MAX_EXPONENT


def unparsable_number(data) -> Optional[str]:
    """The JSON path of the first integer in `data` core cannot parse, if any."""
    pending = [("", data)]
    while pending:
        path, value = pending.pop()
        if isinstance(value, dict):
            pending.extend((f"{path}/{key}", item) for key, item in reversed(list(value.items())))
        elif isinstance(value, list):
            pending.extend((f"{path}/{index}", item) for index, item in reversed(list(enumerate(value))))
        elif isinstance(value, int) and not isinstance(value, bool) and not parsable_integer(value):
            return path or "/"
    return None


class ModuleRefused(ValueError):
    """`lamp-module build` failed and `lamp-module inspect` refuses the JSON
    too: the module's fault, not core's. Build exits 1 for a disk or SQLite
    fault as well, so a failed build alone says nothing about the module."""


def inspect_module(json_path: Path, core: Path = DEFAULT_CORE) -> bool:
    """Whether `lamp-module inspect` accepts `json_path` (True) or, having
    inspected it, refuses it (False).

    Inspect exits 1 for a file it could not read or parse as well, printing
    "<file>: invalid" with no kind; only "<file>: invalid <kind>", its line
    for an inspection that ran, is a verdict on the module. Anything else
    raises CalledProcessError."""
    command = [str(lamp_module_cli(core)), "inspect", str(json_path)]
    result = subprocess.run(command, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if sys.stdout is not None:  # no stdout at all (a detached run): nothing to echo
        sys.stdout.write(printable(result.stdout))
    if result.returncode == 0:
        return True
    # On "\n" alone, as core prints it: splitlines would also break the line
    # at a separator in the file's name.
    lines = result.stdout.split("\n")
    verdict = re.fullmatch(rf"{re.escape(json_path.name)}: invalid \S+", lines[0]) if lines else None
    if result.returncode > 0 and verdict:
        return False
    raise subprocess.CalledProcessError(result.returncode, command, output=result.stdout)


def _failed_build_of(error: subprocess.CalledProcessError, source: Path) -> bool:
    """Whether `error` is `lamp-module build <source>` exiting with an error,
    not the toolchain building lamp-module, nor a crash."""
    command = error.cmd if isinstance(error.cmd, (list, tuple)) else []
    return (len(command) >= 3 and Path(str(command[0])).name == "lamp-module"
            and command[1] == "build" and command[2] == str(source) and error.returncode > 0)


def built_database(data: dict, core: Path = DEFAULT_CORE) -> sqlite3.Connection:
    """`data` as `lamp-module build` stores it, opened in memory.

    The JSON is written to a temporary folder as `<meta.id>.json`, the name
    core gives the module. Raises ModuleRefused for a module refused on its
    own content (an id that is not a plain filename, JSON core cannot read,
    or one core's build and inspect both refuse), and anything else for a
    fault in core or this machine.
    """
    if not hasattr(sqlite3.Connection, "deserialize"):
        raise RuntimeError("Building with core needs Python 3.11 or later "
                           f"(sqlite3.Connection.deserialize); this is {sys.version.split()[0]}")
    module_id = (data.get("meta") or {}).get("id")
    if not is_plain_filename(module_id):
        raise ModuleRefused(f"Module id {module_id!r} is not a plain filename")
    unparsable = unparsable_number(data)
    if unparsable:
        raise ModuleRefused(f"Module {module_id} has a number at {unparsable} core's JSON parser cannot read")
    try:
        # Strict, as core reads it: no NaN or Infinity, no lone surrogate.
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, UnicodeError) as error:
        raise ModuleRefused(f"Module {module_id} is not valid JSON text: {error}") from error
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / f"{module_id}.json"
        source.write_bytes(encoded)
        try:
            lamp = build_module(source, Path(directory) / f"{module_id}.lamp", core)
        except subprocess.CalledProcessError as error:
            if _failed_build_of(error, source) and not inspect_module(source, core):
                raise ModuleRefused(f"lamp-module refused {module_id} (build exit {error.returncode})") from error
            raise
        database = zlib.decompress(lamp.read_bytes(), -15)
    connection = sqlite3.connect(":memory:")
    connection.deserialize(database)
    return connection


def build_series(series_path: Path, volumes: Path, lamp_path: Path, core: Path = DEFAULT_CORE) -> Path:
    """Compile a commentary series and its volumes into `lamp_path` and return it.

    When every entry in the series' `volumes` gives an `id`, core builds exactly
    `<id>.json` from `volumes`; when none does, it builds every commentary
    volume in `volumes` and its subfolders.
    """
    lamp_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(lamp_module_cli(core)), "build-series", str(series_path), str(volumes), str(lamp_path)],
        check=True,
    )
    return lamp_path
