# -*- coding: utf-8 -*-
"""Logic cua MultiTool (khong phu thuoc UI)."""
import maya.cmds as cmds
import maya.mel as mel

# -------------------------------------------------------------
#  MODELING FUNCTIONS
# -------------------------------------------------------------

def fn_clear_history():
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("No objects selected!")
        return
    for obj in sel:
        cmds.select(obj)
        cmds.delete(ch=True)
    print(f"[History] Deleted on {len(sel)} object(s).")


def fn_clear_freeze():
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("No objects selected!")
        return
    for obj in sel:
        cmds.select(obj)
        cmds.makeIdentity(apply=True, t=True, r=True, s=True, n=False)
    print(f"[Freeze] Applied on {len(sel)} object(s).")


def fn_history_and_freeze():
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("No objects selected!")
        return
    for obj in sel:
        cmds.select(obj)
        cmds.delete(ch=True)
        cmds.makeIdentity(apply=True, t=True, r=True, s=True, n=False)
    print(f"[History+Freeze] Done on {len(sel)} object(s).")


def fn_optimize_scene():
    cmds.OptimizeScene()


def fn_remove_string_from_names(target_str):
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("Select objects first!")
        return
    if not target_str:
        cmds.warning("Please enter text to remove!")
        return

    count = 0
    # Sap xep theo do dai path giam dan de tranh loi doi ten node cha truoc node con
    sorted_sel = sorted(cmds.ls(sl=True, l=True), key=len, reverse=True)
    for long_obj in sorted_sel:
        if cmds.objExists(long_obj):
            short_name = long_obj.split("|")[-1]
            if target_str in short_name:
                new_name = short_name.replace(target_str, "")
                if new_name:
                    cmds.rename(long_obj, new_name)
                    count += 1
    print(f"[Rename] Removed '{target_str}' from {count} object(s).")


def fn_snap_objects():
    sel = cmds.ls(sl=True)
    if len(sel) < 2:
        cmds.warning("Select at least 2 objects (first = reference).")
        return
    ref = sel[0]
    for tgt in sel[1:]:
        cmds.matchTransform(tgt, ref, pos=True, rot=True)
    print(f"[Snap] Snapped {len(sel)-1} object(s) to '{ref}'.")


def _bbox_pivot(obj):
    bb = cmds.exactWorldBoundingBox(obj)
    cx = (bb[0] + bb[3]) / 2
    cy = (bb[1] + bb[4]) / 2
    cz = (bb[2] + bb[5]) / 2
    return bb[1], cx, cy, cz   # bottom_y, cx, cy, cz


def fn_pivot_bottom():
    for obj in (cmds.ls(sl=True) or []):
        bot, cx, _, cz = _bbox_pivot(obj)
        cmds.xform(obj, ws=True, piv=[cx, bot, cz])


def fn_pivot_center():
    for obj in (cmds.ls(sl=True) or []):
        _, cx, cy, cz = _bbox_pivot(obj)
        cmds.xform(obj, ws=True, piv=[cx, cy, cz])


def fn_pivot_bottom_reset():
    for obj in (cmds.ls(sl=True) or []):
        bot, cx, _, cz = _bbox_pivot(obj)
        cmds.xform(obj, ws=True, piv=[cx, bot, cz])
        cmds.move(0, 0, 0, obj, rpr=True)
        cmds.makeIdentity(obj, apply=True, t=True, r=True, s=True)
        cmds.delete(obj, ch=True)


def fn_pivot_center_reset():
    for obj in (cmds.ls(sl=True) or []):
        _, cx, cy, cz = _bbox_pivot(obj)
        cmds.xform(obj, ws=True, piv=[cx, cy, cz])
        cmds.move(0, 0, 0, obj, rpr=True)
        cmds.makeIdentity(obj, apply=True, t=True, r=True, s=True)
        cmds.delete(obj, ch=True)


def fn_rename(prefix, new_name, padding, use_underscore):
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("No objects selected!")
        return
    if not prefix and not new_name:
        cmds.warning("Enter a prefix or a new name.")
        return
    sep = "_" if use_underscore else ""
    for i, obj in enumerate(sel):
        idx = str(i + 1).zfill(padding) if padding > 0 else ""
        parts = []
        if prefix:
            parts.append(prefix)
        if new_name:
            parts.append(new_name)
        if idx:
            parts.append(idx)
        final = sep.join(parts)
        if final:
            cmds.rename(obj, final)
    print(f"[Rename] Renamed {len(sel)} object(s).")


# -------------------------------------------------------------
#  CLEAN MAP FUNCTIONS
# -------------------------------------------------------------

def fn_select_faces_by_normal(direction, angle_threshold=45.0):
    """Select faces on selected objects whose world-space normal
    points within *angle_threshold* degrees of *direction*."""
    import math
    import maya.api.OpenMaya as om2

    dir_map = {
        "front":  (0,  0,  1),
        "back":   (0,  0, -1),
        "right":  (1,  0,  0),
        "left":   (-1, 0,  0),
        "top":    (0,  1,  0),
        "bottom": (0, -1,  0),
    }
    raw = dir_map.get(direction)
    if raw is None:
        return

    target    = om2.MVector(*raw).normal()
    cos_limit = math.cos(math.radians(angle_threshold))

    transforms = cmds.ls(sl=True, transforms=True)
    if not transforms:
        cmds.warning("Select objects first!")
        return

    face_list = []
    for tfm in transforms:
        shapes = cmds.listRelatives(tfm, shapes=True, type="mesh") or []
        for shp in shapes:
            msel = om2.MSelectionList()
            msel.add(shp)
            dag   = msel.getDagPath(0)
            meshFn = om2.MFnMesh(dag)
            for fi in range(meshFn.numPolygons):
                n   = meshFn.getPolygonNormal(fi, om2.MSpace.kWorld).normal()
                dot = n.x*target.x + n.y*target.y + n.z*target.z
                if dot >= cos_limit:
                    face_list.append(f"{shp}.f[{fi}]")

    if face_list:
        cmds.selectMode(component=True)
        cmds.selectType(facet=True)
        cmds.select(face_list)
        print(f"[CleanMap] {len(face_list)} face(s) selected - direction: {direction} "
              f"(+/-{angle_threshold} deg)")
    else:
        cmds.warning(f"No faces found facing '{direction}' within +/-{angle_threshold} deg.")


def fn_delete_selected_faces():
    sel = cmds.ls(sl=True, flatten=True)
    if not sel:
        cmds.warning("Select faces to delete first!")
        return
    cmds.delete(sel)
    print(f"[CleanMap] Deleted {len(sel)} face(s).")


def fn_clean_quad_and_merge(angle=30.0, merge_dist=0.01):
    """Gop Quadrangulate va Merge Vertices vao lam 1 thao tac tu dong:
    1. Chuyen luoi ve Quads theo thiet lap mac dinh (Angle=30, Keep Tex Border=True, WS=True).
    2. Chon toan bo dinh va tu dong Merge Vertices voi khoang cach mac dinh 0.01.
    """
    sel = cmds.ls(sl=True, transforms=True)
    if not sel:
        cmds.warning("Select objects first!")
        return

    total_merged = 0
    for obj in sel:
        # 1. Quadrangulate
        try:
            cmds.polyQuad(
                obj,
                angle=angle,
                keepGroupBorder=False,
                keepHardEdges=False,
                keepTextureBorders=True,
                worldSpace=True,
                ch=False,
            )
        except Exception as e:
            print(f"[Quad error on {obj}] {e}")

        # 2. Merge Vertices
        before = cmds.polyEvaluate(obj, v=True)
        cmds.select(f"{obj}.vtx[*]")
        cmds.polyMergeVertex(d=merge_dist, alwaysMergeTwoVertices=True, ch=False)
        cmds.delete(obj, ch=True)
        after = cmds.polyEvaluate(obj, v=True)
        diff = before - after
        total_merged += diff
        print(f"[Quad & Merge] {obj}: Quads applied, Vertices {before} -> {after} ({diff} merged)")

    cmds.select(sel)
    print(f"\n[OK] Quad & Merge hoan tat tren {len(sel)} object(s)! Tong so diem da gop: {total_merged}\n")


# -------------------------------------------------------------
#  MATERIAL - COLOR LIBRARY
# -------------------------------------------------------------

_COLOR_NAMES = [
    "AliceBlue","AntiqueWhite","Aqua","Aquamarine","Azure","Beige","Bisque","Black",
    "BlanchedAlmond","Blue","BlueViolet","Brown","BurlyWood","CadetBlue","Chartreuse",
    "Chocolate","Coral","CornflowerBlue","Cornsilk","Crimson","Cyan","DarkBlue","DarkCyan",
    "DarkGoldenrod","DarkGray","DarkGreen","DarkKhaki","DarkMagenta","DarkOliveGreen",
    "DarkOrange","DarkOrchid","DarkRed","DarkSalmon","DarkSeaGreen","DarkSlateBlue",
    "DarkSlateGray","DarkTurquoise","DarkViolet","DeepPink","DeepSkyBlue","DimGray",
    "DodgerBlue","FireBrick","FloralWhite","ForestGreen","Fuchsia","Gainsboro","GhostWhite",
    "Gold","Goldenrod","Gray","Green","GreenYellow","Honeydew","HotPink","IndianRed","Indigo",
    "Ivory","Khaki","Lavender","LavenderBlush","LawnGreen","LemonChiffon","LightBlue",
    "LightCoral","LightCyan","LightGoldenrodYellow","LightGray","LightGreen","LightPink",
    "LightSalmon","LightSeaGreen","LightSkyBlue","LightSlateGray","LightSteelBlue",
    "LightYellow","Lime","LimeGreen","Linen","Magenta","Maroon","MediumAquamarine",
    "MediumBlue","MediumOrchid","MediumPurple","MediumSeaGreen","MediumSlateBlue",
    "MediumSpringGreen","MediumTurquoise","MediumVioletRed","MidnightBlue","MintCream",
    "MistyRose","Moccasin","NavajoWhite","Navy","OldLace","Olive","OliveDrab","Orange",
    "OrangeRed","Orchid","PaleGoldenrod","PaleGreen","PaleTurquoise","PaleVioletRed",
    "PapayaWhip","PeachPuff","Peru","Pink","Plum","PowderBlue","Purple","Red","RosyBrown",
    "RoyalBlue","SaddleBrown","Salmon","SandyBrown","SeaGreen","SeaShell","Sienna","Silver",
    "SkyBlue","SlateBlue","SlateGray","Snow","SpringGreen","SteelBlue","Tan","Teal","Thistle",
    "Tomato","Turquoise","Violet","Wheat","White","WhiteSmoke","Yellow","YellowGreen",
]
_COLOR_VALS = [
    (.94,.97,1),(.98,.92,.84),(0,1,1),(.5,1,.83),(.94,1,1),(.96,.96,.86),(1,.89,.77),(0,0,0),
    (1,.92,.8),(0,0,1),(.54,.17,.89),(.65,.16,.16),(.87,.72,.53),(.37,.62,.63),(.5,1,0),
    (.82,.41,.12),(1,.5,.31),(.39,.58,.93),(1,.97,.86),(.86,.08,.24),(0,1,1),(0,0,.55),(0,.55,.55),
    (.72,.53,.04),(.66,.66,.66),(0,.39,0),(.74,.72,.42),(.55,0,.55),(.33,.42,.18),(1,.55,0),
    (.6,.2,.8),(.55,0,0),(.91,.59,.48),(.56,.74,.56),(.28,.24,.55),(.18,.31,.31),(0,.81,.82),
    (.58,0,.83),(1,.08,.58),(0,.75,1),(.41,.41,.41),(.12,.56,1),(.7,.13,.13),(1,.98,.94),
    (.13,.55,.13),(1,0,1),(.86,.86,.86),(.97,.97,1),(1,.84,0),(.85,.65,.13),(.5,.5,.5),(0,.5,0),
    (.68,1,.18),(.94,1,.94),(1,.41,.71),(.8,.36,.36),(.29,0,.51),(1,1,.94),(.94,.9,.55),
    (.9,.9,.98),(1,.94,.96),(.49,.99,0),(1,.98,.8),(.68,.85,.9),(.94,.5,.5),(.88,1,1),
    (.98,.98,.82),(.83,.83,.83),(.56,.93,.56),(1,.75,.8),(1,.63,.47),(.13,.7,.67),(.53,.81,.98),
    (.44,.5,.56),(.69,.77,.87),(1,1,.88),(0,1,0),(.2,.8,.2),(.98,.94,.9),(1,0,1),(.5,0,0),
    (.4,.8,.67),(0,0,.8),(.73,.33,.83),(.58,.44,.86),(.24,.7,.44),(.48,.41,.93),(0,1,.5),
    (.26,.85,.78),(.78,.08,.52),(.1,.1,.44),(.96,1,.98),(1,.89,.88),(1,.89,.71),(1,.87,.68),
    (0,0,.5),(.99,.96,.9),(.5,.5,0),(.42,.56,.14),(1,.65,0),(1,.27,0),(.85,.44,.84),
    (.94,.91,.67),(.6,.98,.6),(.69,.88,.9),(.86,.44,.58),(1,.94,.84),(1,.85,.73),(.8,.52,.25),
    (1,.75,.8),(.87,.63,.87),(.69,.89,.93),(.5,0,.5),(1,0,0),(.74,.56,.56),(.25,.41,.88),
    (.55,.27,.07),(.98,.5,.45),(.96,.64,.38),(.18,.55,.34),(1,.96,.93),(.63,.32,.18),
    (.75,.75,.75),(.53,.81,.92),(.42,.35,.8),(.44,.5,.56),(1,.98,.98),(0,1,.5),(.27,.51,.71),
    (.82,.71,.48),(0,.5,.5),(.85,.75,.85),(1,.39,.28),(.25,.88,.82),(.93,.51,.93),(.96,.87,.7),
    (1,1,1),(.96,.96,.96),(1,1,0),(.6,.8,.2),
]


def _get_color_name(r, g, b):
    best, min_d = 0, float("inf")
    for i, (cr, cg, cb) in enumerate(_COLOR_VALS):
        if _COLOR_NAMES[i] == "Black" and (r > .01 or g > .01 or b > .01):
            continue
        d = (0.3*(r-cr)**2 + 0.59*(g-cg)**2 + 0.11*(b-cb)**2) ** .5
        if d < min_d:
            min_d, best = d, i
    return _COLOR_NAMES[best]


def _color_attr(mat):
    for a in ("baseColor", "color"):
        if cmds.attributeQuery(a, node=mat, exists=True):
            return a
    return None


def _get_mat_color(mat):
    a = _color_attr(mat)
    if not a:
        return None, None
    return a, cmds.getAttr(f"{mat}.{a}")[0]


def _rgb_to_hex(r, g, b):
    return "#{:02X}{:02X}{:02X}".format(int(r*255), int(g*255), int(b*255))


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4))


def _sel_mats():
    """Return list of material nodes from selected objects."""
    sel = cmds.ls(sl=True)
    if not sel:
        return []
    shapes = cmds.listRelatives(sel[0], shapes=True) or []
    if not shapes:
        return []
    engines = cmds.listConnections(shapes[0], type="shadingEngine") or []
    mats, seen = [], set()
    for se in engines:
        for m in (cmds.listConnections(se + ".surfaceShader") or []):
            if m not in seen:
                seen.add(m)
                mats.append(m)
    return mats


# -------------------------------------------------------------
#  MATERIAL FUNCTIONS
# -------------------------------------------------------------

def fn_copy_hex_palette():
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("Select objects first!")
        return
    hexes = []
    for obj in sel:
        shapes = cmds.listRelatives(obj, shapes=True) or []
        if not shapes:
            continue
        engines = cmds.listConnections(shapes[0], type="shadingEngine") or []
        if not engines:
            continue
        mats = cmds.listConnections(engines[0] + ".surfaceShader") or []
        if not mats:
            continue
        _, c = _get_mat_color(mats[0])
        if c is None:
            continue
        h = _rgb_to_hex(c[0], c[1], c[2])
        if h not in hexes:
            hexes.append(h)
    result = '["' + '", "'.join(hexes) + '"]'
    from .qt import QtWidgets
    QtWidgets.QApplication.clipboard().setText(result)
    print(f"\n[Palette] Copied: {result}\n")


def fn_rename_mat_by_color():
    shapes = cmds.ls(sl=True, dag=True, type=["mesh", "nurbsSurface"]) or []
    processed = []
    for shape in shapes:
        parents = cmds.listRelatives(shape, parent=True) or []
        obj_name = parents[0] if parents else shape
        for engine in (cmds.listConnections(shape, type="shadingEngine") or []):
            for mat in (cmds.listConnections(engine + ".surfaceShader") or []):
                if mat in processed:
                    continue
                a, c = _get_mat_color(mat)
                if not a:
                    continue
                inputs = cmds.listConnections(f"{mat}.{a}", s=True, d=False) or []
                has_tex = bool(inputs and cmds.nodeType(inputs[0]) == "file")
                if has_tex:
                    base = f"{obj_name}_Mat"
                else:
                    name = _get_color_name(c[0], c[1], c[2])
                    pfx = ""
                    if cmds.attributeQuery("transparency", node=mat, exists=True):
                        t = cmds.getAttr(f"{mat}.transparency")[0]
                        if sum(t)/3 > .05:
                            pfx = "Transparent_"
                    elif cmds.attributeQuery("transmission", node=mat, exists=True):
                        if cmds.getAttr(f"{mat}.transmission") > .05:
                            pfx = "Transparent_"
                    base = f"{pfx}{name}_Mat"
                n, final = 1, base
                # ensure unique
                while cmds.objExists(final) and final != mat:
                    n += 1
                    stem = base[:-4]  # strip _Mat
                    final = f"{stem}_{n}_Mat"
                new = cmds.rename(mat, final)
                processed.append(new)
                print(f"[MatRename] {mat} -> {new}")


def fn_select_similar_colors():
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("Select an object first!")
        return
    shapes = cmds.listRelatives(sel[0], shapes=True) or []
    engines = cmds.listConnections(shapes[0] if shapes else "", type="shadingEngine") or []
    t_mats = cmds.listConnections(engines[0] + ".surfaceShader") if engines else []
    if not t_mats:
        return
    _, tc = _get_mat_color(t_mats[0])
    if tc is None:
        return
    skip = {"lambert1", "particleCloud1"}
    to_sel = []
    for mat in cmds.ls(mat=True):
        if mat in skip:
            continue
        _, c = _get_mat_color(mat)
        if c is None:
            continue
        if abs(tc[0]-c[0]) + abs(tc[1]-c[1]) + abs(tc[2]-c[2]) < .1:
            for sg in (cmds.listConnections(mat, type="shadingEngine") or []):
                to_sel += cmds.listConnections(sg, type="mesh") or []
                to_sel += cmds.listConnections(sg, type="nurbsSurface") or []
    if to_sel:
        cmds.select(to_sel)
        print(f"[Similar] Selected {len(to_sel)} object(s).")
    else:
        cmds.warning("No similar objects found.")


def fn_standardize_attrs():
    skip = {"lambert1", "particleCloud1", "standardSurface1"}
    count = 0
    for mat in cmds.ls(mat=True):
        if mat in skip:
            continue
        for attr in ("ambientColor", "incandescence"):
            if cmds.attributeQuery(attr, node=mat, exists=True):
                if not cmds.connectionInfo(f"{mat}.{attr}", isDestination=True):
                    cmds.setAttr(f"{mat}.{attr}", 0, 0, 0)
        if cmds.attributeQuery("diffuse", node=mat, exists=True):
            cmds.setAttr(f"{mat}.diffuse", 1)
        for ba in ("normalCamera", "bump"):
            if cmds.attributeQuery(ba, node=mat, exists=True):
                if cmds.connectionInfo(f"{mat}.{ba}", isDestination=True):
                    src = cmds.connectionInfo(f"{mat}.{ba}", sourceFromDestination=True)
                    cmds.disconnectAttr(src, f"{mat}.{ba}")
        if cmds.nodeType(mat) == "phong":
            cmds.setAttr(f"{mat}.cosinePower", 2)
            cmds.setAttr(f"{mat}.specularColor", 0, 0, 0)
            cmds.setAttr(f"{mat}.reflectivity", 0)
            cmds.setAttr(f"{mat}.reflectedColor", 0, 0, 0)
        elif cmds.attributeQuery("specularColor", node=mat, exists=True):
            cmds.setAttr(f"{mat}.specularColor", 0, 0, 0)
            if cmds.attributeQuery("reflectivity", node=mat, exists=True):
                cmds.setAttr(f"{mat}.reflectivity", 0)
        count += 1
    print(f"[Standardize] Done on {count} material(s).")


def _get_transparency(mat):
    """Tra ve (gia_tri, bi_noi_node).
    gia_tri: 0 = dac hoan toan, 1 = trong suot hoan toan.
    Ho tro: transparency (lambert/blinn/phong), transmission (standardSurface),
            opacity (standardSurface / aiStandardSurface)."""
    vals = []
    connected = False

    def _read(attr):
        v = cmds.getAttr(f"{mat}.{attr}")
        if isinstance(v, list):          # attribute dang compound (r,g,b)
            v = v[0]
        if isinstance(v, (tuple, list)):
            return sum(v) / len(v)
        return float(v)

    for attr, invert in (("transparency", False),
                         ("transmission", False),
                         ("opacity", True)):
        if not cmds.attributeQuery(attr, node=mat, exists=True):
            continue
        if cmds.listConnections(f"{mat}.{attr}", s=True, d=False):
            connected = True
            continue
        try:
            v = _read(attr)
            vals.append(1.0 - v if invert else v)
        except Exception:
            pass

    return (max(vals) if vals else 0.0), connected


def fn_merge_similar(threshold):
    mats = cmds.ls(mat=True)
    skipped = set()
    merged = 0
    kept_transparent = 0
    TRANS_TOL = 0.01   # chenh lech transparency toi da de coi la "giong nhau"

    for i, m1 in enumerate(mats):
        if m1 in skipped or m1 == "lambert1":
            continue
        a1, c1 = _get_mat_color(m1)
        if not a1 or cmds.listConnections(f"{m1}.{a1}", s=True, d=False):
            continue
        t1, t1_conn = _get_transparency(m1)
        if t1_conn:                      # transparency noi texture -> giu nguyen
            continue

        for m2 in mats[i+1:]:
            if m2 in skipped or m2 == "lambert1":
                continue
            a2, c2 = _get_mat_color(m2)
            if not a2 or cmds.listConnections(f"{m2}.{a2}", s=True, d=False):
                continue
            if abs(c1[0]-c2[0]) + abs(c1[1]-c2[1]) + abs(c1[2]-c2[2]) > threshold:
                continue

            # -- Cung mau nhung khac Transparency -> KHONG gop, KHONG xoa
            t2, t2_conn = _get_transparency(m2)
            if t2_conn or abs(t1 - t2) > TRANS_TOL:
                kept_transparent += 1
                continue

            for se in (cmds.listConnections(m2, type="shadingEngine") or []):
                if cmds.attributeQuery("outColor", node=m1, exists=True):
                    cmds.connectAttr(f"{m1}.outColor", f"{se}.surfaceShader", f=True)
            skipped.add(m2)
            merged += 1

    cmds.confirmDialog(
        title="Merge Complete",
        message=(f"Merged {merged} material(s).\n"
                 f"Kept {kept_transparent} same-color pair(s) with different Transparency.\n"
                 f"(Textured materials skipped)"),
        button=["OK"]
    )


def fn_merge_textures():
    skip = {"lambert1", "particleCloud1", "standardSurface1"}
    tex_map = {}
    merged = 0
    for mat in cmds.ls(mat=True):
        if mat in skip:
            continue
        a = _color_attr(mat)
        if not a:
            continue
        conns = cmds.listConnections(f"{mat}.{a}", s=True, d=False) or []
        if conns and cmds.nodeType(conns[0]) == "file":
            path = cmds.getAttr(conns[0] + ".fileTextureName")
            if path in tex_map:
                master = tex_map[path]
                for sg in (cmds.listConnections(mat, type="shadingEngine") or []):
                    if cmds.attributeQuery("outColor", node=master, exists=True):
                        cmds.connectAttr(f"{master}.outColor", f"{sg}.surfaceShader", f=True)
                merged += 1
            else:
                tex_map[path] = mat
    cmds.confirmDialog(
        title="Texture Merge",
        message=f"Merged {merged} material(s) sharing the same texture.",
        button=["OK"]
    )


def fn_optimize_scene_mats():
    mel.eval("MLdeleteUnused")
    unk = cmds.ls(type="unknown") or []
    deleted = 0
    for n in unk:
        if not cmds.lockNode(n, q=True, l=True):
            cmds.delete(n)
            deleted += 1
    cmds.confirmDialog(
        title="Optimize Scene",
        message=f"Done!\n- Unused shaders deleted\n- {deleted} unknown node(s) removed",
        button=["OK"]
    )


# -------------------------------------------------------------
#  RENDER / SCS FUNCTIONS
# -------------------------------------------------------------

def fn_setup_camera():
    """1. Chuyen FPS ve 30 fps
    2. Dat frame dau tien la frame 1 (Animation Start = 1, Playback Min = 1, Current = 1)
    3. Thiet lap do phan giai: 2796 x 2048
    4. Tao hoac set camera (focalLength = 18) va tu dong select camera do.
    """
    # -- 1. FPS = 30 ------------------------------------------
    try:
        mel.eval('currentUnit -time "ntsc";')
        cmds.optionVar(stringValue=("workingUnitTime", "ntsc"))
    except Exception:
        try:
            cmds.currentUnit(time="ntsc")
        except Exception:
            try:
                cmds.currentUnit(time="30fps")
            except Exception:
                pass

    # -- 2. Timeline Start Frame = 1 --------------------------
    try:
        cmds.playbackOptions(e=True, animationStartTime=1, minTime=1)
        cmds.currentTime(1, update=True)
    except Exception:
        try:
            mel.eval("playbackOptions -e -ast 1 -min 1;")
            mel.eval("currentTime 1;")
        except Exception:
            pass

    # -- 3. Resolution 2796 x 2048 ----------------------------
    try:
        if not cmds.objExists("defaultResolution"):
            try:
                mel.eval("defaultNavigation -defaultTraversal -force true -at defaultRenderGlobals.resolution -source defaultResolution;")
            except Exception:
                pass
        if cmds.objExists("defaultResolution"):
            cmds.setAttr("defaultResolution.width", 2796)
            cmds.setAttr("defaultResolution.height", 2048)
            cmds.setAttr("defaultResolution.deviceAspectRatio", 2796.0 / 2048.0)
    except Exception as e:
        print(f"[Resolution Note] {e}")

    # -- 4. Camera (focalLength = 18) --------------------------
    target_cam = None
    # Neu dang chon 1 camera thi cap nhat truc tiep camera dang chon
    sel = cmds.ls(sl=True) or []
    for s in sel:
        if cmds.nodeType(s) == "camera":
            target_cam = s
            break
        c_shapes = cmds.listRelatives(s, shapes=True, type="camera") or []
        if c_shapes:
            target_cam = s
            break

    # Neu khong chon camera nao: tim hoac tao camera ten 'camera'
    if not target_cam:
        cam_name = "camera"
        if not cmds.objExists(cam_name):
            created = cmds.camera(name=cam_name)
            target_cam = created[0]
        else:
            target_cam = cam_name

    # Gan focalLength = 18 va select camera
    if target_cam:
        c_shapes = cmds.listRelatives(target_cam, shapes=True, type="camera") or []
        shape_node = c_shapes[0] if c_shapes else target_cam
        if cmds.objExists(shape_node) and cmds.attributeQuery("focalLength", node=shape_node, exists=True):
            cmds.setAttr(f"{shape_node}.focalLength", 18)
        cmds.select(target_cam)

    print("\n[OK] Setup done: Camera (18mm) | Res: 2796x2048 | 30 FPS | Start Frame: 1\n")


def _dup_and_group(prefix):
    sel = cmds.ls(sl=True)
    if not sel:
        cmds.warning("Select an object first!")
        return
    frame = int(cmds.currentTime(q=True))
    cmds.duplicate(rr=True)
    dups = cmds.ls(sl=True, l=True)
    for obj in dups:
        for a in ("tx","ty","tz","rx","ry","rz","sx","sy","sz","v"):
            cmds.setAttr(f"{obj}.{a}", lock=False)
    cmds.delete(ch=True)
    cmds.makeIdentity(apply=True, t=True, r=True, s=True, n=False)
    grp = cmds.group(em=True, name=f"{prefix}_{frame}_Char")
    cmds.parent(dups, grp)
    print(f"\n[OK] Group created: {grp}\n")


def fn_dup_scs():
    _dup_and_group("Scs")


def fn_dup_icon():
    _dup_and_group("Icon")


def fn_export():
    print("\n[Export] Running OptimizeScene...\n")
    mel.eval("OptimizeScene")
    cmds.select(cl=True)
    found = False
    for pattern, required in [("Scs_*", False), ("Icon_*", False)]:
        items = cmds.ls(pattern) or []
        if items:
            cmds.select(items, add=True)
            found = True
    if cmds.objExists("Map"):
        cmds.select("Map", add=True)
        found = True
    cams = (cmds.ls("*camera*") or []) + (cmds.ls("*Camera*") or [])
    if cams:
        cmds.select(cams, add=True)
        found = True
    if found:
        mel.eval("ExportSelection")
    else:
        cmds.warning("Nothing found to export!")


# -------------------------------------------------------------
#  ANIMATION FUNCTIONS (Move Keys)
# -------------------------------------------------------------

def fn_shift_keys(targets=None, is_all_anim=False, use_sek=False,
                  start_frame=None, end_frame=None, offset=1):
    """Dich chuyen keyframe tien (+offset) hoac lui (-offset)."""
    if offset == 0:
        return end_frame

    curves_to_shift = []
    if is_all_anim:
        curves_to_shift = cmds.ls(type="animCurve") or []
        if not curves_to_shift:
            cmds.warning("No animCurves found in scene!")
            return end_frame
        # Chon cac duong curve de truc quan
        cmds.select(curves_to_shift, r=True)
    else:
        target_list = []
        if targets:
            if isinstance(targets, str):
                target_list = targets.split()
            else:
                target_list = list(targets)
        if not target_list:
            target_list = cmds.ls(sl=True) or []

        if not target_list:
            cmds.warning("Please select Controls/Objects or click 'Get Selected'!")
            return end_frame
        curves_to_shift = target_list

    cur_time = cmds.currentTime(q=True)
    new_end_frame = end_frame

    if not use_sek:
        for item in curves_to_shift:
            try:
                cmds.keyframe(item, e=True, relative=True, t=(cur_time, 999999), tc=offset)
            except Exception:
                pass
        print(f"[MoveKey] Shifted {offset} frame(s) from current time {cur_time} to future on {len(curves_to_shift)} item(s).")
    else:
        try:
            sf = float(start_frame) if start_frame not in (None, "") else cur_time
            ef = float(end_frame) if end_frame not in (None, "") else float(cmds.playbackOptions(q=True, aet=True))
        except ValueError:
            cmds.warning("Start Key or End Key is not a valid number!")
            return end_frame

        for item in curves_to_shift:
            try:
                cmds.keyframe(item, e=True, relative=True, t=(sf, ef), tc=offset)
            except Exception:
                pass

        new_end_frame = ef + offset
        print(f"[MoveKey] Shifted {offset} frame(s) in range [{sf} - {ef}] -> New End: {new_end_frame}")

    return new_end_frame



# -------------------------------------------------------------
#  LOCATORS -> GROUPS
# -------------------------------------------------------------

def fn_locators_to_groups():
    """Xoa locator shape -> transform thanh group rong, giu nguyen vi tri va object con.
    Co chon: chi locator trong cac node dang chon (ke ca con chau).
    Khong chon: toan scene. Bo qua locator bi reference / lock."""
    selection = cmds.ls(selection=True, long=True) or []
    if selection:
        roots = list(dict.fromkeys(n.split(".")[0] for n in selection))  # face/vtx -> object
        shapes = cmds.ls(roots, type="locator", long=True) or []
        shapes += cmds.listRelatives(roots, allDescendents=True, type="locator", fullPath=True) or []
        shapes = list(dict.fromkeys(shapes))
        scope = "selection"
    else:
        shapes = cmds.ls(type="locator", long=True) or []
        scope = "whole scene"
    if not shapes:
        cmds.warning("No locators found in the %s." % scope)
        return
    converted = skipped = failed = 0

    cmds.undoInfo(openChunk=True, chunkName="LocatorsToGroups")
    try:
        for shape in shapes:
            if not cmds.objExists(shape):
                continue
            try:
                parents = cmds.listRelatives(shape, allParents=True, fullPath=True) or []
                protected = False
                for node in [shape] + parents:
                    if cmds.referenceQuery(node, isNodeReferenced=True):
                        protected = True
                        break
                    if any(cmds.lockNode(node, query=True, lock=True) or []):
                        protected = True
                        break
                if protected:
                    skipped += 1
                    cmds.warning("Skipped referenced or locked locator: {}".format(shape))
                    continue
                cmds.delete(shape)          # chi xoa shape, transform + con giu nguyen
                converted += 1
            except Exception as exc:
                failed += 1
                cmds.warning("Could not convert {}: {}".format(shape, exc))
    finally:
        try:
            remaining = [n for n in selection if cmds.objExists(n)]
            if remaining:
                cmds.select(remaining, replace=True)
            else:
                cmds.select(clear=True)
        finally:
            cmds.undoInfo(closeChunk=True)

    print("[Locators -> Groups] ({}) Converted: {} | Skipped: {} | Failed: {}".format(
        scope, converted, skipped, failed))


# -------------------------------------------------------------
#  LOCATORS AT PIVOTS
# -------------------------------------------------------------

def _selected_mesh_transforms():
    """Transform co mesh shape trong selection (chon face/shape -> object cua no)."""
    out = []
    for n in cmds.ls(sl=True, long=True, o=True) or []:
        if cmds.nodeType(n) == "mesh":
            n = (cmds.listRelatives(n, parent=True, fullPath=True) or [None])[0]
        if not n or cmds.nodeType(n) != "transform":
            continue
        if cmds.listRelatives(n, shapes=True, type="mesh", noIntermediate=True) and n not in out:
            out.append(n)
    return out


def safe_node_name(text, default="node"):
    """Ten node hop le cho Maya: chi chu, so, '_' va khong bat dau bang so.
    'Door Locator' -> 'Door_Locator'."""
    import re
    import unicodedata
    t = (text or "").strip().replace("\u0111", "d").replace("\u0110", "D")   # d/D gach ngang
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")  # bo dau
    name = re.sub(r"[^A-Za-z0-9_]+", "_", t).strip("_")
    if not name:
        return default
    if name[0].isdigit():
        name = "_" + name
    return name


def fn_locators_at_pivots(group_name="Pivot_Locators"):
    """Tao locator cung ten voi moi mesh dang chon, dat tai pivot (world) cua mesh,
    tat ca vao 1 group rieng. Chay lai: locator cung ten trong group duoc cap nhat vi tri."""
    meshes = _selected_mesh_transforms()
    if not meshes:
        cmds.warning("Select mesh objects first!")
        return None
    group_name = safe_node_name(group_name, "Pivot_Locators")

    cmds.undoInfo(openChunk=True, chunkName="LocatorsAtPivots")
    try:
        grp = None
        for g in cmds.ls(group_name, long=True, type="transform") or []:
            if not cmds.listRelatives(g, parent=True):      # group o world
                grp = g
                break
        if grp is None:
            grp = cmds.ls(cmds.group(empty=True, world=True, name=group_name), long=True)[0]

        created = updated = 0
        for mesh in meshes:
            name = mesh.split("|")[-1].split(":")[-1]       # ten ngan, bo namespace
            pos = cmds.xform(mesh, q=True, ws=True, rp=True)
            existing = [c for c in (cmds.listRelatives(grp, children=True, fullPath=True) or [])
                        if c.split("|")[-1] == name
                        and cmds.listRelatives(c, shapes=True, type="locator")]
            if existing:
                loc = existing[0]
                updated += 1
            else:
                loc = cmds.spaceLocator(name="__mt_tmp_loc#")[0]
                loc = cmds.parent(loc, grp)[0]
                loc = cmds.rename(loc, name)              # trung ten voi mesh (khac cha nen hop le)
                created += 1
            cmds.xform(loc, ws=True, t=pos)
    finally:
        cmds.undoInfo(closeChunk=True)

    cmds.select(grp, replace=True)
    print("[Locators at Pivots] Group '%s': %d created, %d updated." % (
        grp.split("|")[-1], created, updated))
    return grp
