import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

import orbissafe as safe


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.from_dir = self.root / "source"
        self.from_dir.mkdir()
        (self.from_dir / "nested").mkdir()
        (self.from_dir / "nested/save.dat").write_bytes(b"fixture" * 32768)
        (self.from_dir / "empty.dat").touch()
        self.archive = self.root / "backup.zip"
        self.binding = ("test-console", "test-user", "test-title")

    def create(self):
        return safe.create_backup(self.from_dir, self.archive, *self.binding)

    def cli(self, *args):
        return subprocess.run([sys.executable, safe.__file__, *map(str, args)],
                              capture_output=True, text=True, check=False)

    def make_zip(self, names, digest_for=b"save", repeated=False):
        manifest = dict(format=safe.FORMAT, console=self.binding[0],
                        user=self.binding[1], title=self.binding[2], directories=[], files=[
            dict(path=name, size=4, sha256=hashlib.sha256(digest_for).hexdigest())
            for name in names])
        with zipfile.ZipFile(self.archive, "w") as z, warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            for name in names:
                z.writestr("files/" + name, b"save")
            z.writestr(safe.MANIFEST, json.dumps(manifest))
            if repeated:
                z.writestr(safe.MANIFEST, json.dumps(manifest))

    def test_scan_once_deduplicates_and_preserves_old_generation(self):
        dest = self.root / "backups"
        dest.mkdir()
        opts = ["--console", self.binding[0], "--user", self.binding[1],
                "--title", self.binding[2]]
        first = self.cli("scan-once", self.from_dir, dest, *opts)
        self.assertEqual(0, first.returncode, first.stderr)
        first = json.loads(first.stdout)
        self.assertEqual("created", first["outcome"])
        with patch.object(safe, "create_backup", side_effect=AssertionError):
            again = safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual("unchanged", again["outcome"])
        self.assertEqual(first["generation"], again["generation"])
        (self.from_dir / "nested/save.dat").write_bytes(b"fixture" * 32767 + b"changed")
        changed = safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual("created", changed["outcome"])
        self.assertNotEqual(first["generation"], changed["generation"])
        self.assertEqual(2, len(list(dest.glob("*.zip"))))
        for archive in dest.glob("*.zip"):
            self.assertEqual(archive.stem, safe.snapshot_id(safe.verify_archive(archive)))

    def test_scan_once_creates_generation_for_directory_only_change(self):
        dest = self.root / "backups"
        dest.mkdir()
        first = safe.scan_once(self.from_dir, dest, *self.binding)
        added = self.from_dir / "empty/nested"
        added.mkdir(parents=True)
        second = safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual("created", second["outcome"])
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertEqual(first["directory_count"] + 2, second["directory_count"])
        self.assertEqual(2, len(list(dest.glob("*.zip"))))
        shutil.rmtree(self.from_dir / "empty")
        restored = safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual(("unchanged", first["generation"]),
                         (restored["outcome"], restored["generation"]))

    def test_reads_legacy_v1_archive_without_directory_records(self):
        self.create()
        legacy = self.root / "legacy.zip"
        with zipfile.ZipFile(self.archive) as source, \
                zipfile.ZipFile(legacy, "w") as target:
            for info in source.infolist():
                data = source.read(info.filename)
                if info.filename == safe.MANIFEST:
                    manifest = json.loads(data)
                    manifest["format"] = safe.LEGACY_FORMAT
                    manifest.pop("directories")
                    data = json.dumps(manifest, separators=(",", ":"), sort_keys=True)
                target.writestr(info, data)
        manifest = safe.verify_archive(legacy)
        self.assertEqual(safe.LEGACY_FORMAT, manifest["format"])
        self.assertEqual([], manifest.get("directories", []))
        self.assertEqual(2, len(manifest["files"]))

    def test_scan_once_busy_and_corrupt_existing_generation(self):
        dest = self.root / "backups"
        dest.mkdir()
        with (dest / ".orbissafe.lock").open("xb") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual("busy", safe.scan_once(self.from_dir, dest, *self.binding)
                             ["outcome"])
        self.assertEqual([], list(dest.glob("*.zip")))
        first = safe.scan_once(self.from_dir, dest, *self.binding)
        archive = dest / (first["generation"] + ".zip")
        archive.write_bytes(b"not an archive")
        with self.assertRaises((safe.InvalidBackup, zipfile.BadZipFile)):
            safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual(b"not an archive", archive.read_bytes())

    def test_scan_once_failed_generation_preserves_previous(self):
        dest = self.root / "backups"
        dest.mkdir()
        first = safe.scan_once(self.from_dir, dest, *self.binding)
        (self.from_dir / "empty.dat").write_bytes(b"changed")
        with patch.object(safe, "create_backup", side_effect=OSError):
            with self.assertRaises(OSError):
                safe.scan_once(self.from_dir, dest, *self.binding)
        self.assertEqual([first["generation"] + ".zip"],
                         [path.name for path in dest.glob("*.zip")])
        self.assertFalse(list(dest.glob(".orbissafe-stage-*")))

    def test_watch_interval_is_bounded(self):
        for interval in (9, 3601):
            response = self.cli("watch", self.from_dir, self.root,
                                "--interval", interval,
                                "--console", "test-console", "--user", "test-user",
                                "--title", "test-title")
            self.assertEqual(2, response.returncode)
            self.assertIn("10 to 3600", response.stderr)

    def fixture_registry(self, registered, binding=None):
        metadata = self.root / "registry-fixture.json"
        console, user, title = binding or self.binding
        metadata.write_text(json.dumps(dict(format=safe.REGISTRY_FORMAT,
                                            console=console, user=user, title=title,
                                            registered=registered)))
        return metadata

    def test_diagnose_all_registry_file_combinations_without_write(self):
        for registered, source, expected in (
                (False, self.from_dir, "files_without_registration"),
                (True, self.from_dir, "both_present"),
                (True, self.root / "missing", "registration_without_files"),
                (False, self.root / "missing", "neither")):
            with self.subTest(expected=expected):
                metadata = self.fixture_registry(registered)
                before = metadata.read_bytes()
                args = ["--console", self.binding[0], "--user", self.binding[1],
                        "--title", self.binding[2]]
                response = self.cli("diagnose", source, metadata, *args)
                self.assertEqual(0, response.returncode, response.stderr)
                result = json.loads(response.stdout)
                self.assertEqual(expected, result["relationship"])
                self.assertEqual("not_supplied", result["backup"])
                self.assertFalse(result["writes"])
                self.assertTrue(result["synthetic_registry"])
                self.assertEqual(before, metadata.read_bytes())

    def test_diagnose_verifies_archive_and_reports_stale_copy(self):
        self.create()
        metadata = self.fixture_registry(False)
        def run(source):
            return safe.diagnose(source, metadata, self.binding, self.archive)
        self.assertEqual("verified_matches_files", run(self.from_dir)["backup"])
        (self.from_dir / "empty.dat").write_bytes(b"new")
        self.assertEqual("verified_differs_from_files", run(self.from_dir)["backup"])
        self.assertEqual("verified", run(self.root / "missing")["backup"])
        self.fixture_registry(False, ("unrelated", *self.binding[1:]))
        with self.assertRaises(safe.InvalidBackup):
            run(self.from_dir)

    def test_diagnose_rejects_malformed_and_duplicate_fixture(self):
        metadata = self.fixture_registry(True)
        raw = metadata.read_bytes()
        metadata.write_bytes(b'{"registered":false,' + raw[1:])
        before = metadata.read_bytes()
        with self.assertRaises(safe.InvalidBackup):
            safe.diagnose(self.from_dir, metadata, self.binding)
        self.assertEqual(before, metadata.read_bytes())

    def test_stage_restore_roundtrip_only_private_disposable_directory(self):
        (self.from_dir / "empty/nested").mkdir(parents=True)
        self.create()
        source_before = (self.from_dir / "nested/save.dat").read_bytes()
        target = self.root / "recovery"
        target.mkdir(mode=0o700)
        response = self.cli("stage-restore", self.archive, target,
                            "--console", self.binding[0], "--user", self.binding[1],
                            "--title", self.binding[2])
        self.assertEqual(0, response.returncode, response.stderr)
        result = json.loads(response.stdout)
        self.assertFalse(result["live_save_writes"])
        stage = target / result["directory"]
        self.assertEqual(source_before, (stage / "files/nested/save.dat").read_bytes())
        self.assertEqual(b"", (stage / "files/empty.dat").read_bytes())
        self.assertTrue((stage / "files/empty/nested").is_dir())
        self.assertEqual(source_before, (self.from_dir / "nested/save.dat").read_bytes())
        self.assertEqual(safe.verify_archive(self.archive),
                         json.loads((stage / "stage-manifest.json").read_bytes()))
        self.assertEqual(0o700, stage.stat().st_mode & 0o777)
        self.assertEqual(0o600, (stage / "files/empty.dat").stat().st_mode & 0o777)
        self.assertFalse((stage / ".pending-manifest").exists())

    def test_directory_only_source_is_backed_up_and_staged(self):
        source = self.root / "directories-only"
        (source / "empty/nested").mkdir(parents=True)
        archive = self.root / "directories-only.zip"
        result = safe.create_backup(source, archive, *self.binding)
        self.assertEqual((0, 2), (result["file_count"], result["directory_count"]))
        self.assertEqual(["empty", "empty/nested"],
                         safe.verify_archive(archive)["directories"])
        parent = self.root / "stage-parent"
        parent.mkdir(mode=0o700)
        staged = safe.stage_restore(archive, self.binding, parent)
        root = parent / staged["directory"] / "files"
        self.assertTrue((root / "empty/nested").is_dir())

    def test_stage_refuses_nonempty_public_symlink_wrong_identity_or_corrupt(self):
        self.create()
        target = self.root / "recovery"
        target.mkdir(mode=0o700)
        link = self.root / "alternative"
        link.symlink_to(target)
        with self.assertRaises(safe.InvalidBackup):
            safe.stage_restore(self.archive, self.binding, link)
        with self.assertRaises(safe.InvalidBackup):
            safe.stage_restore(self.archive, ("unrelated", *self.binding[1:]), target)
        target.chmod(0o755)
        with self.assertRaises(safe.InvalidBackup):
            safe.stage_restore(self.archive, self.binding, target)
        target.chmod(0o700)
        sentinel = target / "keep"
        sentinel.write_bytes(b"keep unchanged")
        with self.assertRaises(safe.InvalidBackup):
            safe.stage_restore(self.archive, self.binding, target)
        self.assertEqual(b"keep unchanged", sentinel.read_bytes())
        sentinel.unlink()
        self.make_zip(["../unsafe"])
        with self.assertRaises(safe.InvalidBackup):
            safe.stage_restore(self.archive, self.binding, target)
        self.assertEqual([], list(target.iterdir()))

    def test_failed_stage_removes_temporary_tree_and_preserves_backup(self):
        self.create()
        target = self.root / "recovery"
        target.mkdir(mode=0o700)
        saved = self.archive.read_bytes()
        real_stream = safe.stream

        def fail_on_stage(source, length, output=None):
            if output is not None:
                output.write(b"short write")
                raise OSError("synthetic staged I/O error")
            return real_stream(source, length, output)

        with patch.object(safe, "stream", fail_on_stage):
            with self.assertRaises(OSError):
                safe.stage_restore(self.archive, self.binding, target)
        self.assertEqual([], list(target.iterdir()))
        self.assertEqual(saved, self.archive.read_bytes())

    def test_roundtrip_multichunk_and_plan_no_writes(self):
        opts = ["--console", self.binding[0], "--user", self.binding[1],
                "--title", self.binding[2]]
        backup = self.cli("backup", self.from_dir, self.archive, *opts)
        self.assertEqual(0, backup.returncode, backup.stderr)
        verified = self.cli("verify", self.archive)
        self.assertEqual(0, verified.returncode, verified.stderr)
        summary = json.loads(verified.stdout)
        self.assertEqual((2, 229376), (summary["file_count"], summary["bytes"]))
        target = self.root / "restore-stage"
        plan = self.cli("restore-plan", self.archive, target, *opts)
        self.assertEqual(0, plan.returncode, plan.stderr)
        self.assertFalse(json.loads(plan.stdout)["writes"])
        self.assertFalse(target.exists())
        self.assertEqual({"backup.zip", "source"}, {p.name for p in self.root.iterdir()})

    def test_refuses_wrong_binding_or_existing_target(self):
        self.create()
        with self.assertRaises(safe.InvalidBackup):
            safe.restore_plan(self.archive, ("different", *self.binding[1:]),
                              self.root / "stage")
        with self.assertRaises(safe.InvalidBackup):
            safe.restore_plan(self.archive, self.binding, self.from_dir)
        link = self.root / "dangling"
        link.symlink_to(self.root / "missing")
        with self.assertRaises(safe.InvalidBackup):
            safe.restore_plan(self.archive, self.binding, link)

    def test_refuses_second_archive_without_changing_first(self):
        self.create()
        before = self.archive.read_bytes()
        with self.assertRaises(safe.InvalidBackup):
            self.create()
        self.assertEqual(before, self.archive.read_bytes())

    def test_detects_mutation_and_does_not_publish(self):
        original = safe.read_regular

        def mutate(root, name, expected, output):
            digest = original(root, name, expected, output)
            if name == "nested/save.dat":
                with (root / name).open("ab") as out:
                    out.write(b"changed")
            return digest

        with patch.object(safe, "read_regular", mutate):
            with self.assertRaisesRegex(safe.InvalidBackup, "changed"):
                self.create()
        self.assertFalse(self.archive.exists())
        self.assertFalse(list(self.root.glob(".orbissafe-*.tmp")))

    def test_refuses_symlink_inputs(self):
        outside = self.root / "private.txt"
        outside.write_bytes(b"opaque")
        (self.from_dir / "link").symlink_to(outside)
        with self.assertRaises(safe.InvalidBackup):
            self.create()
        self.assertFalse(self.archive.exists())

    def test_refuses_path_escapes_and_invalid_paths(self):
        for name in ("../escape", "/absolute", "a\\escape", "a//b", "CON.txt",
                     "file.", "a\x01b"):
            with self.subTest(name=name):
                self.make_zip([name])
                with self.assertRaises(safe.InvalidBackup):
                    safe.verify_archive(self.archive)

    def test_refuses_ambiguous_names(self):
        for names in (["SAVE", "save"], ["A/first", "a/second"],
                      ["dir/file", "dir"], ["dir", "dir/file"]):
            with self.subTest(names=names):
                self.make_zip(names)
                with self.assertRaises(safe.InvalidBackup):
                    safe.verify_archive(self.archive)

    def test_rejects_archive_member_symlink(self):
        data = zipfile.ZipInfo("files/link")
        data.create_system = 3
        data.external_attr = 0o120777 << 16
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr(data, "/tmp")
            z.writestr(safe.MANIFEST, "{}")
        with self.assertRaises(safe.InvalidBackup):
            safe.verify_archive(self.archive)

    def test_duplicate_manifest_is_rejected(self):
        self.make_zip(["save"], repeated=True)
        with self.assertRaises(safe.InvalidBackup):
            safe.verify_archive(self.archive)

    def test_refuses_manifest_hash_mismatch(self):
        self.make_zip(["save"], digest_for=b"fake")
        with self.assertRaisesRegex(safe.InvalidBackup, "hash mismatch"):
            safe.verify_archive(self.archive)

    def test_refuses_excessive_central_directory_before_read(self):
        self.create()
        raw = bytearray(self.archive.read_bytes())
        footer = raw.rfind(b"PK\x05\x06")
        struct.pack_into("<I", raw, footer + 12, safe.MAX_CENTRAL_DIR + 1)
        self.archive.write_bytes(raw)
        with self.assertRaisesRegex(safe.InvalidBackup, "central directory"):
            safe.verify_archive(self.archive)

    def test_corrupt_archive_fails_without_exposing_path(self):
        self.create()
        self.archive.write_bytes(self.archive.read_bytes()[:-25])
        response = self.cli("verify", self.archive)
        self.assertEqual(2, response.returncode)
        self.assertEqual("", response.stderr)
        self.assertEqual({"ok": False, "error": "BACKUP_INVALID_OR_UNAVAILABLE"},
                         json.loads(response.stdout))

    def test_invalid_deflate_stream_fails_without_traceback(self):
        payload = b"save"
        manifest = dict(format=safe.FORMAT, console=self.binding[0],
                        user=self.binding[1], title=self.binding[2], files=[
            dict(path="save.dat", size=len(payload),
                 sha256=hashlib.sha256(payload).hexdigest())])
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("files/save.dat", payload)
            z.writestr(safe.MANIFEST, json.dumps(manifest))
        raw = bytearray(self.archive.read_bytes())
        header = raw.find(b"PK\x03\x04")
        name_size, extra_size = struct.unpack_from("<HH", raw, header + 26)
        raw[header + 30 + name_size + extra_size] = 0xff
        self.archive.write_bytes(raw)

        response = self.cli("verify", self.archive)
        self.assertEqual(2, response.returncode)
        self.assertEqual("", response.stderr)
        self.assertEqual({"ok": False, "error": "BACKUP_INVALID_OR_UNAVAILABLE"},
                         json.loads(response.stdout))


if __name__ == "__main__":
    unittest.main()
