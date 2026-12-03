#!/usr/bin/env python3
"""Host backup/verification for opaque save files; never writes game saves."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import heapq
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time
import zipfile
import zlib

CHUNK = 64 * 1024
MAX_MANIFEST = 8 * 1024 * 1024
MAX_CENTRAL_DIR = 16 * 1024 * 1024
MAX_FILES = 10000
MAX_TOTAL = 16 * 1024 ** 3
MANIFEST = "manifest.json"
FORMAT = "orbissafe-backup/2"
LEGACY_FORMAT = "orbissafe-backup/1"
REGISTRY_FORMAT = "orbissafe-registry-fixture/1"
COLLECTION_FORMAT = "orbissafe-collection/1"
MAX_COLLECTION = 256
MAX_INVENTORY_ENTRIES = 100000
MAX_INVENTORY_PAGE = 32
MAX_PROFILE = 512 * 1024
MAX_REGISTRY_FIXTURE = 4096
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


def validate_paths(names, directories=()):
    seen = {}
    prefixes = {}
    files = set()
    paths = []
    for name, kind in [(name, "file") for name in names] + [
            (name, "directory") for name in directories]:
        parts = file_path(name)
        folded = name.casefold()
        require(folded not in seen, "duplicate or case-colliding save path")
        seen[folded] = kind
        paths.append((parts, kind))
        if kind == "file":
            files.add(folded)
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            key = prefix.casefold()
            require(prefixes.setdefault(key, prefix) == prefix,
                    "case-colliding save directory")
    for parts, _ in paths:
        require(not any("/".join(parts[:i]).casefold() in files
                        for i in range(1, len(parts))),
                "file/directory path conflict")


def signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def walk_saves(root):
    require(root.is_dir() and not root.is_symlink(),
            "save root must be a non-symlink directory")
    entries = {}
    directories = set()
    total = 0

    def fail(err):
        raise err

    for directory, folders, names, fd in os.fwalk(root, topdown=True, onerror=fail,
                                                    follow_symlinks=False):
        for folder in folders:
            path = Path(directory, folder)
            require(stat.S_ISDIR(os.stat(folder, dir_fd=fd, follow_symlinks=False).st_mode),
                    "symlink or non-directory encountered")
            relative = path.relative_to(root).as_posix()
            file_path(relative)
            directories.add(relative)
            require(len(entries) + len(directories) <= MAX_FILES,
                    "backup exceeds supported limits")
        for name in names:
            path = Path(directory, name)
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(st.st_mode), "non-regular save file encountered")
            total += st.st_size
            entries[path.relative_to(root).as_posix()] = signature(st)
            require(len(entries) + len(directories) <= MAX_FILES and total <= MAX_TOTAL,
                    "backup exceeds supported limits")
    require(len(entries) + len(directories) <= MAX_FILES,
            "backup exceeds supported limits")
    validate_paths(entries, directories)
    return entries, sorted(directories)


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


def create_backup(source, archive, console, user, title, expected_manifest=None):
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
    before, directories = walk_saves(source)
    require(before or directories, "empty save root")
    manifest = dict(format=FORMAT, console=console, user=user, title=title,
                    directories=directories, files=[])
    with tempfile.NamedTemporaryFile(dir=archive.parent, prefix=".orbissafe-",
                                     suffix=".tmp") as tmp:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, sig in sorted(before.items()):
                with z.open("files/" + name, "w", force_zip64=True) as out:
                    sha = read_regular(source, name, sig, out)
                manifest["files"].append(dict(path=name, size=sig[2], sha256=sha))
            require(walk_saves(source) == (before, directories),
                    "save tree changed during backup")
            require(expected_manifest is None or manifest == expected_manifest,
                    "backup content does not match expected manifest")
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


def _read_pinned_file(parent_fd, name, limit):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(source.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                and 0 <= before.st_size <= limit,
                "invalid generation metadata file")
        data = source.read(limit + 1)
        require(len(data) == before.st_size and
                signature(os.fstat(source.fileno())) == signature(before),
                "generation metadata changed while reading")
        return data, signature(before)


def _validate_generation_manifest(raw, generation_id):
    try:
        manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidBackup("invalid generation manifest") from error
    require(isinstance(manifest, dict) and set(manifest) ==
            {"format", "console", "user", "title", "directories", "files"}
            and manifest.get("format") == FORMAT,
            "unsupported generation manifest")
    canonical = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("ascii")
    require(canonical == raw, "generation manifest is not canonical")
    for field in ("console", "user", "title"):
        identifier(manifest[field])
    files, directories = manifest["files"], manifest["directories"]
    require(isinstance(files, list) and isinstance(directories, list)
            and len(files) + len(directories) <= MAX_FILES
            and all(isinstance(name, str) for name in directories),
            "invalid generation entry lists")
    require(directories == sorted(directories), "unsorted generation directories")
    names, total = [], 0
    for entry in files:
        require(isinstance(entry, dict) and set(entry) == {"path", "size", "sha256"}
                and isinstance(entry["path"], str)
                and type(entry["size"]) is int and 0 <= entry["size"] <= MAX_TOTAL
                and isinstance(entry["sha256"], str)
                and DIGEST.fullmatch(entry["sha256"]),
                "invalid generation file record")
        names.append(entry["path"])
        total += entry["size"]
        require(total <= MAX_TOTAL, "generation exceeds supported limits")
    require(names == sorted(names), "unsorted generation files")
    validate_paths(names, directories)
    require(names or directories, "empty generation")
    require(snapshot_id(manifest) == generation_id,
            "generation directory name does not match manifest")
    return manifest


def _scan_generation_tree(root_fd):
    files, directories, signatures = {}, set(), {}

    def visit(dir_fd, prefix):
        for name in os.listdir(dir_fd):
            relative = f"{prefix}/{name}" if prefix else name
            file_path(relative)
            st = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
            signatures[relative] = signature(st)
            if stat.S_ISDIR(st.st_mode):
                directories.add(relative)
                require(len(files) + len(directories) <= MAX_FILES,
                        "generation exceeds supported limits")
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=dir_fd)
                try:
                    visit(child, relative)
                finally:
                    os.close(child)
            else:
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1,
                        "generation contains a symlink or non-regular file")
                files[relative] = st.st_size
                require(len(files) + len(directories) <= MAX_FILES,
                        "generation exceeds supported limits")
    visit(root_fd, "")
    return files, sorted(directories), signatures


def _open_generation_file(root_fd, name):
    fd = os.dup(root_fd)
    try:
        parts = file_path(name)
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=fd)
            os.close(fd)
            fd = child
        return os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                       dir_fd=fd)
    finally:
        os.close(fd)


def _copy_generation_files(root_fd, manifest, signatures, staging):
    for directory in manifest["directories"]:
        (staging / Path(*file_path(directory))).mkdir(mode=0o700, parents=True,
                                                       exist_ok=True)
    for record in manifest["files"]:
        source_fd = _open_generation_file(root_fd, record["path"])
        target = staging.joinpath(*file_path(record["path"]))
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(source_fd, "rb") as source, target.open("xb") as output:
            before = os.fstat(source.fileno())
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                    and before.st_size == record["size"]
                    and signature(before) == signatures[record["path"]],
                    "generation file changed before import")
            require(stream(source, record["size"], output) == record["sha256"],
                    "generation file hash mismatch")
            require(signature(os.fstat(source.fileno())) == signatures[record["path"]],
                    "generation file changed during import")


def import_generation(generation, archive, bindings):
    generation = Path(generation)
    require(DIGEST.fullmatch(generation.name), "invalid generation directory name")
    generation_fd = os.open(generation, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        root_before = os.fstat(generation_fd)
        root_names = set(os.listdir(generation_fd))
        require(root_names == {"files", "manifest.json", "COMPLETE"},
                "incomplete or unexpected generation contents")
        marker, marker_signature = _read_pinned_file(generation_fd, "COMPLETE", 0)
        require(marker == b"", "invalid generation completion marker")
        raw_manifest, manifest_signature = _read_pinned_file(
            generation_fd, "manifest.json", MAX_MANIFEST)
        manifest = _validate_generation_manifest(raw_manifest, generation.name)
        check_binding(manifest, bindings)
        files_fd = os.open("files", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                           dir_fd=generation_fd)
        try:
            files_root_before = os.fstat(files_fd)
            actual_files, actual_directories, signatures = _scan_generation_tree(files_fd)
            expected_files = {entry["path"]: entry["size"] for entry in manifest["files"]}
            require(actual_files == expected_files
                    and actual_directories == manifest["directories"],
                    "generation tree does not match manifest")
            with tempfile.TemporaryDirectory(prefix="orbissafe-import-") as temporary:
                staging = Path(temporary)
                _copy_generation_files(files_fd, manifest, signatures, staging)
                files_after, dirs_after, signatures_after = _scan_generation_tree(files_fd)
                require(files_after == actual_files and dirs_after == actual_directories
                        and signatures_after == signatures
                        and signature(os.fstat(files_fd)) == signature(files_root_before),
                        "generation changed during import")
                require(set(os.listdir(generation_fd)) == root_names
                        and signature(os.fstat(generation_fd)) == signature(root_before),
                        "generation changed during import")
                marker_after, marker_sig_after = _read_pinned_file(generation_fd, "COMPLETE", 0)
                raw_after, manifest_sig_after = _read_pinned_file(
                    generation_fd, "manifest.json", MAX_MANIFEST)
                require(marker_after == marker and marker_sig_after == marker_signature
                        and raw_after == raw_manifest
                        and manifest_sig_after == manifest_signature,
                        "generation metadata changed during import")
                require(stat.S_ISDIR(os.fstat(files_fd).st_mode),
                        "invalid generation file root")
                output = Path(archive)
                require(output.parent.is_dir() and not output.is_symlink()
                        and generation.resolve() not in output.parent.resolve().parents
                        and output.parent.resolve() != generation.resolve(),
                        "archive must be outside generation")
                result = create_backup(staging, output, manifest["console"],
                                       manifest["user"], manifest["title"],
                                       expected_manifest=manifest)
            return {"operation": "import-generation", "generation": generation.name,
                    **result}
        finally:
            os.close(files_fd)
    finally:
        os.close(generation_fd)


def snapshot_manifest(source, console, user, title):
    for value in (console, user, title):
        identifier(value)
    entries, directories = walk_saves(source)
    require(entries or directories, "empty save root")
    records = []
    for name, sig in sorted(entries.items()):
        records.append(dict(path=name, size=sig[2],
                            sha256=read_regular(source, name, sig, None)))
    require(walk_saves(source) == (entries, directories),
            "save tree changed during scan")
    return dict(format=FORMAT, console=console, user=user, title=title,
                directories=directories, files=records)


def snapshot_id(manifest):
    canonical = json.dumps(manifest, separators=(",", ":"), sort_keys=True)
    require(len(canonical) <= MAX_MANIFEST, "manifest exceeds supported limits")
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def same_snapshot(left, right):
    return (tuple(left[k] for k in ("console", "user", "title")) ==
            tuple(right[k] for k in ("console", "user", "title"))
            and left["files"] == right["files"]
            and set(left.get("directories", [])) == set(right.get("directories", [])))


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


@contextmanager
def open_archive(archive):
    # ZipFile loads the entire central directory before exposing infolist().
    # Bound it on the same descriptor first using the stdlib's ZIP64-aware
    # footer parser. This host prototype targets CPython 3.9+.
    fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        st = os.fstat(source.fileno())
        require(stat.S_ISREG(st.st_mode), "archive must be a regular file")
        end = zipfile._EndRecData(source)
        require(end and 1 <= end[zipfile._ECD_ENTRIES_TOTAL] <= MAX_FILES + 1
                and 0 < end[zipfile._ECD_SIZE] <= MAX_CENTRAL_DIR,
                "invalid or excessive archive central directory")
        yield source
        require(signature(os.fstat(source.fileno())) == signature(st),
                "archive changed during verification")


def verify_archive(archive):
    with open_archive(archive) as source:
        return verify_zip(source)


def verify_zip(archive):
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        require(1 <= len(infos) <= MAX_FILES + 1, "invalid archive entry count")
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
                and manifest.get("format") in (LEGACY_FORMAT, FORMAT),
                "unsupported manifest")
        legacy = manifest["format"] == LEGACY_FORMAT
        fields = {"format", "console", "user", "title", "files"}
        if not legacy:
            fields.add("directories")
        require(set(manifest) == fields, "unsupported manifest")
        for field in ("console", "user", "title"):
            identifier(manifest[field])
        files = manifest["files"]
        require(isinstance(files, list) and len(files) == len(infos) - 1,
                "manifest/archive count mismatch")
        directories = manifest.get("directories", [])
        require(isinstance(directories, list)
                and all(isinstance(name, str) for name in directories)
                and len(files) + len(directories) <= MAX_FILES,
                "invalid directory list")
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
        validate_paths(names, directories)
        require(names or directories, "empty backup manifest")
        for entry in files:
            with z.open(members["files/" + entry["path"]]) as source:
                require(stream(source, entry["size"]) == entry["sha256"],
                        "member hash mismatch")
    return manifest


def summary(manifest):
    return {**{k: manifest[k] for k in ("format", "console", "user", "title")},
            "file_count": len(manifest["files"]),
            "directory_count": len(manifest.get("directories", [])),
            "bytes": sum(x["size"] for x in manifest["files"])}


def check_binding(manifest, bindings):
    expected = tuple(identifier(value) for value in bindings)
    require(tuple(manifest[k] for k in ("console", "user", "title")) == expected,
            "backup console/user/title does not match target")


def restore_plan(archive, bindings, target):
    manifest = verify_archive(archive)
    check_binding(manifest, bindings)
    require(not target.is_symlink(), "restore target cannot be a symlink")
    path = target.resolve(strict=False)
    require(not target.exists(), "restore target must not exist")
    require(path.parent.is_dir(), "restore target parent must exist")
    # Staging only. No path is opened for writing, and there is no apply mode.
    return {"operation": "restore-plan", "writes": False,
            "staging_only": True, **summary(manifest)}


def sync_tree(root):
    for directory, _, _ in os.walk(root, topdown=False):
        sync_directory(directory)


def stage_restore(archive, bindings, parent):
    # A user-created, empty, owner-only directory is required. Never use a
    # save root; the tool always creates a private randomly named child.
    st = parent.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid()
            and not (st.st_mode & 0o077), "staging parent must be private")
    parent = parent.resolve(strict=True)
    require(not any(parent.iterdir()), "staging parent must be empty")
    stage = None
    try:
        # Keep the same opened archive descriptor through verification and
        # staging. Rehash every extraction instead of trusting a prior pass.
        with open_archive(archive) as source:
            manifest = verify_zip(source)
            check_binding(manifest, bindings)
            stage = Path(tempfile.mkdtemp(dir=parent, prefix="stage-"))
            data = stage / "files"
            data.mkdir(mode=0o700)
            for name in sorted(manifest.get("directories", []),
                               key=lambda item: (item.count("/"), item)):
                data.joinpath(*file_path(name)).mkdir(mode=0o700)
            with zipfile.ZipFile(source) as z:
                for record in manifest["files"]:
                    name = record["path"]
                    destination = data.joinpath(*file_path(name))
                    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, "wb") as target, z.open("files/" + name) as member:
                        require(stream(member, record["size"], target) == record["sha256"],
                                "staged file hash mismatch")
                        target.flush()
                        os.fsync(target.fileno())
            sync_tree(data)
        # No stage is valid until the marker exists. It is not a restore ticket.
        pending = stage / ".pending-manifest"
        marker = stage / "stage-manifest.json"
        fd = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as out:
            json.dump(manifest, out, sort_keys=True, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
        os.replace(pending, marker)
        sync_directory(stage)
        sync_directory(parent)
        return {"operation": "stage-restore", "staging_only": True,
                "live_save_writes": False, "directory": stage.name, **summary(manifest)}
    except BaseException:
        if stage is not None:
            shutil.rmtree(stage, ignore_errors=True)
        raise


def bounded_json(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        st = os.fstat(source.fileno())
        require(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= limit,
                "invalid JSON input")
        raw = source.read(limit + 1)
        require(len(raw) == st.st_size
                and signature(os.fstat(source.fileno())) == signature(st),
                "JSON input changed")
    return json.loads(raw, object_pairs_hook=unique_pairs)


def collection_profile(profile):
    data = bounded_json(profile, MAX_PROFILE)
    require(isinstance(data, dict) and set(data) == {"format", "console", "sources"}
            and data["format"] == COLLECTION_FORMAT, "invalid collection profile")
    console = identifier(data["console"])
    sources = data["sources"]
    require(isinstance(sources, list) and 0 < len(sources) <= MAX_COLLECTION,
            "invalid title count")
    entries = {}
    folders = []
    for source in sources:
        require(isinstance(source, dict) and set(source) == {"user", "title", "folder"}
                and isinstance(source["folder"], str), "invalid collection entry")
        binding = (identifier(source["user"]), identifier(source["title"]))
        folder = source["folder"]
        file_path(folder)
        require(binding not in entries, "duplicate user/title")
        entries[binding] = folder
        folders.append(folder)
    validate_paths(folders)
    return console, entries


def collection_directory(root, relative):
    # Check every component rather than only the final source directory.
    path = root
    for part in file_path(relative):
        path = path / part
        require(stat.S_ISDIR(path.lstat().st_mode), "non-directory or linked source")
    path = path.resolve(strict=True)
    require(root in path.parents, "collection path resolved outside source")
    return path


def scan_collection(source, destination, profile, skip=()):
    require(stat.S_ISDIR(source.lstat().st_mode)
            and stat.S_ISDIR(destination.lstat().st_mode),
            "collection roots must be existing non-symlink directories")
    source = source.resolve(strict=True)
    destination = destination.resolve(strict=True)
    require(source != destination and source not in destination.parents
            and destination not in source.parents, "collection roots overlap")
    console, entries = collection_profile(profile)
    excluded = set()
    for item in skip:
        require(isinstance(item, str) and item.count(":") == 1, "invalid skipped title")
        user, title = item.split(":")
        binding = (identifier(user), identifier(title))
        require(binding in entries, "unknown skipped title")
        excluded.add(binding)
    profile = profile.resolve(strict=True)
    for folder in entries.values():
        selected = source.joinpath(*file_path(folder))
        require(profile != selected and selected not in profile.parents,
                "collection profile overlaps a title source")

    records = []
    for (user, title), folder in sorted(entries.items()):
        record = {"user": user, "title": title}
        if (user, title) in excluded:
            record["outcome"] = "skipped"
        else:
            try:
                local_source = collection_directory(source, folder)
                result = scan_once(local_source, destination, console, user, title)
                record["outcome"] = result["outcome"]
                if "generation" in result:
                    record.update(generation=result["generation"],
                                  file_count=result["file_count"],
                                  directory_count=result["directory_count"],
                                  bytes=result["bytes"])
            except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile,
                    zlib.error, NotImplementedError, RecursionError):
                record["outcome"] = "failed"
                record["error"] = "TITLE_BACKUP_INVALID_OR_UNAVAILABLE"
        records.append(record)
    counts = {name: 0 for name in ("created", "unchanged", "busy", "skipped", "failed")}
    for record in records:
        counts[record["outcome"]] += 1
    return {"operation": "scan-collection", "console": console,
            "counts": counts, "titles": records}


def backup_inventory(destination, bindings, after=None, limit=8):
    expected = tuple(identifier(value) for value in bindings)
    require(after is None or DIGEST.fullmatch(after), "invalid inventory cursor")
    require(type(limit) is int and 1 <= limit <= MAX_INVENTORY_PAGE,
            "invalid inventory limit")
    require(stat.S_ISDIR(destination.lstat().st_mode),
            "backup directory must not be a symlink")
    destination = destination.resolve(strict=True)

    def candidates():
        with os.scandir(destination) as entries:
            for i, entry in enumerate(entries):
                require(i < MAX_INVENTORY_ENTRIES, "backup directory exceeds inventory limit")
                name = entry.name
                if len(name) == 68 and name.endswith(".zip"):
                    generation = name[:-4]
                    if DIGEST.fullmatch(generation) and (after is None or generation > after):
                        yield generation

    # Page selection needs only O(limit) memory, regardless of archive count.
    selected = heapq.nsmallest(limit + 1, candidates())
    records = []
    other = 0
    invalid = 0
    for generation in selected[:limit]:
        try:
            manifest = verify_archive(destination / (generation + ".zip"))
            require(snapshot_id(manifest) == generation, "generation name mismatch")
        except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile,
                zlib.error, NotImplementedError, RecursionError):
            records.append({"generation": generation, "outcome": "invalid"})
            invalid += 1
            continue
        if tuple(manifest[k] for k in ("console", "user", "title")) != expected:
            other += 1
            continue
        records.append({"generation": generation, "outcome": "verified",
                        "file_count": len(manifest["files"]),
                        "directory_count": len(manifest.get("directories", [])),
                        "bytes": sum(entry["size"] for entry in manifest["files"])})
    return {"operation": "inventory", "console": expected[0], "user": expected[1],
            "title": expected[2], "checked": min(len(selected), limit),
            "other_titles": other, "invalid": invalid, "generations": records,
            "next_after": selected[limit - 1] if len(selected) > limit else None,
            "writes": False}


def registry_fixture(path, bindings):
    result = bounded_json(path, MAX_REGISTRY_FIXTURE)
    require(isinstance(result, dict) and set(result) ==
            {"format", "console", "user", "title", "registered"}
            and result["format"] == REGISTRY_FORMAT
            and type(result["registered"]) is bool, "unsupported registry fixture")
    check_binding(result, bindings)
    return result["registered"]


def diagnose(source, metadata, bindings, archive=None):
    registered = registry_fixture(metadata, bindings)
    try:
        source.lstat()
    except FileNotFoundError:
        files = None
    else:
        entries, directories = walk_saves(source)
        files = snapshot_manifest(source, *bindings) if entries or directories else None
    present = files is not None
    relationship = {
        (False, False): "neither",
        (False, True): "files_without_registration",
        (True, False): "registration_without_files",
        (True, True): "both_present",
    }[registered, present]
    backup = "not_supplied"
    if archive is not None:
        saved = verify_archive(archive)
        check_binding(saved, bindings)
        backup = ("verified" if not present else
                  "verified_matches_files" if same_snapshot(saved, files)
                  else "verified_differs_from_files")
    return {"operation": "diagnose", "synthetic_registry": True, "writes": False,
            "registered": registered, "files_present": present,
            "relationship": relationship, "backup": backup}


def main():
    parser = argparse.ArgumentParser(prog="orbissafe")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("source", type=Path)
    backup.add_argument("archive", type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("archive", type=Path)
    native_import = commands.add_parser("import-generation",
                                       help="import a verified native backup generation")
    native_import.add_argument("generation", type=Path)
    native_import.add_argument("archive", type=Path)
    plan = commands.add_parser("restore-plan")
    plan.add_argument("archive", type=Path)
    plan.add_argument("target", type=Path)
    scan = commands.add_parser("scan-once")
    watch = commands.add_parser("watch")
    for command in (scan, watch):
        command.add_argument("source", type=Path)
        command.add_argument("destination", type=Path)
    watch.add_argument("--interval", type=int, default=60, metavar="SECONDS")
    collection = commands.add_parser("scan-collection", help="back up a collection once")
    collection_watch = commands.add_parser("watch-collection",
                                            help="back up a collection repeatedly")
    for command in (collection, collection_watch):
        command.add_argument("source", type=Path)
        command.add_argument("destination", type=Path)
        command.add_argument("profile", type=Path)
        command.add_argument("--skip", action="append", default=[], metavar="USER:TITLE")
    collection_watch.add_argument("--interval", type=int, default=60, metavar="SECONDS")
    stage = commands.add_parser("stage-restore")
    stage.add_argument("archive", type=Path)
    stage.add_argument("target", type=Path, help="empty private staging parent")
    diagnostic = commands.add_parser("diagnose")
    diagnostic.add_argument("source", type=Path)
    diagnostic.add_argument("metadata", type=Path, help="synthetic registry fixture JSON")
    diagnostic.add_argument("--archive", type=Path)
    inventory = commands.add_parser("inventory", help="find and verify saved generations")
    inventory.add_argument("destination", type=Path)
    inventory.add_argument("--after")
    inventory.add_argument("--limit", type=int, default=8)
    for command in (backup, plan, scan, watch, stage, diagnostic, inventory, native_import):
        for name in ("console", "user", "title"):
            command.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if args.command in ("watch", "watch-collection"):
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
        elif args.command == "import-generation":
            result = import_generation(args.generation, args.archive,
                                      (args.console, args.user, args.title))
        elif args.command in ("scan-once", "watch"):
            result = scan_once(args.source, args.destination, args.console, args.user,
                               args.title)
        elif args.command in ("scan-collection", "watch-collection"):
            result = scan_collection(args.source, args.destination, args.profile, args.skip)
            counts = result["counts"]
            code = 2 if counts["failed"] else 75 if counts["busy"] else 0
            print(json.dumps({"ok": not code, **result}, sort_keys=True), flush=True)
            return code
        elif args.command == "inventory":
            result = backup_inventory(args.destination, (args.console, args.user, args.title),
                                      args.after, args.limit)
            print(json.dumps({"ok": not result["invalid"], **result}, sort_keys=True),
                  flush=True)
            return 2 if result["invalid"] else 0
        elif args.command == "diagnose":
            result = diagnose(args.source, args.metadata, (args.console, args.user, args.title),
                              args.archive)
        elif args.command == "stage-restore":
            result = stage_restore(args.archive, (args.console, args.user, args.title), args.target)
        else:
            result = restore_plan(args.archive, (args.console, args.user, args.title),
                                  args.target)
        print(json.dumps({"ok": True, **result}, sort_keys=True), flush=True)
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile,
            zlib.error, NotImplementedError, RecursionError):
        # Do not echo raw archive member names, local paths, or OS errors.
        print(json.dumps({"ok": False, "error": "BACKUP_INVALID_OR_UNAVAILABLE"}), flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
