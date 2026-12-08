"""Roblox map (.rbxmx) -> FBX cho Maya (da don dep). Dung boi MultiTool > Export > Roblox Map.
Usage ngoai Maya: python roblox_map_build.py Map.rbxmx OUT_DIR --obj=Map.obj --tex=Map_textures --name=Map_clean
  ASSETS_DIR (tuy chon) = thu muc do fetch_assets.py tao (meshes/, textures/, manifest.json).
  Co ASSETS_DIR -> MeshPart/FileMesh dung mesh that, texture duoc copy + nhuom tint.
  Khong co      -> MeshPart/FileMesh la hop placeholder (ten co MISSING_MESH).
Quy tac:
  - Ball/Cylinder tu sinh low-poly; Union nang (>300 tris) giam luoi bang vertex clustering.
  - Mat dong phang cung huong: giu mat KHONG co texture (khoi dac ben trong), neu hoa
    het thi giu mat nho hon; phan trung cua mat kia bi cat bo. Neu mat bi cat co texture
    va nam gon tren mat giu (>=90%) thi texture duoc chuyen sang vung do cua mat giu.
  - Mat ap sat nhau nguoc huong (bi kep kin) -> cat bo phan trung o ca hai.
  - Gop mesh theo phong/nhom. NeighbourHouse: 1 geometry, nhieu instance.
"""
import sys, os, re, math, json, base64, struct, collections, shutil
import xml.etree.ElementTree as ET
import numpy as np
try:
    from .rbx_qem import qem_simplify
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(globals().get("__file__", "."))))
    from rbx_qem import qem_simplify

_ARGV = globals().get("_ARGV") or sys.argv[1:]
_args = [a for a in _ARGV if not a.startswith("--")]
_opts = dict(a[2:].split("=", 1) for a in _ARGV if a.startswith("--") and "=" in a)
OUT_NAME = _opts.get("name", "Ball_clean")
MATTEX_DIR = _opts.get("mattex")    # thu muc anh van vat lieu (Poly Haven ...) de lam dep tuong/san

# Material Roblox -> (anh van, so stud moi lan lap). Ten anh khong co duoi; tim <ten>*.jpg/png trong MATTEX_DIR
MATTEX_BY_MAT = {
    "Wood": ("laminate_floor_02", 6.0), "WoodPlanks": ("laminate_floor_02", 6.0),
    "CeramicTiles": ("floor_tiles_04", 4.0), "Marble": ("floor_tiles_04", 6.0),
    "Carpet": ("dirty_carpet", 4.0), "Fabric": ("dirty_carpet", 4.0),
    "Plaster": ("beige_wall_001", 8.0),
    "Concrete": ("concrete_floor_worn_001", 8.0), "Pavement": ("concrete_floor_worn_001", 8.0),
}
# ten part -> anh van (uu tien hon material), cho cac part SmoothPlastic nhung la san/tuong
MATTEX_BY_NAME = [("FloorTile", "CeramicTiles"), ("FloorCarpet", "Carpet"), ("FloorWood", "Wood"),
                  ("FloorUp", "Wood"), ("Ceiling", "Plaster"), ("Drywall", "Plaster"), ("Slab", "Concrete"),
                  ("Wainscot", "CeramicTiles"), ("Backsplash", "CeramicTiles")]
# chi lam dep tuong / san: cac nhom cau truc cua nha + san ngoai troi
MATTEX_GROUPS = ("Floors", "InteriorWalls", "ExteriorWalls", "Stairs", "Garage")
MATTEX_OUTSIDE_NAMES = ("Deck", "Patio", "Slab", "Walk", "Driveway", "PoolWall", "PoolFloor", "Waterline")
SRC, OUT = _args[0], _args[1]
ASSETS = _args[2] if len(_args) > 2 else None
OBJ_SRC = _opts.get("obj")          # OBJ xuat tu RobloxVCExport (co du mesh that)
TEX_SRC = _opts.get("tex")          # thu muc anh texture (ten = <assetid>.png)
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)
CSG_KEY = bytes.fromhex("562e6e583120300434690c770c015e001a6037691d522b074f24596553047a")

PART_CLASSES = {"Part", "WedgePart", "CornerWedgePart", "TrussPart", "MeshPart",
                "UnionOperation", "IntersectOperation", "SpawnLocation", "Seat", "VehicleSeat"}
GROUP_CLASSES = {"Model", "Folder"}
MATERIALS = {256: "Plastic", 272: "SmoothPlastic", 288: "Neon", 512: "Wood", 528: "WoodPlanks",
             784: "Marble", 788: "Basalt", 800: "Slate", 804: "CrackedLava", 816: "Concrete",
             820: "Limestone", 832: "Granite", 836: "Pavement", 848: "Brick", 864: "Pebble",
             880: "Cobblestone", 896: "Rock", 912: "Sandstone", 1040: "CorrodedMetal",
             1056: "DiamondPlate", 1072: "Foil", 1088: "Metal", 1280: "Grass", 1284: "LeafyGrass",
             1296: "Sand", 1312: "Fabric", 1328: "Snow", 1344: "Mud", 1360: "Ground",
             1376: "Asphalt", 1392: "Salt", 1536: "Ice", 1552: "Glacier", 1568: "Glass",
             1584: "ForceField", 2304: "Cardboard", 2305: "Carpet", 2306: "CeramicTiles",
             2307: "ClayRoofTiles", 2308: "RoofShingles", 2309: "Leather", 2310: "Plaster",
             2311: "Rubber"}
ID_RE = re.compile(r"(?:rbxassetid://|[?&]id=)(\d+)", re.I)


def asset_id(uri):
    m = ID_RE.search(uri or "")
    return m.group(1) if m else None


# =============================================================== parse
def v3(el):
    g = {c.tag: float(c.text) for c in el}
    return [g["X"], g["Y"], g["Z"]]


def cf(el):
    if el.find("CFrame") is not None:
        el = el.find("CFrame")
    g = {c.tag: float(c.text) for c in el}
    p = np.array([g["X"], g["Y"], g["Z"]])
    R = np.array([[g["R00"], g["R01"], g["R02"]], [g["R10"], g["R11"], g["R12"]],
                  [g["R20"], g["R21"], g["R22"]]])
    return p, R


items, stack = [], []
shared = {}
for ev, el in ET.iterparse(SRC, events=("start", "end")):
    if ev == "start" and el.tag == "Item":
        items.append({"id": len(items), "cls": el.get("class"),
                      "parent": stack[-1] if stack else None, "p": {}, "uris": {}, "kids": []})
        if stack:
            items[stack[-1]]["kids"].append(len(items) - 1)
        stack.append(len(items) - 1)
    elif ev == "end" and el.tag == "Properties" and stack:
        P = items[stack[-1]]["p"]; U = items[stack[-1]]["uris"]
        for c in el:
            n, t = c.get("name"), c.tag
            try:
                if t == "Content":
                    u = c.find("uri")
                    if u is not None and u.text:
                        U[n] = u.text
                elif t == "string" and n in ("MeshId", "TextureId", "TextureID", "ColorMap"):
                    if c.text:
                        U[n] = c.text
                elif n == "Name":
                    P["Name"] = c.text or ""
                elif t == "CoordinateFrame" and n == "CFrame":
                    P["CFrame"] = cf(c)
                elif t == "OptionalCoordinateFrame" and n == "WorldPivotData":
                    if c.find("CFrame") is not None:
                        P["Pivot"] = cf(c)
                elif t == "Vector3" and n in ("size", "InitialSize", "Scale", "Offset", "VertexColor"):
                    P[n] = np.array(v3(c))
                elif t == "Color3uint8":
                    v = int(c.text); P["Color"] = ((v >> 16) & 255, (v >> 8) & 255, v & 255)
                elif t == "Color3" and n == "Color3":
                    g = {x.tag: float(x.text) for x in c}
                    P["Color3"] = (round(g["R"] * 255), round(g["G"] * 255), round(g["B"] * 255))
                elif t in ("float", "double") and n in ("Transparency", "StudsPerTileU", "StudsPerTileV",
                                                          "OffsetStudsU", "OffsetStudsV"):
                    P[n] = float(c.text)
                elif t == "token" and n in ("Material", "shape", "Face", "MeshType", "Shape"):
                    P[n] = int(c.text)
                elif t == "int" and n in ("TriangleCount", "ZIndex"):
                    P[n] = int(c.text)
                elif t == "bool" and n == "UsePartColor":
                    P[n] = c.text == "true"
                elif t == "SharedString" and n == "MeshData2":
                    P[n] = c.text
            except Exception:
                pass
        el.clear()
    elif ev == "end" and el.tag == "Item":
        stack.pop(); el.clear()
    elif ev == "end" and el.tag == "SharedString" and el.get("md5"):
        shared[el.get("md5")] = el.text or ""
        el.clear()
print(f"Doc xong: {len(items)} object")


def name(i):
    return items[i]["p"].get("Name", items[i]["cls"])


def path_list(i):
    out = []
    while i is not None:
        out.append(name(i)); i = items[i]["parent"]
    return list(reversed(out))


# =============================================================== assets (optional)
manifest = {}
if ASSETS and os.path.exists(os.path.join(ASSETS, "manifest.json")):
    manifest = json.load(open(os.path.join(ASSETS, "manifest.json"), encoding="utf-8"))
    print(f"Assets: {len(manifest)} muc")


def read_rbx_mesh(b):
    """-> (pos Nx3, nrm Nx3, uv Nx2, faces Mx3) LOD0, or None."""
    head, _, rest = b.partition(b"\n")
    ver = head.decode("ascii", "ignore").strip().replace("version ", "")
    try:
        if ver.startswith("1."):
            lines = rest.split(b"\n", 1)
            nf = int(lines[0]); nums = re.findall(rb"\[([^\]]*)\]", lines[1])
            vals = [list(map(float, x.split(b","))) for x in nums]
            pos, nrm, uv = [], [], []
            for k in range(0, len(vals) - 2, 3):
                pos.append(vals[k]); nrm.append(vals[k + 1]); uv.append(vals[k + 2][:2])
            pos = np.array(pos)
            if ver == "1.00":
                pos *= 0.5
            faces = np.arange(len(pos)).reshape(-1, 3)
            return pos, np.array(nrm), np.array(uv), faces
        if ver == "2.00":
            hs, vs, fs, nv, nf = struct.unpack_from("<HBBII", rest, 0)
            off, lods = hs, None
        elif ver == "3.00":
            hs, vs, fs, lsz, nl, nv, nf = struct.unpack_from("<HBBHIII", rest, 0)
            off = hs; lods = (nl, None)
        elif ver in ("4.00", "4.01", "5.00"):
            hs, lt, nv, nf, nl, nb, bns, ns, nhq, _ = struct.unpack_from("<HHIIHHIHBB", rest, 0)
            off, vs = hs, 40; lods = (nl, nb)
        elif ver in ("6.00", "7.00"):
            off, core, lodl = 0, None, ()
            while off + 16 <= len(rest):
                ct = rest[off:off + 8].rstrip(b"\x00").decode("ascii", "ignore")
                cv, cs = struct.unpack_from("<II", rest, off + 8)
                d = rest[off + 16: off + 16 + cs]
                if ct == "COREMESH":
                    core = (cv, d)
                elif ct == "LODS" and cv == 1:
                    _, _, n = struct.unpack_from("<HBI", d, 0)
                    lodl = struct.unpack_from(f"<{n}I", d, 7)
                off += 16 + cs
            if core is None:
                return None
            cv, d = core
            if cv == 1:
                nv = struct.unpack_from("<I", d, 0)[0]
                V = np.frombuffer(d, dtype=np.uint8, count=nv * 40, offset=4).reshape(nv, 40)
                nf = struct.unpack_from("<I", d, 4 + nv * 40)[0]
                F = np.frombuffer(d, dtype="<u4", count=nf * 3, offset=8 + nv * 40).reshape(nf, 3)
                fl = V[:, :32].copy().view("<f4").reshape(nv, 8)
                if len(lodl) >= 2:
                    F = F[lodl[0]:lodl[1]]
                return fl[:, 0:3].astype(float), fl[:, 3:6].astype(float), fl[:, 6:8].astype(float), F.astype(int)
            try:
                import DracoPy
                m = DracoPy.decode(d)
                pos = np.array(m.points, dtype=float); F = np.array(m.faces, dtype=int)
                uv = np.array(m.tex_coord, dtype=float) if getattr(m, "tex_coord", None) is not None and len(m.tex_coord) else np.zeros((len(pos), 2))
                nr = np.array(m.normals, dtype=float) if getattr(m, "normals", None) is not None and len(m.normals) else np.zeros_like(pos)
                if len(lodl) >= 2:
                    F = F[lodl[0]:lodl[1]]
                return pos, nr, uv, F
            except Exception:
                return None
        else:
            return None
        V = np.frombuffer(rest, dtype=np.uint8, count=nv * vs, offset=off).reshape(nv, vs)
        fl = V[:, :32].copy().view("<f4").reshape(nv, 8)
        o2 = off + nv * vs
        if ver in ("4.00", "4.01", "5.00") and lods[1]:
            o2 += nv * 8
        F = np.frombuffer(rest, dtype="<u4", count=nf * 3, offset=o2).reshape(nf, 3)
        if lods and lods[0]:
            lo = struct.unpack_from(f"<{lods[0]}I", rest, o2 + nf * 12)
            if len(lo) >= 2:
                F = F[lo[0]:lo[1]]
        return fl[:, 0:3].astype(float), fl[:, 3:6].astype(float), fl[:, 6:8].astype(float), F.astype(int)
    except Exception:
        return None


mesh_cache = {}


def load_mesh(aid):
    if aid in mesh_cache:
        return mesh_cache[aid]
    rec = manifest.get(aid, {})
    m = None
    f = rec.get("file")
    if f and not os.path.isabs(f) and ASSETS:
        f2 = os.path.join(ASSETS, "meshes", os.path.basename(f))
        f = f2 if os.path.exists(f2) else f
    if f and os.path.exists(f):
        m = read_rbx_mesh(open(f, "rb").read())
    mesh_cache[aid] = m
    return m


def texture_file(aid):
    if TEX_SRC and aid:
        for ext in ("png", "jpg", "jpeg", "tga", "webp"):
            p = os.path.join(TEX_SRC, f"{aid}.{ext}")
            if os.path.exists(p):
                return p
    rec = manifest.get(aid, {})
    f = rec.get("file")
    if f and ASSETS and not os.path.exists(f):
        f = os.path.join(ASSETS, "textures", os.path.basename(f))
    return f if f and os.path.exists(f) else None



# =============================================================== cartoon textures (tu ve, khong can tai)
STYLE = _opts.get("style", "")        # "cartoon" -> moi Material co van cartoon tu ve
CARTOON_BY_MAT = {
    "Wood": ("planks", 4.0), "WoodPlanks": ("planks", 4.0), "CeramicTiles": ("tiles", 4.0),
    "Marble": ("tiles", 6.0), "Carpet": ("carpet", 4.0), "Fabric": ("carpet", 3.0),
    "Plaster": ("plaster", 8.0), "Concrete": ("concrete", 8.0), "Pavement": ("concrete", 8.0),
    "Asphalt": ("concrete", 10.0), "Limestone": ("concrete", 8.0), "Brick": ("brick", 6.0),
    "RoofShingles": ("shingles", 6.0), "ClayRoofTiles": ("shingles", 6.0),
    "Grass": ("grass", 8.0), "LeafyGrass": ("grass", 8.0), "Ground": ("grass", 8.0), "Mud": ("grass", 8.0),
    "Sand": ("sand", 6.0), "Snow": ("sand", 8.0), "Salt": ("sand", 6.0),
    "Slate": ("stone", 6.0), "Granite": ("stone", 6.0), "Cobblestone": ("stone", 5.0),
    "Pebble": ("stone", 4.0), "Rock": ("stone", 6.0), "Basalt": ("stone", 6.0), "Sandstone": ("stone", 6.0),
    "Metal": ("metal", 4.0), "DiamondPlate": ("metal", 4.0), "CorrodedMetal": ("metal", 4.0),
}
_cartoon_cache = {}


def _tnoise(S, scale, rng):
    """Nhieu tuan hoan (lap lien mach) bang loc FFT."""
    f = np.fft.fftfreq(S)
    k = np.exp(-((f[:, None] ** 2 + f[None, :] ** 2) * (scale ** 2) * 30))
    n = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(0, 1, (S, S))) * k))
    return n / (np.abs(n).max() + 1e-9)


def _box(a, x0, x1, y0, y1, v):
    a[y0:y1, x0:x1] = v


def cartoon_detail(kind, S=512):
    """Anh do sang ~1.0 (nhan voi mau part). Net don gian, vien ro, kieu cartoon."""
    if kind in _cartoon_cache:
        return _cartoon_cache[kind]
    rng = np.random.default_rng(7)
    a = np.ones((S, S))
    yy, xx = np.mgrid[0:S, 0:S]
    if kind == "planks":
        rows = 4; h = S // rows
        for r in range(rows):
            off = (r * 37 % 4) * S // 4
            cuts = [(off + j * S // 2) % S for j in range(2)]
            for j in range(2):
                x0 = cuts[j]; L = S // 2
                tone = 0.93 + 0.11 * rng.random()
                xs = (np.arange(L) + x0) % S
                a[r * h:(r + 1) * h][:, xs] = tone
            a[r * h:r * h + 3, :] *= 1.08                       # canh sang tren
            a[(r + 1) * h - 4:(r + 1) * h, :] = 0.55            # vien toi
            for c in cuts:
                a[r * h:(r + 1) * h, max(c - 2, 0):c + 2] = 0.55
        a *= 1 + 0.035 * np.sin(xx / 9.0 + 6 * _tnoise(S, 3, rng))
    elif kind == "tiles":
        n = 4; w = S // n
        for i in range(n):
            for j in range(n):
                _box(a, i * w, (i + 1) * w, j * w, (j + 1) * w, 0.97 + 0.06 * rng.random())
        m = (xx % w < 6) | (yy % w < 6)
        hl = ((xx % w >= 6) & (xx % w < 10)) | ((yy % w >= 6) & (yy % w < 10))
        sh = (xx % w >= w - 4) | (yy % w >= w - 4)
        a[hl] *= 1.08; a[sh] *= 0.9; a[m] = 0.62
    elif kind == "brick":
        rows = 8; h = S // rows; L = S // 4
        for r in range(rows):
            off = (L // 2) * (r % 2)
            for j in range(5):
                x0 = j * L - off
                tone = 0.9 + 0.14 * rng.random()
                xs = np.arange(x0, x0 + L) % S
                a[r * h:(r + 1) * h][:, xs] = tone
                a[r * h:(r + 1) * h, [(x0) % S, (x0 + 1) % S, (x0 + 2) % S, (x0 + 3) % S, (x0 + 4) % S]] = 1.3
            a[r * h:r * h + 5, :] = 1.3
            a[r * h + 5:r * h + 8, :] *= 1.06
    elif kind == "shingles":
        rows = 8; h = S // rows; w = S // 8
        for r in range(rows):
            off = (w // 2) * (r % 2)
            band = a[r * h:(r + 1) * h]
            t = np.linspace(0.86, 1.06, h)[:, None]
            band *= t
            lx = (np.arange(S) + off) % w
            for y in range(h):
                yy_ = y / h
                edge = (lx < 3) | (lx > w - 3)
                band[y, edge & (yy_ > 0.25)] = 0.6
            arc = np.abs(((np.arange(S) + off) % w) - w / 2) / (w / 2)
            bottom = (h - 4 - (arc ** 2) * 10).astype(int)
            for x in range(S):
                band[max(bottom[x], 0):, x] = 0.6
        a = np.clip(a, 0.5, 1.15)
    elif kind == "grass":
        a += 0.05 * _tnoise(S, 6, rng)
        for _ in range(140):
            cx, cy = rng.integers(0, S, 2); hgt = rng.integers(10, 18)
            for b in (-1, 0, 1):
                for t in range(hgt):
                    x = (cx + b * t // 3) % S; y = (cy - t) % S
                    a[y, x] = 0.78 if t < hgt - 3 else 1.1
                    a[y, (x + 1) % S] = 0.82
    elif kind == "stone":
        pts = rng.random((22, 2)) * S
        P = np.concatenate([pts + [dx * S, dy * S] for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
        d = np.stack([np.hypot(xx - px, yy - py) for px, py in P], 0)
        srt = np.sort(d, 0)
        cell = np.argmin(d, 0) % len(pts)
        tones = 0.9 + 0.15 * rng.random(len(pts))
        a = tones[cell]
        a[(srt[1] - srt[0]) < 5] = 0.6
        a[((srt[1] - srt[0]) >= 5) & ((srt[1] - srt[0]) < 9)] *= 1.07
    elif kind == "concrete":
        a += 0.04 * _tnoise(S, 5, rng) + 0.015 * rng.normal(0, 1, (S, S))
        a[(xx % (S // 2) < 3) | (yy % (S // 2) < 3)] = 0.78
    elif kind == "carpet":
        a += 0.03 * _tnoise(S, 4, rng)
        a[((xx // 8 + yy // 8) % 2 == 0) & (xx % 8 < 2) & (yy % 8 < 2)] *= 0.93
    elif kind == "sand":
        a += 0.03 * _tnoise(S, 6, rng)
        dots = rng.random((S, S)) < 0.004
        a[dots] = 0.82
    elif kind == "metal":
        a *= 0.96 + 0.08 * np.exp(-((yy - S * 0.3) / (S * 0.12)) ** 2)
    elif kind == "plaster":
        a += 0.02 * _tnoise(S, 8, rng)
    elif kind == "grain":
        warp = 10 * _tnoise(S, 6, rng)
        a *= 1 + 0.05 * np.sin((yy + warp) / 6.0) + 0.03 * np.sin((yy + warp * 1.7) / 2.3)
    a = a / a.mean()
    _cartoon_cache[kind] = a
    return a


def _write_png(path, rgb):
    import zlib
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def bake_cartoon(kind, tint, dst):
    S = 256 if kind in ("plaster", "carpet", "sand", "metal", "concrete", "grass", "grain") else 512
    d = cartoon_detail(kind, S)
    rgb = np.clip(d[:, :, None] * np.array(tint, float)[None, None, :], 0, 255).astype(np.uint8)
    _write_png(dst, rgb)


# =============================================================== materials
mats = {}   # key -> dict


def hexc(c):
    return "%02X%02X%02X" % tuple(int(x) for x in c)


def mat_color(color, material, transp):
    mname = MATERIALS.get(material, str(material))
    key = f"{mname}_{hexc(color)}" + (f"_T{int(round(transp * 100))}" if transp > 0.001 else "")
    if key not in mats:
        mats[key] = {"color": color, "tex": None, "transp": transp, "rmat": mname}
    return key


def mat_tex(tid, tint, transp, base_color=None):
    key = f"TEX_{tid}_{hexc(tint)}" + (f"_T{int(round(transp * 100))}" if transp > 0.001 else "")
    if key not in mats:
        mats[key] = {"color": tint, "tex": tid, "tint": tint, "transp": transp, "rmat": "Texture"}
    return key


STRUCT_HOUSE = ("Floors", "InteriorWalls", "ExteriorWalls", "Stairs", "Garage", "Roof")
STRUCT_NAMES = ("floor", "wall", "ceiling", "roof", "lawn", "ground", "grass", "road", "sidewalk", "curb",
                "driveway", "walk", "path", "patio", "deck", "slab", "court", "stoop", "step", "pool",
                "coping", "waterline", "plaster", "brick", "siding", "drywall", "wainscot", "backsplash",
                "foundation", "body", "gable", "hill", "bed", "soil", "joint", "seam", "edge", "pave")


def is_structural(pid):
    """San / tuong / mai / nen ngoai troi -> duoc dung van be mat. Do vat (Props, Beautify...) -> khong."""
    pl = path_list(pid)
    if len(pl) > 3 and pl[2] == "House":
        if pl[3] in STRUCT_HOUSE:
            return True
        return False
    if len(pl) > 3 and pl[2] == "Outside":
        nm = pl[-1].lower()
        if any(k in nm for k in STRUCT_NAMES):
            return True
        sz = sorted(items[pid]["p"].get("size", [0, 0, 0]))
        return sz[1] >= 6 and sz[2] >= 6               # mat lon (nen, mat duong) trong khu ngoai
    return False


TEX_PALETTE = collections.defaultdict(list)
TEX_MAX_COLORS = int(_opts.get("tex_colors", 3))


def quantize_tint(texname, color):
    """Gom mau gan nhau de moi loai van chi con vai texture."""
    pal = TEX_PALETTE[texname]
    c = np.array(color, float)
    if pal:
        d = [float(np.linalg.norm(c - np.array(p))) for p in pal]
        j = int(np.argmin(d))
        if d[j] < 40 or len(pal) >= TEX_MAX_COLORS:
            return pal[j]
    pal.append(tuple(int(x) for x in color))
    return pal[-1]


def mat_mattex(texname, color, transp):
    color = quantize_tint(texname, color)
    key = f"MT_{texname}_{hexc(color)}" + (f"_T{int(round(transp * 100))}" if transp > 0.001 else "")
    if key not in mats:
        mats[key] = {"color": color, "tex": texname, "tint": color, "transp": transp, "rmat": "MatTex",
                     "mattex": True}
    return key


def mattex_for_part(pid):
    """-> (texname, studs) neu part la tuong/san can lam dep, nguoc lai None."""
    if STYLE == "cartoon":
        nm = name(pid)
        mname = None
        for key, mm in MATTEX_BY_NAME:
            if key.lower() in nm.lower():
                mname = mm
                break
        mname = mname or MATERIALS.get(items[pid]["p"].get("Material", 256))
        if is_structural(pid):
            got = CARTOON_BY_MAT.get(mname)
            if got and got[0] in ("plaster",):
                return None                   # tuong son: mau phang kieu cartoon
            return got
        # do vat: go -> van go doc nhe (khong ke van san); vai/da/kim loai -> mau phang
        if mname in ("Wood", "WoodPlanks") and float(max(items[pid]["p"].get("size", [0, 0, 0]))) >= 1.5:
            return ("grain", 3.0)
        return None
    if not MATTEX_DIR:
        return None
    pl = path_list(pid)
    nm = pl[-1]
    in_house = len(pl) > 3 and pl[2] == "House" and pl[3] in MATTEX_GROUPS
    outside_floor = len(pl) > 3 and pl[2] == "Outside" and any(k in nm for k in MATTEX_OUTSIDE_NAMES)
    if not (in_house or outside_floor):
        return None
    mname = None
    for key, mm in MATTEX_BY_NAME:
        if key.lower() in nm.lower():
            mname = mm
            break
    if mname is None:
        mname = MATERIALS.get(items[pid]["p"].get("Material", 256))
    return MATTEX_BY_MAT.get(mname)


def mat_missing(aid):
    key = f"MISSING_MESH_{aid}"
    if key not in mats:
        mats[key] = {"color": (255, 0, 255), "tex": None, "transp": 0, "rmat": "Missing"}
    return key


# =============================================================== geometry helpers
# face record: dict(pts=[np3], uvm=(au,bu,av,bv) or None, uvs=[..] , nrm=np3, smooth=[np3]|None,
#                   mat=key, part=pid, planar=bool, tex=bool)
NORMAL_IDS = {0: (0, 1), 1: (1, 1), 2: (2, 1), 3: (0, -1), 4: (1, -1), 5: (2, -1)}
# texture axes per face in local space (u right, v down)
FACE_UV = {0: ((0, 0, -1), (0, -1, 0)), 3: ((0, 0, 1), (0, -1, 0)),
           2: ((1, 0, 0), (0, -1, 0)), 5: ((-1, 0, 0), (0, -1, 0)),
           1: ((1, 0, 0), (0, 0, 1)), 4: ((1, 0, 0), (0, 0, -1))}


def box_faces(center, R, size, pid, matfor, texinfo):
    """Six planar faces of an oriented box. matfor(fid)->mat, texinfo(fid)->(mat, tile/decal params) or None"""
    out = []
    hs = size / 2.0
    for fid, (ax, sg) in NORMAL_IDS.items():
        n_l = np.zeros(3); n_l[ax] = sg
        u_l, v_l = np.array(FACE_UV[fid][0], float), np.array(FACE_UV[fid][1], float)
        # corners: center + n*hs + +-u*hs + +-v*hs
        ua = int(np.argmax(np.abs(u_l))); va = int(np.argmax(np.abs(v_l)))
        cen_l = n_l * hs[ax]
        corners_l = []
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corners_l.append(cen_l + u_l * hs[ua] * a + v_l * hs[va] * b)
        pts = [center + R @ c for c in corners_l]
        n_w = R @ n_l
        if np.dot(np.cross(pts[1] - pts[0], pts[2] - pts[0]), n_w) < 0:
            pts = pts[::-1]
        u_w, v_w = R @ u_l, R @ v_l
        origin = center + R @ (cen_l - u_l * hs[ua] - v_l * hs[va])   # top-left corner
        ti = texinfo(fid)
        if ti:
            mk, kind, prm = ti
            if kind in ("tile", "mtile"):
                su, sv, ou, ov = prm
                au = u_w / su; bu = (-np.dot(origin, u_w) + ou) / su
                av = -v_w / sv; bv = -(-np.dot(origin, v_w) + ov) / sv
            else:  # decal: stretch 0..1
                W, H = 2 * hs[ua], 2 * hs[va]
                au = u_w / W; bu = -np.dot(origin, u_w) / W
                av = -v_w / H; bv = 1 + np.dot(origin, v_w) / H
            out.append({"pts": pts, "uvm": (au, bu, av, bv), "nrm": n_w, "smooth": None,
                        "mat": mk, "part": pid, "planar": True, "tex": kind != "mtile", "fid": fid,
                        "thick": 2 * hs[ax]})
        else:
            W, H = max(2 * hs[ua], 1e-6), max(2 * hs[va], 1e-6)
            au = u_w / 8.0; bu = -np.dot(origin, u_w) / 8.0
            av = -v_w / 8.0; bv = np.dot(origin, v_w) / 8.0
            out.append({"pts": pts, "uvm": (au, bu, av, bv), "nrm": n_w, "smooth": None,
                        "mat": matfor(fid), "part": pid, "planar": True, "tex": False, "fid": fid,
                        "thick": 2 * hs[ax]})
    return out


def tri_face(pts, nrm, mat, pid, uvs=None, smooth=None):
    n = nrm if nrm is not None else np.cross(pts[1] - pts[0], pts[2] - pts[0])
    ln = np.linalg.norm(n)
    n = n / ln if ln > 1e-12 else np.array([0, 1, 0.])
    if uvs is None:
        # planar projection
        a = np.array([1, 0, 0.]) if abs(n[0]) < 0.9 else np.array([0, 1, 0.])
        u = np.cross(n, a); u /= np.linalg.norm(u); v = np.cross(n, u)
        uvs = [(np.dot(p, u) / 8.0, np.dot(p, v) / 8.0) for p in pts]
    return {"pts": pts, "uvs": uvs, "nrm": n, "smooth": smooth, "mat": mat, "part": pid,
            "planar": False, "tex": False}


def wedge_faces(center, R, size, pid, mat):
    x, y, z = size / 2
    L = lambda a: center + R @ np.array(a, float)
    A, B, C, D = L((-x, -y, -z)), L((x, -y, -z)), L((x, -y, z)), L((-x, -y, z))  # bottom
    E, F = L((-x, y, z)), L((x, y, z))                                          # top back edge
    polys = [[A, D, C, B], [D, E, F, C], [A, E, D], [B, C, F], [A, B, F, E]]
    return [tri_face(p, None, mat, pid) for p in polys]


def cornerwedge_faces(center, R, size, pid, mat):
    x, y, z = size / 2
    L = lambda a: center + R @ np.array(a, float)
    A, B, C, D = L((-x, -y, -z)), L((x, -y, -z)), L((x, -y, z)), L((-x, -y, z))
    T = L((x, y, -z))
    polys = [[A, D, C, B], [A, B, T], [B, C, T], [C, D, T], [D, A, T]]
    return [tri_face(p, None, mat, pid) for p in polys]


def sphere_faces(center, R, size, pid, mat, seg=None, rings=None):
    out = []
    rad = size / 2
    rmax = float(max(rad))
    if seg is None:
        seg, rings = (6, 3) if rmax < 0.6 else (8, 4) if rmax < 2.5 else (12, 6)
    def P(i, j):
        th = math.pi * j / rings; ph = 2 * math.pi * i / seg
        d = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
        return center + R @ (d * rad), R @ (d / np.maximum(rad, 1e-6) / np.linalg.norm(d / np.maximum(rad, 1e-6)))
    for j in range(rings):
        for i in range(seg):
            a, na = P(i, j); b, nb = P(i + 1, j); c, nc = P(i + 1, j + 1); d, nd = P(i, j + 1)
            if j == 0:
                out.append(tri_face([a, c, d], None, mat, pid, smooth=[na, nc, nd]))
            elif j == rings - 1:
                out.append(tri_face([a, b, c], None, mat, pid, smooth=[na, nb, nc]))
            else:
                out.append(tri_face([a, b, c, d], None, mat, pid, smooth=[na, nb, nc, nd]))
    for f in out:  # orient outward
        cen = sum(f["pts"]) / len(f["pts"])
        if np.dot(f["nrm"], cen - center) < 0:
            f["pts"] = f["pts"][::-1]; f["smooth"] = f["smooth"][::-1]; f["nrm"] = -f["nrm"]
    return out


def cylinder_faces(center, R, size, pid, mat, axis=0, seg=None):
    """Roblox Part cylinder: axis X, radius = min(other two)/2 (ellipse scaled to size)."""
    out = []
    o = [k for k in range(3) if k != axis]
    if seg is None:
        rmax = max(size[o[0]], size[o[1]]) / 2
        seg = 6 if rmax < 0.3 else 8 if rmax < 1.0 else 12 if rmax < 4 else 16
    hl = size[axis] / 2
    r1, r2 = size[o[0]] / 2, size[o[1]] / 2
    ring = []
    for i in range(seg):
        ph = 2 * math.pi * i / seg
        d = np.zeros(3); d[o[0]] = math.cos(ph) * r1; d[o[1]] = math.sin(ph) * r2
        nn = np.zeros(3); nn[o[0]] = math.cos(ph) / max(r1, 1e-6); nn[o[1]] = math.sin(ph) / max(r2, 1e-6)
        nn /= np.linalg.norm(nn)
        ring.append((d, nn))
    ax = np.zeros(3); ax[axis] = 1
    for i in range(seg):
        (d0, n0), (d1, n1) = ring[i], ring[(i + 1) % seg]
        q = [center + R @ (d0 - ax * hl), center + R @ (d1 - ax * hl),
             center + R @ (d1 + ax * hl), center + R @ (d0 + ax * hl)]
        f = tri_face(q, None, mat, pid, smooth=[R @ n0, R @ n1, R @ n1, R @ n0])
        cen = sum(q) / 4
        if np.dot(f["nrm"], cen - center) < 0:
            f["pts"] = q[::-1]; f["smooth"] = f["smooth"][::-1]; f["nrm"] = -f["nrm"]
        out.append(f)
    for sg in (1, -1):
        cap = [center + R @ (d + ax * hl * sg) for d, _ in ring]
        f = tri_face(cap, R @ (ax * sg), mat, pid)
        if np.dot(np.cross(cap[1] - cap[0], cap[2] - cap[0]), R @ (ax * sg)) < 0:
            f["pts"] = cap[::-1]
        out.append(f)
    return out


def decimate(pos, faces, cells=12):
    mn, mx = pos.min(0), pos.max(0)
    ext = np.maximum(mx - mn, 1e-6)
    q = np.floor((pos - mn) / ext * cells).clip(0, cells - 1).astype(int)
    keyv = q[:, 0] * cells * cells + q[:, 1] * cells + q[:, 2]
    uniq, inv = np.unique(keyv, return_inverse=True)
    newpos = np.zeros((len(uniq), 3)); cnt = np.zeros(len(uniq))
    np.add.at(newpos, inv, pos); np.add.at(cnt, inv, 1)
    newpos /= cnt[:, None]
    F = inv[faces]
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    F = F[ok]
    F = np.unique(np.sort(F, axis=1), axis=0, return_index=True)[1]
    F = inv[faces][ok][np.sort(F)]
    return newpos, F, inv


SMOOTH_ANGLE = float(_opts.get("smooth_angle", 45))


def autosmooth(W, angle=None):
    """W (n,3,3) tam giac -> normal moi goc (n,3,3): mem trong goc < angle, cung ngoai goc (auto-smooth)."""
    angle = SMOOTH_ANGLE if angle is None else angle
    W = np.asarray(W, float)
    fn = np.cross(W[:, 1] - W[:, 0], W[:, 2] - W[:, 0])
    ar = np.linalg.norm(fn, axis=1, keepdims=True)
    fnu = fn / np.maximum(ar, 1e-12)
    keys = np.round(W.reshape(-1, 3), 3)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3))
    np.add.at(acc, inv, np.repeat(fn, 3, axis=0))          # area weighted
    vn = acc[inv]
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    cn = np.repeat(fnu, 3, axis=0)
    ok = np.einsum("ij,ij->i", vn, cn) >= math.cos(math.radians(angle))
    out = np.where(ok[:, None], vn, cn)
    return out.reshape(-1, 3, 3)


def mesh_faces(pos, nrm, uvs, F, center, R, scale_vec, offset, pid, mat, colors=None, matfn=None):
    out = []
    W = (pos * scale_vec + offset) @ R.T + center
    N = None
    if nrm is not None and len(nrm) == len(pos):
        N = (nrm / np.maximum(scale_vec, 1e-6)) @ R.T
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    AS = autosmooth(W[np.asarray(F)]) if N is None and len(F) else None
    for ti, tri in enumerate(F):
        a, b, c = int(tri[0]), int(tri[1]), int(tri[2])
        pts = [W[a], W[b], W[c]]
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        if np.linalg.norm(n) < 1e-10:
            continue
        m = matfn(a) if matfn else mat
        uv = [(uvs[k][0], 1 - uvs[k][1]) for k in (a, b, c)] if uvs is not None else None
        sm = [N[a], N[b], N[c]] if N is not None else [AS[ti, 0], AS[ti, 1], AS[ti, 2]]
        out.append(tri_face(pts, None, m, pid, uvs=uv, smooth=sm))
    return out


# =============================================================== CSG union mesh
def csg_mesh(md5):
    raw = shared.get(md5 or "", "")
    if not raw:
        return None
    b = base64.b64decode("".join(raw.split()))
    if not b:
        return None
    if b[:6] != b"CSGMDL":
        b = bytes(x ^ CSG_KEY[i % 31] for i, x in enumerate(b))
    if b[:6] != b"CSGMDL":
        return None
    try:
        nv, st = struct.unpack_from("<ii", b, 42)
        o = 50
        V = np.frombuffer(b, dtype=np.uint8, count=nv * st, offset=o).reshape(nv, st)
        pos = V[:, 0:12].copy().view("<f4").reshape(nv, 3).astype(float)
        nrm = V[:, 12:24].copy().view("<f4").reshape(nv, 3).astype(float)
        col = V[:, 24:27].astype(int)
        o2 = o + nv * st
        ni = struct.unpack_from("<i", b, o2)[0]
        F = np.frombuffer(b, dtype="<u4", count=ni, offset=o2 + 4).reshape(-1, 3).astype(int)
        return pos, nrm, col, F
    except Exception:
        return None


# =============================================================== build parts
stats = collections.Counter()
placeholders = []
ph_parts = []
faces_by_part = {}


# =============================================================== them cua cho o cua con trong
ADD_DOORS = _opts.get("add_doors", "0") == "1"
def find_missing_doors(items, name, path_list, verbose=False):
    """Tim o cua (DoorCasing) chua co canh cua. -> list dict(center, axis_dir, normal, width, height, floor_y, thick, room)."""
    import numpy as np
    cas = [r["id"] if "id" in r else i for i, r in enumerate(items)
           if r["p"].get("Name") == "DoorCasing" and "CFrame" in r["p"] and "size" in r["p"]]
    def ext(i):
        c, R = items[i]["p"]["CFrame"]; s = items[i]["p"]["size"]
        return c, np.abs(R) @ s
    # cluster
    par = {i: i for i in cas}
    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    for a in range(len(cas)):
        ca, _ = ext(cas[a])
        for b in range(a + 1, len(cas)):
            cb, _ = ext(cas[b])
            if np.hypot(ca[0] - cb[0], ca[2] - cb[2]) < 3.4 and abs(ca[1] - cb[1]) < 6:
                par[f(cas[a])] = f(cas[b])
    groups = {}
    for i in cas:
        groups.setdefault(f(i), []).append(i)
    # door-ish parts (existing doors, open or closed)
    doorish = []
    for i, r in enumerate(items):
        if "CFrame" not in r["p"] or "size" not in r["p"]:
            continue
        nm = r["p"].get("Name", "")
        if nm in ("DoorCasing", "DoorTrim", "Casing", "CasingIn"):
            continue
        pl = path_list(i)
        if any("door" in x.lower() for x in pl[2:-1]) or nm in ("Slab", "Door", "DoorPanel"):
            c, e = ext(i)
            if e[1] >= 5.5:
                doorish.append(c)
    out = []
    for g, mem in groups.items():
        if len(mem) < 3:
            continue
        E = [ext(i) for i in mem]
        heads = [(i, c, e) for i, (c, e) in zip(mem, E) if e[1] < 0.8]
        jambs = [(i, c, e) for i, (c, e) in zip(mem, E) if e[1] >= 3]
        if not heads or len(jambs) < 2:
            continue
        hi, hc, he = max(heads, key=lambda t: max(t[2][0], t[2][2]))
        d = np.array([1.0, 0, 0]) if he[0] >= he[2] else np.array([0, 0, 1.0])
        n = np.array([d[2], 0, d[0]])
        top = min(c[1] - e[1] / 2 for _, c, e in heads)
        floor = min(c[1] - e[1] / 2 for _, c, e in jambs)
        t0 = float(np.dot(hc, d))
        left = [float(np.dot(c, d)) + float(np.dot(e, d)) / 2 for _, c, e in jambs if np.dot(c, d) < t0]
        right = [float(np.dot(c, d)) - float(np.dot(e, d)) / 2 for _, c, e in jambs if np.dot(c, d) > t0]
        if not left or not right:
            continue
        tl, tr = max(left), min(right)
        width = tr - tl
        if width < 2 or width > 8:
            continue
        nn = [float(np.dot(c, n)) for _, c, e in jambs]
        nmid = (min(nn) + max(nn)) / 2
        center = d * ((tl + tr) / 2) + n * nmid
        center[1] = (top + floor) / 2
        height = top - floor
        has = any(np.hypot(p[0] - center[0], p[2] - center[2]) < width / 2 + 4.6 and abs(p[1] - center[1]) < 4.5
                  for p in doorish)
        room = path_list(mem[0])[3] if len(path_list(mem[0])) > 3 else ""
        if verbose:
            print(room, np.round(center, 2), "w", round(width, 2), "h", round(height, 2), "dir", d, "HAS" if has else "MISSING")
        if not has:
            out.append({"center": center, "dir": d, "normal": n, "width": width, "height": height,
                        "floor": floor, "room": room, "casing": mem})
    return out


def _new_item(cls, parent, props):
    it = {"id": len(items), "cls": cls, "parent": parent, "p": props, "uris": {}, "kids": []}
    items.append(it)
    if parent is not None:
        items[parent]["kids"].append(it["id"])
    return it["id"]


def add_missing_doors():
    ops = find_missing_doors(items, name, path_list)
    if not ops:
        return 0
    doors_folder = None
    for i, r in enumerate(items):
        pl = path_list(i)
        if r["cls"] in GROUP_CLASSES and len(pl) == 4 and pl[2] == "House" and pl[3] == "Doors":
            doors_folder = i
            break
    if doors_folder is None:
        doors_folder = items[0]["id"]
    up = np.array([0.0, 1.0, 0.0])
    for k, o in enumerate(ops):
        d = o["dir"] / np.linalg.norm(o["dir"]); n = np.cross(d, up)
        R = np.stack([d, up, n], axis=1)
        w, h = o["width"] - 0.1, o["height"] - 0.08
        c = o["center"].copy(); c[1] = o["floor"] + 0.04 + h / 2
        exterior = o["room"] == "Doors"
        front = exterior and o["width"] > 4.4
        slab_col = (142, 59, 46) if front else (236, 233, 226)
        pan_col = (122, 48, 38) if front else (226, 223, 216)
        mdl = _new_item("Model", doors_folder, {"Name": f"AutoDoor_{k + 1}"})

        def part(nm, off, size, col, mat=272, shape=1):
            _new_item("Part", mdl, {"Name": nm, "CFrame": (c + R @ np.array(off, float), R),
                                    "size": np.array(size, float), "Color": col, "Material": mat,
                                    "shape": shape, "Transparency": 0.0})
        part("Slab", (0, 0, 0), (w, h, 0.35), slab_col)
        pw = w * 0.71
        for side in (1, -1):
            z = side * 0.205
            part("Panel", (0.0, h * 0.2, z), (pw, h * 0.4, 0.06), pan_col)
            part("Panel", (0.0, -h * 0.26, z), (pw, h * 0.36, 0.06), pan_col)
            kx = -(w / 2 - 0.5)
            part("Rose", (kx, -0.43, side * 0.235), (0.3, 0.3, 0.12), (190, 170, 120), 1088)
            part("Knob", (kx, -0.43, side * 0.37), (0.38, 0.38, 0.38), (190, 170, 120), 1088, 0)
    return len(ops)



# =============================================================== them do con thieu theo loai phong
ADD_MISSING = _opts.get("add_missing", "0") == "1"
ROOM_NEEDS = {   # loai phong -> (ten asset can co, cach dung)
    "bedroom": [("Nightstand", "nightstand")],
}


def _room_kind(nm, kids):
    low = nm.lower(); ks = " ".join(kids).lower()
    if "bath" in low or "toilet" in ks:
        return "bathroom"
    if "kitchen" in low or "fridge" in ks:
        return "kitchen"
    if "bed" in ks or low in ("guest", "parents", "bedroom"):
        return "bedroom"
    return low


def _aabb(pids):
    pts = []
    for k in pids:
        c, R = items[k]["p"]["CFrame"]; e = np.abs(R) @ items[k]["p"]["size"] / 2
        pts += [c - e, c + e]
    pts = np.array(pts)
    return pts.min(0), pts.max(0)


def _parts_under(i):
    out, st = [], [i]
    while st:
        k = st.pop()
        if items[k]["cls"] in PART_CLASSES and "CFrame" in items[k]["p"] and "size" in items[k]["p"]:
            out.append(k)
        st.extend(items[k]["kids"])
    return out


def add_missing_assets():
    added = []
    props = None
    for i, r in enumerate(items):
        pl = path_list(i)
        if r["cls"] in GROUP_CLASSES and len(pl) == 4 and pl[2] == "House" and pl[3] == "Props":
            props = i
            break
    if props is None:
        return added
    for room in items[props]["kids"]:
        kids = [name(k) for k in items[room]["kids"]]
        kind = _room_kind(name(room), kids)
        if kind != "bedroom" or any("nightstand" in k.lower() for k in kids):
            continue
        beds = [k for k in items[room]["kids"] if "bed" in name(k).lower() and "bench" not in name(k).lower()]
        if not beds:
            continue
        bparts = _parts_under(beds[0])
        if not bparts:
            continue
        lo, hi = _aabb(bparts)
        ax = 0 if (hi[0] - lo[0]) > (hi[2] - lo[2]) else 2        # truc dai cua giuong
        side_ax = 2 - ax
        pil = [k for k in bparts if "pillow" in name(k).lower()]
        cen = (lo + hi) / 2
        head_sign = 1.0
        if pil:
            pc = np.mean([items[k]["p"]["CFrame"][0] for k in pil], axis=0)
            head_sign = 1.0 if pc[ax] > cen[ax] else -1.0
        others = [k for k in _parts_under(room) if k not in bparts]
        boxes = [_aabb([k]) for k in others]
        ns = np.array([1.9, 1.9, 1.7])           # nightstand (rong, cao, sau)
        placed = None
        for side in (1.0, -1.0):
            pos = cen.copy()
            pos[side_ax] = (hi[side_ax] + 0.25 + ns[0] / 2) if side > 0 else (lo[side_ax] - 0.25 - ns[0] / 2)
            pos[ax] = (hi[ax] if head_sign > 0 else lo[ax]) - head_sign * (ns[2] / 2 + 0.15)
            pos[1] = lo[1] + ns[1] / 2
            e = np.zeros(3); e[side_ax] = ns[0] / 2; e[ax] = ns[2] / 2; e[1] = ns[1] / 2
            blo, bhi = pos - e, pos + e
            clash = any(np.all(blo < b[1] - 0.05) and np.all(bhi > b[0] + 0.05) for b in boxes)
            if not clash:
                placed = pos
                break
        if placed is None:
            continue
        # khung: x = rong (theo side_ax), z = huong mat (quay vao giua phong theo truc dai)
        xw = np.zeros(3); xw[side_ax] = 1.0
        zw = np.zeros(3); zw[ax] = -head_sign
        yw = np.array([0, 1.0, 0])
        if np.dot(np.cross(xw, yw), zw) < 0:
            xw = -xw
        R = np.stack([xw, yw, zw], axis=1)
        mdl = _new_item("Model", room, {"Name": "Nightstand_Auto"})
        wood, dark, brass = (139, 94, 60), (112, 74, 46), (190, 170, 120)

        def part(nm, off, size, col, mat=512, shape=1, Rp=None):
            _new_item("Part", mdl, {"Name": nm, "CFrame": (placed + R @ np.array(off, float), R if Rp is None else Rp),
                                    "size": np.array(size, float), "Color": col, "Material": mat,
                                    "shape": shape, "Transparency": 0.0})
        part("Body", (0, -0.05, 0), (ns[0], ns[1] - 0.1, ns[2]), wood)
        part("Top", (0, ns[1] / 2 - 0.05, 0), (ns[0] + 0.12, 0.1, ns[2] + 0.12), dark)
        part("Drawer", (0, 0.35, ns[2] / 2 + 0.02), (ns[0] - 0.3, 0.6, 0.06), dark)
        part("Drawer", (0, -0.4, ns[2] / 2 + 0.02), (ns[0] - 0.3, 0.6, 0.06), dark)
        part("Knob", (0, 0.35, ns[2] / 2 + 0.09), (0.16, 0.16, 0.16), brass, 1088, 0)
        part("Knob", (0, -0.4, ns[2] / 2 + 0.09), (0.16, 0.16, 0.16), brass, 1088, 0)
        Rv = R @ np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float)        # cylinder truc X -> dung
        ytop = ns[1] / 2
        part("LampBase", (0.35, ytop + 0.08, -0.1), (0.12, 0.6, 0.6), (230, 225, 210), 272, 2, Rv)
        part("LampStem", (0.35, ytop + 0.5, -0.1), (0.75, 0.1, 0.1), brass, 1088, 2, Rv)
        part("LampShade", (0.35, ytop + 1.05, -0.1), (0.6, 0.85, 0.85), (245, 232, 200), 1312, 2, Rv)
        added.append((name(room), "Nightstand_Auto"))
    return added


if ADD_MISSING:
    print('Them do con thieu:', add_missing_assets())

if ADD_DOORS:
    print('Them cua:', add_missing_doors(), 'cua')
part_list = [r for r in items if r["cls"] in PART_CLASSES]


def child_of(r, cls):
    return [items[k] for k in r["kids"] if items[k]["cls"] in cls]


src_tris = 0
for r in part_list:
    P = r["p"]
    if "CFrame" not in P or "size" not in P:
        continue
    pid = r["id"]
    center, R = P["CFrame"]
    size = P["size"]
    color = P.get("Color", (163, 162, 165))
    transp = P.get("Transparency", 0.0)
    material = P.get("Material", 256)
    base = mat_color(color, material, transp)
    cls = r["cls"]
    out = []

    texs = [k for k in child_of(r, {"Texture", "Decal"}) if k["p"].get("Transparency", 0) < 0.99]
    sm_list = child_of(r, {"SpecialMesh"})
    bm_list = child_of(r, {"BlockMesh", "CylinderMesh"})
    sa = child_of(r, {"SurfaceAppearance"})

    mt_info = mattex_for_part(pid) if cls in ("Part", "WedgePart") else None

    def texinfo_for(fid, texs=texs, transp=transp, mt_info=mt_info, color=color):
        cand = [t for t in texs if t["p"].get("Face", 5) == fid]
        if not cand:
            if mt_info:
                return mat_mattex(mt_info[0], color, transp), "mtile", (mt_info[1], mt_info[1], 0, 0)
            return None
        t = max(cand, key=lambda t: t["p"].get("ZIndex", 1))
        tid = asset_id(t["uris"].get("TextureContent") or t["uris"].get("TextureID") or t["uris"].get("Texture"))
        if not tid:
            return None
        tint = t["p"].get("Color3", (255, 255, 255))
        tt = max(transp, t["p"].get("Transparency", 0))
        mk = mat_tex(tid, tint, tt)
        if t["cls"] == "Texture":
            return mk, "tile", (max(t["p"].get("StudsPerTileU", 2), 1e-3), max(t["p"].get("StudsPerTileV", 2), 1e-3),
                                t["p"].get("OffsetStudsU", 0), t["p"].get("OffsetStudsV", 0))
        return mk, "decal", None

    shape = P.get("shape", P.get("Shape", 1))
    if cls in ("UnionOperation", "IntersectOperation"):
        m = csg_mesh(P.get("MeshData2"))
        isz = P.get("InitialSize", size)
        if m is not None:
            pos, nrm, col, F = m
            src_tris += len(F)
            if len(F) > 300:
                _, wid, winv = np.unique(np.round(pos, 4), axis=0, return_index=True, return_inverse=True)
                winv = winv.reshape(-1)
                Fw = winv[F]
                okf = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
                fcol = col[F[okf][:, 0]]
                newp, keepf, vmap = qem_simplify(pos[wid], Fw[okf], max(150, int(len(F) * 0.3)))
                Fk = vmap[Fw[okf][keepf]]
                pos, F = newp, Fk
                col = np.zeros((len(pos), 3), int)
                col[F[:, 0]] = fcol[keepf]; col[F[:, 1]] = fcol[keepf]; col[F[:, 2]] = fcol[keepf]
                nrm = None
                stats["union_decimated"] += 1
            use_part = P.get("UsePartColor", False)
            scale = size / np.maximum(isz, 1e-6)
            matfn = None if use_part else (lambda k, col=col: mat_color(tuple(col[k]), material, transp))
            out = mesh_faces(pos, nrm, None, F, center, R, scale, np.zeros(3), pid, base, matfn=matfn)
            stats["union_mesh"] += 1
        else:
            out = box_faces(center, R, size, pid, lambda f: base, lambda f: None)
            ph_parts.append((pid, "union", None)); placeholders.append(("UNION_NO_MESH", "/".join(path_list(pid)), list(np.round(size, 3))))
            stats["union_box"] += 1
            src_tris += 12
    elif cls == "MeshPart":
        aid = asset_id(r["uris"].get("MeshContent") or r["uris"].get("MeshId"))
        m = load_mesh(aid) if aid else None
        tid = None
        if sa:
            tid = asset_id(sa[0]["uris"].get("ColorMapContent") or sa[0]["uris"].get("ColorMap"))
        tid = tid or asset_id(r["uris"].get("TextureContent") or r["uris"].get("TextureID"))
        mk = mat_tex(tid, color if sa and False else (255, 255, 255), transp) if tid else base
        if m is not None:
            pos, nrm, uv, F = m
            src_tris += len(F)
            mn, mx = pos.min(0), pos.max(0)
            ext = np.maximum(mx - mn, 1e-6)
            scale = size / ext
            out = mesh_faces(pos - (mn + mx) / 2, nrm, uv if tid else None, F, center, R, scale,
                             np.zeros(3), pid, mk)
            stats["meshpart_real"] += 1
        else:
            out = box_faces(center, R, size, pid, lambda f, a=aid: mat_missing(a), lambda f: None)
            ph_parts.append((pid, "meshpart", tid)); placeholders.append(("MESHPART_" + str(aid), "/".join(path_list(pid)), list(np.round(size, 3))))
            stats["meshpart_placeholder"] += 1
    elif sm_list:
        sm = sm_list[0]["p"]
        mt = sm.get("MeshType", 6)
        sc = sm.get("Scale", np.ones(3)); off = sm.get("Offset", np.zeros(3))
        c2 = center + R @ off
        if mt == 5:   # FileMesh
            aid = asset_id(sm_list[0]["uris"].get("MeshId"))
            m = load_mesh(aid) if aid else None
            tid = asset_id(sm_list[0]["uris"].get("TextureId"))
            mk = mat_tex(tid, (255, 255, 255), transp) if tid else base
            if m is not None:
                pos, nrm, uv, F = m
                src_tris += len(F)
                out = mesh_faces(pos, nrm, uv if tid else None, F, c2, R, sc, np.zeros(3), pid, mk)
                stats["filemesh_real"] += 1
            else:
                out = box_faces(center, R, size, pid, lambda f, a=aid: mat_missing(a), lambda f: None)
                ph_parts.append((pid, "filemesh", tid)); placeholders.append(("FILEMESH_" + str(aid), "/".join(path_list(pid)), list(np.round(size, 3))))
                stats["filemesh_placeholder"] += 1
        else:
            s2 = size * sc
            if mt == 3:
                out = sphere_faces(c2, R, s2, pid, base)
            elif mt in (0, 4):   # Head / Cylinder -> cylinder on Y / X
                out = cylinder_faces(c2, R, s2, pid, base, axis=1 if mt == 0 else 0)
            elif mt == 2:
                out = wedge_faces(c2, R, s2, pid, base)
            elif mt == 11:
                out = cornerwedge_faces(c2, R, s2, pid, base)
            else:
                out = box_faces(c2, R, s2, pid, lambda f: base, texinfo_for)
            stats[f"specialmesh_{mt}"] += 1
            src_tris += 12
    elif bm_list:
        bm = bm_list[0]["p"]
        sc = bm.get("Scale", np.ones(3)); off = bm.get("Offset", np.zeros(3))
        c2 = center + R @ off
        if bm_list[0]["cls"] == "CylinderMesh":
            out = cylinder_faces(c2, R, size * sc, pid, base, axis=1)
        else:
            out = box_faces(c2, R, size * sc, pid, lambda f: base, texinfo_for)
        src_tris += 12
    elif cls == "WedgePart":
        out = wedge_faces(center, R, size, pid, base); src_tris += 8
    elif cls == "CornerWedgePart":
        out = cornerwedge_faces(center, R, size, pid, base); src_tris += 6
    elif cls == "Part" and shape == 0:
        d = float(min(size))    # Roblox Ball: uniform sphere, diameter = smallest axis
        out = sphere_faces(center, R, np.array([d, d, d]), pid, base); src_tris += 960
    elif cls == "Part" and shape == 2:
        d = float(min(size[1], size[2]))   # Roblox cylinder: round, axis X
        out = cylinder_faces(center, R, np.array([size[0], d, d]), pid, base, axis=0); src_tris += 96
    elif cls == "Part" and shape == 3:
        out = wedge_faces(center, R, size, pid, base); src_tris += 8
    elif cls == "Part" and shape == 4:
        out = cornerwedge_faces(center, R, size, pid, base); src_tris += 6
    else:
        out = box_faces(center, R, size, pid, lambda f: base, texinfo_for); src_tris += 12
    for f in out:
        f["transp"] = transp
    faces_by_part[pid] = out
print("Dung hinh xong:", dict(stats))

# =============================================================== mesh that tu OBJ (RobloxVCExport)
def srgb_hex_from_name(nm):
    m = re.search(r"_([0-9A-Fa-f]{6})(?:_|$)", nm)
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else None


def load_obj(path):
    V, VT, F, FT, FO, FM = [], [], [], [], [], []
    onames, mnames = [], []
    oidx = {}; midx = {}
    co = cm = 0
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            c = line[:2]
            if c == "v ":
                V.append(line[2:].split()[:3])
            elif c == "vt":
                VT.append(line[3:].split()[:2])
            elif c == "f ":
                parts = line[2:].split()
                vi = []; ti = []
                for p in parts:
                    a = p.split("/")
                    vi.append(int(a[0])); ti.append(int(a[1]) if len(a) > 1 and a[1] else 0)
                for k in range(1, len(vi) - 1):
                    F.append((vi[0], vi[k], vi[k + 1])); FT.append((ti[0], ti[k], ti[k + 1]))
                    FO.append(co); FM.append(cm)
            elif c == "o ":
                nm = line[2:].strip()
                if nm not in oidx:
                    oidx[nm] = len(onames); onames.append(nm)
                co = oidx[nm]
            elif line.startswith("usemtl"):
                nm = line.split(None, 1)[1].strip()
                if nm not in midx:
                    midx[nm] = len(mnames); mnames.append(nm)
                cm = midx[nm]
    V = np.array(V, dtype=float); VT = np.array(VT, dtype=float) if VT else np.zeros((1, 2))
    F = np.array(F, dtype=np.int64) - 1; FT = np.array(FT, dtype=np.int64) - 1
    return V, VT, F, FT, np.array(FO), np.array(FM), onames, mnames


def load_mtl(path):
    out, cur = {}, None
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8", errors="ignore"):
        t = line.split()
        if not t:
            continue
        if t[0] == "newmtl":
            cur = t[1]; out[cur] = {}
        elif cur and t[0] == "Kd":
            out[cur]["Kd"] = [float(x) for x in t[1:4]]
        elif cur and t[0] == "map_Kd":
            out[cur]["map"] = line.split(None, 1)[1].strip()
        elif cur and t[0] == "d":
            out[cur]["d"] = float(t[1])
    return out


def sani(s):
    return re.sub(r"[^A-Za-z0-9_]", "_", s or "")


obj_stats = collections.Counter()
obj_log = []
AUDIT = _opts.get("audit", "0") == "1"
audit_rows = []
LOWPOLY_MIN = int(_opts.get("lowpoly_min", 400))      # mesh tren muc nay se duoc ha luoi
LOWPOLY_RATIO = float(_opts.get("lowpoly_ratio", 0.15))
LOWPOLY_FLOOR = int(_opts.get("lowpoly_floor", 250))
if OBJ_SRC and ph_parts:
    print("Doc OBJ:", OBJ_SRC)
    OV, OVT, OF, OFT, OFO, OFM, onames, mnames = load_obj(OBJ_SRC)
    mtl = load_mtl(os.path.splitext(OBJ_SRC)[0] + ".mtl")
    print(f"  {len(OV)} dinh, {len(OF)} tam giac, {len(onames)} object, {len(mnames)} material")
    obase = [re.sub(r"_\d+$", "", n) for n in onames]
    tri = OV[OF]                                   # (n,3,3)
    cen = tri.mean(axis=1)
    CELL = 16.0
    keys = np.floor(cen / CELL).astype(np.int64)
    grid = collections.defaultdict(list)
    order = np.lexsort((keys[:, 2], keys[:, 1], keys[:, 0]))
    ks = keys[order]
    brk = np.flatnonzero(np.any(np.diff(ks, axis=0) != 0, axis=1)) + 1
    for seg in np.split(order, brk):
        k = tuple(keys[seg[0]]); grid[k] = seg
    claimed = np.zeros(len(OF), dtype=bool)

    obj_mat_key = {}

    def obj_mat(mi):
        if mi in obj_mat_key:
            return obj_mat_key[mi]
        nm = mnames[mi]; info = mtl.get(nm, {})
        tid = None
        mm = re.match(r"(?:TX|SA|DC)_(\d+)", nm)
        if mm:
            tid = mm.group(1)
        tr = 1 - info.get("d", 1.0)
        if tid:
            key = mat_tex(tid, (255, 255, 255), tr if tr > 0.01 else 0)
        else:
            col = srgb_hex_from_name(nm)
            if col is None:
                kd = info.get("Kd", [0.6, 0.6, 0.6])
                col = tuple(int(round(255 * (max(0, c) ** (1 / 2.2)))) for c in kd)
            key = mat_color(col, 256, tr if tr > 0.01 else 0)
        obj_mat_key[mi] = key
        return key

    ph_set = {p for p, _, _ in ph_parts}
    reg_box = []
    for r_ in part_list:
        if r_["id"] in ph_set or "CFrame" not in r_["p"] or "size" not in r_["p"]:
            continue
        if r_["cls"] in ("Part", "TrussPart", "SpawnLocation", "Seat") and r_["p"].get("shape", 1) == 1 and \
                not any(items[k]["cls"] in ("SpecialMesh", "CylinderMesh") for k in r_["kids"]):
            qc, qR = r_["p"]["CFrame"]; qs = r_["p"]["size"]
            reg_box.append((qc, qR, qs, float(np.linalg.norm(qs)) / 2))
    grp_parts = collections.Counter()
    for r_ in part_list:
        i = r_["parent"]
        while i is not None:
            grp_parts[i] += 1; i = items[i]["parent"]
    ph_sorted = sorted(ph_parts, key=lambda t: float(np.prod(items[t[0]]["p"]["size"])))
    replaced = set()
    for pid, kind, tid in ph_sorted:
        P = items[pid]["p"]; c, R = P["CFrame"]; size = P["size"]

        def gather(hs):
            rad = float(np.linalg.norm(hs))
            lo = np.floor((c - rad) / CELL).astype(int); hi = np.floor((c + rad) / CELL).astype(int)
            cc = []
            for gx in range(lo[0], hi[0] + 1):
                for gy in range(lo[1], hi[1] + 1):
                    for gz in range(lo[2], hi[2] + 1):
                        s = grid.get((gx, gy, gz))
                        if s is not None:
                            cc.append(s)
            if not cc:
                return np.zeros(0, dtype=np.int64)
            cc = np.concatenate(cc)
            loc = (tri[cc] - c) @ R
            return cc[np.all(np.abs(loc) <= hs + 1e-6, axis=(1, 2))]

        hs = size / 2 + np.maximum(size * 0.03, 0.06)
        allc = gather(hs)
        cand = allc[~claimed[allc]] if len(allc) else allc
        if len(cand) == 0 and kind == "filemesh":
            big = gather(size / 2 * 2.5 + 1.0)
            cand = big[~claimed[big]] if len(big) else big
            allc = big if len(allc) == 0 else allc
        if len(cand) == 0:
            if len(allc):          # region already filled by real mesh -> drop placeholder box
                faces_by_part[pid] = []; replaced.add(pid); obj_stats["dropped_covered"] += 1
            else:
                tr = P.get("Transparency", 0.0)
                if tr > 0.9:
                    faces_by_part[pid] = []; replaced.add(pid); obj_stats["dropped_invisible"] += 1
                else:
                    col = mat_color(P.get("Color", (163, 162, 165)), P.get("Material", 256), tr)
                    for f in faces_by_part.get(pid, []):
                        f["mat"] = col
                    obj_stats["kept_box_partcolor"] += 1
            continue
        # name filter: OBJ object must be named after the part or one of its ancestors
        anc_small, anc_big = {sani(name(pid))}, set()
        i = items[pid]["parent"]
        while i is not None:
            (anc_small if grp_parts.get(i, 0) <= 80 else anc_big).add(sani(name(i)))
            i = items[i]["parent"]
        okn = np.array([obase[o] in anc_small for o in OFO[cand]])
        if not okn.any():
            # loose part directly in a big folder: only tight box, no enlarged search
            okn = np.array([obase[o] in anc_big for o in OFO[cand]])
            if okn.any():
                tight = gather(size / 2 + 0.02)
                okn &= np.isin(cand, tight)
                obj_stats["matched_folder_name"] += 1
        if okn.any():
            cand = cand[okn]
        else:
            obj_stats["name_miss"] += 1; continue
        # material filter for textured mesh parts
        if tid:
            okm = np.array([tid in mnames[m] for m in OFM[cand]])
            if okm.any():
                cand = cand[okm]
        # drop triangles that are faces of regular box parts we already build
        near = [q for q in reg_box if np.linalg.norm(q[0] - c) <= np.linalg.norm(size) / 2 + q[3]]
        if near and len(cand):
            T = tri[cand]
            drop = np.zeros(len(cand), dtype=bool)
            for (qc, qR, qs, qrad) in near:
                L = (T - qc) @ qR
                h = qs / 2
                inside = np.all(np.abs(L) <= h + 0.01, axis=(1, 2))
                if not inside.any():
                    continue
                onface = np.zeros(len(cand), dtype=bool)
                for ax in range(3):
                    for sg in (1, -1):
                        onface |= np.all(np.abs(L[:, :, ax] - sg * h[ax]) <= 0.01, axis=1)
                drop |= inside & onface
            if drop.any():
                obj_stats["dup_box_tris_dropped"] += int(drop.sum())
                claimed[cand[drop]] = True
                cand = cand[~drop]
            if len(cand) == 0:
                faces_by_part[pid] = []; replaced.add(pid); continue
        claimed[cand] = True
        if AUDIT:
            uv = np.unique(np.round(OV[OF[cand]].reshape(-1, 3), 3), axis=0)
            audit_rows.append({"pid": pid, "path": "/".join(path_list(pid)), "kind": kind, "cls": items[pid]["cls"],
                               "name": name(pid), "ntri": int(len(cand)), "nverts": int(len(uv)),
                               "size": [round(float(x), 2) for x in size],
                               "mats": sorted({mnames[m] for m in OFM[cand][:500]})[:3],
                               "mesh": asset_id(items[pid]["uris"].get("MeshContent") or items[pid]["uris"].get("MeshId") or "")})
        obj_log.append(("/".join(path_list(pid)), kind, int(len(cand)), list(np.round(size, 2)),
                        sorted({onames[o] for o in OFO[cand][:2000]})[:4], sorted({mnames[m] for m in OFM[cand][:2000]})[:4]))
        Fsel = OF[cand]; Tsel = OFT[cand]; Msel = OFM[cand]
        # low-poly for heavy meshes (UV per corner kept)
        ntri = len(Fsel)
        if ntri > LOWPOLY_MIN:
            used = np.unique(Fsel)
            remap = -np.ones(len(OV), dtype=np.int64); remap[used] = np.arange(len(used))
            pos = OV[used]; Fl = remap[Fsel]
            target = int(max(LOWPOLY_FLOOR, ntri * LOWPOLY_RATIO))
            # han dinh trung vi tri (OBJ tach dinh theo UV) roi gop canh QEM -> low-poly sach, khong vo hinh
            qkey = np.round(pos, 4)
            _, wid, winv = np.unique(qkey, axis=0, return_index=True, return_inverse=True)
            winv = winv.reshape(-1)
            Fw = winv[Fl]
            okf = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
            Fw = Fw[okf]; Tsel = Tsel[okf]; Msel = Msel[okf]
            newp, keepf, vmap = qem_simplify(pos[wid], Fw, target)
            idx = keepf
            W = newp[vmap[Fw[idx]]]; Tsel = Tsel[idx]; Msel = Msel[idx]
            obj_stats["decimated"] += 1; obj_stats["tris_before_dec"] += ntri; obj_stats["tris_after_dec"] += len(idx)
        else:
            W = OV[Fsel]
        out = []
        AS = autosmooth(np.asarray(W)) if len(W) else None
        for k in range(len(W)):
            pts = [W[k][0], W[k][1], W[k][2]]
            if np.linalg.norm(np.cross(pts[1] - pts[0], pts[2] - pts[0])) < 1e-10:
                continue
            t = Tsel[k]
            uv = [tuple(OVT[t[j]]) if t[j] >= 0 else (0.0, 0.0) for j in range(3)]
            out.append(tri_face(pts, None, obj_mat(int(Msel[k])), pid, uvs=uv,
                                smooth=[AS[k, 0], AS[k, 1], AS[k, 2]]))
        if out:
            for f in out:
                f["transp"] = items[pid]["p"].get("Transparency", 0.0)
            faces_by_part[pid] = out
            replaced.add(pid); obj_stats[kind + "_from_obj"] += 1
    placeholders = [p for p in placeholders if not any(p[1] == "/".join(path_list(r)) for r in [])]
    keep_ph = []
    rep_paths = collections.Counter("/".join(path_list(r)) for r in replaced)
    for p in placeholders:
        if rep_paths[p[1]] > 0:
            rep_paths[p[1]] -= 1
        else:
            keep_ph.append(p)
    placeholders = keep_ph
    print("OBJ ghep:", dict(obj_stats), "| con hop tam:", len(placeholders))
    if AUDIT:
        json.dump({"rows": audit_rows, "placeholders": placeholders}, open(os.path.join(OUT, "audit_capture.json"), "w"), indent=0)
        print("AUDIT xong"); raise SystemExit(0)



# =============================================================== dung lai asset dang la hop (low-poly cartoon)
REBUILD = _opts.get("rebuild", "0") == "1"


def _ico(sub=1):
    t = (1 + 5 ** 0.5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    V = [np.array(v, float) / np.linalg.norm(v) for v in V]
    for _ in range(sub):
        cache = {}; F2 = []
        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                m = V[a] + V[b]; V.append(m / np.linalg.norm(m)); cache[k] = len(V) - 1
            return cache[k]
        for a, b, c in F:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            F2 += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = F2
    return np.array(V), np.array(F)


def _emit(Wtris, mat, pid, smooth_angle=60):
    """Wtris list of (3,3) world triangles -> faces with auto-smooth normals."""
    if not Wtris:
        return []
    W = np.array(Wtris, float)
    N = autosmooth(W, smooth_angle)
    out = []
    for k in range(len(W)):
        if np.linalg.norm(np.cross(W[k, 1] - W[k, 0], W[k, 2] - W[k, 0])) < 1e-12:
            continue
        out.append(tri_face([W[k, 0], W[k, 1], W[k, 2]], None, mat, pid, smooth=[N[k, 0], N[k, 1], N[k, 2]]))
    return out


def _xf(c, R, P):
    return np.asarray(P, float) @ R.T + c


def m_blob(c, R, half, seed, sub=1, noise=0.12, flat_bottom=0.0):
    V, F = _ico(sub)
    rng = np.random.default_rng(seed)
    k = 1 + noise * (rng.random(len(V)) * 2 - 1)
    P = V * k[:, None] * half
    if flat_bottom:
        P[:, 1] = np.maximum(P[:, 1], -half[1] * (1 - flat_bottom))
    W = _xf(c, R, P)
    return [W[list(f)] for f in F]


def m_frustum(c, R, r0, r1, h, seg=12, y0=0.0, caps=(True, True), rz0=None, rz1=None):
    """Truc Y. r0 o day (y0), r1 o dinh (y0+h). rz cho elip."""
    rz0 = r0 if rz0 is None else rz0; rz1 = r1 if rz1 is None else rz1
    tris = []
    ring0 = [np.array([r0 * math.cos(2 * math.pi * i / seg), y0, rz0 * math.sin(2 * math.pi * i / seg)]) for i in range(seg)]
    ring1 = [np.array([r1 * math.cos(2 * math.pi * i / seg), y0 + h, rz1 * math.sin(2 * math.pi * i / seg)]) for i in range(seg)]
    for i in range(seg):
        a, b = ring0[i], ring0[(i + 1) % seg]; d, e = ring1[i], ring1[(i + 1) % seg]
        tris += [[a, d, b], [b, d, e]]
    if caps[0]:
        cc = np.array([0, y0, 0.0])
        tris += [[cc, ring0[i], ring0[(i + 1) % seg]] for i in range(seg)]
    if caps[1]:
        cc = np.array([0, y0 + h, 0.0])
        tris += [[cc, ring1[(i + 1) % seg], ring1[i]] for i in range(seg)]
    return [_xf(c, R, t) for t in tris]


def m_box(c, R, center, size):
    hx, hy, hz = np.asarray(size, float) / 2
    o = np.asarray(center, float)
    V = [o + np.array([sx * hx, sy * hy, sz * hz]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    Q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = []
    for a, b, cc, d in Q:
        tris += [[V[a], V[b], V[cc]], [V[a], V[cc], V[d]]]
    return [_xf(c, R, t) for t in tris]


def m_torus(c, R, Rr, rr, seg=16, sides=6, sz=1.0):
    tris = []
    def P(i, j):
        u = 2 * math.pi * i / seg; v = 2 * math.pi * j / sides
        return np.array([(Rr + rr * math.cos(v)) * math.cos(u), rr * math.sin(v), (Rr + rr * math.cos(v)) * math.sin(u) * sz])
    for i in range(seg):
        for j in range(sides):
            a, b, d, e = P(i, j), P(i + 1, j), P(i, j + 1), P(i + 1, j + 1)
            tris += [[a, d, b], [b, d, e]]
    return [_xf(c, R, t) for t in tris]


def m_extrude(c, R, poly2d, thick):
    """poly2d trong mat XY (loi hoac gan loi, ve quat tu tam), day theo Z."""
    P = [np.array([x, y]) for x, y in poly2d]
    cen = sum(P) / len(P)
    tris = []
    for z, flip in ((thick / 2, False), (-thick / 2, True)):
        for i in range(len(P)):
            a = np.array([cen[0], cen[1], z]); b = np.array([*P[i], z]); d = np.array([*P[(i + 1) % len(P)], z])
            tris.append([a, d, b] if flip else [a, b, d])
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        A0, A1 = np.array([*a, -thick / 2]), np.array([*a, thick / 2])
        B0, B1 = np.array([*b, -thick / 2]), np.array([*b, thick / 2])
        tris += [[A0, B0, B1], [A0, B1, A1]]
    return [_xf(c, R, t) for t in tris]


def _is_boxlike(fl):
    if not fl or len(fl) > 12:
        return False
    pts = np.round(np.array([p for f in fl for p in f["pts"]]), 3)
    return len(np.unique(pts, axis=0)) <= 8


GREEN = (86, 150, 64)


def rebuild_part(pid):
    """Tra ve faces moi neu part la hop can dung lai, nguoc lai None."""
    P = items[pid]["p"]
    if "CFrame" not in P or "size" not in P:
        return None
    c, R = P["CFrame"]; size = P["size"]; half = size / 2
    nm = name(pid); pl = path_list(pid); parent = pl[-2] if len(pl) > 1 else ""
    col = P.get("Color", (163, 162, 165))
    gray = abs(col[0] - col[1]) < 12 and abs(col[1] - col[2]) < 12
    seed = int(abs(hash(tuple(np.round(size, 2)))) % 100000)
    tr = P.get("Transparency", 0.0)
    if nm in ("LeavesTop", "Leaves", "Leaf", "Bush") or (nm == "Trunk" and "Bush" in "/".join(pl)):
        mat = mat_color(GREEN if gray or col == (248, 248, 248) else col, 1312, 0)
        if nm == "Bush" or max(size) > 2.2 * min(size) and nm != "LeavesTop":
            ax = int(np.argmax(size)); n = max(2, min(5, int(size[ax] / max(min(size), 0.8))))
            tris = []
            for k in range(n):
                off = np.zeros(3); off[ax] = (-0.5 + (k + 0.5) / n) * size[ax]
                hb = np.array(half, float); hb[ax] = size[ax] / n * 0.75
                hb = np.maximum(hb, 0.35)
                tris += m_blob(c + R @ off, R, hb, seed + k, sub=1, noise=0.15, flat_bottom=0.3)
            return _emit(tris, mat, pid, 70)
        tris = m_blob(c, R, half * 0.85, seed, sub=2 if nm == "LeavesTop" else 1, noise=0.12, flat_bottom=0.25)
        if nm == "LeavesTop":
            for k, (dx, dy, dz) in enumerate(((0.45, -0.15, 0.2), (-0.4, -0.2, -0.3), (0.1, 0.3, -0.45))):
                off = np.array([dx, dy, dz]) * half
                tris += m_blob(c + R @ off, R, half * 0.55, seed + 11 + k, sub=1, noise=0.12)
        return _emit(tris, mat, pid, 70)
    if nm == "Plant" and parent == "Plant":
        leaf = mat_color(GREEN, 1312, 0); tris = []
        base = c - R @ np.array([0, half[1], 0])
        for k in range(7):
            ang = 2 * math.pi * k / 7; tilt = 0.55 + 0.25 * (k % 2)
            d = np.array([math.cos(ang) * tilt, 1.0, math.sin(ang) * tilt]); d /= np.linalg.norm(d)
            L = size[1] * (0.85 + 0.15 * (k % 3) / 2)
            side = np.cross(d, [0, 1, 0]); side = side / (np.linalg.norm(side) + 1e-9) * size[0] * 0.13
            tip = base + R @ (d * L); mid = base + R @ (d * L * 0.45)
            nrm = np.cross(side, d) * 0.04
            tris += [[base, mid + R @ side, tip], [base, tip, mid - R @ side],
                     [base + R @ nrm, tip, mid + R @ side], [base + R @ nrm, mid - R @ side, tip]]
        return _emit(tris, leaf, pid, 50)
    if nm == "Fedora":
        m = mat_color(col, 256, 0)
        tris = m_frustum(c, R, half[0], half[0], size[1] * 0.08, 16, y0=-half[1] * 0.4)
        tris += m_frustum(c, R, half[0] * 0.55, half[0] * 0.48, size[1] * 0.5, 12, y0=-half[1] * 0.32)
        return _emit(tris, m, pid, 40)
    if nm == "Table Leg":
        return _emit(m_frustum(c, R, min(half[0], half[2]) * 0.8, min(half[0], half[2]) * 0.65, size[1], 10, y0=-half[1]),
                     mat_color(col, 512, 0), pid, 50)
    if parent == "Shirt" and nm == "Union":
        ax = int(np.argmin(size)); w, h = sorted([size[k] for k in range(3) if k != ax], reverse=True)[:2]
        poly = [(-0.5, 0.5), (-0.2, 0.5), (0.0, 0.42), (0.2, 0.5), (0.5, 0.5), (0.5, 0.2), (0.28, 0.25),
                (0.28, -0.5), (-0.28, -0.5), (-0.28, 0.25), (-0.5, 0.2)]
        poly = [(x * w, y * h) for x, y in poly]
        Rl = R.copy()
        if ax == 0:
            Rl = R @ np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float)
        elif ax == 1:
            Rl = R @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
        tris = []
        body = [(-0.28 * w, -0.5 * h), (0.28 * w, -0.5 * h), (0.28 * w, 0.5 * h), (-0.28 * w, 0.5 * h)]
        tris += m_extrude(c, Rl, body, size[ax])
        tris += m_extrude(c, Rl, [(-0.5 * w, 0.2 * h), (-0.28 * w, 0.25 * h), (-0.28 * w, 0.5 * h), (-0.5 * w, 0.5 * h)], size[ax])
        tris += m_extrude(c, Rl, [(0.28 * w, 0.25 * h), (0.5 * w, 0.2 * h), (0.5 * w, 0.5 * h), (0.28 * w, 0.5 * h)], size[ax])
        return _emit(tris, mat_color(col, 1312, 0), pid, 20)
    if nm == "Roof" and "Playground" in "/".join(pl):
        apex = np.array([0, half[1], 0.0]); b = [np.array([sx * half[0], -half[1], sz * half[2]]) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        tris = [[b[i], apex, b[(i + 1) % 4]] for i in range(4)] + [[b[0], b[1], b[2]], [b[0], b[2], b[3]]]
        return _emit([_xf(c, R, t) for t in tris], mat_color(col, 256, 0), pid, 10)
    if nm == "Rim":
        return _emit(m_torus(c, R, half[0] * 0.92, max(half[1], 0.05), 18, 6), mat_color(col, 1088, 0), pid, 60)
    if nm == "Bubble":
        ax = int(np.argmin(size)); V, F = _ico(2)
        Pv = V.copy(); Pv[:, ax] = np.abs(Pv[:, ax]) - 0.5
        W = _xf(c, R, Pv * size)
        return _emit([W[list(f)] for f in F], mat_color(col, 1568, tr), pid, 70)
    if nm == "Union" and parent == "Top Light":
        return _emit(m_frustum(c, R, half[0], half[0] * 0.62, size[1], 14, y0=-half[1], caps=(False, False)),
                     mat_color(col, 1312, tr), pid, 60)
    if nm == "Part" and parent == "Office Chair" and size[1] < 0.3:
        m = mat_color(col, 256, 0); tris = []
        for k in range(5):
            a = 2 * math.pi * k / 5
            d = np.array([math.cos(a), 0, math.sin(a)])
            tris += m_box(c, R @ np.array([[d[0], 0, -d[2]], [0, 1, 0], [d[2], 0, d[0]]]).T.T,
                          np.array([half[0] * 0.5, 0, 0]), (half[0] * 0.95, size[1] * 0.8, size[1] * 0.9))
            tris += m_frustum(c + R @ (d * half[0] * 0.92 - np.array([0, half[1], 0])), R, 0.07, 0.07, 0.12, 8)
        return _emit(tris, m, pid, 30)
    return None


def rebuild_toilets():
    n = 0
    for i, r in enumerate(items):
        if r["cls"] != "Model" or r["p"].get("Name") != "Toilet":
            continue
        pids = []
        st = [i]
        while st:
            k = st.pop()
            if items[k]["cls"] in PART_CLASSES and k in faces_by_part:
                pids.append(k)
            st.extend(items[k]["kids"])
        if not pids:
            continue
        pts = np.array([p for k in pids for f in faces_by_part[k] for p in f["pts"]])
        lo, hi = pts.min(0), pts.max(0); cen = (lo + hi) / 2
        tank = [k for k in pids if name(k) == "Tank"]
        back = (items[tank[0]]["p"]["CFrame"][0] - cen) if tank else np.array([1.0, 0, 0])
        back[1] = 0
        back = np.array([1.0, 0, 0]) if abs(back[0]) >= abs(back[2]) else np.array([0, 0, 1.0])
        if tank and np.dot(items[tank[0]]["p"]["CFrame"][0] - cen, back) < 0:
            back = -back
        fwd = -back; up = np.array([0, 1.0, 0]); right = np.cross(up, fwd)
        Rl = np.stack([right, up, fwd], axis=1)
        H = hi[1] - lo[1]; D = float(np.dot(hi - lo, np.abs(fwd))); Wd = float(np.dot(hi - lo, np.abs(right)))
        base = np.array([cen[0], lo[1], cen[2]])
        white = mat_color((242, 242, 240), 272, 0); chrome = mat_color((202, 203, 209), 1088, 0)
        T = []
        zc = 0.12 * D
        T += m_frustum(base + fwd * zc, Rl, 0.24 * Wd, 0.32 * Wd, 0.36 * H, 14, rz0=0.26 * D, rz1=0.36 * D)
        bowl_c = base + fwd * zc + up * 0.36 * H
        T += m_frustum(bowl_c, Rl, 0.32 * Wd, 0.44 * Wd, 0.1 * H, 16, rz0=0.36 * D, rz1=0.44 * D, caps=(False, False))
        T += m_torus(bowl_c + up * 0.11 * H, Rl, 0.37 * Wd, 0.06 * Wd, 18, 6, sz=(0.4 * D) / (0.37 * Wd))
        T += m_frustum(bowl_c + up * 0.15 * H, Rl, 0.42 * Wd, 0.42 * Wd, 0.03 * H, 18, rz0=0.43 * D, rz1=0.43 * D)
        tank_c = base - fwd * (0.5 * D - 0.12 * D) + up * 0.68 * H
        T += m_box(tank_c, Rl, (0, 0, 0), (0.92 * Wd, 0.42 * H, 0.22 * D))
        T += m_box(tank_c, Rl, (0, 0.22 * H, 0.0), (0.98 * Wd, 0.05 * H, 0.26 * D))
        faces = _emit(T, white, tank[0] if tank else pids[0], 40)
        faces += _emit(m_box(tank_c, Rl, (-0.32 * Wd, 0.12 * H, 0.12 * D), (0.14 * Wd, 0.04 * H, 0.05 * D)),
                       chrome, tank[0] if tank else pids[0], 20)
        for k in pids:
            faces_by_part[k] = []
        faces_by_part[tank[0] if tank else pids[0]] = faces
        n += 1
    return n


LEAF_TEX = {"743204224", "127194837972485", "845981617", "11827775694"}
LEAF_NAMES = ("leaves", "leaf", "leavestop", "foliage", "canopy")


def _is_foliage(pid, fl):
    if not any("tree" in x.lower() for x in path_list(pid)[3:]):
        return False                      # chi tan cay (khong dong vao bui hoa)
    nm = name(pid).lower()
    if nm in LEAF_NAMES:
        return True
    for f in fl[:50]:
        m = re.match(r"TEX_(\d+)_", f["mat"])
        if m and m.group(1) in LEAF_TEX:
            return True
    return False


def rebuild_foliage(pid, fl):
    """Tan cay cartoon: cum khoi bo tron om dung khung tan cu (theo he truc part)."""
    c, R = items[pid]["p"]["CFrame"]
    pts = np.array([p for f in fl for p in f["pts"]])
    loc = (pts - c) @ R
    lo, hi = loc.min(0), loc.max(0)
    ctr = c + R @ ((lo + hi) / 2); half = np.maximum((hi - lo) / 2, 0.4)
    seed = int(abs(hash(tuple(np.round(half, 1)))) % 100000)
    rng = np.random.default_rng(seed)
    g = [(78, 150, 62), (96, 160, 70), (64, 132, 56)][seed % 3]
    mat = mat_color(g, 1312, 0)
    tris = m_blob(ctr, R, half * 0.8, seed, sub=1, noise=0.1, flat_bottom=0.35)
    for k in range(4):
        d = rng.normal(0, 1, 3); d[1] = abs(d[1]) * 0.6 - 0.1; d /= np.linalg.norm(d) + 1e-9
        tris += m_blob(ctr + R @ (d * half * 0.55), R, half * (0.42 + 0.12 * rng.random()), seed + 7 + k, sub=1, noise=0.12)
    return _emit(tris, mat, pid, 70)


if REBUILD:
    nreb = collections.Counter()
    mesh_src = {p for p, _, _ in ph_parts}          # chi MeshPart / FileMesh / Union (khong dung lai Part hop thuong)
    for pid, fl in list(faces_by_part.items()):
        if pid not in mesh_src:
            continue
        if _is_boxlike(fl) or any(f["mat"].startswith("MISSING_MESH") for f in fl):
            got = rebuild_part(pid)
            if got:
                for f in got:
                    f["transp"] = items[pid]["p"].get("Transparency", 0.0)
                faces_by_part[pid] = got
                nreb[name(pid)] += 1
    nfol = 0
    for pid, fl in list(faces_by_part.items()):
        if pid in mesh_src and fl and _is_foliage(pid, fl) and not _is_boxlike(fl):
            got = rebuild_foliage(pid, fl)
            if got:
                for f in got:
                    f["transp"] = 0.0
                faces_by_part[pid] = got; nfol += 1
    nreb["tan_cay"] = nfol
    nt = rebuild_toilets()
    print("Dung lai asset hop:", dict(nreb), "| bon cau:", nt)


# =============================================================== locks (NeighbourHouse instancing)
def ancestors(i):
    while i is not None:
        yield i; i = items[i]["parent"]


house_models = [r["id"] for r in items if r["cls"] == "Model" and r["p"].get("Name") == "NeighbourHouse"]
part_house = {}
for hid in house_models:
    st = [hid]
    while st:
        k = st.pop()
        if items[k]["cls"] in PART_CLASSES:
            part_house[k] = hid
        st.extend(items[k]["kids"])


def house_signature(hid):
    pv = items[hid]["p"].get("Pivot")
    if pv is None:
        return None
    c0, R0 = pv
    sig = []
    for pid, h in part_house.items():
        if h != hid or pid not in faces_by_part:
            continue
        c, R = items[pid]["p"]["CFrame"]
        lc = R0.T @ (c - c0)
        sig.append(((items[pid]["cls"], tuple(np.round(lc, 2)), tuple(np.round(items[pid]["p"]["size"], 2)),
                     tuple(np.round(R0.T @ R, 2).ravel())), pid))
    sig.sort(key=lambda t: t[0])
    return sig


# houses with identical shape (colours may differ) share one geometry; materials remapped per house
house_classes = []        # (template_hid, [member hids])
house_slotmap = {}        # member hid -> {template_mat: member_mat}
by_sig = collections.defaultdict(list)
house_sigs = {}
for h in house_models:
    s = house_signature(h)
    if s:
        house_sigs[h] = s
        by_sig[tuple(k for k, _ in s)].append(h)
for key, hs in by_sig.items():
    if len(hs) < 2:
        continue
    tmpl = hs[0]
    members = [tmpl]
    house_slotmap[tmpl] = {}
    for h in hs[1:]:
        smap, ok = {}, True
        for (_, pt), (_, pm) in zip(house_sigs[tmpl], house_sigs[h]):
            ft, fm = faces_by_part.get(pt, []), faces_by_part.get(pm, [])
            if len(ft) != len(fm):
                ok = False; break
            for a, b in zip(ft, fm):
                if smap.get(a["mat"], b["mat"]) != b["mat"]:
                    ok = False; break
                smap[a["mat"]] = b["mat"]
            if not ok:
                break
        if ok:
            members.append(h); house_slotmap[h] = smap
    if len(members) >= 2:
        house_classes.append((tmpl, members))
house_of_part = {pid: h for pid, h in part_house.items() if any(h in m for _, m in house_classes)}
n_inst = sum(len(m) for _, m in house_classes)
print(f"NeighbourHouse: {len(house_models)} can -> {len(house_classes)} mau hinh dung chung, {n_inst} can dung instance")
locked_house = set(house_of_part)


# =============================================================== cleanup (coplanar)
def basis(n):
    a = np.array([1, 0, 0.]) if abs(n[0]) < 0.9 else np.array([0, 1, 0.])
    e1 = np.cross(n, a); e1 /= np.linalg.norm(e1); e2 = np.cross(n, e1)
    return e1, e2


def area2(p):
    s = 0.0
    for i in range(len(p)):
        x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
        s += x1 * y2 - x2 * y1
    return s / 2


def clip_half(poly, a, b, keep_left=True):
    """keep part of convex poly on left of directed line a->b (or right)."""
    out = []
    def side(p):
        v = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        return v if keep_left else -v
    n = len(poly)
    for i in range(n):
        P, Q = poly[i], poly[(i + 1) % n]
        sp, sq = side(P), side(Q)
        if sp >= -1e-9:
            out.append(P)
        if (sp >= -1e-9) != (sq >= -1e-9):
            t = sp / (sp - sq)
            out.append((P[0] + t * (Q[0] - P[0]), P[1] + t * (Q[1] - P[1])))
    return out


def intersect(P, Q):
    r = P
    for i in range(len(Q)):
        if len(r) < 3:
            return []
        r = clip_half(r, Q[i], Q[(i + 1) % len(Q)], True)
    return r if len(r) >= 3 and area2(r) > 1e-5 else []


def difference(P, Q):
    out, r = [], P
    for i in range(len(Q)):
        if len(r) < 3:
            break
        a, b = Q[i], Q[(i + 1) % len(Q)]
        o = clip_half(r, a, b, False)
        if len(o) >= 3 and area2(o) > 1e-5:
            out.append(o)
        r = clip_half(r, a, b, True)
    return out


def bbox2(p):
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    return min(xs), max(xs), min(ys), max(ys)


def _rect_frame(poly):
    """If poly is a rectangle return (origin, ax, ay, s0, s1, t0, t1) in its own axes, else None."""
    if len(poly) < 4:
        return None
    best = max(range(len(poly)), key=lambda i: (poly[(i + 1) % len(poly)][0] - poly[i][0]) ** 2 +
               (poly[(i + 1) % len(poly)][1] - poly[i][1]) ** 2)
    dx = poly[(best + 1) % len(poly)][0] - poly[best][0]; dy = poly[(best + 1) % len(poly)][1] - poly[best][1]
    ln = math.hypot(dx, dy)
    if ln < 1e-9:
        return None
    ax = (dx / ln, dy / ln); ay = (-ax[1], ax[0])
    return ax, ay


def _to_st(poly, ax, ay):
    return [(p[0] * ax[0] + p[1] * ax[1], p[0] * ay[0] + p[1] * ay[1]) for p in poly]


def _is_aligned_rect(st):
    xs = [p[0] for p in st]; ys = [p[1] for p in st]
    bb = (max(xs) - min(xs)) * (max(ys) - min(ys))
    return bb > 1e-9 and abs(abs(area2(st)) - bb) <= 1e-4 * max(1.0, bb), (min(xs), max(xs), min(ys), max(ys))


def subtract_many(P, subs):
    """P minus union(subs). Fast exact path for axis-aligned rectangles, else convex clipping."""
    bbP = bbox2(P)
    cand = [q for q in subs if overlap2(bbP, bbox2(q)) and intersect(P, q)]
    if not cand:
        return [P]
    fr = _rect_frame(P)
    if fr:
        ax, ay = fr
        okP, (s0, s1, t0, t1) = _is_aligned_rect(_to_st(P, ax, ay))
        rects = []
        if okP:
            for q in cand:
                ok, r = _is_aligned_rect(_to_st(q, ax, ay))
                if not ok:
                    rects = None; break
                rects.append((max(r[0], s0), min(r[1], s1), max(r[2], t0), min(r[3], t1)))
        if okP and rects is not None:
            xs = sorted({s0, s1} | {v for r in rects for v in (r[0], r[1]) if s0 < v < s1})
            ys = sorted({t0, t1} | {v for r in rects for v in (r[2], r[3]) if t0 < v < t1})
            def merge_close(vs):
                out = [vs[0]]
                for v in vs[1:]:
                    if v - out[-1] > 1e-4:
                        out.append(v)
                out[-1] = vs[-1]
                return out
            xs, ys = merge_close(xs), merge_close(ys)
            nx, ny = len(xs) - 1, len(ys) - 1
            free = [[True] * nx for _ in range(ny)]
            for j in range(ny):
                cy = (ys[j] + ys[j + 1]) / 2
                for i in range(nx):
                    cx = (xs[i] + xs[i + 1]) / 2
                    for r in rects:
                        if r[0] - 1e-6 <= cx <= r[1] + 1e-6 and r[2] - 1e-6 <= cy <= r[3] + 1e-6:
                            free[j][i] = False; break
            # row runs, then merge vertically identical runs
            out_rects, open_runs = [], {}
            for j in range(ny + 1):
                runs = set()
                if j < ny:
                    i = 0
                    while i < nx:
                        if free[j][i]:
                            k = i
                            while k + 1 < nx and free[j][k + 1]:
                                k += 1
                            runs.add((i, k)); i = k + 1
                        else:
                            i += 1
                new_open = {}
                for run, jstart in open_runs.items():
                    if run in runs:
                        new_open[run] = jstart
                    else:
                        out_rects.append((xs[run[0]], xs[run[1] + 1], ys[jstart], ys[j]))
                for run in runs:
                    if run not in new_open:
                        new_open[run] = j
                open_runs = new_open
            res = []
            for (a, b, c, d) in out_rects:
                if (b - a) * (d - c) < 1e-5:
                    continue
                corners = [(a, c), (b, c), (b, d), (a, d)]
                res.append([(s * ax[0] + t * ay[0], s * ax[1] + t * ay[1]) for s, t in corners])
            return res
    rem = [P]
    for q in cand:
        nxt = []
        for r in rem:
            nxt.extend(difference(r, q) if intersect(r, q) else [r])
        rem = nxt
    return rem


def overlap2(a, b):
    return a[0] < b[1] - 1e-4 and b[0] < a[1] - 1e-4 and a[2] < b[3] - 1e-4 and b[2] < a[3] - 1e-4


eligible = []
for pid, fl in faces_by_part.items():
    for f in fl:
        if f["planar"] and f.get("transp", 0) < 0.01:
            eligible.append(f)

# bucket by plane
buckets = collections.defaultdict(list)
for f in eligible:
    n = f["nrm"] / np.linalg.norm(f["nrm"])
    sgn = 1
    for comp in n:
        if abs(comp) > 1e-4:
            sgn = 1 if comp > 0 else -1
            break
    cn = n * sgn
    d = float(np.dot(cn, f["pts"][0]))
    f["_cn"], f["_sg"], f["_d"] = cn, sgn, d
    buckets[tuple(np.round(cn, 3))].append(f)

PLANE_TOL = 0.012
n_removed_same = n_removed_internal = n_transfer = 0
area_removed = 0.0
for key, fl in buckets.items():
    fl.sort(key=lambda f: f["_d"])
    clusters, cur = [], [fl[0]]
    for f in fl[1:]:
        if f["_d"] - cur[-1]["_d"] <= PLANE_TOL:
            cur.append(f)
        else:
            clusters.append(cur); cur = [f]
    clusters.append(cur)
    for cl in clusters:
        if len(cl) < 2:
            continue
        cn = cl[0]["_cn"]; e1, e2 = basis(cn)
        for f in cl:
            pp = [(float(np.dot(p, e1)), float(np.dot(p, e2))) for p in f["pts"]]
            if area2(pp) < 0:
                pp = pp[::-1]
            f["_polys"] = [(pp, f["mat"], f["uvm"], f["tex"])]
            f["_area"] = abs(area2(pp))
            f["_bb"] = bbox2(pp)

        def overlap_bb(a, b):
            return a[0] < b[1] - 1e-4 and b[0] < a[1] - 1e-4 and a[2] < b[3] - 1e-4 and b[2] < a[3] - 1e-4

        def can_cut(f, g):
            h = house_of_part.get(f["part"])
            return h is None or house_of_part.get(g["part"]) == h

        # ---- A: same direction
        for sg in (1, -1):
            S = [f for f in cl if f["_sg"] == sg]
            if len(S) < 2:
                continue
            S.sort(key=lambda f: (0 if f["part"] in house_of_part else 1, 1 if f["tex"] else 0, f["_area"],
                                  tuple(np.round(f["pts"][0], 3))))
            accepted = []
            for f in S:
                ovl = [g for g in accepted if g["part"] != f["part"] and overlap_bb(f["_bb"], g["_bb"]) and can_cut(f, g)]
                if ovl:
                    fps = [q[0] for q in f["_polys"]]
                    # texture transfer from f (shell) to g (inner solid)
                    if f["tex"]:
                        fa = sum(abs(area2(p)) for p in fps)
                        for g in ovl:
                            if not can_cut(g, f):
                                continue
                            ov = 0.0
                            for (gp, gm, gu, gt) in g["_polys"]:
                                if gt:
                                    continue
                                for fp in fps:
                                    ip = intersect(gp, fp)
                                    if ip:
                                        ov += abs(area2(ip))
                            if ov > 1e-4 and ov >= 0.9 * fa:
                                ng = []
                                fm, fu = f["_polys"][0][1], f["_polys"][0][2]
                                for (gp, gm, gu, gt) in g["_polys"]:
                                    if gt:
                                        ng.append((gp, gm, gu, gt)); continue
                                    ins = [ip for fp in fps for ip in [intersect(gp, fp)] if ip]
                                    if not ins:
                                        ng.append((gp, gm, gu, gt)); continue
                                    ng.extend((ip, fm, fu, True) for ip in ins)
                                    ng.extend((x, gm, gu, gt) for x in subtract_many(gp, fps))
                                g["_polys"] = ng
                                n_transfer += 1
                    subs = [q[0] for g in ovl for q in g["_polys"]]
                    newf = []
                    for (fp, fm, fu, ft) in f["_polys"]:
                        rem = subtract_many(fp, subs)
                        cut = abs(area2(fp)) - sum(abs(area2(x)) for x in rem)
                        if cut > 1e-4:
                            area_removed += cut; n_removed_same += 1
                        newf.extend((x, fm, fu, ft) for x in rem)
                    f["_polys"] = newf
                accepted.append(f)
        # ---- B: opposite direction, touching -> remove overlap from both
        Sp = [f for f in cl if f["_sg"] == 1]; Sm = [f for f in cl if f["_sg"] == -1]
        if Sp and Sm:
            orig = {id(f): [q[0] for q in f["_polys"]] for f in cl}
            for A, Opp in [(f, Sm) for f in Sp] + [(g, Sp) for g in Sm]:
                subs = [p for B in Opp if B["part"] != A["part"] and overlap_bb(A["_bb"], B["_bb"]) and can_cut(A, B)
                        for p in orig[id(B)]]
                if not subs:
                    continue
                newa = []
                for (ap, am, au, at) in A["_polys"]:
                    rem = subtract_many(ap, subs)
                    cut = abs(area2(ap)) - sum(abs(area2(x)) for x in rem)
                    if cut > 1e-4:
                        area_removed += cut; n_removed_internal += 1
                    newa.extend((x, am, au, at) for x in rem)
                A["_polys"] = newa
        # write back
        for f in cl:
            polys3 = []
            d = f["_d"] * 1.0
            for (pp, m, uvm, t) in f["_polys"]:
                pts = [cn * d + e1 * x + e2 * y for x, y in pp]
                if f["_sg"] * np.dot(np.cross(pts[1] - pts[0], pts[2] - pts[0]), cn) < 0:
                    pts = pts[::-1]
                polys3.append((pts, m, uvm, t))
            f["_out"] = polys3
print(f"Don trung mat: cat {n_removed_same} mat cung huong, {n_removed_internal} mat kep kin, "
      f"chuyen texture {n_transfer} vung, dien tich bo {area_removed:.0f} stud^2")


import bisect


def merge_coplanar(polys2d):
    """Union of axis-aligned rectangles (common frame) -> few rectangles. None if not applicable."""
    if len(polys2d) < 2:
        return None
    fr = _rect_frame(polys2d[0])
    if not fr:
        return None
    ax, ay = fr
    rects = []
    for q in polys2d:
        ok, r = _is_aligned_rect(_to_st(q, ax, ay))
        if not ok:
            return None
        rects.append(r)
    def snap(vs):
        vs = sorted(vs); out = [vs[0]]
        for v in vs[1:]:
            if v - out[-1] > 1e-4:
                out.append(v)
        return out
    xs = snap([v for r in rects for v in (r[0], r[1])]); ys = snap([v for r in rects for v in (r[2], r[3])])
    nx, ny = len(xs) - 1, len(ys) - 1
    if nx * ny > 4_000_000:
        return None
    cov = [bytearray(nx) for _ in range(ny)]
    for r in rects:
        i0 = bisect.bisect_left(xs, r[0] - 1e-4); i1 = bisect.bisect_left(xs, r[1] - 1e-4)
        j0 = bisect.bisect_left(ys, r[2] - 1e-4); j1 = bisect.bisect_left(ys, r[3] - 1e-4)
        for j in range(j0, j1):
            row = cov[j]
            for i in range(i0, i1):
                row[i] = 1
    out_rects, open_runs = [], {}
    for j in range(ny + 1):
        runs = set()
        if j < ny:
            row = cov[j]; i = 0
            while i < nx:
                if row[i]:
                    k = i
                    while k + 1 < nx and row[k + 1]:
                        k += 1
                    runs.add((i, k)); i = k + 1
                else:
                    i += 1
        new_open = {}
        for run, js in open_runs.items():
            if run in runs:
                new_open[run] = js
            else:
                out_rects.append((xs[run[0]], xs[run[1] + 1], ys[js], ys[j]))
        for run in runs:
            if run not in new_open:
                new_open[run] = j
        open_runs = new_open
    res = []
    for (a, b, c, d) in out_rects:
        corners = [(a, c), (b, c), (b, d), (a, d)]
        res.append([(s * ax[0] + t * ay[0], s * ax[1] + t * ay[1]) for s, t in corners])
    return res if len(res) < len(polys2d) else None

# =============================================================== flatten faces per part
def face_polys(f):
    if "_out" in f:
        for pts, m, uvm, t in f["_out"]:
            yield pts, m, uvm, None, f["nrm"] * 1.0, None
    elif f["planar"]:
        yield f["pts"], f["mat"], f["uvm"], None, f["nrm"], None
    else:
        yield f["pts"], f["mat"], None, f["uvs"], f["nrm"], f["smooth"]


# =============================================================== grouping
def group_key(pid):
    pl = path_list(pid)[:-1]  # without part name
    # find group chain names
    if len(pl) >= 5 and pl[2] == "House" and pl[3] in ("Props", "Beautify"):
        return tuple(pl[:5])
    if len(pl) >= 5 and pl[2] == "Outside":
        return tuple(pl[:5])
    return tuple(pl[:4]) if len(pl) >= 4 else tuple(pl)


GROUP_MODE = _opts.get("group", "room")   # room = gop ca phong; asset = moi asset 1 object trong group phong


def asset_of(pid, room):
    """Ancestor la con truc tiep cua group phong (asset); part nam thang trong phong -> chinh no."""
    chain = []
    i = pid
    while i is not None:
        chain.append(i); i = items[i]["parent"]
    chain.reverse()                      # root ... pid
    return chain[len(room)] if len(chain) > len(room) else pid


groups = collections.defaultdict(list)
house_parts = collections.defaultdict(list)
for pid, fl in faces_by_part.items():
    if pid in locked_house:
        house_parts[house_of_part[pid]].append(pid)
        continue
    inv = items[pid]["p"].get("Transparency", 0) >= 0.99
    room = group_key(pid)
    if GROUP_MODE == "asset":
        k = (room, asset_of(pid, room))
    else:
        k = (room + (("_invisible",) if inv else ()), None)
    groups[k].append(pid)


# =============================================================== mesh assembly
def assemble(pids, origin, Rinv=None):
    """-> dict(verts, polys(list of idx lists), normals per corner, uvs per corner, matidx per poly, mats)"""
    vmap = {}; verts = []; polys = []; nrms = []; uvs = []; pm = []; mlist = []; mindex = {}
    # pass 1: merge coplanar same-material rectangles
    plan = collections.defaultdict(list); direct = []
    for pid in pids:
        for f in faces_by_part[pid]:
            for pts, m, uvm, uvl, n, sm in face_polys(f):
                if len(pts) < 3:
                    continue
                if uvm is not None and sm is None:
                    nn = n / np.linalg.norm(n)
                    d = float(np.dot(nn, pts[0]))
                    texsig = None
                    if mats.get(m, {}).get("tex"):
                        texsig = tuple(np.round(np.concatenate([uvm[0], [uvm[1]], uvm[2], [uvm[3]]]), 4))
                    plan[(tuple(np.round(nn, 4)), round(d, 3), m, texsig)].append((pts, m, uvm, uvl, n, sm))
                else:
                    direct.append((pts, m, uvm, uvl, n, sm))
    merged_items = list(direct)
    for key, lst in plan.items():
        if len(lst) == 1:
            merged_items.extend(lst); continue
        n = lst[0][4]; nn = n / np.linalg.norm(n); d = float(np.dot(nn, lst[0][0][0]))
        e1, e2 = basis(nn)
        p2 = []
        for it in lst:
            q = [(float(np.dot(p, e1)), float(np.dot(p, e2))) for p in it[0]]
            if area2(q) < 0:
                q = q[::-1]
            p2.append(q)
        res = merge_coplanar(p2)
        if res is None:
            merged_items.extend(lst); continue
        for q in res:
            pts3 = [nn * d + e1 * x + e2 * y for x, y in q]
            if np.dot(np.cross(pts3[1] - pts3[0], pts3[2] - pts3[0]), nn) < 0:
                pts3 = pts3[::-1]
            merged_items.append((pts3, lst[0][1], lst[0][2], None, n, None))
    if True:
        if True:
            for pts, m, uvm, uvl, n, sm in merged_items:
                if len(pts) < 3:
                    continue
                if m not in mindex:
                    mindex[m] = len(mlist); mlist.append(m)
                # uv per corner
                if uvm is not None:
                    au, bu, av, bv = uvm
                    cu = [(float(np.dot(p, au) + bu), float(np.dot(p, av) + bv)) for p in pts]
                else:
                    cu = [tuple(map(float, x)) for x in uvl]
                cn = sm if sm is not None else [n] * len(pts)
                # triangulate n-gons > 4 (fan; polys are convex)
                idxs = list(range(len(pts)))
                tris = [idxs] if len(pts) <= 4 else [[0, i, i + 1] for i in range(1, len(pts) - 1)]
                for t in tris:
                    poly = []
                    for k in t:
                        p = pts[k] - origin
                        if Rinv is not None:
                            p = Rinv @ p
                        q = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
                        if q not in vmap:
                            vmap[q] = len(verts); verts.append(q)
                        poly.append(vmap[q])
                        nn = cn[k] if Rinv is None else Rinv @ cn[k]
                        nrms.append(tuple(map(float, nn))); uvs.append(cu[k])
                    polys.append(poly); pm.append(mindex[m])
    return {"verts": verts, "polys": polys, "nrms": nrms, "uvs": uvs, "pm": pm, "mats": mlist}


meshes = []   # (path tuple, mesh dict, translation, rotation_euler or None, geom_id_shared)
total_tris_out = 0


def tri_count(m):
    return sum(len(p) - 2 for p in m["polys"])


for (room, aid), pids in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] if kv[0][1] is not None else -1)):
    allp = [p for pid in pids for f in faces_by_part[pid] for p in [f["pts"][0]]]
    if not allp:
        continue
    origin = np.round(np.mean(allp, axis=0), 3)
    m = assemble(pids, origin)
    if not m["polys"]:
        continue
    k = room + (name(aid),) if aid is not None else room
    meshes.append({"path": k, "mesh": m, "t": origin, "r": None, "shared": None, "parts": len(pids)})
    total_tris_out += tri_count(m)


def euler_xyz(R):
    # FBX default rotation order XYZ (R = Rz*Ry*Rx)
    sy = -R[2, 0]
    y = math.asin(max(-1, min(1, sy)))
    if abs(sy) < 0.99999:
        x = math.atan2(R[2, 1], R[2, 2]); z = math.atan2(R[1, 0], R[0, 0])
    else:
        x = math.atan2(-R[1, 2], R[1, 1]); z = 0
    return [math.degrees(x), math.degrees(y), math.degrees(z)]


for ci, (tmpl, members) in enumerate(house_classes):
    c0, R0 = items[tmpl]["p"]["Pivot"]
    hm = assemble(sorted(house_parts[tmpl]), c0, R0.T)
    for idx, hid in enumerate(members):
        c, R = items[hid]["p"]["Pivot"]
        smap = house_slotmap.get(hid, {})
        inst = dict(hm); inst["mats"] = [smap.get(m, m) for m in hm["mats"]]
        meshes.append({"path": tuple(path_list(hid)[:-1]) + (f"NeighbourHouse_{ci + 1}_{idx + 1:02d}",),
                       "mesh": inst, "t": c, "r": euler_xyz(R), "shared": f"NeighbourHouse_shape{ci + 1}",
                       "parts": len(house_parts[tmpl])})
        total_tris_out += tri_count(hm)



def _qt_tint(src, dst, tint):
    """Nhuom anh khi khong co Pillow (vd trong Maya) bang QImage."""
    try:
        try:
            from PySide6 import QtGui
        except ImportError:
            from PySide2 import QtGui
        img = QtGui.QImage(src).convertToFormat(QtGui.QImage.Format_ARGB32)
        if img.isNull():
            return False
        out = QtGui.QImage(img)
        p = QtGui.QPainter(out)
        p.setCompositionMode(QtGui.QPainter.CompositionMode_Multiply)
        p.fillRect(out.rect(), QtGui.QColor(int(tint[0]), int(tint[1]), int(tint[2])))
        p.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn)
        p.drawImage(0, 0, img)
        p.end()
        return out.save(dst)
    except Exception:
        return False



def _find_mattex(name):
    if not MATTEX_DIR:
        return None
    for f in sorted(os.listdir(MATTEX_DIR)):
        if f.lower().startswith(name.lower()) and f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return os.path.join(MATTEX_DIR, f)
    return None


DETAIL_STRENGTH = float(_opts.get("detail", 0.8))


def _bake_detail(src, dst, tint, size=512):
    """Anh van -> chi giu do sang (detail), nhan voi mau part nhu Studio lam voi Material."""
    try:
        from PIL import Image
        g = np.asarray(Image.open(src).convert("L").resize((size, size), Image.LANCZOS), dtype=float)
        d = 1.0 + (g / max(g.mean(), 1.0) - 1.0) * DETAIL_STRENGTH
        rgb = np.clip(d[:, :, None] * np.array(tint, float)[None, None, :], 0, 255).astype(np.uint8)
        Image.fromarray(rgb, "RGB").save(dst)
        return True
    except ImportError:
        pass
    try:
        try:
            from PySide6 import QtGui
        except ImportError:
            from PySide2 import QtGui
        img = QtGui.QImage(src).scaled(size, size).convertToFormat(QtGui.QImage.Format_RGB32)
        w, h = img.width(), img.height()
        ptr = img.bits()
        try:
            ptr.setsize(w * h * 4)
        except Exception:
            pass
        a = np.frombuffer(ptr, dtype=np.uint8).reshape(h, w, 4).astype(float)
        g = a[:, :, 2] * 0.299 + a[:, :, 1] * 0.587 + a[:, :, 0] * 0.114
        d = 1.0 + (g / max(g.mean(), 1.0) - 1.0) * DETAIL_STRENGTH
        out = np.zeros((h, w, 4), np.uint8)
        out[:, :, 2] = np.clip(d * tint[0], 0, 255); out[:, :, 1] = np.clip(d * tint[1], 0, 255)
        out[:, :, 0] = np.clip(d * tint[2], 0, 255); out[:, :, 3] = 255
        q = QtGui.QImage(out.tobytes(), w, h, w * 4, QtGui.QImage.Format_RGB32)
        return q.save(dst)
    except Exception as e:
        print("Khong nhuom duoc van", src, e)
        return False

# =============================================================== textures
tex_dir = os.path.join(OUT, "textures"); os.makedirs(tex_dir, exist_ok=True)
tex_files = {}
try:
    from PIL import Image
except Exception:
    Image = None
for k, m in mats.items():
    if not m["tex"]:
        continue
    tint = m.get("tint", (255, 255, 255))
    fn = f"{m['tex']}.png" if tuple(tint) == (255, 255, 255) else f"{m['tex']}_{hexc(tint)}.png"
    if m.get("mattex"):
        fn = f"MT_{m['tex']}_{hexc(tint)}.png"
        dst = os.path.join(tex_dir, fn)
        if m["tex"] in ("planks", "tiles", "carpet", "plaster", "concrete", "brick", "shingles", "grass",
                        "sand", "stone", "metal", "grain"):
            if not os.path.exists(dst):
                bake_cartoon(m["tex"], tint, dst)
            tex_files[k] = "textures/" + fn
            continue
        srcm = _find_mattex(m["tex"])
        if srcm and not os.path.exists(dst):
            _bake_detail(srcm, dst, tint)
        if os.path.exists(dst):
            tex_files[k] = "textures/" + fn
        continue
    src = texture_file(m["tex"])
    dst = os.path.join(tex_dir, fn)
    if src and not os.path.exists(dst):
        try:
            if Image is not None:
                im = Image.open(src).convert("RGBA")
                if tuple(tint) != (255, 255, 255):
                    r_, g_, b_, a_ = im.split()
                    r_ = r_.point(lambda v, t=tint[0]: v * t // 255)
                    g_ = g_.point(lambda v, t=tint[1]: v * t // 255)
                    b_ = b_.point(lambda v, t=tint[2]: v * t // 255)
                    im = Image.merge("RGBA", (r_, g_, b_, a_))
                im.save(dst)
            elif tuple(tint) != (255, 255, 255) and _qt_tint(src, dst, tint):
                pass
            else:
                shutil.copy(src, dst)
        except Exception as e:
            print("Loi texture", m["tex"], e)
    if os.path.exists(dst):
        tex_files[k] = "textures/" + fn

# =============================================================== FBX writer (ASCII 7.4)
_uid = [1000000]


def uid():
    _uid[0] += 1
    return _uid[0]


def fmt_arr(vals):
    out = []
    for v in vals:
        if isinstance(v, float):
            s = ("%.6f" % v).rstrip("0").rstrip(".")
            out.append(s if s not in ("-0", "") else "0")
        else:
            out.append(str(v))
    return ",".join(out)


def safe(s):
    return re.sub(r"[^A-Za-z0-9_]", "_", s)[:120] or "node"


objs, conns = [], []
mat_ids = {}
for k, m in mats.items():
    i = uid(); mat_ids[k] = i
    c = [x / 255.0 for x in m["color"]]
    tr = m.get("transp", 0)
    objs.append(f'''\tMaterial: {i}, "Material::{safe(k)}", "" {{
\t\tVersion: 102
\t\tShadingModel: "lambert"
\t\tMultiLayer: 0
\t\tProperties70:  {{
\t\t\tP: "DiffuseColor", "Color", "", "A",{c[0]:.5f},{c[1]:.5f},{c[2]:.5f}
\t\t\tP: "DiffuseFactor", "Number", "", "A",1
\t\t\tP: "TransparencyFactor", "Number", "", "A",{tr:.4f}
\t\t\tP: "Opacity", "double", "Number", "",{1 - tr:.4f}
\t\t\tP: "Diffuse", "Vector3D", "Vector", "",{c[0]:.5f},{c[1]:.5f},{c[2]:.5f}
\t\t}}
\t}}''')
    if k in tex_files:
        ti, vi = uid(), uid()
        rel = tex_files[k]
        objs.append(f'''\tVideo: {vi}, "Video::{safe(k)}", "Clip" {{
\t\tType: "Clip"
\t\tProperties70:  {{
\t\t\tP: "Path", "KString", "XRefUrl", "", "{rel}"
\t\t}}
\t\tFileName: "{rel}"
\t\tRelativeFilename: "{rel}"
\t}}''')
        objs.append(f'''\tTexture: {ti}, "Texture::{safe(k)}", "" {{
\t\tType: "TextureVideoClip"
\t\tVersion: 202
\t\tTextureName: "Texture::{safe(k)}"
\t\tProperties70:  {{
\t\t\tP: "UVSet", "KString", "", "", "map1"
\t\t\tP: "UseMaterial", "bool", "", "",1
\t\t}}
\t\tMedia: "Video::{safe(k)}"
\t\tFileName: "{rel}"
\t\tRelativeFilename: "{rel}"
\t\tModelUVTranslation: 0,0
\t\tModelUVScaling: 1,1
\t\tTexture_Alpha_Source: "None"
\t\tCropping: 0,0,0,0
\t}}''')
        conns.append(f'\tC: "OO",{vi},{ti}')
        conns.append(f'\tC: "OP",{ti},{i}, "DiffuseColor"')


def geom_block(gid, m, gname):
    V = [c for v in m["verts"] for c in v]
    PVI = []
    for p in m["polys"]:
        PVI.extend(p[:-1]); PVI.append(-p[-1] - 1)
    N = [c for n in m["nrms"] for c in n]
    UVd, UVi, uvmap = [], [], {}
    for u in m["uvs"]:
        q = (round(u[0], 5), round(u[1], 5))
        if q not in uvmap:
            uvmap[q] = len(uvmap); UVd.extend(q)
        UVi.append(uvmap[q])
    return f'''\tGeometry: {gid}, "Geometry::{gname}", "Mesh" {{
\t\tVertices: *{len(V)} {{
\t\t\ta: {fmt_arr([float(x) for x in V])}
\t\t}}
\t\tPolygonVertexIndex: *{len(PVI)} {{
\t\t\ta: {fmt_arr(PVI)}
\t\t}}
\t\tGeometryVersion: 124
\t\tLayerElementNormal: 0 {{
\t\t\tVersion: 101
\t\t\tName: ""
\t\t\tMappingInformationType: "ByPolygonVertex"
\t\t\tReferenceInformationType: "Direct"
\t\t\tNormals: *{len(N)} {{
\t\t\t\ta: {fmt_arr([float(x) for x in N])}
\t\t\t}}
\t\t}}
\t\tLayerElementUV: 0 {{
\t\t\tVersion: 101
\t\t\tName: "map1"
\t\t\tMappingInformationType: "ByPolygonVertex"
\t\t\tReferenceInformationType: "IndexToDirect"
\t\t\tUV: *{len(UVd)} {{
\t\t\t\ta: {fmt_arr([float(x) for x in UVd])}
\t\t\t}}
\t\t\tUVIndex: *{len(UVi)} {{
\t\t\t\ta: {fmt_arr(UVi)}
\t\t\t}}
\t\t}}
\t\tLayerElementMaterial: 0 {{
\t\t\tVersion: 101
\t\t\tName: ""
\t\t\tMappingInformationType: "ByPolygon"
\t\t\tReferenceInformationType: "IndexToDirect"
\t\t\tMaterials: *{len(m["pm"])} {{
\t\t\t\ta: {fmt_arr(m["pm"])}
\t\t\t}}
\t\t}}
\t\tLayer: 0 {{
\t\t\tVersion: 100
\t\t\tLayerElement:  {{
\t\t\t\tType: "LayerElementNormal"
\t\t\t\tTypedIndex: 0
\t\t\t}}
\t\t\tLayerElement:  {{
\t\t\t\tType: "LayerElementMaterial"
\t\t\t\tTypedIndex: 0
\t\t\t}}
\t\t\tLayerElement:  {{
\t\t\t\tType: "LayerElementUV"
\t\t\t\tTypedIndex: 0
\t\t\t}}
\t\t}}
\t}}'''


def model_block(mid, name_, kind, t=(0, 0, 0), r=None):
    rr = r or [0, 0, 0]
    return f'''\tModel: {mid}, "Model::{name_}", "{kind}" {{
\t\tVersion: 232
\t\tProperties70:  {{
\t\t\tP: "RotationActive", "bool", "", "",1
\t\t\tP: "InheritType", "enum", "", "",1
\t\t\tP: "ScalingMax", "Vector3D", "Vector", "",0,0,0
\t\t\tP: "DefaultAttributeIndex", "int", "Integer", "",0
\t\t\tP: "Lcl Translation", "Lcl Translation", "", "A",{t[0]:.4f},{t[1]:.4f},{t[2]:.4f}
\t\t\tP: "Lcl Rotation", "Lcl Rotation", "", "A",{rr[0]:.5f},{rr[1]:.5f},{rr[2]:.5f}
\t\t}}
\t\tShading: T
\t\tCulling: "CullingOff"
\t}}'''


null_ids = {}
used_names = collections.Counter()


def uname(n):
    n = safe(n)
    used_names[n] += 1
    return n if used_names[n] == 1 else f"{n}_{used_names[n]}"


def ensure_null(pathk):
    if pathk in null_ids:
        return null_ids[pathk]
    parent = ensure_null(pathk[:-1]) if len(pathk) > 1 else 0
    i = uid(); na = uid()
    objs.append(f'''\tNodeAttribute: {na}, "NodeAttribute::", "Null" {{
\t\tTypeFlags: "Null"
\t}}''')
    objs.append(model_block(i, uname(pathk[-1]), "Null"))
    conns.append(f'\tC: "OO",{na},{i}')
    conns.append(f'\tC: "OO",{i},{parent}')
    null_ids[pathk] = i
    return i


shared_geom = {}
n_models = n_geoms = 0
for mm in meshes:
    pk = mm["path"]
    parent = ensure_null(pk[:-1]) if len(pk) > 1 else 0
    mid = uid()
    leaf = pk[-1]
    objs.append(model_block(mid, uname(leaf), "Mesh", mm["t"], mm["r"]))
    n_models += 1
    if mm["shared"] and mm["shared"] in shared_geom:
        gid = shared_geom[mm["shared"]]
    else:
        gid = uid(); n_geoms += 1
        objs.append(geom_block(gid, mm["mesh"], safe(mm["shared"] or leaf)))
        if mm["shared"]:
            shared_geom[mm["shared"]] = gid
    conns.append(f'\tC: "OO",{gid},{mid}')
    for mk in mm["mesh"]["mats"]:
        conns.append(f'\tC: "OO",{mat_ids[mk]},{mid}')
    conns.append(f'\tC: "OO",{mid},{parent}')

n_tex = sum(1 for k in mats if k in tex_files)
header = f'''; FBX 7.4.0 project file
; Ball map - cleaned for Maya
FBXHeaderExtension:  {{
\tFBXHeaderVersion: 1003
\tFBXVersion: 7400
\tCreator: "build_map.py"
}}
GlobalSettings:  {{
\tVersion: 1000
\tProperties70:  {{
\t\tP: "UpAxis", "int", "Integer", "",1
\t\tP: "UpAxisSign", "int", "Integer", "",1
\t\tP: "FrontAxis", "int", "Integer", "",2
\t\tP: "FrontAxisSign", "int", "Integer", "",1
\t\tP: "CoordAxis", "int", "Integer", "",0
\t\tP: "CoordAxisSign", "int", "Integer", "",1
\t\tP: "UnitScaleFactor", "double", "Number", "",1
\t\tP: "OriginalUnitScaleFactor", "double", "Number", "",1
\t}}
}}
Definitions:  {{
\tVersion: 100
\tCount: {1 + len(objs)}
\tObjectType: "GlobalSettings" {{
\t\tCount: 1
\t}}
\tObjectType: "Model" {{
\t\tCount: {n_models + len(null_ids)}
\t}}
\tObjectType: "NodeAttribute" {{
\t\tCount: {len(null_ids)}
\t}}
\tObjectType: "Geometry" {{
\t\tCount: {n_geoms}
\t}}
\tObjectType: "Material" {{
\t\tCount: {len(mats)}
\t}}
\tObjectType: "Texture" {{
\t\tCount: {n_tex}
\t}}
\tObjectType: "Video" {{
\t\tCount: {n_tex}
\t}}
}}
'''
fbx_path = os.path.join(OUT, OUT_NAME + ".fbx")
with open(fbx_path, "w", encoding="utf-8") as fh:
    fh.write(header)
    fh.write("Objects:  {\n"); fh.write("\n".join(objs)); fh.write("\n}\n")
    fh.write("Connections:  {\n"); fh.write("\n".join(conns)); fh.write("\n}\n")


# =============================================================== OBJ + MTL (du phong)
def write_obj():
    op = os.path.join(OUT, OUT_NAME + ".obj")
    with open(os.path.join(OUT, OUT_NAME + ".mtl"), "w", encoding="utf-8") as fm:
        for k, m in mats.items():
            c = [x / 255.0 for x in m["color"]]
            fm.write(f"newmtl {safe(k)}\nKd {c[0]:.4f} {c[1]:.4f} {c[2]:.4f}\nd {1 - m.get('transp', 0):.3f}\n")
            if k in tex_files:
                fm.write(f"map_Kd {tex_files[k]}\n")
            fm.write("\n")
    vo = to = no = 0
    with open(op, "w", encoding="utf-8") as fo:
        fo.write("mtllib %s.mtl\n" % OUT_NAME)
        for mm in meshes:
            m = mm["mesh"]
            Rm = np.eye(3)
            if mm["r"] is not None:
                x, y, z = np.radians(mm["r"])
                Rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
                Ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
                Rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
                Rm = Rz @ Ry @ Rx
            t = np.array(mm["t"], float)
            fo.write(f"g {safe('_'.join(mm['path'][2:]))}\n")
            for v in m["verts"]:
                w = Rm @ np.array(v) + t
                fo.write(f"v {w[0]:.4f} {w[1]:.4f} {w[2]:.4f}\n")
            for u in m["uvs"]:
                fo.write(f"vt {u[0]:.5f} {u[1]:.5f}\n")
            for nn in m["nrms"]:
                w = Rm @ np.array(nn)
                fo.write(f"vn {w[0]:.4f} {w[1]:.4f} {w[2]:.4f}\n")
            cur = None; corner = 0
            for p, mi in zip(m["polys"], m["pm"]):
                mk = safe(m["mats"][mi])
                if mk != cur:
                    fo.write(f"usemtl {mk}\n"); cur = mk
                idx = []
                for vi in p:
                    corner += 1
                    idx.append(f"{vi + 1 + vo}/{corner + to}/{corner + no}")
                fo.write("f " + " ".join(idx) + "\n")
            vo += len(m["verts"]); to += len(m["uvs"]); no += len(m["nrms"])
    print("OBJ:", op)


write_obj()

# =============================================================== report
missing_tex = sorted({m["tex"] for k, m in mats.items() if m["tex"] and not texture_file(m["tex"])})
rep = {
    "source_tris_estimate": int(src_tris),
    "output_tris": int(total_tris_out),
    "mesh_nodes": n_models, "geometries": n_geoms, "materials": len(mats),
    "stats": dict(stats), "obj_merge": dict(obj_stats), "obj_log": sorted(obj_log, key=lambda t: -t[2])[:300],
    "cleanup": {"same_dir_cut": n_removed_same, "internal_cut": n_removed_internal,
                "texture_transfers": n_transfer, "area_removed": round(area_removed, 1)},
    "neighbourhouse_instances": n_inst, "neighbourhouse_shapes": len(house_classes),
    "placeholders": placeholders,
    "missing_textures": missing_tex,
    "groups": [{"path": "/".join(mm["path"]), "tris": tri_count(mm["mesh"]), "parts": mm["parts"],
                "materials": len(mm["mesh"]["mats"])} for mm in meshes],
}
json.dump(rep, open(os.path.join(OUT, "build_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in rep.items() if k not in ("placeholders", "groups", "missing_textures")}, indent=1))
print("FBX:", fbx_path)
