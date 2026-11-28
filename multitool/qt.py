# -*- coding: utf-8 -*-
"""Lop tuong thich Qt: PySide6 (Maya 2025+) va PySide2 (Maya 2022-2024)."""
try:
    from PySide6 import QtWidgets, QtCore, QtGui
    from PySide6.QtCore import Qt
    from shiboken6 import wrapInstance, isValid
    QT_VERSION = 6
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui
    from PySide2.QtCore import Qt
    from shiboken2 import wrapInstance, isValid
    QT_VERSION = 2

import maya.OpenMayaUI as omui


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None


# QFrame.HLine / NoFrame: PySide2 dung QFrame.HLine, PySide6 uu tien QFrame.Shape.HLine
def frame_shape(name):
    shape_enum = getattr(QtWidgets.QFrame, "Shape", None)
    if shape_enum is not None and hasattr(shape_enum, name):
        return getattr(shape_enum, name)
    return getattr(QtWidgets.QFrame, name)
