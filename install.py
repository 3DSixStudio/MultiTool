# -*- coding: utf-8 -*-
"""MultiTool Ultimate - installer.

Chay trong Maya Script Editor (tab Python), chi 1 dong:

import urllib.request as u;exec(u.urlopen("https://raw.githubusercontent.com/3DSixStudio/MultiTool/main/install.py").read().decode("utf-8"))

Installer se:
  1. Tai toan bo file tool tu GitHub ve  <Documents>/maya/scripts/multitool/
     (thu muc chung -> dung duoc cho moi ban Maya 2022 / 2023 / 2024 / 2025 / 2026)
  2. Tao nut "MT" tren shelf dang mo
  3. Mo tool
"""


def _mt_install():
    import os
    import sys
    import ssl
    import json
    import time
    import urllib.request
    import maya.cmds as cmds
    import maya.mel as mel

    RAW = "https://raw.githubusercontent.com/3DSixStudio/MultiTool/main/"

    def get(rel):
        url = RAW + rel + "?t=%d" % int(time.time())
        req = urllib.request.Request(url, headers={"User-Agent": "MultiTool-Maya", "Cache-Control": "no-cache"})
        try:
            return urllib.request.urlopen(req, timeout=20).read()
        except Exception as e:
            if "CERTIFICATE_VERIFY_FAILED" in str(e) or isinstance(getattr(e, "reason", None), ssl.SSLError):
                return urllib.request.urlopen(req, timeout=20, context=ssl._create_unverified_context()).read()
            raise

    scripts_dir = os.path.join(cmds.internalVar(userAppDir=True), "scripts")
    manifest = json.loads(get("version.json").decode("utf-8"))
    files = manifest["files"]
    print("[MultiTool] Installing v%s (%d files) -> %s" % (manifest["version"], len(files), scripts_dir))

    data = {rel: get(rel) for rel in files}          # tai het truoc, roi moi ghi
    for rel, content in data.items():
        dst = os.path.join(scripts_dir, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(dst)):
            os.makedirs(os.path.dirname(dst))
        with open(dst + ".tmp", "wb") as f:
            f.write(content)
        os.replace(dst + ".tmp", dst)
    with open(os.path.join(scripts_dir, "multitool", "version.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    # ---- Shelf button ------------------------------------------------
    cmd = ("import sys, os, maya.cmds as cmds\n"
           "p = os.path.join(cmds.internalVar(userAppDir=True), 'scripts')\n"
           "if p not in sys.path: sys.path.insert(0, p)\n"
           "import multitool\n"
           "multitool.run()\n")
    try:
        top = mel.eval("$_mt_tmp = $gShelfTopLevel")
        shelf = cmds.tabLayout(top, q=True, selectTab=True)
        for b in cmds.shelfLayout(shelf, q=True, childArray=True) or []:
            if cmds.shelfButton(b, exists=True) and cmds.shelfButton(b, q=True, label=True) == "MultiTool":
                cmds.deleteUI(b)
        icon = os.path.join(scripts_dir, "multitool", "resources", "multitool_shelf.png").replace("\\", "/")
        if not os.path.isfile(icon):
            icon = "pythonFamily.png"
        cmds.shelfButton(parent=shelf, label="MultiTool", annotation="MultiTool Ultimate",
                         image=icon, image1=icon, sourceType="python", command=cmd)
        cmds.saveAllShelves(top)
        print("[MultiTool] Shelf button added to shelf: %s" % shelf)
    except Exception as e:
        print("[MultiTool] Could not create shelf button: %s" % e)

    # ---- Reload + launch ---------------------------------------------
    for name in list(sys.modules):
        if name == "multitool" or name.startswith("multitool."):
            del sys.modules[name]
    import multitool
    multitool.run(check_update=False)
    print("[MultiTool] Installed v%s OK!" % manifest["version"])


_mt_install()
