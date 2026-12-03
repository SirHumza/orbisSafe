import fcntl
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import unittest
import zipfile

import orbissafe as safe


class CollectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "destination"
        self.profile = self.root / "profile.json"
        self.alpha = self.source / "profile-a" / "alpha"
        self.beta = self.source / "profile-b" / "beta"
        for d in (self.alpha, self.beta, self.dest):
            d.mkdir(parents=True)
        for directory in (self.alpha, self.beta):
            (directory / "save.dat").write_bytes(b"synthetic " + directory.name.encode())
        self.entries = [
            {"user": "bob", "title": "BETA", "folder": "profile-b/beta"},
            {"user": "alice", "title": "ALPHA", "folder": "profile-a/alpha"},
        ]
        self.write_profile(self.entries)

    def write_profile(self, entries):
        self.profile.write_text(json.dumps({"format": safe.COLLECTION_FORMAT,
                                            "console": "my-console", "sources": entries}))

    def command(self, *args, command="scan-collection", script=safe.__file__):
        return [sys.executable, str(script), command, str(self.source), str(self.dest),
                str(self.profile), *args]

    def cli(self, *args, expected=0, **kwargs):
        result = subprocess.run(self.command(*args, **kwargs), capture_output=True,
                                text=True, timeout=10, cwd=self.root,
                                env={k: v for k, v in os.environ.items()
                                     if k not in {"PYTHONPATH", "PYTHONHOME"}})
        self.assertEqual(expected, result.returncode, result)
        self.assertEqual("", result.stderr, result)
        self.assertNotIn(str(self.root), result.stdout)
        return json.loads(result.stdout)

    def test_collection_creates_and_reuses_each_verified_title(self):
        first = self.cli()
        self.assertEqual(2, first["counts"]["created"])
        self.assertEqual(["alice", "bob"], [r["user"] for r in first["titles"]])
        for record in first["titles"]:
            result = safe.verify_archive(self.dest / (record["generation"] + ".zip"))
            self.assertEqual((record["user"], record["title"]),
                             (result["user"], result["title"]))
        self.assertEqual(2, self.cli()["counts"]["unchanged"])
        (self.alpha / "save.dat").write_bytes(b"changed")
        next_check = self.cli()
        self.assertEqual(1, next_check["counts"]["created"])
        self.assertEqual(1, next_check["counts"]["unchanged"])
        self.assertEqual(3, len(list(self.dest.glob("*.zip"))))

    def test_missing_or_symlink_title_does_not_block_others(self):
        (self.alpha / "save.dat").unlink()
        self.alpha.rmdir()
        result = self.cli(expected=2)
        self.assertFalse(result["ok"])
        self.assertEqual(1, result["counts"]["created"])
        self.assertEqual(1, result["counts"]["failed"])
        self.alpha.symlink_to(self.beta)
        result = self.cli(expected=2)
        self.assertEqual(1, result["counts"]["unchanged"])
        self.assertEqual(1, result["counts"]["failed"])
        self.assertEqual(1, len(list(self.dest.glob("*.zip"))))

    def test_skip_never_creates_archive_and_typo_rejected(self):
        bad = self.cli("--skip", "alice:TYPO", expected=2)
        self.assertFalse(bad["ok"])
        self.assertFalse(list(self.dest.iterdir()))
        self.assertTrue(self.cli("--skip", "alice:ALPHA")["ok"])
        one, two = self.cli("--skip", "alice:ALPHA")["titles"]
        self.assertEqual("skipped", one["outcome"])
        self.assertNotIn("generation", one)
        self.assertEqual("unchanged", two["outcome"])

    def test_invalid_full_profile_rejected_before_writes(self):
        for entries in (
                self.entries + [dict(self.entries[0], folder="spare")],
                [self.entries[0], dict(self.entries[1], folder="profile-b")],
                [self.entries[0], dict(self.entries[1], folder="profile-b/../x")],
                [self.entries[0], dict(self.entries[1], folder="PROFILE-B/BETA")],
                [self.entries[0], dict(self.entries[1], folder="profile-B/alpha")]):
            with self.subTest(entries=entries):
                self.write_profile(entries)
                self.assertFalse(self.cli(expected=2)["ok"])
                self.assertFalse(list(self.dest.iterdir()))

    def test_busy_or_failed_generation_does_not_remove_existing_archive(self):
        first = self.cli()
        archive = self.dest / (first["titles"][0]["generation"] + ".zip")
        with (self.dest / ".orbissafe.lock").open("rb") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.cli(expected=75)
            self.assertEqual(2, result["counts"]["busy"])
        archive.write_bytes(b"intentionally corrupted generation")
        result = self.cli(expected=2)
        self.assertEqual(1, result["counts"]["failed"])
        self.assertEqual(1, result["counts"]["unchanged"])
        self.assertEqual(b"intentionally corrupted generation", archive.read_bytes())

    def inventory(self, *args, expected=0):
        result = subprocess.run([sys.executable, safe.__file__, "inventory", str(self.dest),
                                 "--console", "my-console", "--user", "alice", "--title",
                                 "ALPHA", *args], capture_output=True, text=True, timeout=10)
        self.assertEqual(expected, result.returncode, result)
        self.assertEqual("", result.stderr, result)
        self.assertNotIn(str(self.root), result.stdout)
        return json.loads(result.stdout)

    def test_inventory_recovers_generations_across_pages_without_writing(self):
        first = self.cli()
        (self.alpha / "save.dat").write_bytes(b"second version")
        second = self.cli()
        names = {path.name: path.read_bytes() for path in self.dest.iterdir()}
        expected = {first["titles"][0]["generation"], second["titles"][0]["generation"]}
        output = []
        cursor = None
        for limit in (1, 1, 1):
            flags = ("--after", cursor) if cursor else ()
            result = self.inventory("--limit", str(limit), *flags)
            self.assertEqual(1, result["checked"])
            self.assertFalse(result["writes"])
            output.extend(entry["generation"] for entry in result["generations"])
            cursor = result["next_after"]
        self.assertIsNone(cursor)
        self.assertEqual(expected, set(output))
        self.assertEqual(names, {path.name: path.read_bytes() for path in self.dest.iterdir()})

    def test_inventory_flags_tampered_failed_and_renamed_archives_without_deleting(self):
        first = self.cli()
        valid_name = first["titles"][0]["generation"] + ".zip"
        wrong_name = self.dest / ("0" * 64 + ".zip")
        wrong_name.write_bytes((self.dest / valid_name).read_bytes())
        broken = self.dest / ("a" * 64 + ".zip")
        broken.write_bytes(b"bad")
        link = self.dest / ("f" * 64 + ".zip")
        link.symlink_to(self.dest / valid_name)
        result = self.inventory(expected=2)
        self.assertFalse(result["ok"])
        self.assertEqual((3, 5), (result["invalid"], result["checked"]))
        self.assertEqual(["invalid", "invalid", "invalid"],
                         [e["outcome"] for e in result["generations"] if e["outcome"] == "invalid"])
        self.assertEqual(b"bad", broken.read_bytes())
        self.assertTrue(link.is_symlink())
        for flags in (("--limit", "0"), ("--limit", "33"), ("--after", "../bad")):
            self.assertFalse(self.inventory(*flags, expected=2)["ok"])

    def test_watch_has_real_first_cycle_and_clean_interrupt(self):
        proc = subprocess.Popen(self.command("--skip", "alice:ALPHA", "--interval", "10",
                                             command="watch-collection"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 5)[0], "no first cycle")
            result = json.loads(proc.stdout.readline())
            self.assertEqual(1, result["counts"]["created"])
            proc.send_signal(signal.SIGINT)
            _, stderr = proc.communicate(timeout=5)
            self.assertEqual("", stderr)
            self.assertEqual(0, proc.returncode)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)

    def test_package_is_reproducible_single_file_and_runs_without_checkout(self):
        builder = Path(safe.__file__).resolve().parents[1] / "tools/make_host_package.py"
        one = self.root / "one.pyz"
        two = self.root / "two.pyz"
        for path in (one, two):
            subprocess.run([sys.executable, str(builder), safe.__file__, str(path)],
                           check=True, timeout=5)
        self.assertEqual(one.read_bytes(), two.read_bytes())
        with zipfile.ZipFile(one) as archive:
            self.assertEqual(["__main__.py"], archive.namelist())
        self.assertEqual(2, self.cli(script=one)["counts"]["created"])


if __name__ == "__main__":
    unittest.main()
