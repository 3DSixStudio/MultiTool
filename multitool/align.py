# -*- coding: utf-8 -*-
"""Auto Align Axis - tu dong xoay object ve dung truc world.

Ho tro: polygon mesh, NURBS surface, NURBS curve, group (gom moi shape con),
chon nhieu object (tung cai rieng hoac ca cum), chon face de lam mat chuan.
Can numpy: Maya 2025/2026 co san; Maya 2022 tool se hoi roi tu cai vao
<Documents>/maya/hari_pylibs/py37 (khong can quyen admin).
"""
import itertools
import math
import os
import sys

import maya.cmds as cmds
import maya.api.OpenMaya as om

APP_TITLE = "Auto Align Axis"


def _libs_dir():
    return os.path.join(cmds.internalVar(userAppDir=True), "hari_pylibs",
                        "py%d%d" % sys.version_info[:2])


if os.path.isdir(_libs_dir()) and _libs_dir() not in sys.path:
    sys.path.insert(0, _libs_dir())

try:
    import numpy as np
except ImportError:  # Maya 2022 khong co san numpy
    np = None


def ensure_numpy():
    """Neu thieu numpy: hoi user roi tu cai bang mayapy vao thu muc rieng."""
    global np
    if np is not None:
        return True
    ok = cmds.confirmDialog(
        t=APP_TITLE, m="This Maya has no numpy (Maya 2022 does not ship it).\n"
                       "Install numpy now? (needs internet, about 1 minute)",
        b=["Install", "Cancel"], db="Install", cb="Cancel", ds="Cancel")
    if ok != "Install":
        return False
    import subprocess
    exe_dir = os.path.dirname(sys.executable)
    mayapy = os.path.join(exe_dir, "mayapy.exe" if os.name == "nt" else "mayapy")
    if not os.path.exists(mayapy):
        mayapy = sys.executable
    target = _libs_dir()
    if not os.path.isdir(target):
        os.makedirs(target)
    flags = 0x08000000 if os.name == "nt" else 0  # an cua so CMD
    rc = -1
    cmds.waitCursor(state=True)
    try:
        subprocess.call([mayapy, "-m", "ensurepip"], creationflags=flags)
        rc = subprocess.call([mayapy, "-m", "pip", "install", "--upgrade",
                              "--target", target, "numpy"], creationflags=flags)
    finally:
        cmds.waitCursor(state=False)
    if target not in sys.path:
        sys.path.insert(0, target)
    try:
        import importlib
        importlib.invalidate_caches()
        import numpy
        np = numpy
        return True
    except ImportError:
        cmds.confirmDialog(t=APP_TITLE, m="Installing numpy failed (code %s).\nTry manually in CMD:\n"
                           "\"%s\" -m pip install numpy" % (rc, mayapy))
        return False


# =====================================================================
#  CORE - thuat toan tim huong chuan (thuan numpy)
# =====================================================================
COS_ALIGN = math.cos(math.radians(4.0))


def _fib_dirs(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    return d[d[:, 2] >= 0]  # nửa cầu là đủ (n và -n như nhau)


def _hull_points(P, ndir=600):
    """Lấy các điểm cực trị (xấp xỉ đỉnh convex hull) để tính nhanh."""
    if len(P) <= 400:
        return P
    D = _fib_dirs(ndir * 2)
    pr = P @ D.T
    idx = np.unique(np.concatenate([pr.argmax(0), pr.argmin(0)]))
    return P[idx]


def _hull2d(pts):
    pts = np.unique(np.round(pts, 9), axis=0)
    if len(pts) < 3:
        return pts
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in pts[::-1]:
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return np.array(lo[:-1] + up[:-1])


def _ortho_basis(n):
    n = n / np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a)
    u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def _min_rect_dir(H, n):
    """Rotating calipers: hướng cho hình chữ nhật bao nhỏ nhất trên mặt phẳng ⟂ n."""
    u, v = _ortho_basis(n)
    q = np.stack([H @ u, H @ v], 1)
    h = _hull2d(q)
    if len(h) < 3:
        return u
    e = np.roll(h, -1, 0) - h
    L = np.linalg.norm(e, axis=1)
    ok = L > 1e-12
    e = e[ok] / L[ok, None]
    best_d, best_a = e[0], np.inf
    for d in e:
        p1 = h @ d
        p2 = h @ np.array([-d[1], d[0]])
        a = (p1.max() - p1.min()) * (p2.max() - p2.min())
        if a < best_a:
            best_d, best_a = d, a
    return best_d[0] * u + best_d[1] * v


def _normal_clusters(N, A, k=8, ang=5.0):
    """Gom pháp tuyến theo diện tích (n và -n là một cụm). Trả list (hướng, tỉ lệ diện tích, hướng có dấu chiếm ưu thế)."""
    tot = A.sum()
    if tot <= 0 or len(N) == 0:
        return []
    ax = np.argmax(np.abs(N).sum(0))
    F = N * np.where(N[:, [ax]] < 0, -1, 1)
    key = np.round(F / 0.06).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    w = np.bincount(inv.ravel(), A)
    c = math.cos(math.radians(ang))
    out = []
    for oi in np.argsort(-w)[: k * 6]:
        d = uk[oi].astype(float)
        d /= (np.linalg.norm(d) + 1e-20)
        if any(abs(d @ o[0]) > c for o in out):
            continue
        for _ in range(3):  # tinh chỉnh bằng trung bình có trọng số
            dt = N @ d
            m = np.abs(dt) > c
            if not m.any():
                break
            s = (N[m] * (np.sign(dt[m]) * A[m])[:, None]).sum(0)
            d = s / (np.linalg.norm(s) + 1e-20)
        dt = N @ d
        pos = A[dt > c].sum()
        neg = A[dt < -c].sum()
        signed = d if pos >= neg else -d
        out.append((d, (pos + neg) / tot, signed))
        if len(out) >= k:
            break
    out.sort(key=lambda x: -x[1])
    return out


def _frame(e1, e2):
    e1 = e1 / np.linalg.norm(e1)
    e2 = e2 - (e2 @ e1) * e1
    n2 = np.linalg.norm(e2)
    if n2 < 1e-9:
        return None
    e2 /= n2
    return np.stack([e1, e2, np.cross(e1, e2)], 1)


def _obb_measure(H, F):
    p = H @ F
    ext = p.max(0) - p.min(0)
    eps = 1e-3 * (ext.max() + 1e-12)  # tránh =0 với vật phẳng/curve thẳng
    return float(np.prod(ext + eps))


def _align_score(N, A, F):
    if len(N) == 0:
        return 0.0
    m = np.abs(N @ F).max(1) > COS_ALIGN
    return float(A[m].sum() / A.sum())


def _rots24():
    out = []
    for perm in itertools.permutations(range(3)):
        for s in itertools.product([1, -1], repeat=3):
            M = np.zeros((3, 3))
            for i, p in enumerate(perm):
                M[i, p] = s[i]
            if np.linalg.det(M) > 0:
                out.append(M)
    return out


def compute_alignment(P, N=None, A=None, mode="auto", up="nearest", refN=None, refA=None):
    """
    P: điểm world (n,3). N/A: pháp tuyến + diện tích tam giác (None với curve).
    refN/refA: pháp tuyến của các face user chọn làm chuẩn (tuỳ chọn).
    mode: 'auto' = 3 trục | 'yaw' = chỉ xoay quanh Y.
    up: 'nearest' (xoay ít nhất) | 'flat_down' (mặt phẳng lớn nhất làm đáy) | 'longest_y' (cạnh dài nhất dựng đứng)
    Trả về (R 3x3: p_mới = R @ p, info).
    """
    P = np.asarray(P, float)
    if N is None or len(N) == 0:
        N, A = np.zeros((0, 3)), np.zeros(0)
    useN, useA = (refN, refA) if refN is not None and len(refN) else (N, A)
    H = _hull_points(P - P.mean(0))
    cl = _normal_clusters(useN, useA) if len(useN) else []
    cands = []
    Y = np.array([0, 1.0, 0])

    if mode == "yaw":
        for d, w, _ in cl:
            if abs(d @ Y) < 0.3:
                cands.append(_frame(Y, d - (d @ Y) * Y))
        cands.append(_frame(Y, _min_rect_dir(H, Y)))
        Q = H[:, [0, 2]] - H[:, [0, 2]].mean(0)
        _, v = np.linalg.eigh(Q.T @ Q)
        cands.append(_frame(Y, np.array([v[0, 1], 0, v[1, 1]])))
    else:
        for (d1, _, _), (d2, _, _) in itertools.combinations(cl, 2):
            if abs(d1 @ d2) < 0.26:
                cands.append(_frame(d1, d2))
        for d1, _, _ in cl[:5]:
            cands.append(_frame(d1, _min_rect_dir(H, d1)))
        if refN is not None and len(refN) and cl and len(N):
            # mặt chuẩn cố định trục chính; trục còn lại theo các mặt phẳng khác của mesh
            d1 = cl[0][0]
            for d, _, _ in _normal_clusters(N, A, k=12):
                if abs(d @ d1) < 0.26:
                    cands.append(_frame(d1, d))
        C = np.cov(P.T) if len(P) > 3 else np.eye(3)
        _, v = np.linalg.eigh(C)
        cands.append(_frame(v[:, 2], v[:, 1]))
        if refN is None or not len(refN):
            for n in list(_fib_dirs(400)) + [v[:, i] for i in range(3)]:
                cands.append(_frame(n, _min_rect_dir(H, n)))

    scored = [(F, _align_score(useN, useA, F), _obb_measure(H, F))
              for F in cands if F is not None and np.all(np.isfinite(F))]
    if not scored:
        return np.eye(3), {"angle": 0.0, "kind": "not enough data"}
    smax = max(s for _, s, _ in scored)
    if smax >= 0.15 or (refN is not None and len(refN)):
        pool = [x for x in scored if x[1] >= smax * 0.9]
        kind = "by planar faces" + (" (selected faces)" if refN is not None and len(refN) else "")
    else:
        pool = scored
        kind = "by minimum bounding box"
    if refN is not None and len(refN) and len(N):
        # ưu tiên khớp thêm nhiều mặt của toàn mesh, rồi mới tới hộp bao nhỏ
        F, score, _ = min(pool, key=lambda x: (-round(_align_score(N, A, x[0]), 2), x[2]))
    else:
        F, score, _ = min(pool, key=lambda x: x[2])

    # chọn cách gán trục (24 hướng) theo tuỳ chọn Up
    rots = [M @ F.T for M in _rots24()]
    if mode == "yaw":
        rots = [R for R in rots if R[1, 1] > 0.999]
    elif up == "flat_down" and cl:
        down = cl[0][2]
        f = [R for R in rots if (R @ down)[1] < -0.99]
        rots = f or rots
    elif up == "longest_y":
        p = H @ F
        ext = p.max(0) - p.min(0)
        L = F[:, int(np.argmax(ext))]
        f = [R for R in rots if abs((R @ L)[1]) > 0.99]
        rots = f or rots

    def ang(R):
        return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))
    R = min(rots, key=ang)
    return R, {"angle": ang(R), "kind": kind, "align": score}


def rot90(axis, deg=90):
    a = math.radians(deg)
    c, s = round(math.cos(a)), round(math.sin(a))
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


# =====================================================================
#  MAYA - lay du lieu & ap dung xoay
# =====================================================================
_SHAPE_TYPES = ("mesh", "nurbsSurface", "nurbsCurve")


def _shapes_under(node):
    """Moi shape (mesh / nurbsSurface / nurbsCurve) khong phai intermediate ben duoi node."""
    res = []
    for t in _SHAPE_TYPES:
        for s in cmds.listRelatives(node, ad=True, type=t, fullPath=True) or []:
            if not cmds.getAttr(s + ".intermediateObject") and cmds.getAttr(s + ".visibility"):
                res.append(s)
    if not res and cmds.nodeType(node) in _SHAPE_TYPES:
        res.append(node)
    return res


def _dag(path):
    sl = om.MSelectionList()
    sl.add(path)
    return sl.getDagPath(0)


def gather_geo(nodes):
    """Gom diem world, phap tuyen & dien tich tam giac tu danh sach node."""
    pts, Ns, As = [], [], []
    for node in nodes:
        for s in _shapes_under(node):
            dp = _dag(s)
            typ = cmds.nodeType(s)
            if typ == "mesh":
                fn = om.MFnMesh(dp)
                P = np.array(fn.getPoints(om.MSpace.kWorld), float)[:, :3]
                _, tv = fn.getTriangles()
                T = np.array(tv, np.int64).reshape(-1, 3)
                pts.append(P)
                if len(T):
                    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
                    n = np.cross(b - a, c - a)
                    L = np.linalg.norm(n, axis=1)
                    ok = L > 1e-12
                    Ns.append(n[ok] / L[ok, None])
                    As.append(L[ok] / 2)
            elif typ == "nurbsSurface":
                fn = om.MFnNurbsSurface(dp)
                P = np.array(fn.cvPositions(om.MSpace.kWorld), float)[:, :3]
                pts.append(P)
                u0, u1 = fn.knotDomainInU
                v0, v1 = fn.knotDomainInV
                nu = max(4, fn.numCVsInU * 2)
                nv = max(4, fn.numCVsInV * 2)
                for i in range(nu):
                    for j in range(nv):
                        uu = u0 + (u1 - u0) * (i + 0.5) / nu
                        vv = v0 + (v1 - v0) * (j + 0.5) / nv
                        try:
                            nn = fn.normal(uu, vv, om.MSpace.kWorld)
                        except RuntimeError:
                            continue
                        Ns.append(np.array([[nn.x, nn.y, nn.z]]) / (nn.length() + 1e-20))
                        As.append(np.array([1.0]))
            else:  # nurbsCurve
                fn = om.MFnNurbsCurve(dp)
                P = np.array(fn.cvPositions(om.MSpace.kWorld), float)[:, :3]
                n = max(50, fn.numCVs * 8)
                L = fn.length()
                S = [fn.getPointAtParam(fn.findParamFromLength(L * k / (n - 1)), om.MSpace.kWorld)
                     for k in range(n)]
                pts.append(np.vstack([P, np.array([[p.x, p.y, p.z] for p in S])]))
    if not pts:
        return None, None, None
    P = np.vstack(pts)
    N = np.vstack(Ns) if Ns else None
    A = np.concatenate(As) if As else None
    return P, N, A


def selected_face_normals():
    """Neu user chon face: tra ve {transform: (N, A)} cua cac face do."""
    out = {}
    sel = om.MGlobal.getActiveSelectionList()
    for i in range(sel.length()):
        try:
            dp, comp = sel.getComponent(i)
        except Exception:
            continue
        if comp.isNull() or comp.apiType() != om.MFn.kMeshPolygonComponent:
            continue
        fn = om.MFnMesh(dp)
        ids = om.MFnSingleIndexedComponent(comp).getElements()
        P = np.array(fn.getPoints(om.MSpace.kWorld), float)[:, :3]
        Ns, As = [], []
        for f in ids:
            vs = list(fn.getPolygonVertices(f))
            for k in range(1, len(vs) - 1):  # fan triangulate
                a, b, c = P[vs[0]], P[vs[k]], P[vs[k + 1]]
                n = np.cross(b - a, c - a)
                L = np.linalg.norm(n)
                if L > 1e-12:
                    Ns.append(n / L)
                    As.append(L / 2)
        if dp.apiType() == om.MFn.kMesh:
            dp.pop()  # shape -> transform
        key = dp.fullPathName()
        if Ns:
            pN, pA = out.get(key, (np.zeros((0, 3)), np.zeros(0)))
            out[key] = (np.vstack([pN, Ns]), np.concatenate([pA, As]))
    return out


def selected_roots():
    """Transform duoc chon (bo con neu cha cung duoc chon; face -> object cua no)."""
    sel = cmds.ls(sl=True, long=True, o=True) or []
    nodes = []
    for s in sel:
        if cmds.nodeType(s) in _SHAPE_TYPES:
            s = cmds.listRelatives(s, p=True, fullPath=True)[0]
        if cmds.nodeType(s) not in ("transform", "joint"):
            continue
        if s not in nodes:
            nodes.append(s)
    return [n for n in nodes if not any(n.startswith(o + "|") for o in nodes if o != n)]


def apply_world_rotation(node, R, center):
    """Xoay node quanh center (world) bang R (p_moi = R @ p)."""
    W = np.array(cmds.xform(node, q=True, ws=True, m=True), float).reshape(4, 4)
    M = np.eye(4)
    M[:3, :3] = R.T  # Maya dung vector hang
    T1, T2 = np.eye(4), np.eye(4)
    T1[3, :3] = -center
    T2[3, :3] = center
    W2 = W @ T1 @ M @ T2
    cmds.xform(node, ws=True, m=[float(x) for x in W2.ravel()])


def post_process(node, freeze, center_pivot):
    if freeze:
        try:
            cmds.makeIdentity(node, apply=True, t=False, r=True, s=False, n=0, pn=True)
        except RuntimeError as e:
            om.MGlobal.displayWarning("Could not freeze %s: %s" % (node, e))
    if center_pivot:
        cmds.xform(node, cp=True)


def run_align(mode="auto", up="nearest", per_object=True, freeze=False, center_pivot=True):
    if not ensure_numpy():
        return None
    roots = selected_roots()
    if not roots:
        om.MGlobal.displayWarning("Select objects / groups / curves (or faces as reference).")
        return None
    faces = selected_face_normals()
    groups = [[r] for r in roots] if per_object else [roots]
    report = []
    cmds.undoInfo(openChunk=True, chunkName="AutoAlignAxis")
    try:
        for grp in groups:
            P, N, A = gather_geo(grp)
            if P is None or len(P) < 3:
                report.append("%s: skipped (no geometry)" % grp[0].split("|")[-1])
                continue
            refN = refA = None
            fs = [faces[g] for g in grp if g in faces]
            if fs:
                refN = np.vstack([f[0] for f in fs])
                refA = np.concatenate([f[1] for f in fs])
            R, info = compute_alignment(P, N, A, mode=mode, up=up, refN=refN, refA=refA)
            center = (P.min(0) + P.max(0)) / 2
            for node in grp:
                apply_world_rotation(node, R, center)
                post_process(node, freeze, center_pivot)
            name = grp[0].split("|")[-1] + ("" if len(grp) == 1 else " (+%d)" % (len(grp) - 1))
            report.append("%s: rotated %.2f deg - %s" % (name, info["angle"], info["kind"]))
    finally:
        cmds.undoInfo(closeChunk=True)
    cmds.select([r for r in roots if cmds.objExists(r)], r=True)
    print("[%s] %s" % (APP_TITLE, "\n".join(report)))
    om.MGlobal.displayInfo(" | ".join(report))
    return report


def run_rot90(axis, deg=90, freeze=False):
    if not ensure_numpy():
        return
    roots = selected_roots()
    if not roots:
        om.MGlobal.displayWarning("No object selected.")
        return
    cmds.undoInfo(openChunk=True, chunkName="AutoAlignRot90")
    try:
        for r in roots:
            P, _, _ = gather_geo([r])
            if P is None:
                c = np.array(cmds.xform(r, q=True, ws=True, rp=True))
            else:
                c = (P.min(0) + P.max(0)) / 2
            apply_world_rotation(r, rot90(axis, deg), c)
            post_process(r, freeze, False)
    finally:
        cmds.undoInfo(closeChunk=True)
