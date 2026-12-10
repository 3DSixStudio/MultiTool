# -*- coding: utf-8 -*-
"""Skin Anim Export (tab Anim) - thay Game Exporter.

Quan ly Animation Clip ngay trong tool, export hang loat cho tung skin (group Skin_*).
Den skin nao thi doi texture cua Body sang texture cua skin do, chon xuong trong
DeformationSystem + mesh Body + group Skin, roi xuat moi clip ra 1 file FBX.
Clip va setting luu trong scene (node SkinAnimExporter_Data) - nho Save scene.
"""
import os
import re
import json
import traceback

import maya.cmds as cmds
import maya.mel as mel

from .qt import QtWidgets, QtCore, QtGui, Qt
from .widgets import btn, label, hline, CollapsibleSection
from . import icons

TOOL_NAME = "Skin Anim Export"
DATA_NODE = "SkinAnimExporter_Data"
DATA_ATTR = "saeData"

IMG_EXT = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".bmp", ".dds", ".psd", ".exr", ".iff")

FBX_VERSIONS = [
    ("FBX 2020", "FBX202000"),
    ("FBX 2019", "FBX201900"),
    ("FBX 2018", "FBX201800"),
    ("FBX 2016", "FBX201600"),
    ("FBX 2014", "FBX201400"),
]

DEFAULT_DATA = {
    "skeleton": "",
    "body": "",
    "skin_prefix": "Skin_",
    "texture_dir": "",
    "export_dir": "",
    "name_template": "{skin}-{clip}",
    "clips": [],
    "unchecked_skins": [],
    "settings": {
        "bake": True,
        "input_connections": False,
        "up_axis": "y",
        "embed_media": True,
        "binary": True,
        "fbx_version": "FBX201800",
        "skip_missing_texture": True,
        "first_full": True,
        "idle_keyword": "-Idle",
    },
}


# =============================================================================
#  Helpers
# =============================================================================
def _short(n):
    return n.split("|")[-1]


def _strip_ns(n):
    return _short(n).split(":")[-1]


def _natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def _safe_filename(s):
    return re.sub(r'[\\/:*?"<>|]+', "_", s).strip()


def _b(v):
    return "true" if v else "false"


# =============================================================================
#  Lưu dữ liệu trong scene (node network)
# =============================================================================
def fn_load_data():
    data = json.loads(json.dumps(DEFAULT_DATA))
    if cmds.objExists(DATA_NODE) and cmds.attributeQuery(DATA_ATTR, node=DATA_NODE, exists=True):
        raw = cmds.getAttr(DATA_NODE + "." + DATA_ATTR) or ""
        try:
            saved = json.loads(raw)
            settings = dict(data["settings"])
            settings.update(saved.get("settings", {}))
            data.update(saved)
            data["settings"] = settings
        except Exception:
            cmds.warning("[SAE] Không đọc được dữ liệu đã lưu, dùng mặc định.")
    return data


def fn_save_data(data):
    if not cmds.objExists(DATA_NODE):
        cmds.createNode("network", name=DATA_NODE, skipSelect=True)
    if not cmds.attributeQuery(DATA_ATTR, node=DATA_NODE, exists=True):
        cmds.addAttr(DATA_NODE, longName=DATA_ATTR, dataType="string")
    cmds.setAttr(DATA_NODE + "." + DATA_ATTR, json.dumps(data), type="string")


# =============================================================================
#  Dò đối tượng trong scene
# =============================================================================
def _has_shape(node):
    return bool(cmds.listRelatives(node, shapes=True, fullPath=True))


def fn_find_skeleton():
    found = cmds.ls("*DeformationSystem", recursive=True, long=True, type="transform") or []
    return found[0] if found else ""


def fn_find_body():
    found = cmds.ls("Body", recursive=True, long=True, type="transform") or []
    groups = [n for n in found if not _has_shape(n)
              and cmds.listRelatives(n, allDescendents=True, type="mesh")]
    return groups[0] if groups else ""


def fn_find_skins(prefix):
    if not prefix:
        return []
    found = cmds.ls(prefix + "*", recursive=True, long=True, type="transform") or []
    result = []
    for n in found:
        if cmds.nodeType(n) != "transform" or _has_shape(n):
            continue
        if not _strip_ns(n).startswith(prefix):
            continue
        # bỏ group nằm bên trong 1 group Skin_ khác
        parents = n.split("|")[1:-1]
        if any(_strip_ns(p).startswith(prefix) for p in parents):
            continue
        result.append(n)
    return sorted(result, key=lambda x: _natural_key(_strip_ns(x)))


def fn_body_meshes(body):
    if not body or not cmds.objExists(body):
        return []
    shapes = cmds.listRelatives(body, allDescendents=True, type="mesh", fullPath=True) or []
    return [s for s in shapes if not cmds.getAttr(s + ".intermediateObject")]


def fn_file_nodes_of_meshes(shapes):
    files = []
    sgs = set()
    for s in shapes:
        for sg in cmds.listConnections(s, type="shadingEngine") or []:
            sgs.add(sg)
    for sg in sgs:
        mats = cmds.listConnections(sg + ".surfaceShader", source=True, destination=False) or []
        for m in mats:
            for f in cmds.ls(cmds.listHistory(m) or [], type="file") or []:
                if f not in files:
                    files.append(f)
    return files


def fn_hierarchy(node):
    """Node + TOAN BO con chau ben trong (group con, mesh, shape), bo shape trung gian (Orig)."""
    if not node or not cmds.objExists(node):
        return []
    out = cmds.ls(node, long=True) or []
    for d in reversed(cmds.listRelatives(node, allDescendents=True, fullPath=True) or []):
        try:
            if cmds.attributeQuery("intermediateObject", node=d, exists=True) \
                    and cmds.getAttr(d + ".intermediateObject"):
                continue
        except Exception:
            pass
        out.append(d)
    return out


def fn_collect_export_objects(skeleton, body, skin):
    """Xuong (joint) + group Body + group Skin. Chon group nao la chon het moi thu ben trong no."""
    objs = []
    if skeleton and cmds.objExists(skeleton):
        objs.append(skeleton)
        objs += cmds.listRelatives(skeleton, allDescendents=True, type="joint", fullPath=True) or []
    for grp in (body, skin):
        objs += fn_hierarchy(grp)
    seen, out = set(), []
    for o in objs:
        if o not in seen:
            seen.add(o)
            out.append(o)
    return out


# =============================================================================
#  Texture
# =============================================================================
def fn_find_skin_textures(tex_dir, skin_name):
    """Tất cả texture nằm chung 1 thư mục, tên file giống/tương tự tên skin.
    Ưu tiên: trùng tên hoàn toàn > bắt đầu bằng tên skin > chứa tên skin.
    Có ranh giới số để Skin_Boy_1 không bắt nhầm Skin_Boy_10.
    (Vẫn hỗ trợ thêm kiểu thư mục con trùng tên skin.)"""
    if not tex_dir or not os.path.isdir(tex_dir):
        return []
    key = skin_name.lower()
    entries = sorted(os.listdir(tex_dir))

    exact, prefix, contains = [], [], []
    pat = re.compile(r"(?<![a-z0-9])" + re.escape(key) + r"(?!\d)")
    for e in entries:
        full = os.path.join(tex_dir, e)
        base, ext = os.path.splitext(e)
        if not os.path.isfile(full) or ext.lower() not in IMG_EXT:
            continue
        b = base.lower()
        if b == key:
            exact.append(full)
        elif b.startswith(key) and not b[len(key):len(key) + 1].isdigit():
            prefix.append(full)
        elif pat.search(b):
            contains.append(full)
    for group in (exact, prefix, contains):
        if group:
            return [group[0]]

    # dự phòng: thư mục con trùng tên skin
    for e in entries:
        full = os.path.join(tex_dir, e)
        if os.path.isdir(full) and e.lower() == key:
            imgs = [os.path.join(full, f) for f in sorted(os.listdir(full))
                    if os.path.splitext(f)[1].lower() in IMG_EXT]
            if imgs:
                return imgs
    return []


def fn_texture_mapping(file_nodes, images):
    if not file_nodes or not images:
        return {}, []
    if len(images) == 1:
        return {f: images[0] for f in file_nodes}, []
    mapping, warns = {}, []
    by_base = {os.path.splitext(os.path.basename(i))[0].lower(): i for i in images}
    for f in file_nodes:
        cur = cmds.getAttr(f + ".fileTextureName") or ""
        base = os.path.splitext(os.path.basename(cur))[0].lower()
        if base in by_base:
            mapping[f] = by_base[base]
        else:
            mapping[f] = images[0]
            warns.append("   [!] %s: không khớp tên file, dùng %s" % (f, os.path.basename(images[0])))
    return mapping, warns


def fn_apply_textures(mapping):
    orig = {}
    for f, path in mapping.items():
        orig[f] = cmds.getAttr(f + ".fileTextureName") or ""
        cmds.setAttr(f + ".fileTextureName", path.replace("\\", "/"), type="string")
    return orig


def fn_restore_textures(orig):
    for f, path in orig.items():
        if cmds.objExists(f):
            cmds.setAttr(f + ".fileTextureName", path, type="string")


# =============================================================================
#  Game Exporter (chỉ để nhập clip cũ)
# =============================================================================
def fn_list_game_exporter_nodes():
    try:
        return cmds.ls(type="gameFbxExporter") or []
    except Exception:
        return []


def _get(node, attrs, default=None):
    for a in attrs:
        try:
            return cmds.getAttr(node + "." + a)
        except Exception:
            pass
    return default


def fn_read_game_exporter(node):
    clips = []
    idx = []
    try:
        idx = cmds.getAttr(node + ".animClips", multiIndices=True) or []
    except Exception:
        pass
    for i in idx:
        base = "animClips[%d]." % i
        name = _get(node, [base + "animClipName"], "")
        if not name:
            continue
        clips.append({
            "name": name,
            "start": int(round(_get(node, [base + "animClipStart"], 0) or 0)),
            "end": int(round(_get(node, [base + "animClipEnd"], 0) or 0)),
            "export": True,
        })
    return {
        "clips": clips,
        "path": _get(node, ["exportPath"], "") or "",
        "preset": _get(node, ["presetName"], "") or "",
    }


# =============================================================================
#  Export FBX
# =============================================================================
def fn_ensure_fbx():
    if not cmds.pluginInfo("fbxmaya", query=True, loaded=True):
        cmds.loadPlugin("fbxmaya")


def _fbx(cmd):
    try:
        mel.eval(cmd)
    except Exception as e:
        print("[SAE] Bỏ qua lệnh FBX '%s': %s" % (cmd, e))


def fn_set_fbx_options(st, clip):
    s, e = int(clip["start"]), int(clip["end"])
    _fbx("FBXResetExport")
    _fbx("FBXExportSmoothingGroups -v true")
    _fbx("FBXExportSkins -v true")
    _fbx("FBXExportShapes -v true")
    _fbx("FBXExportAnimationOnly -v false")
    _fbx("FBXExportCameras -v false")
    _fbx("FBXExportLights -v false")
    _fbx("FBXExportConstraints -v false")
    _fbx("FBXExportInputConnections -v %s" % _b(st.get("input_connections", False)))
    _fbx("FBXExportEmbeddedTextures -v %s" % _b(st.get("embed_media", True)))
    _fbx("FBXExportUpAxis %s" % st.get("up_axis", "y"))
    _fbx("FBXExportFileVersion -v %s" % st.get("fbx_version", "FBX201800"))
    _fbx("FBXExportInAscii -v %s" % _b(not st.get("binary", True)))
    _fbx("FBXExportBakeComplexAnimation -v %s" % _b(st.get("bake", True)))
    if st.get("bake", True):
        _fbx("FBXExportBakeComplexStart -v %d" % s)
        _fbx("FBXExportBakeComplexEnd -v %d" % e)
        _fbx("FBXExportBakeComplexStep -v 1")
    _fbx("FBXExportIncludeChildren -v true")     # group duoc chon -> xuat ca con ben trong
    _fbx("FBXExportSplitAnimationIntoTakes -c")
    _fbx('FBXExportSplitAnimationIntoTakes -v "%s" %d %d' % (clip["name"], s, e))
    _fbx("FBXExportDeleteOriginalTakeOnSplitAnimation -v true")


def fn_export_clip(path, objs, st, clip):
    s, e = int(clip["start"]), int(clip["end"])
    cmds.playbackOptions(animationStartTime=s, animationEndTime=e, minTime=s, maxTime=e)
    cmds.currentTime(s, edit=True)
    fn_set_fbx_options(st, clip)
    existing = [o for o in objs if cmds.objExists(o)]
    cmds.select(existing, replace=True, noExpand=True)
    mel.eval('FBXExport -f "%s" -s' % path.replace("\\", "/"))


def fn_build_filename(template, skin, clip):
    tpl = template or "{skin}-{clip}"
    try:
        name = tpl.format(skin=_strip_ns(skin), clip=clip["name"])
    except Exception:
        name = "%s-%s" % (_strip_ns(skin), clip["name"])
    return _safe_filename(name) + ".fbx"


def fn_idle_clips(all_clips, keyword):
    """Clip có chữ '-Idle' (sau đó là hết tên hoặc ký tự không phải chữ cái).
    VD khớp: Loop-Idle, Loop-Idle_2 ; không khớp: Loop-IdleSit, Idle_Sit."""
    kw = keyword or "-Idle"
    pat = re.compile(re.escape(kw) + r"(?![A-Za-z])", re.IGNORECASE)
    return [c for c in all_clips if pat.search(c["name"])]


def fn_clips_for_skin(index, checked_clips, all_clips, st):
    """Skin đầu tiên: xuất các clip đang tick. Skin sau: chỉ xuất clip chứa từ khoá (Idle)."""
    if index == 0 or not st.get("first_full", True):
        return checked_clips
    return fn_idle_clips(all_clips, st.get("idle_keyword", "-Idle"))


def fn_run_export(data, skins, clips, log=print, progress=None, is_cancelled=None, dry_run=False):
    st = data["settings"]
    skeleton, body = data["skeleton"], data["body"]
    out_dir, tex_dir = data["export_dir"], data["texture_dir"]
    progress = progress or (lambda *a: None)
    is_cancelled = is_cancelled or (lambda: False)

    file_nodes = fn_file_nodes_of_meshes(fn_body_meshes(body))
    if file_nodes:
        log("Texture node của Body: %s" % ", ".join(file_nodes))
    else:
        log("[!] Không thấy node file texture trên material của Body -> sẽ không đổi texture.")

    all_clips = data.get("clips", clips)
    plan = [fn_clips_for_skin(i, clips, all_clips, st) for i in range(len(skins))]
    total = sum(len(p) for p in plan)
    done, ok, fail, skipped = 0, 0, 0, []

    if not dry_run:
        fn_ensure_fbx()
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)

    sel = cmds.ls(selection=True, long=True) or []
    pb = dict(
        minTime=cmds.playbackOptions(q=True, minTime=True),
        maxTime=cmds.playbackOptions(q=True, maxTime=True),
        animationStartTime=cmds.playbackOptions(q=True, animationStartTime=True),
        animationEndTime=cmds.playbackOptions(q=True, animationEndTime=True),
    )
    cur_time = cmds.currentTime(q=True)

    try:
        for si, skin in enumerate(skins):
            if is_cancelled():
                log("== ĐÃ HUỶ ==")
                break
            sname = _strip_ns(skin)
            skin_clips = plan[si]
            if not skin_clips:
                log("[!] %s: không có clip nào để xuất -> bỏ qua" % sname)
                continue
            images = fn_find_skin_textures(tex_dir, sname)
            mapping, warns = fn_texture_mapping(file_nodes, images)

            if file_nodes and not mapping:
                if st.get("skip_missing_texture", True):
                    log("[X] %s: không tìm thấy texture -> BỎ QUA" % sname)
                    skipped.append(sname)
                    done += len(skin_clips)
                    progress(done, total, sname)
                    continue
                log("[!] %s: không tìm thấy texture -> export với texture hiện tại" % sname)

            objs = fn_collect_export_objects(skeleton, body, skin)
            tex_txt = ", ".join(sorted(set(os.path.basename(p) for p in mapping.values()))) or "(giữ nguyên)"
            log("== %s | %d object | %d clip | texture: %s" % (sname, len(objs), len(skin_clips), tex_txt))
            for w in warns:
                log(w)

            if dry_run:
                for clip in skin_clips:
                    log("   -> %s  [%d-%d]" % (fn_build_filename(data["name_template"], skin, clip),
                                              clip["start"], clip["end"]))
                    done += 1
                progress(done, total, sname)
                continue

            orig = fn_apply_textures(mapping)
            try:
                for clip in skin_clips:
                    if is_cancelled():
                        break
                    fname = fn_build_filename(data["name_template"], skin, clip)
                    path = os.path.join(out_dir, fname)
                    progress(done, total, fname)
                    try:
                        fn_export_clip(path, objs, st, clip)
                        ok += 1
                        log("   OK   %s" % fname)
                    except Exception as e:
                        fail += 1
                        log("   LỖI  %s: %s" % (fname, e))
                        traceback.print_exc()
                    done += 1
            finally:
                fn_restore_textures(orig)
    finally:
        try:
            cmds.playbackOptions(**pb)
            cmds.currentTime(cur_time, edit=True)
            sel = [s for s in sel if cmds.objExists(s)]
            cmds.select(sel, replace=True) if sel else cmds.select(clear=True)
        except Exception:
            pass

    progress(total, total, "Xong")
    return {"ok": ok, "fail": fail, "skipped": skipped, "total": total}


def fn_play_clip(start, end):
    if cmds.play(q=True, state=True):
        cmds.play(state=False)
        return
    cmds.playbackOptions(animationStartTime=min(start, cmds.playbackOptions(q=True, ast=True)),
                         animationEndTime=max(end, cmds.playbackOptions(q=True, aet=True)),
                         minTime=start, maxTime=end)
    cmds.currentTime(start, edit=True)
    cmds.play(forward=True)


# =============================================================================
#  UI - panel nhung vao tab Anim cua MultiTool
# =============================================================================
_COLORS = {
    None: (.31, .32, .34),
    "green": (.21, .47, .31),
    "blue": (.20, .42, .64),
    "red": (.55, .21, .21),
    "orange": (.58, .40, .17),
}

_PANEL_STYLE = """
QTreeWidget, QTableWidget, QPlainTextEdit {
    background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; }
QTableWidget { gridline-color: #333333; }
QTreeWidget::item:selected, QTableWidget::item:selected { background: #3d6fa5; color: white; }
QHeaderView::section { background: #383838; color: #ccc; border: none; padding: 3px; }
QProgressBar { border: 1px solid #3c3c3c; border-radius: 3px; text-align: center;
               background: #1e1e1e; max-height: 14px; }
QProgressBar::chunk { background: #3d8f5f; }
"""


def _btn(text, cb=None, color=None, h=26, tip=None, icon=None, w=None):
    b = btn(text, _COLORS.get(color, _COLORS[None]), h, tip or "", icon=icon)
    b.setFixedHeight(h)
    if w:
        b.setFixedWidth(w)
    if cb:
        b.clicked.connect(lambda *_: cb())
    return b


class _Sub(CollapsibleSection):
    """Section con (dung CollapsibleSection cua MultiTool, nho trang thai dong/mo)."""

    def __init__(self, title, expanded=True, key=None):
        super(_Sub, self).__init__(title, bg=(40, 40, 40), collapsed=not expanded, key=key)
        self.lay = self.content_lay
        self.toggle = self.toggle_btn

    def addWidget(self, w, stretch=0):
        self.lay.addWidget(w, stretch)

    def addLayout(self, l):
        self.lay.addLayout(l)


def _row(text, *widgets, **kw):
    stretch_index = kw.get("stretch_index")
    l = QtWidgets.QHBoxLayout()
    l.setSpacing(4)
    if text:
        lb = QtWidgets.QLabel(text)
        lb.setFixedWidth(kw.get("label_w", 72))
        l.addWidget(lb)
    for i, w in enumerate(widgets):
        l.addWidget(w, 1 if i == stretch_index else 0)
    return l


def _pol(name):
    sp = QtWidgets.QSizePolicy
    return getattr(getattr(sp, "Policy", sp), name)


def _rmode(name):
    hv = QtWidgets.QHeaderView
    return getattr(getattr(hv, "ResizeMode", hv), name)


class SkinAnimPanel(QtWidgets.QWidget):
    COL_EXP, COL_NAME, COL_START, COL_END, COL_PLAY, COL_DEL = range(6)

    def __init__(self, parent=None):
        super(SkinAnimPanel, self).__init__(parent)
        self.setStyleSheet(_PANEL_STYLE)
        self._cancel = False
        self._loading = False
        self._busy = False
        self._unchecked = set()
        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save)
        self._build()
        self.reload()

    # ------------------------------------------------------------------ build
    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)

        # ---------------- Objects
        sec = _Sub("Objects", key="sae_obj")
        self.le_skel = QtWidgets.QLineEdit()
        self.le_skel.setPlaceholderText("...DeformationSystem")
        self.le_body = QtWidgets.QLineEdit()
        self.le_body.setPlaceholderText("Group Body (Body, Leg, Head, Hand)")
        self.le_prefix = QtWidgets.QLineEdit()
        sec.addLayout(_row("Skeleton", self.le_skel,
                           _btn("", lambda: self._pick(self.le_skel), w=30, tip="Lay tu object dang chon",
                                icon="get"), stretch_index=0))
        sec.addLayout(_row("Body group", self.le_body,
                           _btn("", lambda: self._pick(self.le_body), w=30, tip="Lay tu object dang chon",
                                icon="get"), stretch_index=0))
        sec.addLayout(_row("Skin prefix", self.le_prefix,
                           _btn("Auto Detect", self._auto_detect, "blue",
                                tip="Tu do Skeleton (DeformationSystem), Body va cac group Skin_*",
                                icon="refresh"), stretch_index=0))
        root.addWidget(sec)

        # ---------------- Skins
        sec = _Sub("Skins", key="sae_skin")
        self.le_tex = QtWidgets.QLineEdit()
        self.le_tex.setPlaceholderText("Folder chua texture cua moi skin (Skin_Boy_1.png ...)")
        sec.addLayout(_row("Textures", self.le_tex,
                           _btn("", lambda: self._browse(self.le_tex), w=30, icon="folder"), stretch_index=0))
        self.chk_all_skins = QtWidgets.QCheckBox("All skins")
        self.chk_all_skins.clicked.connect(self._on_check_all_skins)
        self.lb_skin_count = QtWidgets.QLabel("")
        self.lb_skin_count.setStyleSheet("color:#888")
        hl = QtWidgets.QHBoxLayout()
        hl.addWidget(self.chk_all_skins)
        hl.addStretch(1)
        hl.addWidget(self.lb_skin_count)
        hl.addWidget(_btn("", self._refresh_skins, h=22, w=30, tip="Lam moi danh sach skin", icon="refresh"))
        sec.addLayout(hl)
        self.tree_skins = QtWidgets.QTreeWidget()
        self.tree_skins.setHeaderLabels(["Skin", "Clip", "Texture"])
        self.tree_skins.setRootIsDecorated(False)
        self.tree_skins.setUniformRowHeights(True)
        self.tree_skins.setSizePolicy(_pol("Expanding"), _pol("Fixed"))
        self.tree_skins.header().setSectionResizeMode(0, _rmode("ResizeToContents"))
        self.tree_skins.header().setSectionResizeMode(1, _rmode("ResizeToContents"))
        self.tree_skins.itemChanged.connect(self._on_skin_item_changed)
        sec.addWidget(self.tree_skins)
        root.addWidget(sec)

        # ---------------- Clips
        sec = _Sub("Animation Clips", key="sae_clips")
        self.chk_all_clips = QtWidgets.QCheckBox("All clips")
        self.chk_all_clips.setTristate(False)
        self.chk_all_clips.clicked.connect(self._on_check_all_clips)
        self.lb_clip_count = QtWidgets.QLabel("")
        self.lb_clip_count.setStyleSheet("color:#888")
        hl = QtWidgets.QHBoxLayout()
        hl.addWidget(self.chk_all_clips)
        hl.addStretch(1)
        hl.addWidget(self.lb_clip_count)
        sec.addLayout(hl)
        self.tbl = QtWidgets.QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["", "Clip name", "Start", "End", "", ""])
        hh = self.tbl.horizontalHeader()
        hh.setSectionResizeMode(self.COL_NAME, _rmode("Stretch"))
        for c, w in ((self.COL_EXP, 24), (self.COL_START, 48), (self.COL_END, 48),
                     (self.COL_PLAY, 30), (self.COL_DEL, 30)):
            hh.setSectionResizeMode(c, _rmode("Fixed"))
            self.tbl.setColumnWidth(c, w)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.verticalHeader().setDefaultSectionSize(26)
        self.tbl.setFixedHeight(230)
        self.tbl.itemChanged.connect(self._on_clip_item_changed)
        sec.addWidget(self.tbl)
        bl = QtWidgets.QHBoxLayout()
        bl.setSpacing(4)
        bl.addWidget(_btn("Add Clip", self._add_clip, "green", tip="Them clip theo range timeline hien tai",
                          icon="row_add"), 1)
        bl.addWidget(_btn("Use Timeline", self._set_range_from_timeline,
                          tip="Gan Start/End cua clip dang chon = range timeline hien tai", icon="fwd"), 1)
        bl.addWidget(_btn("", self._clear_clips, "red", w=30, tip="Xoa het clip", icon="delete"))
        sec.addLayout(bl)
        self.cb_ge = QtWidgets.QComboBox()
        sec.addLayout(_row("Game Exp.", self.cb_ge,
                           _btn("Import", self._import_ge, "blue", tip="Nhap clip tu node Game Exporter cu"),
                           stretch_index=0))
        root.addWidget(sec)

        # ---------------- Settings
        sec = _Sub("Settings", expanded=False, key="sae_set")
        self.chk_bake = QtWidgets.QCheckBox("Bake Animation")
        self.chk_input = QtWidgets.QCheckBox("Input Connections")
        self.chk_embed = QtWidgets.QCheckBox("Embed Media")
        self.chk_skip = QtWidgets.QCheckBox("Skip skin without texture")
        self.cb_axis = QtWidgets.QComboBox()
        self.cb_axis.addItems(["y", "z"])
        self.cb_type = QtWidgets.QComboBox()
        self.cb_type.addItems(["Binary", "ASCII"])
        self.cb_ver = QtWidgets.QComboBox()
        for lbl, val in FBX_VERSIONS:
            self.cb_ver.addItem(lbl, val)
        g = QtWidgets.QGridLayout()
        g.setSpacing(4)
        g.addWidget(self.chk_bake, 0, 0)
        g.addWidget(self.chk_input, 0, 1)
        g.addWidget(self.chk_embed, 1, 0)
        g.addWidget(self.chk_skip, 1, 1)
        g.addWidget(QtWidgets.QLabel("Up Axis"), 2, 0)
        g.addWidget(self.cb_axis, 2, 1)
        g.addWidget(QtWidgets.QLabel("File Type"), 3, 0)
        g.addWidget(self.cb_type, 3, 1)
        g.addWidget(QtWidgets.QLabel("FBX Version"), 4, 0)
        g.addWidget(self.cb_ver, 4, 1)
        sec.addLayout(g)
        sec.addWidget(hline())
        self.chk_first_full = QtWidgets.QCheckBox("Only the 1st skin exports all clips")
        self.chk_first_full.setToolTip("Skin dau xuat du clip dang tick, cac skin sau chi xuat clip chua tu khoa")
        self.le_idle = QtWidgets.QLineEdit()
        self.le_idle.setFixedWidth(90)
        self.chk_first_full.toggled.connect(self.le_idle.setEnabled)
        sec.addWidget(self.chk_first_full)
        hl = QtWidgets.QHBoxLayout()
        hl.addSpacing(20)
        hl.addWidget(QtWidgets.QLabel("Next skins only clips containing"))
        hl.addWidget(self.le_idle)
        hl.addStretch(1)
        sec.addLayout(hl)
        root.addWidget(sec)

        # ---------------- Path
        sec = _Sub("Output", key="sae_path")
        self.le_out = QtWidgets.QLineEdit()
        self.le_out.setPlaceholderText("Export folder")
        sec.addLayout(_row("Folder", self.le_out,
                           _btn("", lambda: self._browse(self.le_out), w=30, icon="folder"),
                           _btn("Open", self._open_out, w=46, tip="Mo thu muc xuat"), stretch_index=0))
        self.le_tpl = QtWidgets.QLineEdit()
        self.le_tpl.setToolTip("Dung {skin} va {clip}")
        sec.addLayout(_row("File name", self.le_tpl, stretch_index=0))
        self.lb_preview = QtWidgets.QLabel("")
        self.lb_preview.setStyleSheet("color:#888")
        self.lb_preview.setWordWrap(True)
        sec.addWidget(self.lb_preview)
        root.addWidget(sec)

        # ---------------- Run
        self.btn_check = _btn("Check", lambda: self._on_export(dry=True), "blue", h=32,
                              tip="Kiem tra truoc: liet ke file se xuat, khong export", icon="info")
        self.btn_export = _btn("EXPORT ALL", lambda: self._on_export(dry=False), "orange", h=32, icon="export")
        self.btn_cancel = _btn("Stop", self._on_cancel, "red", h=32, w=54, tip="Huy export dang chay")
        self.btn_cancel.setEnabled(False)
        bl = QtWidgets.QHBoxLayout()
        bl.setSpacing(4)
        bl.addWidget(self.btn_check, 1)
        bl.addWidget(self.btn_export, 2)
        bl.addWidget(self.btn_cancel)
        root.addLayout(bl)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setValue(0)
        root.addWidget(self.progress)
        self.lb_status = QtWidgets.QLabel("Ready")
        self.lb_status.setStyleSheet("color:#999")
        root.addWidget(self.lb_status)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(160)
        self.log.setStyleSheet("font-family:Consolas,monospace;font-size:11px;")
        self.sec_log = _Sub("Log", expanded=False, key="sae_log")
        self.sec_log.addWidget(self.log)
        root.addWidget(self.sec_log)

        for w in (self.le_skel, self.le_body, self.le_prefix, self.le_tex, self.le_out, self.le_tpl):
            w.editingFinished.connect(self._schedule_save)
        self.le_tpl.textChanged.connect(self._update_preview)
        self.le_tex.editingFinished.connect(self._refresh_skins)
        self.le_prefix.editingFinished.connect(self._refresh_skins)
        for w in (self.chk_bake, self.chk_input, self.chk_embed, self.chk_skip, self.chk_first_full):
            w.toggled.connect(self._schedule_save)
            w.toggled.connect(self._update_preview)
        self.le_idle.editingFinished.connect(self._schedule_save)
        self.le_idle.textChanged.connect(self._update_preview)
        for w in (self.cb_axis, self.cb_type, self.cb_ver):
            w.currentIndexChanged.connect(self._schedule_save)

    # ------------------------------------------------------------------ data
    def reload(self):
        """Doc lai du lieu tu scene hien tai (goi khi mo tab Anim)."""
        if self._busy:
            return
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()
        try:
            self._load()
        except Exception as e:
            print("[SAE] Load error: %s" % e)
        finally:
            self._loading = False

    def _load(self):
        # Trong luc load KHONG ghi gi vao scene (tranh tao node du lieu o moi scene)
        self._loading = True
        d = fn_load_data()
        self.le_skel.setText(d["skeleton"])
        self.le_body.setText(d["body"])
        self.le_prefix.setText(d["skin_prefix"])
        self.le_tex.setText(d["texture_dir"])
        self.le_out.setText(d["export_dir"])
        self.le_tpl.setText(d["name_template"])
        st = d["settings"]
        self.chk_bake.setChecked(st["bake"])
        self.chk_input.setChecked(st["input_connections"])
        self.chk_embed.setChecked(st["embed_media"])
        self.chk_skip.setChecked(st["skip_missing_texture"])
        self.chk_first_full.setChecked(st.get("first_full", True))
        self.le_idle.setText(st.get("idle_keyword", "-Idle"))
        self.le_idle.setEnabled(self.chk_first_full.isChecked())
        self.cb_axis.setCurrentIndex(max(0, self.cb_axis.findText(st["up_axis"])))
        self.cb_type.setCurrentIndex(0 if st["binary"] else 1)
        i = self.cb_ver.findData(st["fbx_version"])
        self.cb_ver.setCurrentIndex(i if i >= 0 else 2)
        self._unchecked = set(d.get("unchecked_skins", []))
        self.tree_skins.clear()
        self._set_clips(d["clips"])
        self._refresh_ge()

        if not d["skeleton"] or not d["body"]:
            self._auto_detect(quiet=True)
        else:
            self._refresh_skins()
        if not d["clips"] and self.cb_ge.count():
            self._import_ge(ask=False, quiet=True)
        self._update_preview()
        self._loading = False

    def _collect(self):
        clips = self._get_clips()
        unchecked = []
        for i in range(self.tree_skins.topLevelItemCount()):
            it = self.tree_skins.topLevelItem(i)
            if it.checkState(0) != Qt.CheckState.Checked:
                unchecked.append(it.text(0))
        return {
            "skeleton": self.le_skel.text().strip(),
            "body": self.le_body.text().strip(),
            "skin_prefix": self.le_prefix.text().strip(),
            "texture_dir": self.le_tex.text().strip(),
            "export_dir": self.le_out.text().strip(),
            "name_template": self.le_tpl.text().strip() or "{skin}-{clip}",
            "clips": clips,
            "unchecked_skins": unchecked,
            "settings": {
                "bake": self.chk_bake.isChecked(),
                "input_connections": self.chk_input.isChecked(),
                "up_axis": self.cb_axis.currentText(),
                "embed_media": self.chk_embed.isChecked(),
                "binary": self.cb_type.currentIndex() == 0,
                "fbx_version": self.cb_ver.currentData(),
                "skip_missing_texture": self.chk_skip.isChecked(),
                "first_full": self.chk_first_full.isChecked(),
                "idle_keyword": self.le_idle.text().strip() or "-Idle",
            },
        }

    def _schedule_save(self, *args):
        if not self._loading:
            self._save_timer.start(400)

    def _save(self):
        try:
            fn_save_data(self._collect())
        except Exception as e:
            cmds.warning("[SAE] Save data error: %s" % e)

    def flush(self):
        """Ghi ngay cac thay doi dang cho (goi khi dong tool)."""
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()

    # ------------------------------------------------------------------ objects
    def _pick(self, le):
        sel = cmds.ls(selection=True, long=True) or []
        if sel:
            le.setText(sel[0])
            self._schedule_save()

    def _browse(self, le):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Choose folder", le.text() or "")
        if d:
            le.setText(os.path.normpath(d))
            self._schedule_save()
            if le is self.le_tex:
                self._refresh_skins()

    def _open_out(self):
        p = self.le_out.text().strip()
        if p and os.path.isdir(p):
            os.startfile(p)

    def _auto_detect(self, quiet=False):
        sk, bd = fn_find_skeleton(), fn_find_body()
        if sk:
            self.le_skel.setText(sk)
        if bd:
            self.le_body.setText(bd)
        if not self.le_prefix.text().strip():
            self.le_prefix.setText("Skin_")
        self._refresh_skins()
        self._schedule_save()
        if not quiet:
            self._log("Tu do: skeleton=%s | body=%s | %d skin" % (
                _short(sk) or "?", _short(bd) or "?", self.tree_skins.topLevelItemCount()))

    # ------------------------------------------------------------------ skins
    def _refresh_skins(self):
        for i in range(self.tree_skins.topLevelItemCount()):
            it = self.tree_skins.topLevelItem(i)
            if it.checkState(0) != Qt.CheckState.Checked:
                self._unchecked.add(it.text(0))
            else:
                self._unchecked.discard(it.text(0))
        self.tree_skins.blockSignals(True)
        self.tree_skins.clear()
        tex_dir = self.le_tex.text().strip()
        for s in fn_find_skins(self.le_prefix.text().strip()):
            name = _strip_ns(s)
            imgs = fn_find_skin_textures(tex_dir, name)
            it = QtWidgets.QTreeWidgetItem([name, "", ""])
            it.setData(0, Qt.ItemDataRole.UserRole, s)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Unchecked if name in self._unchecked else Qt.CheckState.Checked)
            if imgs:
                it.setText(2, ", ".join(os.path.basename(p) for p in imgs))
                it.setForeground(2, QtGui.QBrush(QtGui.QColor("#7cc48f")))
            else:
                it.setText(2, "missing texture" if tex_dir else "(no folder)")
                it.setForeground(2, QtGui.QBrush(QtGui.QColor("#d97a7a")))
            self.tree_skins.addTopLevelItem(it)
        self.tree_skins.blockSignals(False)
        self._fit_skin_tree()
        self._update_preview()

    def _fit_skin_tree(self, max_rows=10):
        """Chieu cao danh sach skin co keo theo so skin (qua max_rows thi cuon)."""
        n = self.tree_skins.topLevelItemCount()
        rh = self.tree_skins.sizeHintForRow(0) if n else 0
        if rh <= 0:
            rh = self.tree_skins.fontMetrics().height() + 6
        head = self.tree_skins.header().sizeHint().height()
        frame = self.tree_skins.frameWidth() * 2
        rows = min(max(n, 1), max_rows)
        self.tree_skins.setFixedHeight(head + rows * rh + frame + 4)

    def _on_check_all_skins(self, *a):
        on = self.chk_all_skins.checkState() != Qt.CheckState.Unchecked
        st = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
        self.tree_skins.blockSignals(True)
        for i in range(self.tree_skins.topLevelItemCount()):
            self.tree_skins.topLevelItem(i).setCheckState(0, st)
        self.tree_skins.blockSignals(False)
        self._schedule_save()
        self._update_preview()

    def _on_skin_item_changed(self, item, col):
        if col == 0:
            self._update_preview()
        self._schedule_save()

    def _sync_check_all_skins(self):
        n = self.tree_skins.topLevelItemCount()
        on = len(self._checked_skins())
        self.chk_all_skins.blockSignals(True)
        if n and on == n:
            self.chk_all_skins.setCheckState(Qt.CheckState.Checked)
        elif on == 0:
            self.chk_all_skins.setCheckState(Qt.CheckState.Unchecked)
        else:
            self.chk_all_skins.setCheckState(Qt.CheckState.PartiallyChecked)
        self.chk_all_skins.blockSignals(False)
        self.lb_skin_count.setText("%d/%d skin" % (on, n))

    def _checked_skins(self):
        out = []
        for i in range(self.tree_skins.topLevelItemCount()):
            it = self.tree_skins.topLevelItem(i)
            if it.checkState(0) == Qt.CheckState.Checked:
                out.append(it.data(0, Qt.ItemDataRole.UserRole))
        return out

    # ------------------------------------------------------------------ clips
    def _set_clips(self, clips):
        self.tbl.blockSignals(True)
        self.tbl.setRowCount(0)
        for c in clips:
            self._append_clip_row(c)
        self.tbl.blockSignals(False)
        self._sync_check_all_clips()

    def _on_check_all_clips(self, *a):
        on = self.chk_all_clips.checkState() != Qt.CheckState.Unchecked
        st = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
        self.chk_all_clips.setCheckState(st)
        self.tbl.blockSignals(True)
        for r in range(self.tbl.rowCount()):
            it = self.tbl.item(r, self.COL_EXP)
            if it:
                it.setCheckState(st)
        self.tbl.blockSignals(False)
        self._sync_check_all_clips()
        self._schedule_save()
        self._update_preview()

    def _sync_check_all_clips(self):
        n = self.tbl.rowCount()
        on = sum(1 for r in range(n) if self.tbl.item(r, self.COL_EXP)
                 and self.tbl.item(r, self.COL_EXP).checkState() == Qt.CheckState.Checked)
        self.chk_all_clips.blockSignals(True)
        if n and on == n:
            self.chk_all_clips.setCheckState(Qt.CheckState.Checked)
        elif on == 0:
            self.chk_all_clips.setCheckState(Qt.CheckState.Unchecked)
        else:
            self.chk_all_clips.setCheckState(Qt.CheckState.PartiallyChecked)
        self.chk_all_clips.blockSignals(False)
        self.lb_clip_count.setText("%d/%d clip" % (on, n))

    def _on_clip_item_changed(self, item):
        if item.column() == self.COL_EXP:
            self._sync_check_all_clips()
            self._update_preview()
        self._schedule_save()

    def _append_clip_row(self, c):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        chk = QtWidgets.QTableWidgetItem()
        chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        chk.setCheckState(Qt.CheckState.Checked if c.get("export", True) else Qt.CheckState.Unchecked)
        self.tbl.setItem(r, self.COL_EXP, chk)
        self.tbl.setItem(r, self.COL_NAME, QtWidgets.QTableWidgetItem(c.get("name", "")))
        for col, key in ((self.COL_START, "start"), (self.COL_END, "end")):
            it = QtWidgets.QTableWidgetItem(str(int(c.get(key, 0))))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl.setItem(r, col, it)
        bp = _btn("", self._on_row_play, w=28, h=24, tip="Xem thu clip / dung", icon="fwd")
        bd = _btn("", self._on_row_delete, w=28, h=24, tip="Xoa clip", icon="row_del")
        self.tbl.setCellWidget(r, self.COL_PLAY, bp)
        self.tbl.setCellWidget(r, self.COL_DEL, bd)

    def _row_of_sender(self):
        w = self.sender()
        if w is None:
            return -1
        return self.tbl.indexAt(w.pos()).row()

    def _get_clips(self):
        clips = []
        for r in range(self.tbl.rowCount()):
            def txt(c):
                it = self.tbl.item(r, c)
                return it.text().strip() if it else ""

            def num(c):
                try:
                    return int(round(float(txt(c))))
                except ValueError:
                    return 0
            chk = self.tbl.item(r, self.COL_EXP)
            clips.append({
                "name": txt(self.COL_NAME),
                "start": num(self.COL_START),
                "end": num(self.COL_END),
                "export": bool(chk and chk.checkState() == Qt.CheckState.Checked),
            })
        return clips

    def _on_row_play(self):
        r = self._row_of_sender()
        if r < 0:
            return
        c = self._get_clips()[r]
        fn_play_clip(c["start"], c["end"])

    def _on_row_delete(self):
        r = self._row_of_sender()
        if r >= 0:
            self.tbl.removeRow(r)
            self._sync_check_all_clips()
            self._schedule_save()
            self._update_preview()

    def _add_clip(self):
        s = int(cmds.playbackOptions(q=True, minTime=True))
        e = int(cmds.playbackOptions(q=True, maxTime=True))
        self._append_clip_row({"name": "Clip_%d" % (self.tbl.rowCount() + 1), "start": s, "end": e})
        self._sync_check_all_clips()
        self._schedule_save()
        self._update_preview()

    def _set_range_from_timeline(self):
        r = self.tbl.currentRow()
        if r < 0:
            self._log("Chon 1 dong clip truoc.")
            return
        self.tbl.item(r, self.COL_START).setText(str(int(cmds.playbackOptions(q=True, minTime=True))))
        self.tbl.item(r, self.COL_END).setText(str(int(cmds.playbackOptions(q=True, maxTime=True))))

    def _clear_clips(self):
        if self.tbl.rowCount() and self._ask("Xoa toan bo clip?"):
            self.tbl.setRowCount(0)
            self._sync_check_all_clips()
            self._schedule_save()

    def _refresh_ge(self):
        self.cb_ge.clear()
        best, best_n = -1, -1
        for n in fn_list_game_exporter_nodes():
            info = fn_read_game_exporter(n)
            self.cb_ge.addItem("%s  (%s, %d clip)" % (n, info["preset"] or "-", len(info["clips"])), n)
            if len(info["clips"]) > best_n:      # uu tien node co nhieu clip nhat
                best, best_n = self.cb_ge.count() - 1, len(info["clips"])
        if best >= 0:
            self.cb_ge.setCurrentIndex(best)

    def _import_ge(self, ask=True, quiet=False):
        node = self.cb_ge.currentData()
        if not node:
            if not quiet:
                self._log("Khong co node Game Exporter trong scene.")
            return
        info = fn_read_game_exporter(node)
        if not info["clips"]:
            if not quiet:
                self._log("Node %s khong co clip." % node)
            return
        if ask and self.tbl.rowCount() and not self._ask("Thay toan bo clip hien tai bang %d clip tu %s?"
                                                          % (len(info["clips"]), node)):
            return
        self._set_clips(info["clips"])
        if not self.le_out.text().strip() and info["path"]:
            self.le_out.setText(os.path.normpath(info["path"]))
        if not quiet:
            self._log("Da nhap %d clip tu %s" % (len(info["clips"]), node))
        self._schedule_save()
        self._update_preview()

    # ------------------------------------------------------------------ misc
    def _plan_settings(self):
        return {"first_full": self.chk_first_full.isChecked(),
                "idle_keyword": self.le_idle.text().strip() or "-Idle"}

    def _update_preview(self, *a):
        if not hasattr(self, "lb_preview"):
            return
        all_clips = self._get_clips()
        clips = [c for c in all_clips if c["export"]]
        st = self._plan_settings()
        self.tree_skins.blockSignals(True)
        idx = 0
        for i in range(self.tree_skins.topLevelItemCount()):
            it = self.tree_skins.topLevelItem(i)
            if it.checkState(0) == Qt.CheckState.Checked:
                n = len(fn_clips_for_skin(idx, clips, all_clips, st))
                it.setText(1, ("Full %d" if idx == 0 or not st["first_full"] else "Idle %d") % n)
                idx += 1
            else:
                it.setText(1, "-")
        self.tree_skins.blockSignals(False)
        self._sync_check_all_skins()

        skins = self._checked_skins()
        if skins and clips:
            total = sum(len(fn_clips_for_skin(i, clips, all_clips, st)) for i in range(len(skins)))
            ex = fn_build_filename(self.le_tpl.text().strip(), skins[0], clips[0])
            self.lb_preview.setText("e.g. %s   (%d skin, %d files)" % (ex, len(skins), total))
        else:
            self.lb_preview.setText("")

    def _ask(self, text):
        yes = getattr(QtWidgets.QMessageBox, "StandardButton", QtWidgets.QMessageBox).Yes
        return QtWidgets.QMessageBox.question(self, TOOL_NAME, text) == yes

    def _log(self, text):
        self.log.appendPlainText(text)
        print("[SAE] " + text)
        QtWidgets.QApplication.processEvents()

    def _progress(self, done, total, text):
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.lb_status.setText("%d/%d  %s" % (done, total, text))
        QtWidgets.QApplication.processEvents()

    def _on_cancel(self):
        self._cancel = True
        self.lb_status.setText("Cancelling...")

    def _set_busy(self, busy):
        self._busy = busy
        self.btn_export.setEnabled(not busy)
        self.btn_check.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)

    def _validate(self, data, skins, clips):
        err = []
        if not data["skeleton"] or not cmds.objExists(data["skeleton"]):
            err.append("Chua co Skeleton (DeformationSystem) hop le.")
        if not data["body"] or not cmds.objExists(data["body"]):
            err.append("Chua co Body group hop le.")
        if not skins:
            err.append("Chua tick skin nao.")
        if not clips:
            err.append("Chua co clip nao duoc tick.")
        names = [c["name"] for c in clips]
        if any(not n for n in names):
            err.append("Co clip chua dat ten.")
        if len(set(names)) != len(names):
            err.append("Co clip trung ten.")
        for c in clips:
            if c["end"] <= c["start"]:
                err.append("Clip '%s': End phai lon hon Start." % c["name"])
        if not data["export_dir"]:
            err.append("Chua chon thu muc xuat.")
        if not data["texture_dir"]:
            err.append("Chua chon thu muc texture.")
        st = data["settings"]
        if st.get("first_full", True) and len(skins) > 1 and not fn_idle_clips(data["clips"], st.get("idle_keyword")):
            err.append("Khong co clip nao chua '%s' cho cac skin sau." % st.get("idle_keyword", "-Idle"))
        return err

    def _on_export(self, dry=False):
        if cmds.play(q=True, state=True):
            cmds.play(state=False)
        data = self._collect()
        self._save()
        skins = self._checked_skins()
        clips = [c for c in data["clips"] if c["export"]]
        err = self._validate(data, skins, clips)
        if err:
            QtWidgets.QMessageBox.warning(self, TOOL_NAME, "\n".join(err))
            return
        total = sum(len(fn_clips_for_skin(i, clips, data["clips"], data["settings"])) for i in range(len(skins)))
        if not dry and not self._ask("Export %d skin, tong %d file vao:\n%s ?"
                                     % (len(skins), total, data["export_dir"])):
            return
        self._cancel = False
        self._set_busy(True)
        self.log.clear()
        self._log(("KIEM TRA" if dry else "EXPORT") + " - %d skin, %d clip" % (len(skins), len(clips)))
        if dry:
            self.sec_log.toggle.setChecked(True)
        try:
            res = fn_run_export(data, skins, clips, log=self._log, progress=self._progress,
                                is_cancelled=lambda: self._cancel, dry_run=dry)
            if dry:
                self._log("Kiem tra xong. Bo qua: %s" % (", ".join(res["skipped"]) or "khong"))
            else:
                self._log("XONG: %d OK, %d loi, bo qua %d skin %s" % (
                    res["ok"], res["fail"], len(res["skipped"]),
                    ("(" + ", ".join(res["skipped"]) + ")") if res["skipped"] else ""))
                if res["fail"] or res["skipped"]:
                    self.sec_log.toggle.setChecked(True)
        except Exception as e:
            self.sec_log.toggle.setChecked(True)
            self._log("LOI: %s" % e)
            traceback.print_exc()
        finally:
            self._set_busy(False)
            self.lb_status.setText("Ready")
