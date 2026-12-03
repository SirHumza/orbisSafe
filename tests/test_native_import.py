import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import orbissafe as safe


ROOT = Path(__file__).resolve().parents[1]
BINDING = ("test-console", "test-user", "test-title")


class NativeImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = tempfile.TemporaryDirectory(prefix="orbissafe-native-build-")
        cls.addClassCleanup(cls.build.cleanup)
        cls.native = Path(cls.build.name) / "orbissafe-native-host"
        command = [os.environ.get("CC", "cc"), "-std=c11", "-O2", "-Wall", "-Wextra",
                   "-Wpedantic", "-Werror", "-Inative", "native/acquire.c", "native/store.c",
                   "native/sha256.c", "-o", str(cls.native)]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError("native host build failed:\n" + result.stderr)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.destination = self.root / "generations"
        self.source.mkdir()
        self.destination.mkdir(mode=0o700)
        (self.source / "nested").mkdir()
        (self.source / "empty/nested").mkdir(parents=True)
        (self.source / "nested/save.dat").write_bytes(b"native generation " * 513)
        (self.source / "empty.dat").touch()
        completed = subprocess.run(
            [str(self.native), str(self.source), str(self.destination), *BINDING],
            capture_output=True, text=True, check=True)
        match = re.search(r"generation=([0-9a-f]{64})", completed.stdout)
        self.assertIsNotNone(match, completed.stdout)
        self.generation = self.destination / match.group(1)

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, safe.__file__, *map(str, args)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(expected, result.returncode, result)
        self.assertEqual("", result.stderr, result)
        self.assertNotIn(str(self.root), result.stdout)
        return json.loads(result.stdout)

    def tree_bytes(self):
        return {p.relative_to(self.generation).as_posix():
                p.read_bytes() if p.is_file() else None
                for p in sorted(self.generation.rglob("*"))}

    def test_native_generation_import_verify_and_stage_roundtrip(self):
        before = self.tree_bytes()
        archive = self.root / "archive.zip"
        result = self.cli("import-generation", self.generation, archive,
                          "--console", BINDING[0], "--user", BINDING[1],
                          "--title", BINDING[2])
        self.assertEqual("import-generation", result["operation"])
        self.assertEqual(self.generation.name, result["generation"])
        manifest = safe.verify_archive(archive)
        self.assertEqual(self.generation.name, safe.snapshot_id(manifest))
        self.assertEqual(before, self.tree_bytes())
        stage_parent = self.root / "stage-parent"
        stage_parent.mkdir(mode=0o700)
        staged = self.cli("stage-restore", archive, stage_parent, "--console", BINDING[0],
                          "--user", BINDING[1], "--title", BINDING[2])
        staged_files = stage_parent / staged["directory"] / "files"
        self.assertEqual((self.source / "nested/save.dat").read_bytes(),
                         (staged_files / "nested/save.dat").read_bytes())
        self.assertTrue((staged_files / "empty/nested").is_dir())
        self.assertEqual(before, self.tree_bytes())

    def test_import_never_overwrites_archive_or_generation(self):
        archive = self.root / "archive.zip"
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2])
        saved = archive.read_bytes()
        before = self.tree_bytes()
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        self.assertEqual(saved, archive.read_bytes())
        self.assertEqual(before, self.tree_bytes())

    def test_import_rejects_incomplete_or_mutated_native_generation(self):
        archive = self.root / "archive.zip"
        (self.generation / "COMPLETE").unlink()
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        self.assertFalse(archive.exists())
        (self.generation / "COMPLETE").touch()
        save = self.generation / "files/nested/save.dat"
        save.write_bytes(b"tampered")
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        self.assertFalse(archive.exists())

    def test_import_rejects_extra_tree_entries_symlinks_and_wrong_binding(self):
        archive = self.root / "archive.zip"
        self.cli("import-generation", self.generation, archive, "--console", "other-console",
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        self.assertFalse(archive.exists())
        extra = self.generation / "files/extra"
        extra.write_bytes(b"extra")
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        extra.unlink()
        source = self.generation / "files/empty.dat"
        moved = self.generation / "files/empty.saved"
        source.rename(moved)
        source.symlink_to(self.source / "empty.dat")
        self.cli("import-generation", self.generation, archive, "--console", BINDING[0],
                 "--user", BINDING[1], "--title", BINDING[2], expected=2)
        self.assertFalse(archive.exists())


if __name__ == "__main__":
    unittest.main()
