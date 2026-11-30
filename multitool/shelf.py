# -*- coding: utf-8 -*-
"""Nut MultiTool tren shelf: icon rieng + tu cap nhat icon cho nut da co."""
import os

import maya.cmds as cmds
import maya.mel as mel

from . import config

LABEL = "MultiTool"
ICON_PATH = os.path.join(config.PACKAGE_DIR, "resources", "multitool_shelf.png").replace("\\", "/")

COMMAND = ("import sys, os, maya.cmds as cmds\n"
           "p = os.path.join(cmds.internalVar(userAppDir=True), 'scripts')\n"
           "if p not in sys.path: sys.path.insert(0, p)\n"
           "import multitool\n"
           "multitool.run()\n")


def _shelf_top():
    try:
        return mel.eval("$_mt_tmp = $gShelfTopLevel")
    except Exception:
        return None


def _buttons(top):
    out = []
    for shelf in cmds.shelfTabLayout(top, q=True, childArray=True) or []:
        for b in cmds.shelfLayout(shelf, q=True, childArray=True) or []:
            try:
                if cmds.shelfButton(b, exists=True) and cmds.shelfButton(b, q=True, label=True) == LABEL:
                    out.append(b)
            except Exception:
                pass
    return out


def update_icon():
    """Doi icon cua moi nut MultiTool tren shelf sang icon rieng (neu chua dung)."""
    if not os.path.isfile(ICON_PATH):
        return 0
    top = _shelf_top()
    if not top or not cmds.shelfTabLayout(top, exists=True):
        return 0
    changed = 0
    for b in _buttons(top):
        if cmds.shelfButton(b, q=True, image=True) != ICON_PATH:
            cmds.shelfButton(b, e=True, image=ICON_PATH, image1=ICON_PATH, imageOverlayLabel="")
            changed += 1
    if changed:
        cmds.saveAllShelves(top)
        print("[MultiTool] Shelf icon updated (%d button)." % changed)
    return changed
