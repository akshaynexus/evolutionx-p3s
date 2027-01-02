#!/usr/bin/env python3
"""Build the module ZIP with fixed timestamps so its checksum is reproducible."""
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent


def build(out):
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("module.prop", "customize.sh", "README.md"):
            info = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (HERE / name).read_bytes())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
