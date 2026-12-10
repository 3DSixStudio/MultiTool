# -*- coding: utf-8 -*-
"""Icon dung chung cho moi ban Maya (2022 -> 2026).

Khong dung emoji / ky tu unicode dac biet nua (Maya 2022 hien thanh '??').
Thu tu tim icon:
  1. Icon co san trong resource cua Maya  (":/ten.png")
  2. Icon chuan cua Qt (QStyle.StandardPixmap)
  3. Icon tu ve bang QPainter (luon hien thi duoc)
"""
from .qt import QtWidgets, QtCore, QtGui, Qt

_CACHE = {}

# key: (danh sach icon Maya, ten QStyle fallback, glyph tu ve, mau glyph)
_ICON_MAP = {
    # tabs
    "tab_model":   (["out_mesh.png", "polyCube.png"], None, "text:M", (80, 140, 220)),
    "tab_rename":  (["quickRename.png", "renamePreset.png"], None, "text:Ab", (90, 190, 130)),
    "tab_skin":    (["out_skinCluster.png", "smoothSkin.png"], None, "text:S", (230, 170, 120)),
    "tab_render":  (["fileSave.png", "out_camera.png"], "SP_DialogSaveButton", "text:E", (220, 150, 60)),
    "tab_anim":    (["out_animCurveTA.png", "timeplay.png"], "SP_MediaPlay", "text:A", (110, 190, 110)),
    # sections
    "sec_clean":   (["DeleteHistory.png"], None, "text:C", (200, 90, 90)),
    "sec_pivot":   (["CenterPivot.png"], None, "text:P", (120, 120, 210)),
    "sec_rename":  (["quickRename.png", "renamePreset.png"], None, "text:Ab", (90, 170, 120)),
    "sec_mat":     (["out_lambert.png", "render_lambert.png"], None, "text:Mt", (170, 110, 200)),
    "sec_map":     (["polyCube.png", "out_mesh.png"], None, "text:Mp", (80, 170, 170)),
    "sec_scene":   (["out_camera.png"], None, "text:S", (80, 140, 220)),
    "sec_process": (["out_transform.png"], None, "text:G", (90, 170, 90)),
    "sec_export":  (["fileSave.png"], "SP_DialogSaveButton", "text:E", (220, 150, 60)),
    "sec_movekey": (["timefwd.png"], "SP_MediaSeekForward", "text:K", (110, 190, 110)),
    # buttons
    "history":     (["DeleteHistory.png"], None, "text:H", (200, 200, 200)),
    "freeze":      (["FreezeTransform.png"], None, "text:F", (200, 200, 200)),
    "hist_freeze": (["DeleteHistory.png"], None, "text:HF", (200, 230, 200)),
    "optimize":    (["smallTrash.png", "trash.png"], "SP_TrashIcon", "text:O", (240, 170, 170)),
    "snap":        (["snapPoint.png", "snapTogetherTool.png"], None, "text:Sn", (190, 210, 240)),
    "pivot":       (["CenterPivot.png"], None, "text:P", (210, 210, 240)),
    "origin":      (["out_transform.png"], None, "text:0", (220, 200, 240)),
    "remove":      (["smallTrash.png"], "SP_TrashIcon", "text:X", (240, 200, 170)),
    "rename":      (["quickRename.png"], None, "text:Ab", (200, 240, 210)),
    "refresh":     (["refresh.png"], "SP_BrowserReload", "text:Rf", (200, 220, 240)),
    "copy":        ([], None, "text:#", (210, 210, 240)),
    "material":    (["out_lambert.png"], None, "text:Mt", (220, 210, 240)),
    "select":      (["aselect.png", "selectObj.png"], None, "text:Se", (240, 230, 190)),
    "standard":    ([], None, "text:St", (240, 200, 200)),
    "merge":       (["polyMergeVertex.png"], None, "text:Mg", (200, 240, 210)),
    "texture":     (["out_file.png"], None, "text:Tx", (200, 220, 240)),
    "delete":      (["smallTrash.png"], "SP_TrashIcon", "text:D", (240, 180, 180)),
    "quad":        (["polyQuad.png"], None, "text:Q", (200, 240, 240)),
    "align":       (["alignTool.png", "snapAlign.png"], None, "text:Al", (200, 225, 250)),
    "rot":         (["rotate_M.png"], None, "text:R", (230, 230, 230)),
    "picker":      (["out_shadingEngine.png", "eyeDropper.png"], None, "text:Pk", (200, 180, 240)),
    "assign":      (["out_lambert.png"], None, "text:As", (200, 240, 210)),
    "loc2grp":     (["out_locator.png", "locator.png"], None, "text:L", (230, 220, 160)),
    "row_del":     ([], None, "text:-", (240, 200, 170)),
    "row_add":     ([], None, "text:+", (170, 230, 170)),
    "sec_outfit":  (["out_joint.png", "kinJoint.png"], None, "text:J", (220, 180, 90)),
    "bone":        (["out_joint.png", "kinJoint.png"], None, "text:J", (230, 210, 160)),
    "folder":      (["fileOpen.png", "folder-open.png"], "SP_DirOpenIcon", "text:F", (230, 210, 150)),
    "camera":      (["out_camera.png"], None, "text:Cm", (200, 220, 240)),
    "duplicate":   (["out_transform.png"], None, "text:Dp", (210, 240, 210)),
    "export":      (["fileSave.png"], "SP_DialogSaveButton", "text:Ex", (250, 220, 180)),
    "get":         ([], "SP_ArrowLeft", "arrow_left", (210, 220, 240)),
    "fwd":         (["timefwd.png"], "SP_MediaSeekForward", "arrow_right", (210, 240, 210)),
    "back":        (["timerew.png"], "SP_MediaSeekBackward", "arrow_left", (240, 210, 210)),
    "update":      ([], None, "arrow_up", (140, 220, 140)),
    "info":        ([], "SP_MessageBoxInformation", "text:i", (140, 180, 240)),
    # huong mat (Clean Map) -> tu ve, ro rang tren moi ban Maya
    "dir_top":     ([], None, "arrow_up", (190, 210, 250)),
    "dir_bottom":  ([], None, "arrow_down", (190, 210, 250)),
    "dir_front":   ([], None, "dot", (190, 250, 210)),
    "dir_back":    ([], None, "cross", (190, 250, 210)),
    "dir_right":   ([], None, "arrow_right", (250, 220, 190)),
    "dir_left":    ([], None, "arrow_left", (250, 220, 190)),
    # mui ten cua section thu gon
    "expanded":    (["arrowDown.png"], None, "tri_down", (200, 200, 200)),
    "collapsed":   (["arrowRight.png"], None, "tri_right", (200, 200, 200)),
}


def _maya_pixmap(name):
    path = ":/" + name
    if not QtCore.QFile.exists(path):
        return None
    pm = QtGui.QPixmap(path)
    return None if pm.isNull() else pm


def _style_icon(std_name):
    if not std_name:
        return None
    sp_enum = getattr(QtWidgets.QStyle, "StandardPixmap", QtWidgets.QStyle)
    sp = getattr(sp_enum, std_name, None)
    if sp is None:
        return None
    ic = QtWidgets.QApplication.style().standardIcon(sp)
    return None if ic.isNull() else ic


def _painted(glyph, rgb, size=32):
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtGui.QColor(0, 0, 0, 0))
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    col = QtGui.QColor(*rgb)
    s = float(size)

    if glyph.startswith("text:"):
        txt = glyph[5:]
        p.setPen(Qt.NoPen)
        bg = QtGui.QColor(col)
        bg.setAlpha(70)
        p.setBrush(bg)
        p.drawRoundedRect(QtCore.QRectF(2, 2, s - 4, s - 4), 6, 6)
        p.setPen(QtGui.QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QtCore.QRectF(2, 2, s - 4, s - 4), 6, 6)
        f = QtGui.QFont()
        f.setBold(True)
        f.setPixelSize(int(s * (0.55 if len(txt) == 1 else 0.40)))
        p.setFont(f)
        p.setPen(col)
        p.drawText(QtCore.QRectF(0, 0, s, s), int(Qt.AlignCenter), txt)

    elif glyph.startswith("arrow_"):
        d = glyph[6:]
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        m = s * 0.5
        # mui ten huong len, sau do xoay
        path = QtGui.QPainterPath()
        path.moveTo(m, s * 0.10)
        path.lineTo(s * 0.88, s * 0.52)
        path.lineTo(s * 0.62, s * 0.52)
        path.lineTo(s * 0.62, s * 0.90)
        path.lineTo(s * 0.38, s * 0.90)
        path.lineTo(s * 0.38, s * 0.52)
        path.lineTo(s * 0.12, s * 0.52)
        path.closeSubpath()
        angle = {"up": 0, "right": 90, "down": 180, "left": 270}.get(d, 0)
        p.translate(m, m)
        p.rotate(angle)
        p.translate(-m, -m)
        p.drawPath(path)

    elif glyph in ("dot", "cross"):
        p.setPen(QtGui.QPen(col, 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QtCore.QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76))
        if glyph == "dot":
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QtCore.QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24))
        else:
            p.drawLine(QtCore.QPointF(s * 0.32, s * 0.32), QtCore.QPointF(s * 0.68, s * 0.68))
            p.drawLine(QtCore.QPointF(s * 0.68, s * 0.32), QtCore.QPointF(s * 0.32, s * 0.68))

    elif glyph in ("tri_down", "tri_right"):
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        path = QtGui.QPainterPath()
        if glyph == "tri_down":
            path.moveTo(s * 0.20, s * 0.32)
            path.lineTo(s * 0.80, s * 0.32)
            path.lineTo(s * 0.50, s * 0.72)
        else:
            path.moveTo(s * 0.32, s * 0.20)
            path.lineTo(s * 0.72, s * 0.50)
            path.lineTo(s * 0.32, s * 0.80)
        path.closeSubpath()
        p.drawPath(path)

    p.end()
    return QtGui.QIcon(pm)


def get(key):
    """Tra ve QIcon cho key, khong bao gio rong."""
    if key in _CACHE:
        return _CACHE[key]
    maya_names, std_name, glyph, rgb = _ICON_MAP.get(
        key, ([], None, "text:?", (200, 200, 200)))
    icon = None
    for n in maya_names:
        pm = _maya_pixmap(n)
        if pm is not None:
            icon = QtGui.QIcon(pm)
            break
    if icon is None:
        icon = _style_icon(std_name)
    if icon is None:
        icon = _painted(glyph, rgb)
    _CACHE[key] = icon
    return icon
