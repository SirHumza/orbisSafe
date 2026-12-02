"""Build the offline single-file host CLI deterministically."""

import os
from pathlib import Path
import sys
import tempfile
import zipfile


def build(source, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(b"#!/usr/bin/env python3\n")
            info = zipfile.ZipInfo("__main__.py", date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            with zipfile.ZipFile(out, "w") as archive:
                archive.writestr(info, source.read_bytes())
            out.flush()
            temporary.chmod(0o755)
            os.replace(temporary, output)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
