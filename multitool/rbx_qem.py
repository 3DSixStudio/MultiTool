import heapq
import numpy as np


def qem_simplify(pos, faces, target, boundary_w=100.0, flip_dot=0.2):
    """Quadric edge-collapse. pos (V,3), faces (F,3) int. Tra ve (newpos (V,3), keep_face_idx, vmap)
    vmap[v] = dinh dai dien sau khi gop; toa do moi = newpos[vmap[v]]."""
    pos = np.asarray(pos, float).copy()
    faces = np.asarray(faces, np.int64)
    V, F = len(pos), len(faces)
    if F <= target:
        return pos, np.arange(F), np.arange(V)
    a, b, c = pos[faces[:, 0]], pos[faces[:, 1]], pos[faces[:, 2]]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    nn = n / np.maximum(area, 1e-12)[:, None]
    d = -np.einsum("ij,ij->i", nn, a)
    p = np.concatenate([nn, d[:, None]], 1)
    K = np.einsum("fi,fj->fij", p, p) * np.maximum(area, 1e-9)[:, None, None]
    Q = np.zeros((V, 4, 4))
    for k in range(3):
        np.add.at(Q, faces[:, k], K)
    # boundary edges -> penalty planes
    edges = {}
    for fi in range(F):
        f = faces[fi]
        for k in range(3):
            u, v = int(f[k]), int(f[(k + 1) % 3])
            key = (u, v) if u < v else (v, u)
            edges.setdefault(key, []).append(fi)
    for (u, v), fl in edges.items():
        if len(fl) == 1:
            e = pos[v] - pos[u]
            m = np.cross(e, nn[fl[0]])
            ln = np.linalg.norm(m)
            if ln < 1e-12:
                continue
            m /= ln
            pl = np.array([m[0], m[1], m[2], -np.dot(m, pos[u])])
            Kb = np.outer(pl, pl) * boundary_w * max(np.dot(e, e), 1e-9)
            Q[u] += Kb; Q[v] += Kb
    vfaces = [set() for _ in range(V)]
    for fi in range(F):
        for k in range(3):
            vfaces[faces[fi, k]].add(fi)
    alive = np.ones(F, bool)
    parent = np.arange(V)
    ver = np.zeros(V, np.int64)
    fv = faces.copy()

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x

    def cost(u, v):
        q = Q[u] + Q[v]
        A = q[:3, :3]; bb = -q[:3, 3]
        try:
            if abs(np.linalg.det(A)) > 1e-10:
                x = np.linalg.solve(A, bb)
                # keep near the edge
                mid = (pos[u] + pos[v]) / 2
                if np.linalg.norm(x - mid) > 2 * np.linalg.norm(pos[u] - pos[v]) + 1e-6:
                    raise ValueError
            else:
                raise ValueError
        except Exception:
            cands = [pos[u], pos[v], (pos[u] + pos[v]) / 2]
            errs = [np.append(x, 1) @ q @ np.append(x, 1) for x in cands]
            x = cands[int(np.argmin(errs))]
        h = np.append(x, 1)
        return float(h @ q @ h), x

    heap = []
    for (u, v) in edges:
        cst, x = cost(u, v)
        heapq.heappush(heap, (cst, u, v, ver[u], ver[v]))
    nf = F
    while nf > target and heap:
        cst, u, v, vu, vv = heapq.heappop(heap)
        if parent[u] != u or parent[v] != v or ver[u] != vu or ver[v] != vv or u == v:
            continue
        cst, x = cost(u, v)
        # flip check
        bad = False
        shared = vfaces[u] & vfaces[v]
        for w in (u, v):
            for fi in vfaces[w]:
                if fi in shared or not alive[fi]:
                    continue
                f = fv[fi]
                P = [pos[k] if k not in (u, v) else x for k in f]
                n0 = np.cross(pos[f[1]] - pos[f[0]], pos[f[2]] - pos[f[0]])
                n1 = np.cross(P[1] - P[0], P[2] - P[0])
                l0, l1 = np.linalg.norm(n0), np.linalg.norm(n1)
                if l1 < 1e-14 or (l0 > 1e-14 and np.dot(n0, n1) / (l0 * l1) < flip_dot):
                    bad = True
                    break
            if bad:
                break
        if bad:
            continue
        # collapse v -> u
        parent[v] = u
        pos[u] = x
        Q[u] = Q[u] + Q[v]
        for fi in shared:
            if alive[fi]:
                alive[fi] = False; nf -= 1
        for fi in vfaces[v]:
            if alive[fi]:
                f = fv[fi]
                f[f == v] = u
                if len(set(f.tolist())) < 3:
                    alive[fi] = False; nf -= 1
                else:
                    vfaces[u].add(fi)
        vfaces[u] = {fi for fi in vfaces[u] if alive[fi]}
        vfaces[v] = set()
        ver[u] += 1
        nb = set()
        for fi in vfaces[u]:
            nb.update(fv[fi].tolist())
        nb.discard(u)
        for w in nb:
            cst2, _ = cost(u, w)
            a_, b_ = (u, w) if u < w else (w, u)
            heapq.heappush(heap, (cst2, a_, b_, ver[a_], ver[b_]))
    vmap = np.array([find(i) for i in range(V)])
    return pos, np.flatnonzero(alive), vmap
