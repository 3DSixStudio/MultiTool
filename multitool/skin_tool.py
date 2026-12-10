# -*- coding: utf-8 -*-
"""SkinTool (tab Skin cua MultiTool) - Hari skin pipeline
  Texture      : TH1 / TH2, lam net x2 bang Upscayl, dan face tu thu muc
  Asset -> Rig : nhap OBJ tu Roblox, dat phu kien len rig Boy/Girl, pivot theo xuong,
                 export FBX rieng tung asset
Cai dat luu o <Documents>/maya/SkinTool_settings.json (dung chung voi ban SkinTool rieng).
"""
import os
import re
import json
import random
import shutil
import tempfile
import subprocess
import importlib

import maya.cmds as cmds
import maya.mel as mel
import maya.OpenMayaUI as omui

from .qt import QtCore, QtGui, QtWidgets, wrapInstance
from .widgets import btn, label, hline, CollapsibleSection
from . import align  # them thu muc numpy rieng (hari_pylibs) vao sys.path neu co

try:
    import numpy as np
except ImportError:  # Maya 2022 khong co san numpy -> hoi cai khi can
    np = None

from . import skin_texture_core as core


def _need_np():
    """Dam bao co numpy (Maya 2022: hoi roi tu cai, dung chung co che voi Auto Align Axis)."""
    global np
    if np is None and align.ensure_numpy():
        np = align.np
        core.np = np
    return np is not None

TOOL_TITLE = "SkinTool"
SETTINGS_PATH = os.path.join(cmds.internalVar(userAppDir=True), "SkinTool_settings.json")
IMG_EXT = (".png", ".jpg", ".jpeg", ".tga", ".bmp")

DEFAULTS = {
    # ---- texture
    "tex_in": "", "tex_out": "", "face_dir": "",
    "mode": "TH1",
    "skin": [255, 204, 153], "tol_pct": 20, "erase_region": [0, 0, 1536, 1024],
    "cell_Boy": [1792, 0, 256, 256], "face_Boy": [1840, 51, 160, 160],
    "cell_Girl": [1792, 0, 256, 256], "face_Girl": [1840, 51, 160, 160],
    "use_skin_cell": False, "skin_cell": [1792, 792, 256, 232],
    "upscale": True, "upscayl_exe": "", "upscayl_model": "",
    # ---- asset -> rig
    "obj_dir": "", "fbx_out": "", "rig_Boy": "", "rig_Girl": "",
    "save_check": True, "export_fbx": True, "asset_mode": "Skin",
    "tex_prefix": "", "asset_prefix": "",
    "pivot_map": "Hair_ = Head_M\nHead_ = Head_M\nBack_ = Chest_M\nSkirt_ = Root_M\nHand_ = Wrist\nWrap_ = Chest_M",
    "head_prefixes": "Hair_, Head_",
    "calib": {},  # {"Boy": {"head": [s, ry, tx, ty, tz], "body": [...]}, "Girl": {...}}
}


def load_settings():
    s = json.loads(json.dumps(DEFAULTS))
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def save_settings(s):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2, ensure_ascii=False)
    except Exception as e:
        cmds.warning("SkinTool: không lưu được cài đặt: %s" % e)


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def gender_from_name(name):
    n = os.path.basename(name).lower()
    if "girl" in n or n.startswith("nu"):
        return "Girl"
    return "Boy"


# =========================================================== Qt <-> numpy
def load_rgba(path):
    img = QtGui.QImage(path)
    if img.isNull():
        raise IOError("Không đọc được ảnh: %s" % path)
    img = img.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    arr = np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)
    return arr[:, : w * 4].reshape(h, w, 4).copy()


def to_qimage(a):
    a = np.ascontiguousarray(a)
    if a.ndim == 2:
        h, w = a.shape
        return QtGui.QImage(a.tobytes(), w, h, w, QtGui.QImage.Format.Format_Grayscale8).copy()
    h, w, c = a.shape
    if c == 3:
        return QtGui.QImage(a.tobytes(), w, h, w * 3, QtGui.QImage.Format.Format_RGB888).copy()
    return QtGui.QImage(a.tobytes(), w, h, w * 4, QtGui.QImage.Format.Format_RGBA8888).copy()


def from_qimage(img, channels):
    if channels == 1:
        img = img.convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
        w, h, bpl = img.width(), img.height(), img.bytesPerLine()
        return np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)[:, :w].copy()
    fmt = QtGui.QImage.Format.Format_RGB888 if channels == 3 else QtGui.QImage.Format.Format_RGBA8888
    img = img.convertToFormat(fmt)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    return np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)[:, : w * channels].reshape(h, w, channels).copy()


def qt_resize(a, size):
    w, h = size
    ch = 1 if a.ndim == 2 else a.shape[2]
    img = to_qimage(a).scaled(w, h, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                              QtCore.Qt.TransformationMode.SmoothTransformation)
    return from_qimage(img, ch)


def save_rgba(a, path):
    if not to_qimage(a).save(path):
        raise IOError("Không lưu được: %s" % path)


# =========================================================== Upscayl
def find_upscayl():
    cands = [
        r"C:\Program Files\Upscayl\resources\bin\upscayl-bin.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Upscayl\resources\bin\upscayl-bin.exe"),
        r"C:\Program Files (x86)\Upscayl\resources\bin\upscayl-bin.exe",
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return ""


def upscayl_models_dir(exe):
    d = os.path.normpath(os.path.join(os.path.dirname(exe), "..", "models"))
    return d if os.path.isdir(d) else ""


def list_upscayl_models(exe):
    d = upscayl_models_dir(exe) if exe else ""
    if not d:
        return []
    return sorted(os.path.splitext(f)[0] for f in os.listdir(d) if f.endswith(".param"))


def make_upscaler(exe, model):
    models = upscayl_models_dir(exe)

    def run(a):
        tmp = tempfile.mkdtemp(prefix="skintool_")
        try:
            src = os.path.join(tmp, "in.png")
            dst = os.path.join(tmp, "out.png")
            save_rgba(a, src)
            cmd = [exe, "-i", src, "-o", dst, "-s", "2", "-f", "png"]
            if models:
                cmd += ["-m", models]
            if model:
                cmd += ["-n", model]
            flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
            p = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
            if not os.path.isfile(dst):
                raise RuntimeError("Upscayl lỗi:\n%s\n%s" % (p.stdout[-800:], p.stderr[-800:]))
            return load_rgba(dst)[..., :3]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return run


# =========================================================== Maya helpers (Asset -> Rig)
BODY_KEYS = {"head": "Head", "torso": "Torso", "leftarm": "LeftArm", "rightarm": "RightArm",
             "leftleg": "LeftLeg", "rightleg": "RightLeg"}


def short(n):
    return n.split("|")[-1].split(":")[-1]


def parse_pivot_map(text):
    m = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = [x.strip() for x in line.split("=", 1)]
            if k and v:
                m[k] = v
    return m


def bbox(nodes):
    bb = cmds.exactWorldBoundingBox(nodes)
    return bb  # xmin ymin zmin xmax ymax zmax


def joint_pos(name):
    j = cmds.ls(name, type="joint")
    if not j:
        j = cmds.ls("*:" + name, type="joint")
    if not j:
        return None
    return cmds.xform(j[0], q=True, ws=True, t=True)


def skinned_top_y():
    ys = []
    for sc in cmds.ls(type="skinCluster"):
        for g in cmds.skinCluster(sc, q=True, g=True) or []:
            tr = cmds.listRelatives(g, p=True, f=True) or [g]
            try:
                ys.append(cmds.exactWorldBoundingBox(tr[0])[4])
            except Exception:
                pass
    return max(ys) if ys else None


def _letters_to_n(s):
    n = 0
    for ch in s.lower():
        n = n * 26 + (ord(ch) - 96)
    return n


def classify_obj_nodes(nodes, prefixes):
    """
    Tên khi Studio export OBJ: bỏ dấu _ và thêm số đếm ở cuối.
      phụ kiện  Hair_Boy_2_a  -> Hairboy2a1      (chữ cái = thứ tự phụ kiện cùng loại)
      thân      rig Boy_2     -> Boy21..Boy26    (6 part R6)
    Trả về (acc{skin: [(node, prefix, n)]}, body{skin: [node]}, unknown[node]).
    """
    pmap = {re.sub(r"[^a-z]", "", p.lower()): p for p in prefixes}
    pre_re = "|".join(sorted(pmap, key=len, reverse=True))
    rx_acc = re.compile(r"^(%s)(boy|girl)(\d+)([a-z]+)\d*$" % pre_re, re.I)
    rx_body = re.compile(r"^(boy|girl)(\d+)(\d)$", re.I)
    acc, body, unknown = {}, {}, []
    for n in nodes:
        s = re.sub(r"[^A-Za-z0-9]", "", short(n))
        m = rx_acc.match(s)
        if m:
            skin = "%s_%s" % (m.group(2).capitalize(), int(m.group(3)))
            acc.setdefault(skin, []).append((n, pmap[m.group(1).lower()], _letters_to_n(m.group(4))))
            continue
        m = rx_body.match(s)
        if m:
            skin = "%s_%s" % (m.group(1).capitalize(), int(m.group(2)))
            body.setdefault(skin, []).append(n)
            continue
        unknown.append(n)
    return acc, body, unknown


def final_name(prefix, skin, n):
    return "%s%s%s" % (prefix, skin, "" if n <= 1 else "_%d" % n)


def center(node):
    b = cmds.exactWorldBoundingBox(node)
    return [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]


def dist2(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


def anchors_for_skin(body_nodes):
    """Tìm Head/Torso Roblox theo hình dạng: Head = part cao nhất, Torso = part ngay dưới, giữa người."""
    if len(body_nodes) < 2:
        return None
    bb = {n: cmds.exactWorldBoundingBox(n) for n in body_nodes}
    head = max(body_nodes, key=lambda n: bb[n][1] + bb[n][4])
    hb = bb[head]
    hx, hz = (hb[0] + hb[3]) / 2, (hb[2] + hb[5]) / 2
    hh = hb[4] - hb[1]
    rest = [n for n in body_nodes if n != head]
    top = max(bb[n][4] for n in rest)
    cand = [n for n in rest if bb[n][4] >= top - 0.3 * hh] or rest
    torso = min(cand, key=lambda n: ((bb[n][0] + bb[n][3]) / 2 - hx) ** 2 + ((bb[n][2] + bb[n][5]) / 2 - hz) ** 2)
    tb = bb[torso]
    head_anchor = [hx, hb[1], hz]                                   # đáy đầu
    body_anchor = [(tb[0] + tb[3]) / 2, tb[1], (tb[2] + tb[5]) / 2]   # đáy thân (hông)
    return head_anchor, body_anchor, tb[4] - tb[1], hh, torso, head


def auto_calib(torso_h, head_h):
    """Ước lượng ban đầu từ xương rig (chỉnh lại bằng bước Căn chỉnh)."""
    root, neck, head = joint_pos("Root_M"), joint_pos("Neck_M"), joint_pos("Head_M")
    chest = joint_pos("Chest_M") or root
    top = skinned_top_y()
    if not (root and neck and head):
        return {"head": [1, 180, 0, 0, 0], "body": [1, 180, 0, 0, 0]}
    bs = (neck[1] - root[1]) / torso_h if torso_h else 1
    hs = ((top - head[1]) / head_h) if (top and head_h) else bs
    return {"head": [hs, 180, head[0], head[1], head[2]],
            "body": [bs, 180, root[0], root[1], chest[2]]}


def apply_region(nodes, anchor, params, grp_name):
    """Đưa nodes về gốc theo anchor rồi đặt dưới group có scale/rotY/translate. Trả về group."""
    s, ry, tx, ty, tz = params
    grp = cmds.group(em=True, n=grp_name)
    for n in nodes:
        cmds.move(-anchor[0], -anchor[1], -anchor[2], n, r=True, ws=True)
        cmds.makeIdentity(n, apply=True, t=True, r=True, s=True)
        cmds.xform(n, ws=True, piv=(0, 0, 0))
        cmds.parent(n, grp)
    cmds.setAttr(grp + ".s", s, s, s)
    cmds.setAttr(grp + ".ry", ry)
    cmds.setAttr(grp + ".t", tx, ty, tz)
    return grp


def read_region(grp):
    s = cmds.getAttr(grp + ".sx")
    ry = cmds.getAttr(grp + ".ry")
    t = cmds.getAttr(grp + ".t")[0]
    return [s, ry, t[0], t[1], t[2]]


def import_obj(path, ns):
    if not cmds.pluginInfo("objExport", q=True, loaded=True):
        cmds.loadPlugin("objExport", quiet=True)
    before = set(cmds.ls(assemblies=True, l=True))
    cmds.file(path, i=True, type="OBJ", ignoreVersion=True, mergeNamespacesOnClash=False,
              namespace=ns, options="mo=1;lo=0", pr=True)
    new = [n for n in cmds.ls(assemblies=True, l=True) if n not in before]
    meshes = []
    for n in new:
        shapes = cmds.listRelatives(n, ad=True, type="mesh", f=True) or []
        for sh in shapes:
            tr = cmds.listRelatives(sh, p=True, f=True)[0]
            if tr not in meshes:
                meshes.append(tr)
    # đưa các mesh ra ngoài group của OBJ
    out = []
    for m in meshes:
        if cmds.listRelatives(m, p=True):
            m = cmds.parent(m, w=True)[0]
        out.append(cmds.ls(m, l=True)[0])
    for n in new:
        if cmds.objExists(n) and not cmds.listRelatives(n, ad=True, type="mesh"):
            cmds.delete(n)
    return out


def obj_object_names(path):
    """Ten cac object/group trong file OBJ (doc text, khong import)."""
    names = []
    try:
        with open(path, "r", errors="ignore") as f:
            for line in f:
                if line.startswith(("o ", "g ")):
                    n = line[2:].strip()
                    if n and n not in names:
                        names.append(n)
    except Exception:
        pass
    return names


SKIN_TEX_RX = re.compile(r"(?i)^(?:skin_)?(boy|girl)_(\d+)(?![0-9])")


# Texture Roblox dat theo phan than: Girl21_diff = skin Girl_2 (so cuoi = so thu tu part R6)
BODY_TEX_RX = re.compile(r"(?i)^(boy|girl)_?(\d+)(\d)$")
_TEX_SUFFIX_RX = re.compile(r"(?i)[_\-]?(diff|diffuse|d|tex|texture|color|col|albedo|basecolor)$")


def tex_base(path):
    """Ten anh bo duoi _diff / _tex ... (Girl21_diff.png -> Girl21)."""
    return _TEX_SUFFIX_RX.sub("", os.path.splitext(os.path.basename(path))[0])


def skin_number_from_tex(path, gender):
    """So skin doc tu ten anh: Skin_Girl_3 -> 3, Girl21_diff -> 2. Khong doc duoc -> None."""
    b = tex_base(path)
    m = SKIN_TEX_RX.match(b)
    if m and m.group(1).capitalize() == gender:
        return int(m.group(2))
    m = BODY_TEX_RX.match(b)
    if m and m.group(1).capitalize() == gender:
        return int(m.group(2))
    return None


def is_skin_texture(path, prefixes):
    """Texture skin = anh chu nhat 2:1 (1024x512, 2048x1024 ...) va khong mang ten phu kien."""
    acc, _, _ = classify_obj_nodes([tex_base(path)], prefixes)
    if acc:
        return False
    size = QtGui.QImageReader(path).size()     # chi doc header, khong decode ca anh
    w, h = size.width(), size.height()
    return h > 0 and 1.9 <= float(w) / h <= 2.1


def natural_key(t):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", t)]


def _parse_mtl(path):
    """{ten material: duong dan texture (map_Kd)}"""
    out, cur = {}, None
    base = os.path.dirname(path)
    try:
        with open(path, "r", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line.startswith("newmtl "):
                    cur = line[7:].strip()
                elif cur and line.lower().startswith("map_kd "):
                    tex = line[7:].strip().strip('"')
                    if not os.path.isabs(tex):
                        tex = os.path.join(base, tex)
                    out[cur] = os.path.normpath(tex)
    except Exception:
        pass
    return out


def obj_skin_textures(obj_path, prefixes):
    """Texture than cua tung skin trong 1 file OBJ xuat tu Roblox.
    Doc 'g/o' + 'usemtl' trong .obj va 'map_Kd' trong .mtl, khong can import.
    Tra ve {skin: duong dan texture} (vd {'Boy_1': '.../Torso1Tex.png'})."""
    base = os.path.dirname(obj_path)
    mats, faces = {}, {}          # faces[(group, material)] = so mat
    group, mtl = "", ""
    with open(obj_path, "r", errors="ignore") as f:
        for line in f:
            if line.startswith("mtllib "):
                mats.update(_parse_mtl(os.path.join(base, line[7:].strip())))
            elif line.startswith(("g ", "o ")):
                group = line[2:].strip()
            elif line.startswith("usemtl "):
                mtl = line[7:].strip()
            elif line.startswith("f "):
                k = (group, mtl)
                faces[k] = faces.get(k, 0) + 1
    groups = list(dict.fromkeys(g for g, _ in faces))
    _, body, _ = classify_obj_nodes(groups, prefixes)
    result = {}
    for skin, parts in body.items():
        score = {}
        for (g, m), n in faces.items():
            tex = mats.get(m)
            if g in parts and tex and os.path.isfile(tex):
                score[tex] = score.get(tex, 0) + n
        if score:   # texture duoc nhieu mat than dung nhat
            result[skin] = max(score, key=score.get)
    return result


def rig_body_meshes():
    """Mesh than cua rig (co skinCluster)."""
    out = []
    for sc in cmds.ls(type="skinCluster") or []:
        for g in cmds.skinCluster(sc, q=True, g=True) or []:
            tr = (cmds.listRelatives(g, p=True, f=True) or [g])[0]
            if tr not in out:
                out.append(tr)
    return out


def apply_preview_texture(meshes, tex_path):
    """Gan texture xem truoc len than rig: doi file node co san, neu khong co thi tao lambert moi."""
    tex_path = tex_path.replace("\\", "/")
    files = []
    for m in meshes:
        shapes = cmds.listRelatives(m, s=True, f=True, ni=True) or []
        for sg in cmds.listConnections(shapes, type="shadingEngine") or []:
            for mat in cmds.listConnections(sg + ".surfaceShader", s=True, d=False) or []:
                for fn in cmds.ls(cmds.listHistory(mat) or [], type="file") or []:
                    if fn not in files:
                        files.append(fn)
    if files:
        for fn in files:
            cmds.setAttr(fn + ".fileTextureName", tex_path, type="string")
        return "doi %d file node" % len(files)
    mat = cmds.shadingNode("lambert", asShader=True, name="PREVIEW_SkinTex_MAT")
    fn = cmds.shadingNode("file", asTexture=True, name="PREVIEW_SkinTex_file")
    cmds.setAttr(fn + ".fileTextureName", tex_path, type="string")
    cmds.connectAttr(fn + ".outColor", mat + ".color", f=True)
    cmds.connectAttr(fn + ".outTransparency", mat + ".transparency", f=True)
    sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name="PREVIEW_SkinTex_SG")
    cmds.connectAttr(mat + ".outColor", sg + ".surfaceShader", f=True)
    cmds.sets(meshes, e=True, forceElement=sg)
    return "tao material moi"


def _node_sgs(node):
    shapes = cmds.listRelatives(node, s=True, f=True, ni=True) or []
    return list(dict.fromkeys(cmds.listConnections(shapes, type="shadingEngine") or [])) if shapes else []


def _sg_textures(sg):
    out = set()
    for mat in cmds.listConnections(sg + ".surfaceShader", s=True, d=False) or []:
        for fn in cmds.ls(cmds.listHistory(mat) or [], type="file") or []:
            p = cmds.getAttr(fn + ".fileTextureName") or ""
            if p:
                out.add(os.path.normcase(os.path.normpath(p)))
    return out


def body_signature(body_nodes):
    """(shadingEngine, texture) cua than Roblox 1 skin - de nhan ra asset dung chung texture voi than."""
    sgs, texs = set(), set()
    for n in body_nodes:
        if not cmds.objExists(n):
            continue
        for sg in _node_sgs(n):
            sgs.add(sg)
            texs |= _sg_textures(sg)
    return sgs, texs


def rig_body_sg():
    """shadingEngine cua than rig: uu tien cai co texture, roi cai duoc nhieu mesh than dung nhat."""
    count = {}
    for m in rig_body_meshes():
        for sg in _node_sgs(m):
            count[sg] = count.get(sg, 0) + 1
    if not count:
        return None
    return max(count, key=lambda sg: (bool(_sg_textures(sg)), count[sg]))


def use_body_material(asset, signature, target_sg):
    """Asset dung chung texture voi than -> gan material than rig (chi phan mat dung texture do).
    Tra ve so shadingEngine da thay."""
    if not target_sg or not cmds.objExists(asset):
        return 0
    sig_sgs, sig_tex = signature
    shapes = cmds.listRelatives(asset, s=True, f=True, ni=True) or []
    names = set(x.split("|")[-1] for x in [asset] + shapes)
    done = 0
    for sg in _node_sgs(asset):
        if sg == target_sg:
            continue
        if sg not in sig_sgs and not (_sg_textures(sg) & sig_tex):
            continue
        members = [mem for mem in (cmds.sets(sg, q=True) or [])
                   if mem.split(".")[0].split("|")[-1] in names]
        if members:
            cmds.sets(members, e=True, forceElement=target_sg)
            done += 1
    return done


def show_textures_in_viewport():
    for p in cmds.getPanel(type="modelPanel") or []:
        try:
            cmds.modelEditor(p, e=True, displayAppearance="smoothShaded", displayTextures=True)
        except Exception:
            pass


def quad_merge(node, angle=30, dist=0.01):
    """
    OBJ từ Roblox: mỗi tam giác có đỉnh riêng (không dính nhau) nên Quadrangulate không ghép được.
    -> Merge Vertices TRƯỚC, rồi mới Quadrangulate. Nếu vẫn không ghép được tam giác nào
    (vì cạnh cứng / đường nối UV), thử lại không giữ cạnh cứng.
    """
    f0 = cmds.polyEvaluate(node, f=True)
    v0 = cmds.polyEvaluate(node, v=True)
    cmds.polyMergeVertex(node, d=dist, am=True, ch=False)
    v1 = cmds.polyEvaluate(node, v=True)
    cmds.polyQuad(node, a=angle, kgb=True, ktb=True, khe=True, ws=True, ch=False)
    f1 = cmds.polyEvaluate(node, f=True)
    if f1 == f0 and f0 > 1:
        cmds.polyQuad(node, a=angle, kgb=False, ktb=True, khe=False, ws=True, ch=False)
        f1 = cmds.polyEvaluate(node, f=True)
    cmds.polyMergeVertex(node, d=dist, am=True, ch=False)
    v2 = cmds.polyEvaluate(node, v=True)
    return "đỉnh %d→%d, mặt %d→%d" % (v0, v2, f0, f1)


def clean_cgab_callback():
    """Gỡ callback 'CgAbBlastPanelOptChangeCallback' (rác của tool playblast cũ) khỏi viewport và scriptNode."""
    n = 0
    for p in cmds.getPanel(type="modelPanel") or []:
        try:
            cb = cmds.modelEditor(p, q=True, editorChanged=True) or ""
            if "CgAbBlast" in cb:
                cmds.modelEditor(p, e=True, editorChanged="")
                n += 1
        except Exception:
            pass
    rx = re.compile(r'-editorChanged \\*"CgAbBlastPanelOptChangeCallback\\*" ')
    for sn in cmds.ls(type="script") or []:
        for attr in (".before", ".after"):
            try:
                v = cmds.getAttr(sn + attr) or ""
            except Exception:
                continue
            if "CgAbBlast" in v:
                cmds.setAttr(sn + attr, rx.sub("", v), type="string")
                n += 1
    return n


def export_fbx(node, path):
    if not cmds.pluginInfo("fbxmaya", q=True, loaded=True):
        cmds.loadPlugin("fbxmaya", quiet=True)
    cmds.select(node, r=True, hierarchy=True)      # group -> chon het mesh / group con ben trong
    mel.eval("FBXResetExport")
    mel.eval("FBXExportSmoothingGroups -v true")
    mel.eval("FBXExportInputConnections -v false")
    mel.eval("FBXExportIncludeChildren -v true")
    mel.eval('FBXExport -f "%s" -s' % path.replace("\\", "/"))


# =========================================================== UI helpers (khung hep cua MultiTool)
_C = {"neutral": (.31, .32, .34), "primary": (.20, .42, .64), "go": (.21, .47, .31),
      "warn": (.58, .40, .17), "danger": (.55, .21, .21)}
LABEL_W = 92

_PANEL_STYLE = """
QTableWidget, QPlainTextEdit { background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; }
QTableWidget { gridline-color: #333333; }
QTableWidget::item:selected { background: #3d6fa5; color: white; }
QHeaderView::section { background: #383838; color: #ccc; border: none; padding: 3px; }
QProgressBar { border: 1px solid #3c3c3c; border-radius: 3px; text-align: center;
               background: #1e1e1e; max-height: 14px; }
QProgressBar::chunk { background: #3d8f5f; }
"""


def _b(text, fn, color="neutral", h=28, tip="", icon=None, w=None):
    b = btn(text, _C[color], h, tip, icon=icon)
    if w:
        b.setFixedWidth(w)
    b.clicked.connect(lambda *_: fn())
    return b


def _sub(title, key, collapsed=True):
    """Muc con thu gon (nho trang thai dong/mo)."""
    s = CollapsibleSection(title, bg=(40, 40, 40), collapsed=collapsed, key=key)
    return s, s.content_lay


def _lab(text):
    lab = QtWidgets.QLabel(text)
    lab.setFixedWidth(LABEL_W)
    return lab


def path_row(parent_layout, label_text, value, on_change, folder=True, filt="Maya (*.ma *.mb)"):
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(4)
    edit = QtWidgets.QLineEdit(value)
    edit.setToolTip(label_text)

    def browse():
        if folder:
            p = QtWidgets.QFileDialog.getExistingDirectory(None, label_text, edit.text())
        else:
            p = QtWidgets.QFileDialog.getOpenFileName(None, label_text, edit.text(), filt)[0]
        if p:
            edit.setText(p)
    b = _b("", browse, w=30, h=24, tip="Browse", icon="folder")
    edit.textChanged.connect(on_change)
    row.addWidget(_lab(label_text))
    row.addWidget(edit, 1)
    row.addWidget(b)
    parent_layout.addLayout(row)
    return edit


def rect_row(parent_layout, label_text, values, on_change):
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(3)
    row.addWidget(_lab(label_text))
    boxes = []
    for i, cap in enumerate(["x", "y", "width", "height"]):
        sp = QtWidgets.QSpinBox()
        sp.setRange(0, 4096)
        sp.setValue(int(values[i]))
        sp.setToolTip(cap)
        sp.setMinimumWidth(52)
        sp.valueChanged.connect(lambda _=None: on_change([b.value() for b in boxes]))
        boxes.append(sp)
        row.addWidget(sp, 1)
    parent_layout.addLayout(row)
    return boxes


# =========================================================== Panel (tab Skin)
class SkinToolPanel(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(SkinToolPanel, self).__init__(parent)
        self.setStyleSheet(_PANEL_STYLE)
        self.s = load_settings()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        # log + progress tao truoc vi cac ham build co the ghi log
        self.logbox = QtWidgets.QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setFixedHeight(170)
        self.logbox.setStyleSheet("font-family:Consolas,monospace;font-size:11px;")
        self.progress = QtWidgets.QProgressBar()

        # Che do: chon 1 lan o day, ap dung cho ca Texture va Asset -> Rig
        mode_box = QtWidgets.QFrame()
        mode_box.setObjectName("skinModeBox")
        mode_box.setStyleSheet("QFrame#skinModeBox { background: #333a44; border: 1px solid #4a5a6e;"
                               " border-radius: 4px; }"
                               "QRadioButton { background: transparent; font-weight: bold; }"
                               "QLabel { background: transparent; }")
        ml = QtWidgets.QVBoxLayout(mode_box)
        ml.setContentsMargins(8, 6, 8, 6)
        ml.setSpacing(3)
        mr = QtWidgets.QHBoxLayout()
        self.rb_basic = QtWidgets.QRadioButton("Skin Basic")
        self.rb_outfits = QtWidgets.QRadioButton("Skin Outfits")
        self.rb_basic.setToolTip("Texture: to mau da o mat\nAsset -> Rig: moi skin 1 group Skin_Boy_1, Skin_Girl_1 ...")
        self.rb_outfits.setToolTip("Texture: xoa het mau da\nAsset -> Rig: asset de ngoai, khong group")
        (self.rb_basic if self.s.get("mode", "TH1") == "TH1" else self.rb_outfits).setChecked(True)
        self.rb_basic.toggled.connect(self._set_mode)
        mr.addWidget(QtWidgets.QLabel("Mode :"))
        mr.addWidget(self.rb_basic)
        mr.addWidget(self.rb_outfits)
        mr.addStretch()
        ml.addLayout(mr)
        self.lab_mode = QtWidgets.QLabel()
        self.lab_mode.setStyleSheet("color: #9aa8b8; font-style: italic;")
        self.lab_mode.setWordWrap(True)
        ml.addWidget(self.lab_mode)
        lay.addWidget(mode_box)
        # dong bo asset_mode voi mode (ban cu luu rieng 2 gia tri)
        self.s["asset_mode"] = "Skin" if self.s.get("mode", "TH1") == "TH1" else "Outfits"

        from .widgets import section
        g, gl = section("Texture", collapsed=False, icon="sec_mat", key="skin_tex")
        self.build_texture(gl)
        lay.addWidget(g)
        g, gl = section("Asset -> Rig", collapsed=False, icon="sec_process", key="skin_rig")
        self.build_rig(gl)
        lay.addWidget(g)

        lay.addWidget(self.progress)
        self._update_mode_hint()
        self.rb_basic.toggled.connect(self._update_mode_hint)
        self.sec_log, ll = _sub("Log", "skin_log", collapsed=True)
        ll.addWidget(self.logbox)
        lay.addWidget(self.sec_log)

    # ------------------------------------------------------------- misc
    def log(self, msg):
        if msg.lstrip().startswith("✘"):
            self._errs = getattr(self, "_errs", 0) + 1
        self.logbox.appendPlainText(msg)
        print("[SkinTool] " + msg)
        QtWidgets.QApplication.processEvents()

    def _done_popup(self, title, text, errs=0):
        """Popup ngan bao xong (co loi -> canh bao, xem Log)."""
        if errs:
            text += "\n%d lỗi - xem Log." % errs
            self.sec_log.toggle_btn.setChecked(True)
            QtWidgets.QMessageBox.warning(self, title, text)
        else:
            QtWidgets.QMessageBox.information(self, title, text)

    def set(self, key, val):
        self.s[key] = val
        save_settings(self.s)

    # ============================================================= TEXTURE
    def build_texture(self, lay):
        s = self.s
        self.e_tex_in = path_row(lay, "Texture in", s["tex_in"], lambda v: (self.set("tex_in", v), self.refresh_table()))
        self.e_face = path_row(lay, "Face folder", s["face_dir"], lambda v: (self.set("face_dir", v), self.refresh_table()))
        self.e_tex_out = path_row(lay, "Output", s["tex_out"], lambda v: self.set("tex_out", v))
        self.b_get_tex = _b("Get Skin Textures  (-> Skin_Boy_1.png ...)", self.collect_obj_textures,
                            "primary", 28,
                            "Lay texture skin trong thu muc 'Texture in' o tren:\n"
                            " - co file .obj + .mtl: dung OBJ de biet texture cua skin nao\n"
                            " - chi co anh: doc theo ten (Girl21_diff -> Girl_2), chi lay anh 2:1\n"
                            "Chep ra <Texture in>/Skin_Textures voi ten Skin_Boy_1.png ... roi dat lam 'Texture in'.",
                            icon="texture")
        lay.addWidget(self.b_get_tex)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(_lab("Name prefix"))
        self.e_tex_prefix = QtWidgets.QLineEdit(s["tex_prefix"])
        self.e_tex_prefix.setPlaceholderText("empty = Boy_1.png, Girl_1.png ...")
        self.e_tex_prefix.textChanged.connect(lambda v: (self.set("tex_prefix", v), self.update_out_names()))
        row.addWidget(self.e_tex_prefix, 1)
        lay.addLayout(row)


        # mau da: bam de mo bang pick mau
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(_lab("Skin color"))
        self.b_skin_color = QtWidgets.QPushButton()
        self.b_skin_color.setFixedHeight(26)
        self.b_skin_color.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.b_skin_color.setToolTip("Bam de chon mau da khac")
        self.b_skin_color.clicked.connect(self._pick_skin_color)
        row.addWidget(self.b_skin_color, 1)
        row.addWidget(_b("", self._reset_skin_color, h=26, w=30, icon="refresh",
                         tip="Tra ve mau da mac dinh (255, 204, 153)"))
        lay.addLayout(row)
        self._paint_swatch()
        row = QtWidgets.QHBoxLayout()
        row.addWidget(_lab("Tolerance"))
        self.sp_tol = QtWidgets.QSpinBox()
        self.sp_tol.setRange(1, 100)
        self.sp_tol.setSuffix(" %")
        self.sp_tol.setValue(s["tol_pct"])
        self.sp_tol.setFixedWidth(80)
        self.sp_tol.setToolTip("Giong Background Eraser cua Photoshop")
        self.sp_tol.valueChanged.connect(lambda v: self.set("tol_pct", v))
        row.addWidget(self.sp_tol)
        row.addStretch()
        self.cb_up = QtWidgets.QCheckBox("Sharpen x2 (Upscayl)")
        self.cb_up.setChecked(s["upscale"])
        self.cb_up.toggled.connect(lambda v: self.set("upscale", v))
        row.addWidget(self.cb_up)
        lay.addLayout(row)

        # vung (thu gon)
        sec, bl = _sub("Regions  (2048x1024 base, auto scaled)", "skin_regions")
        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(3)
        hdr.addSpacing(LABEL_W + 4)
        for cap in ("x", "y", "width", "height"):
            c = QtWidgets.QLabel(cap)
            c.setStyleSheet("color:#888;")
            c.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            hdr.addWidget(c, 1)
        bl.addLayout(hdr)
        rect_row(bl, "Face cell Boy", s["cell_Boy"], lambda v: self.set("cell_Boy", v))
        rect_row(bl, "Face paste Boy", s["face_Boy"], lambda v: self.set("face_Boy", v))
        rect_row(bl, "Face cell Girl", s["cell_Girl"], lambda v: self.set("cell_Girl", v))
        rect_row(bl, "Face paste Girl", s["face_Girl"], lambda v: self.set("face_Girl", v))
        rect_row(bl, "Erase area TH2", s["erase_region"], lambda v: self.set("erase_region", v))
        lay.addWidget(sec)

        # upscayl (thu gon)
        sec, bl = _sub("Upscayl settings", "skin_upscayl")
        if not s["upscayl_exe"]:
            s["upscayl_exe"] = find_upscayl()
        self.e_up = path_row(bl, "upscayl-bin", s["upscayl_exe"],
                             lambda v: (self.set("upscayl_exe", v), self.fill_models()), folder=False,
                             filt="upscayl-bin (*.exe)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(_lab("Model"))
        self.cmb_model = QtWidgets.QComboBox()
        self.cmb_model.currentTextChanged.connect(lambda v: v and self.set("upscayl_model", v))
        row.addWidget(self.cmb_model, 1)
        bl.addLayout(row)
        self.fill_models()
        lay.addWidget(sec)

        # bang file
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Texture", "Gender", "Type", "Face", "Output"])
        hv = QtWidgets.QHeaderView
        rm = getattr(hv, "ResizeMode", hv)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, rm.Stretch)
        for c, wd in ((1, 62), (2, 54), (3, 96), (4, 72)):
            hh.setSectionResizeMode(c, rm.Interactive)
            self.table.setColumnWidth(c, wd)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setFixedHeight(210)
        sb = getattr(QtWidgets.QAbstractItemView, "SelectionBehavior", QtWidgets.QAbstractItemView)
        self.table.setSelectionBehavior(sb.SelectRows)
        self.table.itemSelectionChanged.connect(self.update_preview)
        lay.addWidget(self.table)
        self.lab_tex_count = label("", color="#888")
        lay.addWidget(self.lab_tex_count)

        g = QtWidgets.QGridLayout()
        g.setSpacing(4)
        g.addWidget(_b("Refresh", self.refresh_table, h=26, icon="refresh"), 0, 0)
        g.addWidget(_b("Reset Type", self.reset_modes, h=26, tip="Loai cua moi dong = Mode o tren"), 0, 1)
        g.addWidget(_b("Faces in order", lambda: self.assign_faces("order"), h=26), 1, 0)
        g.addWidget(_b("Random faces", lambda: self.assign_faces("random"), h=26), 1, 1)
        g.addWidget(_b("All use face of selected row", lambda: self.assign_faces("same"), h=26), 2, 0, 1, 2)
        lay.addLayout(g)

        self.preview = QtWidgets.QLabel("Preview  (click a row)")
        self.preview.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(200)
        self.preview.setStyleSheet("background:#3a3a3a; border-radius:4px; color:#888;")
        lay.addWidget(self.preview)

        self.b_viewport = _b("Preview in Viewport  (rig + all assets)", self.preview_viewport, "primary", 30,
                             "Mo rig, dat toan bo asset cua skin dang chon len rig va ap texture da xu ly.\n"
                             "Scene duoc doi ten thanh file tam, khong ghi de file rig.", icon="camera")
        lay.addWidget(self.b_viewport)
        self.b_process = _b("Process All Textures", self.run_textures, "warn", 34, icon="export")
        lay.addWidget(self.b_process)
        self.refresh_table()

    def _paint_swatch(self):
        r, g, b = [int(v) for v in self.s["skin"]]
        dark = (r * 0.299 + g * 0.587 + b * 0.114) > 140
        self.b_skin_color.setText("RGB  %d, %d, %d" % (r, g, b))
        self.b_skin_color.setStyleSheet(
            "QPushButton { background: rgb(%d,%d,%d); color: %s; font-weight: bold;"
            " border: 1px solid #888; border-radius: 4px; }"
            "QPushButton:hover { border: 1px solid #fff; }" % (r, g, b, "#222" if dark else "#eee"))

    def _pick_skin_color(self):
        cur = QtGui.QColor(*[int(v) for v in self.s["skin"]])
        c = QtWidgets.QColorDialog.getColor(cur, self, "Skin color")
        if c.isValid():
            self.set("skin", [c.red(), c.green(), c.blue()])
            self._paint_swatch()
            self.update_preview()

    def _reset_skin_color(self):
        self.set("skin", list(DEFAULTS["skin"]))
        self._paint_swatch()
        self.update_preview()

    # ---- che do chung cho ca Texture va Asset -> Rig
    def _update_mode_hint(self, *_):
        if self.rb_basic.isChecked():
            self.lab_mode.setText("Texture: fill face cell with skin color\nRig: each skin -> group Skin_Boy_1, Skin_Girl_1 ...")
        else:
            self.lab_mode.setText("Texture: erase all skin color\nRig: assets outside, no group")

    def _set_mode(self, basic):
        self.s["mode"] = "TH1" if basic else "TH2"
        self.s["asset_mode"] = "Skin" if basic else "Outfits"
        save_settings(self.s)
        if hasattr(self, "table"):
            self.reset_modes()

    # ============================================================= ASSET -> RIG
    def build_rig(self, lay):
        s = self.s
        self.e_obj = path_row(lay, "OBJ folder", s["obj_dir"], lambda v: self.set("obj_dir", v))
        self.e_fbx = path_row(lay, "FBX output", s["fbx_out"], lambda v: self.set("fbx_out", v))
        self.e_rb = path_row(lay, "Rig Boy (.ma)", s["rig_Boy"], lambda v: self.set("rig_Boy", v), folder=False)
        self.e_rg = path_row(lay, "Rig Girl (.ma)", s["rig_Girl"], lambda v: self.set("rig_Girl", v), folder=False)

        # quy tac pivot (thu gon)
        sec, bl = _sub("Pivot rules  (prefix = bone)", "skin_pivot")
        bl.addWidget(label("Wrist = auto Wrist_L / Wrist_R", italic=True))
        self.t_map = QtWidgets.QPlainTextEdit(s["pivot_map"])
        self.t_map.setFixedHeight(110)
        self.t_map.textChanged.connect(lambda: self.set("pivot_map", self.t_map.toPlainText()))
        bl.addWidget(self.t_map)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(_lab("Head prefixes"))
        self.e_headpre = QtWidgets.QLineEdit(s["head_prefixes"])
        self.e_headpre.setToolTip("Tien to can theo DAU (con lai can theo THAN)")
        self.e_headpre.textChanged.connect(lambda v: self.set("head_prefixes", v))
        row.addWidget(self.e_headpre, 1)
        bl.addLayout(row)
        lay.addWidget(sec)

        # can chinh (thu gon)
        sec, bl = _sub("Calibration  (once per rig)", "skin_calib_v2", collapsed=False)
        bl.addWidget(label("1. Choose gender -> Open, pick a sample OBJ.\n"
                           "2. Move / rotate Y / scale uniformly ALIGN_HEAD and ALIGN_BODY to fit the rig.\n"
                           "3. Save.", italic=True))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        self.cmb_cal_g = QtWidgets.QComboBox()
        self.cmb_cal_g.addItems(["Boy", "Girl"])
        self.cmb_cal_g.setFixedWidth(64)
        row.addWidget(self.cmb_cal_g)
        row.addWidget(_b("Open", self.calib_open, "primary", 26, "Mo rig + OBJ mau de can chinh"), 1)
        row.addWidget(_b("Save", self.calib_save, "go", 26, "Luu can chinh"), 1)
        row.addWidget(_b("", self.calib_clear, "danger", 26, "Xoa can chinh", icon="delete", w=30))
        bl.addLayout(row)
        self.lab_cal = label("", color="#9fc59f")
        bl.addWidget(self.lab_cal)
        lay.addWidget(sec)
        self.update_calib_label()

        row = QtWidgets.QHBoxLayout()
        row.addWidget(_lab("Asset prefix"))
        self.e_asset_prefix = QtWidgets.QLineEdit(s["asset_prefix"])
        self.e_asset_prefix.setPlaceholderText("empty = Hair_Boy_1, Head_Boy_1_2 ...")
        self.e_asset_prefix.textChanged.connect(lambda v: self.set("asset_prefix", v))
        row.addWidget(self.e_asset_prefix, 1)
        lay.addLayout(row)
        self.cb_check = QtWidgets.QCheckBox("Save Boy.ma / Girl.ma (all assets + rig)")
        self.cb_check.setChecked(s["save_check"])
        self.cb_check.toggled.connect(lambda v: self.set("save_check", v))
        lay.addWidget(self.cb_check)
        self.cb_fbx = QtWidgets.QCheckBox("Export one FBX per asset")
        self.cb_fbx.setChecked(s["export_fbx"])
        self.cb_fbx.toggled.connect(lambda v: self.set("export_fbx", v))
        lay.addWidget(self.cb_fbx)
        lay.addWidget(label("Each asset: Freeze -> Merge Vertices (0.01) -> Quad (30 deg) -> "
                            "Delete History -> pivot to bone", italic=True))
        lay.addWidget(_b("Test on Selected  (Freeze + Merge + Quad + History)", self.quad_selected, h=28,
                         icon="quad"))
        lay.addWidget(_b("Run:  OBJ -> Rig -> Pivot -> FBX", self.run_rig, "warn", 34, icon="export"))

    def update_calib_label(self):
        c = self.s.get("calib", {})
        self.lab_cal.setText("Calibrated: " + (", ".join(sorted(c.keys())) or "none (auto estimate)"))

    def fill_models(self):
        exe = self.s.get("upscayl_exe", "")
        self.cmb_model.blockSignals(True)
        self.cmb_model.clear()
        models = list_upscayl_models(exe)
        self.cmb_model.addItems(models)
        cur = self.s.get("upscayl_model", "")
        if cur in models:
            self.cmb_model.setCurrentText(cur)
        elif models:
            pick = next((m for m in models if "standard" in m), models[0])
            self.cmb_model.setCurrentText(pick)
            self.s["upscayl_model"] = pick
        self.cmb_model.blockSignals(False)

    def faces(self):
        d = self.s["face_dir"]
        if not d or not os.path.isdir(d):
            return []
        return sorted(f for f in os.listdir(d) if f.lower().endswith(IMG_EXT))

    def refresh_table(self):
        d = self.s["tex_in"]
        imgs = sorted((f for f in os.listdir(d) if f.lower().endswith(IMG_EXT)), key=natural_key) \
            if d and os.path.isdir(d) else []
        prefixes = self.prefixes()
        files = [f for f in imgs if is_skin_texture(os.path.join(d, f), prefixes)]
        if hasattr(self, "lab_tex_count"):
            hidden = len(imgs) - len(files)
            self.lab_tex_count.setText("%d skin texture%s" % (
                len(files), ("   (%d other images hidden: accessories / face / not 2:1)" % hidden) if hidden else ""))
        faces = ["(không dán)"] + self.faces()
        self.table.setRowCount(len(files))
        for r, f in enumerate(files):
            self.table.setItem(r, 0, QtWidgets.QTableWidgetItem(f))
            g = QtWidgets.QComboBox()
            g.addItems(["Boy", "Girl"])
            g.setCurrentText(gender_from_name(f))
            self.table.setCellWidget(r, 1, g)
            m = QtWidgets.QComboBox()
            m.addItem("Basic", "TH1")
            m.addItem("Outfits", "TH2")
            m.setCurrentIndex(max(0, m.findData(self.s["mode"])))
            self.table.setCellWidget(r, 2, m)
            fc = self._face_combo(faces)
            if len(faces) > 1:
                fc.setCurrentIndex(1 + r % (len(faces) - 1))
            fc.currentIndexChanged.connect(self.update_preview)
            m.currentIndexChanged.connect(self.update_preview)
            g.currentIndexChanged.connect(self.update_preview)
            g.currentIndexChanged.connect(self.update_out_names)
            self.table.setCellWidget(r, 3, fc)
            self.table.setItem(r, 4, QtWidgets.QTableWidgetItem(""))
        self.update_out_names()

    def update_out_names(self):
        """Tên ảnh xuất: <tiền tố>Boy_1, Boy_2 ... / <tiền tố>Girl_1 ...
        File đã đặt tên Skin_Boy_3.png -> giữ đúng số 3 (khớp skin trong OBJ);
        file tên khác -> đánh số tiếp theo thứ tự trong bảng."""
        if not hasattr(self, "table"):
            return
        pre = self.s.get("tex_prefix", "")
        rows, used = [], {"Boy": set(), "Girl": set()}
        for r in range(self.table.rowCount()):
            w = self.table.cellWidget(r, 1)
            it = self.table.item(r, 4)
            src = self.table.item(r, 0)
            if not w or not it or not src:
                continue
            g = w.currentText()
            n = skin_number_from_tex(src.text(), g)
            if n is not None:
                used[g].add(n)
            rows.append((it, g, n))
        nxt = {"Boy": 1, "Girl": 1}
        for it, g, n in rows:
            if n is None:
                while nxt[g] in used[g]:
                    nxt[g] += 1
                n = nxt[g]
                used[g].add(n)
            it.setText("%s%s_%d" % (pre, g, n))

    def assign_faces(self, how):
        n = self.table.rowCount()
        faces = self.faces()
        if not faces or not n:
            return
        if how == "same":
            r = self.table.currentRow()
            if r < 0:
                return
            idx = self.table.cellWidget(r, 3).currentIndex()
        for r in range(n):
            cb = self.table.cellWidget(r, 3)
            if how == "order":
                cb.setCurrentIndex(1 + r % len(faces))
            elif how == "random":
                cb.setCurrentIndex(random.randint(1, len(faces)))
            else:
                cb.setCurrentIndex(idx)

    def reset_modes(self):
        for r in range(self.table.rowCount()):
            cb = self.table.cellWidget(r, 2)
            cb.setCurrentIndex(max(0, cb.findData(self.s["mode"])))

    def _face_combo(self, faces):
        """O Face: chon trong danh sach HOAC go ten file face (goi y khop 1 phan, khong phan biet hoa thuong)."""
        fc = QtWidgets.QComboBox()
        fc.addItems(faces)
        fc.setEditable(True)
        pol = getattr(QtWidgets.QComboBox, "InsertPolicy", QtWidgets.QComboBox)
        fc.setInsertPolicy(pol.NoInsert)
        comp = fc.completer()
        if comp is not None:
            comp.setFilterMode(QtCore.Qt.MatchFlag.MatchContains)
            comp.setCaseSensitivity(QtCore.Qt.CaseSensitivity.CaseInsensitive)
            mode = getattr(QtWidgets.QCompleter, "CompletionMode", QtWidgets.QCompleter)
            comp.setCompletionMode(mode.PopupCompletion)
        fc.setToolTip("Go ten texture face (vd: 16 hoac 16_diff.png) hoac chon trong danh sach")
        le = fc.lineEdit()
        le.editingFinished.connect(lambda c=fc: self._on_face_typed(c))
        return fc

    def _resolve_face(self, text, items):
        """Ten go vao -> ten file face trong danh sach (None neu khong doan duoc)."""
        t = (text or "").strip()
        if not t or t.startswith("("):
            return None
        low = [i.lower() for i in items]
        tl = t.lower()
        if tl in low:                                        # dung ten
            return items[low.index(tl)]
        same_stem = [i for i in items if os.path.splitext(i)[0].lower() == tl]
        if len(same_stem) == 1:                              # go thieu duoi .png
            return same_stem[0]
        starts = [i for i in items if i.lower().startswith(tl)]
        if len(starts) == 1:                                 # go dau ten: 16 -> 16_diff.png
            return starts[0]
        has = [i for i in items if tl in i.lower()]
        if len(has) == 1:
            return has[0]
        return None

    def _on_face_typed(self, fc):
        items = [fc.itemText(i) for i in range(fc.count())]
        text = fc.currentText()
        if text.strip().startswith("(") or not text.strip():
            fc.setCurrentIndex(0)
            return
        name = self._resolve_face(text, items[1:])
        if name:
            fc.setCurrentIndex(items.index(name))
            fc.setEditText(name)
        else:
            self.log("⚠ Face '%s' khong co trong thu muc face (hoac khop nhieu file) - giu face cu" % text)
            idx = fc.currentIndex()
            fc.setEditText(fc.itemText(idx if idx >= 0 else 0))
        self.update_preview()

    def row_job(self, r):
        f = self.table.item(r, 0).text()
        g = self.table.cellWidget(r, 1).currentText()
        mode = self.table.cellWidget(r, 2).currentData() or self.s["mode"]
        cb = self.table.cellWidget(r, 3)
        items = [cb.itemText(i) for i in range(1, cb.count())]
        fc = self._resolve_face(cb.currentText(), items)
        face = os.path.join(self.s["face_dir"], fc) if fc else None
        return f, g, mode, face

    def process_one(self, path, gender, mode, face_path, upscale):
        s = self.s
        src = load_rgba(path)
        face = load_rgba(face_path) if face_path else None
        return core.process(src, mode, tuple(s["skin"]), s["tol_pct"], s["cell_" + gender], s["face_" + gender],
                            face=face, upscale=upscale, resize=qt_resize,
                            skin_cells=[],  # góc dưới phải luôn giữ nguyên bản gốc
                            erase_region=s["erase_region"])

    def update_preview(self):
        r = self.table.currentRow()
        if r < 0:
            return
        if np is None:
            self.preview.setText("Can numpy de xem truoc\n(bam Process de cai)")
            return
        try:
            f, g, mode, face = self.row_job(r)
            out = self.process_one(os.path.join(self.s["tex_in"], f), g, mode, face, None)
            img = to_qimage(out)
            canvas = QtGui.QImage(img.size(), QtGui.QImage.Format.Format_ARGB32)
            canvas.fill(QtGui.QColor(70, 70, 70))
            p = QtGui.QPainter(canvas)
            p.drawImage(0, 0, img)
            p.end()
            pm = QtGui.QPixmap.fromImage(canvas).scaled(self.preview.width(), self.preview.height(),
                                                       QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                                       QtCore.Qt.TransformationMode.SmoothTransformation)
            self.preview.setPixmap(pm)
        except Exception as e:
            self.preview.setText("Lỗi xem trước:\n%s" % e)

    def run_textures(self):
        if not _need_np():
            self.log("Thiếu numpy - không xử lý được texture.")
            return
        s = self.s
        out_dir = s["tex_out"]
        if not out_dir:
            self.log("Chọn thư mục xuất trước.")
            return
        same = lambda x, y: os.path.normcase(os.path.abspath(x)) == os.path.normcase(os.path.abspath(y))
        if s["tex_in"] and same(out_dir, s["tex_in"]):
            # Output trung Texture in -> ghi de anh goc (lan sau bi lam net / phong to them lan nua)
            alt = os.path.join(s["tex_in"], "Processed")
            yes = getattr(QtWidgets.QMessageBox, "StandardButton", QtWidgets.QMessageBox).Yes
            if QtWidgets.QMessageBox.question(
                    self, "Process Textures",
                    "Output đang trùng thư mục Texture in → ảnh gốc sẽ bị ghi đè "
                    "(lần sau bị làm nét x2 thêm lần nữa).\n\nXuất vào thư mục con:\n%s ?" % alt) != yes:
                self.log("Đã huỷ: chọn thư mục Output khác Texture in.")
                return
            out_dir = alt
            self.e_tex_out.setText(alt.replace("\\", "/"))
        os.makedirs(out_dir, exist_ok=True)
        up = None
        if s["upscale"]:
            if not os.path.isfile(s["upscayl_exe"]):
                self.log("Không thấy upscayl-bin.exe - chọn đường dẫn hoặc tắt làm nét.")
                return
            up = make_upscaler(s["upscayl_exe"], s["upscayl_model"])
        n = self.table.rowCount()
        self.progress.setRange(0, n)
        ok = 0
        for r in range(n):
            f, g, mode, face = self.row_job(r)
            try:
                out = self.process_one(os.path.join(s["tex_in"], f), g, mode, face, up)
                name = (self.table.item(r, 4).text().strip() if self.table.item(r, 4) else "") or os.path.splitext(f)[0]
                dst = os.path.join(out_dir, name + ".png")
                save_rgba(out, dst)
                ok += 1
                self.log("✔ %s -> %s.png  [%s, %s, face: %s]  %dx%d" % (f, name, g, mode, os.path.basename(face) if face else "-",
                                                              out.shape[1], out.shape[0]))
            except Exception as e:
                self.log("✘ %s: %s" % (f, e))
            self.progress.setValue(r + 1)
        self.log("XONG texture: %d/%d file -> %s" % (ok, n, out_dir))
        self._done_popup("Process Textures", "Xong %d/%d texture.\n→ %s" % (ok, n, out_dir), n - ok)

    # -------------------------------------------------------------- texture tu OBJ
    def collect_obj_textures(self):
        """Lay texture skin tu thu muc 'Texture in' -> <thu muc>/Skin_Textures/Skin_Boy_1.png ...
        Co .obj + .mtl trong thu muc: dung OBJ de biet texture nao cua skin nao (chinh xac nhat).
        Khong co OBJ: doc ten file (Girl21_diff -> Girl_2), chi lay anh skin 2:1."""
        d = self.s.get("tex_in", "")
        if not d or not os.path.isdir(d):
            self.log("✘ Chua chon 'Texture in'.")
            return
        if os.path.basename(os.path.normpath(d)).lower() == "skin_textures":
            d = os.path.dirname(os.path.normpath(d))          # dang o thu muc ket qua -> lay lai tu goc
        prefixes = self.prefixes()
        found = {}                                             # skin -> (texture, nguon)
        objs = sorted((x for x in os.listdir(d) if x.lower().endswith(".obj")), key=natural_key)
        for f in objs:
            try:
                for skin, tex in obj_skin_textures(os.path.join(d, f), prefixes).items():
                    if skin in found:
                        self.log("⚠ %s co trong nhieu OBJ - dung ban trong %s" % (skin, found[skin][1]))
                        continue
                    found[skin] = (tex, f)
            except Exception as e:
                self.log("✘ %s: %s" % (f, e))
        # anh chua duoc OBJ nao nhan -> doc theo ten file
        taken = set(os.path.normcase(os.path.normpath(t)) for t, _ in found.values())
        for f in sorted((x for x in os.listdir(d) if x.lower().endswith(IMG_EXT)), key=natural_key):
            path = os.path.join(d, f)
            if os.path.normcase(os.path.normpath(path)) in taken or not is_skin_texture(path, prefixes):
                continue
            g = gender_from_name(f)
            n = skin_number_from_tex(f, g)
            if n is None:
                continue
            skin = "%s_%d" % (g, n)
            if skin not in found:
                found[skin] = (path, "ten file")
        if not found:
            self.log("✘ Khong tim thay texture skin nao trong %s (can anh 2:1 ten kieu Girl21_diff.png, "
                     "hoac file .obj + .mtl di kem)." % d)
            return
        out = os.path.join(d, "Skin_Textures")
        os.makedirs(out, exist_ok=True)
        for skin in sorted(found, key=natural_key):
            tex, src = found[skin]
            ext = os.path.splitext(tex)[1].lower() or ".png"
            dst = os.path.join(out, "Skin_%s%s" % (skin, ext))
            shutil.copy2(tex, dst)
            self.log("✔ %s  <-  %s  (%s)" % (os.path.basename(dst), os.path.basename(tex), src))
        self.e_tex_in.setText(out.replace("\\", "/"))   # -> set tex_in + refresh bang
        self.log("XONG: %d texture -> %s" % (len(found), out))
        self.sec_log.toggle_btn.setChecked(True)

    # -------------------------------------------------------------- preview viewport
    def _row_skin(self, r):
        """Ten skin cua 1 dong (Boy_1...) = ten xuat bo tien to."""
        it = self.table.item(r, 4)
        name = it.text().strip() if it else ""
        pre = self.s.get("tex_prefix", "")
        if pre and name.startswith(pre):
            name = name[len(pre):]
        return name

    def _find_obj_for_skin(self, skin, prefixes):
        d = self.s.get("obj_dir", "")
        if not d or not os.path.isdir(d):
            return None
        for f in sorted(x for x in os.listdir(d) if x.lower().endswith(".obj")):
            acc, body, _ = classify_obj_nodes(obj_object_names(os.path.join(d, f)), prefixes)
            if skin in acc or skin in body:
                return os.path.join(d, f)
        return None

    def preview_viewport(self):
        r = self.table.currentRow()
        if r < 0:
            self.log("Chon 1 dong texture trong bang truoc.")
            return
        f, g, mode, face = self.row_job(r)
        skin = self._row_skin(r)
        if not os.path.isfile(self.s.get("rig_" + g, "")):
            self.log("✘ Chua chon file Rig %s (muc Asset -> Rig)." % g)
            return
        prefixes = self.prefixes()
        obj = self._find_obj_for_skin(skin, prefixes)
        if not obj:
            self.log("⚠ Khong tim thay OBJ chua skin %s trong thu muc OBJ -> chi xem texture tren rig." % skin)
        if cmds.file(q=True, modified=True):
            yes = getattr(QtWidgets.QMessageBox, "StandardButton", QtWidgets.QMessageBox).Yes
            if QtWidgets.QMessageBox.question(self, TOOL_TITLE,
                                              "Scene hien tai chua luu se bi dong de mo rig. Tiep tuc?") != yes:
                return
        cmds.waitCursor(state=True)
        try:
            self.open_rig(g)
            # doi ten scene -> file tam, Ctrl+S khong ghi de rig
            cmds.file(rename=os.path.join(tempfile.gettempdir(), "SkinPreview_%s.ma" % skin).replace("\\", "/"))

            # texture da xu ly (khong lam net cho nhanh)
            if _need_np():
                out = self.process_one(os.path.join(self.s["tex_in"], f), g, mode, face, None)
                tex = os.path.join(tempfile.gettempdir(), "SkinPreview_%s.png" % skin)
                save_rgba(out, tex)
                body = rig_body_meshes()
                if body:
                    self.log("Texture: %s (%s)" % (os.path.basename(tex), apply_preview_texture(body, tex)))
                else:
                    self.log("⚠ Khong thay mesh than (skinCluster) trong rig de ap texture.")

            n = 0
            if obj:
                n = self._place_preview_assets(obj, skin, g, prefixes)
            show_textures_in_viewport()
            grp = "PREVIEW_Skin_" + skin
            targets = ([grp] if cmds.objExists(grp) else []) + rig_body_meshes()
            if targets:
                cmds.select(targets, r=True)
                for p in cmds.getPanel(type="modelPanel") or []:
                    try:
                        cmds.viewFit(cmds.modelPanel(p, q=True, camera=True), animate=False)
                    except Exception:
                        pass
                if cmds.objExists(grp):
                    cmds.select(grp, r=True)
                else:
                    cmds.select(cl=True)
            self.log("✔ Preview %s: %d asset tu %s" % (skin, n, os.path.basename(obj) if obj else "-"))
        except Exception as e:
            self.log("✘ Preview loi: %s" % e)
            raise
        finally:
            cmds.waitCursor(state=False)

    def _place_preview_assets(self, obj, skin, g, prefixes):
        """Dat toan bo asset cua 1 skin len rig dang mo (nhanh: khong Quad/Merge, khong export)."""
        nodes = import_obj(obj, "PRV")
        acc, body, _ = classify_obj_nodes(nodes, prefixes)
        items = acc.get(skin, [])
        res = anchors_for_skin(body.get(skin, []))
        if not res:
            for nd in nodes:
                if cmds.objExists(nd):
                    cmds.delete(nd)
            raise RuntimeError("khong thay than Roblox (Head/Torso) cua %s trong OBJ" % skin)
        ha, ba, th, hh, torso, head = res
        body_sig = body_signature(body.get(skin, []))
        body_sg = rig_body_sg()
        cal = self.s.get("calib", {}).get(g)
        if not cal:
            cal = auto_calib(th, hh)
            self.log("⚠ Rig %s chua can chinh - dung uoc luong tu dong" % g)
        hp = self.head_prefixes()
        prefix = self.s.get("asset_prefix", "")
        grp = cmds.group(em=True, w=True, n="PREVIEW_Skin_" + skin)
        used = set()
        for nd, pre, idx in items:
            region = "head" if pre in hp else "body"
            tmp = apply_region([nd], ha if region == "head" else ba, cal[region], "TMP_PREVIEW")
            child = cmds.listRelatives(tmp, c=True, f=True)[0]
            child = cmds.parent(child, grp)[0]
            cmds.delete(tmp)
            child = cmds.rename(child, prefix + final_name(pre, skin, idx))
            if use_body_material(child, body_sig, body_sg):
                self.log("  %s: dung chung texture voi than -> material than rig" % child)
            used.add(cmds.ls(child, l=True)[0])
        for nd in nodes:            # xoa than Roblox + skin khac
            if cmds.objExists(nd) and cmds.ls(nd, l=True)[0] not in used:
                cmds.delete(nd)
        if cmds.namespace(exists="PRV"):
            try:
                cmds.namespace(removeNamespace="PRV", mergeNamespaceWithRoot=True)
            except Exception:
                pass
        return len(items)

    def quad_selected(self):
        sel = cmds.ls(sl=True, type="transform", l=True) or []
        if not sel:
            self.log("Chọn mesh trước.")
            return
        for n in sel:
            if not cmds.listRelatives(n, s=True, type="mesh"):
                continue
            try:
                piv = cmds.xform(n, q=True, ws=True, rp=True)
                cmds.makeIdentity(n, apply=True, t=True, r=True, s=True, n=False)
                info = quad_merge(n)
                cmds.delete(n, ch=True)
                cmds.xform(n, ws=True, piv=piv)
                self.log("✔ %s: %s" % (short(n), info))
            except Exception as e:
                self.log("✘ %s: %s" % (short(n), e))

    def prefixes(self):
        return list(parse_pivot_map(self.s["pivot_map"]).keys())

    def head_prefixes(self):
        return [p.strip() for p in self.s["head_prefixes"].split(",") if p.strip()]

    def open_rig(self, gender):
        path = self.s["rig_" + gender]
        if not os.path.isfile(path):
            raise RuntimeError("Chưa chọn file rig %s" % gender)
        # File rig có "requires" plugin cũ (mtoa, vray, Turtle...) không cài trên máy -> Maya báo
        # lỗi và cmds.file ném RuntimeError dù scene vẫn mở được. Bỏ qua lỗi đó, rồi kiểm tra
        # xem rig đã vào scene chưa.
        try:
            cmds.file(path, open=True, force=True, prompt=False, ignoreVersion=True,
                      executeScriptNodes=False)
        except RuntimeError as e:
            print("[SkinTool] Cảnh báo khi mở rig (bỏ qua): %s" % str(e).splitlines()[0])
        clean_cgab_callback()
        if not cmds.ls("Root_M", type="joint") and not cmds.ls("*:Root_M", type="joint"):
            raise RuntimeError("Mở rig %s không được (không thấy xương Root_M)" % path)

    def pick_obj(self):
        p = QtWidgets.QFileDialog.getOpenFileName(self, "Chọn OBJ mẫu", self.s["obj_dir"], "OBJ (*.obj)")[0]
        return p

    # -------------------------------------------------------------- calibration
    def calib_open(self):
        g = self.cmb_cal_g.currentText()
        obj = self.pick_obj()
        if not obj:
            return
        if cmds.file(q=True, modified=True):
            r = QtWidgets.QMessageBox.question(self, TOOL_TITLE, "Scene hiện tại chưa lưu. Vẫn mở rig?")
            if r != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        try:
            self.open_rig(g)
            nodes = import_obj(obj, "CAL")
            acc, body, unknown = classify_obj_nodes(nodes, self.prefixes())
            skins = [k for k in body if k.lower().startswith(g.lower())] or list(body.keys())
            if not skins:
                self.log("✘ Không nhận ra skin nào trong OBJ. Mesh có trong file: %s"
                         % ", ".join(short(n) for n in nodes[:15]))
                return
            skin = skins[0]
            res = anchors_for_skin(body[skin])
            if not res:
                self.log("✘ Không tìm được Head/Torso của %s để làm mốc" % skin)
                return
            ha, ba, th, hh, torso, head = res
            cal = self.s.get("calib", {}).get(g) or auto_calib(th, hh)
            hp = self.head_prefixes()
            items = acc.get(skin, [])
            head_nodes = [head] + [n for n, p, _ in items if p in hp]
            body_nodes = [n for n in body[skin] if n != head] + [n for n, p, _ in items if p not in hp]
            for n in nodes:
                if n not in head_nodes and n not in body_nodes and cmds.objExists(n):
                    cmds.delete(n)
            apply_region(head_nodes, ha, cal["head"], "ALIGN_HEAD")
            apply_region(body_nodes, ba, cal["body"], "ALIGN_BODY")
            if not items:
                self.log("⚠ %s không có phụ kiện nào nhận ra được (chạy lại plugin SkinPrep bản mới trước khi export)" % skin)
            cmds.select("ALIGN_HEAD")
            self.log("Căn chỉnh %s bằng skin %s. Chỉnh 2 group ALIGN_HEAD / ALIGN_BODY rồi bấm 'Lưu căn chỉnh'." % (g, skin))
        except Exception as e:
            self.log("✘ Lỗi: %s" % e)
            raise

    def calib_save(self):
        g = self.cmb_cal_g.currentText()
        if not (cmds.objExists("ALIGN_HEAD") and cmds.objExists("ALIGN_BODY")):
            self.log("✘ Không thấy ALIGN_HEAD / ALIGN_BODY trong scene")
            return
        for grp in ("ALIGN_HEAD", "ALIGN_BODY"):
            sc = cmds.getAttr(grp + ".s")[0]
            if abs(sc[0] - sc[1]) > 1e-4 or abs(sc[0] - sc[2]) > 1e-4:
                self.log("⚠ %s scale không đều %s - dùng scale X" % (grp, sc))
        c = self.s.setdefault("calib", {})
        c[g] = {"head": read_region("ALIGN_HEAD"), "body": read_region("ALIGN_BODY")}
        save_settings(self.s)
        self.update_calib_label()
        self.log("✔ Đã lưu căn chỉnh %s: %s" % (g, json.dumps(c[g])))

    def calib_clear(self):
        g = self.cmb_cal_g.currentText()
        self.s.get("calib", {}).pop(g, None)
        save_settings(self.s)
        self.update_calib_label()
        self.log("Đã xoá căn chỉnh %s" % g)

    # -------------------------------------------------------------- batch
    def run_rig(self):
        self._errs = 0
        grand = 0
        s = self.s
        objs = sorted(f for f in os.listdir(s["obj_dir"]) if f.lower().endswith(".obj")) if os.path.isdir(s["obj_dir"]) else []
        if not objs:
            self.log("✘ Không có file OBJ trong thư mục")
            return
        if not s["fbx_out"]:
            self.log("✘ Chọn thư mục xuất FBX")
            return
        if cmds.file(q=True, modified=True):
            r = QtWidgets.QMessageBox.question(self, TOOL_TITLE, "Scene hiện tại chưa lưu sẽ bị đóng. Tiếp tục?")
            if r != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        pmap = parse_pivot_map(s["pivot_map"])
        prefixes = list(pmap.keys())
        hp = self.head_prefixes()

        # B1: quét xem mỗi OBJ có skin nào
        jobs = []  # (obj, skin, gender)
        for f in objs:
            cmds.file(new=True, force=True)
            nodes = import_obj(os.path.join(s["obj_dir"], f), "SCAN")
            acc, body, unknown = classify_obj_nodes(nodes, prefixes)
            if not acc:
                self.log("⚠ %s: không nhận ra phụ kiện nào. Hãy chạy plugin SkinPrep bản mới rồi export lại."
                         " Mesh có trong file: %s" % (f, ", ".join(short(n) for n in nodes[:12])))
            for skin in sorted(acc):
                if skin not in body:
                    self.log("⚠ %s: không thấy thân của %s" % (f, skin))
                    continue
                jobs.append((f, skin, "Girl" if skin.lower().startswith("girl") else "Boy"))
        if not jobs:
            self.log("XONG Asset → Rig: 0 skin")
            self._done_popup("Asset → Rig", "Không có skin nào để chạy.", self._errs)
            return
        self.progress.setRange(0, len(jobs))
        done = 0
        for g in ("Boy", "Girl"):
            gjobs = [j for j in jobs if j[2] == g]
            if not gjobs:
                continue
            try:
                self.open_rig(g)
            except Exception as e:
                self.log("✘ %s: %s" % (g, e))
                done += len(gjobs)
                continue
            self._skin_groups = {}
            by_obj = {}
            for f, skin, _ in gjobs:
                by_obj.setdefault(f, []).append(skin)
            total = 0
            for i, (f, skins) in enumerate(sorted(by_obj.items())):
                try:
                    nodes = import_obj(os.path.join(s["obj_dir"], f), "IMP%d" % i)
                    acc, body, unknown = classify_obj_nodes(nodes, prefixes)
                    used = set()
                    for skin in skins:
                        try:
                            total += self.place_skin(skin, g, acc.get(skin, []), body.get(skin, []), pmap, hp, used)
                        except Exception as e:
                            self.log("✘ %s / %s: %s" % (f, skin, e))
                        done += 1
                        self.progress.setValue(done)
                    for n in nodes:  # xoá thân Roblox + phần không dùng
                        if n not in used and cmds.objExists(n):
                            cmds.delete(n)
                except Exception as e:
                    self.log("✘ %s: %s" % (f, e))
            for ns in cmds.namespaceInfo(":", lon=True) or []:
                if ns.startswith("IMP") and cmds.namespace(exists=ns):
                    try:
                        cmds.namespace(removeNamespace=ns, mergeNamespaceWithRoot=True)
                    except Exception:
                        pass
            grand += total
            if s["save_check"]:
                os.makedirs(s["fbx_out"], exist_ok=True)
                path = os.path.join(s["fbx_out"], "%s.ma" % g).replace("\\", "/")
                cmds.file(rename=path)
                cmds.file(save=True, type="mayaAscii", force=True)
                self.log("[Saved] %s: %d asset → %s" % (g, total, path))
        self.log("XONG Asset → Rig: %d skin" % len(jobs))
        msg = "Xong %d skin, %d asset." % (len(jobs), grand)
        if s["export_fbx"]:
            msg += "\nFBX → %s" % s["fbx_out"]
        if s["save_check"]:
            msg += "\nĐã lưu Boy.ma / Girl.ma"
        self._done_popup("Asset → Rig", msg, self._errs)

    def place_skin(self, skin, g, items, body_nodes, pmap, hp, used):
        """Đặt phụ kiện của 1 skin lên rig đang mở. Trả về số asset."""
        s = self.s
        body_sig = body_signature(body_nodes)
        body_sg = rig_body_sg()
        res = anchors_for_skin(body_nodes)
        if not res:
            raise RuntimeError("không thấy thân Roblox (Head/Torso) làm mốc")
        ha, ba, th, hh, torso, head = res
        cal = s.get("calib", {}).get(g)
        if not cal:
            cal = auto_calib(th, hh)
            self.log("⚠ %s: chưa căn chỉnh rig %s - dùng ước lượng tự động" % (skin, g))
        mode = s.get("asset_mode", "Skin")
        prefix = s.get("asset_prefix", "")
        fbx_dir = os.path.join(s["fbx_out"], "FBX_" + g)
        if s["export_fbx"]:
            os.makedirs(fbx_dir, exist_ok=True)
        grp_skin = None
        if mode == "Skin":
            grp_skin = self._skin_groups.get(skin)
            if not grp_skin or not cmds.objExists(grp_skin):
                grp_name = skin if skin.startswith("Skin_") else "Skin_" + skin   # Skin_Boy_1, Skin_Girl_1
                grp_skin = cmds.ls(cmds.group(em=True, w=True, n=":" + grp_name), l=True)[0]
                self._skin_groups[skin] = grp_skin
                if short(grp_skin) != grp_name:
                    self.log("  ⚠ tên %s đã có trong file rig → group đặt là %s" % (grp_name, short(grp_skin)))
        root_x = (joint_pos("Root_M") or [0, 0, 0])[0]
        for n, pre, idx in items:
            final = prefix + final_name(pre, skin, idx)
            region = "head" if pre in hp else "body"
            anchor = ha if region == "head" else ba
            grp = apply_region([n], anchor, cal[region], "TMP_ALIGN")
            child = cmds.listRelatives(grp, c=True, f=True)[0]
            child = cmds.parent(child, w=True)[0]
            cmds.delete(grp)
            # Freeze -> Quad -> Merge -> Delete history
            cmds.makeIdentity(child, apply=True, t=True, r=True, s=True, n=False)
            try:
                self.log("  %s: %s" % (final, quad_merge(child)))
            except Exception as e:
                self.log("  ⚠ Quad/Merge lỗi %s: %s" % (final, e))
            cmds.delete(child, ch=True)
            # pivot theo xương
            jn = pmap.get(pre, "Root_M")
            if jn == "Wrist":
                jn = "Wrist_L" if center(child)[0] > root_x else "Wrist_R"
            jp = joint_pos(jn)
            if jp:
                cmds.xform(child, ws=True, piv=jp)
            else:
                self.log("  ⚠ không thấy xương %s cho %s" % (jn, final))
            if cmds.objExists("|" + final):
                self.log("  ⚠ trùng tên %s - Maya sẽ thêm số" % final)
            child = cmds.rename(child, ":" + final)
            if use_body_material(child, body_sig, body_sg):
                self.log("  %s: dùng chung texture với thân → material thân rig (%s)" % (child, body_sg))
            if s["export_fbx"]:
                export_fbx(child, os.path.join(fbx_dir, child + ".fbx"))
            if grp_skin:
                child = cmds.parent(child, grp_skin)[0]
            used.add(cmds.ls(child, l=True)[0])
            self.log("  ✔ %s → pivot %s" % (child, jn))
        self.log("✔ %s: %d asset" % (skin, len(items)))
        return len(items)
