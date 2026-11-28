# -*- coding: utf-8 -*-
"""Tao lai version.json truoc khi push ban moi len GitHub.

Chay ngoai Maya (Python 3 thuong):
    python tools/make_manifest.py 2.0.1 "Sua loi abc, them nut xyz"

Script tu liet ke moi file trong thu muc multitool/ (tru version.json),
nen them file moi vao package khong can sua tay danh sach.
"""
import os
import sys
import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "multitool")
SKIP_EXT = (".pyc", ".tmp")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    version = sys.argv[1].lstrip("vV")
    changelog = sys.argv[2] if len(sys.argv) > 2 else ""

    files = []
    for dirpath, dirnames, filenames in os.walk(PKG):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for fn in sorted(filenames):
            if fn == "version.json" or fn.endswith(SKIP_EXT):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            files.append(rel)
    files.sort()

    manifest = {"version": version, "changelog": changelog, "files": files}
    with open(os.path.join(ROOT, "version.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("version.json -> v%s (%d files)" % (version, len(files)))


if __name__ == "__main__":
    main()
