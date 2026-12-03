# -*- coding: utf-8 -*-
"""Luu cai dat UI (tab dang mo, section dong/mo, kich thuoc) bang optionVar cua Maya."""
import maya.cmds as cmds

_PREFIX = "MultiTool_"


def get_int(name, default=0):
    key = _PREFIX + name
    try:
        if cmds.optionVar(exists=key):
            return int(cmds.optionVar(q=key))
    except Exception:
        pass
    return default


def set_int(name, value):
    try:
        cmds.optionVar(intValue=(_PREFIX + name, int(value)))
    except Exception:
        pass


def get_str(name, default=""):
    key = _PREFIX + name
    try:
        if cmds.optionVar(exists=key):
            return str(cmds.optionVar(q=key))
    except Exception:
        pass
    return default


def set_str(name, value):
    try:
        cmds.optionVar(stringValue=(_PREFIX + name, str(value)))
    except Exception:
        pass
