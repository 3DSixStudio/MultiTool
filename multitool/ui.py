# -*- coding: utf-8 -*-
"""Cua so chinh MultiTool Ultimate."""
import os

import maya.cmds as cmds

from .qt import QtWidgets, QtCore, QtGui, Qt, maya_main_window, isValid
from .widgets import btn, section, hline, label, scrolled, GLOBAL_STYLE
from . import icons, config, updater, prefs
from . import core as C

WINDOW_ID = "MultiToolUltimate_MainWindow_Unique"

# Bang mau thong nhat
NEUTRAL = (.31, .32, .34)   # thao tac thuong
PRIMARY = (.20, .42, .64)   # thao tac chinh
GO = (.21, .47, .31)        # thuc thi / ap dung
WARN = (.58, .40, .17)      # thay doi nhieu thu (export, remove)
DANGER = (.55, .21, .21)    # xoa
ACCENT = (.36, .27, .50)    # bien the dac biet
AXIS_X = (.52, .25, .25)
AXIS_Y = (.25, .46, .29)
AXIS_Z = (.25, .35, .56)


class MultiToolWindow(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super(MultiToolWindow, self).__init__(parent or maya_main_window())
        self.setObjectName(WINDOW_ID)
        self.setWindowTitle("%s  |  v%s" % (config.APP_NAME, config.local_version()))
        self.setMinimumWidth(410)
        self.resize(max(410, prefs.get_int("w", 420)), prefs.get_int("h", 700))
        self.setWindowFlags(self.windowFlags() | Qt.Tool)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyleSheet(GLOBAL_STYLE)

        self._job_id = -1
        self._remote_manifest = None
        self._build_ui()
        self._connect()
        self._register_job()

    # -- lifecycle --------------------------------------------
    def closeEvent(self, ev):
        prefs.set_int("w", self.width())
        prefs.set_int("h", self.height())
        self._kill_job()
        super(MultiToolWindow, self).closeEvent(ev)

    def _register_job(self):
        self._job_id = cmds.scriptJob(event=["SelectionChanged", self._on_sel_changed])

    def _kill_job(self):
        try:
            if self._job_id != -1 and cmds.scriptJob(exists=self._job_id):
                cmds.scriptJob(kill=self._job_id, force=True)
        except Exception:
            pass
        self._job_id = -1

    def _on_sel_changed(self):
        if not isValid(self):          # cua so da bi xoa -> tu huy scriptJob
            return
        try:
            if self.live_sync_cb.isChecked() and self.isVisible():
                self._refresh_mat_info()
        except RuntimeError:
            pass

    # =========================================================
    #  LAYOUT
    # =========================================================
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 4)
        root.setSpacing(5)

        # Header gon: ten tool + version + nut check update (chi icon)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        title = QtWidgets.QLabel(config.APP_NAME)
        title.setStyleSheet("font-size: 13px; font-weight: bold; color: #8ab4f8;")
        self.ver_lbl = QtWidgets.QLabel("v" + config.local_version())
        self.ver_lbl.setStyleSheet("color: #7a7a7a; padding-top: 2px;")
        self.b_check_upd = btn("", NEUTRAL, 24, "Check Update (GitHub)", icon="refresh")
        self.b_check_upd.setFixedWidth(30)
        head.addWidget(title)
        head.addWidget(self.ver_lbl)
        head.addStretch()
        head.addWidget(self.b_check_upd)
        root.addLayout(head)

        # Banner bao co ban moi (an mac dinh)
        self.upd_bar = QtWidgets.QFrame()
        self.upd_bar.setStyleSheet(
            "QFrame { background-color: #2f4a33; border: 1px solid #4f7a55; border-radius: 4px; }"
            "QLabel { background: transparent; color: #d8f5d8; }")
        ub = QtWidgets.QHBoxLayout(self.upd_bar)
        ub.setContentsMargins(8, 4, 4, 4)
        self.upd_lbl = QtWidgets.QLabel("")
        self.upd_lbl.setWordWrap(True)
        self.b_do_upd = btn("Update Now", GO, 26, icon="update")
        ub.addWidget(self.upd_lbl, 1)
        ub.addWidget(self.b_do_upd)
        self.upd_bar.setVisible(False)
        root.addWidget(self.upd_bar)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setIconSize(QtCore.QSize(14, 14))
        self.tabs.setUsesScrollButtons(False)
        self.tabs.addTab(scrolled(self._tab_model()), icons.get("tab_model"), "Model")
        self.tabs.addTab(scrolled(self._tab_material()), icons.get("sec_mat"), "Material")
        self.tabs.addTab(scrolled(self._tab_rename()), icons.get("tab_rename"), "Rename")
        self.tabs.addTab(scrolled(self._tab_render()), icons.get("tab_render"), "Export")
        self.tabs.addTab(scrolled(self._tab_anim()), icons.get("tab_anim"), "Anim")
        root.addWidget(self.tabs, 1)

        foot = QtWidgets.QLabel("by %s  -  github.com/%s/%s" % (
            config.AUTHOR, config.GITHUB_OWNER, config.GITHUB_REPO))
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet("color: #5f5f5f; font-size: 10px;")
        root.addWidget(foot)
        self._refresh_mat_info()

        # nho tab dang mo lan truoc
        self.tabs.setCurrentIndex(min(prefs.get_int("tab", 0), self.tabs.count() - 1))
        self.tabs.currentChanged.connect(lambda i: prefs.set_int("tab", i))

    @staticmethod
    def _page():
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setSpacing(6)
        lay.setContentsMargins(6, 6, 6, 6)
        return w, lay

    @staticmethod
    def _grid(*rows):
        """Luoi nut deu nhau: _grid([b1, b2], [b3, b4])  (None = o trong)."""
        g = QtWidgets.QGridLayout()
        g.setSpacing(4)
        for r, row in enumerate(rows):
            for c, wdg in enumerate(row):
                if wdg is not None:
                    g.addWidget(wdg, r, c)
        return g

    # -- TAB: MODEL -------------------------------------------
    def _tab_model(self):
        w, lay = self._page()

        # Clean Up
        g, gl = section("Clean Up", collapsed=False, icon="sec_clean", key="clean")
        self.b_hist = btn("Delete History", NEUTRAL, tooltip="Delete construction history on selected", icon="history")
        self.b_freeze = btn("Freeze Transforms", NEUTRAL, tooltip="Freeze transforms on selected", icon="freeze")
        self.b_hf = btn("History + Freeze", GO, tooltip="Delete history then freeze transforms", icon="hist_freeze")
        self.b_optimize = btn("Optimize Scene", DANGER, tooltip="Run Maya Optimize Scene Size", icon="optimize")
        gl.addLayout(self._grid([self.b_hist, self.b_freeze], [self.b_hf, self.b_optimize]))
        self.b_loc2grp = btn("Locators -> Groups", NEUTRAL,
                             tooltip="Co chon: chi locator trong phan dang chon (ke ca group con).\n"
                                     "Khong chon gi: toan scene.\n"
                                     "Locator thanh group rong, giu nguyen vi tri va object con.\n"
                                     "Bo qua locator reference / lock.",
                             icon="loc2grp")
        gl.addWidget(self.b_loc2grp)
        lay.addWidget(g)

        # Pivot & Snap
        g, gl = section("Pivot & Snap", icon="sec_pivot", key="pivot")
        self.b_snap = btn("Snap  (First -> Others)", PRIMARY, 30,
                          "Chon object chuan truoc, roi cac object can snap", icon="snap")
        gl.addWidget(self.b_snap)
        self.b_piv_bot = btn("Pivot Bottom", NEUTRAL, tooltip="Move pivot to bottom center (in place)", icon="pivot")
        self.b_piv_ctr = btn("Pivot Center", NEUTRAL, tooltip="Move pivot to bbox center (in place)", icon="pivot")
        self.b_piv_bot_r = btn("Bottom + Origin", ACCENT, tooltip="Pivot bottom, move object to (0,0,0), freeze", icon="origin")
        self.b_piv_ctr_r = btn("Center + Origin", ACCENT, tooltip="Pivot center, move object to (0,0,0), freeze", icon="origin")
        gl.addLayout(self._grid([self.b_piv_bot, self.b_piv_ctr], [self.b_piv_bot_r, self.b_piv_ctr_r]))
        gl.addWidget(hline())
        gl.addWidget(label("Locators named like the selected meshes, placed at their pivots:", italic=True))
        loc_row = QtWidgets.QHBoxLayout()
        loc_row.setSpacing(4)
        self.f_loc_grp = QtWidgets.QLineEdit("Pivot_Locators")
        self.f_loc_grp.setPlaceholderText("Group name")
        self.f_loc_grp.setToolTip("Ten group chua cac locator (chay lai se cap nhat group nay)")
        self.b_loc_pivot = btn("Create Locators", PRIMARY, 28,
                               "Tao locator cung ten voi moi mesh dang chon, dat tai pivot cua mesh,\n"
                               "gom vao group ben trai. Locator da co trong group se duoc cap nhat vi tri.",
                               icon="loc2grp")
        loc_row.addWidget(self.f_loc_grp, 1)
        loc_row.addWidget(self.b_loc_pivot)
        gl.addLayout(loc_row)
        lay.addWidget(g)

        # Clean Map
        g, gl = section("Clean Map", icon="sec_map", key="cleanmap")
        ang_row = QtWidgets.QHBoxLayout()
        ang_row.addWidget(QtWidgets.QLabel("Select faces facing :"))
        ang_row.addStretch()
        ang_row.addWidget(QtWidgets.QLabel("Tolerance"))
        self.angle_spin = QtWidgets.QSpinBox()
        self.angle_spin.setRange(1, 90)
        self.angle_spin.setValue(45)
        self.angle_spin.setSuffix(" deg")
        self.angle_spin.setFixedWidth(80)
        self.angle_spin.setAlignment(Qt.AlignCenter)
        self.angle_spin.setToolTip("Faces within this many degrees of the direction are selected.")
        ang_row.addWidget(self.angle_spin)
        gl.addLayout(ang_row)
        # mau theo truc: X do, Y xanh la, Z xanh duong
        self.b_face_top = btn("Top", AXIS_Y, 26, "+Y normal", icon="dir_top")
        self.b_face_bottom = btn("Bottom", AXIS_Y, 26, "-Y normal", icon="dir_bottom")
        self.b_face_front = btn("Front", AXIS_Z, 26, "+Z normal", icon="dir_front")
        self.b_face_back = btn("Back", AXIS_Z, 26, "-Z normal", icon="dir_back")
        self.b_face_right = btn("Right", AXIS_X, 26, "+X normal", icon="dir_right")
        self.b_face_left = btn("Left", AXIS_X, 26, "-X normal", icon="dir_left")
        gl.addLayout(self._grid([self.b_face_top, self.b_face_front, self.b_face_right],
                                [self.b_face_bottom, self.b_face_back, self.b_face_left]))
        self.b_del_faces = btn("Delete Selected Faces", DANGER, 28,
                               "Delete currently selected face components", icon="delete")
        gl.addWidget(self.b_del_faces)
        gl.addWidget(hline())
        self.b_quad_merge = btn("Quad && Merge Vertices", GO, 32,
                                "Quadrangulate (30 deg) + Merge Vertices (0.01) on selected objects",
                                icon="quad")
        gl.addWidget(self.b_quad_merge)
        lay.addWidget(g)

        # Auto Align Axis
        g, gl = section("Auto Align Axis", icon="align", key="align")
        gl.addWidget(label("Tip: select a few flat faces as reference if the result is off.", italic=True))
        form = QtWidgets.QFormLayout()
        form.setSpacing(4)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.cb_align_mode = QtWidgets.QComboBox()
        self.cb_align_mode.addItems(["All 3 axes (auto)", "Only around Y (keep tilt)"])
        self.cb_align_up = QtWidgets.QComboBox()
        self.cb_align_up.addItems(["Least rotation (nearest)", "Largest flat face down",
                                   "Longest side up (Y)"])
        self.cb_align_scope = QtWidgets.QComboBox()
        self.cb_align_scope.addItems(["Each object separately", "Whole selection as one"])
        form.addRow("Rotate", self.cb_align_mode)
        form.addRow("Up", self.cb_align_up)
        form.addRow("Scope", self.cb_align_scope)
        gl.addLayout(form)
        chk_row = QtWidgets.QHBoxLayout()
        self.chk_align_freeze = QtWidgets.QCheckBox("Freeze rotate")
        self.chk_align_freeze.setToolTip("Bake rotation into vertices after aligning")
        self.chk_align_pivot = QtWidgets.QCheckBox("Center pivot")
        self.chk_align_pivot.setChecked(True)
        chk_row.addWidget(self.chk_align_freeze)
        chk_row.addWidget(self.chk_align_pivot)
        chk_row.addStretch()
        gl.addLayout(chk_row)
        self.b_align = btn("Align Axis to World", PRIMARY, 32,
                           "Tu tim huong chuan cua object va xoay ve truc world", icon="align")
        gl.addWidget(self.b_align)
        self.rot_btns = []
        cols = []
        for ax, rgb in (("x", AXIS_X), ("y", AXIS_Y), ("z", AXIS_Z)):
            col = []
            for deg in (90, -90):
                b = btn("%s %+d" % (ax.upper(), deg), rgb, 24, "Rotate 90 deg around bbox center", icon="rot")
                self.rot_btns.append((b, ax, deg))
                col.append(b)
            cols.append(col)
        gl.addLayout(self._grid([c[0] for c in cols], [c[1] for c in cols]))
        self.lbl_align = label("", color="#9fc59f")
        self.lbl_align.setVisible(False)
        gl.addWidget(self.lbl_align)
        lay.addWidget(g)

        lay.addStretch()
        return w

    # -- TAB: MATERIAL ----------------------------------------
    def _tab_material(self):
        w, lay = self._page()

        # Color Inspector
        g, gl = section("Color Inspector", collapsed=False, icon="sec_mat", key="matinfo")
        sync_row = QtWidgets.QHBoxLayout()
        self.live_sync_cb = QtWidgets.QCheckBox("Live Sync with selection")
        self.live_sync_cb.setChecked(True)
        self.b_refresh = btn("", NEUTRAL, 24, "Refresh", icon="refresh")
        self.b_refresh.setFixedWidth(30)
        sync_row.addWidget(self.live_sync_cb)
        sync_row.addStretch()
        sync_row.addWidget(self.b_refresh)
        gl.addLayout(sync_row)
        self.mat_tabs = QtWidgets.QTabWidget()
        self.mat_tabs.setFixedHeight(118)
        self.mat_tabs.setStyleSheet(
            "QTabBar::tab { padding: 4px 8px; font-size: 10px; }"
            "QTabBar::tab:selected { background: #3a5f8a; }")
        gl.addWidget(self.mat_tabs)
        self.b_copy_hex = btn("Copy Hex Palette", NEUTRAL, tooltip='Copy ["#..","#.."] of selected objects', icon="copy")
        self.b_select_similar = btn("Select Similar", NEUTRAL, tooltip="Select all objects with similar color", icon="select")
        gl.addLayout(self._grid([self.b_copy_hex, self.b_select_similar]))
        lay.addWidget(g)

        # Material Picker
        g, gl = section("Material Picker", collapsed=False, icon="picker", key="matpick")
        gl.addWidget(label("1. Select a face / object -> Pick.   2. Select other faces / objects, "
                           "choose a material in the list -> Assign.", italic=True))
        self.b_pick_mat = btn("Pick from Selection", PRIMARY, 30,
                              "Lay material cua face / object dang chon, in ra Script Editor va luu vao danh sach",
                              icon="picker")
        gl.addWidget(self.b_pick_mat)
        same_row = QtWidgets.QHBoxLayout()
        self.b_sel_same = btn("Select Same-Material Faces", NEUTRAL, 28,
                              "Chon tat ca face dung chung material voi face / object dang chon", icon="select")
        self.chk_same_scene = QtWidgets.QCheckBox("Whole scene")
        self.chk_same_scene.setToolTip("Tick: tim tren ca scene | Bo tick: chi trong object dang chon")
        same_row.addWidget(self.b_sel_same, 1)
        same_row.addWidget(self.chk_same_scene)
        gl.addLayout(same_row)

        self.pick_list = QtWidgets.QListWidget()
        self.pick_list.setFixedHeight(120)
        self.pick_list.setIconSize(QtCore.QSize(14, 14))
        self.pick_list.setToolTip("Double-click: select the material node in Maya")
        self.pick_list.setStyleSheet(
            "QListWidget { background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; }"
            "QListWidget::item { padding: 3px; }"
            "QListWidget::item:selected { background: #3d6fa5; color: white; }")
        gl.addWidget(self.pick_list)

        self.b_assign_mat = btn("Assign to Selection", GO, 30,
                                "Gan material dang chon trong danh sach cho object / face dang chon", icon="assign")
        self.b_pick_del = btn("", NEUTRAL, 30, "Remove selected row", icon="row_del")
        self.b_pick_clear = btn("", NEUTRAL, 30, "Clear list", icon="delete")
        for b in (self.b_pick_del, self.b_pick_clear):
            b.setFixedWidth(34)
        act_row = QtWidgets.QHBoxLayout()
        act_row.setSpacing(4)
        act_row.addWidget(self.b_assign_mat, 1)
        act_row.addWidget(self.b_pick_del)
        act_row.addWidget(self.b_pick_clear)
        gl.addLayout(act_row)
        self.lbl_pick = label("", color="#9fc59f")
        self.lbl_pick.setVisible(False)
        gl.addWidget(self.lbl_pick)
        lay.addWidget(g)

        # Merge & Cleanup
        g, gl = section("Merge & Cleanup", collapsed=False, icon="merge", key="matclean")
        self.b_std = btn("Standardize  (kill Spec / Bump / Incandescence)", NEUTRAL,
                         tooltip="Apply to every material in the scene", icon="standard")
        gl.addWidget(self.b_std)
        gl.addWidget(hline())
        thr_row = QtWidgets.QHBoxLayout()
        thr_row.addWidget(QtWidgets.QLabel("Color threshold"))
        self.thr_spin = QtWidgets.QDoubleSpinBox()
        self.thr_spin.setRange(0.0, 1.0)
        self.thr_spin.setSingleStep(0.01)
        self.thr_spin.setDecimals(3)
        self.thr_spin.setValue(0.05)
        self.thr_spin.setFixedWidth(80)
        self.thr_spin.setAlignment(Qt.AlignCenter)
        thr_row.addWidget(self.thr_spin)
        thr_row.addStretch()
        gl.addLayout(thr_row)
        self.b_merge_col = btn("Merge Similar Colors", GO, 30, icon="merge")
        self.b_merge_tex = btn("Merge Same Textures", PRIMARY, 30, icon="texture")
        gl.addLayout(self._grid([self.b_merge_col, self.b_merge_tex]))
        self.b_opt_scene = btn("Delete Unused Shaders", DANGER, 28, "Optimize: delete unused shaders + unknown nodes",
                               icon="optimize")
        gl.addWidget(self.b_opt_scene)
        lay.addWidget(g)

        lay.addStretch()
        return w

    # -- TAB: RENAME ------------------------------------------
    def _tab_rename(self):
        w, lay = self._page()

        g, gl = section("Batch Rename", collapsed=False, icon="sec_rename", key="rename")
        form = QtWidgets.QFormLayout()
        form.setSpacing(5)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.f_prefix = QtWidgets.QLineEdit()
        self.f_prefix.setPlaceholderText("e.g.  Prop")
        self.f_name = QtWidgets.QLineEdit()
        self.f_name.setPlaceholderText("e.g.  Chair")
        self.f_padding = QtWidgets.QSpinBox()
        self.f_padding.setRange(0, 6)
        self.f_padding.setValue(3)
        self.f_padding.setFixedWidth(70)
        self.f_padding.setAlignment(Qt.AlignCenter)
        self.cb_sep = QtWidgets.QCheckBox("Underscore  ( Prefix_Name_001 )")
        self.cb_sep.setChecked(True)
        pad_row = QtWidgets.QHBoxLayout()
        pad_row.addWidget(self.f_padding)
        pad_row.addSpacing(8)
        pad_row.addWidget(self.cb_sep)
        pad_row.addStretch()
        form.addRow("Prefix", self.f_prefix)
        form.addRow("Name", self.f_name)
        form.addRow("Padding", pad_row)
        gl.addLayout(form)
        self.b_rename = btn("Rename Selected", GO, 32, icon="rename")
        gl.addWidget(self.b_rename)
        lay.addWidget(g)

        g, gl = section("Remove Text", collapsed=False, icon="remove", key="remove")
        rem_box = QtWidgets.QHBoxLayout()
        self.f_rem_str = QtWidgets.QLineEdit()
        self.f_rem_str.setPlaceholderText("Text to remove (e.g. pasted__)")
        self.b_remove_str = btn("Remove", WARN, 26,
                                "Xoa chuoi chu nay khoi ten cac object dang chon (Enter)", icon="remove")
        self.b_remove_str.setFixedWidth(90)
        rem_box.addWidget(self.f_rem_str)
        rem_box.addWidget(self.b_remove_str)
        gl.addLayout(rem_box)
        lay.addWidget(g)

        g, gl = section("Material Names", collapsed=False, icon="material", key="matname")
        gl.addWidget(label("Name materials of selected objects by color: Red_Mat, "
                           "Transparent_SkyBlue_Mat, <Object>_Mat (textured).", italic=True))
        self.b_rename_mat = btn("Auto-Rename Materials by Color", PRIMARY, 30, icon="material")
        gl.addWidget(self.b_rename_mat)
        lay.addWidget(g)

        lay.addStretch()
        return w

    # -- TAB: EXPORT (Render / Scs / Outfit) -----------------
    def _tab_render(self):
        w, lay = self._page()

        g, gl = section("Scene Setup", collapsed=False, icon="sec_scene", key="setup")
        gl.addWidget(label("Camera 'camera' (18mm)  -  2796 x 2048  -  30 FPS  -  Start frame 1", italic=True))
        self.b_setup = btn("Create Camera + Setup Scene", PRIMARY, 32, icon="camera")
        gl.addWidget(self.b_setup)
        lay.addWidget(g)

        g, gl = section("Duplicate + Group", collapsed=False, icon="sec_process", key="dup")
        gl.addWidget(label("Duplicate selection, unlock attrs, delete history, freeze, "
                           "group as <Type>_<Frame>_Char.", italic=True))
        self.b_dup_scs = btn("Scs_Frame", GO, 32, "Group name: Scs_<frame>_Char", icon="duplicate")
        self.b_dup_icon = btn("Icon_Frame", GO, 32, "Group name: Icon_<frame>_Char", icon="duplicate")
        gl.addLayout(self._grid([self.b_dup_scs, self.b_dup_icon]))
        lay.addWidget(g)

        g, gl = section("Export", collapsed=False, icon="sec_export", key="export")
        gl.addWidget(label("Optimize Scene, select Scs_* / Icon_* / Map / cameras, then Export Selection.",
                           italic=True))
        self.b_export = btn("Optimize, Select + Export", WARN, 34, icon="export")
        gl.addWidget(self.b_export)
        lay.addWidget(g)

        lay.addWidget(self._section_outfit())
        lay.addWidget(self._section_rbxmap())

        lay.addStretch()
        return w

    # -- SECTION: ROBLOX MAP -> MAYA ---------------------------
    def _rbx_path_row(self, key, placeholder, tip, is_dir, filt=""):
        from . import roblox_map as RM
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(4)
        f = QtWidgets.QLineEdit(RM.load(key))
        f.setPlaceholderText(placeholder)
        f.setToolTip(tip)
        b = btn("", NEUTRAL, 26, tip, icon="folder")
        b.setFixedWidth(34)
        row.addWidget(f, 1)
        row.addWidget(b)

        def browse():
            start = f.text().strip() or RM.load("rbxmx")
            start = start if os.path.isdir(start) else os.path.dirname(start)
            if is_dir:
                res = QtWidgets.QFileDialog.getExistingDirectory(self, placeholder, start)
            else:
                res = QtWidgets.QFileDialog.getOpenFileName(self, placeholder, start, filt)[0]
            if res:
                f.setText(os.path.normpath(res))
                RM.save(key, f.text())
                if key == "rbxmx":
                    self._rbx_autofill(force=True)
        b.clicked.connect(browse)
        f.editingFinished.connect(lambda: RM.save(key, f.text().strip()))
        return row, f

    def _section_rbxmap(self):
        g, gl = section("Roblox Map -> Maya", collapsed=False, icon="sec_map", key="rbxmap")
        gl.addWidget(label("Chon file .rbxmx (OBJ + thu muc texture cung ten se tu dien). Bam Build: "
                           "dung mesh that, nhuom texture nhu Studio, xoa mat trung, gop theo phong, "
                           "ha luoi mesh nang, roi import vao scene.", italic=True))
        r, self.f_rbx_file = self._rbx_path_row("rbxmx", "Map .rbxmx", "File map xuat tu Roblox Studio", False,
                                                "Roblox model (*.rbxmx)")
        gl.addLayout(r)
        r, self.f_rbx_obj = self._rbx_path_row("obj", "OBJ tu RobloxVCExport (tuy chon)",
                                               "Co OBJ -> MeshPart / cay / do dac dung mesh that", False,
                                               "OBJ (*.obj)")
        gl.addLayout(r)
        r, self.f_rbx_tex = self._rbx_path_row("tex", "Thu muc texture (tuy chon)",
                                               "Anh dat ten theo asset id, vd 9424540217.png", True)
        gl.addLayout(r)
        r, self.f_rbx_mat = self._rbx_path_row("mattex", "Van tuong / san (tuy chon)",
                                               "Thu muc anh van (vd Poly Haven: laminate_floor_02, floor_tiles_04, "
                                               "dirty_carpet, beige_wall_001, concrete_floor_worn_001).\n"
                                               "Tuong/san theo Material (Wood, CeramicTiles, Carpet, Plaster, Concrete) "
                                               "se duoc gan van, mau van lay theo mau part nhu Studio.", True)
        gl.addLayout(r)
        r, self.f_rbx_out = self._rbx_path_row("out", "Thu muc xuat", "FBX + textures se duoc luu o day", True)
        gl.addLayout(r)
        self.chk_rbx_cartoon = QtWidgets.QCheckBox("Texture cartoon (tu ve van go, gach, ngoi, co... theo Material)")
        self.chk_rbx_asset = QtWidgets.QCheckBox("Moi asset 1 object trong group phong (khong gop ca phong)")
        self.chk_rbx_doors = QtWidgets.QCheckBox("Them cua cho o cua con trong")
        self.chk_rbx_rebuild = QtWidgets.QCheckBox("Dung lai asset hop/vo (cay, bui, chau cay, bon cau...) dang lowpoly")
        self.chk_rbx_missing = QtWidgets.QCheckBox("Nhan dien phong va them do con thieu (tu dau giuong, den ngu...)")
        self.chk_rbx_import = QtWidgets.QCheckBox("Import vao scene sau khi dung")
        for chk, key in ((self.chk_rbx_cartoon, "rbxmap_cartoon"), (self.chk_rbx_asset, "rbxmap_asset"),
                         (self.chk_rbx_doors, "rbxmap_doors"), (self.chk_rbx_rebuild, "rbxmap_rebuild"),
                         (self.chk_rbx_missing, "rbxmap_missing"), (self.chk_rbx_import, "rbxmap_import")):
            chk.setChecked(prefs.get_str(key, "1") == "1")
            chk.toggled.connect(lambda v, k=key: prefs.set_str(k, "1" if v else "0"))
            gl.addWidget(chk)
        self.b_rbx_build = btn("Build Map", WARN, 34,
                               "Chay nen khoang 1-3 phut, Maya van dung duoc. Xem tien do o dong ben duoi.",
                               icon="export")
        gl.addWidget(self.b_rbx_build)
        self.lbl_rbx = label("", color="#9fc59f")
        self.lbl_rbx.setWordWrap(True)
        self.lbl_rbx.setVisible(False)
        gl.addWidget(self.lbl_rbx)
        self.b_rbx_build.clicked.connect(self._rbx_build)
        self.f_rbx_file.editingFinished.connect(lambda: self._rbx_autofill(force=False))
        return g

    def _rbx_autofill(self, force=False):
        from . import roblox_map as RM
        path = self.f_rbx_file.text().strip()
        if not path or not os.path.isfile(path):
            return
        obj, tex, out = RM.guess_inputs(path)
        for f, val, key in ((self.f_rbx_obj, obj, "obj"), (self.f_rbx_tex, tex, "tex"),
                            (self.f_rbx_mat, RM.guess_mattex(path), "mattex"), (self.f_rbx_out, out, "out")):
            if val and (force or not f.text().strip()):
                f.setText(os.path.normpath(val))
                RM.save(key, f.text())

    def _rbx_info(self, text, color="#9fc59f"):
        if not isValid(self):
            return
        self.lbl_rbx.setVisible(bool(text))
        self.lbl_rbx.setStyleSheet("color: %s;" % color)
        self.lbl_rbx.setText(text)

    def _rbx_build(self):
        from . import roblox_map as RM
        rbx = self.f_rbx_file.text().strip()
        if not rbx or not os.path.isfile(rbx):
            cmds.warning("Chon file .rbxmx truoc!")
            return
        self._rbx_autofill(force=False)
        out = self.f_rbx_out.text().strip() or RM.guess_inputs(rbx)[2]
        self.f_rbx_out.setText(out)
        for key, f in (("rbxmx", self.f_rbx_file), ("obj", self.f_rbx_obj), ("tex", self.f_rbx_tex),
                       ("mattex", self.f_rbx_mat), ("out", self.f_rbx_out)):
            RM.save(key, f.text().strip())
        if not os.path.isdir(out):
            os.makedirs(out)

        def on_log(s):
            self._rbx_info("Dang dung...  " + s, "#d8c27a")

        def on_done(ok, res, rep, dt):
            if not isValid(self):
                return
            self.b_rbx_build.setEnabled(True)
            if ok:
                tris = (rep or {}).get("output_tris", "?")
                ph = len((rep or {}).get("placeholders", []))
                msg = "Xong (%ds): %s  |  %s tris" % (dt, os.path.basename(res or ""), tris)
                if ph:
                    msg += "  |  %d hop tam (xem build_report.json)" % ph
                self._rbx_info(msg)
            else:
                self._rbx_info("Loi: %s (xem Script Editor)" % res, "#e08a8a")

        started = RM.build_async(rbx, out, self.f_rbx_obj.text().strip(), self.f_rbx_tex.text().strip(),
                                 self.chk_rbx_import.isChecked(), on_log, on_done,
                                 mattex=self.f_rbx_mat.text().strip(),
                                 cartoon=self.chk_rbx_cartoon.isChecked(),
                                 per_asset=self.chk_rbx_asset.isChecked(),
                                 add_doors=self.chk_rbx_doors.isChecked(),
                                 rebuild=self.chk_rbx_rebuild.isChecked(),
                                 add_missing=self.chk_rbx_missing.isChecked())
        if started:
            self.b_rbx_build.setEnabled(False)
            self._rbx_info("Dang dung... (chay nen, Maya van dung binh thuong)", "#d8c27a")

    # -- SECTION: OUTFIT EXPORT (Bone Local) ------------------
    def _section_outfit(self):
        from . import outfit_export as OE
        g, gl = section("Outfit Export (Bone Local)", collapsed=False, icon="sec_outfit", key="outfit")
        gl.addWidget(label("Each asset -> its own FBX, moved into the local space of its bone "
                           "(pivot = bone). Original objects are not changed.", italic=True))

        # Quy tac: tien to ten -> xuong
        gl.addWidget(QtWidgets.QLabel("Rules   (name prefix  ->  bone)"))
        self.rules_box = QtWidgets.QVBoxLayout()
        self.rules_box.setSpacing(3)
        gl.addLayout(self.rules_box)
        self.rule_rows = []
        for prefix, bone in OE.load_rules():
            self._outfit_add_rule_row(prefix, bone, save=False)
        self.b_rule_add = btn("Add Rule", NEUTRAL, 24, "Them 1 quy tac moi (vd: Wing_ -> Chest)", icon="row_add")
        self.b_rule_reset = btn("Default Rules", NEUTRAL, 24,
                                "Tra ve quy tac mac dinh: Head_/Hair_ -> Head, Back_/Chest_ -> Chest, "
                                "Skirt_ -> Root", icon="refresh")
        gl.addLayout(self._grid([self.b_rule_add, self.b_rule_reset]))
        gl.addWidget(hline())

        # Thu muc export
        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(4)
        self.f_outfit_dir = QtWidgets.QLineEdit(OE.load_dir())
        self.f_outfit_dir.setPlaceholderText("Export folder...")
        self.b_outfit_dir = btn("", NEUTRAL, 26, "Chon thu muc export", icon="folder")
        self.b_outfit_dir.setFixedWidth(34)
        dir_row.addWidget(self.f_outfit_dir, 1)
        dir_row.addWidget(self.b_outfit_dir)
        gl.addLayout(dir_row)

        # Danh sach asset
        self.b_outfit_sel = btn("Add Selected", PRIMARY, 28,
                                "Them mesh dang chon (chon group = lay moi mesh ben trong)", icon="select")
        self.b_outfit_scan = btn("Scan Scene", NEUTRAL, 28,
                                 "Tim moi mesh trong scene co ten khop quy tac", icon="refresh")
        self.b_outfit_del = btn("", NEUTRAL, 28, "Remove selected rows", icon="row_del")
        self.b_outfit_clear = btn("", NEUTRAL, 28, "Clear list", icon="delete")
        for b in (self.b_outfit_del, self.b_outfit_clear):
            b.setFixedWidth(34)
        list_row = QtWidgets.QHBoxLayout()
        list_row.setSpacing(4)
        list_row.addWidget(self.b_outfit_sel, 1)
        list_row.addWidget(self.b_outfit_scan, 1)
        list_row.addWidget(self.b_outfit_del)
        list_row.addWidget(self.b_outfit_clear)
        gl.addLayout(list_row)

        self.outfit_tree = QtWidgets.QTreeWidget()
        self.outfit_tree.setHeaderLabels(["Asset  (= file name)", "Bone"])
        self.outfit_tree.setRootIsDecorated(False)
        self.outfit_tree.setFixedHeight(170)
        sm = getattr(QtWidgets.QAbstractItemView, "SelectionMode", QtWidgets.QAbstractItemView)
        self.outfit_tree.setSelectionMode(sm.ExtendedSelection)
        hdr = self.outfit_tree.header()
        rm = getattr(QtWidgets.QHeaderView, "ResizeMode", QtWidgets.QHeaderView)
        hdr.setSectionResizeMode(0, rm.Stretch)
        hdr.setSectionResizeMode(1, rm.Interactive)
        hdr.resizeSection(1, 130)
        hdr.setStretchLastSection(False)
        self.outfit_tree.setToolTip("Tick = export.  Do = khong tim thay xuong, chon xuong o cot Bone.\n"
                                    "Double-click: chon object trong Maya")
        self.outfit_tree.setStyleSheet(
            "QTreeWidget { background: #1f1f1f; border: 1px solid #3c3c3c; border-radius: 4px; }"
            "QTreeWidget::item { padding: 2px; }"
            "QTreeWidget::item:selected { background: #3d6fa5; color: white; }"
            "QHeaderView::section { background: #383838; color: #ccc; border: none; padding: 3px; }")
        gl.addWidget(self.outfit_tree)

        self.b_outfit_export = btn("Export FBX", WARN, 34,
                                   "Moi asset tick -> 1 file <ten>.fbx (cai dat giong Game Exporter, chi mesh).\n"
                                   "Lam tren ban sao, scene giu nguyen sau khi export.", icon="export")
        gl.addWidget(self.b_outfit_export)
        self.lbl_outfit = label("", color="#9fc59f")
        self.lbl_outfit.setVisible(False)
        gl.addWidget(self.lbl_outfit)
        return g

    # -- TAB: ANIM (Move Keys) --------------------------------
    def _get_btn(self, tip):
        b = btn("", NEUTRAL, 24, tip, icon="get")
        b.setFixedWidth(34)
        return b

    def _tab_anim(self):
        w, lay = self._page()

        g, gl = section("Move Keys", collapsed=False, icon="sec_movekey", key="movekey")
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        self.f_anim_ctrls = QtWidgets.QLineEdit()
        self.f_anim_ctrls.setPlaceholderText("Selected controllers...")
        self.b_get_ctrls = self._get_btn("Lay danh sach controller dang chon")
        self.f_anim_all = QtWidgets.QLineEdit()
        self.f_anim_all.setPlaceholderText("Click arrow = all animCurves")
        self.f_anim_all.setReadOnly(True)
        self.b_all_anim = self._get_btn("Chon toan bo animCurves trong scene (bam lai de bo)")
        self.f_start_key = QtWidgets.QLineEdit()
        self.f_start_key.setPlaceholderText("Start frame")
        self.f_start_key.setEnabled(False)
        self.b_get_sk = self._get_btn("Lay frame hien tai lam Start Key")
        self.b_get_sk.setEnabled(False)
        self.f_end_key = QtWidgets.QLineEdit()
        self.f_end_key.setPlaceholderText("End frame")
        self.f_end_key.setEnabled(False)
        self.b_get_ek = self._get_btn("Lay frame hien tai lam End Key")
        self.b_get_ek.setEnabled(False)
        rows = [("Controls", self.f_anim_ctrls, self.b_get_ctrls),
                ("All anim", self.f_anim_all, self.b_all_anim),
                ("Start key", self.f_start_key, self.b_get_sk),
                ("End key", self.f_end_key, self.b_get_ek)]
        for i, (txt, field, b) in enumerate(rows):
            lb = QtWidgets.QLabel(txt)
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(lb, i, 0)
            grid.addWidget(field, i, 1)
            grid.addWidget(b, i, 2)
        grid.setColumnStretch(1, 1)
        gl.addLayout(grid)

        opt_row = QtWidgets.QHBoxLayout()
        self.cb_use_sek = QtWidgets.QCheckBox("Use Start-End range")
        opt_row.addWidget(self.cb_use_sek)
        opt_row.addStretch()
        opt_row.addWidget(QtWidgets.QLabel("Frames"))
        self.num_keys_spin = QtWidgets.QSpinBox()
        self.num_keys_spin.setRange(1, 999999)
        self.num_keys_spin.setValue(1)
        self.num_keys_spin.setFixedWidth(80)
        self.num_keys_spin.setAlignment(Qt.AlignCenter)
        self.num_keys_spin.setToolTip("So frame dich chuyen moi lan bam")
        opt_row.addWidget(self.num_keys_spin)
        gl.addLayout(opt_row)

        self.b_move_back = btn("Backward", DANGER, 32, "Lui keyframe (-)", icon="back")
        self.b_move_fwd = btn("Forward", GO, 32, "Tien keyframe (+)", icon="fwd")
        gl.addLayout(self._grid([self.b_move_back, self.b_move_fwd]))
        lay.addWidget(g)

        lay.addStretch()
        return w

    # -- CONNECT SIGNALS --------------------------------------
    def _connect(self):
        # update
        self.b_check_upd.clicked.connect(lambda: self.start_update_check(silent=False))
        self.b_do_upd.clicked.connect(self._do_update)
        # Modeling
        self.b_hist.clicked.connect(C.fn_clear_history)
        self.b_freeze.clicked.connect(C.fn_clear_freeze)
        self.b_hf.clicked.connect(C.fn_history_and_freeze)
        self.b_optimize.clicked.connect(C.fn_optimize_scene)
        self.b_loc2grp.clicked.connect(C.fn_locators_to_groups)
        self.b_remove_str.clicked.connect(lambda: C.fn_remove_string_from_names(self.f_rem_str.text().strip()))
        self.f_rem_str.returnPressed.connect(lambda: C.fn_remove_string_from_names(self.f_rem_str.text().strip()))
        self.b_snap.clicked.connect(C.fn_snap_objects)
        self.b_piv_bot.clicked.connect(C.fn_pivot_bottom)
        self.b_piv_ctr.clicked.connect(C.fn_pivot_center)
        self.b_piv_bot_r.clicked.connect(C.fn_pivot_bottom_reset)
        self.b_piv_ctr_r.clicked.connect(C.fn_pivot_center_reset)
        self.b_loc_pivot.clicked.connect(self._do_loc_pivots)
        self.f_loc_grp.returnPressed.connect(self._do_loc_pivots)
        self.b_rename.clicked.connect(self._do_rename)
        # Clean Map
        for b, d in ((self.b_face_top, "top"), (self.b_face_bottom, "bottom"),
                     (self.b_face_front, "front"), (self.b_face_back, "back"),
                     (self.b_face_right, "right"), (self.b_face_left, "left")):
            b.clicked.connect(lambda _=False, d=d: C.fn_select_faces_by_normal(d, self.angle_spin.value()))
        self.b_del_faces.clicked.connect(C.fn_delete_selected_faces)
        self.b_quad_merge.clicked.connect(lambda: C.fn_clean_quad_and_merge())
        self.b_align.clicked.connect(self._do_align)
        for b, ax, deg in self.rot_btns:
            b.clicked.connect(lambda _=False, ax=ax, deg=deg: self._do_rot90(ax, deg))
        # Materials
        self.b_refresh.clicked.connect(self._refresh_mat_info)
        self.b_copy_hex.clicked.connect(C.fn_copy_hex_palette)
        self.b_rename_mat.clicked.connect(C.fn_rename_mat_by_color)
        self.b_select_similar.clicked.connect(C.fn_select_similar_colors)
        self.b_pick_mat.clicked.connect(self._pick_get)
        self.b_sel_same.clicked.connect(self._pick_select_same)
        self.b_assign_mat.clicked.connect(self._pick_assign)
        self.b_pick_del.clicked.connect(self._pick_remove)
        self.b_pick_clear.clicked.connect(self._pick_clear)
        self.pick_list.itemDoubleClicked.connect(self._pick_select_node)
        self.b_std.clicked.connect(C.fn_standardize_attrs)
        self.b_merge_col.clicked.connect(lambda: C.fn_merge_similar(self.thr_spin.value()))
        self.b_merge_tex.clicked.connect(C.fn_merge_textures)
        self.b_opt_scene.clicked.connect(C.fn_optimize_scene_mats)
        # Render
        self.b_setup.clicked.connect(C.fn_setup_camera)
        self.b_dup_scs.clicked.connect(C.fn_dup_scs)
        self.b_dup_icon.clicked.connect(C.fn_dup_icon)
        self.b_export.clicked.connect(C.fn_export)
        # Outfit Export
        self.b_rule_add.clicked.connect(lambda: self._outfit_add_rule_row("", ""))
        self.b_rule_reset.clicked.connect(self._outfit_reset_rules)
        self.b_outfit_dir.clicked.connect(self._outfit_browse)
        self.f_outfit_dir.editingFinished.connect(self._outfit_save_dir)
        self.b_outfit_sel.clicked.connect(self._outfit_add_selected)
        self.b_outfit_scan.clicked.connect(self._outfit_scan)
        self.b_outfit_del.clicked.connect(self._outfit_remove)
        self.b_outfit_clear.clicked.connect(self._outfit_clear)
        self.outfit_tree.itemDoubleClicked.connect(self._outfit_select_node)
        self.b_outfit_export.clicked.connect(self._outfit_export)
        # Animation
        self.b_get_ctrls.clicked.connect(self._anim_get_ctrls)
        self.b_all_anim.clicked.connect(self._anim_select_all)
        self.cb_use_sek.toggled.connect(self._anim_toggle_sek)
        self.b_get_sk.clicked.connect(self._anim_set_sk_cur)
        self.b_get_ek.clicked.connect(self._anim_set_ek_cur)
        self.b_move_fwd.clicked.connect(lambda: self._do_move_keys(1))
        self.b_move_back.clicked.connect(lambda: self._do_move_keys(-1))

    # -- UPDATE -----------------------------------------------
    def start_update_check(self, silent=True):
        self.b_check_upd.setEnabled(False)

        def _done(newer, remote, err):
            if not isValid(self):
                return
            self.b_check_upd.setEnabled(True)
            if err:
                print("[MultiTool] Update check failed: %s" % err)
                if not silent:
                    QtWidgets.QMessageBox.warning(self, "Update", "Khong ket noi duoc GitHub:\n%s" % err)
                return
            if newer:
                self._remote_manifest = remote
                log = remote.get("changelog", "")
                self.upd_lbl.setText("Co ban moi v%s (dang dung v%s)%s" % (
                    remote.get("version"), config.local_version(), ("\n" + log) if log else ""))
                self.upd_bar.setVisible(True)
            elif not silent:
                QtWidgets.QMessageBox.information(
                    self, "Update", "Ban dang dung ban moi nhat (v%s)." % config.local_version())

        updater.check_update_async(_done)

    def _do_update(self):
        self.b_do_upd.setEnabled(False)
        self.b_do_upd.setText("Updating...")
        QtWidgets.QApplication.processEvents()
        try:
            n = updater.do_update(self._remote_manifest)
            print("[MultiTool] Updated %d file(s). Reopening..." % n)
        except Exception as e:
            self.b_do_upd.setEnabled(True)
            self.b_do_upd.setText("Update Now")
            QtWidgets.QMessageBox.critical(self, "Update", "Update that bai:\n%s" % e)

    # -- ANIMATION HELPERS ------------------------------------
    def _anim_get_ctrls(self):
        sel = cmds.ls(sl=True) or []
        self.f_anim_ctrls.setText(" ".join(sel))
        if sel:
            self.f_anim_all.setText("")

    def _anim_select_all(self):
        if self.f_anim_all.text():
            self.f_anim_all.setText("")
        else:
            self.f_anim_ctrls.setText("")
            self.f_anim_all.setText("Selected All Anim")
            curves = cmds.ls(type="animCurve") or []
            if curves:
                cmds.select(curves, r=True)

    def _anim_toggle_sek(self, checked):
        for wdg in (self.f_start_key, self.f_end_key, self.b_get_sk, self.b_get_ek):
            wdg.setEnabled(checked)
        if checked:
            self.f_start_key.setText(str(int(cmds.currentTime(q=True))))
            self.f_end_key.setText(str(int(cmds.playbackOptions(q=True, aet=True))))
        else:
            self.f_start_key.setText("")
            self.f_end_key.setText("")

    def _anim_set_sk_cur(self):
        if self.cb_use_sek.isChecked():
            self.f_start_key.setText(str(int(cmds.currentTime(q=True))))

    def _anim_set_ek_cur(self):
        if self.cb_use_sek.isChecked():
            self.f_end_key.setText(str(int(cmds.currentTime(q=True))))

    def _do_move_keys(self, direction):
        is_all = bool(self.f_anim_all.text().strip())
        targets = [] if is_all else self.f_anim_ctrls.text().strip().split()
        use_sek = self.cb_use_sek.isChecked()
        new_end = C.fn_shift_keys(
            targets=targets, is_all_anim=is_all, use_sek=use_sek,
            start_frame=self.f_start_key.text().strip(),
            end_frame=self.f_end_key.text().strip(),
            offset=self.num_keys_spin.value() * direction)
        if use_sek and new_end not in (None, ""):
            try:
                self.f_end_key.setText(str(int(float(new_end))))
            except ValueError:
                pass

    def _do_loc_pivots(self):
        name = C.safe_node_name(self.f_loc_grp.text(), "Pivot_Locators")
        self.f_loc_grp.setText(name)        # hien ten da sua (vd: 'Door Locator' -> 'Door_Locator')
        C.fn_locators_at_pivots(name)

    # -- MATERIAL PICKER --------------------------------------
    def _pick_names(self):
        return [self.pick_list.item(i).data(Qt.UserRole) for i in range(self.pick_list.count())]

    def _pick_info(self, text):
        self.lbl_pick.setVisible(bool(text))
        self.lbl_pick.setText(text)

    def _pick_get(self):
        from . import picker
        mats = picker.fn_get_materials_from_selection()
        existing = self._pick_names()
        last = None
        for m in mats:
            if m in existing:
                last = self.pick_list.item(existing.index(m))
                continue
            item = QtWidgets.QListWidgetItem("%s   (%s)" % (m, cmds.nodeType(m)))
            item.setData(Qt.UserRole, m)
            item.setIcon(_color_icon(m))
            self.pick_list.addItem(item)
            last = item
        if last:
            self.pick_list.setCurrentItem(last)
        self._pick_info("Found: " + (", ".join(mats) if mats else "no material"))

    def _pick_select_same(self):
        from . import picker
        n = picker.fn_select_faces_same_material(self.chk_same_scene.isChecked())
        self._pick_info("Selected %s face(s) with the same material" % n if n else "No faces selected")

    def _pick_assign(self):
        from . import picker
        item = self.pick_list.currentItem()
        if not item:
            cmds.warning("Choose a material in the list first.")
            return
        mat = item.data(Qt.UserRole)
        if picker.fn_assign_material(mat):
            self._pick_info("Assigned: " + mat)

    def _pick_remove(self):
        row = self.pick_list.currentRow()
        if row >= 0:
            self.pick_list.takeItem(row)

    def _pick_clear(self):
        self.pick_list.clear()
        self._pick_info("")

    def _pick_select_node(self, item):
        mat = item.data(Qt.UserRole)
        if cmds.objExists(mat):
            cmds.select(mat, replace=True)

    # -- OUTFIT EXPORT ----------------------------------------
    def _outfit_add_rule_row(self, prefix="", bone="", save=True):
        roww = QtWidgets.QWidget()
        hl = QtWidgets.QHBoxLayout(roww)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        f_pre = QtWidgets.QLineEdit(prefix)
        f_pre.setPlaceholderText("Prefix (vd: Wing_)")
        f_pre.setToolTip("Asset co ten bat dau bang chu nay (khong phan biet hoa thuong)")
        arrow = QtWidgets.QLabel()
        arrow.setPixmap(icons.get("fwd").pixmap(12, 12))
        f_bone = QtWidgets.QLineEdit(bone)
        f_bone.setPlaceholderText("Bone (vd: Chest)")
        f_bone.setToolTip("Ten xuong (bo namespace). Khong co thi thu them '_M' (AdvancedSkeleton).")
        b_del = btn("", NEUTRAL, 24, "Xoa quy tac nay", icon="row_del")
        b_del.setFixedWidth(30)
        hl.addWidget(f_pre, 1)
        hl.addWidget(arrow)
        hl.addWidget(f_bone, 1)
        hl.addWidget(b_del)
        self.rules_box.addWidget(roww)
        rec = (roww, f_pre, f_bone)
        self.rule_rows.append(rec)
        f_pre.editingFinished.connect(self._outfit_rules_changed)
        f_bone.editingFinished.connect(self._outfit_rules_changed)
        b_del.clicked.connect(lambda _=False, r=rec: self._outfit_del_rule_row(r))
        if save:
            self._outfit_rules_changed()
            if not prefix:
                f_pre.setFocus()

    def _outfit_del_rule_row(self, rec):
        if rec in self.rule_rows:
            self.rule_rows.remove(rec)
            rec[0].setParent(None)
            rec[0].deleteLater()
            self._outfit_rules_changed()

    def _outfit_rules(self):
        return [(p.text().strip(), b.text().strip()) for _, p, b in self.rule_rows if p.text().strip()]

    def _outfit_rules_changed(self):
        from . import outfit_export as OE
        OE.save_rules(self._outfit_rules())
        self._outfit_reapply_rules()

    def _outfit_reset_rules(self):
        from . import outfit_export as OE
        for rec in list(self.rule_rows):
            rec[0].setParent(None)
            rec[0].deleteLater()
        self.rule_rows = []
        for prefix, bone in OE.DEFAULT_RULES:
            self._outfit_add_rule_row(prefix, bone, save=False)
        self._outfit_rules_changed()

    def _outfit_browse(self):
        start = self.f_outfit_dir.text().strip() or cmds.workspace(q=True, rootDirectory=True)
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Outfit export folder", start)
        if d:
            self.f_outfit_dir.setText(d)
            self._outfit_save_dir()

    def _outfit_save_dir(self):
        from . import outfit_export as OE
        OE.save_dir(self.f_outfit_dir.text().strip())

    def _outfit_items(self):
        return [self.outfit_tree.topLevelItem(i) for i in range(self.outfit_tree.topLevelItemCount())]

    def _outfit_combo(self, item):
        return self.outfit_tree.itemWidget(item, 1)

    def _outfit_mark(self, item):
        """To do dong khong tim thay xuong."""
        from . import outfit_export as OE
        combo = self._outfit_combo(item)
        ok = bool(OE.find_bone(combo.currentText()))
        item.setForeground(0, QtGui.QBrush(QtGui.QColor("#e0e0e0" if ok else "#ff7b7b")))
        combo.setStyleSheet("" if ok else "QComboBox { border: 1px solid #b04848; color: #ff9b9b; }")

    def _outfit_add_assets(self, assets):
        from . import outfit_export as OE
        rules = self._outfit_rules()
        joints = OE.scene_joints()
        existing = [it.data(0, Qt.UserRole) for it in self._outfit_items()]
        added = 0
        for a in assets:
            if a in existing:
                continue
            item = QtWidgets.QTreeWidgetItem([OE.short_name(a), ""])
            item.setData(0, Qt.UserRole, a)
            item.setToolTip(0, a)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked)
            self.outfit_tree.addTopLevelItem(item)
            combo = QtWidgets.QComboBox()
            combo.setEditable(True)
            combo.addItems([""] + joints)
            combo.setCurrentText(OE.bone_for_asset(a, rules))
            combo.setProperty("manual", False)
            combo.setToolTip("Xuong dung lam goc toa do cho asset nay")
            self.outfit_tree.setItemWidget(item, 1, combo)
            combo.activated.connect(lambda _=0, c=combo, it=item: self._outfit_bone_edited(c, it))
            combo.lineEdit().editingFinished.connect(lambda c=combo, it=item: self._outfit_bone_edited(c, it))
            self._outfit_mark(item)
            added += 1
        self._outfit_info("Added %d asset(s), %d in list" % (added, self.outfit_tree.topLevelItemCount()))

    def _outfit_bone_edited(self, combo, item):
        combo.setProperty("manual", True)        # chinh tay -> khong bi quy tac ghi de
        self._outfit_mark(item)

    def _outfit_reapply_rules(self):
        from . import outfit_export as OE
        rules = self._outfit_rules()
        for it in self._outfit_items():
            combo = self._outfit_combo(it)
            if combo is not None and not combo.property("manual"):
                combo.setCurrentText(OE.bone_for_asset(it.data(0, Qt.UserRole), rules))
                self._outfit_mark(it)

    def _outfit_add_selected(self):
        from . import outfit_export as OE
        assets = OE.assets_from_selection()
        if not assets:
            cmds.warning("Select mesh objects (or groups) first!")
            return
        self._outfit_add_assets(assets)

    def _outfit_scan(self):
        from . import outfit_export as OE
        assets = OE.assets_from_scene(self._outfit_rules())
        if not assets:
            self._outfit_info("No mesh in scene matches the rules")
            return
        self._outfit_add_assets(assets)

    def _outfit_remove(self):
        for it in self.outfit_tree.selectedItems():
            self.outfit_tree.takeTopLevelItem(self.outfit_tree.indexOfTopLevelItem(it))

    def _outfit_clear(self):
        self.outfit_tree.clear()
        self._outfit_info("")

    def _outfit_select_node(self, item, col=0):
        node = item.data(0, Qt.UserRole)
        if cmds.objExists(node):
            cmds.select(node, replace=True)

    def _outfit_info(self, text):
        self.lbl_outfit.setVisible(bool(text))
        self.lbl_outfit.setText(text)

    def _outfit_export(self):
        from . import outfit_export as OE
        folder = self.f_outfit_dir.text().strip()
        if not folder or not os.path.isdir(folder):
            self._outfit_browse()
            folder = self.f_outfit_dir.text().strip()
            if not folder:
                return
        items = []
        for it in self._outfit_items():
            if it.checkState(0) == Qt.Checked:
                items.append((it.data(0, Qt.UserRole), self._outfit_combo(it).currentText().strip()))
        if not items:
            cmds.warning("Nothing ticked to export!")
            return
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done, skipped = OE.export_items(items, folder)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        for it in self._outfit_items():
            self._outfit_mark(it)
        msg = "Exported %d FBX" % len(done)
        if skipped:
            msg += "  |  skipped %d (see Script Editor)" % len(skipped)
        self._outfit_info(msg)

    # -- AUTO ALIGN AXIS --------------------------------------
    def _do_align(self):
        from . import align
        rep = align.run_align(
            mode=["auto", "yaw"][self.cb_align_mode.currentIndex()],
            up=["nearest", "flat_down", "longest_y"][self.cb_align_up.currentIndex()],
            per_object=self.cb_align_scope.currentIndex() == 0,
            freeze=self.chk_align_freeze.isChecked(),
            center_pivot=self.chk_align_pivot.isChecked())
        if rep:
            self.lbl_align.setVisible(True)
            self.lbl_align.setText("\n".join(rep[:12]) + ("\n..." if len(rep) > 12 else ""))

    def _do_rot90(self, axis, deg):
        from . import align
        align.run_rot90(axis, deg, freeze=self.chk_align_freeze.isChecked())

    def _do_rename(self):
        C.fn_rename(self.f_prefix.text().strip(), self.f_name.text().strip(),
                    self.f_padding.value(), self.cb_sep.isChecked())

    # -- MATERIAL INFO REFRESH --------------------------------
    def _refresh_mat_info(self):
        while self.mat_tabs.count():
            wdg = self.mat_tabs.widget(0)
            self.mat_tabs.removeTab(0)
            if wdg:
                wdg.deleteLater()

        for mat in C._sel_mats():
            a, c = C._get_mat_color(mat)
            if not a or c is None:
                continue
            r, g, b = c
            ri, gi, bi = int(r * 255), int(g * 255), int(b * 255)

            tab = QtWidgets.QWidget()
            tl = QtWidgets.QVBoxLayout(tab)
            tl.setSpacing(5)
            tl.setContentsMargins(6, 6, 6, 6)
            swatch = QtWidgets.QLabel()
            swatch.setFixedHeight(28)
            tl.addWidget(swatch)
            form = QtWidgets.QFormLayout()
            form.setSpacing(4)
            hf = QtWidgets.QLineEdit(C._rgb_to_hex(r, g, b))
            rf = QtWidgets.QLineEdit("%d, %d, %d" % (ri, gi, bi))
            form.addRow("HEX :", hf)
            form.addRow("RGB :", rf)
            tl.addLayout(form)
            _set_swatch(swatch, ri, gi, bi)

            hf.editingFinished.connect(_mk_hex(mat, a, hf, rf, swatch))
            rf.editingFinished.connect(_mk_rgb(mat, a, hf, rf, swatch))
            self.mat_tabs.addTab(tab, icons.get("material"), mat)

        if not self.mat_tabs.count():
            hint = label("Select an object to inspect / edit its material colors.", italic=True)
            hint.setAlignment(Qt.AlignCenter)
            self.mat_tabs.addTab(hint, "No material")


def _color_icon(mat):
    """O mau nho cho item trong danh sach Material Picker."""
    pm = QtGui.QPixmap(14, 14)
    try:
        _, c = C._get_mat_color(mat)
    except Exception:
        c = None
    if c is None:
        pm.fill(QtGui.QColor(90, 90, 90))
    else:
        pm.fill(QtGui.QColor(*[max(0, min(255, int(v * 255))) for v in c]))
    return QtGui.QIcon(pm)


def _set_swatch(sw, r, g, b):
    sw.setStyleSheet("background: rgb(%d,%d,%d); border-radius: 4px; border: 1px solid #888;" % (r, g, b))


# swatch truyen vao tham so -> moi tab cap nhat dung o mau cua no
def _mk_hex(m, attr, hfield, rfield, swatch):
    def _fn():
        v = hfield.text().strip().lstrip("#")
        if len(v) != 6:
            return
        try:
            nr, ng, nb = C._hex_to_rgb("#" + v)
            cmds.setAttr("%s.%s" % (m, attr), nr, ng, nb)
            rfield.setText("%d, %d, %d" % (nr * 255, ng * 255, nb * 255))
            _set_swatch(swatch, int(nr * 255), int(ng * 255), int(nb * 255))
        except Exception as e:
            print("[HEX err] %s" % e)
    return _fn


def _mk_rgb(m, attr, hfield, rfield, swatch):
    def _fn():
        try:
            parts = [float(x.strip()) for x in rfield.text().split(",")]
            if len(parts) != 3:
                return
            nr, ng, nb = parts[0] / 255.0, parts[1] / 255.0, parts[2] / 255.0
            cmds.setAttr("%s.%s" % (m, attr), nr, ng, nb)
            hfield.setText(C._rgb_to_hex(nr, ng, nb))
            _set_swatch(swatch, int(nr * 255), int(ng * 255), int(nb * 255))
        except Exception as e:
            print("[RGB err] %s" % e)
    return _fn


# =============================================================
#  LAUNCH
# =============================================================

def close_all():
    for w in QtWidgets.QApplication.topLevelWidgets():
        try:
            if w.objectName() == WINDOW_ID or "MultiTool Ultimate" in w.windowTitle():
                if hasattr(w, "_kill_job"):
                    w._kill_job()
                w.close()
                w.deleteLater()
        except Exception:
            pass


def launch(check_update=True):
    close_all()
    win = MultiToolWindow()
    win.show()
    if check_update:
        win.start_update_check(silent=True)
    return win
