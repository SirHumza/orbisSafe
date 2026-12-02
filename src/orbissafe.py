#!/usr/bin/env python3
"""Host backup/verification for opaque save files; never writes game saves."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import time
import zipfile

CHUNK = 64 * 1024
MAX_MANIFEST = 8 * 1024 * 1024
MAX_CENTRAL_DIR = 16 * 1024 * 1024
MAX_FILES = 10000
MAX_TOTAL = 16 * 1024 ** 3
MANIFEST = "manifest.json"
FORMAT = "orbissafe-backup/1"
COMPONENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._ -]{0,127}\Z")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)
}


class InvalidBackup(ValueError):
    """The operation won't produce a trustworthy backup or plan."""


def require(ok, message):
    if not ok:
        raise InvalidBackup(message)


def identifier(value):
    require(isinstance(value, str) and IDENTIFIER.fullmatch(value),
            "invalid console, user or title identifier")
    return value


def file_path(name):
    parts = name.split("/")
    require(len(parts) <= 32 and len(name) <= 1024 and all(
        COMPONENT.fullmatch(part) and not part.endswith((".", " "))
        and part.split(".")[0].upper() not in RESERVED
        for part in parts), "unsafe or unsupported save path")
    return parts


def validate_paths(names):
    seen = set()
    prefixes = {}
    files = set()
    for name in names:
        parts = file_path(name)
        folded = name.casefold()
        require(folded not in seen, "duplicate or case-colliding save path")
        seen.add(folded)
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            key = prefix.casefold()
            require(prefixes.setdefault(key, prefix) == prefix,
                    "case-colliding save directory")
            if i < len(parts):
                require(key not in files, "file/directory path conflict")
        files.add(folded)
    for name in seen:
        parents = PurePosixPath(name).parents
        require(not any(str(parent) in files for parent in parents),
                "file/directory path conflict")


def signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def walk_saves(root):
    require(root.is_dir() and not root.is_symlink(),
            "save root must be a non-symlink directory")
    entries = {}
    total = 0

    def fail(err):
        raise err

    for directory, folders, names, fd in os.fwalk(root, topdown=True, onerror=fail,
                                                    follow_symlinks=False):
        for folder in folders:
            path = Path(directory, folder)
            require(stat.S_ISDIR(os.stat(folder, dir_fd=fd, follow_symlinks=False).st_mode),
                    "symlink or non-directory encountered")
            file_path(path.relative_to(root).as_posix())
        for name in names:
            path = Path(directory, name)
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(st.st_mode), "non-regular save file encountered")
            total += st.st_size
            entries[path.relative_to(root).as_posix()] = signature(st)
            require(len(entries) <= MAX_FILES and total <= MAX_TOTAL,
                    "backup exceeds supported limits")
    validate_paths(entries)
    return entries


def stream(source, expected_size, output=None):
    length = 0
    digest = hashlib.sha256()
    while data := source.read(CHUNK):
        length += len(data)
        require(length <= expected_size, "file larger than declared")
        digest.update(data)
        if output is not None:
            output.write(data)
    require(length == expected_size, "file shorter than declared")
    return digest.hexdigest()


def read_regular(root, name, expected, output):
    # Open each component relative to a pinned directory FD, never following
    # a symlink even if another local process changes a parent during the scan.
    parts = file_path(name)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=fd)
            os.close(fd)
            fd = child
        leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                       dir_fd=fd)
        with os.fdopen(leaf, "rb") as source:
            before = os.fstat(source.fileno())
            require(stat.S_ISREG(before.st_mode) and signature(before) == expected,
                    "save changed before backup")
            digest = stream(source, before.st_size, output)
            require(signature(os.fstat(source.fileno())) == expected,
                    "save changed during backup")
            return digest
    finally:
        os.close(fd)


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def create_backup(source, archive, console, user, title):
    for value in (console, user, title):
        identifier(value)
    require(not source.is_symlink(), "save root cannot be a symlink")
    source = source.resolve(strict=True)
    require(archive.parent.is_dir(), "archive parent does not exist")
    archive = archive.parent.resolve(strict=True) / archive.name
    require(source not in archive.parents and source != archive,
            "archive cannot be inside the save root")
    require(not archive.exists() and not archive.is_symlink(),
            "archive already exists")
    before = walk_saves(source)
    require(before, "empty save root")
    manifest = dict(format=FORMAT, console=console, user=user, title=title,
                    files=[])
    with tempfile.NamedTemporaryFile(dir=archive.parent, prefix=".orbissafe-",
                                     suffix=".tmp") as tmp:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, sig in sorted(before.items()):
                with z.open("files/" + name, "w", force_zip64=True) as out:
                    sha = read_regular(source, name, sig, out)
                manifest["files"].append(dict(path=name, size=sig[2], sha256=sha))
            require(walk_saves(source) == before, "save tree changed during backup")
            payload = json.dumps(manifest, separators=(",", ":"), sort_keys=True)
            require(len(payload) <= MAX_MANIFEST, "manifest exceeds supported limits")
            z.writestr(MANIFEST, payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        verify_archive(Path(tmp.name))
        # Same-directory hard link publishes atomically without replacing an
        # archive even if another backup job won the name race.
        os.link(tmp.name, archive)
    sync_directory(archive.parent)
    return summary(manifest)


def snapshot_manifest(source, console, user, title):
    for value in (console, user, title):
        identifier(value)
    entries = walk_saves(source)
    require(entries, "empty save root")
    records = []
    for name, sig in sorted(entries.items()):
        records.append(dict(path=name, size=sig[2],
                            sha256=read_regular(source, name, sig, None)))
    require(walk_saves(source) == entries, "save tree changed during scan")
    return dict(format=FORMAT, console=console, user=user, title=title, files=records)


def snapshot_id(manifest):
    canonical = json.dumps(manifest, separators=(",", ":"), sort_keys=True)
    require(len(canonical) <= MAX_MANIFEST, "manifest exceeds supported limits")
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def scan_once(source, destination, console, user, title):
    require(not source.is_symlink() and not destination.is_symlink(),
            "scan roots cannot be symlinks")
    source = source.resolve(strict=True)
    destination = destination.resolve(strict=True)
    require(destination.is_dir() and source != destination
            and source not in destination.parents,
            "backup directory must be outside the save root")
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    lock_path = destination / ".orbissafe.lock"
    fd = os.open(lock_path, flags, 0o600)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode), "invalid scan lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"operation": "scan-once", "outcome": "busy"}
        current = snapshot_manifest(source, console, user, title)
        key = snapshot_id(current)
        archive = destination / (key + ".zip")
        if archive.exists() or archive.is_symlink():
            require(verify_archive(archive) == current,
                    "existing generation does not match expected content")
            return dict(operation="scan-once", outcome="unchanged",
                        generation=key, **summary(current))
        with tempfile.TemporaryDirectory(dir=destination, prefix=".orbissafe-stage-") as stage:
            staged = Path(stage, "backup.zip")
            create_backup(source, staged, console, user, title)
            require(verify_archive(staged) == current,
                    "save tree changed between scan and backup")
            os.link(staged, archive)
        sync_directory(destination)
        return dict(operation="scan-once", outcome="created",
                    generation=key, **summary(current))
    finally:
        os.close(fd)


def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate manifest property")
        result[key] = value
    return result


def verify_archive(archive):
    # ZipFile loads the entire central directory before exposing infolist().
    # Bound it on the same descriptor first using the stdlib's ZIP64-aware
    # footer parser. This host prototype targets CPython 3.9+.
    fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        st = os.fstat(source.fileno())
        require(stat.S_ISREG(st.st_mode), "archive must be a regular file")
        end = zipfile._EndRecData(source)
        require(end and 1 < end[zipfile._ECD_ENTRIES_TOTAL] <= MAX_FILES + 1
                and 0 < end[zipfile._ECD_SIZE] <= MAX_CENTRAL_DIR,
                "invalid or excessive archive central directory")
        result = verify_zip(source)
        require(signature(os.fstat(source.fileno())) == signature(st),
                "archive changed during verification")
        return result


def verify_zip(archive):
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        require(1 < len(infos) <= MAX_FILES + 1, "invalid archive entry count")
        members = {}
        for info in infos:
            name = info.orig_filename
            mode = (info.external_attr >> 16) & 0xFFFF
            require(name == info.filename and name not in members
                    and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                    and not info.is_dir() and not (info.flag_bits & 1)
                    and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "duplicate or unsupported archive member")
            require(name == MANIFEST or name.startswith("files/"),
                    "unexpected archive member")
            if name != MANIFEST:
                file_path(name[6:])
            members[name] = info
        manifest_info = members.get(MANIFEST)
        require(manifest_info is not None and 0 < manifest_info.file_size <= MAX_MANIFEST,
                "missing or excessive manifest")
        with z.open(manifest_info) as source:
            raw = source.read(MAX_MANIFEST + 1)
        require(len(raw) == manifest_info.file_size, "manifest exceeds supported limits")
        manifest = json.loads(raw, object_pairs_hook=unique_pairs)
        require(isinstance(manifest, dict)
                and set(manifest) == {"format", "console", "user", "title", "files"}
                and manifest["format"] == FORMAT, "unsupported manifest")
        for field in ("console", "user", "title"):
            identifier(manifest[field])
        files = manifest["files"]
        require(isinstance(files, list) and len(files) == len(infos) - 1,
                "manifest/archive count mismatch")
        names = []
        total = 0
        for entry in files:
            require(isinstance(entry, dict)
                    and set(entry) == {"path", "size", "sha256"}
                    and isinstance(entry["path"], str)
                    and type(entry["size"]) is int and entry["size"] >= 0
                    and isinstance(entry["sha256"], str)
                    and DIGEST.fullmatch(entry["sha256"]), "invalid manifest entry")
            names.append(entry["path"])
            total += entry["size"]
            require(total <= MAX_TOTAL, "archive exceeds supported limits")
            info = members.get("files/" + entry["path"])
            require(info is not None and info.file_size == entry["size"],
                    "missing member or size mismatch")
        validate_paths(names)
        for entry in files:
            with z.open(members["files/" + entry["path"]]) as source:
                require(stream(source, entry["size"]) == entry["sha256"],
                        "member hash mismatch")
    return manifest


def summary(manifest):
    return {**{k: manifest[k] for k in ("format", "console", "user", "title")},
            "file_count": len(manifest["files"]),
            "bytes": sum(x["size"] for x in manifest["files"])}


def restore_plan(archive, bindings, target):
    manifest = verify_archive(archive)
    expected = tuple(identifier(value) for value in bindings)
    require(tuple(manifest[k] for k in ("console", "user", "title")) == expected,
            "backup console/user/title does not match target")
    require(not target.is_symlink(), "restore target cannot be a symlink")
    path = target.resolve(strict=False)
    require(not target.exists(), "restore target must not exist")
    require(path.parent.is_dir(), "restore target parent must exist")
    # Staging only. No path is opened for writing, and there is no apply mode.
    return {"operation": "restore-plan", "writes": False,
            "staging_only": True, **summary(manifest)}


def main():
    parser = argparse.ArgumentParser(prog="orbissafe")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("source", type=Path)
    backup.add_argument("archive", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("archive", type=Path)
    plan = commands.add_parser("restore-plan")
    plan.add_argument("archive", type=Path)
    plan.add_argument("target", type=Path)
    scan = commands.add_parser("scan-once")
    watch = commands.add_parser("watch")
    for command in (scan, watch):
        command.add_argument("source", type=Path)
        command.add_argument("destination", type=Path)
    watch.add_argument("--interval", type=int, default=60, metavar="SECONDS")
    for command in (backup, plan, scan, watch):
        for name in ("console", "user", "title"):
            command.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if args.command == "watch":
        if not 10 <= args.interval <= 3600:
            parser.error("--interval must be 10 to 3600 seconds")
        try:
            while True:
                exit_code = run_command(args)
                if exit_code:
                    print(json.dumps({"retry_in_seconds": args.interval}), flush=True)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0
    return run_command(args)


def run_command(args):
    try:
        if args.command == "backup":
            result = create_backup(args.source, args.archive, args.console, args.user,
                                   args.title)
        elif args.command == "verify":
            result = summary(verify_archive(args.archive))
        elif args.command in ("scan-once", "watch"):
            result = scan_once(args.source, args.destination, args.console, args.user,
                               args.title)
        else:
            result = restore_plan(args.archive, (args.console, args.user, args.title),
                                  args.target)
        print(json.dumps({"ok": True, **result}, sort_keys=True), flush=True)
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile,
            NotImplementedError, RecursionError):
        # Do not echo raw archive member names, local paths, or OS errors.
        print(json.dumps({"ok": False, "error": "BACKUP_INVALID_OR_UNAVAILABLE"}), flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
