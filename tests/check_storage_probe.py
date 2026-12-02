"""Integration checks with disposable local directories and synthetic bytes."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


def run(binary, parent, expected):
    completed = subprocess.run([binary, str(parent)], capture_output=True,
                               text=True, timeout=5, check=False)
    assert completed.returncode == expected, completed
    assert not completed.stderr, completed.stderr
    return json.loads(completed.stdout)


def main(binary, no_link, no_dirsync):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        parent = base / "empty"
        parent.mkdir(mode=0o700)
        response = run(binary, parent, 0)
        assert response == dict(ok=True, reason="PASS", file_sync=True,
                                hard_link=True, no_clobber=True,
                                directory_sync=True, lock_exclusion=True,
                                cleanup=True), response
        assert list(parent.iterdir()) == []
        print("PASS: file and directory sync, no-clobber, same inode and exclusion")

        response = run(no_link, parent, 2)
        assert response["reason"] == "HARD_LINK_FAILED" and not response["ok"], response
        assert not response["hard_link"] and not response["no_clobber"], response
        assert response["file_sync"] and response["cleanup"], response
        assert list(parent.iterdir()) == []
        print("PASS: absent hard links fail closed and leave no probe files")

        response = run(no_dirsync, parent, 2)
        assert response["reason"] == "DIRECTORY_SYNC_FAILED", response
        assert response["hard_link"] and response["no_clobber"], response
        assert not response["directory_sync"] and not response["ok"], response
        assert response["cleanup"] and list(parent.iterdir()) == [], response
        print("PASS: absent directory sync fails closed and leaves no probe files")

        sentinel = parent / "existing"
        sentinel.write_bytes(b"untouchable fixture")
        response = run(binary, parent, 2)
        assert response["reason"] == "PARENT_NOT_EMPTY_AND_PRIVATE", response
        assert list(parent.iterdir()) == [sentinel]
        assert sentinel.read_bytes() == b"untouchable fixture"
        parent.chmod(0o755)
        sentinel.unlink()
        assert not run(binary, parent, 2)["ok"]
        parent.chmod(0o700)
        link = base / "link"
        link.symlink_to(parent, target_is_directory=True)
        assert not run(binary, link, 2)["ok"]
        assert list(parent.iterdir()) == []
        print("PASS: occupied, non-private and symlink targets refused")


if __name__ == "__main__":
    main(*sys.argv[1:])
