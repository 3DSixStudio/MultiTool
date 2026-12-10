# -*- coding: utf-8 -*-
"""Widget UI dung chung (dark theme)."""
from .qt import QtWidgets, QtCore, QtGui, Qt, frame_shape
from . import icons, prefs

ICON_SIZE = QtCore.QSize(16, 16)


def btn(label, rgb_float=None, height=28, tooltip="", icon=None):
    """QPushButton co mau + icon (icon key trong icons.py)."""
    b = QtWidgets.QPushButton(label)
    b.setMinimumHeight(height)
    if tooltip:
        b.setToolTip(tooltip)
    if icon:
        b.setIcon(icons.get(icon))
        b.setIconSize(ICON_SIZE)
    if rgb_float:
        r, g, b_ = [int(c * 255) for c in rgb_float]
        hr, hg, hb = min(r + 35, 255), min(g + 35, 255), min(b_ + 35, 255)
        dr, dg, db = max(r - 20, 0), max(g - 20, 0), max(b_ - 20, 0)
        b.setStyleSheet("""
            QPushButton {{
                background-color: rgb({0},{1},{2});
                color: #f0f0f0;
                font-weight: bold;
                border-radius: 4px;
                padding: 2px 8px;
            }}
            QPushButton:hover    {{ background-color: rgb({3},{4},{5}); }}
            QPushButton:pressed  {{ background-color: rgb({6},{7},{8}); }}
            QPushButton:disabled {{ background-color: #3a3a3a; color: #777; }}
        """.format(r, g, b_, hr, hg, hb, dr, dg, db))
    return b


class CollapsibleSection(QtWidgets.QWidget):
    """Section accordion: nhan vao header de thu gon / mo ra."""

    def __init__(self, title, bg=(45, 45, 45), collapsed=True, icon=None, key=None, parent=None):
        super(CollapsibleSection, self).__init__(parent)
        self._key = ("sec_" + key) if key else None
        if self._key:                       # nho trang thai dong/mo
            collapsed = not prefs.get_int(self._key, 0 if collapsed else 1)
        main_lay = QtWidgets.QVBoxLayout(self)
        main_lay.setContentsMargins(0, 2, 0, 2)
        main_lay.setSpacing(0)

        # Header: arrow + icon + title
        self.toggle_btn = QtWidgets.QPushButton()
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setChecked(not collapsed)
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.setStyleSheet("""
            QPushButton {
                text-align: left; font-weight: bold; font-size: 11px;
                padding: 6px 6px; background-color: #383838; color: #e0e0e0;
                border: 1px solid #4e4e4e; border-radius: 4px;
            }
            QPushButton:hover   { background-color: #464646; color: #ffffff; }
            QPushButton:checked {
                border-bottom-left-radius: 0px; border-bottom-right-radius: 0px;
                background-color: #35404d; border-color: #556677; color: #8ab4f8;
            }
        """)
        hl = QtWidgets.QHBoxLayout(self.toggle_btn)
        hl.setContentsMargins(8, 0, 8, 0)
        hl.setSpacing(6)
        self._arrow = QtWidgets.QLabel()
        self._arrow.setFixedSize(12, 12)
        self._arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._arrow.setStyleSheet("background: transparent;")
        hl.addWidget(self._arrow)
        if icon:
            ic = QtWidgets.QLabel()
            ic.setFixedSize(16, 16)
            ic.setPixmap(icons.get(icon).pixmap(16, 16))
            ic.setAttribute(Qt.WA_TransparentForMouseEvents)
            ic.setStyleSheet("background: transparent;")
            hl.addWidget(ic)
        self._title = QtWidgets.QLabel(title)
        self._title.setAttribute(Qt.WA_TransparentForMouseEvents)
        hl.addWidget(self._title)
        hl.addStretch()
        self.toggle_btn.setMinimumHeight(30)
        self.toggle_btn.toggled.connect(self._on_toggle)
        main_lay.addWidget(self.toggle_btn)

        # Content
        self.content_widget = QtWidgets.QWidget()
        self.content_widget.setObjectName("sectionContent")
        self.content_widget.setStyleSheet("""
            QWidget#sectionContent {{
                background-color: rgb({0},{1},{2});
                border: 1px solid #4e4e4e; border-top: none;
                border-bottom-left-radius: 4px; border-bottom-right-radius: 4px;
            }}
        """.format(*bg))
        self.content_lay = QtWidgets.QVBoxLayout(self.content_widget)
        self.content_lay.setContentsMargins(8, 8, 8, 8)
        self.content_lay.setSpacing(6)
        main_lay.addWidget(self.content_widget)
        self._on_toggle(not collapsed)
        sp = QtWidgets.QSizePolicy
        pol = getattr(sp, "Policy", sp)
        self.setSizePolicy(pol.Preferred, pol.Maximum)   # khong gian thua de cho stretch

    def _on_toggle(self, checked):
        if self._key:
            prefs.set_int(self._key, 1 if checked else 0)
        self.content_widget.setVisible(checked)
        self._arrow.setPixmap(icons.get("expanded" if checked else "collapsed").pixmap(12, 12))
        self._title.setStyleSheet(
            "background: transparent; font-weight: bold; color: %s;"
            % ("#8ab4f8" if checked else "#e0e0e0"))


def section(title, bg=(45, 45, 45), collapsed=True, icon=None, key=None):
    """Tra ve (CollapsibleSection, layout ben trong). key -> nho trang thai dong/mo."""
    sec = CollapsibleSection(title, bg=bg, collapsed=collapsed, icon=icon, key=key)
    return sec, sec.content_lay


def hline():
    f = QtWidgets.QFrame()
    f.setFrameShape(frame_shape("HLine"))
    f.setStyleSheet("color: #555;")
    return f


def label(text, italic=False, color="#aaaaaa"):
    lbl = QtWidgets.QLabel(text)
    style = "color: %s;" % color
    if italic:
        style += " font-style: italic;"
    lbl.setStyleSheet(style)
    lbl.setWordWrap(True)
    return lbl


def scrolled(content_widget):
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(frame_shape("NoFrame"))
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(content_widget)
    outer = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(outer)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(scroll)
    return outer


GLOBAL_STYLE = """
QDialog, QWidget { background-color: #2b2b2b; color: #e0e0e0; font-size: 11px; }
QTabWidget::pane { border: 1px solid #555; background: #2b2b2b; }
QTabBar::tab {
    background: #3a3a3a; color: #bbb; padding: 6px 4px; font-size: 10px;
    border-top-left-radius: 4px; border-top-right-radius: 4px; font-weight: bold;
}
QTabBar::tab:selected { background: #4a6fa5; color: white; }
QTabBar::tab:hover    { background: #505050; }
QScrollArea { border: none; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #3c3c3c; border: 1px solid #555; border-radius: 3px;
    padding: 3px 6px; color: #e0e0e0;
}
QLineEdit:disabled { color: #777; background-color: #333; }
QSpinBox, QDoubleSpinBox { padding-left: 6px; padding-right: 2px; min-height: 24px; }
QCheckBox { color: #ccc; }
QLabel    { color: #ccc; }
QToolTip  { background-color: #222; color: #eee; border: 1px solid #555; }
QScrollBar:vertical { background: #2b2b2b; width: 8px; margin: 0px; }
QScrollBar::handle:vertical { background: #4a4a4a; min-height: 20px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #606060; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""
