# -*- coding: utf-8 -*-
"""Material Picker - lay material tu face/object, chon face cung material, gan material.

1. Chon face (hoac object) -> Pick: in ra Script Editor va luu vao danh sach.
2. Chon object / face khac -> chon material trong danh sach -> Assign.
"""
import maya.cmds as cmds


def _shape_of(node):
    """Cac mesh shape cua 1 transform / shape."""
    if cmds.nodeType(node) == "mesh":
        return cmds.ls(node, long=True)
    return cmds.listRelatives(node, shapes=True, noIntermediate=True,
                              fullPath=True, type="mesh") or []


def _shading_engines(shape):
    sgs = cmds.listConnections(shape, type="shadingEngine") or []
    return list(dict.fromkeys(sgs))  # bo trung, giu thu tu


def material_of_sg(sg):
    for attr in ("surfaceShader", "aiSurfaceShader", "rsSurfaceShader", "vraySurfaceShader"):
        if cmds.attributeQuery(attr, node=sg, exists=True):
            mats = cmds.listConnections("%s.%s" % (sg, attr), s=True, d=False) or []
            if mats:
                return mats[0]
    return None


def _selection_sgs():
    """(list shadingEngine, set mesh shape) cua face / object dang chon."""
    sel = cmds.ls(sl=True, long=True) or []
    if not sel:
        cmds.warning("No face or object selected.")
        return [], set()

    sgs, shapes = [], set()
    faces = cmds.filterExpand(sel, selectionMask=34, expand=True, fullPath=True) or []

    # --- face ---
    for face in faces:
        shape = face.split(".")[0]
        shape_sgs = []
        for s in _shape_of(shape):
            shapes.add(s)
            shape_sgs += _shading_engines(s)
        if len(shape_sgs) <= 1:
            found = shape_sgs
        else:
            found = [sg for sg in shape_sgs if cmds.sets(face, isMember=sg)] or shape_sgs
        for sg in found:
            if sg not in sgs:
                sgs.append(sg)

    # --- object ---
    for node in sel:
        if "." in node:
            continue
        for s in _shape_of(node):
            shapes.add(s)
            for sg in _shading_engines(s):
                if sg not in sgs:
                    sgs.append(sg)
    return sgs, shapes


def fn_get_materials_from_selection():
    """List material cua face / object dang chon (khong trung)."""
    sgs, _ = _selection_sgs()
    mats = []
    for sg in sgs:
        mat = material_of_sg(sg)
        if mat and mat not in mats:
            mats.append(mat)
    if mats:
        print("=== Materials of selection ===")
        for m in mats:
            print("  %s  (%s)" % (m, cmds.nodeType(m)))
    elif sgs:
        cmds.warning("No material found on selection.")
    return mats


def fn_select_faces_same_material(whole_scene=False):
    """Select moi face dung chung material voi selection.
    whole_scene=False: chi trong object dang chon | True: ca scene. Tra ve so face."""
    sgs, shapes = _selection_sgs()
    if not sgs:
        return 0
    result = []
    for sg in sgs:
        for member in cmds.sets(sg, query=True) or []:
            node = member.split(".")[0]
            if not cmds.objExists(node):
                continue
            node_shapes = _shape_of(cmds.ls(node, long=True)[0])
            if not node_shapes:
                continue
            if not whole_scene and not (set(node_shapes) & shapes):
                continue
            result += cmds.polyListComponentConversion(member, toFace=True) or []
    if not result:
        cmds.warning("No faces found with the same material.")
        return 0
    cmds.select(result, replace=True)
    count = cmds.polyEvaluate(faceComponent=True) or 0
    print("[MatPicker] Selected %s face(s) with material: %s" % (
        count, ", ".join(filter(None, (material_of_sg(s) for s in sgs)))))
    return count


def fn_assign_material(mat):
    """Gan material cho object / face dang chon."""
    if not cmds.objExists(mat):
        cmds.warning("Material '%s' no longer exists." % mat)
        return False
    sel = cmds.ls(sl=True, long=True) or []
    targets = cmds.filterExpand(sel, selectionMask=34, expand=False, fullPath=True) or []
    targets += [n for n in sel if "." not in n and _shape_of(n)]
    if not targets:
        cmds.warning("Select objects or faces to assign the material to.")
        return False
    sgs = cmds.listConnections(mat, type="shadingEngine") or []
    cmds.undoInfo(openChunk=True, chunkName="MaterialPicker_Assign")
    try:
        if sgs:
            sg = sgs[0]
        else:
            sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=mat + "SG")
            cmds.connectAttr(mat + ".outColor", sg + ".surfaceShader", force=True)
        cmds.sets(targets, edit=True, forceElement=sg)
    finally:
        cmds.undoInfo(closeChunk=True)
    print("[MatPicker] Assigned '%s' to %d item(s)." % (mat, len(targets)))
    return True
