# -*- coding: utf-8 -*-
"""Cua so chinh MultiTool Ultimate."""
import maya.cmds as cmds

from .qt import QtWidgets, QtCore, QtGui, Qt, maya_main_window, isValid
from .widgets import btn, section, hline, label, scrolled, GLOBAL_STYLE
from . import icons, config, updater
from . import core as C

WINDOW_ID = "MultiToolUltimate_MainWindow_Unique"


class MultiToolWindow(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super(MultiToolWindow, self).__init__(parent or maya_main_window())
        self.setObjectName(WINDOW_ID)
        self.setWindowTitle("%s  |  v%s" % (config.APP_NAME, config.local_version()))
        self.setMinimumWidth(400)
        self.resize(400, 720)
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

    # -- root layout ------------------------------------------
    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(4)

        # Header: title + version + nut update
        head = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(config.APP_NAME)
        title.setStyleSheet("font-size: 13px; font-weight: bold; color: #8ab4f8; padding: 4px;")
        self.ver_lbl = QtWidgets.QLabel("v" + config.local_version())
        self.ver_lbl.setStyleSheet("color: #888;")
        self.b_check_upd = btn("Check Update", (.24, .30, .40), 24,
                               "Kiem tra ban moi tren GitHub", icon="refresh")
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
        self.b_do_upd = btn("Update Now", (.22, .52, .28), 26, icon="update")
        ub.addWidget(self.upd_lbl, 1)
        ub.addWidget(self.b_do_upd)
        self.upd_bar.setVisible(False)
        root.addWidget(self.upd_bar)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setIconSize(QtCore.QSize(14, 14))
        self.tabs.setUsesScrollButtons(False)
        self.tabs.addTab(scrolled(self._tab_modeling()), icons.get("tab_model"), "Modeling")
        self.tabs.addTab(scrolled(self._tab_rename()), icons.get("tab_rename"), "Rename")
        self.tabs.addTab(scrolled(self._tab_render()), icons.get("tab_render"), "Render / SCS")
        self.tabs.addTab(scrolled(self._tab_anim()), icons.get("tab_anim"), "Anim")
        root.addWidget(self.tabs)

        foot = QtWidgets.QLabel("by %s  -  github.com/%s/%s" % (
            config.AUTHOR, config.GITHUB_OWNER, config.GITHUB_REPO))
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet("color: #666; font-size: 10px;")
        root.addWidget(foot)

    # -- TAB 1: MODELING --------------------------------------
    def _tab_modeling(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(8, 8, 8, 8)

        # Clean Scene
        g, gl = section("Clean Scene", icon="sec_clean")
        row = QtWidgets.QHBoxLayout()
        self.b_hist = btn("Delete History", (.28, .28, .28), tooltip="Deletes construction history on selected", icon="history")
        self.b_freeze = btn("Freeze Transforms", (.28, .28, .28), tooltip="Freezes transforms on selected", icon="freeze")
        row.addWidget(self.b_hist)
        row.addWidget(self.b_freeze)
        gl.addLayout(row)
        self.b_hf = btn("History + Freeze", (.22, .42, .22), 32, "Delete history then freeze transforms", icon="hist_freeze")
        self.b_optimize = btn("Optimize Scene", (.48, .18, .18), 32, "Runs Maya Optimize Scene", icon="optimize")
        gl.addWidget(self.b_hf)
        gl.addWidget(self.b_optimize)
        lay.addWidget(g)

        # Pivot & Snap
        g3, gl3 = section("Pivot & Snap", icon="sec_pivot")
        gl3.addWidget(label("Snap objects (First = reference -> others snap):", italic=True))
        self.b_snap = btn("Snap (First -> Others)", (.22, .33, .50), 30, icon="snap")
        gl3.addWidget(self.b_snap)
        gl3.addWidget(hline())
        gl3.addWidget(label("Move pivot in place:", italic=True))
        row2 = QtWidgets.QHBoxLayout()
        self.b_piv_bot = btn("Pivot - Bottom", (.28, .28, .45), icon="pivot")
        self.b_piv_ctr = btn("Pivot - Center", (.28, .28, .45), icon="pivot")
        row2.addWidget(self.b_piv_bot)
        row2.addWidget(self.b_piv_ctr)
        gl3.addLayout(row2)
        gl3.addWidget(label("Move pivot + reset object to world origin:", italic=True))
        row3 = QtWidgets.QHBoxLayout()
        self.b_piv_bot_r = btn("Bottom + Origin", (.38, .22, .44), tooltip="Pivot bottom, move to (0,0,0)", icon="origin")
        self.b_piv_ctr_r = btn("Center + Origin", (.38, .22, .44), tooltip="Pivot center, move to (0,0,0)", icon="origin")
        row3.addWidget(self.b_piv_bot_r)
        row3.addWidget(self.b_piv_ctr_r)
        gl3.addLayout(row3)
        lay.addWidget(g3)

        # Color & Materials
        g_mat, gl_mat = section("Color & Materials", icon="sec_mat")
        sync_row = QtWidgets.QHBoxLayout()
        self.live_sync_cb = QtWidgets.QCheckBox("Live Sync")
        self.live_sync_cb.setChecked(True)
        self.b_refresh = btn("Refresh", (.22, .33, .50), icon="refresh")
        self.b_refresh.setMaximumWidth(110)
        sync_row.addWidget(self.live_sync_cb)
        sync_row.addStretch()
        sync_row.addWidget(self.b_refresh)
        gl_mat.addLayout(sync_row)

        self.mat_tabs = QtWidgets.QTabWidget()
        self.mat_tabs.setMinimumHeight(120)
        self.mat_tabs.setStyleSheet(
            "QTabBar::tab { padding: 4px 10px; font-size: 10px; }"
            "QTabBar::tab:selected { background: #3a5f8a; }")
        gl_mat.addWidget(self.mat_tabs)

        self.b_copy_hex = btn('Copy Hex Palette  ["#..","#.."]', (.24, .24, .40), 30, icon="copy")
        gl_mat.addWidget(self.b_copy_hex)
        gl_mat.addWidget(hline())
        self.b_select_similar = btn("Select All Objects with Similar Color", (.42, .38, .22), 30, icon="select")
        gl_mat.addWidget(self.b_select_similar)
        gl_mat.addWidget(hline())
        gl_mat.addWidget(label("Material Optimization & Cleanup:", italic=True))
        self.b_std = btn("Standardize  (Kill Specs / Bumps / Incandescence)", (.50, .28, .28), 30, icon="standard")
        gl_mat.addWidget(self.b_std)

        thr_row = QtWidgets.QHBoxLayout()
        thr_row.addWidget(QtWidgets.QLabel("Color Threshold :"))
        self.thr_spin = QtWidgets.QDoubleSpinBox()
        self.thr_spin.setRange(0.0, 1.0)
        self.thr_spin.setSingleStep(0.01)
        self.thr_spin.setDecimals(3)
        self.thr_spin.setValue(0.05)
        self.thr_spin.setMinimumWidth(80)
        self.thr_spin.setMaximumWidth(90)
        self.thr_spin.setAlignment(Qt.AlignCenter)
        thr_row.addWidget(self.thr_spin)
        thr_row.addStretch()
        gl_mat.addLayout(thr_row)

        self.b_merge_col = btn("MERGE  Similar Colors", (.18, .48, .28), 34, icon="merge")
        self.b_merge_tex = btn("MERGE  Identical Textures", (.28, .38, .50), 30, icon="texture")
        self.b_opt_scene = btn("OPTIMIZE SCENE  (Delete Unused Shaders)", (.58, .18, .18), 30, icon="optimize")
        gl_mat.addWidget(self.b_merge_col)
        gl_mat.addWidget(self.b_merge_tex)
        gl_mat.addWidget(self.b_opt_scene)
        lay.addWidget(g_mat)

        # Clean Map
        g5, gl5 = section("Clean Map", icon="sec_map")
        gl5.addWidget(label("Select Faces by World Normal Direction:", italic=True))
        ang_row = QtWidgets.QHBoxLayout()
        ang_row.addWidget(QtWidgets.QLabel("Angle Tolerance :"))
        self.angle_spin = QtWidgets.QSpinBox()
        self.angle_spin.setRange(1, 90)
        self.angle_spin.setValue(45)
        self.angle_spin.setSuffix(" deg")
        self.angle_spin.setMinimumWidth(80)
        self.angle_spin.setMaximumWidth(90)
        self.angle_spin.setAlignment(Qt.AlignCenter)
        self.angle_spin.setToolTip("Faces within this many degrees of the chosen direction\n"
                                   "will be selected  (45 = roughly a quarter-sphere).")
        ang_row.addWidget(self.angle_spin)
        ang_row.addStretch()
        gl5.addLayout(ang_row)

        dir_grid = QtWidgets.QGridLayout()
        dir_grid.setSpacing(4)
        self.b_face_top = btn("Top", (.28, .38, .52), tooltip="+Y normal", icon="dir_top")
        self.b_face_bottom = btn("Bottom", (.28, .38, .52), tooltip="-Y normal", icon="dir_bottom")
        self.b_face_front = btn("Front", (.22, .50, .36), tooltip="+Z normal", icon="dir_front")
        self.b_face_back = btn("Back", (.22, .50, .36), tooltip="-Z normal", icon="dir_back")
        self.b_face_right = btn("Right", (.48, .34, .22), tooltip="+X normal", icon="dir_right")
        self.b_face_left = btn("Left", (.48, .34, .22), tooltip="-X normal", icon="dir_left")
        dir_grid.addWidget(self.b_face_top, 0, 0)
        dir_grid.addWidget(self.b_face_bottom, 0, 1)
        dir_grid.addWidget(self.b_face_front, 1, 0)
        dir_grid.addWidget(self.b_face_back, 1, 1)
        dir_grid.addWidget(self.b_face_right, 2, 0)
        dir_grid.addWidget(self.b_face_left, 2, 1)
        gl5.addLayout(dir_grid)
        self.b_del_faces = btn("Delete Selected Faces", (.55, .16, .16), 32,
                               tooltip="Delete currently selected face components", icon="delete")
        gl5.addWidget(self.b_del_faces)
        gl5.addWidget(hline())
        gl5.addWidget(label("Auto Clean Mesh (Quads 30 deg + Merge Vertices 0.01):", italic=True))
        self.b_quad_merge = btn("Quad && Merge Vertices", (.20, .46, .48), 38,
                                tooltip="Chuyen luoi ve Quads (30 deg) va gop diem (Merge Vertices 0.01)", icon="quad")
        gl5.addWidget(self.b_quad_merge)

        # Auto Align Axis
        gl5.addWidget(hline())
        gl5.addWidget(label("Auto Align Axis - rotate objects back to world axes.\n"
                            "Tip: select a few flat faces as reference if the result is off.",
                            italic=True))
        al_form = QtWidgets.QFormLayout()
        al_form.setSpacing(5)
        self.cb_align_mode = QtWidgets.QComboBox()
        self.cb_align_mode.addItems(["All 3 axes (auto)", "Only around Y (keep tilt)"])
        self.cb_align_up = QtWidgets.QComboBox()
        self.cb_align_up.addItems(["Least rotation (nearest)",
                                   "Largest flat face down",
                                   "Longest side up (Y)"])
        self.cb_align_scope = QtWidgets.QComboBox()
        self.cb_align_scope.addItems(["Each object separately", "Whole selection as one"])
        al_form.addRow("Rotate :", self.cb_align_mode)
        al_form.addRow("Up :", self.cb_align_up)
        al_form.addRow("Scope :", self.cb_align_scope)
        gl5.addLayout(al_form)
        self.chk_align_freeze = QtWidgets.QCheckBox("Freeze rotate after aligning (bake into vertices)")
        self.chk_align_pivot = QtWidgets.QCheckBox("Center pivot")
        self.chk_align_pivot.setChecked(True)
        gl5.addWidget(self.chk_align_freeze)
        gl5.addWidget(self.chk_align_pivot)
        self.b_align = btn("ALIGN AXIS TO WORLD", (.18, .44, .64), 38,
                           "Tu tim huong chuan cua object va xoay ve truc world", icon="align")
        gl5.addWidget(self.b_align)

        gl5.addWidget(label("Quick rotate 90 deg (around bounding box center):", italic=True))
        rot_grid = QtWidgets.QGridLayout()
        rot_grid.setSpacing(4)
        self.rot_btns = []
        for col, ax in enumerate("xyz"):
            rgb = {"x": (.50, .26, .26), "y": (.26, .46, .28), "z": (.26, .34, .54)}[ax]
            for row, deg in enumerate((90, -90)):
                b = btn("%s %+d" % (ax.upper(), deg), rgb, 26, icon="rot")
                rot_grid.addWidget(b, row, col)
                self.rot_btns.append((b, ax, deg))
        gl5.addLayout(rot_grid)
        self.lbl_align = label("", color="#9fc59f")
        gl5.addWidget(self.lbl_align)
        lay.addWidget(g5)

        lay.addStretch()
        return w

    # -- TAB 2: RENAME ----------------------------------------
    def _tab_rename(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(8, 8, 8, 8)

        # Batch rename
        g, gl = section("Batch Rename", collapsed=False, icon="sec_rename")
        form = QtWidgets.QFormLayout()
        form.setSpacing(5)
        self.f_prefix = QtWidgets.QLineEdit()
        self.f_prefix.setPlaceholderText("e.g.  Prop")
        self.f_name = QtWidgets.QLineEdit()
        self.f_name.setPlaceholderText("e.g.  Chair")
        self.f_padding = QtWidgets.QSpinBox()
        self.f_padding.setRange(0, 6)
        self.f_padding.setValue(3)
        self.f_padding.setMinimumWidth(80)
        self.f_padding.setMaximumWidth(90)
        self.f_padding.setAlignment(Qt.AlignCenter)
        pad_row = QtWidgets.QHBoxLayout()
        pad_row.addWidget(self.f_padding)
        pad_row.addStretch()
        self.cb_sep = QtWidgets.QCheckBox("Use underscore separator  ( Prefix_Name_001 )")
        self.cb_sep.setChecked(True)
        form.addRow("Prefix :", self.f_prefix)
        form.addRow("New Name :", self.f_name)
        form.addRow("Padding :", pad_row)
        gl.addLayout(form)
        gl.addWidget(self.cb_sep)
        self.b_rename = btn("Rename Selected", (.18, .44, .30), 34, icon="rename")
        gl.addWidget(self.b_rename)
        lay.addWidget(g)

        # Remove text
        g2, gl2 = section("Remove Text from Names", collapsed=False, icon="remove")
        rem_box = QtWidgets.QHBoxLayout()
        self.f_rem_str = QtWidgets.QLineEdit()
        self.f_rem_str.setPlaceholderText("Text to remove (e.g. pasted__)")
        self.b_remove_str = btn("Remove Text", (.38, .26, .20), 28,
                                tooltip="Xoa chuoi chu nay khoi ten cac object dang chon", icon="remove")
        self.b_remove_str.setMaximumWidth(120)
        rem_box.addWidget(self.f_rem_str)
        rem_box.addWidget(self.b_remove_str)
        gl2.addLayout(rem_box)
        lay.addWidget(g2)

        # Material rename
        g3, gl3 = section("Rename Materials", collapsed=False, icon="sec_mat")
        gl3.addWidget(label("Rename materials on selected objects by their color\n"
                            "(e.g. Red_Mat, Transparent_SkyBlue_Mat, Obj_Mat for textures).",
                            italic=True))
        self.b_rename_mat = btn("Auto-Rename Materials by Color", (.32, .32, .52), 32, icon="material")
        gl3.addWidget(self.b_rename_mat)
        lay.addWidget(g3)

        lay.addStretch()
        return w

    # -- TAB 3: RENDER / SCS ----------------------------------
    def _tab_render(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(8, 8, 8, 8)

        g, gl = section("Scene Setup", collapsed=False, icon="sec_scene")
        gl.addWidget(label("Creates camera 'camera'  -  Focal Length = 18\n"
                           "Resolution: 2796 x 2048  -  FPS: 30  -  Start: Frame 1", italic=True))
        self.b_setup = btn("Create Camera + Set Resolution (30 FPS, F1)", (.28, .48, .68), 38, icon="camera")
        gl.addWidget(self.b_setup)
        lay.addWidget(g)

        g2, gl2 = section("Model Processing", collapsed=False, icon="sec_process")
        gl2.addWidget(label("Duplicates selection, unlocks all attrs,\n"
                            "deletes history, freezes, then groups.", italic=True))
        self.b_dup_scs = btn("Duplicate + Group  ( Scs_Frame )", (.28, .58, .28), 38, icon="duplicate")
        self.b_dup_icon = btn("Duplicate + Group  ( Icon_Frame )", (.18, .48, .38), 38, icon="duplicate")
        gl2.addWidget(self.b_dup_scs)
        gl2.addWidget(self.b_dup_icon)
        lay.addWidget(g2)

        g3, gl3 = section("Export", collapsed=False, icon="sec_export")
        gl3.addWidget(label("Runs Optimize Scene, then selects\n"
                            "Scs_*  -  Icon_*  -  Map  -  Cameras  ->  Export", italic=True))
        self.b_export = btn("Optimize, Select + Export", (.76, .48, .18), 42, icon="export")
        gl3.addWidget(self.b_export)
        lay.addWidget(g3)

        lay.addStretch()
        return w

    # -- TAB 4: ANIMATION (Move Keys) -------------------------
    def _get_btn(self, rgb, tip):
        b = btn("", rgb, 26, tip, icon="get")
        b.setFixedWidth(40)
        return b

    def _tab_anim(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(8, 8, 8, 8)

        g, gl = section("Move Key V1.3", collapsed=False, icon="sec_movekey")
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(5)

        self.f_anim_ctrls = QtWidgets.QLineEdit()
        self.f_anim_ctrls.setPlaceholderText("Selected controllers...")
        self.b_get_ctrls = self._get_btn((.28, .38, .50), "Lay danh sach controller dang chon")

        self.f_anim_all = QtWidgets.QLineEdit()
        self.f_anim_all.setPlaceholderText("Click arrow to select all anim...")
        self.f_anim_all.setReadOnly(True)
        self.b_all_anim = self._get_btn((.36, .30, .48), "Chon toan bo animCurves trong scene (bam lai de bo)")

        self.f_start_key = QtWidgets.QLineEdit()
        self.f_start_key.setPlaceholderText("Start frame")
        self.f_start_key.setEnabled(False)
        self.b_get_sk = self._get_btn((.28, .28, .35), "Lay frame hien tai lam Start Key")
        self.b_get_sk.setEnabled(False)

        self.f_end_key = QtWidgets.QLineEdit()
        self.f_end_key.setPlaceholderText("End frame")
        self.f_end_key.setEnabled(False)
        self.b_get_ek = self._get_btn((.28, .28, .35), "Lay frame hien tai lam End Key")
        self.b_get_ek.setEnabled(False)

        rows = [("Select Ctrl :", self.f_anim_ctrls, self.b_get_ctrls),
                ("Select All :", self.f_anim_all, self.b_all_anim),
                ("Start Key :", self.f_start_key, self.b_get_sk),
                ("End Key :", self.f_end_key, self.b_get_ek)]
        for i, (txt, field, b) in enumerate(rows):
            grid.addWidget(QtWidgets.QLabel(txt), i, 0)
            grid.addWidget(field, i, 1)
            grid.addWidget(b, i, 2)
        grid.setColumnStretch(1, 1)
        gl.addLayout(grid)

        self.cb_use_sek = QtWidgets.QCheckBox("Use Start-End Key")
        gl.addWidget(self.cb_use_sek)
        gl.addWidget(hline())

        row_num = QtWidgets.QHBoxLayout()
        row_num.addWidget(QtWidgets.QLabel("Numbers Key WtM :"))
        self.num_keys_spin = QtWidgets.QSpinBox()
        self.num_keys_spin.setRange(1, 999999)
        self.num_keys_spin.setValue(1)
        self.num_keys_spin.setMinimumWidth(80)
        self.num_keys_spin.setMaximumWidth(95)
        self.num_keys_spin.setAlignment(Qt.AlignCenter)
        row_num.addWidget(self.num_keys_spin)
        row_num.addStretch()
        gl.addLayout(row_num)
        gl.addWidget(hline())

        mv = QtWidgets.QHBoxLayout()
        self.b_move_back = btn("Move Backward", (.48, .28, .28), 36, "Lui keyframe (-)", icon="back")
        self.b_move_fwd = btn("Move Forward", (.25, .50, .35), 36, "Tien keyframe (+)", icon="fwd")
        mv.addWidget(self.b_move_back)
        mv.addWidget(self.b_move_fwd)
        gl.addLayout(mv)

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
        self.b_remove_str.clicked.connect(lambda: C.fn_remove_string_from_names(self.f_rem_str.text().strip()))
        self.f_rem_str.returnPressed.connect(lambda: C.fn_remove_string_from_names(self.f_rem_str.text().strip()))
        self.b_snap.clicked.connect(C.fn_snap_objects)
        self.b_piv_bot.clicked.connect(C.fn_pivot_bottom)
        self.b_piv_ctr.clicked.connect(C.fn_pivot_center)
        self.b_piv_bot_r.clicked.connect(C.fn_pivot_bottom_reset)
        self.b_piv_ctr_r.clicked.connect(C.fn_pivot_center_reset)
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
        self.b_std.clicked.connect(C.fn_standardize_attrs)
        self.b_merge_col.clicked.connect(lambda: C.fn_merge_similar(self.thr_spin.value()))
        self.b_merge_tex.clicked.connect(C.fn_merge_textures)
        self.b_opt_scene.clicked.connect(C.fn_optimize_scene_mats)
        # Render
        self.b_setup.clicked.connect(C.fn_setup_camera)
        self.b_dup_scs.clicked.connect(C.fn_dup_scs)
        self.b_dup_icon.clicked.connect(C.fn_dup_icon)
        self.b_export.clicked.connect(C.fn_export)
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
        self.b_check_upd.setText("Checking...")

        def _done(newer, remote, err):
            if not isValid(self):
                return
            self.b_check_upd.setEnabled(True)
            self.b_check_upd.setText("Check Update")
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
