#!/usr/bin/env python3
"""Exercise native acquisition against disposable host directories."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

NATIVE_CLI = os.environ.get("ORBISSAFE_NATIVE_CLI")


@unittest.skipUnless(NATIVE_CLI, "build native CLI and set ORBISSAFE_NATIVE_CLI")
class NativeAcquireTest(unittest.TestCase):
    def run_cli(self, source, destination, *ids):
        return subprocess.run(
            [NATIVE_CLI, str(source), str(destination), *ids],
            capture_output=True, text=True, check=False,
        )

    def test_backup_verify_repeat_and_distinct_generation(self):
        with tempfile.TemporaryDirectory(prefix="orbis-native-") as temp:
            base = Path(temp)
            source = base / "exported-save"
            destination = base / "backup"
            (source / "nested" / "empty").mkdir(parents=True)
            destination.mkdir(mode=0o700)
            destination.chmod(0o700)
            payload = bytes(range(256)) * 8193
            (source / "nested" / "save.dat").write_bytes(payload)
            (source / "zero").write_bytes(b"")

            first = self.run_cli(source, destination, "console1", "user1", "CUSA00001")
            self.assertEqual(first.returncode, 0, first.stderr)
            generation = first.stdout.split("generation=", 1)[1].split()[0]
            self.assertEqual(len(generation), 64)
            backup = destination / generation
            self.assertEqual((backup / "COMPLETE").read_bytes(), b"")
            manifest_bytes = (backup / "manifest.json").read_bytes()
            manifest = json.loads(manifest_bytes)
            self.assertEqual(manifest["format"], "orbissafe-backup/2")
            self.assertEqual((manifest["console"], manifest["user"], manifest["title"]),
                             ("console1", "user1", "CUSA00001"))
            self.assertEqual(manifest["directories"], ["nested", "nested/empty"])
            files = {item["path"]: item for item in manifest["files"]}
            self.assertEqual(set(files), {"nested/save.dat", "zero"})
            for path, record in files.items():
                copied = (backup / "files" / path).read_bytes()
                original = (source / path).read_bytes()
                self.assertEqual(copied, original)
                self.assertEqual(record["size"], len(original))
                self.assertEqual(record["sha256"], hashlib.sha256(original).hexdigest())
            canonical = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("ascii")
            self.assertEqual(hashlib.sha256(canonical).hexdigest(), generation)

            repeated = self.run_cli(source, destination, "console1", "user1", "CUSA00001")
            self.assertEqual(repeated.returncode, 0, repeated.stderr)
            self.assertIn("(existing)", repeated.stdout)
            self.assertEqual(sorted(p.name for p in destination.iterdir()), [generation])

            (source / "nested" / "save.dat").write_bytes(payload + b"changed")
            (source / "another-empty").mkdir()
            second = self.run_cli(source, destination, "console1", "user1", "CUSA00001")
            self.assertEqual(second.returncode, 0, second.stderr)
            second_id = second.stdout.split("generation=", 1)[1].split()[0]
            self.assertNotEqual(second_id, generation)
            self.assertEqual(set(p.name for p in destination.iterdir()), {generation, second_id})
            self.assertTrue((destination / generation / "COMPLETE").is_file())

    def test_refuses_overlapping_roots_and_symlinks(self):
        with tempfile.TemporaryDirectory(prefix="orbis-native-unsafe-") as temp:
            base = Path(temp)
            source = base / "save"
            destination = source / "backups"
            source.mkdir()
            destination.mkdir()
            destination.chmod(0o700)
            (source / "save.dat").write_bytes(b"data")
            result = self.run_cli(source, destination, "console1", "user1", "CUSA00001")
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(any(destination.iterdir()))

            external = base / "external"
            external.mkdir()
            (external / "save.dat").write_bytes(b"data")
            link = base / "save-link"
            link.symlink_to(external, target_is_directory=True)
            result = self.run_cli(link, destination, "console1", "user1", "CUSA00001")
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(any(destination.iterdir()))


if __name__ == "__main__":
    if not NATIVE_CLI:
        raise SystemExit("set ORBISSAFE_NATIVE_CLI to the native host test binary")
    unittest.main(argv=[sys.argv[0]], verbosity=2)
