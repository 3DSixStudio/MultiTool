# -*- coding: utf-8 -*-
"""Tu dong update tu GitHub (raw.githubusercontent.com).

Repo can co file version.json o thu muc goc:
{
  "version": "2.0.0",
  "changelog": "...",
  "files": ["multitool/__init__.py", ...]
}
"""
import os
import json
import ssl
import time
import threading
import urllib.request

from . import config

TIMEOUT = 15


def _open(url):
    url = url + ("&" if "?" in url else "?") + "t=%d" % int(time.time())  # tranh cache CDN
    req = urllib.request.Request(url, headers={"User-Agent": "MultiTool-Maya", "Cache-Control": "no-cache"})
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT).read()
    except Exception as e:
        # Mot so ban Maya tren Windows thieu chung chi SSL -> thu lai khong verify
        if "CERTIFICATE_VERIFY_FAILED" in str(e) or isinstance(getattr(e, "reason", None), ssl.SSLError):
            ctx = ssl._create_unverified_context()
            return urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx).read()
        raise


def parse_version(v):
    out = []
    for p in str(v).strip().lstrip("vV").split("."):
        try:
            out.append(int(p))
        except ValueError:
            out.append(0)
    while len(out) < 3:
        out.append(0)
    return tuple(out)


def fetch_remote_manifest():
    return json.loads(_open(config.RAW_BASE + "version.json").decode("utf-8"))


def check_update():
    """Tra ve (co_ban_moi, remote_manifest, loi)."""
    try:
        remote = fetch_remote_manifest()
    except Exception as e:
        return False, None, str(e)
    newer = parse_version(remote.get("version")) > parse_version(config.local_version())
    return newer, remote, None


def check_update_async(callback):
    """Kiem tra o thread rieng, goi callback(newer, remote, err) tren main thread cua Maya."""
    import maya.utils

    def _work():
        res = check_update()
        maya.utils.executeDeferred(lambda: callback(*res))

    t = threading.Thread(target=_work)
    t.daemon = True
    t.start()


def install_from_manifest(manifest, scripts_dir):
    """Tai tat ca file trong manifest roi moi ghi de (khong de tool hong giua chung)."""
    files = manifest.get("files") or []
    if not files:
        raise RuntimeError("version.json khong co danh sach 'files'.")
    data = {}
    for rel in files:
        data[rel] = _open(config.RAW_BASE + rel)

    for rel, content in data.items():
        dst = os.path.join(scripts_dir, *rel.split("/"))
        d = os.path.dirname(dst)
        if not os.path.isdir(d):
            os.makedirs(d)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as f:
            f.write(content)
        os.replace(tmp, dst)

    # luu version.json vao package de biet ban dang cai
    pkg_dir = os.path.join(scripts_dir, "multitool")
    with open(os.path.join(pkg_dir, "version.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return len(data)


def do_update(manifest=None):
    """Update va mo lai tool. Tra ve so file da tai."""
    if manifest is None:
        manifest = fetch_remote_manifest()
    scripts_dir = os.path.dirname(config.PACKAGE_DIR)
    n = install_from_manifest(manifest, scripts_dir)
    import maya.utils
    maya.utils.executeDeferred("import multitool; multitool.reload_and_run()")
    return n
