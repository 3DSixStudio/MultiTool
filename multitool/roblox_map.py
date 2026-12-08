# -*- coding: utf-8 -*-
"""Roblox Map -> Maya: dung map tu file .rbxmx (+ OBJ cua RobloxVCExport + thu muc texture),
don trung mat, gop theo phong, ha luoi, roi import vao scene.

Phan dung chay o thread nen (Maya khong bi treo); import chay tren main thread.
"""
import os
import re
import sys
import glob
import time
import runpy
import threading

import maya.cmds as cmds
import maya.utils

from . import prefs

_HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(_HERE, "roblox_map_build.py")
_KEYS = {"rbxmx": "rbxmap_rbxmx", "obj": "rbxmap_obj", "tex": "rbxmap_tex", "out": "rbxmap_out",
         "mattex": "rbxmap_mattex"}
_job = {"running": False}


def load(key):
    return prefs.get_str(_KEYS[key], "")


def save(key, value):
    prefs.set_str(_KEYS[key], value or "")


def guess_inputs(rbxmx):
    """Tu tim OBJ / thu muc texture / thu muc output canh file .rbxmx."""
    folder = os.path.dirname(rbxmx)
    stem = os.path.splitext(os.path.basename(rbxmx))[0]
    obj = os.path.join(folder, stem + ".obj")
    if not os.path.exists(obj):
        objs = [p for p in glob.glob(os.path.join(folder, "*.obj")) if "_clean" not in os.path.basename(p)]
        obj = objs[0] if len(objs) == 1 else ""
    tex = ""
    for cand in (stem + "_textures", "textures", "Textures", stem + "_Textures"):
        p = os.path.join(folder, cand)
        if os.path.isdir(p):
            tex = p
            break
    out = os.path.join(folder, stem + "_clean")
    return obj, tex, out


def guess_mattex(rbxmx):
    folder = os.path.dirname(rbxmx)
    for cand in ("room_textures", "material_textures", "mattex"):
        p = os.path.join(folder, cand)
        if os.path.isdir(p):
            return p
    return ""


def ensure_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        from . import align
        return align.ensure_numpy()


def is_running():
    return _job["running"]


def build_async(rbxmx, out_dir, obj="", tex="", do_import=True, on_log=None, on_done=None, mattex="",
                cartoon=False, per_asset=False, add_doors=False,
                rebuild=False, add_missing=False):
    """Chay builder o thread nen. on_log(text), on_done(ok, fbx_or_error, report) goi tren main thread."""
    if _job["running"]:
        cmds.warning("Roblox Map: dang dung map khac, doi chut.")
        return False
    if not ensure_numpy():
        return False
    stem = os.path.splitext(os.path.basename(rbxmx))[0]
    name = re.sub(r"[^A-Za-z0-9_]", "_", stem) + "_clean"
    argv = [rbxmx, out_dir, "--name=" + name]
    if obj and os.path.exists(obj):
        argv.append("--obj=" + obj)
    if tex and os.path.isdir(tex):
        argv.append("--tex=" + tex)
    if mattex and os.path.isdir(mattex) and not cartoon:
        argv.append("--mattex=" + mattex)
    if cartoon:
        argv.append("--style=cartoon")
    if per_asset:
        argv.append("--group=asset")
    if add_doors:
        argv.append("--add_doors=1")
    if rebuild:
        argv.append("--rebuild=1")
    if add_missing:
        argv.append("--add_missing=1")

    def log(*a, **k):
        msg = " ".join(str(x) for x in a)
        short = msg.splitlines()[0][:160] if msg else ""

        def _show(m=msg, s=short):
            sys.stdout.write("[Roblox Map] " + m + "\n")
            if on_log:
                on_log(s)
        maya.utils.executeDeferred(_show)

    def work():
        t0 = time.time()
        ok, res, report = True, None, None
        try:
            g = runpy.run_path(BUILDER, init_globals={"_ARGV": argv, "print": log}, run_name="__rbxmap__")
            res = g.get("fbx_path")
            report = g.get("rep")
        except SystemExit:
            ok, res = False, "Builder stopped"
        except Exception as e:  # noqa
            import traceback
            traceback.print_exc()
            ok, res = False, "%s: %s" % (type(e).__name__, e)
        _job["running"] = False
        dt = time.time() - t0

        def finish():
            if ok and do_import and res:
                try:
                    import_result(res, os.path.join(out_dir, name + ".obj"))
                except Exception as e:  # noqa
                    cmds.warning("Roblox Map: import loi: %s" % e)
            if on_done:
                on_done(ok, res, report, dt)
        maya.utils.executeDeferred(finish)

    _job["running"] = True
    th = threading.Thread(target=work)
    th.daemon = True
    th.start()
    return True


def _fix_texture_paths(out_dir, nodes_before):
    tex_dir = os.path.join(out_dir, "textures")
    for f in set(cmds.ls(type="file") or []) - nodes_before:
        path = cmds.getAttr(f + ".fileTextureName") or ""
        if path and os.path.exists(path):
            continue
        cand = os.path.join(tex_dir, os.path.basename(path.replace("\\", "/")))
        if os.path.exists(cand):
            cmds.setAttr(f + ".fileTextureName", cand.replace("\\", "/"), type="string")


def import_result(fbx, obj_fallback=None):
    """Import FBX vao scene; neu FBX loi thi import OBJ du phong."""
    out_dir = os.path.dirname(fbx)
    before = set(cmds.ls(type="mesh") or [])
    files_before = set(cmds.ls(type="file") or [])
    ok = False
    try:
        if not cmds.pluginInfo("fbxmaya", q=True, loaded=True):
            cmds.loadPlugin("fbxmaya", quiet=True)
        cmds.file(fbx, i=True, type="FBX", ignoreVersion=True, mergeNamespacesOnClash=False,
                  options="fbx", preserveReferences=True)
        ok = len(set(cmds.ls(type="mesh") or []) - before) > 0
    except Exception as e:  # noqa
        cmds.warning("Roblox Map: FBX import loi (%s), thu OBJ..." % e)
    if not ok and obj_fallback and os.path.exists(obj_fallback):
        if not cmds.pluginInfo("objExport", q=True, loaded=True):
            cmds.loadPlugin("objExport", quiet=True)
        cmds.file(obj_fallback, i=True, type="OBJ", ignoreVersion=True, options="mo=1")
        ok = True
    _fix_texture_paths(out_dir, files_before)
    return ok
