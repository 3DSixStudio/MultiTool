# -*- coding: utf-8 -*-
"""Outfit Export (Bone Local).

Moi asset (Hair_, Head_, Back_, ...) duoc dua ve khong gian local cua xuong tuong ung
(Head / Chest / Root ...), freeze ve 0/0/1 roi export thanh 1 file FBX rieng
(cai dat FBX giong Game Exporter: chi mesh, khong xuong / skin / animation).

Khong dung vao object goc: moi thao tac lam tren ban sao, export xong xoa ban sao,
tra lai cai dat FBX, selection va ten goc. Khong ghi vao undo queue.
"""
import os
import json

import maya.cmds as cmds
import maya.mel as mel
import maya.api.OpenMaya as om

from . import prefs

DEFAULT_RULES = [
    ("Head_", "Head"),
    ("Hair_", "Head"),
    ("Back_", "Chest"),
    ("Chest_", "Chest"),
    ("Skirt_", "Root"),
]

_RULES_KEY = "outfit_rules"
_DIR_KEY = "outfit_dir"


# -------------------------------------------------------------
#  RULES / PREFS
# -------------------------------------------------------------

def load_rules():
    raw = prefs.get_str(_RULES_KEY, "")
    if raw:
        try:
            data = json.loads(raw)
            return [(str(p), str(b)) for p, b in data]
        except Exception:
            pass
    return list(DEFAULT_RULES)


def save_rules(rules):
    clean = [(p.strip(), b.strip()) for p, b in rules if p.strip()]
    prefs.set_str(_RULES_KEY, json.dumps(clean))


def load_dir():
    return prefs.get_str(_DIR_KEY, "")


def save_dir(path):
    prefs.set_str(_DIR_KEY, path or "")


# -------------------------------------------------------------
#  HELPERS
# -------------------------------------------------------------

def short_name(node):
    """'|grp|ns:Hair_A' -> 'Hair_A'."""
    return node.split("|")[-1].split(":")[-1]


def bone_for_asset(asset, rules):
    """Tien to dai nhat khop voi ten asset (khong phan biet hoa thuong) -> ten xuong."""
    name = short_name(asset).lower()
    best = None
    for prefix, bone in rules:
        p = prefix.strip().lower()
        if p and name.startswith(p) and (best is None or len(p) > len(best[0])):
            best = (p, bone.strip())
    return best[1] if best else ""


def scene_joints():
    """Ten ngan cua moi joint trong scene (khong trung, giu thu tu)."""
    out = []
    for j in cmds.ls(type="joint") or []:
        s = short_name(j)
        if s not in out:
            out.append(s)
    return out


def find_bone(bone_name):
    """Tim joint theo ten (bo namespace, khong phan biet hoa thuong).
    Thu: ten dung -> ten + '_M' (AdvancedSkeleton). Tra ve long name hoac None."""
    if not bone_name:
        return None
    want = bone_name.strip().lower()
    joints = cmds.ls(type="joint", long=True) or []
    for cand in (want, want + "_m"):
        hits = [j for j in joints if short_name(j).lower() == cand]
        if hits:
            if len(hits) > 1:
                cmds.warning("[Outfit Export] Co %d joint ten '%s', dung: %s"
                             % (len(hits), bone_name, hits[0]))
            return hits[0]
    return None


def _mesh_transforms(nodes):
    """Transform co mesh shape (ke ca mesh nam trong group dang chon)."""
    out = []
    for n in nodes or []:
        if not cmds.objExists(n):
            continue
        if cmds.nodeType(n) == "mesh":
            n = (cmds.listRelatives(n, parent=True, fullPath=True) or [None])[0]
        if not n or cmds.nodeType(n) not in ("transform",):
            continue
        cands = [n] + (cmds.listRelatives(n, allDescendents=True, type="transform", fullPath=True) or [])
        for t in cands:
            if cmds.listRelatives(t, shapes=True, type="mesh", noIntermediate=True, fullPath=True) \
                    and t not in out:
                out.append(t)
    return out


def assets_from_selection():
    return _mesh_transforms(cmds.ls(sl=True, long=True, o=True))


def assets_from_scene(rules):
    """Moi mesh trong scene co ten khop 1 quy tac."""
    tops = cmds.ls(assemblies=True, long=True) or []
    return [m for m in _mesh_transforms(tops) if bone_for_asset(m, rules)]


# -------------------------------------------------------------
#  FBX (giong Game Exporter)
# -------------------------------------------------------------

def _mel(cmd):
    try:
        mel.eval(cmd)
    except Exception as e:
        print("[Outfit Export] Bo qua lenh FBX '%s': %s" % (cmd, e))


def _fbx_game_settings():
    _mel("FBXResetExport")
    _mel("FBXExportSmoothingGroups -v true")
    _mel("FBXExportHardEdges -v false")
    _mel("FBXExportTangents -v false")
    _mel("FBXExportSmoothMesh -v true")
    _mel("FBXExportInstances -v false")
    _mel("FBXExportReferencedAssetsContent -v true")
    _mel("FBXExportTriangulate -v false")
    _mel("FBXExportAnimationOnly -v false")
    _mel("FBXExportBakeComplexAnimation -v false")
    _mel("FBXExportSkins -v false")
    _mel("FBXExportShapes -v false")
    _mel("FBXExportSkeletonDefinitions -v false")
    _mel("FBXExportConstraints -v false")
    _mel("FBXExportCameras -v false")
    _mel("FBXExportLights -v false")
    _mel("FBXExportInputConnections -v false")
    _mel("FBXExportEmbeddedTextures -v false")
    _mel("FBXExportUpAxis %s" % cmds.upAxis(q=True, axis=True))
    _mel("FBXExportScaleFactor 1.0")
    _mel("FBXExportInAscii -v false")
    _mel("FBXExportFileVersion -v FBX202000")
    _mel("FBXExportGenerateLog -v false")


# -------------------------------------------------------------
#  EXPORT
# -------------------------------------------------------------

def _unlock_transform(node):
    for a in ("t", "r", "s", "tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
        try:
            cmds.setAttr("%s.%s" % (node, a), lock=False)
        except Exception:
            pass


def _bake_copy(asset, joint, tmp_nodes):
    """Tao ban sao cua asset, dat trong khong gian local cua joint, freeze. Tra ve ten ban sao."""
    obj_m = om.MMatrix(cmds.xform(asset, q=True, ws=True, matrix=True))
    jnt_m = om.MMatrix(cmds.xform(joint, q=True, ws=True, matrix=True))
    local = obj_m * jnt_m.inverse()

    dup = cmds.duplicate(asset, returnRootsOnly=True, name="__mt_outfit_tmp#")[0]
    dup = cmds.ls(dup, long=True)[0]
    tmp_nodes.append(dup)

    # Bo transform con (asset khac se export rieng) va shape trung gian (orig cua skin)
    for c in cmds.listRelatives(dup, children=True, fullPath=True) or []:
        if cmds.nodeType(c) == "mesh":
            if cmds.getAttr(c + ".intermediateObject"):
                cmds.delete(c)
        else:
            cmds.delete(c)

    _unlock_transform(dup)
    if cmds.listRelatives(dup, parent=True):
        dup = cmds.parent(dup, world=True)[0]
    dup = cmds.ls(dup, long=True)[0]
    tmp_nodes[-1] = dup

    cmds.xform(dup, ws=True, matrix=list(local))
    cmds.makeIdentity(dup, apply=True, t=1, r=1, s=1, n=0)
    cmds.delete(dup, constructionHistory=True)
    cmds.xform(dup, ws=True, pivots=(0, 0, 0))      # pivot = vi tri xuong
    return dup


def export_items(items, folder):
    """items: list (asset_long_name, bone_name). Moi asset -> folder/<ten>.fbx.
    Tra ve (danh sach file da export, danh sach (asset, ly do) bi bo qua)."""
    if not folder or not os.path.isdir(folder):
        cmds.warning("[Outfit Export] Thu muc export khong ton tai: %s" % folder)
        return [], []
    if not cmds.pluginInfo("fbxmaya", q=True, loaded=True):
        cmds.loadPlugin("fbxmaya", quiet=True)

    prev_sel = cmds.ls(sl=True, long=True) or []
    undo_state = cmds.undoInfo(q=True, state=True)
    done, skipped = [], []
    renamed = []        # (ten tam, ten goc) cua object goc bi doi ten tam thoi
    tmp_nodes = []

    cmds.undoInfo(stateWithoutFlush=False)
    mel.eval("FBXPushSettings")
    try:
        _fbx_game_settings()
        for asset, bone in items:
            if not cmds.objExists(asset):
                skipped.append((asset, "khong con trong scene"))
                continue
            joint = find_bone(bone)
            if not joint:
                skipped.append((asset, "khong tim thay xuong '%s'" % bone))
                continue
            name = short_name(asset)
            try:
                dup = _bake_copy(asset, joint, tmp_nodes)

                # Ten mesh trong FBX = ten goc: doi tam ten node dang chiem ten do o world
                if cmds.objExists("|" + name):
                    tmp = cmds.rename("|" + name, "__mt_outfit_orig#")
                    renamed.append((tmp, name))
                dup = cmds.ls(cmds.rename(dup, name), long=True)[0]
                tmp_nodes[-1] = dup

                path = os.path.join(folder, name + ".fbx").replace("\\", "/")
                cmds.select(dup, replace=True)
                mel.eval('FBXExport -f "%s" -s' % path)
                done.append(path)
            except Exception as e:
                skipped.append((asset, str(e)))
            finally:
                # Xoa ban sao, tra ten goc ngay sau moi asset
                for n in tmp_nodes:
                    if cmds.objExists(n):
                        cmds.delete(n)
                del tmp_nodes[:]
                for tmp, orig in reversed(renamed):
                    if cmds.objExists(tmp):
                        cmds.rename(tmp, orig)
                del renamed[:]
    finally:
        try:
            mel.eval("FBXPopSettings")
        except Exception:
            pass
        sel = [n for n in prev_sel if cmds.objExists(n)]
        if sel:
            cmds.select(sel, replace=True, noExpand=True)
        else:
            cmds.select(clear=True)
        cmds.undoInfo(stateWithoutFlush=undo_state)

    print("\n[Outfit Export] Da export %d file -> %s" % (len(done), folder))
    for p in done:
        print("    OK   " + os.path.basename(p))
    for a, why in skipped:
        print("    SKIP %s : %s" % (short_name(a), why))
    return done, skipped
